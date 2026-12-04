"""Verify saved scenario inference, causal windows, placement and state changes."""
import json
import math
from pathlib import Path

import joblib
import numpy as np
import torch
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from scenarios import ScenarioLSTM, RF_FEATURES, WINDOW, bank, event, infer, make_windows, rf_inputs


def independent_metrics(actual, predicted):
    mse = float(mean_squared_error(actual, predicted))
    return dict(mae=float(mean_absolute_error(actual, predicted)), mse=mse,
                rmse=math.sqrt(mse), r2=float(r2_score(actual, predicted)))


def main():
    import csv
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    root = Path("results/mvp_scenarios")
    report = json.loads((root / "metrics.json").read_text())
    checkpoint = torch.load("models/scenario_lstm.pt", weights_only=True)
    model = ScenarioLSTM()
    model.load_state_dict(checkpoint["state_dict"])
    forest = joblib.load("models/scenario_rf.joblib")["model"]
    historical = json.loads(Path("dashboard/public/pipeline/planning.json").read_text())
    ceiling = historical["requestCeiling"]
    summaries = []
    figure, axes = plt.subplots(2, 1, figsize=(12, 8), sharey=True)
    for axis, (name, seed) in zip(axes, [("spike", 8001), ("surge", 8002)]):
        data = event(seed, name)
        again = event(seed, name)
        np.testing.assert_array_equal(data["x"], again["x"])
        target_index = WINDOW + 17
        changed = data["full_actual"].copy()
        changed[target_index:] += 2
        altered_inputs = make_windows(changed, data["full_plan"])
        np.testing.assert_array_equal(
            data["x"][:target_index-WINDOW+1], altered_inputs[:target_index-WINDOW+1])
        bundle = json.loads(Path(f"dashboard/public/pipeline/scenarios/{name}/bundle.json").read_text())
        series = bundle["index"]["series"]
        assert bundle["planning"]["requestCeiling"] == ceiling
        prediction = infer(model, data["x"]) * ceiling
        np.testing.assert_allclose(prediction, [p["forecast"] for p in series], atol=1e-5)
        matrix = rf_inputs(data, prediction / ceiling, ceiling)
        rf_prediction = forest.predict(matrix)
        np.testing.assert_allclose(rf_prediction, [p["rf"] for p in series], atol=1e-6)
        capacities = {
            h["host_id"]: [float(h[key]) for key in (
                "cpu_mhz_capacity_synthetic", "memory_kb_capacity_synthetic",
                "network_kb_per_s_capacity_synthetic", "storage_gb_capacity_synthetic")]
            for h in bundle["index"]["hostCapacities"]
        }
        states = []
        violations = 0
        for i, point in enumerate(series):
            snapshot = bundle["snapshots"][str(point["timestamp"])]
            decision = bundle["planning"]["decisions"][str(point["timestamp"])]
            assert point["requested"] == math.ceil(point["rf"])
            assert len(snapshot["placements"]) == point["requested"]
            assert len(set(vm["synthetic_vm_id"] for vm in snapshot["placements"])) == point["requested"]
            assert abs(snapshot["shap"][0]["base"] +
                       sum(f["contribution"] for f in snapshot["shap"]) - point["rf"]) < 1e-7
            peak = max(decision["pressure"].values())
            state = "critical" if peak >= .85 else "warning" if peak >= .8 else "normal"
            assert state == decision["level"]
            states.append(state)
            used = {host: np.zeros(4) for host in capacities}
            count = point["requested"]
            weights = np.array([[(.5, 1, 1.5)[(vm+r) % 3] for r in range(3)]
                                for vm in range(count)])
            totals = np.array([historical["coefficients"][r] * point["forecast"] * 1.1
                               for r in ("cpu", "memory", "network")])
            demands = weights / weights.sum(axis=0) * totals
            placed = 0
            for vm in snapshot["placements"]:
                if vm["status"] == "placed":
                    used[vm["host_id"]] += np.append(demands[vm["synthetic_vm_id"]-1], 20)
                    placed += 1
                else:
                    assert vm["status"] == "capacity_rejected" and not vm["host_id"]
            assert placed == point["placed"]
            assert count - placed == point["rejected"]
            assert sum(bool(np.any(value > 1e-8)) for value in used.values()) == point["activeHosts"]
            for host in snapshot["hosts"]:
                fractions = used[host["host_id"]] / capacities[host["host_id"]]
                violations += int(np.any(fractions > .85 + 1e-8))
                np.testing.assert_allclose(fractions, [
                    host["after_" + r + "_fraction"]
                    for r in ("cpu_mhz", "memory_kb", "network_kb_s", "storage_gb")
                ], atol=1e-12)
        assert states[0] == states[-1] == "normal" and "critical" in states
        assert violations == 0
        first_forecast_risk = next(i for i, p in enumerate(series) if p["forecast"] >= .8 * ceiling)
        first_actual_risk = next(i for i, p in enumerate(series) if p["actual"] >= .8 * ceiling)
        assert first_forecast_risk - 1 <= first_actual_risk
        summaries.append(dict(preset=name, steps=len(series), verified=True,
                              capacity_violations=violations,
                              normal_steps=states.count("normal"),
                              warning_steps=states.count("warning"),
                              critical_steps=states.count("critical"),
                              risk_forecast_target_step=first_forecast_risk,
                              risk_forecast_issue_step=first_forecast_risk-1,
                              actual_risk_step=first_actual_risk))
        axis.plot([p["actual"] for p in series], label="Actual simulated", color="#8c9aab")
        axis.plot(prediction, label="Trained scenario LSTM", color="#354f68")
        axis.axhline(ceiling, color="#855a32", linestyle="--", label="Fixed capacity")
        axis.axhspan(.8 * ceiling, ceiling, color="#e4b065", alpha=.12)
        axis.set(title=bundle["scenario"]["label"], xlabel="Five-minute observation", ylabel="Requests / second")
        axis.legend(loc="upper right", fontsize=8)
    with (root / "test_predictions.csv").open(newline="") as stream:
        saved = list(csv.DictReader(stream))
    actual = np.array([float(r["actual_simulated_req_s"]) for r in saved])
    predicted = np.array([float(r["lstm_forecast_req_s"]) for r in saved])
    heldout = bank(3000, 24)
    np.testing.assert_allclose(actual, heldout["y"] * ceiling)
    np.testing.assert_allclose(predicted, infer(model, heldout["x"]) * ceiling, atol=1e-5)
    for key, value in independent_metrics(actual, predicted).items():
        np.testing.assert_allclose(value, report["lstm_metrics"]["scenario_lstm"][key])
    with (root / "rf_test_predictions.csv").open(newline="") as stream:
        saved = list(csv.DictReader(stream))
    actual = np.array([float(r["actual_rule_derived_vms"]) for r in saved])
    matrix = np.array([[float(r[key]) for key in RF_FEATURES] for r in saved])
    predicted = forest.predict(matrix)
    for key, value in independent_metrics(actual, predicted).items():
        np.testing.assert_allclose(value, report["rf_metrics"]["random_forest"][key])
    audit = dict(scenarios=summaries, metrics_recomputed=True, causal_windows_verified=True,
                 models_reloaded=True)
    target = root / "verification.json"
    if target.exists():
        assert json.loads(target.read_text()) == audit
    else:
        target.write_text(json.dumps(audit, indent=2))
    if not (root / "forecast_validation.png").exists():
        figure.tight_layout()
        figure.savefig(root / "forecast_validation.png", dpi=160)
    plt.close(figure)
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
