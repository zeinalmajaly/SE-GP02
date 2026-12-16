"""SQLite database setup for the v0.1.0 application."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Iterator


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
            """
        )


def database_connection() -> Iterator[sqlite3.Connection]:
    """Yield a database connection for FastAPI request handlers."""
    connection = get_connection()
    try:
        yield connection
    finally:
        connection.close()
