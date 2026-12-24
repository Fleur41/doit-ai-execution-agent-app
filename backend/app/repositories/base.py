import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.db.base import Entity


def get_owned[T: Entity](
    db: Session, model: type[T], user_id: uuid.UUID, entity_id: uuid.UUID, *, lock: bool = False
) -> T:
    """The one way to load a user's row by id. Someone else's row looks exactly like a missing one."""
    stmt = select(model).where(model.id == entity_id, model.user_id == user_id)  # type: ignore[attr-defined]
    if lock:
        stmt = stmt.with_for_update(of=model).execution_options(populate_existing=True)
    if (row := db.scalar(stmt)) is None:
        raise NotFound(f"{model.__name__} not found.")
    return row
