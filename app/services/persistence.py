import logging

from app.core.clickhouse import get_client

logger = logging.getLogger(__name__)

USERS_DDL = """
CREATE TABLE IF NOT EXISTS users (
    user_id              String,
    created_at           DateTime64(3, 'UTC') DEFAULT now64(3),
    last_seen            DateTime64(3, 'UTC') DEFAULT now64(3),
    selected_ga_property String DEFAULT ''
) ENGINE = ReplacingMergeTree(last_seen)
ORDER BY user_id
"""

SESSIONS_DDL = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id  String,
    user_id     String,
    created_at  DateTime64(3, 'UTC') DEFAULT now64(3),
    status      String DEFAULT 'active'
) ENGINE = ReplacingMergeTree(created_at)
ORDER BY session_id
"""

MESSAGES_DDL = """
CREATE TABLE IF NOT EXISTS messages (
    id          UUID DEFAULT generateUUIDv4(),
    session_id  String,
    role        String,
    text        String,
    tool_name   Nullable(String),
    created_at  DateTime64(3, 'UTC') DEFAULT now64(3)
) ENGINE = MergeTree()
ORDER BY (session_id, created_at)
"""

CONNECTIONS_DDL = """
CREATE TABLE IF NOT EXISTS connections (
    user_id       String,
    toolkit       String,
    connected_at  DateTime64(3, 'UTC') DEFAULT now64(3)
) ENGINE = ReplacingMergeTree(connected_at)
ORDER BY (user_id, toolkit)
"""


def ensure_tables() -> None:
    client = get_client()
    for ddl in (USERS_DDL, SESSIONS_DDL, MESSAGES_DDL, CONNECTIONS_DDL):
        client.command(ddl)
    logger.info("ClickHouse tables ensured")


# --- Users ---

def upsert_user(user_id: str, selected_ga_property: str = "") -> None:
    get_client().command(
        "INSERT INTO users (user_id, last_seen, selected_ga_property) VALUES "
        "({user_id:String}, now64(3), {prop:String})",
        parameters={"user_id": user_id, "prop": selected_ga_property},
    )


def get_user(user_id: str) -> dict | None:
    result = get_client().query(
        "SELECT user_id, created_at, last_seen, selected_ga_property "
        "FROM users FINAL WHERE user_id = {uid:String}",
        parameters={"uid": user_id},
    )
    if result.result_rows:
        row = result.result_rows[0]
        return {
            "user_id": row[0],
            "created_at": str(row[1]),
            "last_seen": str(row[2]),
            "selected_ga_property": row[3],
        }
    return None


# --- Sessions ---

def save_session(session_id: str, user_id: str) -> None:
    get_client().command(
        "INSERT INTO sessions (session_id, user_id) VALUES "
        "({sid:String}, {uid:String})",
        parameters={"sid": session_id, "uid": user_id},
    )


def get_active_sessions() -> list[dict]:
    result = get_client().query(
        "SELECT session_id, user_id FROM sessions FINAL WHERE status = 'active'"
    )
    return [{"session_id": r[0], "user_id": r[1]} for r in result.result_rows]


def get_user_sessions(user_id: str) -> list[dict]:
    result = get_client().query(
        "SELECT session_id, created_at, status FROM sessions FINAL "
        "WHERE user_id = {uid:String} ORDER BY created_at DESC",
        parameters={"uid": user_id},
    )
    return [
        {"session_id": r[0], "created_at": str(r[1]), "status": r[2]}
        for r in result.result_rows
    ]


# --- Messages ---

def save_message(session_id: str, role: str, text: str, tool_name: str | None = None) -> None:
    get_client().command(
        "INSERT INTO messages (session_id, role, text, tool_name) VALUES "
        "({sid:String}, {role:String}, {text:String}, {tn:Nullable(String)})",
        parameters={"sid": session_id, "role": role, "text": text, "tn": tool_name},
    )


def get_session_messages(session_id: str) -> list[dict]:
    result = get_client().query(
        "SELECT role, text, tool_name, created_at FROM messages "
        "WHERE session_id = {sid:String} ORDER BY created_at ASC",
        parameters={"sid": session_id},
    )
    return [
        {"role": r[0], "text": r[1], "tool_name": r[2], "created_at": str(r[3])}
        for r in result.result_rows
    ]


# --- Connections ---

def save_connection(user_id: str, toolkit: str) -> None:
    get_client().command(
        "INSERT INTO connections (user_id, toolkit) VALUES "
        "({uid:String}, {tk:String})",
        parameters={"uid": user_id, "tk": toolkit},
    )


def get_user_connections(user_id: str) -> list[str]:
    result = get_client().query(
        "SELECT toolkit FROM connections FINAL WHERE user_id = {uid:String}",
        parameters={"uid": user_id},
    )
    return [r[0] for r in result.result_rows]


def delete_connection(user_id: str, toolkit: str) -> None:
    get_client().command(
        "DELETE FROM connections WHERE user_id = {uid:String} AND toolkit = {tk:String}",
        parameters={"uid": user_id, "tk": toolkit},
    )
