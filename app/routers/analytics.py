from fastapi import APIRouter, Depends
from clickhouse_connect.driver import Client

from app.core.clickhouse import get_client

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


@router.get("/health")
def health_check(client: Client = Depends(get_client)) -> dict:
    result = client.query("SELECT 1")
    return {"status": "ok", "clickhouse": result.result_rows[0][0] == 1}


@router.get("/tables")
def list_tables(client: Client = Depends(get_client)) -> dict:
    result = client.query("SHOW TABLES")
    tables = [row[0] for row in result.result_rows]
    return {"tables": tables}


@router.get("/query")
def run_query(q: str, client: Client = Depends(get_client)) -> dict:
    result = client.query(q)
    return {
        "columns": result.column_names,
        "rows": result.result_rows,
        "row_count": result.row_count,
    }
