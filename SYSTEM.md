# System Architecture

## Overview

This is an analytics agent platform that connects an AI agent (Anthropic Managed Agents) to a ClickHouse database and external apps (via Composio). Users chat with the agent through a web interface. The agent can query ClickHouse, create tables, and access connected services like Google Analytics.

## Architecture Diagram

```
Browser (index.html)
    |
    |--- POST /api/v1/chat/session     -> Create agent session
    |--- POST /api/v1/chat/send        -> Send message, get response
    |--- GET  /api/v1/chat/history/:id  -> Load past conversation
    |--- GET  /api/v1/chat/sessions/:id -> List user's sessions
    |--- POST /api/v1/composio/connect  -> Get OAuth link for an app
    |--- GET  /api/v1/composio/connections/:id -> List connected apps
    |
FastAPI Backend (app/)
    |
    |--- session_manager.py  --- Anthropic Managed Agents API (SSE stream)
    |       |
    |       |--- agent emits "agent.custom_tool_use" event
    |       |--- backend intercepts, routes to execute_custom_tool()
    |       |--- sends result back via "user.custom_tool_result"
    |       |--- agent continues with the result
    |
    |--- agent.py  --- Tool execution dispatcher
    |       |--- clickhouse_* tools  ->  ClickHouse Cloud (SQL)
    |       |--- composio_action     ->  Composio SDK -> External apps
    |
    |--- persistence.py  --- ClickHouse tables for state
    |       |--- users, sessions, messages, connections
    |
    |--- composio_service.py  --- Composio SDK wrapper
            |--- OAuth connect links
            |--- Tool execution per user
```

## Key Concepts

### 1. Managed Agent (Anthropic)

The agent (`agent_01RSHMAKBJiSYBU6Gpo9GsF1`) runs on Anthropic's infrastructure. It is configured with:

- **Built-in tools**: bash, file read/write, web search (run in Anthropic's cloud sandbox)
- **Custom tools**: defined by us, executed by our backend

Custom tools are the key extension point. When the agent calls a custom tool:

1. The session emits an `agent.custom_tool_use` event
2. The session pauses with `session.status_idle` + `stop_reason: requires_action`
3. Our backend executes the tool locally
4. We send the result back via `user.custom_tool_result` event
5. The agent continues with the result

### 2. Custom Tool Dispatch (`app/core/agent.py`)

All custom tool calls go through `execute_custom_tool(tool_name, tool_input, user_id)`:

```python
def execute_custom_tool(tool_name, tool_input, user_id="default"):
    if tool_name == "composio_action":
        # Route to Composio SDK
        return execute_tool(user_id, tool_input["action"], tool_input.get("params", {}))

    match tool_name:
        case "clickhouse_query":     # SELECT queries
        case "clickhouse_command":   # DDL/DML (CREATE, INSERT, DROP)
        case "clickhouse_list_tables":
        case "clickhouse_describe_table":
        case _:
            return {"error": "Unknown tool"}
```

### 3. Session Event Stream (`app/services/session_manager.py`)

The event loop in `_process_stream()` handles these event types:

| Event Type | What Happens |
|---|---|
| `agent.message` | Agent's text response -> append to messages |
| `agent.tool_use` | Agent using a built-in tool (bash, etc.) -> log it |
| `agent.tool_result` | Result from built-in tool -> log it |
| `agent.custom_tool_use` | Agent calling OUR custom tool -> buffer event by ID |
| `session.status_idle` + `requires_action` | Custom tools need execution -> run them, send results, continue stream |
| `session.status_idle` + `end_turn` | Agent is done -> break |

### 4. Persistence (`app/services/persistence.py`)

Four ClickHouse tables store all state:

| Table | Engine | Purpose |
|---|---|---|
| `users` | ReplacingMergeTree | User identity, last_seen, GA property selection |
| `sessions` | ReplacingMergeTree | Maps managed agent session_id to user_id |
| `messages` | MergeTree | Full conversation history (role, text, tool_name, timestamp) |
| `connections` | ReplacingMergeTree | Which external apps each user has connected |

- **ReplacingMergeTree** allows "upserts" by re-inserting with same ORDER BY key
- Use `SELECT ... FINAL` to read deduplicated data
- Tables are auto-created on server startup via `ensure_tables()`
- On restart, `_session_users` mapping is restored from the `sessions` table

### 5. Composio Integration (`app/services/composio_service.py`)

Composio enables the agent to access external apps (Google Analytics, Gmail, Slack, etc.):

- Each user gets a Composio session keyed by `user_id`
- `get_connect_link(user_id, toolkit)` -> returns OAuth URL for the user to authorize
- `execute_tool(user_id, action, params)` -> executes a Composio action
- The agent calls `composio_action` custom tool with `{action: "GOOGLE_ANALYTICS_...", params: {...}}`

### 6. User Identity

No auth. Browser generates a UUID stored in `localStorage`. This `user_id` is sent with every API call and used to:

- Track sessions and messages in ClickHouse
- Scope Composio connections per user
- Restore state on page reload

## Project Structure

```
app/
  main.py                    # FastAPI app, lifespan (table creation + session recovery)
  config.py                  # Pydantic settings from .env
  core/
    agent.py                 # Agent ID, Anthropic client, execute_custom_tool() dispatcher
    clickhouse.py            # ClickHouse client singleton (SSL via certifi)
  routers/
    chat.py                  # POST /session, POST /send, GET /sessions/:id, GET /history/:id
    composio.py              # POST /connect, GET /connections/:id, POST /ga/accounts
    analytics.py             # Direct ClickHouse endpoints (health, tables, query)
  services/
    session_manager.py       # Managed agent session lifecycle + event stream processing
    composio_service.py      # Composio SDK wrapper (sessions, connect links, execution)
    persistence.py           # ClickHouse DDL + CRUD for users/sessions/messages/connections
  models/
    schemas.py               # Pydantic request/response models
  static/
    index.html               # Web chat UI
```

## How to Add a New Custom Tool

### Step 1: Register the tool on the managed agent

Use the Anthropic API to add a custom tool definition:

```python
from app.core.agent import get_anthropic_client, AGENT_ID

client = get_anthropic_client()
agent = client.beta.agents.retrieve(agent_id=AGENT_ID)

# Get existing tools
existing_tools = []
for t in agent.tools:
    if t.type == 'agent_toolset_20260401':
        existing_tools.append({'type': 'agent_toolset_20260401'})
    elif t.type == 'custom':
        existing_tools.append({
            'type': 'custom',
            'name': t.name,
            'description': t.description,
            'input_schema': t.input_schema,
        })

# Add your new tool
existing_tools.append({
    'type': 'custom',
    'name': 'my_new_tool',
    'description': 'Detailed description of what this tool does and when to use it.',
    'input_schema': {
        'type': 'object',
        'properties': {
            'param1': {'type': 'string', 'description': 'What this param does'},
        },
        'required': ['param1'],
    },
})

# Update the agent (must pass current version)
client.beta.agents.update(
    agent_id=AGENT_ID,
    version=agent.version,
    tools=existing_tools,
)
```

### Step 2: Add execution logic in `app/core/agent.py`

Add a new case to `execute_custom_tool()`:

```python
def execute_custom_tool(tool_name, tool_input, user_id="default"):
    # ... existing tools ...

    if tool_name == "my_new_tool":
        # Your logic here
        result = do_something(tool_input["param1"])
        return json.dumps({"result": result}, default=str)
```

That's it. The session manager already handles the full event loop -- when the agent calls your tool, it will be intercepted, executed, and the result sent back automatically.

### Step 3 (optional): Update the agent's system prompt

If the agent needs guidance on when to use the new tool, update its system prompt via the Anthropic API.

## How to Add a New Composio Integration

### Step 1: Add the toolkit to the supported list

In `app/routers/composio.py`, add to `SUPPORTED_TOOLKITS`:

```python
SUPPORTED_TOOLKITS = [
    {"id": "google_analytics", "name": "Google Analytics", ...},
    {"id": "gmail", "name": "Gmail", "description": "Send and read emails"},  # new
]
```

### Step 2: Add a UI card in `index.html`

In the `.setup-apps` div, add a new card:

```html
<div class="app-card" id="card-gmail" onclick="connectApp('gmail')">
    <h3>Gmail</h3>
    <p>Send and read emails</p>
    <div class="app-status">Click to connect</div>
</div>
```

### Step 3: Update the agent's system prompt

Add the new toolkit's available actions to the agent's system prompt so it knows what actions are available (e.g., `GMAIL_SEND_EMAIL`, `GMAIL_FETCH_EMAILS`).

No backend code changes needed -- the `composio_action` custom tool is a generic proxy. Any Composio action works through it as long as the user has connected the app.

## How to Add a New ClickHouse Tool

Same as "How to Add a New Custom Tool" above, but the execution logic uses the ClickHouse client:

```python
case "my_clickhouse_tool":
    ch = get_client()
    result = ch.query("SELECT ...")
    return json.dumps({...}, default=str)
```

## Environment Variables

| Variable | Purpose |
|---|---|
| `CLICKHOUSE_HOST` | ClickHouse Cloud hostname |
| `CLICKHOUSE_PORT` | HTTPS port (8443) |
| `CLICKHOUSE_USER` | Database user |
| `CLICKHOUSE_PASSWORD` | Database password |
| `CLICKHOUSE_DATABASE` | Database name |
| `ANTHROPIC_API_KEY` | Claude API key |
| `ENVIRONMENT_ID` | Managed Agents environment ID |
| `COMPOSIO_API_KEY` | Composio API key |

## API Reference

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/chat/session` | Create new agent session |
| POST | `/api/v1/chat/send` | Send message, get agent response |
| GET | `/api/v1/chat/sessions/{user_id}` | List user's sessions |
| GET | `/api/v1/chat/history/{session_id}` | Get conversation history |
| POST | `/api/v1/composio/connect` | Get OAuth connect link |
| GET | `/api/v1/composio/connections/{user_id}` | List connected apps |
| GET | `/api/v1/composio/toolkits` | List supported app integrations |
| POST | `/api/v1/composio/ga/accounts` | List Google Analytics accounts |
| GET | `/api/v1/analytics/health` | ClickHouse health check |
| GET | `/api/v1/analytics/tables` | List ClickHouse tables |
| GET | `/api/v1/analytics/query?q=...` | Run direct ClickHouse query |
