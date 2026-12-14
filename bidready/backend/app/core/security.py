from functools import lru_cache
import logging
from typing import Any
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import (
    ExpiredSignatureError,
    ImmatureSignatureError,
    InvalidIssuedAtError,
    InvalidJTIError,
    InvalidAudienceError,
    InvalidIssuerError,
    InvalidSignatureError,
    InvalidSubjectError,
    InvalidTokenError,
    MissingRequiredClaimError,
    PyJWKClientConnectionError,
    PyJWKClientError,
    PyJWTError,
)
from pydantic import BaseModel, ValidationError

from app.config import Settings, get_settings

bearer_scheme = HTTPBearer(auto_error=False)
SUPPORTED_JWT_ALGORITHMS = ("ES256", "RS256")
JWT_CLOCK_SKEW_LEEWAY_SECONDS = 30
logger = logging.getLogger(__name__)


def _log_auth_rejection(reason: str) -> None:
    logger.warning("Authentication rejected: reason=%s", reason)


class AuthenticatedUser(BaseModel):
    id: UUID
    email: str | None = None
    full_name: str | None = None


@lru_cache
def get_jwks_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_keys=True, lifespan=300)


def decode_supabase_access_token(token: str, settings: Settings) -> dict[str, Any]:
    jwks_url = settings.supabase_jwks_url
    issuer = settings.supabase_issuer
    if not jwks_url or not issuer:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase authentication is not configured.",
        )

    try:
        algorithm = jwt.get_unverified_header(token).get("alg")
    except InvalidTokenError as exc:
        _log_auth_rejection("malformed_token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if algorithm == "HS256":
        if not settings.supabase_jwt_secret:
            _log_auth_rejection("signing_algorithm_not_configured")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="This Supabase signing algorithm is not configured.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        key: Any = settings.supabase_jwt_secret
    elif algorithm in SUPPORTED_JWT_ALGORITHMS:
        try:
            key = get_jwks_client(jwks_url).get_signing_key_from_jwt(token).key
        except PyJWKClientConnectionError as exc:
            logger.warning("Authentication check unavailable: reason=jwks_unavailable")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase signing keys are currently unavailable.",
            ) from exc
        except PyJWKClientError as exc:
            _log_auth_rejection("signing_key_not_found")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid access token.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc
    else:
        _log_auth_rejection("unsupported_signing_algorithm")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unsupported access token signing algorithm.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        return jwt.decode(
            token,
            key,
            algorithms=[algorithm],
            audience="authenticated",
            issuer=issuer,
            leeway=JWT_CLOCK_SKEW_LEEWAY_SECONDS,
            options={"require": ["exp", "iat", "sub", "iss", "aud"]},
        )
    except ExpiredSignatureError as exc:
        _log_auth_rejection("expired_token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except InvalidSignatureError as exc:
        _log_auth_rejection("invalid_signature")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token signature.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except InvalidIssuerError as exc:
        _log_auth_rejection("issuer_mismatch")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token issuer.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except InvalidAudienceError as exc:
        _log_auth_rejection("audience_mismatch")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token audience.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except MissingRequiredClaimError as exc:
        _log_auth_rejection("missing_required_claim")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token is missing a required claim.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except ImmatureSignatureError as exc:
        _log_auth_rejection("token_not_yet_valid")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token is not yet valid.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except InvalidIssuedAtError as exc:
        _log_auth_rejection("invalid_issued_at")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has an invalid issued-at claim.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except InvalidSubjectError as exc:
        _log_auth_rejection("invalid_subject")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has an invalid subject claim.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except InvalidJTIError as exc:
        _log_auth_rejection("invalid_token_id")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has an invalid token identifier.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except PyJWTError as exc:
        _log_auth_rejection("invalid_token_claims")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def authenticated_user_from_claims(claims: dict[str, Any]) -> AuthenticatedUser:
    try:
        metadata = claims.get("user_metadata")
        full_name = metadata.get("full_name") if isinstance(metadata, dict) else None
        return AuthenticatedUser(
            id=claims["sub"],
            email=claims.get("email"),
            full_name=full_name,
        )
    except (KeyError, ValidationError, TypeError) as exc:
        _log_auth_rejection("invalid_identity_claims")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token does not contain a valid user identity.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        _log_auth_rejection("missing_bearer_token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A bearer access token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    claims = decode_supabase_access_token(credentials.credentials, settings)
    return authenticated_user_from_claims(claims)
