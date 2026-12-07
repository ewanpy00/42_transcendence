from fastapi import APIRouter

from app.api.v1 import auth, chat, health, languages, oauth, users

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(oauth.router)
api_router.include_router(users.router)
api_router.include_router(languages.router)
api_router.include_router(chat.router)

# Feature routers (auth, users, ...) are registered here by their own tasks.
