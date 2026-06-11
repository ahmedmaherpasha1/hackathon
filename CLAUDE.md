# ClickHouse Analytics Agent

## Overview
FastAPI backend + web chat UI that connects to a Claude Managed Agent. Users chat with the agent through a web interface, and the agent can interact with ClickHouse via its built-in tools.

## Tech Stack
- Python 3.14 + FastAPI
- Anthropic SDK (Managed Agents beta API)
- ClickHouse Cloud (via HTTP interface)
- Vanilla HTML/CSS/JS frontend

## How to Run
```bash
source venv/bin/activate
uvicorn app.main:app --reload
```
Server runs at http://localhost:8000. API docs at http://localhost:8000/docs.

## Project Structure
```
app/
  main.py               # FastAPI app, middleware, lifespan, static files
  config.py             # Settings via pydantic-settings (.env)
  core/
    clickhouse.py       # ClickHouse client singleton
    agent.py            # Anthropic client + agent ID
  routers/
    analytics.py        # Direct ClickHouse analytics endpoints
    chat.py             # Chat session + message endpoints
  services/
    session_manager.py  # Managed Agent session lifecycle
  models/
    schemas.py          # Pydantic request/response models
  static/
    index.html          # Web chat interface
```

## Key Decisions
- Uses existing Managed Agent (agent_01RSHMAKBJiSYBU6Gpo9GsF1) as-is, no modifications
- Agent uses built-in tools (bash, file ops) to interact with ClickHouse
- Backend acts as proxy between web UI and Managed Agents API
- Environment ID configured in .env, not exposed to frontend

## Environment Variables
All config in `.env` (never committed):
- `CLICKHOUSE_HOST`, `CLICKHOUSE_PORT`, `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD`, `CLICKHOUSE_DATABASE`
- `ANTHROPIC_API_KEY`
- `ENVIRONMENT_ID`
