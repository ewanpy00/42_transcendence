"""Chat sessions over HTTP (BE-07): what the chat page needs after a reload.
Live events (start, leave, skip, partner away) go over the WebSocket."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.deps import CurrentUser, get_realtime
from app.schemas.chat import ChatSession, MessagePage, TranslationStatus
from app.services.chat import ChatSessionService
from app.services.messages import MessageService
from app.services.realtime import Realtime

router = APIRouter(prefix="/chat", tags=["chat"])

_401 = {401: {"description": "Not authenticated"}}


def get_chat_service(realtime: Annotated[Realtime, Depends(get_realtime)]) -> ChatSessionService:
    return realtime.chat


def get_message_service(realtime: Annotated[Realtime, Depends(get_realtime)]) -> MessageService:
    return realtime.messages


Chat = Annotated[ChatSessionService, Depends(get_chat_service)]
Messages = Annotated[MessageService, Depends(get_message_service)]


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


@router.get(
    "/sessions/{session_id}/messages",
    response_model=MessagePage,
    responses={**_401, 404: {"description": "No such session"}, 422: {"description": "Both `before` and `after` given"}},
)
async def list_messages(
    session_id: int,
    user: CurrentUser,
    chat: Chat,
    messages: Messages,
    before: Annotated[int | None, Query(ge=1, description="Messages older than this id (scroll up)")] = None,
    after: Annotated[int | None, Query(ge=0, description="Messages newer than this id (catch up after a reconnect)")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    """Message history, oldest first. Without a cursor: the latest `limit` messages."""
    if before is not None and after is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Use either `before` or `after`, not both")
    if await chat.get_for(session_id, user.id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat session not found")
    return await messages.history(session_id, user.id, before=before, after=after, limit=limit)


@router.get("/translation", response_model=TranslationStatus)
async def translation_status(messages: Messages):
    """Whether to offer the auto-translate toggle and the "translate" action."""
    return TranslationStatus(available=messages.translation.available)
