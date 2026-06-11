import json
import logging
import re

from app.core.clickhouse import get_client
from app.services.composio_service import execute_tool

logger = logging.getLogger(__name__)

PAGE_SIZE = 100_000
MAX_PAGES = 10


def _camel_to_snake(name: str) -> str:
    """Convert camelCase GA field name to snake_case ClickHouse column name."""
    result = re.sub(r"([A-Z])", r"_\1", name).lower().lstrip("_")
    return result.replace(".", "_")


def _ch_type_for_dimension(name: str) -> str:
    """Map GA dimension name to ClickHouse column type."""
    if name == "date":
        return "Date"
    return "String"


def _parse_ga_date(value: str) -> str:
    """Parse GA date format '20260601' to '2026-06-01'."""
    if len(value) == 8 and value.isdigit():
        return f"{value[:4]}-{value[4:6]}-{value[6:8]}"
    return value


def _build_create_table_sql(
    table_name: str,
    dimension_names: list[str],
    metric_names: list[str],
) -> str:
    """Generate CREATE TABLE IF NOT EXISTS DDL."""
    columns = ["    property_id String"]

    for dim in dimension_names:
        col_name = _camel_to_snake(dim)
        col_type = _ch_type_for_dimension(dim)
        columns.append(f"    {col_name} {col_type}")

    for metric in metric_names:
        col_name = _camel_to_snake(metric)
        columns.append(f"    {col_name} Float64 DEFAULT 0")

    columns.append("    synced_at DateTime64(3, 'UTC') DEFAULT now64(3)")

    order_by_cols = ["property_id"] + [_camel_to_snake(d) for d in dimension_names]

    partition_clause = ""
    if "date" in dimension_names:
        partition_clause = "\nPARTITION BY toYYYYMM(date)"

    col_block = ",\n".join(columns)
    order_by = ", ".join(order_by_cols)

    return (
        f"CREATE TABLE IF NOT EXISTS {table_name} (\n"
        f"{col_block}\n"
        f") ENGINE = ReplacingMergeTree(synced_at)\n"
        f"ORDER BY ({order_by})"
        f"{partition_clause}"
    )


def _transform_rows(
    rows: list[dict],
    dimension_names: list[str],
    metric_names: list[str],
    property_id: str,
) -> list[list]:
    """Transform GA report rows into flat lists for ClickHouse bulk insert."""
    result = []
    for row in rows:
        dim_values = row.get("dimensionValues", [])
        metric_values = row.get("metricValues", [])

        record = [property_id]

        for i, dim_name in enumerate(dimension_names):
            raw_val = dim_values[i]["value"] if i < len(dim_values) else ""
            if dim_name == "date":
                record.append(_parse_ga_date(raw_val))
            else:
                record.append(raw_val)

        for i in range(len(metric_names)):
            raw_val = metric_values[i]["value"] if i < len(metric_values) else "0"
            try:
                record.append(float(raw_val))
            except (ValueError, TypeError):
                record.append(0.0)

        result.append(record)
    return result


def sync_ga_report(
    user_id: str,
    property_id: str,
    start_date: str,
    end_date: str,
    dimensions: list[str] | None = None,
    metrics: list[str] | None = None,
    table_name: str = "ga_traffic",
) -> dict:
    """Fetch a GA report via Composio and bulk-insert into ClickHouse.

    Returns a summary dict (never the raw data).
    """
    if dimensions is None:
        dimensions = ["date"]
    if metrics is None:
        metrics = ["activeUsers", "sessions", "screenPageViews"]

    prop_resource = property_id if property_id.startswith("properties/") else f"properties/{property_id}"

    all_rows: list[dict] = []
    total_row_count = 0
    dimension_names: list[str] = []
    metric_names: list[str] = []

    for page in range(MAX_PAGES):
        offset = page * PAGE_SIZE
        logger.info("Fetching GA report page %d (offset=%d) for property %s", page + 1, offset, prop_resource)

        result = execute_tool(user_id, "GOOGLE_ANALYTICS_RUN_REPORT", {
            "property": prop_resource,
            "dateRanges": [{"startDate": start_date, "endDate": end_date}],
            "dimensions": [{"name": d} for d in dimensions],
            "metrics": [{"name": m} for m in metrics],
            "limit": PAGE_SIZE,
            "offset": offset,
        })

        if result["error"]:
            return {"status": "error", "error": result["error"], "rows_synced": 0}

        data = result["data"]
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except (json.JSONDecodeError, TypeError):
                return {"status": "error", "error": f"Could not parse GA response: {data[:200]}", "rows_synced": 0}

        if not data:
            return {"status": "error", "error": "Empty response from GA", "rows_synced": 0}

        # Extract headers on first page
        if page == 0:
            dimension_names = [h["name"] for h in data.get("dimensionHeaders", [])]
            metric_names = [h["name"] for h in data.get("metricHeaders", [])]
            total_row_count = int(data.get("rowCount", 0))
            logger.info("GA report: %d total rows, dims=%s, metrics=%s", total_row_count, dimension_names, metric_names)

            if not dimension_names:
                dimension_names = dimensions
            if not metric_names:
                metric_names = metrics

        rows = data.get("rows", [])
        if not rows:
            break

        all_rows.extend(rows)
        logger.info("Fetched %d rows (total so far: %d / %d)", len(rows), len(all_rows), total_row_count)

        if len(all_rows) >= total_row_count:
            break

    if not all_rows:
        return {"status": "ok", "table": table_name, "rows_synced": 0, "message": "No data for the given date range"}

    # Create table
    ch = get_client()
    ddl = _build_create_table_sql(table_name, dimension_names, metric_names)
    logger.info("Creating table:\n%s", ddl)
    ch.command(ddl)

    # Transform and bulk insert
    insert_data = _transform_rows(all_rows, dimension_names, metric_names, property_id)
    column_names = (
        ["property_id"]
        + [_camel_to_snake(d) for d in dimension_names]
        + [_camel_to_snake(m) for m in metric_names]
    )

    logger.info("Inserting %d rows into %s", len(insert_data), table_name)
    ch.insert(table_name, insert_data, column_names=column_names)

    return {
        "status": "ok",
        "table": table_name,
        "rows_synced": len(insert_data),
        "total_available": total_row_count,
        "columns": column_names,
        "date_range": f"{start_date} to {end_date}",
    }
