"""Masuk, keluar, dan sesi (T035; contracts/api.md §3.2, research R4, FR-001, FR-038)."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.models.users import User, UserSession
from app.settings import get_settings
from tests.conftest import DISTRICT_1, TEST_PASSWORD, VILLAGE_A, AppLogCapture, World

COOKIE_NAME = "umkm_session"


def _login(client: TestClient, username: str, password: str = TEST_PASSWORD):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def test_login_success_returns_user_and_secure_cookie(client: TestClient, world: World) -> None:
    response = _login(client, "uji.operator.a")

    assert response.status_code == 200
    assert response.json() == {
        "id": str(world.users.operator_a.id),
        "username": "uji.operator.a",
        "display_name": "Akun Uji uji.operator.a",
        "role": "OPERATOR_DESA",
        "village": {
            "code": VILLAGE_A,
            "name": "Desa Uji A",
            "district_code": DISTRICT_1,
            "district_name": "Kecamatan Uji Satu",
        },
    }
    set_cookie = response.headers["set-cookie"]
    assert set_cookie.startswith(f"{COOKIE_NAME}=")
    assert "httponly" in set_cookie.lower()
    assert "samesite=strict" in set_cookie.lower()
    # COOKIE_SECURE bawaan false (localhost); tanda Secure mengikuti pengaturan.
    assert "secure" not in set_cookie.lower().replace("samesite", "")


def test_login_staff_has_no_village(client: TestClient, world: World) -> None:
    body = _login(client, "uji.staf").json()
    assert body["role"] == "STAF_DINAS" and body["village"] is None


def test_session_token_stored_only_as_hash(client: TestClient, world: World) -> None:
    response = _login(client, "uji.operator.a")
    token = response.cookies[COOKIE_NAME]
    hashes = world.session.scalars(select(UserSession.token_hash)).all()
    assert len(hashes) == 1
    assert token not in hashes[0] and len(hashes[0]) == 64


def test_login_failures_are_identical(client: TestClient, world: World) -> None:
    world.session.execute(
        update(User).where(User.id == world.users.operator_b.id).values(is_active=False)
    )
    world.session.commit()

    wrong_password = _login(client, "uji.operator.a", "kata-sandi-salah")
    inactive = _login(client, "uji.operator.b")
    unknown = _login(client, "uji.tidak.ada")

    for response in (wrong_password, inactive, unknown):
        assert response.status_code == 401
        assert response.json() == {
            "error": {"code": "LOGIN_FAILED", "message": "Nama pengguna atau kata sandi salah."}
        }
        assert "set-cookie" not in response.headers
    assert world.session.scalars(select(UserSession)).all() == []


def test_login_rejects_unknown_fields(client: TestClient, world: World) -> None:
    response = client.post(
        "/api/auth/login",
        json={"username": "uji.operator.a", "password": TEST_PASSWORD, "role": "STAF_DINAS"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_me_requires_session(client: TestClient, world: World) -> None:
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    message = "Sesi Anda berakhir. Silakan masuk kembali."
    assert response.json() == {"error": {"code": "UNAUTHENTICATED", "message": message}}


def test_me_with_session(client: TestClient, world: World) -> None:
    _login(client, "uji.pimpinan")
    response = client.get("/api/auth/me")
    assert response.status_code == 200
    assert response.json()["role"] == "PIMPINAN"


def test_me_rejects_unknown_token(client: TestClient, world: World) -> None:
    client.cookies.set(COOKIE_NAME, "token-rekaan-yang-tidak-ada")
    assert client.get("/api/auth/me").status_code == 401


def test_me_rejects_expired_session(client: TestClient, world: World) -> None:
    _login(client, "uji.operator.a")
    world.session.execute(
        update(UserSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    world.session.commit()
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_session_expiry_follows_ttl_setting(client: TestClient, world: World) -> None:
    _login(client, "uji.operator.a")
    row = world.session.scalars(select(UserSession)).one()
    ttl = timedelta(hours=get_settings().SESSION_TTL_HOURS)
    assert abs((row.expires_at - row.created_at) - ttl) < timedelta(minutes=1)


def test_me_rejects_session_of_deactivated_user(client: TestClient, world: World) -> None:
    _login(client, "uji.operator.a")
    world.session.execute(
        update(User).where(User.id == world.users.operator_a.id).values(is_active=False)
    )
    world.session.commit()
    assert client.get("/api/auth/me").status_code == 401


def test_logout_revokes_session_on_server(client: TestClient, world: World) -> None:
    token = _login(client, "uji.operator.a").cookies[COOKIE_NAME]

    response = client.post("/api/auth/logout")
    assert response.status_code == 204
    cleared = response.headers["set-cookie"].lower()
    assert cleared.startswith(f"{COOKIE_NAME}=") and "max-age=0" in cleared

    row = world.session.scalars(select(UserSession)).one()
    world.session.refresh(row)
    assert row.revoked_at is not None
    # Token lama yang dikirim ulang (mis. salinan cookie) tetap ditolak: dicabut di server.
    client.cookies.set(COOKIE_NAME, token)
    assert client.get("/api/auth/me").status_code == 401


def test_logout_requires_session(client: TestClient, world: World) -> None:
    assert client.post("/api/auth/logout").status_code == 401


def test_password_hash_never_in_responses(client: TestClient, world: World) -> None:
    texts = [_login(client, "uji.operator.a").text, client.get("/api/auth/me").text]
    for text in texts:
        assert "password" not in text and "argon2" not in text and TEST_PASSWORD not in text


def test_logs_contain_no_password_or_token(
    client: TestClient, world: World, app_caplog: AppLogCapture
) -> None:
    _login(client, "uji.operator.a", "kata-sandi-salah-penanda")
    token = _login(client, "uji.operator.a").cookies[COOKIE_NAME]
    client.get("/api/auth/me")
    client.post("/api/auth/logout")
    client.get("/api/auth/me")

    output = app_caplog.text
    assert "event=http_request" in output  # log memang tertangkap
    for secret in (TEST_PASSWORD, "kata-sandi-salah-penanda", token, "uji.operator.a"):
        assert secret not in output
