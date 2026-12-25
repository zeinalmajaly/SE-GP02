"""Authentication API for the v0.1.0 demo."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from typing import Annotated, Any, Callable

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from src.auth.security import hash_password, hash_session_token, new_session_token, verify_password
from src.db.database import database_connection, initialize_database
from src.db.predictions import (
    create_prediction,
    get_prediction_explanation,
    get_student_prediction_history,
)
from src.db.workflow import (
    PredictionAlreadyReviewedError,
    create_follow_up,
    get_follow_up,
    get_student_follow_ups,
    record_prediction_decision,
    record_prediction_review,
    update_follow_up,
)
from src.ml.predictor import (
    InvalidPredictionInputError,
    ModelUnavailableError,
    _artifact_file,
    predict_student,
)
from src.ml.preprocessing import FEATURE_COLUMNS, OUTCOME_ORDER


SESSION_HOURS = 8
bearer_scheme = HTTPBearer(auto_error=False)
app = FastAPI(title="AI Student Success Support API", version="0.1.0")


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class UserView(BaseModel):
    id: int
    email: str
    full_name: str
    role: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: str
    user: UserView


class StudentListItem(BaseModel):
    student_id: str
    synthetic_name: str
    course: str | None
    outcome: str | None


class StudentPage(BaseModel):
    items: list[StudentListItem]
    page: int
    page_size: int
    total: int
    total_pages: int


class StudentProfile(StudentListItem):
    features: dict[str, Any]


class OutcomeSummary(BaseModel):
    counts: dict[str, int]
    total: int


class PredictionHistoryItem(BaseModel):
    prediction_id: str
    student_id: str
    requested_by_user_id: int
    model_version_id: str
    predicted_outcome: str
    override_outcome: str | None
    probabilities: dict[str, float]
    explanation_factors: list[dict[str, Any]]
    prediction_probability: float | None = None
    explanation_method: str | None = None
    generated_at: str
    decision_status: str
    decision_reason: str | None
    decision_at: str | None
    review: dict[str, Any] | None = None


class CreatedPrediction(PredictionHistoryItem):
    decision_support_notice: str


class CreateFollowUpRequest(BaseModel):
    assignee_user_id: int
    prediction_id: str | None = None
    action_type: str = Field(min_length=1, max_length=100)
    note: str = Field(min_length=1, max_length=4000)
    due_date: str = Field(min_length=10, max_length=10)


class UpdateFollowUpRequest(BaseModel):
    status: str | None = None
    note: str | None = Field(default=None, min_length=1, max_length=4000)


class FollowUpHistoryItem(BaseModel):
    history_id: str
    event_type: str
    old_status: str | None
    new_status: str | None
    note: str | None
    changed_by_user_id: int
    changed_at: str


class FollowUpAction(BaseModel):
    action_id: str
    student_id: str
    created_by_user_id: int
    assignee_user_id: int
    prediction_id: str | None
    action_type: str
    due_date: str
    status: str
    created_at: str
    updated_at: str
    history: list[FollowUpHistoryItem]


class OverridePredictionRequest(BaseModel):
    override_outcome: str
    reason: str = Field(min_length=1, max_length=4000)


class DismissPredictionRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=4000)


class PredictionDecision(BaseModel):
    review_id: str
    prediction_id: str
    student_id: str
    model_version_id: str
    predicted_outcome: str
    probabilities: dict[str, float]
    generated_at: str
    override_outcome: str | None
    decision_status: str
    decision_reason: str | None
    decision_at: str
    action: str
    human_reviewed_outcome: str | None
    reason: str | None
    reviewed_at: str


class PredictionExplanation(BaseModel):
    prediction_id: str
    student_id: str
    model_version_id: str
    predicted_outcome: str
    generated_at: str
    explanation_factors: list[dict[str, Any]]
    prediction_probability: float | None = None
    explanation_method: str | None = None


class StudentExplanationResponse(BaseModel):
    student_id: str
    prediction_id: str
    predicted_class: str
    prediction_probability: float
    probabilities: dict[str, float]
    model_version_id: str
    explanation_method: str
    generated_at: str
    explanation_factors: list[dict[str, Any]]


class GlobalImportanceFeature(BaseModel):
    rank: int
    feature_name: str
    mean_absolute_contribution: float
    by_outcome: dict[str, float]


class GlobalFeatureImportanceResponse(BaseModel):
    model_version_id: str
    model_artifact_sha256: str
    method: str
    output_space: str
    class_order: list[str]
    aggregation: str
    background_id: str
    evaluation_dataset: dict[str, Any]
    generated_at: str
    features: list[GlobalImportanceFeature]


def _user_view(row: sqlite3.Row) -> UserView:
    return UserView(id=row["id"], email=row["email"], full_name=row["full_name"], role=row["role"])


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> dict[str, Any]:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in is required.")

    now = datetime.now(timezone.utc).isoformat()
    row = connection.execute(
        """SELECT users.id, users.email, users.full_name, users.role, sessions.token_hash
           FROM sessions JOIN users ON users.id = sessions.user_id
           WHERE sessions.token_hash = ? AND sessions.expires_at > ? AND users.is_active = 1""",
        (hash_session_token(credentials.credentials), now),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session is invalid or expired.")
    return dict(row)


def require_roles(*allowed_roles: str) -> Callable[..., dict[str, Any]]:
    """Build an API dependency that permits only the listed roles."""
    def role_dependency(user: Annotated[dict[str, Any], Depends(get_current_user)]) -> dict[str, Any]:
        if user["role"] not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your role cannot use this function.")
        return user

    return role_dependency


@app.on_event("startup")
def startup() -> None:
    initialize_database()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/auth/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> LoginResponse:
    email = payload.email.strip().casefold()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Enter a valid email address.")

    user = connection.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if user is None or not user["is_active"] or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Email or password is incorrect.")

    token = new_session_token()
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)).isoformat()
    connection.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
        (hash_session_token(token), user["id"], expires_at),
    )
    connection.commit()
    return LoginResponse(access_token=token, expires_at=expires_at, user=_user_view(user))


@app.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    user: Annotated[dict[str, Any], Depends(get_current_user)],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> None:
    connection.execute("DELETE FROM sessions WHERE token_hash = ?", (user["token_hash"],))
    connection.commit()


@app.get("/auth/me", response_model=UserView)
def who_am_i(user: Annotated[dict[str, Any], Depends(get_current_user)]) -> UserView:
    return UserView(id=user["id"], email=user["email"], full_name=user["full_name"], role=user["role"])


@app.get("/students", response_model=StudentPage)
def list_students(
    user: Annotated[dict[str, Any], Depends(require_roles("Advisor", "Administrator"))],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
    page: int = 1,
    page_size: int = 20,
    search: str | None = None,
    course: str | None = None,
    outcome: str | None = None,
) -> StudentPage:
    """Return a paginated, searchable student list for signed-in staff."""
    if page < 1 or page_size < 1 or page_size > 100:
        raise HTTPException(status_code=422, detail="Page must be positive and page_size must be between 1 and 100.")
    if outcome is not None and outcome not in {"Dropout", "Enrolled", "Graduate"}:
        raise HTTPException(status_code=422, detail="Outcome must be Dropout, Enrolled, or Graduate.")

    clauses: list[str] = []
    values: list[Any] = []
    if search and search.strip():
        query = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        clauses.append("(student_id LIKE ? ESCAPE '\\' OR synthetic_name LIKE ? ESCAPE '\\')")
        values.extend((f"%{query}%", f"%{query}%"))
    if course and course.strip():
        clauses.append("course = ?")
        values.append(course.strip())
    if outcome:
        clauses.append("outcome = ?")
        values.append(outcome)

    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    total = connection.execute(f"SELECT COUNT(*) FROM students{where_sql}", values).fetchone()[0]
    rows = connection.execute(
        f"SELECT student_id, synthetic_name, course, outcome FROM students{where_sql} "
        "ORDER BY student_id LIMIT ? OFFSET ?",
        (*values, page_size, (page - 1) * page_size),
    ).fetchall()
    return StudentPage(
        items=[StudentListItem(**dict(row)) for row in rows],
        page=page,
        page_size=page_size,
        total=total,
        total_pages=(total + page_size - 1) // page_size,
    )


@app.get("/students/{student_id}", response_model=StudentProfile)
def get_student(
    student_id: str,
    user: Annotated[dict[str, Any], Depends(require_roles("Advisor", "Administrator"))],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> StudentProfile:
    """Return a student profile after checking that the caller is signed in."""
    row = connection.execute(
        "SELECT student_id, synthetic_name, course, outcome, features_json FROM students WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Student was not found.")
    try:
        features = json.loads(row["features_json"])
    except (TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=500, detail="The stored student profile is invalid.") from None
    return StudentProfile(
        student_id=row["student_id"],
        synthetic_name=row["synthetic_name"],
        course=row["course"],
        outcome=row["outcome"],
        features=features,
    )


@app.get("/dashboard/outcomes", response_model=OutcomeSummary)
def outcome_summary(
    user: Annotated[dict[str, Any], Depends(require_roles("Advisor", "Administrator"))],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> OutcomeSummary:
    """Return the loaded cohort's actual outcome counts for the v0.1 chart."""
    counts = {name: 0 for name in ("Dropout", "Enrolled", "Graduate")}
    for row in connection.execute(
        "SELECT outcome, COUNT(*) AS count FROM students WHERE outcome IS NOT NULL GROUP BY outcome"
    ):
        counts[row["outcome"]] = row["count"]
    return OutcomeSummary(counts=counts, total=sum(counts.values()))


@app.get("/students/{student_id}/predictions", response_model=list[PredictionHistoryItem])
def student_prediction_history(
    student_id: str,
    user: Annotated[dict[str, Any], Depends(require_roles("Advisor", "Administrator"))],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> list[PredictionHistoryItem]:
    """Return the signed-in user's authorized view of one student's saved estimates."""
    student = connection.execute(
        "SELECT 1 FROM students WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    if student is None:
        raise HTTPException(status_code=404, detail="Student was not found.")
    return [PredictionHistoryItem(**_prediction_explanation_metadata(item)) for item in get_student_prediction_history(connection, student_id)]


def _prediction_explanation_metadata(item: dict[str, Any]) -> dict[str, Any]:
    """Add derived explanation metadata to the persisted prediction envelope."""
    result = dict(item)
    predicted = result.get("predicted_outcome")
    probabilities = result.get("probabilities", {})
    if isinstance(predicted, str) and isinstance(probabilities, dict):
        result["prediction_probability"] = probabilities.get(predicted)
    factors = result.get("explanation_factors", [])
    if isinstance(factors, list) and factors and isinstance(factors[0], dict):
        result["explanation_method"] = factors[0].get("explanation_method")
    return result


@app.get("/predictions/{prediction_id}/explanation", response_model=PredictionExplanation)
def prediction_explanation(
    prediction_id: str,
    user: Annotated[dict[str, Any], Depends(require_roles("Advisor", "Administrator"))],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> PredictionExplanation:
    """Return the explanation saved with one prediction, without recomputing it."""
    explanation = get_prediction_explanation(connection, prediction_id)
    if explanation is None:
        raise HTTPException(status_code=404, detail="Prediction was not found.")
    return PredictionExplanation(**_prediction_explanation_metadata(explanation))


@app.get("/students/{student_id}/explanation", response_model=StudentExplanationResponse)
def latest_student_explanation(
    student_id: str,
    user: Annotated[dict[str, Any], Depends(require_roles("Advisor", "Administrator"))],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> StudentExplanationResponse:
    """Return the latest saved explanation; do not run a second prediction."""
    student = connection.execute(
        "SELECT 1 FROM students WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    if student is None:
        raise HTTPException(status_code=404, detail="Student was not found.")
    history = get_student_prediction_history(connection, student_id)
    if not history:
        raise HTTPException(status_code=404, detail="No saved prediction exists for this student.")
    latest = history[0]
    factors = latest.get("explanation_factors", [])
    if not factors:
        raise HTTPException(status_code=503, detail="The saved prediction has no available explanation.")
    method = factors[0].get("explanation_method") if isinstance(factors[0], dict) else None
    probabilities = latest.get("probabilities", {})
    predicted_class = latest.get("predicted_outcome")
    probability = probabilities.get(predicted_class) if isinstance(probabilities, dict) else None
    if not isinstance(method, str) or not isinstance(probability, (float, int)):
        raise HTTPException(status_code=503, detail="The saved explanation response is incomplete.")
    return StudentExplanationResponse(
        student_id=latest["student_id"],
        prediction_id=latest["prediction_id"],
        predicted_class=predicted_class,
        prediction_probability=float(probability),
        probabilities=probabilities,
        model_version_id=latest["model_version_id"],
        explanation_method=method,
        generated_at=latest["generated_at"],
        explanation_factors=factors,
    )


def _global_importance_json_path(connection: sqlite3.Connection, model_version_id: str) -> tuple[Path, str]:
    """Resolve the result file only from the registered model artifact path."""
    row = connection.execute(
        "SELECT artifact_path FROM model_versions WHERE model_version_id = ?",
        (model_version_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Model version was not found.")
    artifact = _artifact_file(str(row["artifact_path"]))
    metadata_path = artifact.parent / "metadata.json"
    if not artifact.is_file():
        raise HTTPException(status_code=503, detail="The registered model artifact is unavailable.")
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=503, detail="Registered model metadata is unavailable.") from error
    expected_digest = metadata.get("artifact_sha256")
    if (
        not isinstance(metadata, dict)
        or metadata.get("model_version_id") != model_version_id
        or digest.lower() != str(expected_digest).lower()
    ):
        raise HTTPException(status_code=503, detail="Registered model version or checksum is incompatible.")
    result_path = artifact.parent / "explainability" / "results" / "global_feature_importance.json"
    return result_path, digest


@app.get(
    "/models/{model_version_id}/feature-importance",
    response_model=GlobalFeatureImportanceResponse,
)
def model_global_feature_importance(
    model_version_id: str,
    user: Annotated[dict[str, Any], Depends(require_roles("Advisor", "Administrator"))],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> GlobalFeatureImportanceResponse:
    """Return the precomputed global summary bound to one registered model."""
    result_path, artifact_digest = _global_importance_json_path(connection, model_version_id)
    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=503, detail="Global feature importance is unavailable.") from error
    if not isinstance(result, dict):
        raise HTTPException(status_code=503, detail="Global feature importance has an invalid response format.")
    result_digest = result.get("model_artifact_sha256")
    if (
        result.get("model_version_id") != model_version_id
        or not isinstance(result_digest, str)
        or result_digest.lower() != artifact_digest.lower()
        or result.get("class_order") != list(OUTCOME_ORDER)
        or not isinstance(result.get("features"), list)
        or len(result["features"]) != len(FEATURE_COLUMNS)
        or {item.get("feature_name") for item in result["features"] if isinstance(item, dict)}
        != set(FEATURE_COLUMNS)
    ):
        raise HTTPException(status_code=503, detail="Global feature importance does not match this model version.")
    try:
        return GlobalFeatureImportanceResponse(**result)
    except Exception as error:
        raise HTTPException(status_code=503, detail="Global feature importance has an invalid response format.") from error


@app.post("/students/{student_id}/predictions", response_model=CreatedPrediction, status_code=201)
def request_student_prediction(
    student_id: str,
    user: Annotated[dict[str, Any], Depends(require_roles("Advisor"))],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> CreatedPrediction:
    """Request and persist one estimate; unavailable models produce no saved result."""
    student = connection.execute(
        "SELECT features_json FROM students WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    if student is None:
        raise HTTPException(status_code=404, detail="Student was not found.")
    try:
        features = json.loads(student["features_json"])
    except (TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=422, detail="This student's feature data is invalid.") from None

    try:
        result = predict_student(features, student_id=student_id)
    except InvalidPredictionInputError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    except ModelUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error)) from None

    required = {"model_version_id", "predicted_outcome", "probabilities"}
    if not isinstance(result, dict) or not required.issubset(result):
        raise HTTPException(status_code=503, detail="The model service returned an incomplete result.")
    version_id = result["model_version_id"]
    if not isinstance(version_id, str) or connection.execute(
        "SELECT 1 FROM model_versions WHERE model_version_id = ?", (version_id,)
    ).fetchone() is None:
        raise HTTPException(status_code=503, detail="The model version is not registered in the application.")

    try:
        prediction_id = create_prediction(
            connection,
            student_id=student_id,
            requested_by_user_id=user["id"],
            model_version_id=version_id,
            predicted_outcome=result["predicted_outcome"],
            probabilities=result["probabilities"],
            explanation_factors=result.get("explanation_factors", []),
        )
    except (TypeError, ValueError, sqlite3.IntegrityError) as error:
        connection.rollback()
        raise HTTPException(status_code=502, detail=f"The model returned an invalid result: {error}") from None

    connection.commit()
    saved = next(
        item for item in get_student_prediction_history(connection, student_id)
        if item["prediction_id"] == prediction_id
    )
    return CreatedPrediction(
        **_prediction_explanation_metadata(saved),
        decision_support_notice=(
            "This estimate is for human review and decision support only. "
            "It is not an automatic decision about the student."
        ),
    )


@app.post("/students/{student_id}/follow-ups", response_model=FollowUpAction, status_code=201)
def create_student_follow_up(
    student_id: str,
    request: CreateFollowUpRequest,
    user: Annotated[dict[str, Any], Depends(require_roles("Advisor"))],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> FollowUpAction:
    """Create an Open follow-up for one student."""
    try:
        action_id = create_follow_up(
            connection,
            student_id=student_id,
            created_by_user_id=user["id"],
            assignee_user_id=request.assignee_user_id,
            prediction_id=request.prediction_id,
            action_type=request.action_type,
            note=request.note,
            due_date=request.due_date,
        )
    except LookupError as error:
        connection.rollback()
        raise HTTPException(status_code=404, detail=str(error)) from None
    except (TypeError, ValueError, sqlite3.IntegrityError) as error:
        connection.rollback()
        raise HTTPException(status_code=422, detail=str(error)) from None
    connection.commit()
    return FollowUpAction(**get_follow_up(connection, action_id))


@app.patch("/follow-ups/{action_id}", response_model=FollowUpAction)
def change_follow_up(
    action_id: str,
    request: UpdateFollowUpRequest,
    user: Annotated[dict[str, Any], Depends(require_roles("Advisor"))],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> FollowUpAction:
    """Add a note or advance one follow-up through its valid status sequence."""
    try:
        result = update_follow_up(
            connection,
            action_id=action_id,
            changed_by_user_id=user["id"],
            note=request.note,
            status=request.status,
        )
    except LookupError as error:
        connection.rollback()
        raise HTTPException(status_code=404, detail=str(error)) from None
    except (TypeError, ValueError, sqlite3.IntegrityError) as error:
        connection.rollback()
        raise HTTPException(status_code=422, detail=str(error)) from None
    connection.commit()
    return FollowUpAction(**result)


@app.get("/students/{student_id}/follow-ups", response_model=list[FollowUpAction])
def student_follow_up_history(
    student_id: str,
    user: Annotated[dict[str, Any], Depends(require_roles("Advisor", "Administrator"))],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> list[FollowUpAction]:
    """Return a student's follow-up actions and append-only history."""
    if connection.execute(
        "SELECT 1 FROM students WHERE student_id = ?", (student_id,)
    ).fetchone() is None:
        raise HTTPException(status_code=404, detail="Student was not found.")
    return [FollowUpAction(**item) for item in get_student_follow_ups(connection, student_id)]


@app.post("/predictions/{prediction_id}/override", response_model=PredictionDecision)
def override_prediction(
    prediction_id: str,
    request: OverridePredictionRequest,
    user: Annotated[dict[str, Any], Depends(require_roles("Advisor"))],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> PredictionDecision:
    """Record an Advisor override while preserving the original estimate."""
    try:
        result = record_prediction_decision(
            connection,
            prediction_id=prediction_id,
            actor_user_id=user["id"],
            decision_status="Overridden",
            reason=request.reason,
            override_outcome=request.override_outcome,
        )
    except LookupError as error:
        connection.rollback()
        raise HTTPException(status_code=404, detail=str(error)) from None
    except PredictionAlreadyReviewedError as error:
        connection.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from None
    except PermissionError as error:
        connection.rollback()
        raise HTTPException(status_code=403, detail=str(error)) from None
    except (TypeError, ValueError, sqlite3.IntegrityError) as error:
        connection.rollback()
        raise HTTPException(status_code=422, detail=str(error)) from None
    connection.commit()
    return PredictionDecision(**result)


@app.post("/predictions/{prediction_id}/dismiss", response_model=PredictionDecision)
def dismiss_prediction(
    prediction_id: str,
    request: DismissPredictionRequest,
    user: Annotated[dict[str, Any], Depends(require_roles("Advisor"))],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> PredictionDecision:
    """Record a dismissal while preserving the original estimate."""
    try:
        result = record_prediction_decision(
            connection,
            prediction_id=prediction_id,
            actor_user_id=user["id"],
            decision_status="Dismissed",
            reason=request.reason,
        )
    except LookupError as error:
        connection.rollback()
        raise HTTPException(status_code=404, detail=str(error)) from None
    except PredictionAlreadyReviewedError as error:
        connection.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from None
    except PermissionError as error:
        connection.rollback()
        raise HTTPException(status_code=403, detail=str(error)) from None
    except (TypeError, ValueError, sqlite3.IntegrityError) as error:
        connection.rollback()
        raise HTTPException(status_code=422, detail=str(error)) from None
    connection.commit()
    return PredictionDecision(**result)


@app.post("/predictions/{prediction_id}/accept", response_model=PredictionDecision)
def accept_prediction(
    prediction_id: str,
    user: Annotated[dict[str, Any], Depends(require_roles("Advisor"))],
    connection: Annotated[sqlite3.Connection, Depends(database_connection)],
) -> PredictionDecision:
    """Record Advisor acceptance as a separate review of the original prediction."""
    try:
        result = record_prediction_review(
            connection,
            prediction_id=prediction_id,
            actor_user_id=user["id"],
            action="Accepted",
        )
    except LookupError as error:
        connection.rollback()
        raise HTTPException(status_code=404, detail=str(error)) from None
    except PredictionAlreadyReviewedError as error:
        connection.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from None
    except PermissionError as error:
        connection.rollback()
        raise HTTPException(status_code=403, detail=str(error)) from None
    except (TypeError, ValueError, sqlite3.IntegrityError) as error:
        connection.rollback()
        raise HTTPException(status_code=422, detail=str(error)) from None
    connection.commit()
    return PredictionDecision(**result)


@app.get("/auth/advisor-only")
def advisor_only(user: Annotated[dict[str, Any], Depends(require_roles("Advisor"))]) -> dict[str, str]:
    """Small example endpoint for checking server-side Advisor permissions."""
    return {"message": "Advisor access granted.", "signed_in_as": user["email"]}


@app.get("/auth/administrator-only")
def administrator_only(user: Annotated[dict[str, Any], Depends(require_roles("Administrator"))]) -> dict[str, str]:
    """Small example endpoint for checking server-side Administrator permissions."""
    return {"message": "Administrator access granted.", "signed_in_as": user["email"]}
