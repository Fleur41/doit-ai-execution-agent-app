from fastapi import APIRouter

from app.api.v1 import (
    agent,
    auth,
    backup,
    commitments,
    focus,
    google,
    insights,
    planner,
    projects,
    recordings,
    search,
    system,
    tasks,
    voice,
)

api_router = APIRouter(prefix="/api/v1")
for module in (
    system, auth, tasks, projects, planner, focus, insights, agent, voice, google, recordings, commitments, search,
    backup,
):
    api_router.include_router(module.router)
