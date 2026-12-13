from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.security import hash_password
from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate, UserUpdate


class UserService:
    """Business rules for users. Endpoints call this, never the repository directly."""

    def __init__(self, db: Session):
        self.repo = UserRepository(db)

    def get(self, user_id: int) -> User:
        user = self.repo.get(user_id)
        if not user:
            raise NotFoundError(f"User {user_id} not found")
        return user

    def list(self, skip: int, limit: int) -> tuple[list[User], int]:
        return self.repo.list(skip=skip, limit=limit)

    def create(self, payload: UserCreate) -> User:
        if self.repo.get_by_email(payload.email):
            raise ConflictError("Email already registered")
        data = payload.model_dump(exclude={"password"})
        data["hashed_password"] = hash_password(payload.password)
        return self.repo.create(data)

    def update(self, user_id: int, payload: UserUpdate, current_user: User) -> User:
        user = self.get(user_id)
        self._ensure_self(user, current_user)
        data = payload.model_dump(exclude_unset=True)
        if "email" in data and data["email"] != user.email and self.repo.get_by_email(data["email"]):
            raise ConflictError("Email already registered")
        if password := data.pop("password", None):
            data["hashed_password"] = hash_password(password)
        return self.repo.update(user, data)

    def delete(self, user_id: int, current_user: User) -> None:
        user = self.get(user_id)
        self._ensure_self(user, current_user)
        self.repo.delete(user)

    @staticmethod
    def _ensure_self(user: User, current_user: User) -> None:
        if user.id != current_user.id:
            raise ForbiddenError("You can only change your own account")
