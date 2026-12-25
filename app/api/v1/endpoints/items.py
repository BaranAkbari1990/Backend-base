from fastapi import APIRouter, status

from app.api.deps import CurrentUser, ItemServiceDep, PaginationDep
from app.models.item import Item
from app.schemas import ItemCreate, ItemRead, ItemUpdate, Page

# Every route here requires login. Only an item's owner can change or delete it.
router = APIRouter(prefix="/items", tags=["items"])


@router.post("", response_model=ItemRead, status_code=status.HTTP_201_CREATED)
async def create_item(payload: ItemCreate, service: ItemServiceDep, current_user: CurrentUser) -> Item:
    return await service.create(payload, current_user)


@router.get("", response_model=Page[ItemRead])
async def list_items(
    service: ItemServiceDep, page: PaginationDep, _: CurrentUser, owner_id: int | None = None
) -> Page[ItemRead]:
    items, total = await service.list(page.skip, page.limit, owner_id=owner_id)
    return Page(items=items, total=total, skip=page.skip, limit=page.limit)


@router.get("/{item_id}", response_model=ItemRead)
async def get_item(item_id: int, service: ItemServiceDep, _: CurrentUser) -> Item:
    return await service.get(item_id)


@router.patch("/{item_id}", response_model=ItemRead)
async def update_item(item_id: int, payload: ItemUpdate, service: ItemServiceDep, current_user: CurrentUser) -> Item:
    return await service.update(item_id, payload, current_user)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(item_id: int, service: ItemServiceDep, current_user: CurrentUser) -> None:
    await service.delete(item_id, current_user)
