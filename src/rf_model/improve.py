"""Versioned temporal RF experiment selected exclusively by training-period CV."""
import csv
import hashlib
import json
import math
import sys
from pathlib import Path

import joblib
import numpy as np
import sklearn
import torch
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import ParameterGrid, TimeSeriesSplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lstm_model"))
from train import WorkloadLSTM, load_split, metrics, predict_scaled


def read_rows(path):
    with Path(path).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def temporal_features(rows, fleet, forecasts, manifest):
    contexts = manifest["rf_origin_feature_order"]
    features = []
    for row, forecast in zip(rows, forecasts):
        timestamp = int(row["target_timestamp_seconds"])
        # The latest observation is one interval before the target.
        history = [fleet[timestamp - 300 * step] for step in range(12, 0, -1)]
        rates = np.array([float(h["request_rate_simulated_req_per_s"]) for h in history])
        origin = history[-1]
        values = {"lstm_forecast_req_s": float(forecast)}
        values.update({name: float(origin[name]) for name in contexts})
        for lag in range(1, 13):
            values[f"request_lag_{lag}_req_s"] = float(rates[-lag])
        for window in (3, 6, 12):
            segment = rates[-window:]
            values[f"rolling_{window}_mean_req_s"] = float(segment.mean())
            values[f"rolling_{window}_std_req_s"] = float(segment.std())
            values[f"rolling_{window}_range_req_s"] = float(np.ptp(segment))
            values[f"rolling_{window}_slope_req_s"] = float((segment[-1] - segment[0]) / (window - 1))
        for lag in (1, 2, 3, 6, 11):
            values[f"change_{lag}_vm_units"] = float((rates[-1] - rates[-1-lag]) / 70)
        values["lstm_change_vm_units"] = float((forecast - rates[-1]) / 70)
        values["cpu_fraction"] = float(origin["cpu_usage_mhz_real_sum"]) / max(
            float(origin["cpu_capacity_provisioned_mhz_real_sum"]), 1)
        values["memory_fraction"] = float(origin["memory_usage_kb_real_sum"]) / max(
            float(origin["memory_capacity_provisioned_kb_real_sum"]), 1)
        values["hour_sin"] = math.sin(2 * math.pi * (timestamp - 300) / 86400)
        values["hour_cos"] = math.cos(2 * math.pi * (timestamp - 300) / 86400)
        features.append(values)
    names = list(features[0])
    matrix = np.array([[record[name] for name in names] for record in features])
    return matrix, names


def expanding_forecasts(data, manifest):
    means = np.array([manifest["feature_scalers_training_only"][name]["mean"]
                      for name in manifest["lstm_feature_order"]])
    stds = np.array([manifest["feature_scalers_training_only"][name]["std"]
                     for name in manifest["lstm_feature_order"]])
    raw_x = data["x"].astype(np.float64) * stds + means
    forecasts = np.full(len(raw_x), np.nan)
    folds = []
    for start, end in ((2000, 3300), (3300, 4600), (4600, len(raw_x))):
        local_mean = raw_x[:start].mean(axis=(0, 1))
        local_std = raw_x[:start].std(axis=(0, 1))
        local_std[local_std == 0] = 1
        normalized = ((raw_x[:end] - local_mean) / local_std).astype(np.float32)
        scale = float(data["raw"][:start].std())
        delta = torch.tensor((data["raw"][:start] - data["last"][:start]) / scale,
                             dtype=torch.float32)
        torch.manual_seed(42)
        model = WorkloadLSTM(raw_x.shape[-1], 16)
        torch.nn.init.zeros_(model.output.weight)
        torch.nn.init.zeros_(model.output.bias)
        optimizer = torch.optim.AdamW(model.parameters(), lr=0.001)
        for _ in range(11):
            model.train()
            for index in range(0, start, 128):
                batch = slice(index, index + 128)
                optimizer.zero_grad()
                loss = torch.nn.functional.smooth_l1_loss(
                    model(torch.from_numpy(normalized[:start][batch])), delta[batch], beta=0.05)
                loss.backward()
                optimizer.step()
        forecasts[start:end] = np.maximum(
            0, data["last"][start:end] + scale * predict_scaled(model, normalized[start:end]))
        folds.append(dict(fit_last_target=int(data["targets"][start-1]),
                          forecast_first_target=int(data["targets"][start]),
                          forecast_last_target=int(data["targets"][end-1])))
        print(f"Generated causal workload features {start}:{end}", flush=True)
    return forecasts, folds


def anchor(data, forecast, name):
    if name == "last_workload":
        return data["last"] / 70
    if name == "lstm_workload":
        return forecast / 70
    return np.zeros(len(forecast))


def main():
    output = Path("results/rf_temporal_v2")
    model_path = Path("models/rf_vm_count_temporal_v2.joblib")
    if output.exists() or model_path.exists():
        raise FileExistsError("RF v2 experiment already exists")
    directory = Path("data/processed/features")
    manifest = json.loads((directory / "manifest.json").read_text())
    fleet = {int(row["timestamp_seconds"]): row
             for row in read_rows("data/synthetic/fleet_timeseries.csv")}
    data = {}
    rows = {}
    for name in ("train", "validation", "test"):
        data[name] = load_split(directory / f"{name}.csv", manifest["window_column_order"],
                                12, len(manifest["lstm_feature_order"]))
        rows[name] = read_rows(directory / f"{name}.csv")
    torch.set_num_threads(3)
    torch.use_deterministic_algorithms(True)
    forecasts = {}
    forecasts["train"], upstream_folds = expanding_forecasts(data["train"], manifest)
    saved = torch.load("models/lstm_residual.pt", weights_only=True)
    upstream = WorkloadLSTM(saved["feature_count"], saved["hidden_size"])
    upstream.load_state_dict(saved["state_dict"])
    for name in ("validation", "test"):
        forecasts[name] = np.maximum(
            0, data[name]["last"] + saved["residual_scale"] * predict_scaled(upstream, data[name]["x"]))
    inputs = {}
    labels = {}
    names = None
    for name in data:
        inputs[name], names = temporal_features(rows[name], fleet, forecasts[name], manifest)
        labels[name] = np.array([int(row["target_required_vm_count_rule_derived"]) for row in rows[name]])
    x = inputs["train"][2000:]
    y = labels["train"][2000:]
    split = list(TimeSeriesSplit(n_splits=3, test_size=600, gap=12).split(x))
    configurations = list(ParameterGrid(dict(
        min_samples_leaf=[2, 10, 30], max_depth=[8, None], max_features=[0.5, 1.0])))
    trials = []
    best_mae = float("inf")
    for strategy in ("absolute", "last_workload", "lstm_workload"):
        base = anchor(data["train"], forecasts["train"], strategy)[2000:]
        for parameters in configurations:
            scores = []
            for fit, holdout in split:
                forest = RandomForestRegressor(
                    n_estimators=160, random_state=42, n_jobs=3, **parameters)
                forest.fit(x[fit], (y - base)[fit])
                prediction = np.maximum(0, base[holdout] + forest.predict(x[holdout]))
                scores.append(metrics(y[holdout], prediction))
            cv_mae = float(np.mean([score["mae"] for score in scores]))
            trial = dict(strategy=strategy, parameters=parameters, cv_mean_mae=cv_mae,
                         fold_metrics=scores)
            trials.append(trial)
            if cv_mae < best_mae:
                best_mae, best_trial = cv_mae, trial
            print(f"{len(trials)}/36 strategy={strategy} CV MAE={cv_mae:.4f}", flush=True)
    strategy = best_trial["strategy"]
    base = anchor(data["train"], forecasts["train"], strategy)[2000:]
    forest = RandomForestRegressor(n_estimators=160, random_state=42, n_jobs=3,
                                   **best_trial["parameters"])
    forest.fit(x, y - base)
    reports = {}
    output.mkdir()
    for name in ("validation", "test"):
        base = anchor(data[name], forecasts[name], strategy)
        prediction = np.maximum(0, base + forest.predict(inputs[name]))
        last = np.ceil(data[name]["last"] / 70)
        mean = np.ceil(data[name]["mean"] / 70)
        direct = np.ceil(forecasts[name] / 70)
        reports[name] = dict(
            temporal_rf=metrics(labels[name], prediction),
            last_value_rule=metrics(labels[name], last),
            trailing_mean_rule=metrics(labels[name], mean),
            lstm_direct_rule=metrics(labels[name], direct),
        )
        with (output / f"{name}_predictions.csv").open("x", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["target_timestamp", "actual_vm_count_rule_derived", "prediction",
                             "anchor", "last_value_rule", "trailing_mean_rule", "lstm_direct_rule", *names])
            writer.writerows(zip(data[name]["targets"], labels[name], prediction, base,
                                 last, mean, direct, *inputs[name].T))
    cv_boundaries = [
        dict(fit_examples=len(fit), validation_examples=len(holdout),
             fit_last_target=int(data["train"]["targets"][2000 + fit[-1]]),
             validation_first_target=int(data["train"]["targets"][2000 + holdout[0]]),
             validation_last_target=int(data["train"]["targets"][2000 + holdout[-1]]))
        for fit, holdout in split
    ]
    artifact = dict(model=forest, feature_names=names, anchor=strategy,
                    formulation="prediction = anchor + RandomForest correction, clipped at zero",
                    training_feature_sha256=hashlib.sha256(x.tobytes()).hexdigest())
    joblib.dump(artifact, model_path)
    report = dict(
        selected_by="mean training-period expanding CV MAE only",
        best_trial=best_trial, all_trials=trials, cv_boundaries=cv_boundaries,
        upstream_folds=upstream_folds, feature_names=names, feature_count=len(names),
        training_rows=len(y), validation_rows=len(labels["validation"]),
        test_rows=len(labels["test"]), metrics=reports,
        sklearn_version=sklearn.__version__,
        formulation=artifact["formulation"], anchor=strategy,
        target_is_rule_derived=True,
        limitations="Upstream architecture was previously selected on shared validation data. The historical test period was inspected in earlier development. Scores on this period are exploratory.",
    )
    (output / "metrics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(dict(best=best_trial, metrics=reports), indent=2))


if __name__ == "__main__":
    main()
