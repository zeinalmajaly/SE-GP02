"""Global multiclass SHAP feature importance for a registered model version."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np
import pandas as pd

from src.db.database import PROJECT_ROOT, get_connection
from src.ml.explain import (
    EXPLANATION_METHOD,
    ExplanationError,
    _class_values,
    _load_background,
    _transformed_feature_mapping,
)
from src.ml.predictor import _artifact_file, _load_registered_model
from src.ml.preprocessing import FEATURE_COLUMNS, OUTCOME_ORDER, validate_feature_frame
from src.ml.train import DEFAULT_DATASET_PATH, _load_local_dataset
from src.ml.preprocessing import RANDOM_SEED, stratified_split


DEFAULT_MODEL_VERSION = "student-outcome-v0.2.0"
RESULTS_SUBDIR = Path("explainability") / "results"


class GlobalImportanceError(RuntimeError):
    """Raised when global importance cannot be calculated or exported."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file_handle:
        for block in iter(lambda: file_handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _global_shap_array(values: Any, row_count: int, feature_count: int) -> np.ndarray:
    """Normalize SHAP multiclass output to (rows, transformed features, classes)."""
    if isinstance(values, list):
        if len(values) != len(OUTCOME_ORDER):
            raise GlobalImportanceError("SHAP returned an incompatible multiclass output list.")
        arrays = [np.asarray(item, dtype=float) for item in values]
        if any(array.shape != (row_count, feature_count) for array in arrays):
            raise GlobalImportanceError("SHAP returned misaligned class attribution arrays.")
        result = np.stack(arrays, axis=2)
    else:
        result = np.asarray(values, dtype=float)
        if result.shape != (row_count, feature_count, len(OUTCOME_ORDER)):
            raise GlobalImportanceError("SHAP returned an incompatible multiclass attribution shape.")
    if not np.isfinite(result).all():
        raise GlobalImportanceError("SHAP returned non-finite global attributions.")
    return result


def calculate_global_importance(
    *,
    model: Any,
    model_version_id: str,
    model_artifact_sha256: str,
    evaluation_features: pd.DataFrame,
    evaluation_details: dict[str, Any],
    background: pd.DataFrame,
    background_id: str,
) -> dict[str, Any]:
    """Calculate class-wise and equal-class global mean absolute SHAP values.

    SHAP columns are first summed (signed) to their original allowlisted input
    feature, then absolute-valued and averaged over evaluation rows. The overall
    score is the arithmetic mean of the three per-class scores, so class
    prevalence does not weight the summary.
    """
    try:
        evaluated = validate_feature_frame(evaluation_features).reset_index(drop=True)
        background_rows = validate_feature_frame(background).reset_index(drop=True)
    except (TypeError, ValueError) as error:
        raise GlobalImportanceError(f"Global importance features are invalid: {error}") from error
    if evaluated.empty:
        raise GlobalImportanceError("The evaluation cohort must contain at least one row.")
    if len(background_rows) != 100:
        raise GlobalImportanceError("The SHAP background must contain exactly 100 rows.")
    if model is None:
        raise GlobalImportanceError("A fitted model is required.")
    if not hasattr(model, "named_steps") or not {"preprocessor", "classifier"}.issubset(model.named_steps):
        raise GlobalImportanceError("The registered model pipeline is incompatible with global SHAP.")
    classifier = model.named_steps["classifier"]
    preprocessor = model.named_steps["preprocessor"]
    if classifier.__class__.__name__ != "RandomForestClassifier":
        raise GlobalImportanceError(
            "Global Tree SHAP is configured for the v0.2.0 RandomForestClassifier."
        )
    classes = tuple(str(value) for value in getattr(classifier, "classes_", ()))
    if classes != tuple(OUTCOME_ORDER):
        raise GlobalImportanceError("Model class order is incompatible with the configured outcome order.")

    try:
        import shap

        transformed = preprocessor.transform(evaluated)
        transformed_background = preprocessor.transform(background_rows)
        transformed_names, source_names = _transformed_feature_mapping(preprocessor)
        if transformed.shape[1] != len(transformed_names):
            raise GlobalImportanceError("Transformed feature names do not align with model input columns.")
        explainer = shap.TreeExplainer(
            classifier,
            data=transformed_background,
            feature_perturbation="interventional",
            model_output="probability",
            feature_names=transformed_names,
        )
        raw_values = explainer.shap_values(transformed, check_additivity=False)
    except GlobalImportanceError:
        raise
    except Exception as error:
        raise GlobalImportanceError(f"SHAP could not calculate global importance: {error}") from error

    shap_values = _global_shap_array(raw_values, len(evaluated), len(transformed_names))
    per_class: dict[str, dict[str, float]] = {}
    for class_index, class_name in enumerate(OUTCOME_ORDER):
        grouped = np.zeros((len(evaluated), len(FEATURE_COLUMNS)), dtype=float)
        feature_index = {name: index for index, name in enumerate(FEATURE_COLUMNS)}
        for transformed_index, source_name in enumerate(source_names):
            grouped[:, feature_index[source_name]] += shap_values[:, transformed_index, class_index]
        mean_absolute = np.mean(np.abs(grouped), axis=0)
        per_class[class_name] = {
            feature_name: float(mean_absolute[index])
            for index, feature_name in enumerate(FEATURE_COLUMNS)
        }

    features = []
    for feature_name in FEATURE_COLUMNS:
        class_scores = {outcome: per_class[outcome][feature_name] for outcome in OUTCOME_ORDER}
        features.append(
            {
                "feature_name": feature_name,
                "mean_absolute_contribution": float(
                    sum(class_scores.values()) / len(OUTCOME_ORDER)
                ),
                "by_outcome": class_scores,
            }
        )
    features.sort(key=lambda item: (-item["mean_absolute_contribution"], item["feature_name"]))
    for rank, item in enumerate(features, start=1):
        item["rank"] = rank

    return {
        "model_version_id": model_version_id,
        "model_artifact_sha256": model_artifact_sha256,
        "method": EXPLANATION_METHOD,
        "output_space": "probability",
        "class_order": list(OUTCOME_ORDER),
        "aggregation": (
            "For each class: mean absolute value across rows after signed transformed-column "
            "SHAP values are summed to each original input feature. Overall: equal arithmetic "
            "mean of the three class-specific means."
        ),
        "background_id": background_id,
        "evaluation_dataset": evaluation_details,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "features": features,
    }


def _write_bar_chart_svg(result: dict[str, Any], path: Path) -> None:
    """Write a dependency-free horizontal bar chart for the complete ranking."""
    features = result["features"]
    width, row_height, top, left, right = 1200, 28, 90, 370, 80
    height = top + row_height * len(features) + 40
    plot_width = width - left - right
    maximum = max((float(item["mean_absolute_contribution"]) for item in features), default=0.0)
    maximum = maximum if maximum > 0 else 1.0
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{left}" y="32" font-family="Arial" font-size="20" font-weight="bold">',
        f'Global Feature Importance — {html.escape(result["model_version_id"])}</text>',
        '<text x="370" y="58" font-family="Arial" font-size="12">Mean absolute SHAP contribution (probability units; equal-class overall)</text>',
    ]
    for index, item in enumerate(features):
        y = top + index * row_height
        score = float(item["mean_absolute_contribution"])
        bar_width = max(0.0, plot_width * score / maximum)
        label = html.escape(str(item["feature_name"]))
        parts.extend(
            [
                f'<text x="{left - 12}" y="{y + 17}" text-anchor="end" font-family="Arial" font-size="12">{item["rank"]}. {label}</text>',
                f'<rect x="{left}" y="{y + 3}" width="{bar_width:.3f}" height="18" fill="#3977b8"/>',
                f'<text x="{left + bar_width + 8:.3f}" y="{y + 17}" font-family="Arial" font-size="11">{score:.6f}</text>',
            ]
        )
    parts.append("</svg>")
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def export_global_importance(result: dict[str, Any], output_dir: str | Path) -> dict[str, str]:
    """Export global importance as JSON, CSV and SVG horizontal bar chart."""
    destination = Path(output_dir).expanduser().resolve()
    try:
        destination.mkdir(parents=True, exist_ok=True)
        json_path = destination / "global_feature_importance.json"
        csv_path = destination / "global_feature_importance.csv"
        svg_path = destination / "global_feature_importance.svg"
        json_path.write_text(
            json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        with csv_path.open("w", encoding="utf-8-sig", newline="") as file_handle:
            writer = csv.DictWriter(
                file_handle,
                fieldnames=[
                    "rank",
                    "feature_name",
                    "mean_absolute_contribution",
                    *(f"{outcome}_mean_absolute_contribution" for outcome in OUTCOME_ORDER),
                ],
            )
            writer.writeheader()
            for item in result["features"]:
                writer.writerow(
                    {
                        "rank": item["rank"],
                        "feature_name": item["feature_name"],
                        "mean_absolute_contribution": item["mean_absolute_contribution"],
                        **{
                            f"{outcome}_mean_absolute_contribution": item["by_outcome"][outcome]
                            for outcome in OUTCOME_ORDER
                        },
                    }
                )
        _write_bar_chart_svg(result, svg_path)
    except OSError as error:
        raise GlobalImportanceError(f"Could not export global feature importance: {error}") from error
    return {"json": str(json_path), "csv": str(csv_path), "chart_svg": str(svg_path)}


def _load_versioned_model(model_version_id: str) -> tuple[Any, str, str, dict[str, Any]]:
    """Load one exact registered version without changing or retraining it."""
    try:
        with get_connection() as connection:
            row = connection.execute(
                "SELECT model_version_id, artifact_path FROM model_versions WHERE model_version_id = ?",
                (model_version_id,),
            ).fetchone()
    except Exception as error:
        raise GlobalImportanceError(f"Could not read the model registry: {error}") from error
    if row is None:
        raise GlobalImportanceError(f"Model version '{model_version_id}' is not registered.")
    artifact_path = str(row["artifact_path"])
    artifact = _artifact_file(artifact_path)
    metadata_path = artifact.parent / "metadata.json"
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise GlobalImportanceError(f"Model metadata is unavailable for {model_version_id}.") from error
    model_hash = metadata.get("artifact_sha256")
    if metadata.get("model_version_id") != model_version_id:
        raise GlobalImportanceError("Registered model version does not match its artifact metadata.")
    if not isinstance(model_hash, str) or len(model_hash) != 64:
        raise GlobalImportanceError("Model metadata has no valid artifact checksum.")
    if tuple(metadata.get("feature_list", ())) != tuple(FEATURE_COLUMNS):
        raise GlobalImportanceError("Model feature schema is incompatible with global importance.")
    try:
        model = _load_registered_model(model_version_id, artifact_path, model_hash)
    except Exception as error:
        raise GlobalImportanceError(f"Could not load registered model {model_version_id}: {error}") from error
    return model, str(artifact), model_hash, metadata


def run_global_importance(
    *,
    model_version_id: str = DEFAULT_MODEL_VERSION,
    dataset_path: str | Path = DEFAULT_DATASET_PATH,
    output_dir: str | Path | None = None,
) -> tuple[dict[str, Any], dict[str, str]]:
    """Calculate global importance on the model's matching held-out test split."""
    dataset_file = Path(dataset_path).expanduser().resolve()
    if not dataset_file.is_file():
        raise GlobalImportanceError(f"Evaluation dataset is unavailable at {dataset_file}.")
    dataset_hash = _sha256_file(dataset_file)
    try:
        features, target, dataset_metadata = _load_local_dataset(dataset_file)
        split = stratified_split(features, target, random_state=RANDOM_SEED)
    except Exception as error:
        raise GlobalImportanceError(f"Could not reconstruct the held-out evaluation cohort: {error}") from error

    model, artifact_path, model_hash, model_metadata = _load_versioned_model(model_version_id)
    expected_data_hash = model_metadata.get("dataset", {}).get("sha256")
    if not isinstance(expected_data_hash, str) or dataset_hash.lower() != expected_data_hash.lower():
        raise GlobalImportanceError("Evaluation dataset fingerprint does not match the trained model metadata.")
    background, background_id = _load_background(model_version_id, artifact_path, model_hash)
    evaluation_details = {
        "source": "UCI dataset 697, v0.2.0 held-out test feature partition",
        "uci_dataset_id": 697,
        "dataset_sha256": dataset_hash,
        "records": int(len(split.X_test)),
        "split": "stratified 70% train / 15% validation / 15% test",
        "random_seed": RANDOM_SEED,
        "class_order": list(OUTCOME_ORDER),
        "feature_list": list(FEATURE_COLUMNS),
        "model_training_rows": int(len(split.X_train) + len(split.X_validation)),
        "retrieval_metadata": dataset_metadata,
    }
    result = calculate_global_importance(
        model=model,
        model_version_id=model_version_id,
        model_artifact_sha256=model_hash,
        evaluation_features=split.X_test,
        evaluation_details=evaluation_details,
        background=background,
        background_id=background_id,
    )
    if output_dir is None:
        output_dir = Path(artifact_path).parent / RESULTS_SUBDIR
    paths = export_global_importance(result, output_dir)
    return result, paths


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Calculate multiclass SHAP global feature importance for a registered model."
    )
    parser.add_argument("--model-version", default=DEFAULT_MODEL_VERSION)
    parser.add_argument("--input", type=Path, default=DEFAULT_DATASET_PATH)
    parser.add_argument("--output-dir", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result, paths = run_global_importance(
            model_version_id=args.model_version,
            dataset_path=args.input,
            output_dir=args.output_dir,
        )
    except (GlobalImportanceError, ExplanationError, OSError, ValueError) as error:
        print(f"Global importance failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"model_version_id": result["model_version_id"], "outputs": paths}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
