from pydantic import BaseModel


class SessionRequest(BaseModel):
    user_id: str = "default"


class ChatRequest(BaseModel):
    session_id: str
    message: str


class ChatResponse(BaseModel):
    messages: list[dict]


class SessionResponse(BaseModel):
    session_id: str
    user_id: str
