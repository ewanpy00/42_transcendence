"""Chat sessions over HTTP (BE-07): what the chat page needs after a reload.
Live events (start, leave, skip, partner away) go over the WebSocket."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.deps import CurrentUser, get_realtime
from app.schemas.chat import ChatSession
from app.services.chat import ChatSessionService
from app.services.realtime import Realtime

router = APIRouter(prefix="/chat", tags=["chat"])

_401 = {401: {"description": "Not authenticated"}}


def get_chat_service(realtime: Annotated[Realtime, Depends(get_realtime)]) -> ChatSessionService:
    return realtime.chat


Chat = Annotated[ChatSessionService, Depends(get_chat_service)]


@router.get("/sessions/current", response_model=ChatSession | None, responses=_401)
async def current_session(user: CurrentUser, chat: Chat):
    """The connected session, or `null` when the user is not in a chat."""
    session = await chat.current(user.id)
    return await chat.view(session, user.id) if session else None


@router.get("/sessions", response_model=list[ChatSession], responses=_401)
async def list_sessions(user: CurrentUser, chat: Chat, limit: Annotated[int, Query(ge=1, le=100)] = 20):
    """The user's sessions, newest first."""
    return [await chat.view(s, user.id) for s in await chat.history(user.id, limit)]


@router.get("/sessions/{session_id}", response_model=ChatSession, responses={**_401, 404: {"description": "No such session"}})
async def get_session(session_id: int, user: CurrentUser, chat: Chat):
    """A session the user took part in."""
    session = await chat.get_for(session_id, user.id)
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat session not found")
    return await chat.view(session, user.id)
