"""Verify every exported dashboard decision against its pipeline source files."""
import csv
import json
import math
from pathlib import Path


def rows(path):
    with Path(path).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def main():
    root = Path("dashboard/public/pipeline")
    index = json.loads((root / "index.json").read_text())
    forecasts = {int(r["target_timestamp_seconds"]): r
                 for r in rows("results/lstm_residual/predictions.csv")}
    rf = {int(r["target_timestamp"]): r for r in rows("results/rf/test_predictions.csv")}
    fleet = {int(r["timestamp_seconds"]): r
             for r in rows("data/synthetic/fleet_timeseries.csv")}
    counts = {"snapshots": 0, "host_rows": 0, "placement_rows": 0, "shap_rows": 0}
    for point in index["series"]:
        timestamp = point["timestamp"]
        saved = json.loads((root / "snapshots" / f"{timestamp}.json").read_text())
        assert saved["point"] == point
        assert point["actual"] == float(forecasts[timestamp]["actual_simulated_req_s"])
        assert point["forecast"] == float(forecasts[timestamp]["residual_lstm"])
        assert point["rf"] == float(rf[timestamp]["rf_prediction"])
        assert point["target"] == int(rf[timestamp]["actual_vm_count_rule_derived"])
        assert point["requested"] == math.ceil(point["rf"])
        for key, value in saved["origin"].items():
            assert value == float(fleet[timestamp - 300][key])
        assert len(saved["hosts"]) == 128
        assert len(saved["shap"]) == 12
        assert len(saved["placements"]) == point["requested"]
        placed = [p for p in saved["placements"] if p["status"] == "placed"]
        assert len(placed) == point["placed"]
        assert len({p["host_id"] for p in placed}) == point["activeHosts"]
        assert abs(saved["shap"][0]["base"] +
                   sum(f["contribution"] for f in saved["shap"]) - point["rf"]) < 1e-7
        for host in saved["hosts"]:
            for resource in ("cpu_mhz", "memory_kb", "network_kb_s", "storage_gb"):
                value = host["after_" + resource + "_fraction"]
                assert -1e-8 <= value <= 0.85 + 1e-8
        counts["snapshots"] += 1
        counts["host_rows"] += len(saved["hosts"])
        counts["placement_rows"] += len(saved["placements"])
        counts["shap_rows"] += len(saved["shap"])
    report = {"verified": True, **counts}
    Path("results/dashboard_verification.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
