"""Backend workflow tests for v0.4 follow-ups and prediction decisions."""

from __future__ import annotations

from collections.abc import Iterator
import sqlite3

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.auth.security import hash_password
from src.db.database import get_connection
from src.db.predictions import create_prediction, register_model_version
from src.db.workflow import (
    create_follow_up,
    get_follow_up,
    record_prediction_decision,
    update_follow_up,
)


@pytest.fixture
def workflow_client(tmp_path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("APP_DB_PATH", str(tmp_path / "workflow.sqlite"))
    with TestClient(app) as client:
        with get_connection() as connection:
            connection.executemany(
                "INSERT INTO users (email, full_name, password_hash, role) VALUES (?, ?, ?, ?)",
                [
                    ("advisor@example.test", "Test Advisor", hash_password("advisor-pass"), "Advisor"),
                    ("admin@example.test", "Test Admin", hash_password("admin-pass"), "Administrator"),
                ],
            )
            connection.execute(
                """INSERT INTO students (student_id, synthetic_name, course, outcome, features_json)
                   VALUES ('STU001', 'Alex Morgan', '171', 'Dropout', '{}')"""
            )
            register_model_version(
                connection,
                model_version_id="test-model",
                artifact_path="models/test-model.joblib",
                intended_use="Test",
            )
        yield client


def _headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _advisor_id() -> int:
    with get_connection() as connection:
        row = connection.execute(
            "SELECT id FROM users WHERE email = 'advisor@example.test'"
        ).fetchone()
        assert row is not None
        return int(row["id"])


def _prediction_id() -> str:
    with get_connection() as connection:
        return create_prediction(
            connection,
            student_id="STU001",
            requested_by_user_id=_advisor_id(),
            model_version_id="test-model",
            predicted_outcome="Dropout",
            probabilities={"Dropout": 0.7, "Enrolled": 0.2, "Graduate": 0.1},
        )


def test_follow_up_creation_update_and_history_are_persisted(
    workflow_client: TestClient,
) -> None:
    advisor = _headers(workflow_client, "advisor@example.test", "advisor-pass")
    administrator = _headers(workflow_client, "admin@example.test", "admin-pass")
    prediction_id = _prediction_id()

    created = workflow_client.post(
        "/students/STU001/follow-ups",
        headers=advisor,
        json={
            "assignee_user_id": _advisor_id(),
            "prediction_id": prediction_id,
            "action_type": "Student check-in",
            "note": "Contact the student about attendance.",
            "due_date": "2026-12-31",
        },
    )
    assert created.status_code == 201
    action_id = created.json()["action_id"]
    assert created.json()["status"] == "Open"
    assert created.json()["history"][0]["event_type"] == "CREATED"
    assert workflow_client.post(
        "/students/STU001/follow-ups",
        headers=administrator,
        json={
            "assignee_user_id": _advisor_id(),
            "action_type": "Denied",
            "note": "Administrator cannot create",
            "due_date": "2026-12-31",
        },
    ).status_code == 403

    updated = workflow_client.patch(
        f"/follow-ups/{action_id}",
        headers=advisor,
        json={"status": "In progress", "note": "Student was contacted."},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "In progress"
    assert [item["event_type"] for item in updated.json()["history"]] == [
        "CREATED",
        "STATUS_CHANGED",
        "NOTE_ADDED",
    ]
    assert workflow_client.patch(
        f"/follow-ups/{action_id}",
        headers=administrator,
        json={"status": "Resolved"},
    ).status_code == 403

    history = workflow_client.get("/students/STU001/follow-ups", headers=administrator)
    assert history.status_code == 200
    assert history.json()[0]["action_id"] == action_id
    assert history.json()[0]["prediction_id"] == prediction_id


def test_invalid_follow_up_transition_rejected_without_mutation(
    workflow_client: TestClient,
) -> None:
    advisor = _headers(workflow_client, "advisor@example.test", "advisor-pass")
    created = workflow_client.post(
        "/students/STU001/follow-ups",
        headers=advisor,
        json={
            "assignee_user_id": _advisor_id(),
            "action_type": "Student check-in",
            "note": "Initial note",
            "due_date": "2026-12-31",
        },
    )
    action_id = created.json()["action_id"]

    invalid = workflow_client.patch(
        f"/follow-ups/{action_id}",
        headers=advisor,
        json={"status": "Resolved"},
    )
    assert invalid.status_code == 422

    with get_connection() as connection:
        saved = get_follow_up(connection, action_id)
    assert saved["status"] == "Open"
    assert [item["event_type"] for item in saved["history"]] == ["CREATED"]


def test_follow_up_status_sequence_and_closed_update_rules(
    workflow_client: TestClient,
) -> None:
    advisor_id = _advisor_id()
    with get_connection() as connection:
        action_id = create_follow_up(
            connection,
            student_id="STU001",
            created_by_user_id=advisor_id,
            assignee_user_id=advisor_id,
            prediction_id=None,
            action_type="Check-in",
            note="Initial note",
            due_date="2026-12-31",
        )
        for status in ("In progress", "Resolved", "Closed"):
            update_follow_up(
                connection,
                action_id=action_id,
                changed_by_user_id=advisor_id,
                status=status,
            )
        with pytest.raises(ValueError, match="closed"):
            update_follow_up(
                connection,
                action_id=action_id,
                changed_by_user_id=advisor_id,
                note="Too late",
            )

    with get_connection() as connection:
        saved = get_follow_up(connection, action_id)
    assert saved["status"] == "Closed"
    assert [item["event_type"] for item in saved["history"]] == [
        "CREATED",
        "STATUS_CHANGED",
        "STATUS_CHANGED",
        "STATUS_CHANGED",
    ]


def test_prediction_override_and_dismiss_preserve_original(
    workflow_client: TestClient,
) -> None:
    advisor = _headers(workflow_client, "advisor@example.test", "advisor-pass")
    administrator = _headers(workflow_client, "admin@example.test", "admin-pass")
    override_id = _prediction_id()
    dismiss_id = _prediction_id()

    overridden = workflow_client.post(
        f"/predictions/{override_id}/override",
        headers=advisor,
        json={"override_outcome": "Graduate", "reason": "New advising evidence"},
    )
    assert overridden.status_code == 200
    assert overridden.json()["predicted_outcome"] == "Dropout"
    assert overridden.json()["override_outcome"] == "Graduate"
    assert overridden.json()["decision_status"] == "Overridden"

    dismissed = workflow_client.post(
        f"/predictions/{dismiss_id}/dismiss",
        headers=advisor,
        json={"reason": "Estimate is not suitable for this case"},
    )
    assert dismissed.status_code == 200
    assert dismissed.json()["predicted_outcome"] == "Dropout"
    assert dismissed.json()["override_outcome"] is None
    assert dismissed.json()["decision_status"] == "Dismissed"

    assert workflow_client.post(
        f"/predictions/{override_id}/override",
        headers=administrator,
        json={"override_outcome": "Graduate", "reason": "Denied"},
    ).status_code == 403

    second = workflow_client.post(
        f"/predictions/{override_id}/override",
        headers=advisor,
        json={"override_outcome": "Enrolled", "reason": "Second decision"},
    )
    assert second.status_code == 422


def test_prediction_decision_requires_reason_and_audits_change(
    workflow_client: TestClient,
) -> None:
    advisor = _headers(workflow_client, "advisor@example.test", "advisor-pass")
    prediction_id = _prediction_id()

    missing_reason = workflow_client.post(
        f"/predictions/{prediction_id}/dismiss",
        headers=advisor,
        json={},
    )
    assert missing_reason.status_code == 422

    response = workflow_client.post(
        f"/predictions/{prediction_id}/dismiss",
        headers=advisor,
        json={"reason": "Not actionable"},
    )
    assert response.status_code == 200

    with get_connection() as connection:
        audit = connection.execute(
            """SELECT action, target_id FROM audit_events
               WHERE action = 'prediction_dismissed' AND target_id = ?""",
            (prediction_id,),
        ).fetchone()
    assert audit is not None


def test_database_helpers_reject_invalid_prediction_link_and_decision(
    workflow_client: TestClient,
) -> None:
    advisor_id = _advisor_id()
    prediction_id = _prediction_id()
    with get_connection() as connection:
        connection.execute(
            """INSERT INTO students (student_id, synthetic_name, course, outcome, features_json)
               VALUES ('STU002', 'Other Student', '925', 'Graduate', '{}')"""
        )
        with pytest.raises(ValueError, match="does not belong"):
            create_follow_up(
                connection,
                student_id="STU002",
                created_by_user_id=advisor_id,
                assignee_user_id=advisor_id,
                prediction_id=prediction_id,
                action_type="Check-in",
                note="Initial",
                due_date="2026-12-31",
            )
        with pytest.raises(ValueError, match="override_outcome"):
            record_prediction_decision(
                connection,
                prediction_id=prediction_id,
                actor_user_id=advisor_id,
                decision_status="Overridden",
                reason="Missing outcome",
            )


def test_follow_up_creation_requires_valid_assignee_and_date(
    workflow_client: TestClient,
) -> None:
    advisor_id = _advisor_id()
    with get_connection() as connection:
        with pytest.raises(LookupError, match="Assignee"):
            create_follow_up(
                connection,
                student_id="STU001",
                created_by_user_id=advisor_id,
                assignee_user_id=999,
                prediction_id=None,
                action_type="Check-in",
                note="Initial",
                due_date="2026-12-31",
            )
        with pytest.raises(ValueError, match="YYYY-MM-DD"):
            create_follow_up(
                connection,
                student_id="STU001",
                created_by_user_id=advisor_id,
                assignee_user_id=advisor_id,
                prediction_id=None,
                action_type="Check-in",
                note="Initial",
                due_date="31-12-2026",
            )
