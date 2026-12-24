from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import UnauthorizedError
from app.core.security import DUMMY_HASH, create_access_token, decode_access_token, verify_password
from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.auth import Token


class AuthService:
    def __init__(self, db: AsyncSession):
        self.users = UserRepository(db)

    async def login(self, email: str, password: str) -> Token:
        user = await self.users.get_by_email(email)
        # Same message for wrong email and wrong password, so emails can't be probed.
        # verify_password is slow on purpose, so it runs in a thread (see services/user.py).
        hashed = user.hashed_password if user else DUMMY_HASH
        if not await run_in_threadpool(verify_password, password, hashed) or not user:
            raise UnauthorizedError("Incorrect email or password", code="invalid_credentials")
        if not user.is_active:
            raise UnauthorizedError("User is inactive", code="inactive_user")
        return Token(
            access_token=create_access_token(user.id),
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    async def user_from_token(self, token: str) -> User:
        user_id = decode_access_token(token)
        user = await self.users.get(user_id) if user_id is not None else None
        if not user or not user.is_active:
            raise UnauthorizedError("Could not validate credentials", code="invalid_token")
        return user
