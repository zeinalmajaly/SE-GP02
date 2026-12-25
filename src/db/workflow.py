"""Database helpers for v0.4 follow-up workflow and prediction decisions."""

from __future__ import annotations

from datetime import date, datetime, timezone
import json
import sqlite3
import uuid
from typing import Any


FOLLOW_UP_STATUSES = ("Open", "In progress", "Resolved", "Closed")
OUTCOMES = ("Dropout", "Enrolled", "Graduate")
NEXT_STATUS = {
    "Open": "In progress",
    "In progress": "Resolved",
    "Resolved": "Closed",
}


class PredictionAlreadyReviewedError(ValueError):
    """Raised when a prediction already has its one allowed review."""


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} is required.")
    return value.strip()


def _due_date(value: Any) -> str:
    text = _text(value, "due_date")
    try:
        parsed = date.fromisoformat(text)
    except ValueError as error:
        raise ValueError("due_date must be a valid YYYY-MM-DD date.") from error
    if parsed.isoformat() != text:
        raise ValueError("due_date must be a valid YYYY-MM-DD date.")
    return text


def _audit(
    connection: sqlite3.Connection,
    *,
    actor_user_id: int,
    action: str,
    target_type: str,
    target_id: str,
    details: dict[str, Any],
) -> None:
    connection.execute(
        """INSERT INTO audit_events (
               event_id, actor_user_id, action, target_type, target_id, details_json
           ) VALUES (?, ?, ?, ?, ?, ?)""",
        (
            str(uuid.uuid4()),
            actor_user_id,
            action,
            target_type,
            target_id,
            json.dumps(details, ensure_ascii=False),
        ),
    )


def create_follow_up(
    connection: sqlite3.Connection,
    *,
    student_id: str,
    created_by_user_id: int,
    assignee_user_id: int,
    prediction_id: str | None,
    action_type: str,
    note: str,
    due_date: str,
) -> str:
    """Create an Open follow-up and append its creation history and audit event."""
    student = _text(student_id, "student_id")
    action_type_text = _text(action_type, "action_type")
    note_text = _text(note, "note")
    due_date_text = _due_date(due_date)

    if connection.execute(
        "SELECT 1 FROM students WHERE student_id = ?", (student,)
    ).fetchone() is None:
        raise LookupError("Student was not found.")
    if connection.execute(
        "SELECT 1 FROM users WHERE id = ? AND is_active = 1",
        (assignee_user_id,),
    ).fetchone() is None:
        raise LookupError("Assignee was not found or is inactive.")
    if prediction_id is not None:
        prediction = connection.execute(
            "SELECT student_id FROM predictions WHERE prediction_id = ?",
            (prediction_id,),
        ).fetchone()
        if prediction is None:
            raise LookupError("Prediction was not found.")
        if prediction["student_id"] != student:
            raise ValueError("Prediction does not belong to this student.")

    action_id = str(uuid.uuid4())
    timestamp = datetime.now(timezone.utc).isoformat()
    connection.execute(
        """INSERT INTO follow_up_actions (
               action_id, student_id, created_by_user_id, assignee_user_id,
               prediction_id, action_type, due_date, status, created_at, updated_at
           ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Open', ?, ?)""",
        (
            action_id,
            student,
            created_by_user_id,
            assignee_user_id,
            prediction_id,
            action_type_text,
            due_date_text,
            timestamp,
            timestamp,
        ),
    )
    connection.execute(
        """INSERT INTO follow_up_status_history (
               history_id, action_id, changed_by_user_id, event_type,
               old_status, new_status, note, changed_at
           ) VALUES (?, ?, ?, 'CREATED', NULL, 'Open', ?, ?)""",
        (str(uuid.uuid4()), action_id, created_by_user_id, note_text, timestamp),
    )
    _audit(
        connection,
        actor_user_id=created_by_user_id,
        action="follow_up_created",
        target_type="follow_up",
        target_id=action_id,
        details={
            "student_id": student,
            "prediction_id": prediction_id,
            "action_type": action_type_text,
            "due_date": due_date_text,
            "status": "Open",
        },
    )
    return action_id


def update_follow_up(
    connection: sqlite3.Connection,
    *,
    action_id: str,
    changed_by_user_id: int,
    note: str | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    """Append valid note/status changes and update the action's current status."""
    action = connection.execute(
        """SELECT action_id, student_id, status FROM follow_up_actions
           WHERE action_id = ?""",
        (action_id,),
    ).fetchone()
    if action is None:
        raise LookupError("Follow-up was not found.")

    note_text = _text(note, "note") if note is not None else None
    status_text = _text(status, "status") if status is not None else None
    if note_text is None and status_text is None:
        raise ValueError("A note or status change is required.")

    current_status = action["status"]
    if current_status == "Closed":
        raise ValueError("A closed follow-up cannot be changed.")
    if status_text is not None:
        if status_text not in FOLLOW_UP_STATUSES:
            raise ValueError("status is not a valid follow-up status.")
        if NEXT_STATUS.get(current_status) != status_text:
            raise ValueError(
                f"Invalid status transition: {current_status} -> {status_text}."
            )

    timestamp = datetime.now(timezone.utc).isoformat()
    if status_text is not None:
        connection.execute(
            """UPDATE follow_up_actions SET status = ?, updated_at = ?
               WHERE action_id = ?""",
            (status_text, timestamp, action_id),
        )
        connection.execute(
            """INSERT INTO follow_up_status_history (
                   history_id, action_id, changed_by_user_id, event_type,
                   old_status, new_status, note, changed_at
               ) VALUES (?, ?, ?, 'STATUS_CHANGED', ?, ?, NULL, ?)""",
            (
                str(uuid.uuid4()),
                action_id,
                changed_by_user_id,
                current_status,
                status_text,
                timestamp,
            ),
        )
    if note_text is not None:
        connection.execute(
            """INSERT INTO follow_up_status_history (
                   history_id, action_id, changed_by_user_id, event_type,
                   old_status, new_status, note, changed_at
               ) VALUES (?, ?, ?, 'NOTE_ADDED', NULL, NULL, ?, ?)""",
            (
                str(uuid.uuid4()),
                action_id,
                changed_by_user_id,
                note_text,
                timestamp,
            ),
        )
        connection.execute(
            "UPDATE follow_up_actions SET updated_at = ? WHERE action_id = ?",
            (timestamp, action_id),
        )

    _audit(
        connection,
        actor_user_id=changed_by_user_id,
        action="follow_up_updated",
        target_type="follow_up",
        target_id=action_id,
        details={
            "student_id": action["student_id"],
            "status": status_text,
            "note_added": note_text is not None,
        },
    )
    return get_follow_up(connection, action_id)


def get_follow_up(
    connection: sqlite3.Connection,
    action_id: str,
) -> dict[str, Any]:
    """Return one follow-up with append-only status/history entries."""
    row = connection.execute(
        """SELECT action_id, student_id, created_by_user_id, assignee_user_id,
                  prediction_id, action_type, due_date, status, created_at, updated_at
           FROM follow_up_actions WHERE action_id = ?""",
        (action_id,),
    ).fetchone()
    if row is None:
        raise LookupError("Follow-up was not found.")
    result = dict(row)
    result["history"] = [
        dict(history)
        for history in connection.execute(
            """SELECT history_id, event_type, old_status, new_status, note,
                      changed_by_user_id, changed_at
               FROM follow_up_status_history
               WHERE action_id = ?
               ORDER BY rowid ASC""",
            (action_id,),
        ).fetchall()
    ]
    return result


def get_student_follow_ups(
    connection: sqlite3.Connection,
    student_id: str,
) -> list[dict[str, Any]]:
    """Return a student's follow-ups, newest first, with history."""
    rows = connection.execute(
        """SELECT action_id FROM follow_up_actions
           WHERE student_id = ? ORDER BY created_at DESC, action_id DESC""",
        (student_id,),
    ).fetchall()
    return [get_follow_up(connection, row["action_id"]) for row in rows]


def get_prediction_review(
    connection: sqlite3.Connection,
    prediction_id: str,
) -> dict[str, Any] | None:
    """Return the separate review record for one original prediction."""
    row = connection.execute(
        """SELECT review_id, prediction_id, reviewed_by_user_id, action,
                  human_reviewed_outcome, reason, reviewed_at
           FROM prediction_reviews WHERE prediction_id = ?""",
        (prediction_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def record_prediction_review(
    connection: sqlite3.Connection,
    *,
    prediction_id: str,
    actor_user_id: int,
    action: str,
    reason: str | None = None,
    human_reviewed_outcome: str | None = None,
) -> dict[str, Any]:
    """Append one Advisor review without updating the original prediction row."""
    action_text = _text(action, "action")
    if action_text not in {"Accepted", "Overridden", "Dismissed"}:
        raise ValueError("action must be Accepted, Overridden, or Dismissed.")

    if action_text == "Accepted":
        if human_reviewed_outcome is not None:
            raise ValueError("Accepted review outcome is derived from the original prediction.")
        outcome = None
    elif action_text == "Overridden":
        outcome = _text(human_reviewed_outcome, "human_reviewed_outcome")
        if outcome not in OUTCOMES:
            raise ValueError("human_reviewed_outcome must be Dropout, Enrolled, or Graduate.")
    else:
        if human_reviewed_outcome is not None:
            raise ValueError("Dismissed reviews cannot have a human-reviewed outcome.")
        outcome = None

    if action_text in {"Overridden", "Dismissed"}:
        reason_text = _text(reason, "reason")
    else:
        reason_text = _text(reason, "reason") if reason is not None else None

    row = connection.execute(
        """SELECT prediction_id, student_id, requested_by_user_id, model_version_id,
                  predicted_outcome, prob_dropout, prob_enrolled, prob_graduate, generated_at
           FROM predictions WHERE prediction_id = ?""",
        (prediction_id,),
    ).fetchone()
    if row is None:
        raise LookupError("Prediction was not found.")
    if action_text == "Accepted":
        outcome = row["predicted_outcome"]
    actor = connection.execute(
        "SELECT role, is_active FROM users WHERE id = ?", (actor_user_id,)
    ).fetchone()
    if actor is None or actor["is_active"] != 1 or actor["role"] != "Advisor":
        raise PermissionError("An active Advisor is required to review a prediction.")

    timestamp = datetime.now(timezone.utc).isoformat()
    review_id = str(uuid.uuid4())
    try:
        connection.execute(
            """INSERT INTO prediction_reviews (
                   review_id, prediction_id, reviewed_by_user_id, action,
                   human_reviewed_outcome, reason, reviewed_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (review_id, prediction_id, actor_user_id, action_text, outcome, reason_text, timestamp),
        )
    except sqlite3.IntegrityError as error:
        if connection.execute(
            "SELECT 1 FROM prediction_reviews WHERE prediction_id = ?", (prediction_id,)
        ).fetchone() is not None:
            raise PredictionAlreadyReviewedError(
                "This prediction already has a recorded review."
            ) from error
        raise

    audit_action = {
        "Accepted": "prediction_accepted",
        "Overridden": "prediction_overridden",
        "Dismissed": "prediction_dismissed",
    }[action_text]
    _audit(
        connection,
        actor_user_id=actor_user_id,
        action=audit_action,
        target_type="prediction",
        target_id=prediction_id,
        details={
            "student_id": row["student_id"],
            "predicted_outcome": row["predicted_outcome"],
            "human_reviewed_outcome": (
                row["predicted_outcome"] if action_text == "Accepted" else outcome
            ),
            "action": action_text,
            "reason": reason_text,
            "review_id": review_id,
        },
    )
    result = get_prediction_review(connection, prediction_id)
    assert result is not None
    result["student_id"] = row["student_id"]
    result["model_version_id"] = row["model_version_id"]
    result["predicted_outcome"] = row["predicted_outcome"]
    result["probabilities"] = {
        "Dropout": row["prob_dropout"],
        "Enrolled": row["prob_enrolled"],
        "Graduate": row["prob_graduate"],
    }
    result["generated_at"] = row["generated_at"]
    result["human_reviewed_outcome"] = (
        row["predicted_outcome"] if action_text == "Accepted" else outcome
    )
    result["override_outcome"] = outcome if action_text == "Overridden" else None
    result["decision_status"] = action_text if action_text != "Accepted" else "Accepted"
    result["decision_reason"] = reason_text
    result["decision_at"] = timestamp
    return result


def record_prediction_decision(
    connection: sqlite3.Connection,
    *,
    prediction_id: str,
    actor_user_id: int,
    decision_status: str,
    reason: str,
    override_outcome: str | None = None,
) -> dict[str, Any]:
    """Compatibility adapter for the existing override and dismissal routes."""
    if decision_status == "Overridden":
        if override_outcome is None:
            raise ValueError("override_outcome is required.")
        return record_prediction_review(
            connection,
            prediction_id=prediction_id,
            actor_user_id=actor_user_id,
            action="Overridden",
            reason=reason,
            human_reviewed_outcome=override_outcome,
        )
    if decision_status == "Dismissed":
        return record_prediction_review(
            connection,
            prediction_id=prediction_id,
            actor_user_id=actor_user_id,
            action="Dismissed",
            reason=reason,
        )
    raise ValueError("decision_status must be Overridden or Dismissed.")
