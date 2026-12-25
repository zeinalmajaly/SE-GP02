"""Database helpers for model versions and prediction history."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
import json
import sqlite3
import uuid
from typing import Any


OUTCOMES = ("Dropout", "Enrolled", "Graduate")


def _decode_explanation_factors(serialized: str) -> list[dict[str, Any]]:
    """Decode the stored structured factors, treating invalid JSON as unavailable."""
    try:
        value = json.loads(serialized)
    except (TypeError, json.JSONDecodeError):
        return []
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def register_model_version(
    connection: sqlite3.Connection,
    *,
    model_version_id: str,
    artifact_path: str,
    intended_use: str,
    macro_f1: float | None = None,
    per_class_recall: Mapping[str, float] | None = None,
    confusion_matrix: Sequence[Sequence[int]] | None = None,
    limitations: str = "",
    global_feature_summary: Mapping[str, Any] | None = None,
    published_at: str | None = None,
) -> None:
    """Save the metadata needed to identify and review a published model."""
    if not model_version_id.strip() or not artifact_path.strip() or not intended_use.strip():
        raise ValueError("Model version, artifact path, and intended use are required.")
    if macro_f1 is not None and not 0 <= macro_f1 <= 1:
        raise ValueError("macro_f1 must be between 0 and 1.")

    timestamp = published_at or datetime.now(timezone.utc).isoformat()
    connection.execute(
        """INSERT INTO model_versions (
               model_version_id, artifact_path, published_at, intended_use, macro_f1,
               per_class_recall_json, confusion_matrix_json, limitations, global_feature_summary_json
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            model_version_id.strip(),
            artifact_path.strip(),
            timestamp,
            intended_use.strip(),
            macro_f1,
            json.dumps(per_class_recall or {}, ensure_ascii=False),
            json.dumps(confusion_matrix or [], ensure_ascii=False),
            limitations,
            json.dumps(global_feature_summary or {}, ensure_ascii=False),
        ),
    )


def create_prediction(
    connection: sqlite3.Connection,
    *,
    student_id: str,
    requested_by_user_id: int,
    model_version_id: str,
    predicted_outcome: str,
    probabilities: Mapping[str, float],
    explanation_factors: Sequence[Mapping[str, Any]] | None = None,
) -> str:
    """Persist one trusted model result and its audit event atomically with the caller."""
    if predicted_outcome not in OUTCOMES:
        raise ValueError("predicted_outcome must be Dropout, Enrolled, or Graduate.")
    if set(probabilities) != set(OUTCOMES):
        raise ValueError("Probabilities must be provided for Dropout, Enrolled, and Graduate.")

    normalized = {outcome: float(probabilities[outcome]) for outcome in OUTCOMES}
    if any(value < 0 or value > 1 for value in normalized.values()):
        raise ValueError("Each outcome probability must be between 0 and 1.")
    if abs(sum(normalized.values()) - 1.0) > 0.001:
        raise ValueError("Outcome probabilities must sum to 1.")

    prediction_id = str(uuid.uuid4())
    connection.execute(
        """INSERT INTO predictions (
               prediction_id, student_id, requested_by_user_id, model_version_id,
               predicted_outcome, prob_dropout, prob_enrolled, prob_graduate,
               explanation_factors_json
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            prediction_id,
            student_id,
            requested_by_user_id,
            model_version_id,
            predicted_outcome,
            normalized["Dropout"],
            normalized["Enrolled"],
            normalized["Graduate"],
            json.dumps(list(explanation_factors or []), ensure_ascii=False),
        ),
    )
    connection.execute(
        """INSERT INTO audit_events (event_id, actor_user_id, action, target_type, target_id, details_json)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (
            str(uuid.uuid4()),
            requested_by_user_id,
            "prediction_requested",
            "prediction",
            prediction_id,
            json.dumps({"student_id": student_id, "model_version_id": model_version_id}),
        ),
    )
    return prediction_id


def get_student_prediction_history(
    connection: sqlite3.Connection,
    student_id: str,
) -> list[dict[str, Any]]:
    """Return a student's prediction history, newest first."""
    rows = connection.execute(
        """SELECT p.prediction_id, p.student_id, p.requested_by_user_id, p.model_version_id,
                  p.predicted_outcome, p.prob_dropout, p.prob_enrolled, p.prob_graduate,
                  p.explanation_factors_json, p.generated_at,
                  r.review_id, r.reviewed_by_user_id, r.action AS review_action,
                  r.human_reviewed_outcome, r.reason AS review_reason, r.reviewed_at
           FROM predictions p
           LEFT JOIN prediction_reviews r ON r.prediction_id = p.prediction_id
           WHERE p.student_id = ?
           ORDER BY p.generated_at DESC, p.prediction_id DESC""",
        (student_id,),
    ).fetchall()
    history = []
    for row in rows:
        item = dict(row)
        item["probabilities"] = {
            "Dropout": item.pop("prob_dropout"),
            "Enrolled": item.pop("prob_enrolled"),
            "Graduate": item.pop("prob_graduate"),
        }
        item["explanation_factors"] = _decode_explanation_factors(
            item.pop("explanation_factors_json")
        )
        if item["review_id"] is None:
            item["review"] = None
            item["override_outcome"] = None
            item["decision_status"] = "Pending"
            item["decision_reason"] = None
            item["decision_at"] = None
        else:
            item["review"] = {
                "review_id": item["review_id"],
                "prediction_id": item["prediction_id"],
                "reviewed_by_user_id": item["reviewed_by_user_id"],
                "action": item["review_action"],
                "human_reviewed_outcome": item["human_reviewed_outcome"],
                "reason": item["review_reason"],
                "reviewed_at": item["reviewed_at"],
            }
            item["override_outcome"] = (
                item["human_reviewed_outcome"] if item["review_action"] == "Overridden" else None
            )
            item["decision_status"] = item["review_action"]
            item["decision_reason"] = item["review_reason"]
            item["decision_at"] = item["reviewed_at"]
        for key in (
            "review_id", "reviewed_by_user_id", "review_action", "human_reviewed_outcome",
            "review_reason", "reviewed_at",
        ):
            item.pop(key, None)
        history.append(item)
    return history


def get_prediction_explanation(
    connection: sqlite3.Connection,
    prediction_id: str,
) -> dict[str, Any] | None:
    """Return one prediction's stored explanation with its prediction identity."""
    row = connection.execute(
        """SELECT prediction_id, student_id, model_version_id, predicted_outcome,
                  prob_dropout, prob_enrolled, prob_graduate, generated_at, explanation_factors_json
           FROM predictions WHERE prediction_id = ?""",
        (prediction_id,),
    ).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["explanation_factors"] = _decode_explanation_factors(
        result.pop("explanation_factors_json")
    )
    probability_key = {
        "Dropout": "prob_dropout",
        "Enrolled": "prob_enrolled",
        "Graduate": "prob_graduate",
    }.get(result["predicted_outcome"])
    result["prediction_probability"] = result.get(probability_key) if probability_key else None
    result["explanation_method"] = (
        result["explanation_factors"][0].get("explanation_method")
        if result["explanation_factors"]
        else None
    )
    result.pop("prob_dropout", None)
    result.pop("prob_enrolled", None)
    result.pop("prob_graduate", None)
    return result
