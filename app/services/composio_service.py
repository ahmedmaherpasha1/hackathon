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


def _unwrap_composio_data(raw_data) -> object:
    """Unwrap Composio response data which may be a JSON string or nested dict."""
    if raw_data is None:
        return None
    # If it's a dict with a nested 'data' key (Composio wrapping), unwrap it
    if isinstance(raw_data, dict) and "data" in raw_data and "successful" in raw_data:
        inner = raw_data["data"]
        if isinstance(inner, str):
            try:
                return json.loads(inner)
            except (json.JSONDecodeError, TypeError):
                return inner
        return inner
    # If it's a plain string, try to parse as JSON
    if isinstance(raw_data, str):
        try:
            return json.loads(raw_data)
        except (json.JSONDecodeError, TypeError):
            return raw_data
    return raw_data


def execute_tool(user_id: str, action: str, params: dict) -> dict:
    """Execute a Composio tool and return a dict with 'data' and 'error' keys."""
    session = get_or_create_session(user_id)
    logger.info("Executing Composio tool %s for user %s", action, user_id)
    try:
        result = session.execute(action, arguments=params)
        raw_data = result.data if hasattr(result, "data") else result
        error = result.error if hasattr(result, "error") else None

        # Check for error in nested Composio response
        if isinstance(raw_data, dict) and raw_data.get("error"):
            error = error or raw_data["error"]
        if isinstance(raw_data, dict) and raw_data.get("successful") is False:
            error = error or raw_data.get("error", "Action failed")

        data = _unwrap_composio_data(raw_data)
        logger.info("Composio result for %s: error=%s, data_type=%s", action, error, type(data).__name__)
        return {"data": data, "error": error}
    except Exception as exc:
        logger.exception("Composio tool execution failed: %s", action)
        return {"data": None, "error": str(exc)}
