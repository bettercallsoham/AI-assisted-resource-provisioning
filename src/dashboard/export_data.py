"""Export aligned saved pipeline artifacts for the local React dashboard."""
import csv
import hashlib
import json
import shutil
from collections import defaultdict
from pathlib import Path


def read_csv(path):
    with Path(path).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def keyed(path, key):
    rows = read_csv(path)
    result = {int(row[key]): row for row in rows}
    if len(rows) != len(result):
        raise ValueError(f"Duplicate timestamps in {path}")
    return result


def write_json(path, value):
    path.write_text(json.dumps(value, separators=(",", ":"), allow_nan=False), encoding="utf-8")


def main():
    output = Path("dashboard/public/pipeline")
    if output.exists():
        raise FileExistsError("Dashboard export already exists")
    forecast = keyed("results/lstm_residual/predictions.csv", "target_timestamp_seconds")
    rf = keyed("results/rf/test_predictions.csv", "target_timestamp")
    summary = keyed("results/placement/snapshot_summary.csv", "target_timestamp")
    fleet = keyed("data/synthetic/fleet_timeseries.csv", "timestamp_seconds")
    contributions = defaultdict(list)
    host_usage = defaultdict(list)
    placements = defaultdict(list)
    for row in read_csv("results/shap/feature_contributions.csv"):
        contributions[int(row["target_timestamp"])].append({
            "name": row["feature"], "value": float(row["feature_value"]),
            "contribution": float(row["shap_contribution_vms"]),
            "base": float(row["base_value_vms"]),
        })
    for row in read_csv("results/placement/host_utilization.csv"):
        host_usage[int(row["target_timestamp"])].append({
            key: value if key == "host_id" else float(value)
            for key, value in row.items() if key != "target_timestamp"
        })
    for row in read_csv("results/placement/vm_placements.csv"):
        placements[int(row["target_timestamp"])].append({
            key: value if key in ("host_id", "status") else float(value)
            for key, value in row.items() if key != "target_timestamp"
        })
    timestamps = sorted(forecast)
    if not (set(timestamps) == set(rf) == set(summary) == set(contributions) ==
            set(host_usage) == set(placements)):
        raise ValueError("Pipeline result timestamps do not align")
    series = []
    snapshots = output / "snapshots"
    snapshots.mkdir(parents=True)
    for timestamp in timestamps:
        f, r, s = forecast[timestamp], rf[timestamp], summary[timestamp]
        origin = fleet[timestamp - 300]
        actual = float(f["actual_simulated_req_s"])
        if actual != float(fleet[timestamp]["request_rate_simulated_req_per_s"]):
            raise ValueError("Forecast actual differs from fleet target")
        if abs(float(f["residual_lstm"]) - float(r["lstm_predicted_request_rate_req_s"])) > 1e-7:
            raise ValueError("RF and LSTM forecast mismatch")
        if abs(sum(x["contribution"] for x in contributions[timestamp]) +
               contributions[timestamp][0]["base"] - float(r["rf_prediction"])) > 1e-7:
            raise ValueError("SHAP reconstruction mismatch")
        point = dict(timestamp=timestamp, actual=actual, forecast=float(f["residual_lstm"]),
                     baseline=float(f["last_value"]), rf=float(r["rf_prediction"]),
                     target=int(r["actual_vm_count_rule_derived"]),
                     requested=int(s["requested_vms"]), placed=int(s["placed_vms"]),
                     rejected=int(s["rejected_vms"]), activeHosts=int(s["active_hosts"]))
        series.append(point)
        write_json(snapshots / f"{timestamp}.json", dict(
            point=point, origin={k: float(v) for k, v in origin.items() if k != "timestamp_utc"},
            hosts=host_usage[timestamp], placements=placements[timestamp],
            shap=sorted(contributions[timestamp], key=lambda x: -abs(x["contribution"])),
        ))
    hosts = read_csv("data/synthetic/hosts_synthetic.csv")
    write_json(output / "index.json", dict(
        series=series, hostCapacities=hosts,
        lstmMetrics=json.loads(Path("results/lstm_residual/metrics.json").read_text()),
        rfMetrics=json.loads(Path("results/rf/metrics.json").read_text()),
        placementMetrics=json.loads(Path("results/placement/metrics.json").read_text()),
        shapManifest=json.loads(Path("results/shap/manifest.json").read_text()),
    ))
    shutil.copyfile("results/shap/summary.png", output / "shap-summary.png")
    sources = [
        "results/lstm_residual/predictions.csv", "results/rf/test_predictions.csv",
        "results/placement/snapshot_summary.csv", "results/placement/host_utilization.csv",
        "results/placement/vm_placements.csv", "results/shap/feature_contributions.csv",
    ]
    report = dict(snapshots=len(timestamps), host_rows=sum(map(len, host_usage.values())),
                  placement_rows=sum(map(len, placements.values())),
                  shap_rows=sum(map(len, contributions.values())),
                  bytes=sum(p.stat().st_size for p in output.rglob("*") if p.is_file()),
                  source_sha256={p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in sources})
    report_path = Path("results/dashboard_export.json")
    if report_path.exists():
        raise FileExistsError(report_path)
    write_json(report_path, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
