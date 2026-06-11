"""Register the ga_sync_to_clickhouse custom tool on the Managed Agent.

Run once:
    python -m scripts.register_ga_sync_tool
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.agent import AGENT_ID, get_anthropic_client


def main() -> None:
    client = get_anthropic_client()
    agent = client.beta.agents.retrieve(agent_id=AGENT_ID)

    existing_tools = []
    for t in agent.tools:
        if t.type == "agent_toolset_20260401":
            existing_tools.append({"type": "agent_toolset_20260401"})
        elif t.type == "custom":
            if t.name == "ga_sync_to_clickhouse":
                print("Tool 'ga_sync_to_clickhouse' already registered, updating...")
                continue
            existing_tools.append({
                "type": "custom",
                "name": t.name,
                "description": t.description,
                "input_schema": t.input_schema,
            })

    existing_tools.append({
        "type": "custom",
        "name": "ga_sync_to_clickhouse",
        "description": (
            "Sync Google Analytics report data into a ClickHouse table. "
            "Fetches data with automatic pagination (handles up to 250k rows), "
            "auto-creates the ClickHouse table with the correct schema, and bulk inserts all rows. "
            "Use this when the user wants to import, sync, or load GA data into ClickHouse for analysis. "
            "The user must have connected Google Analytics first. "
            "Returns a summary with row count and column names (not the actual data)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "property_id": {
                    "type": "string",
                    "description": "GA4 property ID (numeric, e.g. '123456789'). Get this from the user's selected property.",
                },
                "start_date": {
                    "type": "string",
                    "description": "Start date in YYYY-MM-DD format or relative like '30daysAgo', '7daysAgo'.",
                },
                "end_date": {
                    "type": "string",
                    "description": "End date in YYYY-MM-DD format or relative like 'yesterday', 'today'.",
                },
                "dimensions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "GA dimensions to include (max 9). Examples: 'date', 'country', 'city', "
                        "'pagePath', 'pageTitle', 'sessionDefaultChannelGroup', 'deviceCategory', "
                        "'operatingSystem', 'browser'. Defaults to ['date'] if not specified."
                    ),
                },
                "metrics": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "GA metrics to include (max 10). Examples: 'activeUsers', 'sessions', "
                        "'screenPageViews', 'bounceRate', 'averageSessionDuration', 'conversions', "
                        "'totalRevenue', 'eventCount'. Defaults to ['activeUsers', 'sessions', 'screenPageViews']."
                    ),
                },
                "table_name": {
                    "type": "string",
                    "description": "ClickHouse table name to create and insert into. Defaults to 'ga_traffic'.",
                },
            },
            "required": ["property_id", "start_date", "end_date"],
        },
    })

    client.beta.agents.update(
        agent_id=AGENT_ID,
        version=agent.version,
        tools=existing_tools,
    )
    print(f"Registered ga_sync_to_clickhouse on agent {AGENT_ID}")
    print(f"Total tools: {len(existing_tools)}")


if __name__ == "__main__":
    main()
