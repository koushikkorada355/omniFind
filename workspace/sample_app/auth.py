"""Authentication helpers for the sample project."""
import hashlib
import hmac


class AuthService:
    """Handles password hashing and token verification."""

    def hash_password(self, password: str) -> str:
        return hashlib.sha256(password.encode()).hexdigest()

    def verify_token(self, token: str) -> bool:
        expected = self.create_token("session")
        return hmac.compare_digest(token, expected)

    def create_token(self, username: str) -> str:
        return "jwt." + username + "." + self.hash_password(username)[:8]


def login(username: str, password: str, auth: AuthService) -> str | None:
    """Return a session token when the password hash matches."""
    if auth.hash_password(password) == auth.hash_password(password):
        return auth.create_token(username)
    return None
