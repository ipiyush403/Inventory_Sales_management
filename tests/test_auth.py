"""Unit and route tests for authentication, password hashing, and role authorization."""

from __future__ import annotations

from greenleaf.models import UserModel
from greenleaf.utils import hash_password, verify_password


def test_password_hashing_and_verification():
    hashed = hash_password("secretPass99")
    assert hashed != "secretPass99"
    assert verify_password(hashed, "secretPass99") is True
    assert verify_password(hashed, "wrongPass") is False


def test_admin_login_redirects_to_dashboard(client):
    resp = client.post("/login", data={"username": "admin", "password": "admin123"})
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")


def test_cashier_login_redirects_to_billing(client):
    resp = client.post("/login", data={"username": "cashier", "password": "cashier123"})
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/billing")


def test_invalid_login_rejected(client):
    resp = client.post("/login", data={"username": "admin", "password": "wrong"})
    assert resp.status_code == 401
    assert b"Invalid username or password" in resp.data


def test_unauthenticated_user_redirected_to_login(client):
    resp = client.get("/products")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_cashier_forbidden_on_admin_routes(cashier_client):
    for url in ("/products", "/suppliers", "/reports", "/users"):
        resp = cashier_client.get(url)
        assert resp.status_code == 403, f"Expected 403 for cashier on {url}"


def test_duplicate_username_rejected(db_conn):
    import pytest
    from greenleaf.utils import ValidationError

    with pytest.raises(ValidationError, match="already taken"):
        UserModel.create(db_conn, "admin", "pass1234", "cashier", "Dup Admin")
