import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services import composio_service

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
        return ConnectResponse(connect_url=url, toolkit=request.toolkit)
    except Exception as exc:
        logger.exception("Failed to generate connect link")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/ga/accounts")
def list_ga_accounts(request: GaAccountsRequest) -> dict:
    """List Google Analytics account summaries (accounts + properties) for the user."""
    try:
        result = composio_service.execute_tool(
            request.user_id,
            "GOOGLE_ANALYTICS_LIST_ACCOUNT_SUMMARIES",
            {},
        )
        return {"raw": result}
    except Exception as exc:
        logger.exception("Failed to list GA accounts")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
