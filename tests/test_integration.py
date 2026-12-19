from src.db.database import get_connection


def test_complete_workflow(client):
    conn = get_connection()

    try:
        conn.execute(
            "INSERT INTO students (student_id, synthetic_name, course, outcome) "
            "VALUES (?, ?, ?, ?)",
            ("STU0001", "Student 0001", "171", "Graduate")
        )
        conn.commit()
    finally:
        conn.close()

    login = client.post("/auth/login", json={
        "email": "advisor@example.test",
        "password": "Password123"
    })

    assert login.status_code == 200

    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    user = client.get("/auth/me", headers=headers)
    assert user.status_code == 200
    assert user.json()["role"] == "Advisor"

    students = client.get("/students", headers=headers)
    assert students.status_code == 200
    assert students.json()["total"] == 1

    search = client.get("/students?search=STU0001", headers=headers)
    assert search.json()["items"][0]["student_id"] == "STU0001"

    profile = client.get("/students/STU0001", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["outcome"] == "Graduate"

    dashboard = client.get("/dashboard/outcomes", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["total"] == 1
    assert dashboard.json()["counts"]["Graduate"] == 1

    logout = client.post("/auth/logout", headers=headers)
    assert logout.status_code == 204

    response = client.get("/auth/me", headers=headers)
    assert response.status_code == 401


def test_invalid_login(client):
    response = client.post("/auth/login", json={
        "email": "advisor@example.test",
        "password": "WrongPassword"
    })

    assert response.status_code == 401


def test_invalid_email(client):
    response = client.post("/auth/login", json={
        "email": "invalidemail",
        "password": "Password123"
    })

    assert response.status_code == 422


def test_invalid_token(client):
    headers = {"Authorization": "Bearer invalidtoken"}
    response = client.get("/students", headers=headers)

    assert response.status_code == 401


def test_dashboard_without_login(client):
    response = client.get("/dashboard/outcomes")

    assert response.status_code == 401
