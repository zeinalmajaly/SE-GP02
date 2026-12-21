"""Validate and register an evaluated model in the application SQLite registry.

Run from the repository root with ``python -m src.ml.publish``. Artifacts are
immutable; registry inserts use the existing ``model_versions`` table.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from typing import Any

from src.db.database import PROJECT_ROOT, get_connection, initialize_database
from src.db.predictions import OUTCOMES, register_model_version


DEFAULT_MODEL_VERSION = "student-outcome-v0.2.0"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "models"


VERSION_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class PublishingError(RuntimeError):
    """Raised when a model is not safe to register as a published version."""


class DuplicateModelVersionError(PublishingError):
    """Raised when the immutable model version is already registered."""


def _read_metadata(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise PublishingError(f"Cannot read valid model metadata at {path}: {error}") from error
    if not isinstance(data, dict):
        raise PublishingError("Model metadata must be a JSON object.")
    return data


def _resolve_artifact(metadata: dict[str, Any], metadata_path: Path) -> Path:
    raw = metadata.get("artifact_path")
    if not isinstance(raw, str) or not raw.strip():
        raise PublishingError("Metadata artifact_path is required.")
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate
        if not candidate.exists():
            candidate = metadata_path.parent / raw
    resolved = candidate.resolve()
    if not resolved.is_file():
        raise PublishingError(f"Model artifact does not exist: {resolved}")
    return resolved


def _validate_evaluation(metadata: dict[str, Any]) -> tuple[float, dict[str, float], list[list[int]]]:
    evaluation = metadata.get("evaluation")
    if not isinstance(evaluation, dict):
        evaluation = metadata.get("final_test_selected_model")
    if not isinstance(evaluation, dict):
        evaluation_metrics = metadata.get("evaluation_metrics")
        if isinstance(evaluation_metrics, dict):
            evaluation = evaluation_metrics.get("final_test_selected_model")
    if not isinstance(evaluation, dict):
        raise PublishingError("Metadata has no completed final test evaluation.")
    class_order = evaluation.get("class_order")
    if class_order is not None and class_order != list(OUTCOMES):
        raise PublishingError("Evaluation class_order must be Dropout, Enrolled, Graduate.")
    macro_f1 = evaluation.get("macro_f1")
    recalls = evaluation.get("per_class_recall")
    matrix = evaluation.get("confusion_matrix")
    try:
        macro_f1 = float(macro_f1)
    except (TypeError, ValueError) as error:
        raise PublishingError("Evaluation macro_f1 must be a finite number in [0, 1].") from error
    if not math.isfinite(macro_f1) or not 0 <= macro_f1 <= 1:
        raise PublishingError("Evaluation macro_f1 must be a finite number in [0, 1].")
    if not isinstance(recalls, dict) or set(recalls) != set(OUTCOMES):
        raise PublishingError("Evaluation per_class_recall must include all three outcomes.")
    try:
        recall_values = {label: float(recalls[label]) for label in OUTCOMES}
    except (TypeError, ValueError) as error:
        raise PublishingError("Per-class recalls must be finite numbers in [0, 1].") from error
    if any(not math.isfinite(value) or not 0 <= value <= 1 for value in recall_values.values()):
        raise PublishingError("Per-class recalls must be finite numbers in [0, 1].")
    if (
        not isinstance(matrix, list)
        or len(matrix) != len(OUTCOMES)
        or any(not isinstance(row, list) or len(row) != len(OUTCOMES) for row in matrix)
        or any(type(value) is not int or value < 0 for row in matrix for value in row)
    ):
        raise PublishingError("Evaluation confusion_matrix must be a non-negative 3x3 integer matrix.")
    return macro_f1, recall_values, matrix


def publish_model(metadata_path: str | Path, connection: Any) -> dict[str, Any]:
    """Validate evaluated artifact metadata and insert one immutable registry row.

    The connection must use the existing application schema. The insert is
    atomic and rolled back on any validation or SQLite failure.
    """
    metadata_file = Path(metadata_path).expanduser().resolve()
    metadata = _read_metadata(metadata_file)
    version_id = metadata.get("model_version_id")
    if not isinstance(version_id, str) or not VERSION_PATTERN.fullmatch(version_id):
        raise PublishingError("model_version_id is missing or invalid.")
    existing = connection.execute(
        "SELECT 1 FROM model_versions WHERE model_version_id = ?", (version_id,)
    ).fetchone()
    if existing:
        raise DuplicateModelVersionError(
            f"Model version '{version_id}' is already registered; published versions are immutable."
        )

    artifact = _resolve_artifact(metadata, metadata_file)
    expected_hash = metadata.get("artifact_sha256")
    if not isinstance(expected_hash, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected_hash):
        raise PublishingError("Metadata artifact_sha256 is required for artifact verification.")
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    if digest.lower() != expected_hash.lower():
        raise PublishingError("Artifact checksum does not match metadata.")

    macro_f1, recalls, matrix = _validate_evaluation(metadata)
    intended_use = metadata.get("intended_use")
    limitations = metadata.get("known_limitations")
    if not isinstance(intended_use, str) or not intended_use.strip():
        raise PublishingError("Metadata intended_use is required.")
    if not isinstance(limitations, list) or not limitations or any(
        not isinstance(item, str) or not item.strip() for item in limitations
    ):
        raise PublishingError("Metadata known_limitations must be a non-empty list of strings.")

    published_at = datetime.now(timezone.utc).isoformat()
    stored_path = artifact
    try:
        stored_path = artifact.relative_to(PROJECT_ROOT)
    except ValueError:
        pass
    try:
        with connection:
            register_model_version(
                connection,
                model_version_id=version_id,
                artifact_path=stored_path.as_posix(),
                intended_use=intended_use.strip(),
                macro_f1=macro_f1,
                per_class_recall=recalls,
                confusion_matrix=matrix,
                limitations=" ".join(item.strip() for item in limitations),
                published_at=published_at,
            )
    except Exception as error:
        raise PublishingError(f"Model registration failed and was rolled back: {error}") from error
    return {
        "model_version_id": version_id,
        "artifact_path": stored_path.as_posix(),
        "published_at": published_at,
        "macro_f1": macro_f1,
        "per_class_recall": recalls,
        "confusion_matrix": matrix,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Publish an evaluated model to SQLite.")
    parser.add_argument(
        "--metadata",
        type=Path,
        default=DEFAULT_OUTPUT_DIR / DEFAULT_MODEL_VERSION / "metadata.json",
        help="Evaluated model metadata JSON (default: current v0.2.0 artifact).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        initialize_database()
        with get_connection() as connection:
            result = publish_model(args.metadata, connection)
    except (PublishingError, OSError, ValueError) as error:
        print(f"Model publishing failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
