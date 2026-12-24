"""What other people promised the user."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.agents.execution_agent import ExecutionAgent
from app.api.deps import CurrentUser, Db
from app.core.rate_limit import hit
from app.schemas.agent import MessageOut
from app.schemas.commitments import CommitmentIn, CommitmentOut
from app.services.commitments.service import CommitmentService
from app.services.sarvam.client import SarvamService, get_sarvam

router = APIRouter(prefix="/commitments", tags=["commitments"])


@router.get("", response_model=list[CommitmentOut])
def index(db: Db, user: CurrentUser):
    return CommitmentService(db, user).open()


@router.patch("/{commitment_id}", response_model=CommitmentOut)
def mark(commitment_id: uuid.UUID, data: CommitmentIn, db: Db, user: CurrentUser):
    return CommitmentService(db, user).mark(commitment_id, data.done)


@router.delete("/{commitment_id}", status_code=204)
def delete(commitment_id: uuid.UUID, db: Db, user: CurrentUser):
    CommitmentService(db, user).delete(commitment_id)


@router.post("/{commitment_id}/nudge", response_model=MessageOut)
def nudge(commitment_id: uuid.UUID, db: Db, user: CurrentUser, sarvam: Annotated[SarvamService, Depends(get_sarvam)]):
    """Writes a friendly reminder to that person, as a suggestion in a new conversation."""
    hit("agent", str(user.id), 15)
    return ExecutionAgent(db, user, sarvam).nudge(CommitmentService(db, user).get(commitment_id))
