import logging

from fastapi import APIRouter, HTTPException

from app.config import settings
from app.core.agent import get_anthropic_client
from app.models.schemas import ChatRequest, ChatResponse, SessionRequest, SessionResponse
from app.services.session_manager import create_session, send_message_and_collect
from app.services.persistence import (
    get_session_messages,
    get_user_sessions,
    save_message,
    save_session,
    upsert_user,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/chat", tags=["chat"])

# In-memory mapping: session_id -> user_id (restored from ClickHouse on startup)
_session_users: dict[str, str] = {}


@router.post("/session", response_model=SessionResponse)
def start_session(request: SessionRequest) -> SessionResponse:
    client = get_anthropic_client()
    session_id = create_session(client, settings.environment_id)
    _session_users[session_id] = request.user_id

    upsert_user(request.user_id)
    save_session(session_id, request.user_id)

    return SessionResponse(session_id=session_id, user_id=request.user_id)


@router.post("/send", response_model=ChatResponse)
def send_message(request: ChatRequest) -> ChatResponse:
    client = get_anthropic_client()
    user_id = _session_users.get(request.session_id, "default")

    save_message(request.session_id, "user", request.message)

    try:
        agent_messages = send_message_and_collect(
            client, request.session_id, request.message, user_id=user_id,
        )

        for msg in agent_messages:
            save_message(request.session_id, msg.role, msg.text, msg.tool_name)

        return ChatResponse(
            messages=[
                {
                    "role": msg.role,
                    "text": msg.text,
                    "tool_name": msg.tool_name,
                }
                for msg in agent_messages
            ],
        )
    except Exception as exc:
        logger.exception("Error during chat")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/sessions/{user_id}")
def list_user_sessions(user_id: str) -> list[dict]:
    return get_user_sessions(user_id)


@router.get("/history/{session_id}")
def get_history(session_id: str) -> list[dict]:
    return get_session_messages(session_id)
