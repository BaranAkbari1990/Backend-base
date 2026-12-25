from fastapi import APIRouter, status

from app.api.deps import CurrentUser, PaginationDep, UserServiceDep
from app.models.user import User
from app.schemas import Page, UserRead, UserUpdate

# Every route here requires login. New accounts are created via POST /auth/register.
router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=Page[UserRead])
async def list_users(service: UserServiceDep, page: PaginationDep, _: CurrentUser) -> Page[UserRead]:
    items, total = await service.list(page.skip, page.limit)
    return Page(items=items, total=total, skip=page.skip, limit=page.limit)


@router.get("/{user_id}", response_model=UserRead)
async def get_user(user_id: int, service: UserServiceDep, _: CurrentUser) -> User:
    return await service.get(user_id)


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(user_id: int, payload: UserUpdate, service: UserServiceDep, current_user: CurrentUser) -> User:
    return await service.update(user_id, payload, current_user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: int, service: UserServiceDep, current_user: CurrentUser) -> None:
    await service.delete(user_id, current_user)
