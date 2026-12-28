"""What other people promised the user. It is kept from the moment the user sends them the message about it."""

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import utcnow
from app.models import Commitment, User
from app.repositories.base import get_owned
from app.schemas.commitments import Owed


class CommitmentService:
    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user

    def open(self, limit: int = 50) -> Sequence[Commitment]:
        """The most urgent first, and those without a date last."""
        mine = select(Commitment).where(Commitment.user_id == self.user.id, Commitment.done_at.is_(None))
        order = (Commitment.due_at.asc().nulls_last(), Commitment.created_at)
        return self.db.scalars(mine.order_by(*order).limit(limit)).all()

    def track(self, person: str, promises: Sequence[Owed]) -> None:
        """Runs inside the caller's transaction. The same promise from the same meeting is kept only once,
        with the date of the message that was sent last."""
        known: dict[tuple[str, str, str], list[Commitment]] = {}
        for c in self.open(limit=500):
            known.setdefault((c.person.casefold(), c.meeting, c.quote or c.what), []).append(c)
        for p in promises:
            same = known.get((person.casefold(), p.meeting, p.quote or p.what), [])
            moved = [c for c in same if c.what == p.what and c.due_at != p.due_at]
            for c in moved:  # replaced rather than changed, so that the user is reminded again on the new date
                self.db.delete(c)
            if moved or not same:
                self.db.add(Commitment(user_id=self.user.id, person=person, **p.model_dump()))

    def get(self, commitment_id: uuid.UUID) -> Commitment:
        return get_owned(self.db, Commitment, self.user.id, commitment_id)

    def mark(self, commitment_id: uuid.UUID, done: bool) -> Commitment:
        commitment = self.get(commitment_id)
        commitment.done_at = utcnow() if done else None
        self.db.commit()
        return commitment

    def delete(self, commitment_id: uuid.UUID) -> None:
        self.db.delete(self.get(commitment_id))
        self.db.commit()
