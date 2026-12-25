"""SQLite database setup for the v0.1.0 application."""

from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
from typing import Iterator
import uuid


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "processed" / "app.db"


def get_database_path() -> Path:
    """Return the configured database file path."""
    return Path(os.environ.get("APP_DB_PATH", str(DEFAULT_DATABASE_PATH))).expanduser()


def get_connection() -> sqlite3.Connection:
    """Open a SQLite connection with row access by column name."""
    path = get_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database() -> None:
    """Create the v0.1 tables if they do not already exist."""
    with get_connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                full_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('Advisor', 'Administrator')),
                is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            );

            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL UNIQUE,
                synthetic_name TEXT NOT NULL,
                course TEXT,
                outcome TEXT CHECK (outcome IS NULL OR outcome IN ('Dropout', 'Enrolled', 'Graduate')),
                features_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            );

            CREATE INDEX IF NOT EXISTS idx_students_name ON students(synthetic_name);
            CREATE INDEX IF NOT EXISTS idx_students_course ON students(course);
            CREATE INDEX IF NOT EXISTS idx_students_outcome ON students(outcome);

            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            );
            CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);

            CREATE TABLE IF NOT EXISTS model_versions (
                model_version_id TEXT PRIMARY KEY,
                artifact_path TEXT NOT NULL,
                published_at TEXT NOT NULL,
                intended_use TEXT NOT NULL,
                macro_f1 REAL CHECK (macro_f1 IS NULL OR (macro_f1 >= 0 AND macro_f1 <= 1)),
                per_class_recall_json TEXT NOT NULL DEFAULT '{}',
                confusion_matrix_json TEXT NOT NULL DEFAULT '[]',
                limitations TEXT NOT NULL DEFAULT '',
                global_feature_summary_json TEXT NOT NULL DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS predictions (
                prediction_id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL REFERENCES students(student_id) ON DELETE RESTRICT,
                requested_by_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                model_version_id TEXT NOT NULL REFERENCES model_versions(model_version_id) ON DELETE RESTRICT,
                predicted_outcome TEXT NOT NULL CHECK (predicted_outcome IN ('Dropout', 'Enrolled', 'Graduate')),
                override_outcome TEXT CHECK (override_outcome IS NULL OR override_outcome IN ('Dropout', 'Enrolled', 'Graduate')),
                prob_dropout REAL NOT NULL CHECK (prob_dropout >= 0 AND prob_dropout <= 1),
                prob_enrolled REAL NOT NULL CHECK (prob_enrolled >= 0 AND prob_enrolled <= 1),
                prob_graduate REAL NOT NULL CHECK (prob_graduate >= 0 AND prob_graduate <= 1),
                explanation_factors_json TEXT NOT NULL DEFAULT '[]',
                generated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                decision_status TEXT NOT NULL DEFAULT 'Pending' CHECK (decision_status IN ('Pending', 'Overridden', 'Dismissed')),
                decision_reason TEXT,
                decision_at TEXT,
                CHECK (abs(prob_dropout + prob_enrolled + prob_graduate - 1.0) <= 0.001)
            );
            CREATE INDEX IF NOT EXISTS idx_predictions_student_time ON predictions(student_id, generated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_predictions_model_version ON predictions(model_version_id);

            CREATE TABLE IF NOT EXISTS prediction_reviews (
                review_id TEXT PRIMARY KEY,
                prediction_id TEXT NOT NULL UNIQUE REFERENCES predictions(prediction_id) ON DELETE RESTRICT,
                reviewed_by_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                action TEXT NOT NULL CHECK (action IN ('Accepted', 'Overridden', 'Dismissed')),
                human_reviewed_outcome TEXT CHECK (
                    human_reviewed_outcome IS NULL OR
                    human_reviewed_outcome IN ('Dropout', 'Enrolled', 'Graduate')
                ),
                reason TEXT,
                reviewed_at TEXT NOT NULL,
                CHECK (
                    (action IN ('Accepted', 'Overridden') AND human_reviewed_outcome IS NOT NULL)
                    OR (action = 'Dismissed' AND human_reviewed_outcome IS NULL)
                ),
                CHECK (
                    action = 'Accepted' OR (reason IS NOT NULL AND length(trim(reason)) > 0)
                )
            );
            CREATE INDEX IF NOT EXISTS idx_prediction_reviews_time
                ON prediction_reviews(reviewed_at DESC);
            CREATE TRIGGER IF NOT EXISTS trg_prediction_reviews_no_update
            BEFORE UPDATE ON prediction_reviews
            BEGIN
                SELECT RAISE(ABORT, 'prediction reviews are append-only');
            END;
            CREATE TRIGGER IF NOT EXISTS trg_prediction_reviews_no_delete
            BEFORE DELETE ON prediction_reviews
            BEGIN
                SELECT RAISE(ABORT, 'prediction reviews cannot be deleted');
            END;

            CREATE TRIGGER IF NOT EXISTS trg_predictions_original_immutable
            BEFORE UPDATE OF prediction_id, student_id, requested_by_user_id, model_version_id,
                             predicted_outcome, prob_dropout, prob_enrolled, prob_graduate,
                             explanation_factors_json, generated_at
            ON predictions
            BEGIN
                SELECT RAISE(ABORT, 'original model prediction fields are immutable');
            END;

            CREATE TRIGGER IF NOT EXISTS trg_predictions_no_delete
            BEFORE DELETE ON predictions
            BEGIN
                SELECT RAISE(ABORT, 'original model predictions cannot be deleted');
            END;

            CREATE TABLE IF NOT EXISTS audit_events (
                event_id TEXT PRIMARY KEY,
                actor_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                action TEXT NOT NULL,
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                occurred_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                details_json TEXT NOT NULL DEFAULT '{}'
            );
            CREATE INDEX IF NOT EXISTS idx_audit_events_time ON audit_events(occurred_at DESC);

            CREATE TABLE IF NOT EXISTS follow_up_actions (
                action_id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL REFERENCES students(student_id) ON DELETE RESTRICT,
                created_by_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                assignee_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                prediction_id TEXT REFERENCES predictions(prediction_id) ON DELETE RESTRICT,
                action_type TEXT NOT NULL,
                due_date TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Open'
                    CHECK (status IN ('Open', 'In progress', 'Resolved', 'Closed')),
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            );
            CREATE INDEX IF NOT EXISTS idx_follow_up_student_time
                ON follow_up_actions(student_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_follow_up_prediction
                ON follow_up_actions(prediction_id);

            CREATE TABLE IF NOT EXISTS follow_up_status_history (
                history_id TEXT PRIMARY KEY,
                action_id TEXT NOT NULL REFERENCES follow_up_actions(action_id) ON DELETE RESTRICT,
                changed_by_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                event_type TEXT NOT NULL
                    CHECK (event_type IN ('CREATED', 'STATUS_CHANGED', 'NOTE_ADDED')),
                old_status TEXT CHECK (
                    old_status IS NULL OR old_status IN ('Open', 'In progress', 'Resolved', 'Closed')
                ),
                new_status TEXT CHECK (
                    new_status IS NULL OR new_status IN ('Open', 'In progress', 'Resolved', 'Closed')
                ),
                note TEXT,
                changed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            );
            CREATE INDEX IF NOT EXISTS idx_follow_up_history_action_time
                ON follow_up_status_history(action_id, changed_at DESC);
            """
        )
        _migrate_prediction_reviews(connection)


def _migrate_prediction_reviews(connection: sqlite3.Connection) -> None:
    """Copy existing decisions into the separate review table once, unchanged."""
    legacy_rows = connection.execute(
        """SELECT prediction_id, requested_by_user_id, override_outcome,
                  decision_status, decision_reason, decision_at
           FROM predictions
           WHERE decision_status IN ('Overridden', 'Dismissed')
             AND NOT EXISTS (
                 SELECT 1 FROM prediction_reviews r
                 WHERE r.prediction_id = predictions.prediction_id
             )"""
    ).fetchall()
    for row in legacy_rows:
        action = row["decision_status"]
        actor = connection.execute(
            """SELECT actor_user_id FROM audit_events
               WHERE target_type = 'prediction' AND target_id = ?
                 AND action = ?
               ORDER BY occurred_at DESC, rowid DESC LIMIT 1""",
            (
                row["prediction_id"],
                "prediction_overridden" if action == "Overridden" else "prediction_dismissed",
            ),
        ).fetchone()
        reviewed_by_user_id = actor["actor_user_id"] if actor else row["requested_by_user_id"]
        outcome = row["override_outcome"] if action == "Overridden" else None
        reason = row["decision_reason"]
        if action == "Overridden" and (
            outcome not in {"Dropout", "Enrolled", "Graduate"}
            or not (reason or "").strip()
        ):
            raise sqlite3.IntegrityError(
                f"Cannot migrate legacy prediction decision {row['prediction_id']}: invalid override data."
            )
        if action == "Dismissed" and not (reason or "").strip():
            raise sqlite3.IntegrityError(
                f"Cannot migrate legacy prediction decision {row['prediction_id']}: missing dismissal reason."
            )
        connection.execute(
            """INSERT INTO prediction_reviews (
                   review_id, prediction_id, reviewed_by_user_id, action,
                   human_reviewed_outcome, reason, reviewed_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                str(uuid.uuid4()),
                row["prediction_id"],
                reviewed_by_user_id,
                action,
                outcome,
                reason,
                row["decision_at"] or datetime.now(timezone.utc).isoformat(),
            ),
        )


def database_connection() -> Iterator[sqlite3.Connection]:
    """Yield a database connection for FastAPI request handlers."""
    connection = get_connection()
    try:
        yield connection
    finally:
        connection.close()
