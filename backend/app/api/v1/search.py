from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, Db
from app.schemas.search import SearchOut
from app.services.search.service import SearchService

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=SearchOut)
def search(q: Annotated[str, Query(max_length=100)], db: Db, user: CurrentUser):
    """Looks in titles, notes, steps, links, DOIT's own work, minutes and everything that was said in a meeting."""
    return SearchService(db, user).find(q)
