from enum import StrEnum


class TaskStatus(StrEnum):
    pending = "pending"
    in_progress = "in_progress"
    completed = "completed"
    cancelled = "cancelled"


OPEN_STATUSES = (TaskStatus.pending, TaskStatus.in_progress)


class Priority(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"
    urgent = "urgent"


class TaskSource(StrEnum):
    manual = "manual"
    ai = "ai"


class PlanStatus(StrEnum):
    proposed = "proposed"
    active = "active"
    superseded = "superseded"
    rejected = "rejected"


class BlockKind(StrEnum):
    task = "task"
    rest = "break"


class BlockStatus(StrEnum):
    scheduled = "scheduled"
    completed = "completed"
    missed = "missed"


class FocusStatus(StrEnum):
    active = "active"
    completed = "completed"
    abandoned = "abandoned"


class ReminderKind(StrEnum):
    morning = "morning"
    evening = "evening"
    deadline = "deadline"
    upcoming = "upcoming"
    focus = "focus"
    recovery = "recovery"
    weekly = "weekly"
    minutes = "minutes"
    promise = "promise"
    asked = "asked"  # the user chose the moment


class RecordingStatus(StrEnum):
    processing = "processing"
    ready = "ready"
    failed = "failed"


class MessageRole(StrEnum):
    user = "user"
    assistant = "assistant"


class ExecutionStatus(StrEnum):
    proposed = "proposed"
    executed = "executed"
    rejected = "rejected"
    failed = "failed"


class Color(StrEnum):
    violet = "violet"
    blue = "blue"
    green = "green"
    orange = "orange"
    pink = "pink"
    red = "red"
