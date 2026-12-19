import hmac
import os

from fastapi import Request


def verify_credentials(username: str, password: str) -> bool:
    """Verify login credentials against environment-configured admin account."""
    expected_user = os.environ.get("ADMIN_USERNAME", "admin")
    expected_pass = os.environ.get("ADMIN_PASSWORD", "cafe2026")
    user_ok = hmac.compare_digest(username.strip(), expected_user)
    pass_ok = hmac.compare_digest(password, expected_pass)
    return user_ok and pass_ok


def is_authenticated(request: Request) -> bool:
    """Return True if the current session belongs to an authenticated user."""
    return bool(request.session.get("authenticated"))
