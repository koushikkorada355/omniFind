"""Sample application entry points. Run: python -m sample_app.app (from workspace/)."""
from .auth import AuthService, login

auth_service = AuthService()


def main() -> None:
    token = login("alice", "secret123", auth_service)
    print("logged in:", auth_service.verify_token(token or ""))


if __name__ == "__main__":
    main()
