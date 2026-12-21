"""Tests for validated model publication using isolated temporary SQLite files."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from src.db.database import get_connection, initialize_database
from src.ml.publish import (
    DuplicateModelVersionError,
    PublishingError,
    publish_model,
)


OUTCOMES = ("Dropout", "Enrolled", "Graduate")


@pytest.fixture
def app_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    database_path = tmp_path / "test-app.db"
    monkeypatch.setenv("APP_DB_PATH", str(database_path))
    initialize_database()
    return database_path


def make_metadata(tmp_path: Path, **overrides: object) -> Path:
    artifact = tmp_path / "small-model.joblib"
    artifact.write_bytes(b"test artifact bytes")
    evaluation = {
        "macro_f1": 0.71,
        "per_class_recall": {"Dropout": 0.7, "Enrolled": 0.6, "Graduate": 0.8},
        "confusion_matrix": [[7, 2, 1], [2, 6, 2], [1, 1, 8]],
    }
    metadata: dict[str, object] = {
        "model_version_id": "test-model-v1.0.0",
        "artifact_path": str(artifact),
        "artifact_sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
        "final_test_selected_model": evaluation,
        "intended_use": "Decision support only; not an automatic student decision.",
        "known_limitations": ["Small synthetic test artifact."],
    }
    metadata.update(overrides)
    path = tmp_path / "metadata.json"
    path.write_text(json.dumps(metadata), encoding="utf-8")
    return path


def test_successful_publish_stores_required_fields(app_db: Path, tmp_path: Path) -> None:
    metadata_path = make_metadata(tmp_path)
    with get_connection() as connection:
        published = publish_model(metadata_path, connection)
        row = connection.execute(
            "SELECT * FROM model_versions WHERE model_version_id = ?",
            ("test-model-v1.0.0",),
        ).fetchone()

    assert published["model_version_id"] == "test-model-v1.0.0"
    assert row["artifact_path"] == (tmp_path / "small-model.joblib").as_posix()
    assert row["published_at"]
    assert row["intended_use"].startswith("Decision support")
    assert row["macro_f1"] == pytest.approx(0.71)
    assert json.loads(row["per_class_recall_json"]) == {
        label: value for label, value in zip(OUTCOMES, (0.7, 0.6, 0.8), strict=True)
    }
    assert json.loads(row["confusion_matrix_json"]) == [
        [7, 2, 1], [2, 6, 2], [1, 1, 8]
    ]
    assert "synthetic test artifact" in row["limitations"]


def test_publisher_accepts_training_metadata_evaluation_metrics_shape(
    app_db: Path, tmp_path: Path
) -> None:
    evaluation = {
        "class_order": list(OUTCOMES),
        "macro_f1": 0.71,
        "per_class_recall": {"Dropout": 0.7, "Enrolled": 0.6, "Graduate": 0.8},
        "confusion_matrix": [[7, 2, 1], [2, 6, 2], [1, 1, 8]],
    }
    metadata_path = make_metadata(
        tmp_path,
        final_test_selected_model=None,
        evaluation_metrics={"final_test_selected_model": evaluation},
    )
    with get_connection() as connection:
        result = publish_model(metadata_path, connection)
    assert result["macro_f1"] == pytest.approx(0.71)

def test_missing_artifact_is_not_published(app_db: Path, tmp_path: Path) -> None:
    metadata_path = make_metadata(tmp_path, artifact_path=str(tmp_path / "missing.joblib"))
    with get_connection() as connection:
        with pytest.raises(PublishingError, match="does not exist"):
            publish_model(metadata_path, connection)
        assert connection.execute("SELECT count(*) FROM model_versions").fetchone()[0] == 0


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"model_version_id": "../bad"}, "invalid"),
        ({"final_test_selected_model": None}, "evaluation"),
        ({"final_test_selected_model": {"macro_f1": 2}}, "macro_f1"),
        ({"intended_use": ""}, "intended_use"),
        ({"known_limitations": []}, "known_limitations"),
    ],
)
def test_invalid_metadata_is_not_published(
    app_db: Path, tmp_path: Path, overrides: dict[str, object], message: str
) -> None:
    metadata_path = make_metadata(tmp_path, **overrides)
    with get_connection() as connection:
        with pytest.raises(PublishingError, match=message):
            publish_model(metadata_path, connection)
        assert connection.execute("SELECT count(*) FROM model_versions").fetchone()[0] == 0


def test_duplicate_version_is_rejected_without_overwrite(
    app_db: Path, tmp_path: Path
) -> None:
    metadata_path = make_metadata(tmp_path)
    with get_connection() as connection:
        publish_model(metadata_path, connection)
        with pytest.raises(DuplicateModelVersionError, match="already registered"):
            publish_model(metadata_path, connection)
        assert connection.execute("SELECT count(*) FROM model_versions").fetchone()[0] == 1


def test_sql_failure_rolls_back_registry_insert(app_db: Path, tmp_path: Path) -> None:
    metadata_path = make_metadata(tmp_path)
    with get_connection() as connection:
        connection.execute(
            """CREATE TRIGGER reject_test_model BEFORE INSERT ON model_versions
               WHEN NEW.model_version_id = 'test-model-v1.0.0'
               BEGIN SELECT RAISE(ABORT, 'forced insert failure'); END"""
        )
        with pytest.raises(PublishingError, match="rolled back"):
            publish_model(metadata_path, connection)
        assert connection.execute("SELECT count(*) FROM model_versions").fetchone()[0] == 0
