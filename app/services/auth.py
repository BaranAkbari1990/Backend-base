from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import UnauthorizedError
from app.core.security import DUMMY_HASH, create_access_token, decode_access_token, verify_password
from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.auth import Token


class AuthService:
    def __init__(self, db: Session):
        self.users = UserRepository(db)

    def login(self, email: str, password: str) -> Token:
        user = self.users.get_by_email(email)
        # Same message for wrong email and wrong password, so emails can't be probed
        if not verify_password(password, user.hashed_password if user else DUMMY_HASH) or not user:
            raise UnauthorizedError("Incorrect email or password")
        if not user.is_active:
            raise UnauthorizedError("User is inactive")
        return Token(
            access_token=create_access_token(user.id),
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    def user_from_token(self, token: str) -> User:
        user_id = decode_access_token(token)
        user = self.users.get(user_id) if user_id is not None else None
        if not user or not user.is_active:
            raise UnauthorizedError("Could not validate credentials")
        return user
