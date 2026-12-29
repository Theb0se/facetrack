"""Session authentication and CSRF protection helpers."""

import secrets
from typing import Optional

from fastapi import HTTPException, Request, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

import app.config as config


def _get_serializer() -> URLSafeTimedSerializer:
    """Create a timed URL-safe serializer using SECRET_KEY."""
    return URLSafeTimedSerializer(config.SECRET_KEY, salt="facetrack-session-v1")


def verify_admin_credentials(username: str, password: str) -> bool:
    """Verify admin credentials using constant-time comparison."""
    user_ok = secrets.compare_digest(username.strip(), config.ADMIN_USERNAME)
    pass_ok = secrets.compare_digest(password, config.ADMIN_PASSWORD)
    return user_ok and pass_ok


def create_session_token(username: str) -> str:
    """Return a signed session token for the authenticated admin."""
    return _get_serializer().dumps({"user": username, "role": "admin"})


def read_session_user(request: Request) -> Optional[str]:
    """Validate the session cookie and return the username if valid, else None."""
    token = request.cookies.get(config.SESSION_COOKIE_NAME)
    if not token:
        return None
    try:
        data = _get_serializer().loads(token, max_age=config.SESSION_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired):
        return None
    user = data.get("user")
    if isinstance(user, str) and secrets.compare_digest(user, config.ADMIN_USERNAME):
        return user
    return None


def set_session_cookie(response: Response, username: str) -> None:
    """Attach a signed HttpOnly session cookie to the response."""
    response.set_cookie(
        key=config.SESSION_COOKIE_NAME,
        value=create_session_token(username),
        max_age=config.SESSION_MAX_AGE_SECONDS,
        httponly=True,
        secure=config.SESSION_COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    """Delete the session cookie from the browser."""
    response.delete_cookie(key=config.SESSION_COOKIE_NAME, path="/")


def get_or_create_csrf_token(request: Request) -> tuple[str, bool]:
    """Return (csrf_token, is_new). Reuses cookie token if already present."""
    existing = request.cookies.get(config.CSRF_COOKIE_NAME)
    if existing and len(existing) >= 32:
        return existing, False
    return secrets.token_urlsafe(32), True


def set_csrf_cookie(response: Response, token: str) -> None:
    """Store the CSRF token in an HttpOnly SameSite=Lax cookie."""
    response.set_cookie(
        key=config.CSRF_COOKIE_NAME,
        value=token,
        max_age=config.SESSION_MAX_AGE_SECONDS,
        httponly=True,
        secure=config.SESSION_COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


def verify_csrf_token(request: Request, submitted_token: Optional[str] = None) -> None:
    """Validate that the submitted CSRF token matches the CSRF cookie."""
    cookie_token = request.cookies.get(config.CSRF_COOKIE_NAME)
    token = submitted_token or request.headers.get(config.CSRF_HEADER_NAME)
    if not cookie_token or not token or not secrets.compare_digest(cookie_token, token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token. Please refresh the page and try again.",
        )


def require_api_admin(request: Request) -> str:
    """FastAPI dependency protecting JSON API endpoints."""
    user = read_session_user(request)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
        )
    return user


def require_api_csrf(request: Request) -> None:
    """FastAPI dependency enforcing CSRF header validation on API mutations."""
    verify_csrf_token(request)
