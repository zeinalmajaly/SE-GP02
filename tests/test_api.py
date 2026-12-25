"""API tests for authentication, role permissions, and student browsing."""

from __future__ import annotations

from collections.abc import Iterator
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api import main as api_main
from src.api.main import app
from src.auth.security import hash_password
from src.db.database import get_connection
from src.db.predictions import create_prediction, register_model_version
from src.ml import predictor
from src.ml.preprocessing import FEATURE_COLUMNS, NUMERICAL_FEATURES
from src.ml.publish import publish_model
from src.ml.predictor import InvalidPredictionInputError, ModelUnavailableError


MODEL_METADATA = Path(__file__).resolve().parents[1] / "models" / "student-outcome-v0.2.0" / "metadata.json"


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


def save_test_prediction(explanation_factors: list[dict[str, object]]) -> str:
    """Create a prediction with stored factors in the isolated API test database."""
    connection = get_connection()
    try:
        register_model_version(
            connection,
            model_version_id="explanation-test-model",
            artifact_path="models/not-loaded-by-explanation-route.joblib",
            intended_use="Decision support for API tests",
            published_at="2026-01-01T00:00:00+00:00",
        )
        prediction_id = create_prediction(
            connection,
            student_id="STU001",
            requested_by_user_id=1,
            model_version_id="explanation-test-model",
            predicted_outcome="Dropout",
            probabilities={"Dropout": 0.7, "Enrolled": 0.2, "Graduate": 0.1},
            explanation_factors=explanation_factors,
        )
        connection.commit()
        return prediction_id
    finally:
        connection.close()


def test_saved_explanation_is_retrievable_and_matches_prediction_history(
    api_client: TestClient,
) -> None:
    factors = [
        {
            "feature_name": "Curricular units 1st sem (approved)",
            "feature_value": "2",
            "contribution": 0.42,
            "summary": "Associated with the estimated Dropout outcome.",
        }
    ]
    prediction_id = save_test_prediction(factors)
    headers = login_headers(api_client, "advisor@example.test", "advisor-pass")

    explanation = api_client.get(f"/predictions/{prediction_id}/explanation", headers=headers)
    history = api_client.get("/students/STU001/predictions", headers=headers)

    assert explanation.status_code == 200
    assert explanation.json()["prediction_id"] == prediction_id
    assert explanation.json()["student_id"] == "STU001"
    assert explanation.json()["model_version_id"] == "explanation-test-model"
    assert explanation.json()["explanation_factors"] == factors
    matching_history = next(item for item in history.json() if item["prediction_id"] == prediction_id)
    assert matching_history["explanation_factors"] == explanation.json()["explanation_factors"]


def test_explanation_endpoint_requires_sign_in_and_returns_404_for_unknown_prediction(
    api_client: TestClient,
) -> None:
    unauthorized = api_client.get("/predictions/unknown-prediction/explanation")
    headers = login_headers(api_client, "admin@example.test", "admin-pass")
    missing = api_client.get("/predictions/unknown-prediction/explanation", headers=headers)

    assert unauthorized.status_code == 401
    assert missing.status_code == 404


def test_student_explanation_returns_latest_saved_prediction_for_advisor_and_admin(
    api_client: TestClient,
) -> None:
    factors = [
        {
            "feature_name": "Admission grade",
            "feature_value": 120,
            "contribution": 0.15,
            "contribution_direction": "increases",
            "explanation_method": "SHAP TreeExplainer",
            "summary": "Associated with a higher estimated Dropout probability in this model.",
        }
    ]
    save_test_prediction(factors)
    advisor = login_headers(api_client, "advisor@example.test", "advisor-pass")
    administrator = login_headers(api_client, "admin@example.test", "admin-pass")

    response = api_client.get("/students/STU001/explanation", headers=advisor)
    admin_response = api_client.get("/students/STU001/explanation", headers=administrator)
    invalid_student = api_client.get("/students/MISSING/explanation", headers=advisor)
    unauthenticated = api_client.get("/students/STU001/explanation")

    assert response.status_code == 200
    assert response.json()["student_id"] == "STU001"
    assert response.json()["predicted_class"] == "Dropout"
    assert response.json()["prediction_probability"] == pytest.approx(0.7)
    assert response.json()["model_version_id"] == "explanation-test-model"
    assert response.json()["explanation_method"] == "SHAP TreeExplainer"
    assert response.json()["explanation_factors"] == factors
    assert admin_response.status_code == 200
    assert invalid_student.status_code == 404
    assert unauthenticated.status_code == 401


def test_global_feature_importance_endpoint_returns_versioned_summary(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result_path = tmp_path / "global_feature_importance.json"
    model_hash = "a" * 64
    result_path.write_text(
        json.dumps(
            {
                "model_version_id": "summary-test-model",
                "model_artifact_sha256": model_hash,
                "method": "SHAP TreeExplainer",
                "output_space": "probability",
                "class_order": ["Dropout", "Enrolled", "Graduate"],
                "aggregation": "equal class mean",
                "background_id": "background-test",
                "evaluation_dataset": {"records": 3, "source": "test fixture"},
                "generated_at": "2026-12-22T00:00:00+00:00",
                "features": [
                    {
                        "rank": index,
                        "feature_name": feature_name,
                        "mean_absolute_contribution": 0.2 / index,
                        "by_outcome": {"Dropout": 0.2, "Enrolled": 0.1, "Graduate": 0.3},
                    }
                    for index, feature_name in enumerate(
                        ["Admission grade", *(name for name in FEATURE_COLUMNS if name != "Admission grade")],
                        start=1,
                    )
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        api_main,
        "_global_importance_json_path",
        lambda _connection, _model_version: (result_path, model_hash),
    )
    advisor = login_headers(api_client, "advisor@example.test", "advisor-pass")

    response = api_client.get("/models/summary-test-model/feature-importance", headers=advisor)

    assert response.status_code == 200
    assert response.json()["model_version_id"] == "summary-test-model"
    assert response.json()["features"][0]["feature_name"] == "Admission grade"


def test_global_feature_importance_endpoint_requires_authentication(
    api_client: TestClient,
) -> None:
    response = api_client.get("/models/summary-test-model/feature-importance")

    assert response.status_code == 401


def register_api_test_model() -> None:
    """Register a placeholder model row; the API test replaces inference itself."""
    connection = get_connection()
    try:
        register_model_version(
            connection,
            model_version_id="api-prediction-test-model",
            artifact_path="models/not-loaded-by-api-test.joblib",
            intended_use="Decision support for API tests",
        )
        connection.commit()
    finally:
        connection.close()


def test_prediction_api_saves_model_response_and_returns_it_in_history(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    register_api_test_model()
    factors = [{"feature_name": "Curricular units 1st sem (approved)", "contribution": 0.4}]
    result = {
        "model_version_id": "api-prediction-test-model",
        "predicted_outcome": "Dropout",
        "probabilities": {"Dropout": 0.7, "Enrolled": 0.2, "Graduate": 0.1},
        "explanation_factors": factors,
    }
    monkeypatch.setattr(api_main, "predict_student", lambda _features, *, student_id: result)
    headers = login_headers(api_client, "advisor@example.test", "advisor-pass")

    created = api_client.post("/students/STU001/predictions", headers=headers)
    history = api_client.get("/students/STU001/predictions", headers=headers)

    assert created.status_code == 201
    saved = created.json()
    assert saved["predicted_outcome"] == "Dropout"
    assert saved["probabilities"] == result["probabilities"]
    assert saved["model_version_id"] == "api-prediction-test-model"
    assert saved["generated_at"]
    assert saved["explanation_factors"] == factors
    assert "not an automatic decision" in saved["decision_support_notice"]
    assert len(history.json()) == 1
    assert history.json()[0]["prediction_id"] == saved["prediction_id"]


def test_prediction_api_runs_published_model_and_persists_real_result(
    api_client: TestClient,
) -> None:
    features = {
        name: 1.0 if name in NUMERICAL_FEATURES else 1
        for name in FEATURE_COLUMNS
    }
    with get_connection() as connection:
        connection.execute(
            "UPDATE students SET features_json = ? WHERE student_id = ?",
            (json.dumps(features), "STU001"),
        )
        published = publish_model(MODEL_METADATA, connection)
    predictor._load_registered_model.cache_clear()
    headers = login_headers(api_client, "advisor@example.test", "advisor-pass")

    created = api_client.post("/students/STU001/predictions", headers=headers)
    history = api_client.get("/students/STU001/predictions", headers=headers)

    assert created.status_code == 201
    saved = created.json()
    assert saved["model_version_id"] == published["model_version_id"]
    assert saved["predicted_outcome"] in {"Dropout", "Enrolled", "Graduate"}
    assert set(saved["probabilities"]) == {"Dropout", "Enrolled", "Graduate"}
    assert sum(saved["probabilities"].values()) == pytest.approx(1.0)
    assert saved["generated_at"]
    assert history.status_code == 200
    assert history.json()[0]["prediction_id"] == saved["prediction_id"]
    predictor._load_registered_model.cache_clear()


def test_administrator_cannot_request_a_prediction(api_client: TestClient) -> None:
    headers = login_headers(api_client, "admin@example.test", "admin-pass")

    response = api_client.post("/students/STU001/predictions", headers=headers)

    assert response.status_code == 403


@pytest.mark.parametrize(
    ("error_type", "expected_status"),
    [(InvalidPredictionInputError, 422), (ModelUnavailableError, 503)],
)
def test_prediction_api_maps_model_errors_and_saves_no_history(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    error_type: type[Exception],
    expected_status: int,
) -> None:
    def fail_prediction(_features: dict[str, object], *, student_id: str) -> dict[str, object]:
        raise error_type("test prediction failure")

    monkeypatch.setattr(api_main, "predict_student", fail_prediction)
    headers = login_headers(api_client, "advisor@example.test", "advisor-pass")

    response = api_client.post("/students/STU001/predictions", headers=headers)
    history = api_client.get("/students/STU001/predictions", headers=headers)

    assert response.status_code == expected_status
    assert history.status_code == 200
    assert history.json() == []
def test_explanations_are_isolated_between_students(
    api_client: TestClient,
) -> None:
    """EXP-01: Each explanation must belong to the correct student."""

    factors_a = [
        {
            "feature_name": "Age at enrollment",
            "feature_value": "20",
            "contribution": 0.25,
            "summary": "Associated with the Dropout estimate.",
        }
    ]

    factors_b = [
        {
            "feature_name": "Admission grade",
            "feature_value": "150",
            "contribution": 0.35,
            "summary": "Associated with the Graduate estimate.",
        }
    ]

    prediction_a = save_test_prediction(factors_a)

    with get_connection() as connection:
        prediction_b = create_prediction(
            connection,
            student_id="STU002",
            requested_by_user_id=1,
            model_version_id="explanation-test-model",
            predicted_outcome="Graduate",
            probabilities={
                "Dropout": 0.1,
                "Enrolled": 0.2,
                "Graduate": 0.7,
            },
            explanation_factors=factors_b,
        )
        connection.commit()

    headers = login_headers(
        api_client, "advisor@example.test", "advisor-pass"
    )

    response_a = api_client.get(
        f"/predictions/{prediction_a}/explanation",
        headers=headers,
    )

    response_b = api_client.get(
        f"/predictions/{prediction_b}/explanation",
        headers=headers,
    )

    assert response_a.status_code == 200
    assert response_b.status_code == 200

    data_a = response_a.json()
    data_b = response_b.json()

    assert data_a["student_id"] == "STU001"
    assert data_b["student_id"] == "STU002"

    assert data_a["prediction_id"] == prediction_a
    assert data_b["prediction_id"] == prediction_b

    assert data_a["explanation_factors"] == factors_a
    assert data_b["explanation_factors"] == factors_b

    assert data_a["explanation_factors"] != data_b["explanation_factors"]
def test_previous_explanation_remains_unchanged(
    api_client: TestClient,
) -> None:
    """EXP-02: New predictions must preserve earlier explanations."""

    original_factors = [
        {
            "feature_name": "Age at enrollment",
            "feature_value": "21",
            "contribution": 0.30,
            "summary": "Associated with the Dropout estimate.",
        }
    ]

    original_id = save_test_prediction(original_factors)

    headers = login_headers(
        api_client, "advisor@example.test", "advisor-pass"
    )

    url = f"/predictions/{original_id}/explanation"

    before = api_client.get(url, headers=headers)
    assert before.status_code == 200

    new_factors = [
        {
            "feature_name": "Admission grade",
            "feature_value": "160",
            "contribution": 0.45,
            "summary": "Associated with the Graduate estimate.",
        }
    ]

    with get_connection() as connection:
        new_id = create_prediction(
            connection,
            student_id="STU001",
            requested_by_user_id=1,
            model_version_id="explanation-test-model",
            predicted_outcome="Graduate",
            probabilities={
                "Dropout": 0.1,
                "Enrolled": 0.2,
                "Graduate": 0.7,
            },
            explanation_factors=new_factors,
        )
        connection.commit()

    after = api_client.get(url, headers=headers)

    assert after.status_code == 200
    assert original_id != new_id
    assert before.json() == after.json()
    assert after.json()["explanation_factors"] == original_factors

    new_response = api_client.get(
        f"/predictions/{new_id}/explanation",
        headers=headers,
    )

    assert new_response.status_code == 200
    assert new_response.json()["explanation_factors"] == new_factors
def test_latest_explanation_matches_most_recent_prediction(
    api_client: TestClient,
) -> None:
    """EXP-03: Return the most recent saved prediction explanation."""

    latest_factors = [
        {
            "feature_name": "Age at enrollment",
            "feature_value": "22",
            "contribution": 0.32,
            "explanation_method": "SHAP TreeExplainer",
            "summary": "Associated with the Dropout estimate.",
        }
    ]

    latest_id = save_test_prediction(latest_factors)

    older_factors = [
        {
            "feature_name": "Admission grade",
            "feature_value": "155",
            "contribution": 0.40,
            "summary": "Associated with the Graduate estimate.",
        }
    ]

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO predictions (
                prediction_id, student_id, requested_by_user_id,
                model_version_id, predicted_outcome,
                prob_dropout, prob_enrolled, prob_graduate,
                explanation_factors_json, generated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "older-prediction",
                "STU001",
                1,
                "explanation-test-model",
                "Graduate",
                0.1,
                0.2,
                0.7,
                json.dumps(older_factors),
                "2025-01-01T00:00:00.000Z",
            ),
        )
        connection.commit()

    headers = login_headers(
        api_client, "advisor@example.test", "advisor-pass"
    )

    response = api_client.get(
        "/students/STU001/explanation",
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["student_id"] == "STU001"
    assert data["prediction_id"] == latest_id
    assert data["predicted_class"] == "Dropout"
    assert data["prediction_probability"] == pytest.approx(0.7)
    assert data["explanation_factors"] == latest_factors
    assert data["explanation_factors"] != older_factors
