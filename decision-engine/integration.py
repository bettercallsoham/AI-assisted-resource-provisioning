import os
import time
import math
from datetime import datetime, timedelta, timezone

import httpx
from forecast_windows import aligned_windows


PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://localhost:9090")
ML_SERVICE_URL = os.getenv("ML_SERVICE_URL", "http://localhost:8001")
METRIC_QUERIES = {
    "request_rate": 'sum(rate(workload_requests_total{endpoint="work",status="success"}[30s]))',
    "cpu": "workload_cpu_utilization_percent",
    "memory": "workload_memory_utilization_percent",
    "network": "workload_network_throughput_bytes_per_second",
    "latency": '1000 * sum(rate(workload_request_latency_seconds_sum{endpoint="work"}[30s])) / sum(rate(workload_request_latency_seconds_count{endpoint="work"}[30s]))',
}


class IntegrationError(RuntimeError):
    pass


def _get_json(url: str, params: dict[str, str] | None = None) -> dict:
    try:
        response = httpx.get(url, params=params, timeout=30)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise IntegrationError(f"Request failed for {url}: {error}") from error


def _query(query: str, at: float | None = None) -> float:
    params = {"query": query}
    if at is not None:
        params["time"] = str(at)
    payload = _get_json(f"{PROMETHEUS_URL.rstrip('/')}/api/v1/query", params)
    results = payload.get("data", {}).get("result", [])
    if len(results) != 1:
        raise IntegrationError(f"Prometheus query returned {len(results)} series: {query}")
    value = results[0].get("value", [None, None])[1]
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise IntegrationError(f"Prometheus returned a non-numeric value: {value}") from error
    if number != number or number in (float("inf"), float("-inf")):
        raise IntegrationError(f"Prometheus returned a non-finite value for: {query}")
    return number


def current_metrics(origin: dict) -> dict[str, float | str]:
    at = datetime.fromisoformat(origin["timestamp"]).timestamp()
    for metric in ("workload_cpu_utilization_percent", "workload_memory_utilization_percent",
                   "workload_network_throughput_bytes_per_second",
                   'workload_request_latency_seconds_count{endpoint="work"}'):
        sampled_at = _query(f"timestamp({metric})", at)
        if sampled_at > at + 1 or at - sampled_at > 12:
            raise IntegrationError(f"Workload telemetry is stale: {metric}")
    values = {name: _query(query, at) for name, query in METRIC_QUERIES.items()
              if name != "request_rate"}
    if any(value < 0 for value in values.values()):
        raise IntegrationError("Workload telemetry contains a negative value")
    values["request_rate"] = origin["value"]
    values["timestamp"] = origin["timestamp"]
    return values


def request_rate_history() -> list[dict[str, float | str]]:
    now = time.time()
    # Allow the five-second scrape to finish; use the same grid on every poll.
    end = math.floor((now - 3) / 5) * 5
    start = end - 195  # 40 samples: 12 input points and up to 28 historical targets.
    query = METRIC_QUERIES["request_rate"]
    payload = _get_json(
        f"{PROMETHEUS_URL.rstrip('/')}/api/v1/query_range",
        {
            "query": query,
            "start": str(start),
            "end": str(end),
            "step": "5",
        },
    )
    results = payload.get("data", {}).get("result", [])
    if len(results) != 1:
        raise IntegrationError(f"Request-rate history returned {len(results)} series")
    values = []
    for raw_timestamp, raw_value in results[0].get("values", []):
        try:
            timestamp = float(raw_timestamp)
            value = float(raw_value)
        except (TypeError, ValueError):
            raise IntegrationError("Request-rate history contains a non-numeric sample")
        if not math.isfinite(timestamp) or not math.isfinite(value) or value < 0:
            continue  # Leave a gap; never invent an observation.
        if timestamp < start - 0.01 or timestamp > end + 0.01:
            raise IntegrationError("Request-rate sample is outside the requested time range")
        values.append({"timestamp": datetime.fromtimestamp(timestamp, timezone.utc).isoformat(),
                       "value": value})
    if not values:
        raise IntegrationError("No valid request-rate observations are available")
    if any(datetime.fromisoformat(values[index]["timestamp"]) <=
           datetime.fromisoformat(values[index - 1]["timestamp"]) for index in range(1, len(values))):
        raise IntegrationError("Request-rate samples are out of order")
    if any(abs(datetime.fromisoformat(point["timestamp"]).timestamp() - start) % 5 > 0.01
           for point in values):
        raise IntegrationError("Request-rate samples are off the five-second grid")
    scraped_at = _query('timestamp(workload_requests_total{endpoint="work",status="success"})', end)
    if scraped_at > now + 1 or now - scraped_at > 12:
        raise IntegrationError("Workload counter sample is stale")
    return values


def post_ml(path: str, body: dict) -> dict:
    try:
        response = httpx.post(f"{ML_SERVICE_URL.rstrip('/')}{path}", json=body, timeout=120)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise IntegrationError(f"ML request failed for {path}: {error}") from error


def run_ml_pipeline() -> dict:
    history = request_rate_history()
    windows = aligned_windows(history)
    if not windows:
        return {"current_metrics": None, "predicted_workload": None,
                "request_history": history, "historical_predictions": [],
                "resources": None, "explanation": None,
                "errors": ["Collecting 12 consecutive five-second request-rate samples"]}
    future_window = windows[-1] if windows[-1]["actual"] is None else None
    if future_window and time.time() - datetime.fromisoformat(future_window["origin_timestamp"]).timestamp() > 12:
        future_window = None
    batch = post_ml("/predict/workload/batch", {"histories": [item["history"] for item in windows]})
    predictions = batch["predicted_request_rates"]
    if len(predictions) != len(windows) or any(not math.isfinite(float(value)) or float(value) < 0 for value in predictions):
        raise IntegrationError("ML service returned invalid or misaligned forecasts")
    forecast_history = [{"timestamp": item["target_timestamp"], "predicted": float(value),
                         "baseline": item["baseline"]}
                        for item, value in zip(windows, predictions) if item["actual"] is not None]
    workload = ({"predicted_request_rate": float(predictions[-1]), "model": "lstm",
                 "origin_timestamp": future_window["origin_timestamp"],
                 "target_timestamp": future_window["target_timestamp"],
                 "baseline_request_rate": future_window["baseline"]}
                if future_window else None)
    errors = [] if future_window else ["Current request-rate window is incomplete or stale; future forecast unavailable"]
    resources = explanation = None
    try:
        metrics = current_metrics(history[-1])
    except IntegrationError as error:
        metrics = None
        errors.append(str(error))
    if metrics is not None and workload is not None:
        resource_input = {
            "predicted_request_rate": workload["predicted_request_rate"],
            "current_request_rate": metrics["request_rate"],
            "cpu_utilization": metrics["cpu"],
            "memory_utilization": metrics["memory"],
            "network_throughput": metrics["network"],
            "response_latency": metrics["latency"],
        }
        try:
            resources = post_ml("/predict/resources", resource_input)
        except IntegrationError as error:
            errors.append(str(error))
        if resources is not None:
            try:
                explanation = post_ml("/explain/resources", resource_input)
                for name in ("cpu", "memory", "network"):
                    item = explanation[name]
                    output = float(item["prediction"])
                    reconstructed = float(item["base_value"]) + sum(float(feature["contribution"]) for feature in item["features"])
                    if not math.isfinite(output) or abs(output - reconstructed) > 1e-4 or abs(output - resources[f"predicted_{name}"]) > 1e-3:
                        raise IntegrationError(f"{name} SHAP explanation does not match the displayed RF output")
            except IntegrationError as error:
                explanation = None
                errors.append(f"Explanation unavailable: {error}")
            except (KeyError, TypeError, ValueError) as error:
                explanation = None
                errors.append(f"Explanation unavailable: invalid response ({error})")
    return {"current_metrics": metrics, "predicted_workload": workload,
            "request_history": history, "historical_predictions": forecast_history,
            "resources": resources, "explanation": explanation, "errors": errors}
