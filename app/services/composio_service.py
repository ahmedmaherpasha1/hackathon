import json
import logging

from composio import Composio

from app.config import settings

logger = logging.getLogger(__name__)

_composio: Composio | None = None
_sessions: dict[str, object] = {}


def get_composio() -> Composio:
    global _composio
    if _composio is None:
        _composio = Composio(api_key=settings.composio_api_key)
    return _composio


def get_or_create_session(user_id: str):
    if user_id not in _sessions:
        composio = get_composio()
        _sessions[user_id] = composio.create(user_id=user_id)
        logger.info("Created Composio session for user %s", user_id)
    return _sessions[user_id]


def get_connect_link(user_id: str, toolkit: str) -> str:
    session = get_or_create_session(user_id)
    connection_request = session.authorize(toolkit=toolkit)
    logger.info("Generated connect link for user %s, toolkit %s", user_id, toolkit)
    return connection_request.redirect_url


def execute_tool(user_id: str, action: str, params: dict) -> str:
    session = get_or_create_session(user_id)
    logger.info("Executing Composio tool %s for user %s", action, user_id)
    try:
        result = session.execute(action, arguments=params)
        return json.dumps(result, default=str)
    except Exception as exc:
        logger.exception("Composio tool execution failed: %s", action)
        return json.dumps({"error": str(exc)}, default=str)
