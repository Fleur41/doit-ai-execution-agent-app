from fastapi import APIRouter

from app.api.v1 import agent, auth, focus, google, insights, planner, system, tasks, voice

api_router = APIRouter(prefix="/api/v1")
for module in (system, auth, tasks, planner, focus, insights, agent, voice, google):
    api_router.include_router(module.router)
