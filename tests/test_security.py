from app.core.security import (
    create_access_token,
    csrf_tokens_match,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.config import get_settings


def test_password_is_hashed_and_verifiable():
    encoded = hash_password("correct-horse-battery")
    assert encoded != "correct-horse-battery"
    assert encoded.startswith("$argon2")
    assert verify_password("correct-horse-battery", encoded)
    assert not verify_password("wrong-password", encoded)


def test_access_token_round_trip():
    settings = get_settings()
    original = settings.jwt_secret_key
    settings.jwt_secret_key = "test-secret-that-is-long-enough-for-jwt"
    token = create_access_token(42)
    try:
        assert decode_access_token(token) == 42
        assert decode_access_token(token + "tampered") is None
    finally:
        settings.jwt_secret_key = original


def test_csrf_requires_matching_non_empty_tokens():
    assert csrf_tokens_match("abc", "abc")
    assert not csrf_tokens_match("abc", "xyz")
    assert not csrf_tokens_match(None, None)
