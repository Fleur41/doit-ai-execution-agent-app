from fastapi import APIRouter

from app.api.v1 import auth, focus, insights, planner, system, tasks

api_router = APIRouter(prefix="/api/v1")
for module in (system, auth, tasks, planner, focus, insights):
    api_router.include_router(module.router)
