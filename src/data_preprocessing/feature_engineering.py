"""Causal fleet windows and chronological splits for LSTM and RF stages.

All training targets are simulated or rule-derived, as named in the columns.
Scalers use training data only. The RF origin context contains no future row.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path


WINDOW = 12  # 60 minutes of five-minute observations
TRAIN_FRACTION = 0.70
VALIDATION_FRACTION = 0.15
STEP_SECONDS = 300
LSTM_FEATURES = (
    "request_rate_simulated_req_per_s",
    "cpu_usage_mhz_real_sum",
    "memory_usage_kb_real_sum",
    "network_received_kb_per_s_real_sum",
    "network_transmitted_kb_per_s_real_sum",
    "response_latency_simulated_weighted_ms",
    "observed_vm_rows",
)
RF_ORIGIN_FEATURES = (
    "request_rate_simulated_req_per_s",
    "response_latency_simulated_weighted_ms",
    "observed_vm_rows",
    "cpu_usage_mhz_real_sum",
    "cpu_capacity_provisioned_mhz_real_sum",
    "memory_usage_kb_real_sum",
    "memory_capacity_provisioned_kb_real_sum",
    "disk_read_kb_per_s_real_sum",
    "disk_write_kb_per_s_real_sum",
    "network_received_kb_per_s_real_sum",
    "network_transmitted_kb_per_s_real_sum",
)
TARGET = "request_rate_simulated_req_per_s"
LABEL = "required_vm_count_rule_derived"
BASE_COLUMNS = (
    "origin_timestamp_seconds",
    "target_timestamp_seconds",
    "target_request_rate_simulated_req_per_s",
    "target_request_rate_scaled",
    "target_required_vm_count_rule_derived",
    "baseline_last_value_req_per_s",
    "baseline_trailing_12_mean_req_per_s",
)
WINDOW_COLUMNS = tuple(f"x_{step:02d}_{feature}" for step in range(WINDOW) for feature in LSTM_FEATURES)
RF_COLUMNS = tuple(f"rf_origin_{feature}" for feature in RF_ORIGIN_FEATURES)
OUTPUT_COLUMNS = (*BASE_COLUMNS, *WINDOW_COLUMNS, *RF_COLUMNS)


def utc(seconds: int) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace("+00:00", "Z")


def load_fleet(source: Path) -> list[dict]:
    with source.open("r", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"timestamp_seconds", TARGET, LABEL, *LSTM_FEATURES, *RF_ORIGIN_FEATURES}
        missing = required.difference(reader.fieldnames or ())
        if missing:
            raise ValueError(f"Fleet CSV is missing columns: {sorted(missing)}")
        rows = []
        for raw in reader:
            row = {name: float(raw[name]) for name in required.difference({"timestamp_seconds", LABEL})}
            if any(not math.isfinite(value) or value < 0 for value in row.values()):
                raise ValueError("Fleet CSV has negative or nonfinite feature values")
            row["timestamp_seconds"] = int(raw["timestamp_seconds"])
            row[LABEL] = int(raw[LABEL])
            if row[LABEL] != math.ceil(row[TARGET] / 70.0):
                raise ValueError("Fleet VM-count label differs from the disclosed rule")
            if rows and row["timestamp_seconds"] - rows[-1]["timestamp_seconds"] != STEP_SECONDS:
                raise ValueError("Fleet series is not a complete, ordered five-minute grid")
            rows.append(row)
    if len(rows) <= WINDOW:
        raise ValueError("Fleet series is too short for the configured window")
    return rows


def scaler(values: list[float]) -> dict[str, float]:
    mean = statistics.fmean(values)
    std = statistics.pstdev(values)
    return {"mean": mean, "std": std if std > 0 else 1.0, "constant": std == 0}


def run(source: Path, output_dir: Path) -> dict:
    if output_dir.exists():
        raise FileExistsError(f"Refusing to overwrite existing feature output: {output_dir}")
    rows = load_fleet(source)
    examples = len(rows) - WINDOW
    train_count = int(examples * TRAIN_FRACTION)
    validation_count = int(examples * VALIDATION_FRACTION)
    test_count = examples - train_count - validation_count
    if min(train_count, validation_count, test_count) == 0:
        raise ValueError("Chronological split produced an empty segment")
    # Last train target is WINDOW + train_count - 1; the latest train input
    # is one row earlier. Fit each feature once per unique training input time.
    last_train_input_index = WINDOW + train_count - 2
    feature_scalers = {
        name: scaler([row[name] for row in rows[:last_train_input_index + 1]])
        for name in LSTM_FEATURES
    }
    target_scaler = scaler([row[TARGET] for row in rows[WINDOW:WINDOW + train_count]])
    output_dir.mkdir(parents=True)
    segments = (
        ("train", 0, train_count),
        ("validation", train_count, train_count + validation_count),
        ("test", train_count + validation_count, examples),
    )
    segment_info = {}
    for name, start, end in segments:
        path = output_dir / f"{name}.csv"
        with path.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(OUTPUT_COLUMNS)
            for example_index in range(start, end):
                target_index = WINDOW + example_index
                history = rows[target_index - WINDOW:target_index]
                origin = history[-1]
                target = rows[target_index]
                scaled_window = [
                    (observation[feature] - feature_scalers[feature]["mean"]) / feature_scalers[feature]["std"]
                    for observation in history for feature in LSTM_FEATURES
                ]
                writer.writerow((
                    origin["timestamp_seconds"], target["timestamp_seconds"],
                    target[TARGET], (target[TARGET] - target_scaler["mean"]) / target_scaler["std"],
                    target[LABEL], origin[TARGET],
                    statistics.fmean(observation[TARGET] for observation in history),
                    *scaled_window, *(origin[feature] for feature in RF_ORIGIN_FEATURES),
                ))
        first_target = rows[WINDOW + start]["timestamp_seconds"]
        last_target = rows[WINDOW + end - 1]["timestamp_seconds"]
        segment_info[name] = {
            "examples": end - start,
            "first_target_utc": utc(first_target),
            "last_target_utc": utc(last_target),
            "first_target_timestamp_seconds": first_target,
            "last_target_timestamp_seconds": last_target,
        }
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest = {
        "source": str(source),
        "source_sha256": digest,
        "source_rows": len(rows),
        "window_steps": WINDOW,
        "step_seconds": STEP_SECONDS,
        "lstm_shape_per_example": [WINDOW, len(LSTM_FEATURES)],
        "lstm_feature_order": list(LSTM_FEATURES),
        "rf_origin_feature_order": list(RF_ORIGIN_FEATURES),
        "window_column_order": list(WINDOW_COLUMNS),
        "output_columns": list(OUTPUT_COLUMNS),
        "split_method": "chronological by target timestamp; no shuffle; prior-segment history permitted for validation/test inputs",
        "feature_scaler_fit_last_utc": utc(rows[last_train_input_index]["timestamp_seconds"]),
        "target_scaler_fit_last_utc": utc(rows[WINDOW + train_count - 1]["timestamp_seconds"]),
        "feature_scalers_training_only": feature_scalers,
        "target_scaler_training_only": target_scaler,
        "segments": segment_info,
        "targets_are_simulated_or_rule_derived": True,
        "future_target_rate_is_not_an_rf_feature": True,
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build causal, chronological fleet model features")
    parser.add_argument("--source", type=Path, default=Path("data/synthetic/fleet_timeseries.csv"))
    parser.add_argument("--output", type=Path, default=Path("data/processed/features"))
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.output), indent=2))
