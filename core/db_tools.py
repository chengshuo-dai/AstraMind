"""Databaseconnection and management tools — support SQLite / MySQL / PostgreSQL

provide two entrypoints: 
1. @register_tool decorator registration, allow CLI subprocessor nanobot adaptercall
2.  import count SmartQueryService Use

connection management strategy: 
- nanobot adapter: memory persistence(recommended)
- CLI subprocess: JSON File data/db_connections/
"""

import json
import os
import time
import uuid
import threading
from typing import Optional

from core.logger import setup_logger

logger = setup_logger("astramind.db_tools")

# connection(CLI subprocessMode)
_CONN_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "db_connections")
_CONN_LOCK = threading.Lock()


def _conn_path(conn_id: str) -> str:
    os.makedirs(_CONN_DIR, exist_ok=True)
    return os.path.join(_CONN_DIR, f"{conn_id}.json")


def _save_conn(conn_id: str, info: dict):
    with _CONN_LOCK:
        with open(_conn_path(conn_id), "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False)


def _load_conn(conn_id: str) -> Optional[dict]:
    path = _conn_path(conn_id)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _remove_conn(conn_id: str):
    path = _conn_path(conn_id)
    try:
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


def _get_mysql_connection(config: dict):
    """create MySQL connection"""
    import pymysql
    return pymysql.connect(
        host=config["host"],
        port=int(config.get("port", 3306)),
        user=config["username"],
        password=config.get("password", ""),
        database=config["database"],
        charset="utf8mb4",
        connect_timeout=10,
    )


def _get_pg_connection(config: dict):
    """create PostgreSQL connection"""
    import psycopg2
    return psycopg2.connect(
        host=config["host"],
        port=int(config.get("port", 5432)),
        user=config["username"],
        password=config.get("password", ""),
        dbname=config["database"],
        connect_timeout=10,
    )


def _create_connection(config: dict):
    db_type = config.get("db_type", "mysql").lower()
    if db_type == "mysql":
        return _get_mysql_connection(config)
    elif db_type == "postgresql":
        return _get_pg_connection(config)
    raise ValueError(f"unsupported database type: {db_type}")


def _mysql_list_tables(conn) -> list[dict]:
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT table_name, table_type, table_schema FROM information_schema.tables WHERE table_schema = DATABASE() ORDER BY table_name")
        return [{"table_name": r[0], "table_type": r[1], "table_schema": r[2]} for r in cursor.fetchall()]
    finally:
        cursor.close()


def _pg_list_tables(conn) -> list[dict]:
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT table_name, table_type, table_schema FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name")
        return [{"table_name": r[0], "table_type": r[1], "table_schema": r[2]} for r in cursor.fetchall()]
    finally:
        cursor.close()


def db_connect(db_type: str = "mysql", host: str = "localhost", port: int = 3306,
               database: str = "", username: str = "", password: str = "") -> str:
    """connect database, Returnconnection ID"""
    config = {"db_type": db_type, "host": host, "port": port,
              "database": database, "username": username, "password": password}
    try:
        conn = _create_connection(config)
        conn_id = uuid.uuid4().hex[:12]
        _save_conn(conn_id, config)
        conn.close()
        return f"✅ Database connected!connection ID: {conn_id}\nType: {db_type} | host: {host}:{port} | Database: {database}"
    except Exception as e:
        return f"❌ Database connection failed: {str(e)}"


def db_test_connection(db_type: str = "mysql", host: str = "localhost", port: int = 3306,
                       database: str = "", username: str = "", password: str = "") -> str:
    """Test whether the database connection is available"""
    config = {"db_type": db_type, "host": host, "port": port,
              "database": database, "username": username, "password": password}
    try:
        conn = _create_connection(config)
        conn.close()
        return "✅ Connection test succeeded!Databaseconnection available."
    except Exception as e:
        return f"❌ connection test failed: {str(e)}"


def db_list_tables(connection_id: str = "") -> str:
    """columnlist database tables"""
    info = _load_conn(connection_id)
    if not info:
        return "❌ Connection ID is invalid or expired; reconnect"
    try:
        conn = _create_connection(info)
        db_type = info.get("db_type", "mysql")
        if db_type == "mysql":
            tables = _mysql_list_tables(conn)
        else:
            tables = _pg_list_tables(conn)
        conn.close()
        if not tables:
            return "No tables in database"
        lines = [f"📋 total {len(tables)} Table: "]
        for t in tables:
            lines.append(f"  - {t['table_name']}  ({t.get('table_type', 'TABLE')})")
        return "\n".join(lines)
    except Exception as e:
        return f"❌ Failed to get table list: {str(e)}"


def _mysql_describe_table(conn, table_name: str) -> dict:
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT column_name, data_type, is_nullable, column_default, character_maximum_length, column_comment FROM information_schema.columns WHERE table_schema = DATABASE() AND table_name = %s ORDER BY ordinal_position", (table_name,))
        columns = [{"column_name": r[0], "data_type": r[1], "is_nullable": r[2] == "YES", "column_default": r[3], "max_length": r[4], "comment": r[5] or ""} for r in cursor.fetchall()]

        cursor.execute("SELECT column_name FROM information_schema.key_column_usage WHERE table_schema = DATABASE() AND table_name = %s AND constraint_name = 'PRIMARY'", (table_name,))
        primary_keys = [r[0] for r in cursor.fetchall()]

        cursor.execute("SELECT column_name, referenced_table_name, referenced_column_name FROM information_schema.key_column_usage WHERE table_schema = DATABASE() AND table_name = %s AND referenced_table_name IS NOT NULL", (table_name,))
        foreign_keys = [{"column": r[0], "ref_table": r[1], "ref_column": r[2]} for r in cursor.fetchall()]

        cursor.execute("SELECT table_comment FROM information_schema.tables WHERE table_schema = DATABASE() AND table_name = %s", (table_name,))
        table_comment = (cursor.fetchone() or [""])[0] or ""

        return {"table_name": table_name, "columns": columns, "primary_keys": primary_keys, "foreign_keys": foreign_keys, "table_comment": table_comment}
    finally:
        cursor.close()


def _pg_describe_table(conn, table_name: str) -> dict:
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT column_name, data_type, is_nullable, column_default FROM information_schema.columns WHERE table_name = %s AND table_schema = 'public' ORDER BY ordinal_position", (table_name,))
        columns = [{"column_name": r[0], "data_type": r[1], "is_nullable": r[2] == "YES", "column_default": r[3]} for r in cursor.fetchall()]

        cursor.execute("SELECT column_name FROM information_schema.key_column_usage WHERE table_name = %s AND table_schema = 'public' AND constraint_name IN (SELECT constraint_name FROM information_schema.table_constraints WHERE table_name = %s AND constraint_type = 'PRIMARY KEY')", (table_name, table_name))
        primary_keys = [r[0] for r in cursor.fetchall()]

        cursor.execute("SELECT column_name, referenced_table_name, referenced_column_name FROM information_schema.key_column_usage WHERE table_name = %s AND table_schema = 'public' AND referenced_table_name IS NOT NULL", (table_name,))
        foreign_keys = [{"column": r[0], "ref_table": r[1], "ref_column": r[2]} for r in cursor.fetchall()]

        return {"table_name": table_name, "columns": columns, "primary_keys": primary_keys, "foreign_keys": foreign_keys, "table_comment": ""}
    finally:
        cursor.close()


def db_describe_table(connection_id: str = "", table_name: str = "") -> str:
    """get table schema details"""
    info = _load_conn(connection_id)
    if not info:
        return "❌ Connection ID is invalid or expired; reconnect"
    try:
        conn = _create_connection(info)
        db_type = info.get("db_type", "mysql")
        if db_type == "mysql":
            schema = _mysql_describe_table(conn, table_name)
        else:
            schema = _pg_describe_table(conn, table_name)
        conn.close()

        lines = [f"📋 Table: {schema['table_name']}"]
        if schema.get("table_comment"):
            lines.append(f"  comment: {schema['table_comment']}")

        lines.append("\n  Fields:")
        for col in schema["columns"]:
            nullable = "NULL" if col["is_nullable"] else "NOT NULL"
            comment = f" — {col.get('comment', '')}" if col.get('comment') else ""
            lines.append(f"    {col['column_name']}  ({col['data_type']})  {nullable}{comment}")

        if schema.get("primary_keys"):
            lines.append(f"\n  Primary key: {', '.join(schema['primary_keys'])}")
        if schema.get("foreign_keys"):
            lines.append("  Foreign key:")
            for fk in schema["foreign_keys"]:
                lines.append(f"    {fk['column']} → {fk['ref_table']}.{fk['ref_column']}")

        return "\n".join(lines)
    except Exception as e:
        return f"❌ Failed to get table schema: {str(e)}"


def db_execute_query(connection_id: str = "", sql: str = "", limit: int = 100) -> str:
    """Execute SQL query and return results"""
    info = _load_conn(connection_id)
    if not info:
        return "❌ Connection ID is invalid or expired; reconnect"
    try:
        conn = _create_connection(info)
        cursor = conn.cursor()
        try:
            if limit > 0 and "LIMIT" not in sql.upper():
                sql = sql.rstrip(";") + f" LIMIT {limit}"
            cursor.execute(sql)

            if cursor.description:
                columns = [desc[0] for desc in cursor.description]
                rows = cursor.fetchall()
                # Format result
                result_lines = [f"📊 QueryResult ({len(rows)} row, {len(columns)} column):"]
                result_lines.append("  " + " | ".join(f"{c[:20]}" for c in columns))
                result_lines.append("  " + "-" * min(80, len(columns) * 22))
                for row in rows[:50]:
                    vals = []
                    for v in row:
                        if v is None:
                            vals.append("NULL")
                        elif isinstance(v, (int, float)):
                            vals.append(str(v))
                        else:
                            s = str(v)[:30]
                            vals.append(s)
                    result_lines.append("  " + " | ".join(vals))
                if len(rows) > 50:
                    result_lines.append(f"  ... showing only first 50 rows, total {len(rows)} row")
                return "\n".join(result_lines)
            else:
                return f"✅ QueryExecuteSuccess, affected {cursor.rowcount} row"
        finally:
            cursor.close()
            conn.close()
    except Exception as e:
        return f"❌ QueryExecution failed: {str(e)}"


def db_disconnect(connection_id: str = "") -> str:
    """Disconnect database"""
    _remove_conn(connection_id)
    return f"✅ connection {connection_id} disconnected"


def db_get_schema_full(connection_id: str = "", table_name: str = "") -> dict:
    """get complete table schema(Returndict, smart query serviceUse, CLI)"""
    info = _load_conn(connection_id)
    if not info:
        return {"error": "invalid connection"}
    try:
        conn = _create_connection(info)
        db_type = info.get("db_type", "mysql")
        if db_type == "mysql":
            schema = _mysql_describe_table(conn, table_name)
        else:
            schema = _pg_describe_table(conn, table_name)
        conn.close()
        return schema
    except Exception as e:
        return {"error": str(e)}


def db_get_tables_list(connection_id: str = "") -> list[dict]:
    """get table list(Returndictlist, smart query serviceUse)"""
    info = _load_conn(connection_id)
    if not info:
        return []
    try:
        conn = _create_connection(info)
        db_type = info.get("db_type", "mysql")
        if db_type == "mysql":
            tables = _mysql_list_tables(conn)
        else:
            tables = _pg_list_tables(conn)
        conn.close()
        return tables
    except Exception:
        return []


# ---- AstraMindTools(allow @register_tool decorator) ----

from core.tools import register_tool  # noqa: E402

register_tool(
    name="db_connect",
    description="Connect to a database (MySQL/PostgreSQL) and return a connection ID",
    parameters={
        "db_type": {"type": "string", "description": "Database type: mysql or postgresql"},
        "host": {"type": "string", "description": "Host address, default localhost"},
        "port": {"type": "integer", "description": "Port, MySQL3306, PostgreSQL5432"},
        "database": {"type": "string", "description": "Database name"},
        "username": {"type": "string", "description": "Username"},
        "password": {"type": "string", "description": "Password"},
    },
    category="database",
    timeout=15,
)(db_connect)

register_tool(
    name="db_list_tables",
    description="List all database tables",
    parameters={
        "connection_id": {"type": "string", "description": "Database connection ID"},
    },
    category="database",
    timeout=15,
)(db_list_tables)

register_tool(
    name="db_describe_table",
    description="view table schema details(Fieldsname, Type, Primary key, Foreign keyetc.)",
    parameters={
        "connection_id": {"type": "string", "description": "Database connection ID"},
        "table_name": {"type": "string", "description": "Table name"},
    },
    category="database",
    timeout=15,
)(db_describe_table)

register_tool(
    name="db_execute_query",
    description="Execute SQL Querystatement and return results",
    parameters={
        "connection_id": {"type": "string", "description": "Database connection ID"},
        "sql": {"type": "string", "description": "SQL Querystatement, for example SELECT * FROM users"},
        "limit": {"type": "integer", "description": "Maximum returned rows, default 100"},
    },
    category="database",
    timeout=60,
)(db_execute_query)

register_tool(
    name="db_test_connection",
    description="Test whether the database connection is available",
    parameters={
        "db_type": {"type": "string", "description": "Database type"},
        "host": {"type": "string", "description": "Host address"},
        "port": {"type": "integer", "description": "Port"},
        "database": {"type": "string", "description": "Database name"},
        "username": {"type": "string", "description": "Username"},
        "password": {"type": "string", "description": "Password"},
    },
    category="database",
    timeout=15,
)(db_test_connection)

register_tool(
    name="db_disconnect",
    description="Disconnect database",
    parameters={
        "connection_id": {"type": "string", "description": "Database connection ID"},
    },
    category="database",
    timeout=5,
)(db_disconnect)
