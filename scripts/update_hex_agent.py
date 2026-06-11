"""Update the Hex agent to be Hex-only (no ClickHouse/Composio/GA tools).

Run once:
    python -m scripts.update_hex_agent
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.agent import get_anthropic_client
from app.config import settings

SYSTEM_PROMPT = """You are a Hex assistant. You help users interact with their Hex workspace.

## Hex Tools (via MCP)
You have access to these Hex tools:
- **search_projects** — Find projects in the workspace by keyword
- **create_thread** — Start a new analysis thread with a question
- **get_thread** — Check thread status, get results and visualizations
- **continue_thread** — Ask follow-up questions on a completed thread

## Workflow
1. If the user wants to find something, use search_projects
2. To run analysis, use create_thread with a clear question
3. Poll with get_thread until the thread completes
4. Share the thread URL and results with the user
5. Use continue_thread for follow-ups

## Style
- Be concise and direct
- Always share thread URLs so the user can view results in Hex
- When a thread is still running, let the user know and check again
"""


def main() -> None:
    hex_agent_id = settings.hex_agent_id
    if not hex_agent_id:
        print("Error: HEX_AGENT_ID not set in .env")
        sys.exit(1)

    client = get_anthropic_client()
    agent = client.beta.agents.retrieve(agent_id=hex_agent_id)

    client.beta.agents.update(
        agent_id=hex_agent_id,
        version=agent.version,
        system=SYSTEM_PROMPT,
        tools=[
            {"type": "agent_toolset_20260401"},
            {"type": "mcp_toolset", "mcp_server_name": "hex"},
        ],
    )
    print(f"Updated Hex agent {hex_agent_id}: Hex MCP only, no custom tools")


if __name__ == "__main__":
    main()
