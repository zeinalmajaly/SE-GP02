"""Synthetic-fixture tests for v0.3.0 individual/global explainability."""
from __future__ import annotations

from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline

from src.ml import explain, global_importance, predictor
from src.ml.preprocessing import (
    BINARY_FEATURES,
    CATEGORICAL_FEATURES,
    FEATURE_COLUMNS,
    NUMERICAL_FEATURES,
    OUTCOME_ORDER,
    build_preprocessor,
)


MODEL_VERSION = "synthetic-explanation-model-v0.3-test"
STUDENT_ID = "STU-TEST-0001"


def _synthetic_features(rows: int = 120) -> pd.DataFrame:
    """Build UCI-shaped values without using real student identities/data."""
    values: dict[str, list[int | float]] = {}
    for index, feature in enumerate(NUMERICAL_FEATURES):
        values[feature] = [float((row * (index + 3)) % 101) for row in range(rows)]
    for index, feature in enumerate(CATEGORICAL_FEATURES):
        values[feature] = [1 + ((row + index) % 3) for row in range(rows)]
    for index, feature in enumerate(BINARY_FEATURES):
        values[feature] = [(row + index) % 2 for row in range(rows)]
    return pd.DataFrame(values, columns=FEATURE_COLUMNS)


def _fitted_model() -> Pipeline:
    frame = _synthetic_features()
    labels = pd.Series([OUTCOME_ORDER[index % 3] for index in range(len(frame))])
    model = Pipeline(
        steps=[
            ("preprocessor", build_preprocessor()),
            (
                "classifier",
                RandomForestClassifier(n_estimators=12, random_state=23, min_samples_leaf=1),
            ),
        ]
    )
    model.fit(frame, labels)
    return model


class _ProbabilitySpaceFakeTreeExplainer:
    """Small TreeExplainer stand-in that exactly decomposes predict_proba output."""

    def __init__(
        self,
        model: Any,
        *,
        data: np.ndarray | None = None,
        feature_perturbation: str,
        model_output: str,
        feature_names: list[str],
    ) -> None:
        assert feature_perturbation == "tree_path_dependent"
        assert model_output == "raw"
        assert data is None
        self.model = model
        self.data = data
        self.feature_names = feature_names
        self.output_scale = model_output
        self.expected_value = np.full(len(OUTCOME_ORDER), 1 / len(OUTCOME_ORDER), dtype=float)

    def shap_values(self, features: np.ndarray, check_additivity: bool = True) -> np.ndarray:
        assert check_additivity is False
        probabilities = self.model.predict_proba(features)
        contributions = np.zeros(
            (len(features), features.shape[1], probabilities.shape[1]), dtype=float
        )
        # One transformed feature carries the complete model-output difference
        # in this fixture, making the additivity contract explicit and exact.
        contributions[:, 0, :] = probabilities - self.expected_value
        return contributions


def _install_fake_shap(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        sys.modules,
        "shap",
        SimpleNamespace(TreeExplainer=_ProbabilitySpaceFakeTreeExplainer),
    )


@pytest.fixture
def explainer_context(monkeypatch: pytest.MonkeyPatch) -> tuple[Pipeline, pd.DataFrame, pd.DataFrame]:
    model = _fitted_model()
    features = _synthetic_features(1)
    background = _synthetic_features(100)
    monkeypatch.setattr(
        explain,
        "_load_background",
        lambda _version, _path, _sha: (background.copy(), "synthetic-bg-100-seed23"),
    )
    _install_fake_shap(monkeypatch)
    return model, features, background


def test_individual_explanation_matches_prediction_class_version_and_probability(
    explainer_context: tuple[Pipeline, pd.DataFrame, pd.DataFrame],
) -> None:
    model, features, _background = explainer_context
    predicted_class = str(model.predict(features)[0])
    class_order = tuple(str(value) for value in model.named_steps["classifier"].classes_)
    probabilities = {
        label: float(model.predict_proba(features)[0, class_order.index(label)])
        for label in OUTCOME_ORDER
    }

    result = explain.explain_prediction(
        student_id=STUDENT_ID,
        features=features,
        model_version_id=MODEL_VERSION,
        model=model,
        predicted_outcome=predicted_class,
        probabilities=probabilities,
        artifact_path=Path("synthetic-model.joblib"),
        model_sha256="a" * 64,
    )

    assert result["student_id"] == STUDENT_ID
    assert result["predicted_class"] == predicted_class
    assert result["model_version"] == MODEL_VERSION
    assert result["prediction_probability"] == pytest.approx(probabilities[predicted_class])
    assert result["explanation_method"] == "SHAP TreeExplainer"
    assert len(result["feature_contributions"]) == len(FEATURE_COLUMNS)
    assert {item["feature_name"] for item in result["feature_contributions"]} == set(FEATURE_COLUMNS)


def test_individual_contributions_are_ranked_and_directions_match_sign(
    explainer_context: tuple[Pipeline, pd.DataFrame, pd.DataFrame],
) -> None:
    model, features, _background = explainer_context
    predicted = str(model.predict(features)[0])
    classes = tuple(str(value) for value in model.named_steps["classifier"].classes_)
    probs = {label: float(model.predict_proba(features)[0, classes.index(label)]) for label in OUTCOME_ORDER}
    result = explain.explain_prediction(
        student_id=STUDENT_ID,
        features=features,
        model_version_id=MODEL_VERSION,
        model=model,
        predicted_outcome=predicted,
        probabilities=probs,
        artifact_path="synthetic-model.joblib",
        model_sha256="a" * 64,
    )
    factors = result["feature_contributions"]

    magnitudes = [abs(item["contribution"]) for item in factors]
    assert magnitudes == sorted(magnitudes, reverse=True)
    for item in factors:
        expected_direction = (
            "increases" if item["contribution"] > 0
            else "decreases" if item["contribution"] < 0
            else "no_change"
        )
        assert item["contribution_direction"] == expected_direction
        assert item["explanation_method"] == "SHAP TreeExplainer"
        assert "not a causal effect" in item["summary"]


def test_probability_space_additivity_uses_selected_class_output(
    explainer_context: tuple[Pipeline, pd.DataFrame, pd.DataFrame],
) -> None:
    model, features, background = explainer_context
    predicted = str(model.predict(features)[0])
    classes = tuple(str(value) for value in model.named_steps["classifier"].classes_)
    class_index = classes.index(predicted)
    predicted_probability = float(model.predict_proba(features)[0, class_index])
    baseline = 1 / len(OUTCOME_ORDER)
    result = explain.explain_prediction(
        student_id=STUDENT_ID,
        features=features,
        model_version_id=MODEL_VERSION,
        model=model,
        predicted_outcome=predicted,
        probabilities={label: float(model.predict_proba(features)[0, classes.index(label)]) for label in OUTCOME_ORDER},
        artifact_path="synthetic-model.joblib",
        model_sha256="a" * 64,
    )

    contribution_sum = sum(item["contribution"] for item in result["feature_contributions"])
    reconstructed = baseline + contribution_sum
    assert result["prediction_probability"] == pytest.approx(predicted_probability, abs=1e-12)
    assert result["base_value"] == pytest.approx(baseline)
    assert reconstructed == pytest.approx(predicted_probability, abs=explain.RECONSTRUCTION_ATOL)
    assert result["absolute_reconstruction_error"] <= explain.RECONSTRUCTION_ATOL


def test_invalid_features_and_student_id_are_rejected(
    explainer_context: tuple[Pipeline, pd.DataFrame, pd.DataFrame],
) -> None:
    model, features, _background = explainer_context
    class_name = str(model.predict(features)[0])
    probabilities = {name: 1 / 3 for name in OUTCOME_ORDER}

    with pytest.raises(explain.ExplanationError, match="student identifier"):
        explain.explain_prediction(
            student_id=" ", features=features, model_version_id=MODEL_VERSION,
            model=model, predicted_outcome=class_name, probabilities=probabilities,
            model_sha256="a" * 64,
        )
    with pytest.raises(explain.ExplanationError, match="Missing required feature"):
        explain.explain_prediction(
            student_id=STUDENT_ID, features=features.drop(columns=[FEATURE_COLUMNS[0]]),
            model_version_id=MODEL_VERSION, model=model, predicted_outcome=class_name,
            probabilities=probabilities, model_sha256="a" * 64,
        )


def test_incompatible_pipeline_and_unavailable_background_fail_clearly(
    explainer_context: tuple[Pipeline, pd.DataFrame, pd.DataFrame],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model, features, _background = explainer_context
    probabilities = {name: 1 / 3 for name in OUTCOME_ORDER}
    monkeypatch.setattr(
        explain,
        "_load_background",
        lambda *_args: (_ for _ in ()).throw(explain.ExplanationError("background unavailable")),
    )
    with pytest.raises(explain.ExplanationError, match="background unavailable"):
        explain.explain_prediction(
            student_id=STUDENT_ID, features=features, model_version_id=MODEL_VERSION,
            model=model, predicted_outcome=str(model.predict(features)[0]),
            probabilities=probabilities, model_sha256="a" * 64,
        )

    with pytest.raises(explain.ExplanationError, match="does not support class probabilities"):
        explain.explain_prediction(
            student_id=STUDENT_ID, features=features, model_version_id=MODEL_VERSION,
            model=object(), predicted_outcome="Dropout", probabilities=probabilities,
            model_sha256="a" * 64,
        )


def test_predictor_reports_unavailable_model_without_fabricating_explanation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        predictor,
        "_active_model",
        lambda: (_ for _ in ()).throw(predictor.ModelUnavailableError("test model unavailable")),
    )
    features = _synthetic_features(1).iloc[0].to_dict()

    with pytest.raises(predictor.ModelUnavailableError, match="test model unavailable"):
        predictor.predict_student(features, student_id=STUDENT_ID)


def test_predictor_keeps_prediction_and_explanation_on_one_model_context(
    explainer_context: tuple[Pipeline, pd.DataFrame, pd.DataFrame],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model, features, _background = explainer_context
    model_hash = "b" * 64
    monkeypatch.setattr(
        predictor,
        "_active_model",
        lambda: (MODEL_VERSION, "synthetic-model.joblib", model_hash, model),
    )
    raw_features = features.iloc[0].to_dict()

    result = predictor.predict_student(raw_features, student_id=STUDENT_ID)

    classes = tuple(str(value) for value in model.named_steps["classifier"].classes_)
    direct_probabilities = {
        label: float(model.predict_proba(features)[0, classes.index(label)])
        for label in OUTCOME_ORDER
    }
    assert result["model_version_id"] == MODEL_VERSION
    assert result["predicted_outcome"] == str(model.predict(features)[0])
    assert result["probabilities"] == pytest.approx(direct_probabilities)
    assert result["prediction_probability"] == pytest.approx(
        direct_probabilities[result["predicted_outcome"]]
    )
    assert len(result["explanation_factors"]) == len(FEATURE_COLUMNS)


def test_global_importance_is_multiclass_ranked_and_reproducible(
    explainer_context: tuple[Pipeline, pd.DataFrame, pd.DataFrame],
    tmp_path: Path,
) -> None:
    model, features, background = explainer_context
    evaluation = _synthetic_features(9)
    details = {"uci_dataset_id": 697, "records": len(evaluation), "random_seed": 23}
    first = global_importance.calculate_global_importance(
        model=model,
        model_version_id=MODEL_VERSION,
        model_artifact_sha256="a" * 64,
        evaluation_features=evaluation,
        evaluation_details=details,
        background=background,
        background_id="synthetic-bg-100-seed23",
    )
    second = global_importance.calculate_global_importance(
        model=model,
        model_version_id=MODEL_VERSION,
        model_artifact_sha256="a" * 64,
        evaluation_features=evaluation,
        evaluation_details=details,
        background=background,
        background_id="synthetic-bg-100-seed23",
    )

    assert first["model_version_id"] == MODEL_VERSION
    assert first["class_order"] == list(OUTCOME_ORDER)
    assert [item["rank"] for item in first["features"]] == list(range(1, len(FEATURE_COLUMNS) + 1))
    assert {item["feature_name"] for item in first["features"]} == set(FEATURE_COLUMNS)
    for first_item, second_item in zip(first["features"], second["features"], strict=True):
        assert first_item["feature_name"] == second_item["feature_name"]
        assert first_item["mean_absolute_contribution"] == pytest.approx(
            second_item["mean_absolute_contribution"], abs=1e-12
        )
        assert set(first_item["by_outcome"]) == set(OUTCOME_ORDER)
        assert first_item["mean_absolute_contribution"] == pytest.approx(
            sum(first_item["by_outcome"].values()) / len(OUTCOME_ORDER), abs=1e-12
        )

    output_paths = global_importance.export_global_importance(first, tmp_path / "global-results")
    assert Path(output_paths["json"]).is_file()
    assert Path(output_paths["csv"]).is_file()
    assert Path(output_paths["chart_svg"]).is_file()
