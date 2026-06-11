import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services import composio_service
from app.services.persistence import delete_connection, get_user_connections, save_connection

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/composio", tags=["composio"])

SUPPORTED_TOOLKITS = [
    {
        "id": "google_analytics",
        "name": "Google Analytics",
        "description": "Access website traffic, user behavior, and conversion data",
    },
]


class ConnectRequest(BaseModel):
    user_id: str
    toolkit: str


class ConnectResponse(BaseModel):
    connect_url: str
    toolkit: str


@router.get("/toolkits")
def list_toolkits() -> list[dict]:
    return SUPPORTED_TOOLKITS


class GaAccountsRequest(BaseModel):
    user_id: str


@router.post("/connect", response_model=ConnectResponse)
def get_connect_link(request: ConnectRequest) -> ConnectResponse:
    try:
        url = composio_service.get_connect_link(request.user_id, request.toolkit)
        save_connection(request.user_id, request.toolkit)
        return ConnectResponse(connect_url=url, toolkit=request.toolkit)
    except Exception as exc:
        logger.exception("Failed to generate connect link")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/connections/{user_id}")
def list_connections(user_id: str) -> list[str]:
    return get_user_connections(user_id)


class DisconnectRequest(BaseModel):
    user_id: str
    toolkit: str


@router.post("/disconnect")
def disconnect_app(request: DisconnectRequest) -> dict:
    try:
        delete_connection(request.user_id, request.toolkit)
        return {"status": "disconnected", "toolkit": request.toolkit}
    except Exception as exc:
        logger.exception("Failed to disconnect app")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/ga/accounts")
def list_ga_accounts(request: GaAccountsRequest) -> dict:
    """List Google Analytics account summaries (accounts + properties) for the user."""
    try:
        result = composio_service.execute_tool(
            request.user_id,
            "GOOGLE_ANALYTICS_LIST_ACCOUNT_SUMMARIES",
            {"pageSize": 200},
        )
        logger.info(
            "GA accounts result: error=%s, data_type=%s",
            result["error"],
            type(result["data"]).__name__,
        )

        if not result["error"] and result["data"]:
            return {"accounts": result["data"], "error": None}

        error_msg = result["error"] or "No accounts returned. Try re-authorizing via Manage Permissions."
        return {"accounts": None, "error": error_msg}
    except Exception as exc:
        logger.exception("Failed to list GA accounts")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
