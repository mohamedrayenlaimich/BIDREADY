from datetime import datetime, timedelta, timezone
import logging
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi import HTTPException

from app.config import Settings
from app.core import security


@pytest.fixture
def jwt_key_pair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


@pytest.fixture
def es256_key_pair():
    private_key = ec.generate_private_key(ec.SECP256R1())
    return private_key, private_key.public_key()


def issue_token(
    private_key,
    *,
    issuer: str,
    user_id=None,
    expires_delta=timedelta(minutes=5),
    issued_at_delta=timedelta(),
    audience: str = "authenticated",
    include_subject: bool = True,
):
    now = datetime.now(timezone.utc)
    claims = {
        "email": "verified@example.test",
        "user_metadata": {"full_name": "Verified User"},
        "iss": issuer,
        "aud": audience,
        "iat": now + issued_at_delta,
        "exp": now + expires_delta,
    }
    if include_subject:
        claims["sub"] = str(user_id or uuid4())
    return jwt.encode(
        claims,
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )


def install_test_jwks(monkeypatch, settings: Settings, public_key) -> None:
    def create_client(url: str):
        assert url == settings.supabase_jwks_url

        def find_signing_key(token: str):
            assert jwt.get_unverified_header(token)["kid"] == "test-key"
            return SimpleNamespace(key=public_key)

        return SimpleNamespace(get_signing_key_from_jwt=find_signing_key)

    monkeypatch.setattr(security, "get_jwks_client", create_client)


def test_valid_supabase_token_yields_verified_identity(monkeypatch, jwt_key_pair) -> None:
    private_key, public_key = jwt_key_pair
    settings = Settings(supabase_url="https://project.supabase.co")
    install_test_jwks(monkeypatch, settings, public_key)
    user_id = uuid4()
    token = issue_token(
        private_key,
        issuer=settings.supabase_issuer,
        user_id=user_id,
    )

    claims = security.decode_supabase_access_token(token, settings)
    user = security.authenticated_user_from_claims(claims)

    assert user.id == user_id
    assert user.email == "verified@example.test"
    assert user.full_name == "Verified User"


def test_small_future_issued_at_clock_skew_is_accepted(monkeypatch, jwt_key_pair) -> None:
    private_key, public_key = jwt_key_pair
    settings = Settings(supabase_url="https://project.supabase.co")
    install_test_jwks(monkeypatch, settings, public_key)
    token = issue_token(
        private_key,
        issuer=settings.supabase_issuer,
        issued_at_delta=timedelta(seconds=5),
    )

    claims = security.decode_supabase_access_token(token, settings)

    assert claims["aud"] == "authenticated"


def test_future_issued_at_beyond_clock_skew_is_rejected(monkeypatch, jwt_key_pair, caplog) -> None:
    caplog.set_level(logging.WARNING, logger="app.core.security")
    private_key, public_key = jwt_key_pair
    settings = Settings(supabase_url="https://project.supabase.co")
    install_test_jwks(monkeypatch, settings, public_key)
    token = issue_token(
        private_key,
        issuer=settings.supabase_issuer,
        issued_at_delta=timedelta(seconds=security.JWT_CLOCK_SKEW_LEEWAY_SECONDS + 5),
    )

    with pytest.raises(HTTPException) as error:
        security.decode_supabase_access_token(token, settings)

    assert error.value.status_code == 401
    assert "reason=token_not_yet_valid" in caplog.text
    assert token not in caplog.text


def test_valid_es256_supabase_token_is_verified(monkeypatch, es256_key_pair) -> None:
    private_key, public_key = es256_key_pair
    settings = Settings(supabase_url="https://project.supabase.co")
    install_test_jwks(monkeypatch, settings, public_key)
    token = jwt.encode(
        {
            "sub": str(uuid4()),
            "iss": settings.supabase_issuer,
            "aud": "authenticated",
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        private_key,
        algorithm="ES256",
        headers={"kid": "test-key"},
    )

    claims = security.decode_supabase_access_token(token, settings)

    assert claims["aud"] == "authenticated"


def test_wrong_issuer_is_rejected_and_logged_without_token(monkeypatch, jwt_key_pair, caplog) -> None:
    caplog.set_level(logging.WARNING, logger="app.core.security")
    private_key, public_key = jwt_key_pair
    settings = Settings(supabase_url="https://project.supabase.co")
    install_test_jwks(monkeypatch, settings, public_key)
    token = issue_token(private_key, issuer="https://attacker.example/auth/v1")

    with pytest.raises(HTTPException) as error:
        security.decode_supabase_access_token(token, settings)

    assert error.value.status_code == 401
    assert "reason=issuer_mismatch" in caplog.text
    assert token not in caplog.text


def test_wrong_audience_is_rejected_and_logged(monkeypatch, jwt_key_pair, caplog) -> None:
    caplog.set_level(logging.WARNING, logger="app.core.security")
    private_key, public_key = jwt_key_pair
    settings = Settings(supabase_url="https://project.supabase.co")
    install_test_jwks(monkeypatch, settings, public_key)
    token = issue_token(
        private_key,
        issuer=settings.supabase_issuer,
        audience="wrong-audience",
    )

    with pytest.raises(HTTPException) as error:
        security.decode_supabase_access_token(token, settings)

    assert error.value.status_code == 401
    assert "reason=audience_mismatch" in caplog.text
    assert token not in caplog.text


def test_expired_token_is_rejected_and_logged(monkeypatch, jwt_key_pair, caplog) -> None:
    caplog.set_level(logging.WARNING, logger="app.core.security")
    private_key, public_key = jwt_key_pair
    settings = Settings(supabase_url="https://project.supabase.co")
    install_test_jwks(monkeypatch, settings, public_key)
    token = issue_token(
        private_key,
        issuer=settings.supabase_issuer,
        expires_delta=timedelta(seconds=-(security.JWT_CLOCK_SKEW_LEEWAY_SECONDS + 5)),
    )

    with pytest.raises(HTTPException) as error:
        security.decode_supabase_access_token(token, settings)

    assert error.value.status_code == 401
    assert "reason=expired_token" in caplog.text
    assert token not in caplog.text


def test_invalid_signature_is_rejected_and_logged(monkeypatch, jwt_key_pair, caplog) -> None:
    caplog.set_level(logging.WARNING, logger="app.core.security")
    _, public_key = jwt_key_pair
    settings = Settings(supabase_url="https://project.supabase.co")
    install_test_jwks(monkeypatch, settings, public_key)
    wrong_private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = issue_token(wrong_private_key, issuer=settings.supabase_issuer)

    with pytest.raises(HTTPException) as error:
        security.decode_supabase_access_token(token, settings)

    assert error.value.status_code == 401
    assert "reason=invalid_signature" in caplog.text
    assert token not in caplog.text


def test_missing_subject_is_rejected_and_logged(monkeypatch, jwt_key_pair, caplog) -> None:
    caplog.set_level(logging.WARNING, logger="app.core.security")
    private_key, public_key = jwt_key_pair
    settings = Settings(supabase_url="https://project.supabase.co")
    install_test_jwks(monkeypatch, settings, public_key)
    token = issue_token(
        private_key,
        issuer=settings.supabase_issuer,
        include_subject=False,
    )

    with pytest.raises(HTTPException) as error:
        security.decode_supabase_access_token(token, settings)

    assert error.value.status_code == 401
    assert "reason=missing_required_claim" in caplog.text
    assert token not in caplog.text


def test_non_string_subject_is_rejected_and_logged(monkeypatch, jwt_key_pair, caplog) -> None:
    caplog.set_level(logging.WARNING, logger="app.core.security")
    private_key, public_key = jwt_key_pair
    settings = Settings(supabase_url="https://project.supabase.co")
    install_test_jwks(monkeypatch, settings, public_key)
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": 123,
            "iss": settings.supabase_issuer,
            "aud": "authenticated",
            "iat": now,
            "exp": now + timedelta(minutes=5),
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )

    with pytest.raises(HTTPException) as error:
        security.decode_supabase_access_token(token, settings)

    assert error.value.status_code == 401
    assert "reason=invalid_subject" in caplog.text
    assert token not in caplog.text


def test_invalid_issued_at_is_rejected_and_logged(monkeypatch, jwt_key_pair, caplog) -> None:
    caplog.set_level(logging.WARNING, logger="app.core.security")
    private_key, public_key = jwt_key_pair
    settings = Settings(supabase_url="https://project.supabase.co")
    install_test_jwks(monkeypatch, settings, public_key)
    token = jwt.encode(
        {
            "sub": str(uuid4()),
            "iss": settings.supabase_issuer,
            "aud": "authenticated",
            "iat": "not-a-timestamp",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )

    with pytest.raises(HTTPException) as error:
        security.decode_supabase_access_token(token, settings)

    assert error.value.status_code == 401
    assert "reason=invalid_issued_at" in caplog.text
    assert token not in caplog.text


def test_not_yet_valid_token_is_rejected_and_logged(monkeypatch, jwt_key_pair, caplog) -> None:
    caplog.set_level(logging.WARNING, logger="app.core.security")
    private_key, public_key = jwt_key_pair
    settings = Settings(supabase_url="https://project.supabase.co")
    install_test_jwks(monkeypatch, settings, public_key)
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": str(uuid4()),
            "iss": settings.supabase_issuer,
            "aud": "authenticated",
            "iat": now,
            "nbf": now + timedelta(minutes=5),
            "exp": now + timedelta(minutes=10),
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )

    with pytest.raises(HTTPException) as error:
        security.decode_supabase_access_token(token, settings)

    assert error.value.status_code == 401
    assert "reason=token_not_yet_valid" in caplog.text
    assert token not in caplog.text


def test_unsupported_signing_algorithm_is_rejected_and_logged(caplog) -> None:
    caplog.set_level(logging.WARNING, logger="app.core.security")
    settings = Settings(supabase_url="https://project.supabase.co")
    token = jwt.encode({"sub": str(uuid4())}, "x" * 64, algorithm="HS512")

    with pytest.raises(HTTPException) as error:
        security.decode_supabase_access_token(token, settings)

    assert error.value.status_code == 401
    assert "reason=unsupported_signing_algorithm" in caplog.text
    assert token not in caplog.text


def test_authentication_fails_closed_when_supabase_is_not_configured() -> None:
    with pytest.raises(HTTPException) as error:
        security.decode_supabase_access_token("token", Settings(_env_file=None))

    assert error.value.status_code == 503


def test_malformed_token_is_rejected_and_logged_when_supabase_is_configured(caplog) -> None:
    caplog.set_level(logging.WARNING, logger="app.core.security")
    settings = Settings(
        _env_file=None,
        supabase_url="https://project.supabase.co",
    )

    with pytest.raises(HTTPException) as error:
        security.decode_supabase_access_token("not-a-jwt", settings)

    assert error.value.status_code == 401
    assert "reason=malformed_token" in caplog.text
    assert "not-a-jwt" not in caplog.text


def test_legacy_hs256_tokens_require_server_side_signing_secret() -> None:
    settings = Settings(
        supabase_url="https://project.supabase.co",
        supabase_jwt_secret="server-only-signing-secret-for-tests-32-bytes",
    )
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": str(uuid4()),
            "iss": settings.supabase_issuer,
            "aud": "authenticated",
            "iat": now,
            "exp": now + timedelta(minutes=5),
        },
        settings.supabase_jwt_secret,
        algorithm="HS256",
    )

    assert security.decode_supabase_access_token(token, settings)["aud"] == "authenticated"


def test_missing_bearer_token_is_rejected_and_logged(caplog) -> None:
    caplog.set_level(logging.WARNING, logger="app.core.security")
    with pytest.raises(HTTPException) as error:
        security.get_current_user(credentials=None, settings=Settings())

    assert error.value.status_code == 401
    assert "reason=missing_bearer_token" in caplog.text
