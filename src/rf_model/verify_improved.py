"""Recompute versioned RF scores and check feature causality from saved files."""
import csv
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from improve import read_rows, temporal_features


def scores(actual, predicted):
    mse = mean_squared_error(actual, predicted)
    return dict(mae=float(mean_absolute_error(actual, predicted)), mse=float(mse),
                rmse=float(np.sqrt(mse)), r2=float(r2_score(actual, predicted)))


def main():
    root = Path("results/rf_temporal_v2")
    report = json.loads((root / "metrics.json").read_text())
    artifact = joblib.load("models/rf_vm_count_temporal_v2.joblib")
    verified = {}
    for split in ("validation", "test"):
        rows = read_rows(root / f"{split}_predictions.csv")
        x = np.array([[float(row[name]) for name in artifact["feature_names"]] for row in rows])
        base = np.array([float(row["anchor"]) for row in rows])
        actual = np.array([float(row["actual_vm_count_rule_derived"]) for row in rows])
        predicted = np.maximum(0, base + artifact["model"].predict(x))
        np.testing.assert_allclose(predicted, [float(row["prediction"]) for row in rows],
                                   rtol=1e-12, atol=1e-10)
        metric = scores(actual, predicted)
        for name, value in metric.items():
            np.testing.assert_allclose(value, report["metrics"][split]["temporal_rf"][name])
        verified[split] = dict(rows=len(rows), metrics=metric,
                               ceiling_for_allocation_metrics=scores(actual, np.ceil(predicted)))
    manifest = json.loads(Path("data/processed/features/manifest.json").read_text())
    fleet = {int(row["timestamp_seconds"]): row
             for row in read_rows("data/synthetic/fleet_timeseries.csv")}
    test_row = read_rows("data/processed/features/test.csv")[0]
    timestamp = int(test_row["target_timestamp_seconds"])
    first, _ = temporal_features([test_row], fleet, [3000.0], manifest)
    # Changing an unavailable target observation must not affect current features.
    fleet[timestamp] = {name: "999999" for name in fleet[timestamp]}
    changed, _ = temporal_features([test_row], fleet, [3000.0], manifest)
    np.testing.assert_array_equal(first, changed)
    for fold in report["cv_boundaries"]:
        assert fold["fit_last_target"] < fold["validation_first_target"]
        assert fold["validation_first_target"] - fold["fit_last_target"] == 13 * 300
    training = read_rows("data/processed/features/train.csv")[2000:]
    cv_baselines = []
    for fold in report["cv_boundaries"]:
        segment = [row for row in training if fold["validation_first_target"] <=
                   int(row["target_timestamp_seconds"]) <= fold["validation_last_target"]]
        actual = np.array([float(row["target_required_vm_count_rule_derived"]) for row in segment])
        baseline = np.ceil(np.array([float(row["baseline_last_value_req_per_s"]) for row in segment]) / 70)
        cv_baselines.append(scores(actual, baseline))
    audit = dict(verified=verified, feature_causality_check=True, cv_gap_steps=12,
                 model_reloaded=True, cv_last_value_rule_metrics=cv_baselines)
    (root / "verification.json").write_text(json.dumps(audit, indent=2))
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
