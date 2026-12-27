from typing import Annotated

from fastapi import APIRouter, File, Response, UploadFile

from app.api.deps import CurrentUser, Db
from app.core.rate_limit import hit
from app.schemas.backup import RestoreOut
from app.services.backup.restore import RestoreService, read
from app.services.backup.service import BackupService

router = APIRouter(prefix="/backup", tags=["backup"])


@router.post("", response_class=Response, responses={200: {"content": {"application/zip": {}}}})
def backup(db: Db, user: CurrentUser):
    """Everything this account has, as a zip file. Changes nothing."""
    hit("backup", str(user.id), 10, 600)
    return Response(BackupService(db, user).file(), media_type="application/zip", headers={"Cache-Control": "no-store"})


@router.post("/check", response_model=RestoreOut)
def check(db: Db, user: CurrentUser, backup: Annotated[UploadFile, File()]):
    """What restoring this file would add. Changes nothing."""
    hit("restore", str(user.id), 20, 600)
    return RestoreService(db, user).run(read(backup.file), save=False)


@router.post("/restore", response_model=RestoreOut)
def restore(db: Db, user: CurrentUser, backup: Annotated[UploadFile, File()]):
    """Adds what is missing. What is here already stays as it is."""
    hit("restore", str(user.id), 20, 600)
    return RestoreService(db, user).run(read(backup.file), save=True)
