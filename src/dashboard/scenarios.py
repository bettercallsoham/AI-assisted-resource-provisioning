"""Train and export explicitly synthetic scheduled-event presentation scenarios."""
import argparse
import csv
import json
import math
import os
import sys
from pathlib import Path

import joblib
import numpy as np
cache = Path(__file__).resolve().parents[2] / "tmp" / "matplotlib"
cache.mkdir(parents=True, exist_ok=True)
os.environ["MPLCONFIGDIR"] = str(cache)
import shap
import torch
from sklearn.ensemble import RandomForestRegressor
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "allocation"))
from placement import place

WINDOW = 12
START = 1796342400
FEATURES = ["observed_load_fraction", "scheduled_current_fraction",
            "scheduled_next_fraction", "recent_change_fraction"]
RF_FEATURES = ["lstm_predicted_request_rate_req_s", "request_rate_simulated_req_per_s",
               "rolling_mean_req_s", "recent_change_req_s", "scheduled_next_req_s"]
PRESETS = {
    "spike": dict(label="Spike & Recovery",
                  durations=[12, 8, 20, 8, 12, 6, 10, 6, 12],
                  levels=[0.20, 1.10, 1.10, 0.30, 0.30, 0.90, 0.90, 0.25, 0.25],
                  names=["Quiet period", "Deadline ramp", "Sustained peak", "Recovery",
                         "Moderate demand", "Second ramp", "Second peak", "Recovery", "Quiet finish"]),
    "surge": dict(label="Sustained Surge",
                  durations=[12, 12, 40, 12, 12],
                  levels=[0.25, 1.05, 1.05, 0.35, 0.35],
                  names=["Quiet period", "Event ramp", "Sustained surge", "Recovery", "Stable finish"]),
}


class ScenarioLSTM(nn.Module):
    def __init__(self):
        super().__init__()
        self.lstm = nn.LSTM(len(FEATURES), 32, batch_first=True)
        self.output = nn.Linear(32, 1)

    def forward(self, x):
        sequence, _ = self.lstm(x)
        return self.output(sequence[:, -1]).squeeze(-1)


def score(actual, prediction):
    error = prediction - actual
    mse = float(np.mean(error ** 2))
    return dict(mae=float(np.mean(np.abs(error))), mse=mse, rmse=math.sqrt(mse),
                r2=float(1 - np.sum(error ** 2) / np.sum((actual - actual.mean()) ** 2)))


def make_windows(actual, planned):
    inputs = []
    for target in range(WINDOW, len(actual)):
        history = []
        for origin in range(target - WINDOW, target):
            change = actual[origin] - actual[origin-1] if origin else 0
            history.append([actual[origin], planned[origin], planned[origin+1], change])
        inputs.append(history)
    return np.array(inputs, dtype=np.float32)


def event(seed, preset=None, noise=0.01, steepness=1.5,
          duration_scale=1.0, peak_multiplier=1.0):
    rng = np.random.default_rng(seed)
    if preset:
        config = PRESETS[preset]
        durations = [max(2, round(value * duration_scale)) for value in config["durations"]]
        levels = [value * peak_multiplier if value > 0.6 else value for value in config["levels"]]
        names = config["names"]
    else:
        durations = rng.integers(6, 24, size=7).tolist()
        low = rng.uniform(0.1, 0.4)
        peak = rng.uniform(0.7, 1.4)
        middle = rng.uniform(0.2, 0.5)
        levels = [low, peak, peak, middle, rng.uniform(0.6, 1.2), middle, low]
        names = ["Quiet", "Ramp", "Peak", "Recovery", "Second ramp", "Recovery", "Quiet"]
        steepness = rng.uniform(0.7, 2.2)
        noise = rng.uniform(0.005, 0.025)
    planned = [levels[0]] * WINDOW
    phases = ["Warm-up"] * WINDOW
    previous = levels[0]
    for duration, level, name in zip(durations, levels, names):
        curve = np.linspace(0, 1, duration) ** steepness
        planned.extend((previous + (level - previous) * curve).tolist())
        phases.extend([name] * duration)
        previous = level
    planned = np.array(planned)
    actual = np.maximum(0, planned + np.clip(rng.normal(0, noise, len(planned)), -3 * noise, 3 * noise))
    # Schedule cues are an external advance plan. Actual future noise is withheld.
    return dict(x=make_windows(actual, planned), y=actual[WINDOW:],
                last=actual[WINDOW-1:-1], planned=planned[WINDOW:],
                phase=phases[WINDOW:], warmup=actual[:WINDOW],
                full_actual=actual, full_plan=planned)


def bank(first_seed, count):
    events = [event(seed) for seed in range(first_seed, first_seed + count)]
    return {name: np.concatenate([e[name] for e in events]) for name in ("x", "y", "last", "planned")}


def infer(model, x):
    model.eval()
    with torch.no_grad():
        return np.maximum(0, np.concatenate([
            model(torch.from_numpy(x[start:start+512])).numpy()
            for start in range(0, len(x), 512)
        ]).astype(float))


def rf_inputs(data, predictions, ceiling):
    return np.column_stack([
        predictions * ceiling, data["last"] * ceiling,
        data["x"][:, :, 0].mean(axis=1) * ceiling,
        data["x"][:, -1, 3] * ceiling, data["planned"] * ceiling,
    ])


def plot_summary(root):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    bundle = json.loads((root / "bundle.json").read_text())
    snapshots = list(bundle["snapshots"].values())
    values, contributions = [], []
    for snapshot in snapshots:
        by_name = {feature["name"]: feature for feature in snapshot["shap"]}
        values.append([by_name[name]["value"] for name in RF_FEATURES])
        contributions.append([by_name[name]["contribution"] for name in RF_FEATURES])
    if (root / "shap-summary.png").exists():
        raise FileExistsError(root / "shap-summary.png")
    shap.summary_plot(np.array(contributions), np.array(values),
                      feature_names=[name.replace("_", " ") for name in RF_FEATURES],
                      show=False, plot_size=(11, 5))
    plt.xlabel("Contribution to scenario VM-count estimate")
    plt.title("Scenario Random Forest explanations")
    plt.tight_layout()
    plt.savefig(root / "shap-summary.png", dpi=160, bbox_inches="tight")
    plt.close()


def train(output, ceiling):
    train_data = bank(1000, 120)
    validation = bank(2000, 24)
    test = bank(3000, 24)
    torch.manual_seed(42)
    torch.set_num_threads(3)
    torch.use_deterministic_algorithms(True)
    model = ScenarioLSTM()
    optimizer = torch.optim.Adam(model.parameters(), lr=0.002)
    x = torch.from_numpy(train_data["x"])
    y = torch.tensor(train_data["y"], dtype=torch.float32)
    generator = torch.Generator().manual_seed(42)
    best, best_epoch = float("inf"), 0
    history = []
    for epoch in range(1, 51):
        order = torch.randperm(len(x), generator=generator)
        model.train()
        for start in range(0, len(order), 256):
            indices = order[start:start+256]
            optimizer.zero_grad()
            loss = nn.functional.mse_loss(model(x[indices]), y[indices])
            loss.backward()
            optimizer.step()
        validation_mae = float(np.mean(np.abs(infer(model, validation["x"]) - validation["y"])))
        history.append(dict(epoch=epoch, validation_mae_fraction=validation_mae))
        if validation_mae < best:
            best, best_epoch = validation_mae, epoch
            best_state = {key: value.clone() for key, value in model.state_dict().items()}
        if epoch % 5 == 0:
            print(f"Scenario LSTM epoch {epoch}, validation MAE {validation_mae:.5f}", flush=True)
        if epoch - best_epoch >= 8:
            break
    model.load_state_dict(best_state)
    torch.save(dict(state_dict=best_state, feature_names=FEATURES, ceiling=ceiling,
                    best_epoch=best_epoch), "models/scenario_lstm.pt")
    # RF gets events the LSTM did not see during fitting.
    rf_training = bank(4000, 100)
    rf_validation = bank(5000, 20)
    rf_test = bank(6000, 24)
    datasets = {"train": rf_training, "validation": rf_validation, "test": rf_test}
    forecasts = {name: infer(model, data["x"]) for name, data in datasets.items()}
    matrices = {name: rf_inputs(data, forecasts[name], ceiling) for name, data in datasets.items()}
    labels = {name: np.ceil(data["y"] * ceiling / 70) for name, data in datasets.items()}
    best_rf, trials = float("inf"), []
    for leaf in (2, 10, 30):
        forest = RandomForestRegressor(n_estimators=160, min_samples_leaf=leaf,
                                       max_features=1.0, random_state=42, n_jobs=3)
        forest.fit(matrices["train"], labels["train"])
        metrics = score(labels["validation"], forest.predict(matrices["validation"]))
        trials.append(dict(leaf=leaf, metrics=metrics))
        if metrics["mae"] < best_rf:
            best_rf, selected = metrics["mae"], forest
    joblib.dump(dict(model=selected, feature_names=RF_FEATURES), "models/scenario_rf.joblib")
    prediction = infer(model, test["x"]) * ceiling
    lstm_metrics = {
        "scenario_lstm": score(test["y"] * ceiling, prediction),
        "last_value": score(test["y"] * ceiling, test["last"] * ceiling),
        "known_schedule_baseline": score(test["y"] * ceiling, test["planned"] * ceiling),
    }
    rf_prediction = selected.predict(matrices["test"])
    rf_metrics = {
        "random_forest": score(labels["test"], rf_prediction),
        "last_value_rule": score(labels["test"], np.ceil(rf_test["last"] * ceiling / 70)),
        "lstm_direct_rule": score(labels["test"], np.ceil(forecasts["test"] * ceiling / 70)),
        "rf_ceiling_for_allocation": score(labels["test"], np.ceil(rf_prediction)),
        "known_schedule_rule": score(labels["test"], np.ceil(rf_test["planned"] * ceiling / 70)),
    }
    report = dict(synthetic_only=True, lstm_metrics=lstm_metrics, rf_metrics=rf_metrics,
                  best_lstm_epoch=best_epoch, epochs_run=len(history), history=history,
                  rf_trials=trials, selected_rf_leaf=selected.min_samples_leaf,
                  lstm_test_rows=len(test["y"]), rf_test_rows=len(rf_test["y"]),
                  seed_groups=dict(lstm_train=[1000,1119], lstm_validation=[2000,2023],
                                   lstm_test=[3000,3023], rf_train=[4000,4099],
                                   rf_validation=[5000,5019], rf_test=[6000,6023]),
                  input_contract="Known scheduled intensity is supplied in advance. Future realized workload and noise are excluded.",
                  feature_names=FEATURES)
    (output / "metrics.json").write_text(json.dumps(report, indent=2))
    with (output / "test_predictions.csv").open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["actual_simulated_req_s", "lstm_forecast_req_s", "last_value_req_s", "schedule_req_s"])
        writer.writerows(zip(test["y"] * ceiling, prediction, test["last"] * ceiling, test["planned"] * ceiling))
    with (output / "rf_test_predictions.csv").open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["actual_rule_derived_vms", "rf_prediction", "last_value_rule", *RF_FEATURES])
        writer.writerows(zip(labels["test"], rf_prediction,
                             np.ceil(rf_test["last"] * ceiling / 70), *matrices["test"].T))
    return model, selected, report


def export(preset, seed, model, forest, report, original, planning,
           output_root=Path("dashboard/public/pipeline/scenarios"),
           noise=0.01, steepness=1.5, duration_scale=1.0, peak_multiplier=1.0):
    root = output_root / preset
    if root.exists():
        raise FileExistsError(root)
    root.mkdir(parents=True)
    data = event(seed, preset, noise, steepness, duration_scale, peak_multiplier)
    ceiling = planning["requestCeiling"]
    predicted = infer(model, data["x"]) * ceiling
    matrix = rf_inputs(data, predicted / ceiling, ceiling)
    vm_predictions = forest.predict(matrix)
    explanation = shap.TreeExplainer(forest, feature_perturbation="tree_path_dependent")(matrix)
    contributions = np.asarray(explanation.values)
    bases = np.asarray(explanation.base_values).reshape(-1)
    assert np.allclose(bases + contributions.sum(axis=1), vm_predictions, atol=1e-7)
    raw_capacities = [[float(host[key]) for key in (
        "cpu_mhz_capacity_synthetic", "memory_kb_capacity_synthetic",
        "network_kb_per_s_capacity_synthetic", "storage_gb_capacity_synthetic")]
        for host in original["hostCapacities"]]
    safe_capacities = [[value * 0.85 for value in host] for host in raw_capacities]
    series, snapshots, decisions = [], {}, {}
    coefficients = planning["coefficients"]
    max_additivity = 0
    for index in range(len(predicted)):
        timestamp = START + index * 300
        count = max(1, math.ceil(float(vm_predictions[index])))
        totals = [coefficients[r] * predicted[index] * 1.10 for r in ("cpu", "memory", "network")]
        weights = [[(0.5, 1, 1.5)[(i+r) % 3] for i in range(count)] for r in range(3)]
        demands = [[totals[r] * weights[r][i] / sum(weights[r]) for r in range(3)] + [20.0]
                   for i in range(count)]
        assignments, remaining = place(demands, safe_capacities)
        active = set(h for h in assignments.values() if h is not None)
        placed = sum(h is not None for h in assignments.values())
        point = dict(timestamp=timestamp, actual=float(data["y"][index] * ceiling),
                     forecast=float(predicted[index]), baseline=float(data["last"][index] * ceiling),
                     rf=float(vm_predictions[index]), target=int(np.ceil(data["y"][index] * ceiling / 70)),
                     requested=count, placed=placed, rejected=count-placed,
                     activeHosts=len(active), phase=data["phase"][index])
        series.append(point)
        hosts = []
        for host_index, host in enumerate(original["hostCapacities"]):
            usage = {f"after_{resource}_fraction":
                     (safe_capacities[host_index][r] - remaining[host_index][r]) / raw_capacities[host_index][r]
                     for r, resource in enumerate(("cpu_mhz", "memory_kb", "network_kb_s", "storage_gb"))}
            assert max(usage.values()) <= 0.85 + 1e-8
            hosts.append(dict(host_id=host["host_id"], **usage))
        snapshots[str(timestamp)] = dict(point=point, hosts=hosts,
            placements=[dict(synthetic_vm_id=i+1,
                             host_id=original["hostCapacities"][h]["host_id"] if h is not None else "",
                             status="placed" if h is not None else "capacity_rejected")
                        for i, h in assignments.items()],
            shap=sorted([dict(name=name, value=float(matrix[index,j]),
                              contribution=float(contributions[index,j]), base=float(bases[index]))
                         for j, name in enumerate(RF_FEATURES)],
                        key=lambda f: -abs(f["contribution"])))
        current = {r: coefficients[r] * data["last"][index] * ceiling for r in coefficients}
        current["storage"] = count * 20
        projected = dict(zip(("cpu", "memory", "network"), totals))
        projected["storage"] = count * 20
        pressure = {r: projected[r] / planning["capacities"][r] for r in projected}
        governing = max(pressure, key=pressure.get)
        peak = pressure[governing]
        level = "critical" if peak >= 0.85 else "warning" if peak >= 0.8 else "normal"
        title = "Capacity headroom is available"
        if level == "warning":
            title = f"Plan additional {governing} capacity"
        elif level == "critical":
            title = f"Capacity expansion review required for {governing}"
        decisions[str(timestamp)] = dict(current=current, projected=projected, pressure=pressure,
            bottleneck=governing, level=level, title=title,
            detail=f"The next five-minute estimate reaches {peak:.0%} of fixed {governing} capacity. " +
                   ("Review procurement options and prioritize critical workloads." if level != "normal"
                    else "Demand is within the operating buffer. Continue monitoring the scheduled event."))
        max_additivity = max(max_additivity, abs(bases[index] + contributions[index].sum() - vm_predictions[index]))
    levels = [decisions[str(p["timestamp"])]["level"] for p in series]
    assert levels[0] == levels[-1] == "normal"
    if peak_multiplier >= 1:
        assert "critical" in levels
    transitions = [dict(step=i, phase=series[i]["phase"], state=level)
                   for i, level in enumerate(levels) if i == 0 or levels[i-1] != level]
    bundle = dict(index=dict(series=series, hostCapacities=original["hostCapacities"],
                             rfMetrics=dict(metrics=report["rf_metrics"]),
                             lstmMetrics=dict(metrics=report["lstm_metrics"])),
                  planning={**{k:v for k,v in planning.items() if k != "decisions"}, "decisions":decisions},
                  snapshots=snapshots,
                  prelude=[dict(timestamp=START - (WINDOW-i)*300, actual=float(value*ceiling),
                                forecast=None) for i, value in enumerate(data["warmup"])],
                  scenario=dict(label=PRESETS[preset]["label"], seed=seed, noise=noise,
                                rampExponent=steepness, durationScale=duration_scale,
                                peakMultiplier=peak_multiplier,
                                phases=PRESETS[preset], transitions=transitions,
                                maxAdditivityError=float(max_additivity)))
    (root / "bundle.json").write_text(json.dumps(bundle, separators=(",", ":"), allow_nan=False))
    plot_summary(root)
    return dict(preset=preset, steps=len(series), transitions=transitions,
                max_forecast_fraction=float(max(predicted)/ceiling),
                total_rejected=sum(p["rejected"] for p in series), max_additivity=float(max_additivity))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-only", action="store_true")
    parser.add_argument("--output-root", type=Path, default=Path("dashboard/public/pipeline/scenarios"))
    parser.add_argument("--noise", type=float, default=0.01)
    parser.add_argument("--ramp-exponent", type=float, default=1.5)
    parser.add_argument("--duration-scale", type=float, default=1.0)
    parser.add_argument("--peak-multiplier", type=float, default=1.0)
    args = parser.parse_args()
    if not (0 <= args.noise <= 0.03 and 0.5 <= args.ramp_exponent <= 3 and
            0.5 <= args.duration_scale <= 2 and 0.75 <= args.peak_multiplier <= 1.2):
        parser.error("Scenario parameters are outside the supported bounds")
    if args.export_only:
        checkpoint = torch.load("models/scenario_lstm.pt", weights_only=True)
        model = ScenarioLSTM()
        model.load_state_dict(checkpoint["state_dict"])
        forest = joblib.load("models/scenario_rf.joblib")["model"]
        report = json.loads(Path("results/mvp_scenarios/metrics.json").read_text())
        original = json.loads(Path("dashboard/public/pipeline/index.json").read_text())
        planning = json.loads(Path("dashboard/public/pipeline/planning.json").read_text())
        summaries = [export(preset, seed, model, forest, report, original, planning,
                            args.output_root, args.noise, args.ramp_exponent,
                            args.duration_scale, args.peak_multiplier)
                     for preset, seed in (("spike", 8001), ("surge", 8002))]
        print(json.dumps(summaries, indent=2))
        return
    output = Path("results/mvp_scenarios")
    for path in (output, Path("models/scenario_lstm.pt"), Path("models/scenario_rf.joblib"),
                 args.output_root):
        if path.exists():
            raise FileExistsError(path)
    output.mkdir()
    original = json.loads(Path("dashboard/public/pipeline/index.json").read_text())
    planning = json.loads(Path("dashboard/public/pipeline/planning.json").read_text())
    model, forest, report = train(output, planning["requestCeiling"])
    summaries = [export(preset, seed, model, forest, report, original, planning,
                        args.output_root, args.noise, args.ramp_exponent,
                        args.duration_scale, args.peak_multiplier)
                 for preset, seed in (("spike", 8001), ("surge", 8002))]
    (output / "demo_verification.json").write_text(json.dumps(summaries, indent=2))
    print(json.dumps(dict(metrics=report["rf_metrics"], scenarios=summaries), indent=2))


if __name__ == "__main__":
    main()
