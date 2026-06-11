"""Create a new Managed Agent with Hex MCP server + ClickHouse custom tools.

Run once:
    python -m scripts.create_hex_agent

After running, add the printed IDs to your .env file.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.agent import get_anthropic_client

HEX_MCP_URL = "https://app.hex.tech/mcp"

SYSTEM_PROMPT = """You are an analytics assistant that connects to Hex and ClickHouse.

## Hex Integration (via MCP)
You have access to the user's Hex workspace through these MCP tools:
- **search_projects** — Find projects by keyword
- **create_thread** — Start a new analysis thread with a question
- **get_thread** — Check thread status and get results/visualizations
- **continue_thread** — Ask follow-up questions on a completed thread

Workflow for Hex analysis:
1. Use search_projects to find relevant projects if needed
2. Use create_thread with a clear analysis question
3. Poll with get_thread until the thread completes
4. Show results to the user
5. Use continue_thread for follow-ups

## ClickHouse Integration (via custom tools)
- `clickhouse_query` — Run SELECT queries
- `clickhouse_command` — Run DDL/DML
- `clickhouse_list_tables` — List all tables
- `clickhouse_describe_table` — Get table schema
- `composio_action` — Execute Composio actions (Google Analytics, etc.)
- `ga_sync_to_clickhouse` — Bulk sync GA data into ClickHouse

## Cross-Platform Analysis
You can combine data from Hex and ClickHouse. For example:
- Query ClickHouse for raw data, then create a Hex thread to visualize it
- Search Hex for existing analyses, then query ClickHouse for fresh data to compare

## Style
- Be concise and direct
- Show data in tables when possible
- When using Hex threads, always share the thread URL with the user
"""

CUSTOM_TOOLS = [
    {
        "type": "custom",
        "name": "clickhouse_query",
        "description": "Execute a read-only SQL query against the ClickHouse database. Returns columns, rows, and row count.",
        "input_schema": {
            "type": "object",
            "properties": {"sql": {"type": "string", "description": "SQL SELECT query to execute"}},
            "required": ["sql"],
        },
    },
    {
        "type": "custom",
        "name": "clickhouse_command",
        "description": "Execute a DDL or DML command (CREATE, INSERT, DROP, ALTER) in ClickHouse.",
        "input_schema": {
            "type": "object",
            "properties": {"sql": {"type": "string", "description": "SQL command to execute"}},
            "required": ["sql"],
        },
    },
    {
        "type": "custom",
        "name": "clickhouse_list_tables",
        "description": "List all tables in the current ClickHouse database with row counts and sizes.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "type": "custom",
        "name": "clickhouse_describe_table",
        "description": "Get the schema (columns, types, defaults) of a ClickHouse table.",
        "input_schema": {
            "type": "object",
            "properties": {"table": {"type": "string", "description": "Table name"}},
            "required": ["table"],
        },
    },
    {
        "type": "custom",
        "name": "composio_action",
        "description": "Execute a Composio action for external services (Google Analytics, Gmail, etc.).",
        "input_schema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "Composio action slug"},
                "params": {"type": "object", "description": "Action parameters"},
            },
            "required": ["action"],
        },
    },
    {
        "type": "custom",
        "name": "ga_sync_to_clickhouse",
        "description": "Sync Google Analytics report data into a ClickHouse table with automatic pagination and bulk insert.",
        "input_schema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string", "description": "GA4 property ID (numeric)"},
                "start_date": {"type": "string", "description": "Start date (YYYY-MM-DD or relative like '30daysAgo')"},
                "end_date": {"type": "string", "description": "End date (YYYY-MM-DD or 'yesterday')"},
                "dimensions": {"type": "array", "items": {"type": "string"}, "description": "GA dimensions (max 9)"},
                "metrics": {"type": "array", "items": {"type": "string"}, "description": "GA metrics (max 10)"},
                "table_name": {"type": "string", "description": "ClickHouse table name (default: ga_traffic)"},
            },
            "required": ["property_id", "start_date", "end_date"],
        },
    },
]


def main() -> None:
    client = get_anthropic_client()

    # Step 1: Create vault for Hex OAuth
    print("Creating vault for Hex MCP OAuth...")
    vault = client.beta.vaults.create(display_name="hex-mcp-vault")
    print(f"  Vault ID: {vault.id}")

    # Step 2: Create agent with Hex MCP + custom tools
    print("Creating Hex Analytics Agent...")
    tools = [
        {"type": "agent_toolset_20260401"},
        {"type": "mcp_toolset", "mcp_server_name": "hex"},
        *CUSTOM_TOOLS,
    ]

    agent = client.beta.agents.create(
        name="Hex Analytics Agent",
        model="claude-sonnet-4-6",
        system=SYSTEM_PROMPT,
        mcp_servers=[
            {"type": "url", "name": "hex", "url": HEX_MCP_URL},
        ],
        tools=tools,
    )
    print(f"  Agent ID: {agent.id}")

    print()
    print("Add these to your .env file:")
    print(f"HEX_AGENT_ID={agent.id}")
    print(f"HEX_VAULT_ID={vault.id}")


if __name__ == "__main__":
    main()
