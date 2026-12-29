from fastapi import APIRouter

from app.api.v1.endpoints import health, task_groups, tasks

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(tasks.router)
api_router.include_router(task_groups.router)
