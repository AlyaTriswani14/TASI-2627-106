"""Hash kata sandi Argon2id (T023; proposal §3.16, FR-038)."""

from app.auth.password import hash_password, verify_password

PASSWORD = "kata-sandi-sintetis-123"


def test_hash_is_argon2id_and_verifies() -> None:
    hashed = hash_password(PASSWORD)
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, PASSWORD)


def test_wrong_password_rejected() -> None:
    hashed = hash_password(PASSWORD)
    assert not verify_password(hashed, "kata-sandi-salah")


def test_hash_does_not_contain_password() -> None:
    hashed = hash_password(PASSWORD)
    assert PASSWORD not in hashed


def test_malformed_hash_rejected() -> None:
    assert not verify_password("bukan-hash", PASSWORD)
