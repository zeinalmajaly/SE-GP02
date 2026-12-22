"""Authentication API for the v0.1.0 demo."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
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
from src.ml.predictor import InvalidPredictionInputError, ModelUnavailableError, predict_student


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
    generated_at: str
    decision_status: str
    decision_reason: str | None
    decision_at: str | None


class CreatedPrediction(PredictionHistoryItem):
    decision_support_notice: str


class PredictionExplanation(BaseModel):
    prediction_id: str
    student_id: str
    model_version_id: str
    predicted_outcome: str
    generated_at: str
    explanation_factors: list[dict[str, Any]]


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
    return [PredictionHistoryItem(**item) for item in get_student_prediction_history(connection, student_id)]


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
    return PredictionExplanation(**explanation)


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
        result = predict_student(features)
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
        **saved,
        decision_support_notice=(
            "This estimate is for human review and decision support only. "
            "It is not an automatic decision about the student."
        ),
    )


@app.get("/auth/advisor-only")
def advisor_only(user: Annotated[dict[str, Any], Depends(require_roles("Advisor"))]) -> dict[str, str]:
    """Small example endpoint for checking server-side Advisor permissions."""
    return {"message": "Advisor access granted.", "signed_in_as": user["email"]}


@app.get("/auth/administrator-only")
def administrator_only(user: Annotated[dict[str, Any], Depends(require_roles("Administrator"))]) -> dict[str, str]:
    """Small example endpoint for checking server-side Administrator permissions."""
    return {"message": "Administrator access granted.", "signed_in_as": user["email"]}
