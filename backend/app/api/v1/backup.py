from fastapi import APIRouter, Response

from app.api.deps import CurrentUser, Db
from app.core.rate_limit import hit
from app.services.backup.service import BackupService

router = APIRouter(prefix="/backup", tags=["backup"])


@router.post("", response_class=Response, responses={200: {"content": {"application/zip": {}}}})
def backup(db: Db, user: CurrentUser):
    """Everything this account has, as a zip file. Changes nothing."""
    hit("backup", str(user.id), 10, 600)
    return Response(BackupService(db, user).file(), media_type="application/zip", headers={"Cache-Control": "no-store"})
