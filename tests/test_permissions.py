def test_advisor_access(client, advisor_token):
    headers = {"Authorization": f"Bearer {advisor_token}"}
    response = client.get("/auth/advisor-only", headers=headers)

    assert response.status_code == 200


def test_advisor_cannot_access_admin(client, advisor_token):
    headers = {"Authorization": f"Bearer {advisor_token}"}
    response = client.get("/auth/administrator-only", headers=headers)

    assert response.status_code == 403


def test_admin_access(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    response = client.get("/auth/administrator-only", headers=headers)

    assert response.status_code == 200


def test_admin_cannot_access_advisor(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    response = client.get("/auth/advisor-only", headers=headers)

    assert response.status_code == 403


def test_advisor_without_login(client):
    response = client.get("/auth/advisor-only")

    assert response.status_code == 401


def test_admin_without_login(client):
    response = client.get("/auth/administrator-only")

    assert response.status_code == 401
