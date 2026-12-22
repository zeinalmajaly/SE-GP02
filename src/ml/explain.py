"""Individual SHAP explanations for the registered student outcome model."""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from src.db.database import PROJECT_ROOT
from src.ml.preprocessing import (
    BINARY_FEATURES,
    CATEGORICAL_FEATURES,
    FEATURE_COLUMNS,
    NUMERICAL_FEATURES,
    OUTCOME_ORDER,
    validate_feature_frame,
)


EXPLANATION_METHOD = "SHAP TreeExplainer"
RECONSTRUCTION_ATOL = 1e-5
DEFAULT_BACKGROUND_SIZE = 100


class ExplanationError(RuntimeError):
    """Raised when a trustworthy explanation cannot be generated."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file_handle:
        for block in iter(lambda: file_handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _explainability_directory(version_id: str, artifact_path: str | Path | None) -> Path:
    if artifact_path is None:
        return PROJECT_ROOT / "models" / version_id / "explainability"
    return Path(artifact_path).expanduser().resolve().parent / "explainability"


@lru_cache(maxsize=4)
def _load_background(
    version_id: str,
    artifact_path: str,
    model_sha256: str,
) -> tuple[pd.DataFrame, str]:
    """Load a checksummed, version-matched background companion artifact."""
    directory = _explainability_directory(version_id, artifact_path)
    metadata_path = directory / "background_metadata.json"
    background_path = directory / "background.joblib"
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ExplanationError(
            f"The SHAP background metadata is unavailable for model {version_id}."
        ) from error
    if metadata.get("model_version_id") != version_id:
        raise ExplanationError("The SHAP background belongs to a different model version.")
    registered_model_hash = metadata.get("model_artifact_sha256")
    if not isinstance(registered_model_hash, str) or registered_model_hash.lower() != model_sha256.lower():
        raise ExplanationError("The SHAP background does not match the registered model checksum.")
    if tuple(metadata.get("feature_list", ())) != tuple(FEATURE_COLUMNS):
        raise ExplanationError("The SHAP background feature schema is incompatible with this model.")
    expected_background_hash = metadata.get("background_sha256")
    if not isinstance(expected_background_hash, str) or len(expected_background_hash) != 64:
        raise ExplanationError("The SHAP background metadata has no valid checksum.")
    if not background_path.is_file() or _sha256_file(background_path).lower() != expected_background_hash.lower():
        raise ExplanationError("The SHAP background artifact is missing or its checksum does not match.")
    try:
        raw_background = joblib.load(background_path)
        validated = validate_feature_frame(pd.DataFrame(raw_background))
    except Exception as error:
        raise ExplanationError(f"The SHAP background artifact is invalid: {error}") from error
    if len(validated) != DEFAULT_BACKGROUND_SIZE:
        raise ExplanationError(
            f"The SHAP background must contain exactly {DEFAULT_BACKGROUND_SIZE} rows."
        )
    background_id = metadata.get("background_id")
    if not isinstance(background_id, str) or not background_id.strip():
        raise ExplanationError("The SHAP background metadata has no background ID.")
    return validated.reset_index(drop=True), background_id


def _transformed_feature_mapping(preprocessor: Any) -> tuple[list[str], list[str]]:
    """Return transformed names and their original allowlisted source columns."""
    try:
        transformed_names = [str(name) for name in preprocessor.get_feature_names_out()]
        categorical_pipeline = preprocessor.named_transformers_["categorical"]
        encoder = categorical_pipeline.named_steps["encoder"]
        categorical_names = [
            f"categorical__{name}"
            for name in encoder.get_feature_names_out(list(CATEGORICAL_FEATURES))
        ]
    except Exception as error:
        raise ExplanationError(f"The model preprocessing feature names are unavailable: {error}") from error

    source_by_transformed: dict[str, str] = {}
    source_by_transformed.update(
        {f"numeric__{name}": name for name in NUMERICAL_FEATURES}
    )
    source_by_transformed.update(
        {f"binary__{name}": name for name in BINARY_FEATURES}
    )
    for name in categorical_names:
        source = next(
            (
                feature
                for feature in CATEGORICAL_FEATURES
                if name.startswith(f"categorical__{feature}_")
            ),
            None,
        )
        if source is None:
            raise ExplanationError(f"Cannot map transformed categorical feature '{name}'.")
        source_by_transformed[name] = source

    if len(transformed_names) != len(set(transformed_names)):
        raise ExplanationError("The fitted preprocessor has duplicate transformed feature names.")
    if set(transformed_names) != set(source_by_transformed):
        raise ExplanationError("The fitted preprocessor feature mapping does not match the model schema.")
    source_names = [source_by_transformed[name] for name in transformed_names]
    if any(name not in FEATURE_COLUMNS for name in source_names):
        raise ExplanationError("The fitted preprocessor exposes a non-allowlisted feature.")
    return transformed_names, source_names


def _class_values(explanation_values: Any, class_index: int, feature_count: int) -> np.ndarray:
    values = np.asarray(explanation_values, dtype=float)
    if values.ndim == 3:
        if values.shape[0] != 1 or values.shape[2] <= class_index:
            raise ExplanationError("SHAP returned an incompatible multiclass output shape.")
        values = values[0, :, class_index]
    elif values.ndim == 2:
        if values.shape[0] != 1:
            raise ExplanationError("SHAP returned an incompatible row count.")
        values = values[0]
    else:
        raise ExplanationError("SHAP returned an unsupported explanation output shape.")
    if values.shape != (feature_count,) or not np.isfinite(values).all():
        raise ExplanationError("SHAP returned missing, non-finite, or misaligned contributions.")
    return values


def explain_prediction(
    *,
    student_id: str,
    features: pd.DataFrame,
    model_version_id: str,
    model: Any,
    predicted_outcome: str,
    probabilities: dict[str, float],
    artifact_path: str | Path | None = None,
    model_sha256: str | None = None,
) -> dict[str, Any]:
    """Explain one predicted class probability using the already-loaded pipeline.

    The returned contribution is positive when it raises the selected class's
    model probability relative to SHAP's background baseline and negative when
    it lowers it. Contributions describe model behavior, not causation.
    """
    if not isinstance(student_id, str) or not student_id.strip():
        raise ExplanationError("A student identifier is required for an individual explanation.")
    if not isinstance(model_version_id, str) or not model_version_id.strip():
        raise ExplanationError("A model version is required for an individual explanation.")
    if predicted_outcome not in OUTCOME_ORDER or set(probabilities) != set(OUTCOME_ORDER):
        raise ExplanationError("The prediction class or probability schema is incompatible.")

    try:
        validated = validate_feature_frame(features)
        if len(validated) != 1:
            raise ValueError("Exactly one student's feature row is required.")
    except (TypeError, ValueError) as error:
        raise ExplanationError(f"Student features cannot be explained: {error}") from error

    if not callable(getattr(model, "predict_proba", None)):
        raise ExplanationError("The registered model does not support class probabilities.")
    if not hasattr(model, "named_steps") or not {"preprocessor", "classifier"}.issubset(model.named_steps):
        raise ExplanationError("The registered model pipeline is incompatible with SHAP explanations.")
    classifier = model.named_steps["classifier"]
    preprocessor = model.named_steps["preprocessor"]
    if classifier.__class__.__name__ != "RandomForestClassifier":
        raise ExplanationError("SHAP TreeExplainer is configured for the v0.2.0 RandomForestClassifier.")
    classes = tuple(str(value) for value in getattr(classifier, "classes_", ()))
    if set(classes) != set(OUTCOME_ORDER) or len(classes) != len(OUTCOME_ORDER):
        raise ExplanationError("The registered model does not contain the expected outcome classes.")
    class_index = classes.index(predicted_outcome)

    if model_sha256 is None:
        if artifact_path is None:
            raise ExplanationError("The model artifact checksum is required for explanation validation.")
        artifact_file = Path(artifact_path).expanduser().resolve()
        if not artifact_file.is_file():
            raise ExplanationError("The registered model artifact is unavailable.")
        model_sha256 = _sha256_file(artifact_file)
    try:
        background, background_id = _load_background(
            model_version_id,
            str(
                artifact_path
                if artifact_path is not None
                else PROJECT_ROOT / "models" / model_version_id / "model.joblib"
            ),
            model_sha256,
        )
    except ExplanationError:
        raise

    try:
        import shap

        transformed = preprocessor.transform(validated)
        transformed_background = preprocessor.transform(background)
        transformed_names, source_names = _transformed_feature_mapping(preprocessor)
        if transformed.shape[1] != len(transformed_names):
            raise ExplanationError("Transformed feature count does not match fitted feature names.")
        explainer = shap.TreeExplainer(
            classifier,
            data=transformed_background,
            feature_perturbation="interventional",
            model_output="probability",
            feature_names=transformed_names,
        )
        shap_values = explainer.shap_values(transformed, check_additivity=False)
    except ExplanationError:
        raise
    except Exception as error:
        raise ExplanationError(f"SHAP could not explain model {model_version_id}: {error}") from error

    transformed_values = _class_values(shap_values, class_index, len(transformed_names))
    grouped: dict[str, float] = {name: 0.0 for name in FEATURE_COLUMNS}
    for source_name, contribution in zip(source_names, transformed_values, strict=True):
        grouped[source_name] += float(contribution)

    try:
        base_values = np.asarray(explainer.expected_value, dtype=float).reshape(-1)
        base_value = float(base_values[class_index])
        predicted_probability = float(probabilities[predicted_outcome])
    except (IndexError, KeyError, TypeError, ValueError) as error:
        raise ExplanationError("SHAP baseline or predicted probability is invalid.") from error
    if not math.isfinite(base_value) or not math.isfinite(predicted_probability):
        raise ExplanationError("SHAP baseline or predicted probability is not finite.")
    reconstructed_probability = base_value + sum(grouped.values())
    reconstruction_error = abs(reconstructed_probability - predicted_probability)
    if reconstruction_error > RECONSTRUCTION_ATOL:
        raise ExplanationError(
            "SHAP contributions do not reconstruct the predicted class probability "
            f"within {RECONSTRUCTION_ATOL:g} (error={reconstruction_error:.8g})."
        )

    factors = []
    for feature_name in FEATURE_COLUMNS:
        contribution = grouped[feature_name]
        if not math.isfinite(contribution):
            raise ExplanationError("A source feature contribution is not finite.")
        feature_value = validated.iloc[0][feature_name]
        if pd.isna(feature_value):
            normalized_value: int | float | None = None
        else:
            normalized_value = float(feature_value)
            if normalized_value.is_integer():
                normalized_value = int(normalized_value)
        direction = "increases" if contribution > 0 else "decreases" if contribution < 0 else "no_change"
        direction_text = {
            "increases": "higher",
            "decreases": "lower",
            "no_change": "unchanged",
        }[direction]
        factors.append(
            {
                "feature_name": feature_name,
                "feature_value": normalized_value,
                "contribution": contribution,
                "contribution_direction": direction,
                "explanation_method": EXPLANATION_METHOD,
                "summary": (
                    f"Associated with a {direction_text} estimated {predicted_outcome} "
                    "probability in this model; this is not a causal effect."
                ),
            }
        )
    factors.sort(key=lambda item: (-abs(item["contribution"]), item["feature_name"]))

    return {
        "student_id": student_id,
        "predicted_class": predicted_outcome,
        "prediction_probability": predicted_probability,
        "model_version": model_version_id,
        "explanation_method": EXPLANATION_METHOD,
        "base_value": base_value,
        "reconstructed_probability": reconstructed_probability,
        "absolute_reconstruction_error": reconstruction_error,
        "background_id": background_id,
        "feature_contributions": factors,
    }
