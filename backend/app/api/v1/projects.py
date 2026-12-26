"""Projects: tasks that lead to the same goal. Their tasks are listed with `/tasks?project_id=`."""

import uuid

from fastapi import APIRouter

from app.api.deps import CurrentUser, Db
from app.schemas.projects import ProjectCreate, ProjectOut, ProjectUpdate
from app.services.projects.service import ProjectService

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectOut])
def index(db: Db, user: CurrentUser):
    return ProjectService(db, user).list()


@router.post("", response_model=ProjectOut, status_code=201)
def create(data: ProjectCreate, db: Db, user: CurrentUser):
    return ProjectService(db, user).create(data)


@router.patch("/{project_id}", response_model=ProjectOut)
def update(project_id: uuid.UUID, data: ProjectUpdate, db: Db, user: CurrentUser):
    return ProjectService(db, user).update(project_id, data)


@router.delete("/{project_id}", status_code=204)
def delete(project_id: uuid.UUID, db: Db, user: CurrentUser):
    """The project's tasks are kept."""
    ProjectService(db, user).delete(project_id)
