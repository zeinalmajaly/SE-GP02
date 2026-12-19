"""Evaluate both model candidates and report the selected model's test result.

Run from the repository root with ``python -m src.ml.evaluate``. Both
candidates use the documented training and validation partitions. Validation
metrics drive model selection; the held-out test partition is evaluated only
with the already-published selected pipeline.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path
import sys
from time import perf_counter
from typing import Any, Sequence

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)

from src.ml.preprocessing import OUTCOME_ORDER, RANDOM_SEED, stratified_split
from src.ml.train import (
    DEFAULT_DATASET_PATH,
    DEFAULT_MODEL_VERSION,
    DEFAULT_OUTPUT_DIR,
    SELECTION_RULE,
    TrainingError,
    _load_local_dataset,
    _make_model_pipeline,
    _resolve_metadata_path,
    _sha256_file,
)


class EvaluationError(RuntimeError):
    """Raised when evaluation inputs or output artifacts are invalid."""


def calculate_metrics(
    y_true: Sequence[str] | pd.Series,
    y_predicted: Sequence[str] | np.ndarray,
    *,
    labels: Sequence[str] = OUTCOME_ORDER,
) -> dict[str, Any]:
    """Calculate fixed-label-order classification metrics and full report."""
    ordered_labels = list(labels)
    if not ordered_labels or len(set(ordered_labels)) != len(ordered_labels):
        raise ValueError("labels must be a non-empty sequence of unique class names.")
    actual = list(y_true)
    predicted = list(y_predicted)
    if len(actual) != len(predicted) or not actual:
        raise ValueError("y_true and y_predicted must have the same non-zero length.")
    unknown_actual = sorted(set(actual) - set(ordered_labels))
    unknown_predicted = sorted(set(predicted) - set(ordered_labels))
    if unknown_actual or unknown_predicted:
        raise ValueError(
            f"Labels outside the configured class order; actual={unknown_actual}, "
            f"predicted={unknown_predicted}."
        )

    precision, recall, f1_values, support = precision_recall_fscore_support(
        actual,
        predicted,
        labels=ordered_labels,
        average=None,
        zero_division=0,
    )
    matrix = confusion_matrix(actual, predicted, labels=ordered_labels)
    report = classification_report(
        actual,
        predicted,
        labels=ordered_labels,
        target_names=ordered_labels,
        zero_division=0,
        output_dict=True,
    )
    per_class = {
        label: {
            "precision": float(precision[index]),
            "recall": float(recall[index]),
            "f1_score": float(f1_values[index]),
            "support": int(support[index]),
        }
        for index, label in enumerate(ordered_labels)
    }
    return {
        "accuracy": float(accuracy_score(actual, predicted)),
        "macro_f1": float(
            f1_score(actual, predicted, labels=ordered_labels, average="macro", zero_division=0)
        ),
        "weighted_f1": float(
            f1_score(actual, predicted, labels=ordered_labels, average="weighted", zero_division=0)
        ),
        "per_class": per_class,
        "dropout_recall": per_class.get("Dropout", {}).get("recall"),
        "confusion_matrix": matrix.astype(int).tolist(),
        "confusion_matrix_rows": "actual",
        "confusion_matrix_columns": "predicted",
        "class_order": ordered_labels,
        "classification_report": report,
        "samples": len(actual),
    }


def _evaluate_fitted_candidate(
    candidate_name: str,
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_validation: pd.DataFrame,
    y_validation: pd.Series,
) -> tuple[dict[str, Any], Any]:
    """Fit one fresh candidate on train only and time fit/prediction separately."""
    pipeline = _make_model_pipeline(candidate_name)
    start = perf_counter()
    pipeline.fit(X_train, y_train)
    training_seconds = perf_counter() - start
    start = perf_counter()
    predictions = pipeline.predict(X_validation)
    prediction_seconds = perf_counter() - start
    result = calculate_metrics(y_validation, predictions)
    result["training_time_seconds"] = training_seconds
    result["prediction_time_seconds"] = prediction_seconds
    result["prediction_time_seconds_per_sample"] = prediction_seconds / len(X_validation)
    result["training_rows"] = len(X_train)
    return result, pipeline


def _choose_model(validation_results: dict[str, dict[str, Any]]) -> str:
    """Apply the same documented validation-only selection rule as training."""
    candidates = ("logistic_regression", "random_forest")
    if set(validation_results) != set(candidates):
        raise EvaluationError(f"Expected validation results for {candidates}.")
    return max(
        candidates,
        key=lambda name: (
            validation_results[name]["macro_f1"],
            validation_results[name]["dropout_recall"],
            1 if name == "logistic_regression" else 0,
        ),
    )


def _svg_start(width: int, height: int, title: str) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title)}">',
        f"<title>{html.escape(title)}</title>",
        '<style>text{font-family:Arial,sans-serif;fill:#172b4d}.title{font-size:20px;font-weight:700}'
        '.axis{font-size:13px}.value{font-size:13px;font-weight:700}.legend{font-size:12px}</style>',
        f'<text x="{width / 2}" y="30" text-anchor="middle" class="title">{html.escape(title)}</text>',
    ]


def _write_confusion_svg(
    matrix: list[list[int]], labels: Sequence[str], title: str, path: Path
) -> None:
    width, height = 700, 500
    cell = 92
    left, top = 245, 105
    maximum = max((max(row) for row in matrix), default=1) or 1
    svg = _svg_start(width, height, title)
    svg.append(f'<text x="{left + cell * 1.5}" y="75" text-anchor="middle" class="axis">Predicted</text>')
    svg.append(f'<text x="45" y="{top + cell * 1.5}" text-anchor="middle" class="axis" transform="rotate(-90 45 {top + cell * 1.5})">Actual</text>')
    for column, label in enumerate(labels):
        x = left + column * cell + cell / 2
        svg.append(f'<text x="{x}" y="{top - 12}" text-anchor="middle" class="axis">{html.escape(label)}</text>')
    for row, label in enumerate(labels):
        y = top + row * cell + cell / 2 + 5
        svg.append(f'<text x="{left - 15}" y="{y}" text-anchor="end" class="axis">{html.escape(label)}</text>')
        for column, count in enumerate(matrix[row]):
            intensity = count / maximum
            pale = int(245 - 115 * intensity)
            color = f"#{pale - 20:02x}{pale - 5:02x}f5"
            x_cell = left + column * cell
            y_cell = top + row * cell
            svg.append(f'<rect x="{x_cell}" y="{y_cell}" width="{cell}" height="{cell}" fill="{color}" stroke="#ffffff" stroke-width="3"/>')
            svg.append(f'<text x="{x_cell + cell / 2}" y="{y_cell + cell / 2 + 5}" text-anchor="middle" class="value">{int(count)}</text>')
    svg.append("</svg>")
    path.write_text("\n".join(svg), encoding="utf-8")


def _write_class_distribution_svg(
    partitions: dict[str, dict[str, int]], labels: Sequence[str], path: Path
) -> None:
    width, height = 820, 460
    svg = _svg_start(width, height, "Target class distribution by split")
    colors = {"train": "#3268a8", "validation": "#49a078", "test": "#e39b3b"}
    max_count = max((value for split in partitions.values() for value in split.values()), default=1)
    chart_top, chart_height, chart_left = 90, 275, 95
    group_width = 210
    bar_width = 34
    for label_index, label in enumerate(labels):
        group_x = chart_left + label_index * 230
        svg.append(f'<text x="{group_x + 78}" y="{chart_top + chart_height + 25}" text-anchor="middle" class="axis">{html.escape(label)}</text>')
        for split_index, split_name in enumerate(("train", "validation", "test")):
            value = partitions[split_name][label]
            bar_height = chart_height * value / max_count
            x = group_x + split_index * 48
            y = chart_top + chart_height - bar_height
            svg.append(f'<rect x="{x}" y="{y:.1f}" width="{bar_width}" height="{bar_height:.1f}" fill="{colors[split_name]}"/>')
            svg.append(f'<text x="{x + bar_width / 2}" y="{y - 7:.1f}" text-anchor="middle" class="legend">{value}</text>')
    legend_y = 420
    for index, (name, color) in enumerate(colors.items()):
        x = 235 + index * 140
        svg.append(f'<rect x="{x}" y="{legend_y - 12}" width="14" height="14" fill="{color}"/>')
        svg.append(f'<text x="{x + 20}" y="{legend_y}" class="legend">{name.title()}</text>')
    svg.append("</svg>")
    path.write_text("\n".join(svg), encoding="utf-8")


def _write_model_comparison_svg(
    results: dict[str, dict[str, Any]], path: Path
) -> None:
    metric_names = ("accuracy", "macro_f1", "weighted_f1", "dropout_recall")
    pretty = ("Accuracy", "Macro-F1", "Weighted F1", "Dropout recall")
    colors = {"logistic_regression": "#3268a8", "random_forest": "#e39b3b"}
    width, height = 900, 510
    svg = _svg_start(width, height, "Validation model comparison")
    chart_left, chart_top, chart_height = 120, 90, 310
    chart_width = 720
    svg.append(f'<line x1="{chart_left}" y1="{chart_top + chart_height}" x2="{chart_left + chart_width}" y2="{chart_top + chart_height}" stroke="#60758a"/>')
    for tick in range(0, 6):
        value = tick / 5
        y = chart_top + chart_height * (1 - value)
        svg.append(f'<line x1="{chart_left}" y1="{y}" x2="{chart_left + chart_width}" y2="{y}" stroke="#e3e9ef"/>')
        svg.append(f'<text x="{chart_left - 12}" y="{y + 4}" text-anchor="end" class="legend">{value:.1f}</text>')
    group_width = chart_width / len(metric_names)
    for metric_index, (metric, title) in enumerate(zip(metric_names, pretty, strict=True)):
        center = chart_left + group_width * (metric_index + 0.5)
        svg.append(f'<text x="{center}" y="{chart_top + chart_height + 25}" text-anchor="middle" class="axis">{title}</text>')
        for model_index, model in enumerate(("logistic_regression", "random_forest")):
            value = float(results[model][metric])
            bar_height = chart_height * value
            x = center + (model_index - 0.5) * 58 - 20
            y = chart_top + chart_height - bar_height
            svg.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="40" height="{bar_height:.1f}" fill="{colors[model]}"/>')
            svg.append(f'<text x="{x + 20:.1f}" y="{y - 7:.1f}" text-anchor="middle" class="legend">{value:.3f}</text>')
    for index, (name, color) in enumerate(colors.items()):
        x = 345 + index * 205
        label = "Logistic Regression" if name == "logistic_regression" else "Random Forest"
        svg.append(f'<rect x="{x}" y="475" width="15" height="15" fill="{color}"/>')
        svg.append(f'<text x="{x + 22}" y="488" class="legend">{label}</text>')
    svg.append("</svg>")
    path.write_text("\n".join(svg), encoding="utf-8")


def write_evaluation_outputs(results: dict[str, Any], output_dir: Path) -> list[str]:
    """Write JSON, CSV tables/reports, and standalone SVG visualizations."""
    output_dir.mkdir(parents=True, exist_ok=True)
    comparison_rows = []
    for name, metrics in results["validation_candidates"].items():
        row = {
            "model": name,
            "accuracy": metrics["accuracy"],
            "macro_f1": metrics["macro_f1"],
            "weighted_f1": metrics["weighted_f1"],
            "dropout_precision": metrics["per_class"]["Dropout"]["precision"],
            "dropout_recall": metrics["per_class"]["Dropout"]["recall"],
            "dropout_f1": metrics["per_class"]["Dropout"]["f1_score"],
            "training_time_seconds": metrics["training_time_seconds"],
            "prediction_time_seconds": metrics["prediction_time_seconds"],
        }
        for label in results["class_order"]:
            row[f"{label.lower()}_precision"] = metrics["per_class"][label]["precision"]
            row[f"{label.lower()}_recall"] = metrics["per_class"][label]["recall"]
            row[f"{label.lower()}_f1"] = metrics["per_class"][label]["f1_score"]
        comparison_rows.append(row)
        (output_dir / f"classification_report_{name}.json").write_text(
            json.dumps(metrics["classification_report"], indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        _write_confusion_svg(
            metrics["confusion_matrix"],
            results["class_order"],
            f"{name.replace('_', ' ').title()} validation confusion matrix",
            output_dir / f"confusion_matrix_{name}_validation.svg",
        )
    final_test = results["final_test_selected_model"]
    (output_dir / "classification_report_final_test_selected.json").write_text(
        json.dumps(final_test["classification_report"], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    _write_confusion_svg(
        final_test["confusion_matrix"],
        results["class_order"],
        f"{results['selected_model']} final test confusion matrix",
        output_dir / "confusion_matrix_final_test_selected.svg",
    )

    with (output_dir / "model_comparison.csv").open("w", encoding="utf-8", newline="") as file_handle:
        writer = csv.DictWriter(file_handle, fieldnames=list(comparison_rows[0]))
        writer.writeheader()
        writer.writerows(comparison_rows)
    _write_class_distribution_svg(
        results["split_class_distributions"],
        results["class_order"],
        output_dir / "class_distribution.svg",
    )
    _write_model_comparison_svg(
        results["validation_candidates"], output_dir / "model_comparison.svg"
    )
    output_files = sorted(
        {path.name for path in output_dir.iterdir() if path.is_file()}
        | {"evaluation_results.json"}
    )
    results["output_files"] = output_files
    (output_dir / "evaluation_results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return output_files


def evaluate_published_model(
    *,
    dataset_path: Path = DEFAULT_DATASET_PATH,
    model_version_id: str = DEFAULT_MODEL_VERSION,
    model_root: Path = DEFAULT_OUTPUT_DIR,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Run validation comparisons and final test evaluation for a published model."""
    dataset_path = dataset_path.expanduser().resolve()
    model_root = model_root.expanduser().resolve()
    artifact_dir = model_root / model_version_id
    artifact_path = artifact_dir / "model.joblib"
    metadata_path = artifact_dir / "metadata.json"
    if not artifact_path.is_file() or not metadata_path.is_file():
        raise EvaluationError(f"Published artifact or metadata is missing under {artifact_dir}.")

    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise EvaluationError(f"Cannot read model metadata: {error}") from error
    if metadata.get("model_version_id") != model_version_id:
        raise EvaluationError("Requested model version does not match the metadata.")
    checksum = _sha256_file(artifact_path)
    if checksum != metadata.get("artifact_sha256"):
        raise EvaluationError("Published model artifact checksum does not match its metadata.")

    try:
        features, target, dataset_metadata = _load_local_dataset(dataset_path)
    except (TrainingError, OSError, ValueError) as error:
        raise EvaluationError(str(error)) from error
    if dataset_metadata["sha256"] != metadata.get("dataset_fingerprint", {}).get("value"):
        raise EvaluationError("Local dataset checksum differs from the dataset used to publish this model.")

    splits = stratified_split(features, target, random_state=RANDOM_SEED)
    validation_candidates: dict[str, dict[str, Any]] = {}
    for candidate_name in ("logistic_regression", "random_forest"):
        metrics, _pipeline = _evaluate_fitted_candidate(
            candidate_name,
            splits.X_train,
            splits.y_train,
            splits.X_validation,
            splits.y_validation,
        )
        validation_candidates[candidate_name] = metrics

    selected_candidate = _choose_model(validation_candidates)
    algorithm_by_candidate = {
        "logistic_regression": "LogisticRegression",
        "random_forest": "RandomForestClassifier",
    }
    if metadata.get("algorithm") != algorithm_by_candidate[selected_candidate]:
        raise EvaluationError(
            "Published algorithm does not match the selected model under the documented validation rule."
        )

    # The final test partition is opened only after validation has selected a
    # candidate and the registered artifact is confirmed to be that candidate.
    try:
        selected_pipeline = joblib.load(artifact_path)
    except Exception as error:
        raise EvaluationError(f"Cannot load the published model pipeline: {error}") from error
    start = perf_counter()
    test_predictions = selected_pipeline.predict(splits.X_test)
    test_prediction_seconds = perf_counter() - start
    final_test_metrics = calculate_metrics(splits.y_test, test_predictions)
    final_test_metrics["prediction_time_seconds"] = test_prediction_seconds
    final_test_metrics["prediction_time_seconds_per_sample"] = test_prediction_seconds / len(
        splits.X_test
    )

    split_class_distributions = {
        "train": {label: int((splits.y_train == label).sum()) for label in OUTCOME_ORDER},
        "validation": {label: int((splits.y_validation == label).sum()) for label in OUTCOME_ORDER},
        "test": {label: int((splits.y_test == label).sum()) for label in OUTCOME_ORDER},
    }
    results: dict[str, Any] = {
        "model_version_id": model_version_id,
        "dataset_source": dataset_metadata["source"],
        "dataset_sha256": dataset_metadata["sha256"],
        "random_seed": RANDOM_SEED,
        "split_proportions": {"train": 0.70, "validation": 0.15, "test": 0.15},
        "split_sizes": {name: sum(counts.values()) for name, counts in split_class_distributions.items()},
        "split_class_distributions": split_class_distributions,
        "class_order": list(OUTCOME_ORDER),
        "selection_rule": SELECTION_RULE,
        "selected_model": algorithm_by_candidate[selected_candidate],
        "validation_candidates": validation_candidates,
        "final_test_selected_model": final_test_metrics,
        "intended_use": metadata.get("intended_use"),
        "limitations": metadata.get("known_limitations", []),
        "artifact_sha256": checksum,
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
    }
    result_dir = output_dir or artifact_dir / "evaluation"
    results["output_dir"] = _resolve_metadata_path(result_dir)
    results["output_files"] = write_evaluation_outputs(results, result_dir)
    return results


def _argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Evaluate the published UCI student outcome model.")
    parser.add_argument("--input", type=Path, default=DEFAULT_DATASET_PATH, help="Local UCI CSV path.")
    parser.add_argument("--model-version", default=DEFAULT_MODEL_VERSION)
    parser.add_argument("--model-root", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--output-dir", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _argument_parser().parse_args(argv)
    try:
        results = evaluate_published_model(
            dataset_path=args.input,
            model_version_id=args.model_version,
            model_root=args.model_root,
            output_dir=args.output_dir,
        )
    except (EvaluationError, TrainingError, OSError, ValueError) as error:
        print(f"Evaluation failed: {error}", file=sys.stderr)
        return 1
    summary = {
        "model_version_id": results["model_version_id"],
        "selected_model": results["selected_model"],
        "validation_metrics": {
            name: {
                "accuracy": values["accuracy"],
                "macro_f1": values["macro_f1"],
                "weighted_f1": values["weighted_f1"],
                "dropout_recall": values["dropout_recall"],
            }
            for name, values in results["validation_candidates"].items()
        },
        "final_test_metrics": {
            name: results["final_test_selected_model"][name]
            for name in ("accuracy", "macro_f1", "weighted_f1", "dropout_recall")
        },
        "output_dir": results["output_dir"],
        "output_files": results["output_files"],
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
