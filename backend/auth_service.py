"""Authentication, password validation, Email OTP, and Google OAuth helpers for RoleFlow.

Keeping all security logic in one small module makes it easy for beginners to trace:
- Password strength rules + bcrypt hashing
- JWT session tokens (`Authorization: Bearer <token>`)
- 6-digit Email OTP generation, hashing, expiry, and SMTP delivery
- Google OAuth 2.0 flow (with a safe local-dev fallback when keys aren't configured yet)
"""

from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets
import smtplib
from urllib.parse import urlencode

import bcrypt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
import jwt
import requests as http_requests
from sqlmodel import Session

from database import get_session
from models import User, UserResponse

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(dotenv_path=BASE_DIR / ".env")

# Generate a per-process ephemeral secret for local dev if AUTH_SECRET_KEY isn't set.
# In production (e.g. Vercel), always set AUTH_SECRET_KEY so tokens stay valid across cold starts.
_DEV_FALLBACK_SECRET = secrets.token_urlsafe(32)
JWT_ALGORITHM = "HS256"
OTP_TTL_MINUTES = 10

bearer_scheme = HTTPBearer(auto_error=False)


def get_environment() -> str:
    return os.getenv("ENVIRONMENT", "development").strip().lower() or "development"


def get_secret_key() -> str:
    configured = os.getenv("AUTH_SECRET_KEY", "").strip()
    if configured and configured != "replace_with_a_long_random_secret_string":
        return configured
    if get_environment() == "production":
        raise RuntimeError("AUTH_SECRET_KEY must be set in production.")
    return _DEV_FALLBACK_SECRET


def get_frontend_url() -> str:
    return os.getenv("FRONTEND_URL", "http://localhost:5173").strip().rstrip("/")


# ---------------------------------------------------------------------------
# 1. Password Validation & Hashing
# ---------------------------------------------------------------------------


def validate_password_rules(password: str) -> list[str]:
    """Return a list of unmet password requirements (empty list means valid)."""
    errors: list[str] = []
    if len(password) < 8:
        errors.append("at least 8 characters")
    if not re.search(r"[A-Z]", password):
        errors.append("at least 1 uppercase letter")
    if not re.search(r"[a-z]", password):
        errors.append("at least 1 lowercase letter")
    if not re.search(r"[0-9]", password):
        errors.append("at least 1 number")
    if not re.search(r"[^A-Za-z0-9\s]", password):
        errors.append("at least 1 special character")
    return errors


def enforce_password_rules(password: str) -> None:
    """Raise HTTP 422 if the password violates any security rule."""
    unmet = validate_password_rules(password)
    if unmet:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Password must include {', '.join(unmet)}.",
        )


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt with a random salt."""
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password must be 72 bytes or fewer.",
        )
    hashed = bcrypt.hashpw(password_bytes, bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against its stored bcrypt hash."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# 2. JWT Session Tokens & Current User Dependency
# ---------------------------------------------------------------------------


def create_access_token(user: User) -> str:
    """Create a signed JWT access token for the authenticated user."""
    expire_minutes = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "10080"))
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "iat": now,
        "exp": now + timedelta(minutes=expire_minutes),
    }
    return jwt.encode(payload, get_secret_key(), algorithm=JWT_ALGORITHM)


def user_to_response(user: User) -> UserResponse:
    """Strip sensitive fields (password_hash, otp_code_hash) before returning user data."""
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        auth_provider=user.auth_provider,
        is_email_verified=user.is_email_verified,
        created_at=user.created_at,
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: Session = Depends(get_session),
) -> User:
    """FastAPI dependency that validates the Bearer token and loads the User from DB."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please sign in to access your RoleFlow workspace.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    try:
        payload = jwt.decode(token, get_secret_key(), algorithms=[JWT_ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session expired or is invalid. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


# ---------------------------------------------------------------------------
# 3. Email OTP Helpers (6-digit code, 10-minute expiry, HMAC-SHA256 hash)
# ---------------------------------------------------------------------------


def generate_otp_code() -> str:
    """Generate a cryptographically secure 6-digit OTP string."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp_code(email: str, otp_code: str) -> str:
    """Hash a 6-digit OTP bound to the user's email using HMAC-SHA256."""
    message = f"{email.strip().lower()}:{otp_code.strip()}".encode("utf-8")
    return hmac.new(get_secret_key().encode("utf-8"), message, hashlib.sha256).hexdigest()


def verify_otp_code(email: str, otp_code: str, stored_hash: str) -> bool:
    """Constant-time check for an OTP hash."""
    expected = hash_otp_code(email, otp_code)
    return hmac.compare_digest(expected, stored_hash)


def is_otp_expired(expires_at: datetime | None) -> bool:
    """Check whether an OTP expiry timestamp is in the past (handles naive SQLite datetimes)."""
    if expires_at is None:
        return True
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) > expires_at


def is_smtp_configured() -> bool:
    return bool(
        os.getenv("SMTP_HOST", "").strip()
        and os.getenv("SMTP_USER", "").strip()
        and os.getenv("SMTP_PASSWORD", "").strip()
    )


def send_otp_email(recipient_email: str, otp_code: str) -> tuple[bool, str | None]:
    """Send the 6-digit OTP via SMTP if configured, or return a dev hint locally.

    Returns:
        (sent_via_smtp, dev_otp_hint)
    """
    if is_smtp_configured():
        host = os.getenv("SMTP_HOST", "").strip()
        port = int(os.getenv("SMTP_PORT", "587"))
        username = os.getenv("SMTP_USER", "").strip()
        password = os.getenv("SMTP_PASSWORD", "").strip()
        sender = os.getenv("SMTP_FROM_EMAIL", username).strip() or username

        msg = EmailMessage()
        msg["Subject"] = f"{otp_code} is your RoleFlow sign-in code"
        msg["From"] = sender
        msg["To"] = recipient_email
        msg.set_content(
            f"Your RoleFlow verification code is: {otp_code}\n\n"
            f"This code expires in {OTP_TTL_MINUTES} minutes.\n"
            "If you did not request this code, you can safely ignore this email."
        )

        with smtplib.SMTP(host, port, timeout=15) as server:
            server.starttls()
            server.login(username, password)
            server.send_message(msg)
        return True, None

    # Local dev fallback when SMTP credentials are not configured yet
    print(f"[RoleFlow Dev OTP] Verification code for {recipient_email}: {otp_code}")
    if get_environment() == "production":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email delivery is not configured on this server (missing SMTP settings).",
        )
    return False, otp_code


# ---------------------------------------------------------------------------
# 4. Google OAuth 2.0 Helpers
# ---------------------------------------------------------------------------


def is_google_oauth_configured() -> bool:
    return bool(
        os.getenv("GOOGLE_CLIENT_ID", "").strip()
        and os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    )


def create_oauth_state() -> str:
    """Create a short-lived signed state parameter to protect Google OAuth against CSRF."""
    now = datetime.now(timezone.utc)
    payload = {
        "purpose": "google_oauth",
        "nonce": secrets.token_urlsafe(12),
        "exp": now + timedelta(minutes=10),
    }
    return jwt.encode(payload, get_secret_key(), algorithm=JWT_ALGORITHM)


def verify_oauth_state(state: str) -> bool:
    try:
        payload = jwt.decode(state, get_secret_key(), algorithms=[JWT_ALGORITHM])
        return payload.get("purpose") == "google_oauth"
    except jwt.PyJWTError:
        return False


def build_google_auth_url(state: str) -> str:
    """Build the Google OAuth 2.0 authorization redirect URL."""
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    redirect_uri = os.getenv(
        "GOOGLE_REDIRECT_URI",
        "http://127.0.0.1:8000/api/auth/google/callback",
    ).strip()
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "offline",
        "prompt": "select_account",
        "state": state,
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"


def exchange_google_code_for_user(code: str) -> dict[str, str]:
    """Exchange the authorization code with Google and verify the returned ID token."""
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv(
        "GOOGLE_REDIRECT_URI",
        "http://127.0.0.1:8000/api/auth/google/callback",
    ).strip()

    token_resp = http_requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=15,
    )
    if not token_resp.ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not verify your Google login code. Please try again.",
        )

    tokens = token_resp.json()
    raw_id_token = tokens.get("id_token")
    if not raw_id_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google did not return an ID token.",
        )

    id_info = google_id_token.verify_oauth2_token(
        raw_id_token,
        google_requests.Request(),
        client_id,
    )
    email = str(id_info.get("email", "")).strip().lower()
    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your Google account did not share an email address.",
        )

    return {
        "email": email,
        "full_name": str(id_info.get("name", "")).strip() or email.split("@")[0],
    }
