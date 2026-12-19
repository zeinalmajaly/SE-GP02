import pytest

from src.db.database import get_connection


@pytest.fixture
def students(client):
    conn = get_connection()

    try:
        conn.executemany(
            "INSERT INTO students (student_id, synthetic_name, course, outcome) "
            "VALUES (?, ?, ?, ?)",
            [
                ("STU0001", "Student 0001", "171", "Graduate"),
                ("STU0002", "Student 0002", "172", "Dropout"),
                ("STU0003", "Student 0003", "171", "Enrolled")
            ]
        )
        conn.commit()
    finally:
        conn.close()


@pytest.fixture
def headers(advisor_token):
    return {"Authorization": f"Bearer {advisor_token}"}


def test_student_list(client, students, headers):
    response = client.get("/students", headers=headers)

    assert response.status_code == 200
    assert response.json()["total"] == 3


def test_search_student(client, students, headers):
    response = client.get("/students?search=STU0001", headers=headers)
    data = response.json()

    assert response.status_code == 200
    assert data["total"] == 1
    assert data["items"][0]["student_id"] == "STU0001"


def test_search_no_results(client, students, headers):
    response = client.get("/students?search=STU9999", headers=headers)

    assert response.status_code == 200
    assert response.json()["items"] == []


def test_filter_by_course(client, students, headers):
    response = client.get("/students?course=171", headers=headers)
    data = response.json()

    assert response.status_code == 200
    assert data["total"] == 2
    assert all(s["course"] == "171" for s in data["items"])


def test_filter_by_outcome(client, students, headers):
    response = client.get("/students?outcome=Graduate", headers=headers)
    data = response.json()

    assert response.status_code == 200
    assert data["total"] == 1
    assert data["items"][0]["outcome"] == "Graduate"


def test_student_profile(client, students, headers):
    response = client.get("/students/STU0001", headers=headers)

    assert response.status_code == 200
    assert response.json()["synthetic_name"] == "Student 0001"


def test_student_not_found(client, students, headers):
    response = client.get("/students/STU9999", headers=headers)

    assert response.status_code == 404


def test_pagination(client, students, headers):
    response = client.get("/students?page=2&page_size=2", headers=headers)
    data = response.json()

    assert response.status_code == 200
    assert data["total_pages"] == 2
    assert len(data["items"]) == 1
    assert data["items"][0]["student_id"] == "STU0003"


def test_invalid_page(client, headers):
    response = client.get("/students?page=0", headers=headers)

    assert response.status_code == 422


def test_invalid_outcome(client, headers):
    response = client.get("/students?outcome=Invalid", headers=headers)

    assert response.status_code == 422


def test_students_without_login(client):
    response = client.get("/students")

    assert response.status_code == 401
