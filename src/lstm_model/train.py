"""Train and evaluate a PyTorch LSTM on Phase 5's frozen chronological split."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from pathlib import Path

import numpy as np
import torch
from torch import nn


SEED = 42
HIDDEN_SIZE = 32
BATCH_SIZE = 64
MAX_EPOCHS = 60
PATIENCE = 8
LEARNING_RATE = 0.001
WEIGHT_DECAY = 0.0001


class WorkloadLSTM(nn.Module):
    def __init__(self, feature_count: int, hidden_size: int = HIDDEN_SIZE) -> None:
        super().__init__()
        self.lstm = nn.LSTM(input_size=feature_count, hidden_size=hidden_size, batch_first=True)
        self.output = nn.Linear(hidden_size, 1)

    def forward(self, features: torch.Tensor) -> torch.Tensor:
        sequence, _ = self.lstm(features)
        return self.output(sequence[:, -1, :]).squeeze(-1)


def load_split(path: Path, window_columns: list[str], window: int, feature_count: int) -> dict:
    with path.open("r", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {
            "origin_timestamp_seconds", "target_timestamp_seconds",
            "target_request_rate_simulated_req_per_s", "target_request_rate_scaled",
            "baseline_last_value_req_per_s", "baseline_trailing_12_mean_req_per_s",
            *window_columns,
        }
        if required.difference(reader.fieldnames or ()):
            raise ValueError(f"{path}: missing expected feature columns")
        rows = list(reader)
    x = np.asarray([[float(row[name]) for name in window_columns] for row in rows], dtype=np.float32)
    x = x.reshape(-1, window, feature_count)
    y = np.asarray([float(row["target_request_rate_scaled"]) for row in rows], dtype=np.float32)
    raw = np.asarray([float(row["target_request_rate_simulated_req_per_s"]) for row in rows], dtype=np.float64)
    last = np.asarray([float(row["baseline_last_value_req_per_s"]) for row in rows], dtype=np.float64)
    mean = np.asarray([float(row["baseline_trailing_12_mean_req_per_s"]) for row in rows], dtype=np.float64)
    origins = np.asarray([int(row["origin_timestamp_seconds"]) for row in rows], dtype=np.int64)
    targets = np.asarray([int(row["target_timestamp_seconds"]) for row in rows], dtype=np.int64)
    if not (np.isfinite(x).all() and np.isfinite(y).all() and np.isfinite(raw).all() and
            np.isfinite(last).all() and np.isfinite(mean).all()):
        raise ValueError(f"{path}: nonfinite model data")
    if np.any(targets - origins != 300) or np.any(np.diff(targets) != 300):
        raise ValueError(f"{path}: invalid time alignment")
    return {"x": x, "y": y, "raw": raw, "last": last, "mean": mean,
            "origins": origins, "targets": targets}


def metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    error = predicted - actual
    mse = float(np.mean(error ** 2))
    denominator = float(np.sum((actual - np.mean(actual)) ** 2))
    return {
        "mae": float(np.mean(np.abs(error))),
        "mse": mse,
        "rmse": math.sqrt(mse),
        "r2": float(1 - np.sum(error ** 2) / denominator) if denominator > 0 else float("nan"),
    }


def predict_scaled(model: WorkloadLSTM, values: np.ndarray) -> np.ndarray:
    model.eval()
    chunks = []
    with torch.no_grad():
        for start in range(0, len(values), 512):
            chunks.append(model(torch.from_numpy(values[start:start + 512])).numpy())
    return np.concatenate(chunks).astype(np.float64)


def run(features_dir: Path, models_dir: Path, results_dir: Path) -> dict:
    if models_dir.exists() or results_dir.exists():
        raise FileExistsError("Refusing to overwrite an existing root models/ or results/ directory")
    manifest_path = features_dir / "manifest.json"
    manifest_bytes = manifest_path.read_bytes()
    feature_manifest = json.loads(manifest_bytes)
    window = int(feature_manifest["window_steps"])
    feature_count = len(feature_manifest["lstm_feature_order"])
    columns = feature_manifest["window_column_order"]
    data = {name: load_split(features_dir / f"{name}.csv", columns, window, feature_count)
            for name in ("train", "validation", "test")}
    for name, segment in data.items():
        if len(segment["x"]) != feature_manifest["segments"][name]["examples"]:
            raise ValueError(f"{name} split row count differs from manifest")
    if not (data["train"]["targets"][-1] < data["validation"]["targets"][0] <
            data["validation"]["targets"][-1] < data["test"]["targets"][0]):
        raise ValueError("Chronological split boundaries overlap")
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    torch.set_num_threads(min(4, torch.get_num_threads()))
    torch.use_deterministic_algorithms(True)
    model = WorkloadLSTM(feature_count)
    optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
    loss_function = nn.MSELoss()
    x_train = torch.from_numpy(data["train"]["x"])
    y_train = torch.from_numpy(data["train"]["y"])
    x_validation = torch.from_numpy(data["validation"]["x"])
    y_validation = torch.from_numpy(data["validation"]["y"])
    history = []
    best_loss = math.inf
    best_epoch = 0
    best_state = None
    for epoch in range(1, MAX_EPOCHS + 1):
        model.train()
        weighted_loss = 0.0
        # Chronological mini-batches; never shuffle time-series examples.
        for start in range(0, len(x_train), BATCH_SIZE):
            xb = x_train[start:start + BATCH_SIZE]
            yb = y_train[start:start + BATCH_SIZE]
            optimizer.zero_grad(set_to_none=True)
            loss = loss_function(model(xb), yb)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            weighted_loss += float(loss.item()) * len(xb)
        model.eval()
        with torch.no_grad():
            val_loss = float(loss_function(model(x_validation), y_validation).item())
        train_loss = weighted_loss / len(x_train)
        history.append((epoch, train_loss, val_loss))
        print(f"epoch {epoch:02d}: train_mse_scaled={train_loss:.6f} val_mse_scaled={val_loss:.6f}", flush=True)
        if val_loss < best_loss - 1e-7:
            best_loss = val_loss
            best_epoch = epoch
            best_state = {name: value.detach().clone() for name, value in model.state_dict().items()}
        elif epoch - best_epoch >= PATIENCE:
            break
    if best_state is None:
        raise RuntimeError("No valid model checkpoint was selected")
    model.load_state_dict(best_state)
    target_scaler = feature_manifest["target_scaler_training_only"]
    predicted_scaled = predict_scaled(model, data["test"]["x"])
    prediction = np.maximum(0.0, predicted_scaled * target_scaler["std"] + target_scaler["mean"])
    actual = data["test"]["raw"]
    if not np.isfinite(prediction).all():
        raise ValueError("LSTM produced nonfinite test predictions")
    scores = {
        "lstm": metrics(actual, prediction),
        "naive_last_value": metrics(actual, data["test"]["last"]),
        "naive_trailing_12_mean": metrics(actual, data["test"]["mean"]),
    }
    best_baseline = min(("naive_last_value", "naive_trailing_12_mean"), key=lambda name: scores[name]["mae"])
    models_dir.mkdir(parents=True)
    results_dir.mkdir(parents=True)
    model_path = models_dir / "lstm_workload.pt"
    torch.save(best_state, model_path)
    model_info = {
        "model": "PyTorch single-layer LSTM plus linear output",
        "torch_version": torch.__version__,
        "numpy_version": np.__version__,
        "device": "cpu",
        "feature_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "feature_order": feature_manifest["lstm_feature_order"],
        "input_shape": [window, feature_count],
        "hidden_size": HIDDEN_SIZE,
        "seed": SEED,
        "batch_size": BATCH_SIZE,
        "learning_rate": LEARNING_RATE,
        "weight_decay": WEIGHT_DECAY,
        "max_epochs": MAX_EPOCHS,
        "patience": PATIENCE,
        "epochs_run": len(history),
        "best_epoch": best_epoch,
        "best_validation_mse_scaled": best_loss,
        "feature_scalers_training_only": feature_manifest["feature_scalers_training_only"],
        "target_scaler_training_only": target_scaler,
        "negative_predictions_clamped_to_zero": True,
        "target_is_simulated": True,
    }
    (models_dir / "lstm_metadata.json").write_text(json.dumps(model_info, indent=2) + "\n", encoding="utf-8")
    with (results_dir / "lstm_training_history.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("epoch", "train_mse_scaled", "validation_mse_scaled"))
        writer.writerows(history)
    with (results_dir / "lstm_test_predictions.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("origin_timestamp_seconds", "target_timestamp_seconds", "actual_request_rate_simulated_req_per_s",
                         "lstm_predicted_request_rate_req_per_s", "naive_last_value_req_per_s", "naive_trailing_12_mean_req_per_s"))
        for index in range(len(actual)):
            writer.writerow((data["test"]["origins"][index], data["test"]["targets"][index], actual[index],
                             prediction[index], data["test"]["last"][index], data["test"]["mean"][index]))
    report = {
        "target": "next five-minute fleet request rate, simulated from real Bitbrains CPU/network telemetry",
        "target_unit": "simulated req/s",
        "test_rows": len(actual),
        "test_first_timestamp_seconds": int(data["test"]["targets"][0]),
        "test_last_timestamp_seconds": int(data["test"]["targets"][-1]),
        "epochs_run": len(history),
        "best_epoch": best_epoch,
        "metrics": scores,
        "best_baseline_by_mae": best_baseline,
        "mae_improvement_vs_best_baseline_percent": 100 * (scores[best_baseline]["mae"] - scores["lstm"]["mae"]) / scores[best_baseline]["mae"],
        "model_path": str(model_path),
        "test_predictions_path": str(results_dir / "lstm_test_predictions.csv"),
        "all_scores_are_on_synthetic_target": True,
    }
    (results_dir / "lstm_metrics.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train and evaluate the Phase 6 LSTM")
    parser.add_argument("--features", type=Path, default=Path("data/processed/features"))
    parser.add_argument("--models", type=Path, default=Path("models"))
    parser.add_argument("--results", type=Path, default=Path("results"))
    args = parser.parse_args()
    print(json.dumps(run(args.features, args.models, args.results), indent=2))
