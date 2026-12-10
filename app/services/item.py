from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.item import Item
from app.repositories.item import ItemRepository
from app.repositories.user import UserRepository
from app.schemas.item import ItemCreate, ItemUpdate


class ItemService:
    def __init__(self, db: Session):
        self.repo = ItemRepository(db)
        self.users = UserRepository(db)

    def get(self, item_id: int) -> Item:
        item = self.repo.get(item_id)
        if not item:
            raise NotFoundError(f"Item {item_id} not found")
        return item

    def list(self, skip: int, limit: int, owner_id: int | None = None) -> tuple[list[Item], int]:
        filters = {"owner_id": owner_id} if owner_id is not None else {}
        return self.repo.list(skip=skip, limit=limit, **filters)

    def create(self, payload: ItemCreate) -> Item:
        if not self.users.get(payload.owner_id):
            raise NotFoundError(f"User {payload.owner_id} not found")
        return self.repo.create(payload.model_dump())

    def update(self, item_id: int, payload: ItemUpdate) -> Item:
        item = self.get(item_id)
        return self.repo.update(item, payload.model_dump(exclude_unset=True))

    def delete(self, item_id: int) -> None:
        self.repo.delete(self.get(item_id))
