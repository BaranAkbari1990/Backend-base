from fastapi import APIRouter, status

from app.api.deps import ItemServiceDep, PaginationDep
from app.schemas import ItemCreate, ItemRead, ItemUpdate, Page

router = APIRouter(prefix="/items", tags=["items"])


@router.post("", response_model=ItemRead, status_code=status.HTTP_201_CREATED)
def create_item(payload: ItemCreate, service: ItemServiceDep):
    return service.create(payload)


@router.get("", response_model=Page[ItemRead])
def list_items(service: ItemServiceDep, page: PaginationDep, owner_id: int | None = None):
    items, total = service.list(page.skip, page.limit, owner_id=owner_id)
    return Page(items=items, total=total, skip=page.skip, limit=page.limit)


@router.get("/{item_id}", response_model=ItemRead)
def get_item(item_id: int, service: ItemServiceDep):
    return service.get(item_id)


@router.patch("/{item_id}", response_model=ItemRead)
def update_item(item_id: int, payload: ItemUpdate, service: ItemServiceDep):
    return service.update(item_id, payload)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int, service: ItemServiceDep) -> None:
    service.delete(item_id)
