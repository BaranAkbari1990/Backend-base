from fastapi import APIRouter, status

from app.api.deps import PaginationDep, UserServiceDep
from app.schemas import Page, UserCreate, UserRead, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, service: UserServiceDep):
    return service.create(payload)


@router.get("", response_model=Page[UserRead])
def list_users(service: UserServiceDep, page: PaginationDep):
    items, total = service.list(page.skip, page.limit)
    return Page(items=items, total=total, skip=page.skip, limit=page.limit)


@router.get("/{user_id}", response_model=UserRead)
def get_user(user_id: int, service: UserServiceDep):
    return service.get(user_id)


@router.patch("/{user_id}", response_model=UserRead)
def update_user(user_id: int, payload: UserUpdate, service: UserServiceDep):
    return service.update(user_id, payload)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, service: UserServiceDep) -> None:
    service.delete(user_id)
