from datetime import datetime, timedelta

import pytest
from jose import jwt

from app.routers import auth


def _decode(token):
    return jwt.decode(token, auth.JWT_SECRET, algorithms=[auth.JWT_ALGORITHM])


def test_create_access_token_encodes_user_and_expiry(make_user):
    user = make_user(role="VENDOR_ADMIN")

    claims = _decode(auth.create_access_token(user))

    assert claims["sub"] == str(user.id)
    assert claims["role"] == "VENDOR_ADMIN"
    expected_exp = datetime.utcnow() + timedelta(minutes=auth.JWT_EXPIRE_MINUTES)
    assert abs(claims["exp"] - expected_exp.timestamp()) < 60


def test_login_returns_token_for_valid_credentials(client, make_user):
    user = make_user(role="CBS_ADMIN", full_name="Rahul Deshmukh", password="s3cret")

    resp = client.post("/api/auth/login", json={"email": user.email, "password": "s3cret"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["role"] == "CBS_ADMIN"
    assert body["full_name"] == "Rahul Deshmukh"
    assert _decode(body["access_token"])["sub"] == str(user.id)


def test_login_rejects_wrong_password(client, make_user):
    user = make_user(password="s3cret")

    resp = client.post("/api/auth/login", json={"email": user.email, "password": "wrong"})

    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid email or password"


def test_login_rejects_unknown_email(client):
    resp = client.post("/api/auth/login", json={"email": "nobody@pzbank.in", "password": "s3cret"})

    assert resp.status_code == 401


def test_login_rejects_inactive_user(client, make_user):
    user = make_user(password="s3cret", is_active=False)

    resp = client.post("/api/auth/login", json={"email": user.email, "password": "s3cret"})

    assert resp.status_code == 401


@pytest.mark.parametrize("payload", [{}, {"email": "a@b.in"}, {"password": "x"}])
def test_login_requires_email_and_password(client, payload):
    assert client.post("/api/auth/login", json=payload).status_code == 422


def test_password_hash_is_bcrypt_and_verifiable(make_user):
    user = make_user(password="s3cret")

    assert user.password_hash != "s3cret"
    assert user.password_hash.startswith("$2")
    assert auth.pwd_context.verify("s3cret", user.password_hash)
