"""Tests for loading and using the registered evaluated prediction model."""
from __future__ import annotations

from pathlib import Path

import pytest

from src.db.database import get_connection, initialize_database
from src.ml import predictor
from src.ml.preprocessing import FEATURE_COLUMNS, NUMERICAL_FEATURES
from src.ml.publish import publish_model

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODEL_METADATA = PROJECT_ROOT / "models" / "student-outcome-v0.2.0" / "metadata.json"


@pytest.fixture
def prediction_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_DB_PATH", str(tmp_path / "prediction-test.db"))
    initialize_database()
    predictor._load_registered_model.cache_clear()


def _model_features() -> dict[str, int | float]:
    return {name: 1.0 if name in NUMERICAL_FEATURES else 1 for name in FEATURE_COLUMNS}


def test_no_registered_model_raises_clear_error(prediction_database: None) -> None:
    with pytest.raises(predictor.ModelUnavailableError, match="No evaluated model"):
        predictor.predict_student(_model_features(), student_id="STU-TEST")


def test_registered_project_artifact_returns_real_model_probabilities(prediction_database: None) -> None:
    with get_connection() as connection:
        published = publish_model(MODEL_METADATA, connection)
        connection.commit()

    result = predictor.predict_student(_model_features(), student_id="STU-TEST")

    assert result["model_version_id"] == published["model_version_id"] == "student-outcome-v0.2.0"
    assert result["predicted_outcome"] in {"Dropout", "Enrolled", "Graduate"}
    assert set(result["probabilities"]) == {"Dropout", "Enrolled", "Graduate"}
    assert all(0 <= value <= 1 for value in result["probabilities"].values())
    assert sum(result["probabilities"].values()) == pytest.approx(1.0)
    predictor._load_registered_model.cache_clear()
