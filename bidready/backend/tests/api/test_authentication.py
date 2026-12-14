from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.core import security
from app.core.security import get_current_user


def test_current_user_endpoint_requires_and_verifies_bearer_token(
    test_client: TestClient,
    monkeypatch,
) -> None:
    test_client.app.dependency_overrides.pop(get_current_user)
    settings = Settings(supabase_url="https://project.supabase.co")
    test_client.app.dependency_overrides[get_settings] = lambda: settings
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    def create_client(url: str):
        assert url == settings.supabase_jwks_url

        def find_signing_key(token: str):
            assert jwt.get_unverified_header(token)["kid"] == "test-key"
            return SimpleNamespace(key=public_key)

        return SimpleNamespace(get_signing_key_from_jwt=find_signing_key)

    monkeypatch.setattr(security, "get_jwks_client", create_client)

    unauthenticated = test_client.get("/api/v1/auth/me")
    assert unauthenticated.status_code == 401

    user_id = uuid4()
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "email": "token-user@example.test",
            "user_metadata": {"full_name": "Token User"},
            "iss": settings.supabase_issuer,
            "aud": "authenticated",
            "iat": now,
            "exp": now + timedelta(minutes=5),
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )
    authenticated = test_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert authenticated.status_code == 200
    assert authenticated.json() == {
        "id": str(user_id),
        "email": "token-user@example.test",
        "full_name": "Token User",
    }
