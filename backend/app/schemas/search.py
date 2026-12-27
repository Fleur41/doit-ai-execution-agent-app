import uuid

from app.schemas.agent import ConversationOut
from app.schemas.common import ApiModel
from app.schemas.projects import ProjectOut
from app.schemas.recordings import RecordingOut
from app.schemas.tasks import TaskOut


class SearchOut(ApiModel):
    tasks: list[TaskOut]
    projects: list[ProjectOut]
    meetings: list[RecordingOut]
    conversations: list[ConversationOut]
    excerpts: dict[str, str]  # by id, for what was not found by its title
    places: dict[str, uuid.UUID]  # by conversation, the message that the excerpt is from
    more: bool  # there is more than is shown
