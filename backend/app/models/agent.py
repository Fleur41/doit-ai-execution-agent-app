import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Entity
from app.models.enums import ExecutionStatus


class Conversation(Entity):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_user_updated", "user_id", "updated_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    document_name: Mapped[str | None] = mapped_column(String(200))  # the file that the conversation is about
    document: Mapped[str | None] = mapped_column(Text, deferred=True)  # its text, to answer questions about it


class Message(Entity):
    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_conversation_created", "conversation_id", "created_at"),
        # A retried send with the same client id cannot run the agent twice.
        Index("uq_messages_client_id", "user_id", "client_id", unique=True),
        CheckConstraint("role IN ('user','assistant')", name="role"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    client_id: Mapped[uuid.UUID | None]
    role: Mapped[str] = mapped_column(String(12))
    content: Mapped[str] = mapped_column(Text)
    engine: Mapped[str | None] = mapped_column(String(40))  # which model (or "basic") produced the reply

    executions: Mapped[list["AgentExecution"]] = relationship(
        order_by="AgentExecution.created_at", lazy="selectin"
    )


class AgentExecution(Entity):
    """Audit log of every tool call, and the approval queue for the ones that change data."""

    __tablename__ = "agent_executions"
    __table_args__ = (
        Index("ix_agent_executions_user_status", "user_id", "status"),
        CheckConstraint("status IN ('proposed','executed','rejected','failed')", name="status"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), index=True
    )
    tool: Mapped[str] = mapped_column(String(40))
    summary: Mapped[str] = mapped_column(String(300), default="")
    destructive: Mapped[bool] = mapped_column(default=False)
    arguments: Mapped[dict] = mapped_column(JSONB, default=dict)
    preview: Mapped[dict | None] = mapped_column(JSONB)
    result: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(12), default=ExecutionStatus.proposed)
    error: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int | None]
    resolved_at: Mapped[datetime | None]
