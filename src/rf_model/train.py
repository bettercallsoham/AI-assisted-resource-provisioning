"""Train VM-count regression with expanding-window LSTM forecast features."""
import csv
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import sklearn
import torch
from sklearn.ensemble import RandomForestRegressor

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lstm_model"))
from train import WorkloadLSTM, load_split, metrics, predict_scaled


def main():
    output = Path("results/rf")
    model_path = Path("models/rf_vm_count.joblib")
    if output.exists() or model_path.exists():
        raise FileExistsError("RF outputs already exist")
    directory = Path("data/processed/features")
    manifest = json.loads((directory / "manifest.json").read_text())
    names = manifest["lstm_feature_order"]
    datasets = {}
    contexts = {}
    labels = {}
    for name in ("train", "validation", "test"):
        path = directory / f"{name}.csv"
        datasets[name] = load_split(path, manifest["window_column_order"], 12, len(names))
        with path.open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        contexts[name] = np.array([[float(row[f"rf_origin_{feature}"])
                                   for feature in manifest["rf_origin_feature_order"]] for row in rows])
        labels[name] = np.array([int(row["target_required_vm_count_rule_derived"]) for row in rows])
    torch.set_num_threads(3)
    torch.use_deterministic_algorithms(True)
    training = datasets["train"]
    forecast = np.full(len(training["raw"]), np.nan)
    folds = []
    # Undo Phase 5 scaling before fitting prefix-only scalers for each fold.
    means = np.array([manifest["feature_scalers_training_only"][f]["mean"] for f in names])
    stds = np.array([manifest["feature_scalers_training_only"][f]["std"] for f in names])
    raw_x = training["x"].astype(np.float64) * stds + means
    for start, end in ((2000, 3300), (3300, 4600), (4600, 6040)):
        local_mean = raw_x[:start].mean(axis=(0, 1))
        local_std = raw_x[:start].std(axis=(0, 1))
        local_std[local_std == 0] = 1
        x = ((raw_x[:end] - local_mean) / local_std).astype(np.float32)
        scale = float(training["raw"][:start].std())
        delta = torch.tensor((training["raw"][:start] - training["last"][:start]) / scale, dtype=torch.float32)
        torch.manual_seed(42)
        model = WorkloadLSTM(len(names), 16)
        torch.nn.init.zeros_(model.output.weight)
        torch.nn.init.zeros_(model.output.bias)
        optimizer = torch.optim.AdamW(model.parameters(), lr=0.001)
        for epoch in range(11):
            model.train()
            for index in range(0, start, 128):
                batch = slice(index, index + 128)
                optimizer.zero_grad()
                loss = torch.nn.functional.smooth_l1_loss(
                    model(torch.from_numpy(x[:start][batch])), delta[batch], beta=0.05)
                loss.backward()
                optimizer.step()
        forecast[start:end] = np.maximum(0, training["last"][start:end] +
                                         scale * predict_scaled(model, x[start:end]))
        folds.append(dict(fit_examples=start, forecast_start=start, forecast_end_exclusive=end,
                          fit_last_target=int(training["targets"][start - 1]),
                          forecast_first_target=int(training["targets"][start])))
        print(f"Completed expanding LSTM fold {start}:{end}", flush=True)
    checkpoint = torch.load("models/lstm_residual.pt", weights_only=True)
    model = WorkloadLSTM(checkpoint["feature_count"], checkpoint["hidden_size"])
    model.load_state_dict(checkpoint["state_dict"])
    forecasts = {"train": forecast}
    for name in ("validation", "test"):
        data = datasets[name]
        forecasts[name] = np.maximum(0, data["last"] + checkpoint["residual_scale"] *
                                     predict_scaled(model, data["x"]))
    inputs = {name: np.column_stack([forecasts[name], contexts[name]]) for name in datasets}
    x_train = inputs["train"][2000:]
    y_train = labels["train"][2000:]
    trials = []
    best_mae = float("inf")
    for leaf in (2, 8, 20):
        forest = RandomForestRegressor(n_estimators=300, min_samples_leaf=leaf,
                                       max_features=0.8, random_state=42, n_jobs=3)
        forest.fit(x_train, y_train)
        score = metrics(labels["validation"], forest.predict(inputs["validation"]))
        trials.append(dict(min_samples_leaf=leaf, validation_metrics=score))
        if score["mae"] < best_mae:
            best_mae = score["mae"]
            best = forest
    output.mkdir()
    feature_names = ["lstm_predicted_request_rate_req_s", *manifest["rf_origin_feature_order"]]
    joblib.dump(dict(model=best, feature_names=feature_names), model_path)
    predictions = best.predict(inputs["test"])
    scores = {"random_forest": metrics(labels["test"], predictions),
              "last_value_rule": metrics(labels["test"], np.ceil(datasets["test"]["last"] / 70)),
              "trailing_mean_rule": metrics(labels["test"], np.ceil(datasets["test"]["mean"] / 70)),
              "lstm_direct_rule": metrics(labels["test"], np.ceil(forecasts["test"] / 70))}
    with (output / "test_predictions.csv").open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["target_timestamp", "actual_vm_count_rule_derived", "rf_prediction",
                         "last_value_rule", "trailing_mean_rule", *feature_names])
        writer.writerows(zip(datasets["test"]["targets"], labels["test"], predictions,
                             np.ceil(datasets["test"]["last"] / 70),
                             np.ceil(datasets["test"]["mean"] / 70), *inputs["test"].T))
    report = dict(train_examples=len(y_train), test_examples=len(predictions), folds=folds,
                  trials=trials, metrics=scores, sklearn_version=sklearn.__version__,
                  target_is_rule_derived=True,
                  limitation="LSTM configuration and checkpoint were selected using the shared validation period. Test period was previously inspected during LSTM redesign.")
    (output / "metrics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == "__main__":
    main()
