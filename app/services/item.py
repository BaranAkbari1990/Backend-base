from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.item import Item
from app.models.user import User
from app.repositories.item import ItemRepository
from app.schemas.item import ItemCreate, ItemUpdate


class ItemService:
    def __init__(self, db: AsyncSession):
        self.repo = ItemRepository(db)

    async def get(self, item_id: int) -> Item:
        item = await self.repo.get(item_id)
        if not item:
            raise NotFoundError(f"Item {item_id} not found", code="item_not_found")
        return item

    async def list(self, skip: int, limit: int, owner_id: int | None = None) -> tuple[list[Item], int]:
        filters = {"owner_id": owner_id} if owner_id is not None else {}
        return await self.repo.list(skip=skip, limit=limit, **filters)

    async def create(self, payload: ItemCreate, current_user: User) -> Item:
        return await self.repo.create({**payload.model_dump(), "owner_id": current_user.id})

    async def update(self, item_id: int, payload: ItemUpdate, current_user: User) -> Item:
        item = await self._get_owned(item_id, current_user)
        return await self.repo.update(item, payload.model_dump(exclude_unset=True))

    async def delete(self, item_id: int, current_user: User) -> None:
        await self.repo.delete(await self._get_owned(item_id, current_user))

    async def _get_owned(self, item_id: int, current_user: User) -> Item:
        item = await self.get(item_id)
        if item.owner_id != current_user.id:
            raise ForbiddenError("You can only change your own items")
        return item
