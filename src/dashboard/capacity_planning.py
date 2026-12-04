"""Compute fixed scenario capacity and five-minute planning signals for replay."""
import csv
import hashlib
import json
from pathlib import Path


WARNING = 0.80
SAFE = 0.85
BUFFER = 0.10


def risk_level(pressure):
    if pressure >= SAFE:
        return "critical"
    if pressure >= WARNING:
        return "warning"
    return "normal"


def percentile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def build():
    root = Path("dashboard/public/pipeline")
    index = json.loads((root / "index.json").read_text())
    feature_manifest = json.loads(Path("data/processed/features/manifest.json").read_text())
    start = feature_manifest["segments"]["train"]["first_target_timestamp_seconds"]
    end = feature_manifest["segments"]["train"]["last_target_timestamp_seconds"]
    with Path("data/synthetic/fleet_timeseries.csv").open(newline="") as stream:
        fleet = {int(row["timestamp_seconds"]): row for row in csv.DictReader(stream)}
    capacities = {
        "cpu": sum(float(h["cpu_mhz_capacity_synthetic"]) for h in index["hostCapacities"]),
        "memory": sum(float(h["memory_kb_capacity_synthetic"]) for h in index["hostCapacities"]),
        "network": sum(float(h["network_kb_per_s_capacity_synthetic"]) for h in index["hostCapacities"]),
        "storage": sum(float(h["storage_gb_capacity_synthetic"]) for h in index["hostCapacities"]),
    }

    def demand(row):
        return {
            "cpu": float(row["cpu_usage_mhz_real_sum"]),
            "memory": float(row["memory_usage_kb_real_sum"]),
            "network": float(row["network_received_kb_per_s_real_sum"]) +
                       float(row["network_transmitted_kb_per_s_real_sum"]),
        }

    training = [row for timestamp, row in fleet.items()
                if start <= timestamp <= end and float(row["request_rate_simulated_req_per_s"]) > 0]
    coefficients = {
        resource: percentile([demand(row)[resource] / float(row["request_rate_simulated_req_per_s"])
                              for row in training], 0.95)
        for resource in ("cpu", "memory", "network")
    }
    ceilings = {r: capacities[r] / ((1 + BUFFER) * coefficients[r]) for r in coefficients}
    governing = min(ceilings, key=ceilings.get)
    ceiling = ceilings[governing]
    decisions = {}
    counts = {"normal": 0, "warning": 0, "critical": 0}
    for point in index["series"]:
        timestamp = point["timestamp"]
        current = demand(fleet[timestamp - 300])
        # Storage pressure is the saved allocation's assumed 20 GB per VM.
        current["storage"] = point["requested"] * 20
        projected = {r: coefficients[r] * point["forecast"] * (1 + BUFFER) for r in coefficients}
        projected["storage"] = current["storage"]
        pressure = {r: projected[r] / capacities[r] for r in capacities}
        bottleneck = max(pressure, key=pressure.get)
        peak = pressure[bottleneck]
        level = risk_level(peak)
        counts[level] += 1
        title = ("Review " + bottleneck + " expansion options" if level != "normal"
                 else "Capacity headroom is available")
        detail = (
            f"The next five-minute estimate uses {peak:.1%} of installed {bottleneck} capacity. "
            + ("Review the capacity plan and operating buffer." if level != "normal"
               else "Continue monitoring demand and revisit procurement plans as the trend changes.")
        )
        decisions[str(timestamp)] = dict(current=current, projected=projected, pressure=pressure,
                                        bottleneck=bottleneck, level=level, title=title, detail=detail)
    return dict(capacities=capacities, coefficients=coefficients, requestCeiling=ceiling,
                governingResource=governing, warningFraction=WARNING, safeFraction=SAFE,
                bufferFraction=BUFFER, horizonMinutes=5, decisions=decisions,
                calibration=dict(rows=len(training), firstTimestamp=start, lastTimestamp=end,
                                 quantile=0.95, method="95th percentile resource/request ratio on training targets"),
                signalCounts=counts,
                sourceHash=hashlib.sha256((root / "index.json").read_bytes()).hexdigest())


if __name__ == "__main__":
    output = Path("dashboard/public/pipeline/planning.json")
    report = Path("results/dashboard_planning.json")
    if output.exists() or report.exists():
        raise FileExistsError("Planning outputs already exist")
    planning = build()
    encoded = json.dumps(planning, separators=(",", ":"), allow_nan=False)
    output.write_text(encoded, encoding="utf-8")
    report.write_text(json.dumps({k: v for k, v in planning.items() if k != "decisions"}, indent=2),
                      encoding="utf-8")
    print(report.read_text())
