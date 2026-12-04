"""Predict the change from persistence. Select size and Huber loss on validation."""
import csv
import json
from pathlib import Path

import numpy as np
import torch
from train import WorkloadLSTM, load_split, metrics, predict_scaled


def main():
    directory = Path("data/processed/features")
    manifest = json.loads((directory / "manifest.json").read_text())
    scaler = manifest["target_scaler_training_only"]["std"]
    model_path = Path("models/lstm_residual.pt")
    output = Path("results/lstm_residual")
    if model_path.exists() or output.exists():
        raise FileExistsError("The retraining artifacts already exist")

    def split(name):
        return load_split(directory / f"{name}.csv", manifest["window_column_order"],
                          manifest["window_steps"], len(manifest["lstm_feature_order"]))

    def forecast(model, data):
        return np.maximum(0, data["last"] + scaler * predict_scaled(model, data["x"]))

    train, val = split("train"), split("validation")
    x = torch.from_numpy(train["x"])
    delta = torch.tensor((train["raw"] - train["last"]) / scaler, dtype=torch.float32)
    torch.set_num_threads(3)
    torch.use_deterministic_algorithms(True)
    best = float("inf")
    trials = []
    for size, beta in [(16, 0.05), (32, 0.15), (32, 0.4)]:
        torch.manual_seed(42)
        model = WorkloadLSTM(x.shape[-1], size)
        torch.nn.init.zeros_(model.output.weight)
        torch.nn.init.zeros_(model.output.bias)
        optimizer = torch.optim.AdamW(model.parameters(), lr=0.001)
        trial_best = float("inf")
        for epoch in range(1, 61):
            model.train()
            for start in range(0, len(x), 128):
                batch = slice(start, start + 128)
                optimizer.zero_grad()
                loss = torch.nn.functional.smooth_l1_loss(model(x[batch]), delta[batch], beta=beta)
                loss.backward()
                optimizer.step()
            mae = metrics(val["raw"], forecast(model, val))["mae"]
            if mae < trial_best:
                trial_best, best_epoch = mae, epoch
            if mae < best:
                best = mae
                checkpoint = dict(hidden_size=size, beta=beta, epoch=epoch,
                                  feature_count=x.shape[-1], residual_scale=scaler,
                                  state_dict={k: v.clone() for k, v in model.state_dict().items()})
            if epoch - best_epoch >= 10:
                break
        trials.append(dict(hidden_size=size, beta=beta, validation_mae=trial_best,
                           best_epoch=best_epoch, epochs_run=epoch))
        print(trials[-1], flush=True)
    torch.save(checkpoint, model_path)
    saved = torch.load(model_path, weights_only=True)
    model = WorkloadLSTM(saved["feature_count"], saved["hidden_size"])
    model.load_state_dict(saved["state_dict"])
    test = split("test")
    predicted = forecast(model, test)
    scores = {name: metrics(test["raw"], values) for name, values in
              [("residual_lstm", predicted), ("last_value", test["last"]), ("trailing_mean", test["mean"])]}
    output.mkdir()
    with (output / "predictions.csv").open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["target_timestamp_seconds", "actual_simulated_req_s", "residual_lstm", "last_value", "trailing_mean"])
        writer.writerows(zip(test["targets"], test["raw"], predicted, test["last"], test["mean"]))
    report = dict(trials=trials, selected_validation_mae=best, test_rows=len(predicted), metrics=scores)
    (output / "metrics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == "__main__":
    main()
