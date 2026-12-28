import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import func, select, tuple_

from app.agents.execution_agent import ExecutionAgent
from app.api.deps import CurrentUser, Db, Limit, Offset
from app.core.errors import NotFound
from app.core.rate_limit import hit
from app.models import Conversation, Message
from app.repositories.base import get_owned
from app.schemas.agent import (
    ApproveIn,
    ConversationOut,
    DecideIn,
    DraftEdit,
    ExecutionOut,
    LinkIn,
    MessageEdit,
    MessageIn,
    MessageOut,
)
from app.schemas.common import Page
from app.services.ai.photo import MAX_PHOTO_BYTES
from app.services.documents.reader import MAX_BYTES
from app.services.sarvam.client import SarvamService, get_sarvam

router = APIRouter(prefix="/agent", tags=["agent"])


def get_agent(db: Db, user: CurrentUser, sarvam: Annotated[SarvamService, Depends(get_sarvam)]) -> ExecutionAgent:
    return ExecutionAgent(db, user, sarvam)


Agent = Annotated[ExecutionAgent, Depends(get_agent)]


@router.post("/messages", response_model=MessageOut)
def send(data: MessageIn, agent: Agent):
    hit("agent", str(agent.user.id), 15)
    return agent.handle(data)


@router.post("/photo", response_model=MessageOut)
def photo(agent: Agent, photo: Annotated[UploadFile, File()], client_id: Annotated[uuid.UUID, Form()]):
    """Suggests the tasks in a photo, in a new conversation. The photo is read once and not stored."""
    hit("agent", str(agent.user.id), 15)
    return agent.from_photo(photo.file.read(MAX_PHOTO_BYTES + 1), client_id)


@router.post("/document", response_model=MessageOut)
def document(agent: Agent, document: Annotated[UploadFile, File()], client_id: Annotated[uuid.UUID, Form()]):
    """Sums up a PDF, Word or text file, in a new conversation. The file is read once and not stored, only its text."""
    hit("agent", str(agent.user.id), 15)
    return agent.from_document(document.file.read(MAX_BYTES + 1), document.filename or "", client_id)


@router.post("/link", response_model=MessageOut)
def link(data: LinkIn, agent: Agent):
    """Opens a web page and suggests what to do with it, in a new conversation."""
    hit("agent", str(agent.user.id), 15)
    return agent.from_link(data.url, data.client_id, data.title)


@router.get("/conversations", response_model=Page[ConversationOut])
def conversations(db: Db, user: CurrentUser, limit: Limit = 20, offset: Offset = 0):
    mine = Conversation.user_id == user.id
    total = db.scalar(select(func.count()).select_from(Conversation).where(mine))
    page = select(Conversation).where(mine).order_by(Conversation.updated_at.desc()).limit(limit).offset(offset)
    return {"items": db.scalars(page).all(), "total": total, "limit": limit, "offset": offset}


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageOut])
def messages(conversation_id: uuid.UUID, db: Db, user: CurrentUser, before: uuid.UUID | None = None):
    """The latest 100 messages, or the 100 `before` one of them, oldest first. Fewer means that there are no more."""
    get_owned(db, Conversation, user.id, conversation_id)
    stmt = select(Message).where(Message.conversation_id == conversation_id, Message.content != "")
    if before:
        first = db.get(Message, before)
        if first is None or first.conversation_id != conversation_id:
            raise NotFound("Message not found.")
        stmt = stmt.where(tuple_(Message.created_at, Message.id) < (first.created_at, first.id))
    return list(reversed(db.scalars(stmt.order_by(Message.created_at.desc(), Message.id.desc()).limit(100)).all()))


@router.patch("/executions/{execution_id}", response_model=ExecutionOut)
def edit(execution_id: uuid.UUID, data: DraftEdit, agent: Agent):
    return agent.edit(execution_id, data)


@router.patch("/executions/{execution_id}/message", response_model=ExecutionOut)
def edit_message(execution_id: uuid.UUID, data: MessageEdit, agent: Agent):
    return agent.edit_message(execution_id, data)


@router.post("/executions/decide", response_model=list[ExecutionOut])
def decide(data: DecideIn, agent: Agent):
    """One confirmation for several suggestions."""
    return agent.decide(data)


@router.post("/executions/{execution_id}/approve", response_model=ExecutionOut)
def approve(execution_id: uuid.UUID, agent: Agent, data: ApproveIn | None = None):
    return agent.approve(execution_id, data)


@router.post("/executions/{execution_id}/reject", response_model=ExecutionOut)
def reject(execution_id: uuid.UUID, agent: Agent):
    return agent.reject(execution_id)
