import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.auth.security import hash_password
from src.db.database import get_connection, initialize_database


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DB_PATH", str(tmp_path / "test.db"))
    initialize_database()

    conn = get_connection()

    users = [
        ("advisor@example.test", "Test Advisor",
         hash_password("Password123"), "Advisor"),
        ("admin@example.test", "Test Admin",
         hash_password("Password123"), "Administrator")
    ]

    try:
        conn.executemany(
            "INSERT INTO users (email, full_name, password_hash, role) "
            "VALUES (?, ?, ?, ?)",
            users
        )
        conn.commit()
    finally:
        conn.close()

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def advisor_token(client):
    response = client.post("/auth/login", json={
        "email": "advisor@example.test",
        "password": "Password123"
    })

    assert response.status_code == 200
    return response.json()["access_token"]


@pytest.fixture
def admin_token(client):
    response = client.post("/auth/login", json={
        "email": "admin@example.test",
        "password": "Password123"
    })

    assert response.status_code == 200
    return response.json()["access_token"]
