from fastapi import APIRouter

from . import artifacts, events, projects, runs, uploads

api_router = APIRouter()
for module in (projects, uploads, runs, artifacts, events):
    api_router.include_router(module.router)
