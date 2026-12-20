"""API tests for authentication, role permissions, and student browsing."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.auth.security import hash_password
from src.db.database import get_connection


@pytest.fixture
def api_client(tmp_path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Run each API test against a fresh temporary database, never the demo DB."""
    monkeypatch.setenv("APP_DB_PATH", str(tmp_path / "api-test.sqlite"))
    with TestClient(app) as client:
        with get_connection() as connection:
            connection.executemany(
                "INSERT INTO users (email, full_name, password_hash, role) VALUES (?, ?, ?, ?)",
                [
                    ("advisor@example.test", "Test Advisor", hash_password("advisor-pass"), "Advisor"),
                    ("admin@example.test", "Test Admin", hash_password("admin-pass"), "Administrator"),
                ],
            )
            connection.executemany(
                """INSERT INTO students (student_id, synthetic_name, course, outcome, features_json)
                   VALUES (?, ?, ?, ?, '{}')""",
                [
                    ("STU001", "Alex Morgan", "171", "Dropout"),
                    ("STU002", "Samir Khalil", "925", "Graduate"),
                    ("STU003", "Maya Haddad", "171", "Enrolled"),
                    ("STU004", "Alex Doe", "925", "Dropout"),
                ],
            )
        yield client


def login_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_student_list_requires_sign_in(api_client: TestClient) -> None:
    response = api_client.get("/students")

    assert response.status_code == 401


def test_login_rejects_wrong_password_and_malformed_email(api_client: TestClient) -> None:
    wrong_password = api_client.post(
        "/auth/login", json={"email": "advisor@example.test", "password": "wrong"}
    )
    malformed_email = api_client.post("/auth/login", json={"email": "not-an-email", "password": "x"})

    assert wrong_password.status_code == 401
    assert malformed_email.status_code == 422


def test_advisor_and_administrator_role_permissions(api_client: TestClient) -> None:
    advisor = login_headers(api_client, "advisor@example.test", "advisor-pass")
    administrator = login_headers(api_client, "admin@example.test", "admin-pass")

    assert api_client.get("/auth/advisor-only", headers=advisor).status_code == 200
    assert api_client.get("/auth/administrator-only", headers=advisor).status_code == 403
    assert api_client.get("/auth/administrator-only", headers=administrator).status_code == 200
    assert api_client.get("/auth/advisor-only", headers=administrator).status_code == 403
    assert api_client.get("/students", headers=administrator).status_code == 200


def test_logout_invalidates_the_session(api_client: TestClient) -> None:
    headers = login_headers(api_client, "advisor@example.test", "advisor-pass")

    logout = api_client.post("/auth/logout", headers=headers)

    assert logout.status_code == 204
    assert api_client.get("/auth/me", headers=headers).status_code == 401


@pytest.mark.parametrize(
    ("search", "expected_id"),
    [("STU002", "STU002"), ("Maya", "STU003")],
)
def test_student_search_matches_id_and_name(
    api_client: TestClient, search: str, expected_id: str
) -> None:
    headers = login_headers(api_client, "advisor@example.test", "advisor-pass")

    response = api_client.get("/students", headers=headers, params={"search": search})

    assert response.status_code == 200
    assert [item["student_id"] for item in response.json()["items"]] == [expected_id]


def test_student_filters_can_be_combined(api_client: TestClient) -> None:
    headers = login_headers(api_client, "advisor@example.test", "advisor-pass")

    response = api_client.get(
        "/students", headers=headers, params={"course": "925", "outcome": "Dropout"}
    )

    assert response.status_code == 200
    assert [item["student_id"] for item in response.json()["items"]] == ["STU004"]


def test_student_pagination_and_invalid_parameters(api_client: TestClient) -> None:
    headers = login_headers(api_client, "advisor@example.test", "advisor-pass")

    first_page = api_client.get("/students", headers=headers, params={"page": 1, "page_size": 2})
    second_page = api_client.get("/students", headers=headers, params={"page": 2, "page_size": 2})
    invalid_page = api_client.get("/students", headers=headers, params={"page": 0})
    invalid_outcome = api_client.get("/students", headers=headers, params={"outcome": "Unknown"})

    assert first_page.status_code == 200
    assert first_page.json()["total"] == 4
    assert first_page.json()["total_pages"] == 2
    assert [item["student_id"] for item in first_page.json()["items"]] == ["STU001", "STU002"]
    assert [item["student_id"] for item in second_page.json()["items"]] == ["STU003", "STU004"]
    assert invalid_page.status_code == 422
    assert invalid_outcome.status_code == 422


def test_student_profile_and_outcome_summary(api_client: TestClient) -> None:
    headers = login_headers(api_client, "advisor@example.test", "advisor-pass")

    profile = api_client.get("/students/STU001", headers=headers)
    missing_profile = api_client.get("/students/DOES-NOT-EXIST", headers=headers)
    summary = api_client.get("/dashboard/outcomes", headers=headers)

    assert profile.status_code == 200
    assert profile.json()["synthetic_name"] == "Alex Morgan"
    assert missing_profile.status_code == 404
    assert summary.status_code == 200
    assert summary.json() == {"counts": {"Dropout": 2, "Enrolled": 1, "Graduate": 1}, "total": 4}
