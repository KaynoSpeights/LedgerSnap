from models import User


def test_registration_hashes_password_and_creates_business(app, client):
    response = client.post("/register", data={
        "business_name": "Bright Oak", "email": "new@example.com", "password": "secure-pass-123",
    })
    assert response.status_code == 302
    with app.app_context():
        user = User.query.filter_by(email="new@example.com").one()
        assert user.check_password("secure-pass-123")
        assert user.password_hash != "secure-pass-123"
        assert user.business.name == "Bright Oak"


def test_login_logout_and_private_page(client, user):
    assert client.get("/dashboard").status_code == 302
    response = client.post("/login", data={"email": "owner@example.com", "password": "wrong"})
    assert b"incorrect" in response.data
    client.post("/login", data={"email": "owner@example.com", "password": "correct-horse"})
    assert client.get("/dashboard").status_code == 200
    client.post("/logout")
    assert client.get("/dashboard").status_code == 302


def test_login_rejects_external_next_redirect(client, user):
    response = client.post(
        "/login?next=https://example.com",
        data={"email": "owner@example.com", "password": "correct-horse"},
    )
    assert response.headers["Location"].endswith("/dashboard")
