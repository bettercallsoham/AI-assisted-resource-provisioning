"""Explain the saved VM-count forest on every Phase 7 test forecast."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path

import joblib

cache_directory = Path(__file__).resolve().parents[2] / "tmp" / "matplotlib"
cache_directory.mkdir(parents=True, exist_ok=True)
os.environ["MPLCONFIGDIR"] = str(cache_directory)

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import shap
import sklearn


def run(model_path, predictions_path, output):
    if output.exists():
        raise FileExistsError(f"Explanation output already exists: {output}")
    artifact = joblib.load(model_path)
    model = artifact["model"]
    names = artifact["feature_names"]
    with predictions_path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    values = np.asarray([[float(row[name]) for name in names] for row in rows])
    predicted = model.predict(values)
    saved = np.asarray([float(row["rf_prediction"]) for row in rows])
    if not np.allclose(predicted, saved, rtol=1e-12, atol=1e-10):
        raise ValueError("Saved RF predictions differ from model inference")
    explainer = shap.TreeExplainer(
        model, feature_perturbation="tree_path_dependent", model_output="raw"
    )
    explanation = explainer(values, check_additivity=True)
    contributions = np.asarray(explanation.values, dtype=float)
    bases = np.asarray(explanation.base_values, dtype=float).reshape(-1)
    if contributions.shape != values.shape or len(bases) != len(rows):
        raise ValueError("Unexpected SHAP shape")
    reconstructed = bases + contributions.sum(axis=1)
    errors = np.abs(predicted - reconstructed)
    if not np.isfinite(contributions).all() or not np.allclose(
        predicted, reconstructed, rtol=1e-7, atol=1e-7
    ):
        raise ValueError("SHAP additivity check failed")
    importance = np.abs(contributions).mean(axis=0)
    ranking = np.argsort(-importance)
    total_importance = importance.sum()
    output.mkdir(parents=True)
    with (output / "feature_contributions.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["target_timestamp", "feature", "feature_value",
                         "shap_contribution_vms", "base_value_vms", "rf_prediction_vms"])
        for index, row in enumerate(rows):
            for feature_index, name in enumerate(names):
                writer.writerow([row["target_timestamp"], name, values[index, feature_index],
                                 contributions[index, feature_index], bases[index], predicted[index]])
    with (output / "feature_importance.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["feature", "mean_abs_shap_vms", "share_total_mean_abs_shap_percent"])
        for index in ranking:
            writer.writerow([names[index], importance[index], 100 * importance[index] / total_importance])
    with (output / "additivity_checks.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["target_timestamp", "base_value_vms", "sum_contributions_vms",
                         "reconstructed_prediction_vms", "rf_prediction_vms", "absolute_error_vms"])
        writer.writerows(zip([r["target_timestamp"] for r in rows], bases,
                             contributions.sum(axis=1), reconstructed, predicted, errors))
    # Representative decisions selected descriptively, after model evaluation.
    actual = np.asarray([float(row["actual_vm_count_rule_derived"]) for row in rows])
    selected = {}
    for label, index in [("first_test_forecast", 0), ("highest_rf_forecast", int(predicted.argmax())),
                         ("largest_absolute_error", int(np.abs(predicted - actual).argmax()))]:
        selected[label] = dict(
            target_timestamp=int(rows[index]["target_timestamp"]),
            actual_vm_count_rule_derived=float(actual[index]),
            rf_prediction=float(predicted[index]), base_value=float(bases[index]),
            placement_requested_vms=int(np.ceil(predicted[index])),
            contributions=[dict(feature=names[j], value=float(values[index, j]),
                                contribution_vms=float(contributions[index, j]))
                           for j in np.argsort(-np.abs(contributions[index]))]
        )
    (output / "selected_decisions.json").write_text(json.dumps(selected, indent=2), encoding="utf-8")
    labels = [name.replace("_", " ") for name in names]
    plt.rcParams.update({"font.size": 10})
    np.random.seed(42)
    shap.summary_plot(contributions, values, feature_names=labels, max_display=len(names),
                      show=False, plot_size=(12, 8))
    plt.title("VM-count Random Forest SHAP contributions")
    plt.xlabel("Contribution to predicted VM count")
    plt.tight_layout()
    plt.savefig(output / "summary.png", dpi=180, bbox_inches="tight")
    plt.close()
    report = dict(
        explained_rows=len(rows), feature_count=len(names),
        contribution_rows=len(rows) * len(names),
        max_additivity_absolute_error_vms=float(errors.max()),
        base_value_vms=float(bases[0]),
        method="TreeSHAP, tree_path_dependent, raw RF regression output",
        background="Training path counts stored in forest, with no test background fit",
        shap_version=shap.__version__, sklearn_version=sklearn.__version__,
        model_sha256=hashlib.sha256(model_path.read_bytes()).hexdigest(),
        input_sha256=hashlib.sha256(predictions_path.read_bytes()).hexdigest(),
        target_is_rule_derived=True,
        scope="Explains continuous RF output before ceiling to a requested integer VM count",
        interpretation="Correlated infrastructure and simulated workload features share attribution. Shares describe model attribution magnitude and do not measure causation or forecast accuracy.",
        ranked_features=[dict(feature=names[j], mean_abs_shap_vms=float(importance[j]),
                              share_percent=float(100 * importance[j] / total_importance))
                         for j in ranking]
    )
    (output / "manifest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=Path("models/rf_vm_count.joblib"))
    parser.add_argument("--predictions", type=Path, default=Path("results/rf/test_predictions.csv"))
    parser.add_argument("--output", type=Path, default=Path("results/shap"))
    args = parser.parse_args()
    print(json.dumps(run(args.model, args.predictions, args.output), indent=2))
