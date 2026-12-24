import uuid

from pydantic import Field

from app.schemas.common import ApiModel, AwareDatetime, StrictInput


class Owed(StrictInput):
    """One promise of another person, carried by the message that reminds them of it."""

    what: str = Field(min_length=1, max_length=200)
    quote: str = Field("", max_length=500)
    meeting: str = Field("", max_length=200)
    due_at: AwareDatetime | None = None


class CommitmentOut(ApiModel):
    id: uuid.UUID
    person: str
    what: str
    quote: str
    meeting: str
    due_at: AwareDatetime | None
    done_at: AwareDatetime | None


class CommitmentIn(StrictInput):
    done: bool
