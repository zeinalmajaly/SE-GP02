"""Train, compare, evaluate, and save an immutable student outcome artifact.

Run from the repository root with ``python -m src.ml.train``. The complete
preprocessing and classifier pipeline is saved as an immutable joblib artifact
with machine-readable metadata. Register it separately with ``src.ml.publish``.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, f1_score, recall_score
from sklearn.pipeline import Pipeline

from src.ml.preprocessing import (
    BINARY_FEATURES,
    CATEGORICAL_FEATURES,
    FEATURE_COLUMNS,
    NUMERICAL_FEATURES,
    OUTCOME_ORDER,
    RANDOM_SEED,
    PreprocessingError,
    build_preprocessor,
    prepare_dataset,
    stratified_split,
)
from src.scripts.load_dataset import (
    DatasetValidationError,
    load_csv,
    validate_dataset,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL_VERSION = "student-outcome-v0.2.0"
DEFAULT_DATASET_PATH = PROJECT_ROOT / "data" / "raw" / "data.csv"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "models"
INTENDED_USE = (
    "Decision-support information for authorized staff to review alongside "
    "student context. It is not an automatic decision about a student."
)
KNOWN_LIMITATIONS = [
    "The data is historical and represents a particular higher-education setting.",
    "Performance may not generalize to other institutions, policies, or cohorts.",
    "The outcome classes are imbalanced; aggregate metrics can hide weaker class recall.",
    "Gender, nationality, marital status, and age at enrollment are excluded from prediction, but proxy effects may remain.",
    "The end-of-first-semester prediction landmark may not match every feature's real-world availability in the source records.",
    "Predicted probabilities are not claimed to be calibrated individual risks.",
    "The model has no prospective validation or deployment monitoring.",
]

MODEL_PARAMETERS: dict[str, dict[str, Any]] = {
    "logistic_regression": {
        "max_iter": 2000,
        "C": 1.0,
        "solver": "lbfgs",
        "class_weight": None,
        "random_state": RANDOM_SEED,
    },
    "random_forest": {
        "n_estimators": 300,
        "max_features": "sqrt",
        "min_samples_leaf": 2,
        "class_weight": "balanced_subsample",
        "random_state": RANDOM_SEED,
        "n_jobs": 1,
    },
}

SELECTION_RULE = (
    "Choose the candidate with the highest validation macro-F1. Break an exact "
    "macro-F1 tie using higher validation Dropout recall. If both metrics tie, "
    "choose Logistic Regression as the simpler model. The test set is not used "
    "for selection or tuning."
)


class TrainingError(RuntimeError):
    """Raised when data validation, training, evaluation, or publishing fails."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file_handle:
        for block in iter(lambda: file_handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _make_classifier(name: str) -> Any:
    """Create a fresh candidate estimator from the documented parameters."""
    params = MODEL_PARAMETERS[name]
    if name == "logistic_regression":
        return LogisticRegression(**params)
    if name == "random_forest":
        return RandomForestClassifier(**params)
    raise TrainingError(f"Unknown model candidate: {name}.")


def _make_model_pipeline(name: str) -> Pipeline:
    """Build a complete preprocessing and classifier pipeline."""
    return Pipeline(
        steps=[
            ("preprocessor", build_preprocessor()),
            ("classifier", _make_classifier(name)),
        ]
    )


def _classification_metrics(y_true: pd.Series, y_predicted: np.ndarray) -> dict[str, Any]:
    recalls = recall_score(
        y_true,
        y_predicted,
        labels=list(OUTCOME_ORDER),
        average=None,
        zero_division=0,
    )
    matrix = confusion_matrix(y_true, y_predicted, labels=list(OUTCOME_ORDER))
    return {
        "macro_f1": float(
            f1_score(
                y_true,
                y_predicted,
                labels=list(OUTCOME_ORDER),
                average="macro",
                zero_division=0,
            )
        ),
        "per_class_recall": {
            label: float(score) for label, score in zip(OUTCOME_ORDER, recalls, strict=True)
        },
        "confusion_matrix": matrix.astype(int).tolist(),
        "confusion_matrix_rows": "actual",
        "confusion_matrix_columns": "predicted",
        "class_order": list(OUTCOME_ORDER),
    }


def _class_counts(target: pd.Series) -> dict[str, int]:
    counts = target.value_counts()
    return {label: int(counts.get(label, 0)) for label in OUTCOME_ORDER}


def _resolve_metadata_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(resolved)


def _load_local_dataset(dataset_path: Path) -> tuple[pd.DataFrame, pd.Series, dict[str, Any]]:
    """Read and strictly validate the local UCI CSV before feature selection."""
    try:
        raw_data = load_csv(dataset_path)
        validated_data, report = validate_dataset(raw_data)
        features, target = prepare_dataset(validated_data)
    except (DatasetValidationError, PreprocessingError) as error:
        raise TrainingError(f"Dataset validation failed: {error}") from error

    if report.issues:
        raise TrainingError("Dataset validation failed: " + "; ".join(report.issues))
    if set(target.unique()) != set(OUTCOME_ORDER):
        raise TrainingError(
            "Dataset must contain all target classes: " + ", ".join(OUTCOME_ORDER)
        )
    return features, target, {
        "source": "UCI Machine Learning Repository dataset 697, local CSV",
        "uci_dataset_id": 697,
        "local_path": _resolve_metadata_path(dataset_path),
        "records": int(len(features)),
        "source_feature_count": int(len(raw_data.columns) - 1),
        "missing_feature_values": int(features.isna().sum().sum()),
        "duplicate_source_records": int(report.duplicate_records),
        "target_counts": _class_counts(target),
        "sha256": _sha256_file(dataset_path),
    }


def _metadata(
    *,
    version_id: str,
    algorithm: str,
    dataset: dict[str, Any],
    split_info: dict[str, Any],
    validation_metrics: dict[str, dict[str, Any]],
    final_test_metrics: dict[str, Any],
    final_pipeline: Pipeline,
    artifact_path: Path,
    artifact_checksum: str,
    trained_at: str,
) -> dict[str, Any]:
    return {
        "model_version_id": version_id,
        "algorithm": algorithm,
        "dataset_source": dataset["source"],
        "dataset": dataset,
        "dataset_fingerprint": {
            "algorithm": "sha256",
            "value": dataset["sha256"],
        },
        "random_seed": RANDOM_SEED,
        "feature_list": list(FEATURE_COLUMNS),
        "feature_groups": {
            "numerical": list(NUMERICAL_FEATURES),
            "categorical": list(CATEGORICAL_FEATURES),
            "binary": list(BINARY_FEATURES),
        },
        "target_column": "Target",
        "target_classes": list(OUTCOME_ORDER),
        "class_order": list(OUTCOME_ORDER),
        "preprocessing_configuration": {
            "numeric": {"imputer": "median", "scaler": "StandardScaler"},
            "categorical": {
                "imputer": "most_frequent",
                "encoder": "OneHotEncoder",
                "handle_unknown": "ignore",
                "sparse_output": False,
            },
            "binary": {"imputer": "most_frequent", "representation": "0/1 numeric"},
            "fit_scope": "training rows during validation; train+validation for final selected model",
            "excluded_sensitive_attributes": [
                "Gender",
                "Nacionality",
                "Marital status",
                "Age at enrollment",
            ],
            "excluded_post_landmark_features": [
                "Curricular units 2nd sem (credited)",
                "Curricular units 2nd sem (enrolled)",
                "Curricular units 2nd sem (evaluations)",
                "Curricular units 2nd sem (approved)",
                "Curricular units 2nd sem (grade)",
                "Curricular units 2nd sem (without evaluations)",
            ],
        },
        "split_strategy": split_info,
        "training_parameters": {
            "candidates": MODEL_PARAMETERS,
            "selection_rule": SELECTION_RULE,
            "selected_model_parameters": MODEL_PARAMETERS[
                "logistic_regression" if algorithm == "LogisticRegression" else "random_forest"
            ],
            "final_fit_rows": int(
                split_info["partitions"]["train"]["records"]
                + split_info["partitions"]["validation"]["records"]
            ),
        },
        "evaluation_metrics": {
            "validation_candidates": validation_metrics,
            "final_test_selected_model": final_test_metrics,
            "selection_metric": "macro_f1",
            "dropout_recall_reviewed": True,
        },
        "intended_use": INTENDED_USE,
        "known_limitations": KNOWN_LIMITATIONS,
        "artifact_path": _resolve_metadata_path(artifact_path),
        "artifact_sha256": artifact_checksum,
        "training_timestamp": trained_at,
        "library_versions": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "joblib": joblib.__version__,
        },
        "preprocessed_feature_names": [
            str(name) for name in final_pipeline.named_steps["preprocessor"].get_feature_names_out()
        ],
    }


def train_and_publish(
    *,
    dataset_path: Path = DEFAULT_DATASET_PATH,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    model_version_id: str = DEFAULT_MODEL_VERSION,
) -> dict[str, Any]:
    """Train/evaluate candidates and write an immutable artifact for review."""
    if not model_version_id or any(character in model_version_id for character in "\\/:"):
        raise TrainingError("Model version ID must be a non-empty directory-safe value.")

    dataset_path = dataset_path.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    final_dir = output_dir / model_version_id
    artifact_path = final_dir / "model.joblib"
    metadata_path = final_dir / "metadata.json"
    if not dataset_path.is_file():
        raise TrainingError(
            f"Local UCI dataset was not found at {dataset_path}. Download UCI dataset 697 "
            "to data/raw/data.csv or set UCI_DATASET_PATH / pass --input."
        )
    if final_dir.exists():
        raise TrainingError(
            f"Model version already exists at {final_dir}; published versions are immutable."
        )

    features, target, dataset_metadata = _load_local_dataset(dataset_path)
    splits = stratified_split(features, target, random_state=RANDOM_SEED)
    partition_data = {
        "train": (splits.X_train, splits.y_train),
        "validation": (splits.X_validation, splits.y_validation),
        "test": (splits.X_test, splits.y_test),
    }
    split_info: dict[str, Any] = {
        "method": "two-stage train_test_split with stratify=Target",
        "proportions": {"train": 0.70, "validation": 0.15, "test": 0.15},
        "random_seed": RANDOM_SEED,
        "stratified": True,
        "partitions": {
            name: {
                "records": int(len(partition_data[name][1])),
                "target_counts": _class_counts(partition_data[name][1]),
            }
            for name in ("train", "validation")
        },
    }

    validation_metrics: dict[str, dict[str, Any]] = {}
    try:
        for candidate_name in ("logistic_regression", "random_forest"):
            pipeline = _make_model_pipeline(candidate_name)
            pipeline.fit(splits.X_train, splits.y_train)
            predictions = pipeline.predict(splits.X_validation)
            validation_metrics[candidate_name] = _classification_metrics(
                splits.y_validation, predictions
            )
    except Exception as error:
        raise TrainingError(f"Candidate training or validation failed: {error}") from error

    selected_name = max(
        ("logistic_regression", "random_forest"),
        key=lambda name: (
            validation_metrics[name]["macro_f1"],
            validation_metrics[name]["per_class_recall"]["Dropout"],
            1 if name == "logistic_regression" else 0,
        ),
    )
    algorithm = "LogisticRegression" if selected_name == "logistic_regression" else "RandomForestClassifier"

    # Refit the selected candidate on train+validation; the test partition has
    # not been inspected and is evaluated only after this final fit.
    X_final_train = pd.concat([splits.X_train, splits.X_validation], ignore_index=True)
    y_final_train = pd.concat([splits.y_train, splits.y_validation], ignore_index=True)
    final_pipeline = _make_model_pipeline(selected_name)
    try:
        final_pipeline.fit(X_final_train, y_final_train)
        final_test_predictions = final_pipeline.predict(splits.X_test)
        final_test_metrics = _classification_metrics(splits.y_test, final_test_predictions)
    except Exception as error:
        raise TrainingError(f"Selected model final fit or test evaluation failed: {error}") from error

    # Record test class counts only after the selected model's final evaluation.
    split_info["partitions"]["test"] = {
        "records": int(len(splits.y_test)),
        "target_counts": _class_counts(splits.y_test),
    }

    trained_at = datetime.now(timezone.utc).isoformat()
    output_dir.mkdir(parents=True, exist_ok=True)
    staging_dir = Path(
        tempfile.mkdtemp(prefix=f".{model_version_id}.", suffix=".staging", dir=output_dir)
    )
    installed = False
    try:
        staged_artifact = staging_dir / "model.joblib"
        joblib.dump(final_pipeline, staged_artifact, compress=3)
        artifact_checksum = _sha256_file(staged_artifact)
        metadata = _metadata(
            version_id=model_version_id,
            algorithm=algorithm,
            dataset=dataset_metadata,
            split_info=split_info,
            validation_metrics=validation_metrics,
            final_test_metrics=final_test_metrics,
            final_pipeline=final_pipeline,
            artifact_path=artifact_path,
            artifact_checksum=artifact_checksum,
            trained_at=trained_at,
        )
        (staging_dir / "metadata.json").write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        if final_dir.exists():
            raise TrainingError(
                f"Model version already exists at {final_dir}; version directories are immutable."
            )
        os.replace(staging_dir, final_dir)
        installed = True
    except TrainingError:
        if installed and final_dir.exists():
            shutil.rmtree(final_dir)
        raise
    except Exception as error:
        if installed and final_dir.exists():
            shutil.rmtree(final_dir)
        raise TrainingError(f"Model artifact creation failed: {error}") from error
    finally:
        if staging_dir.exists():
            shutil.rmtree(staging_dir)

    return {
        "model_version_id": model_version_id,
        "algorithm": algorithm,
        "artifact_path": str(artifact_path),
        "metadata_path": str(metadata_path),
        "validation_metrics": validation_metrics,
        "final_test_metrics": final_test_metrics,
        "split": split_info,
    }


def _build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Train, evaluate, and publish the UCI student outcome classifier."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path(os.environ.get("UCI_DATASET_PATH", DEFAULT_DATASET_PATH)),
        help="Local UCI CSV path (default: UCI_DATASET_PATH or data/raw/data.csv).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for immutable versioned artifacts (default: models/).",
    )
    parser.add_argument(
        "--model-version",
        default=DEFAULT_MODEL_VERSION,
        help=f"Published model version ID (default: {DEFAULT_MODEL_VERSION}).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_argument_parser().parse_args(argv)
    try:
        result = train_and_publish(
            dataset_path=args.input,
            output_dir=args.output_dir,
            model_version_id=args.model_version,
        )
    except (TrainingError, DatasetValidationError, PreprocessingError, OSError, ValueError) as error:
        print(f"Training failed; no model was published: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
