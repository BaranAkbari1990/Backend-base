from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.item import Item
from app.models.user import User
from app.repositories.item import ItemRepository
from app.schemas.item import ItemCreate, ItemUpdate


class ItemService:
    def __init__(self, db: Session):
        self.repo = ItemRepository(db)

    def get(self, item_id: int) -> Item:
        item = self.repo.get(item_id)
        if not item:
            raise NotFoundError(f"Item {item_id} not found")
        return item

    def list(self, skip: int, limit: int, owner_id: int | None = None) -> tuple[list[Item], int]:
        filters = {"owner_id": owner_id} if owner_id is not None else {}
        return self.repo.list(skip=skip, limit=limit, **filters)

    def create(self, payload: ItemCreate, current_user: User) -> Item:
        return self.repo.create({**payload.model_dump(), "owner_id": current_user.id})

    def update(self, item_id: int, payload: ItemUpdate, current_user: User) -> Item:
        item = self._get_owned(item_id, current_user)
        return self.repo.update(item, payload.model_dump(exclude_unset=True))

    def delete(self, item_id: int, current_user: User) -> None:
        self.repo.delete(self._get_owned(item_id, current_user))

    def _get_owned(self, item_id: int, current_user: User) -> Item:
        item = self.get(item_id)
        if item.owner_id != current_user.id:
            raise ForbiddenError("You can only change your own items")
        return item
