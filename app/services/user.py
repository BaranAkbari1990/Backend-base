from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.security import hash_password
from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate, UserUpdate


class UserService:
    """Business rules for users. Endpoints call this, never the repository directly."""

    def __init__(self, db: AsyncSession):
        self.repo = UserRepository(db)

    async def get(self, user_id: int) -> User:
        user = await self.repo.get(user_id)
        if not user:
            raise NotFoundError(f"User {user_id} not found", code="user_not_found")
        return user

    async def list(self, skip: int, limit: int) -> tuple[list[User], int]:
        return await self.repo.list(skip=skip, limit=limit)

    async def create(self, payload: UserCreate) -> User:
        if await self.repo.get_by_email(payload.email):
            raise ConflictError("Email already registered", code="email_taken")
        data = payload.model_dump(exclude={"password"})
        # Hashing is slow CPU work; in a thread it doesn't freeze every other request.
        data["hashed_password"] = await run_in_threadpool(hash_password, payload.password)
        return await self.repo.create(data)

    async def update(self, user_id: int, payload: UserUpdate, current_user: User) -> User:
        user = await self.get(user_id)
        self._ensure_self(user, current_user)
        data = payload.model_dump(exclude_unset=True)
        if "email" in data and data["email"] != user.email and await self.repo.get_by_email(data["email"]):
            raise ConflictError("Email already registered", code="email_taken")
        if password := data.pop("password", None):
            data["hashed_password"] = await run_in_threadpool(hash_password, password)
        return await self.repo.update(user, data)

    async def delete(self, user_id: int, current_user: User) -> None:
        user = await self.get(user_id)
        self._ensure_self(user, current_user)
        await self.repo.delete(user)

    @staticmethod
    def _ensure_self(user: User, current_user: User) -> None:
        if user.id != current_user.id:
            raise ForbiddenError("You can only change your own account")
