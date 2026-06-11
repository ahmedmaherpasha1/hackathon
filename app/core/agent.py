import json
import logging

from anthropic import Anthropic

from app.config import settings
from app.core.clickhouse import get_client

logger = logging.getLogger(__name__)

AGENT_ID = "agent_01RSHMAKBJiSYBU6Gpo9GsF1"


def get_anthropic_client() -> Anthropic:
    return Anthropic(api_key=settings.anthropic_api_key)


def execute_custom_tool(tool_name: str, tool_input: dict, user_id: str = "default") -> str:
    # Composio generic proxy tool
    if tool_name == "composio_action":
        from app.services.composio_service import execute_tool
        action = tool_input["action"]
        params = tool_input.get("params", {})
        logger.info("Executing Composio action %s for user %s", action, user_id)
        return execute_tool(user_id, action, params)

    ch = get_client()

    match tool_name:
        case "clickhouse_query":
            sql = tool_input["sql"]
            logger.info("Executing query: %s", sql)
            result = ch.query(sql)
            return json.dumps({
                "columns": result.column_names,
                "rows": [list(row) for row in result.result_rows],
                "row_count": result.row_count,
            }, default=str)

        case "clickhouse_command":
            sql = tool_input["sql"]
            logger.info("Executing command: %s", sql)
            result = ch.command(sql)
            return json.dumps({"result": str(result)})

        case "clickhouse_list_tables":
            logger.info("Listing tables")
            result = ch.query(
                "SELECT name, total_rows, formatReadableSize(total_bytes) as size "
                "FROM system.tables "
                "WHERE database = currentDatabase() AND engine != '' "
                "ORDER BY name"
            )
            tables = [
                {"name": row[0], "rows": row[1], "size": row[2]}
                for row in result.result_rows
            ]
            return json.dumps({"tables": tables}, default=str)

        case "clickhouse_describe_table":
            table = tool_input["table"]
            logger.info("Describing table: %s", table)
            result = ch.query(
                "SELECT name, type, default_kind, default_expression, comment "
                "FROM system.columns "
                "WHERE database = currentDatabase() AND table = {table:String} "
                "ORDER BY position",
                parameters={"table": table},
            )
            columns = [
                {
                    "name": row[0],
                    "type": row[1],
                    "default": f"{row[2]} {row[3]}".strip() if row[2] else None,
                    "comment": row[4] or None,
                }
                for row in result.result_rows
            ]
            return json.dumps({"table": table, "columns": columns}, default=str)

        case _:
            return json.dumps({"error": f"Unknown tool: {tool_name}"})
