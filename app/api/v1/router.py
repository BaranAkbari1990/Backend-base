from fastapi import APIRouter

from app.api.v1.endpoints import auth, health, items, task_groups, tasks, users, voice

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(items.router)
api_router.include_router(tasks.router)
api_router.include_router(task_groups.router)
api_router.include_router(voice.router)
