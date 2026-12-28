from typing import Annotated

from fastapi import Depends, Query
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db
from app.integrations.groq import GroqClient, get_http_client
from app.models.user import User
from app.services.auth import AuthService
from app.services.item import ItemService
from app.services.task import TaskService
from app.services.task_group import TaskGroupService
from app.services.user import UserService

DbSession = Annotated[AsyncSession, Depends(get_db)]

# Reads "Authorization: Bearer <token>" and powers the "Authorize" button in /docs
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_PREFIX}/auth/login")


async def get_auth_service(db: DbSession) -> AuthService:
    return AuthService(db)


async def get_user_service(db: DbSession) -> UserService:
    return UserService(db)


async def get_item_service(db: DbSession) -> ItemService:
    return ItemService(db)


async def get_task_service(db: DbSession) -> TaskService:
    return TaskService(db)


async def get_task_group_service(db: DbSession) -> TaskGroupService:
    return TaskGroupService(db)


async def get_groq() -> GroqClient:
    return GroqClient(get_http_client())


GroqDep = Annotated[GroqClient, Depends(get_groq)]

AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
ItemServiceDep = Annotated[ItemService, Depends(get_item_service)]
TaskServiceDep = Annotated[TaskService, Depends(get_task_service)]
TaskGroupServiceDep = Annotated[TaskGroupService, Depends(get_task_group_service)]


async def get_current_user(token: Annotated[str, Depends(oauth2_scheme)], auth: AuthServiceDep) -> User:
    """Add `CurrentUser` to an endpoint's parameters to require login."""
    return await auth.user_from_token(token)


CurrentUser = Annotated[User, Depends(get_current_user)]


class Pagination:
    def __init__(
        self,
        skip: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ):
        self.skip = skip
        self.limit = limit


PaginationDep = Annotated[Pagination, Depends()]
