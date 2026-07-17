"""smart query service — NL2SQL Flow

: 
1. ReadDatabaseconfiguration → connect database
2. ReadSavetable metadata(Table)
3. LLM Table
4. LLM generate SQL from table schema
5. Execute SQL Query
6. LLM generatedata
7. ReturnResult
"""

import json
import logging
import os
import sys
from typing import Optional

from core.logger import setup_logger

logger = setup_logger("astramind.smart_query")


def _get_model():
    """modeladapter"""
    from core.models import ModelRouter
    import yaml
    config_path = os.path.join(os.path.dirname(__file__), "..", "config.yaml")
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    # DatabaseReadmodelconfiguration
    try:
        from core.database.db import get_db
        db = get_db()
        model_type = db.get_setting("model_type", "")
        if model_type in ("ollama", "openai"):
            config.setdefault("models", {})["default"] = model_type
            if model_type == "ollama":
                oc = config.setdefault("models", {}).setdefault("ollama", {})
                url = db.get_setting("ollama_url", "")
                if url:
                    oc["base_url"] = url
                m = db.get_setting("chat_model", "")
                if m:
                    oc["model"] = m
            elif model_type == "openai":
                oc = config.setdefault("models", {}).setdefault("openai", {})
                url = db.get_setting("openai_base_url", "")
                if url:
                    oc["base_url"] = url
                key = db.get_setting("openai_api_key", "")
                if key:
                    oc["api_key"] = key
                m = db.get_setting("openai_model", "")
                if m:
                    oc["model"] = m
    except Exception:
        pass
    router = ModelRouter(config)
    return router.get()


def _build_schema_text(table_metas: list[dict]) -> str:
    """Tabledatalist schema text"""
    parts = []
    for meta in table_metas:
        lines = [f"Table name: {meta['table_name']}"]
        if meta.get("table_comment"):
            lines.append(f"  Tabledescription: {meta['table_comment']}")
        if meta.get("business_context"):
            lines.append(f"  : {meta['business_context']}")
        lines.append("  Fields:")
        for col in meta.get("columns", []):
            nullable = "NULL" if col.get("is_nullable") else "NOT NULL"
            comment = f" — {col.get('comment', '')}" if col.get('comment') else ""
            lines.append(f"    {col['column_name']} ({col['data_type']}) {nullable}{comment}")
        if meta.get("primary_keys"):
            lines.append(f"  Primary key: {', '.join(meta['primary_keys'])}")
        if meta.get("foreign_keys"):
            lines.append("  Foreign key:")
            for fk in meta["foreign_keys"]:
                lines.append(f"    {fk.get('column', '')} → {fk.get('ref_table', '')}.{fk.get('ref_column', '')}")
        if meta.get("row_count", 0) > 0:
            lines.append(f"  data:  {meta['row_count']} row")
        parts.append("\n".join(lines))
    return "\n\n---\n\n".join(parts)


class SmartQueryService:
    """smart query service"""

    def __init__(self):
        self.model = None

    def _ensure_model(self):
        if self.model is None:
            self.model = _get_model()

    def select_tables(self, user_query: str, table_metas: list[dict]) -> list[str]:
        """Use the LLM to choose relevant tables for a user question."""
        self._ensure_model()
        if len(table_metas) == 1:
            return [table_metas[0]["table_name"]]

        schema_text = _build_schema_text(table_metas)

        prompt = f"""You are a database analyst. Choose the relevant tables for the user's question.

User question: {user_query}

Available table information:
{schema_text}

Return only table names separated by commas. Do not include explanations.
Examples:
users
orders,users,products"""

        try:
            resp = self.model.chat([{"role": "user", "content": prompt}], temperature=0.1)
            selected = [t.strip() for t in resp.strip().split(",") if t.strip()]
            valid_names = {m["table_name"] for m in table_metas}
            valid = [t for t in selected if t in valid_names]
            if valid:
                return valid
            # fallback: ReturnfirstTable
            return [table_metas[0]["table_name"]]
        except Exception as e:
            logger.warning(f"Select tables failed: {e}")
            return [table_metas[0]["table_name"]]

    def generate_sql(self, user_query: str, table_metas: list[dict]) -> str:
        """LLM generate SQL from table schema"""
        self._ensure_model()
        schema_text = _build_schema_text(table_metas)

        prompt = f"""yes SQL .TableandUser question, generate SQL Query.

Table:
{schema_text}

User question: {user_query}

:
1. Output SQL , 
2. such asTable, Use JOIN
3. FieldsSource, UseTable nameprefix
4. Use SQL ( MySQL and PostgreSQL )
5. Contains ```sql code block"""

        try:
            resp = self.model.chat([{"role": "user", "content": prompt}], temperature=0.1)
            sql = resp.strip()
            # code block
            if sql.startswith("```"):
                sql = sql.split("\n", 1)[-1] if "\n" in sql else sql[3:]
            if sql.endswith("```"):
                sql = sql[:-3]
            # remove sql prefix
            if sql.upper().startswith("SQL"):
                sql = sql[3:].strip()
            return sql.strip()
        except Exception as e:
            logger.error(f"Generate SQL failed: {e}")
            return f"SELECT * FROM {table_metas[0]['table_name']} LIMIT 10"

    def generate_summary(self, user_query: str, query_result: dict) -> str:
        """Generate a natural-language summary for a query result."""
        self._ensure_model()
        rows = query_result.get("data", [])
        columns = query_result.get("columns", [])
        sql = query_result.get("sql", "")

        # Sample rows for the summarizer.
        sample = str(rows[:5]) if rows else "No data"

        prompt = f"""You are a data analyst. Summarize the user's question, SQL, and query result in English.

User question: {user_query}
Query SQL: {sql}
Returned columns: {', '.join(columns)}
Returned row count: {len(rows)}
Data sample: {sample[:1000]}

Provide 3-5 concise insights for the user."""

        try:
            resp = self.model.chat([{"role": "user", "content": prompt}], temperature=0.3)
            return resp.strip()
        except Exception as e:
            return f"Querycompleted, totalReturn {len(rows)} items."

    def full_query(self, user_query: str, config_id: int) -> dict:
        """Execute NL2SQL Query"""
        from core.database.db import get_db
        from core.db_tools import db_get_tables_list, db_get_schema_full
        import uuid

        db = get_db()
        config = db.get_decrypted_db_config(config_id)
        if not config:
            return {"success": False, "error": "Database configuration does not exist"}

        conn_config = {
            "db_type": config["db_type"],
            "host": config["host"],
            "port": config["port"],
            "database": config["database_name"],
            "username": config["username"],
            "password": config.get("password", ""),
        }

        # 1. ReadSavedtable metadata(Table)
        table_metas = db.get_table_metadata(config_id, qa_enabled_only=True)

        # such asdata, Database
        if not table_metas:
            # DatabaseTable
            try:
                from core.db_tools import _create_connection
                conn = _create_connection(conn_config)
                cursor = conn.cursor()
                db_type = config["db_type"]
                try:
                    if db_type == "mysql":
                        cursor.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = DATABASE()")
                    else:
                        cursor.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
                    all_tables = [r[0] for r in cursor.fetchall()]
                finally:
                    cursor.close()
                conn.close()

                for tn in all_tables:
                    conn2 = _create_connection(conn_config)
                    try:
                        if db_type == "mysql":
                            from core.db_tools import _mysql_describe_table
                            schema = _mysql_describe_table(conn2, tn)
                        else:
                            from core.db_tools import _pg_describe_table
                            schema = _pg_describe_table(conn2, tn)
                    finally:
                        conn2.close()

                    db.save_table_metadata(
                        config_id=config_id,
                        table_name=tn,
                        columns=schema.get("columns", []),
                        primary_keys=schema.get("primary_keys", []),
                        foreign_keys=schema.get("foreign_keys", []),
                        table_comment=schema.get("table_comment", ""),
                    )
                table_metas = db.get_table_metadata(config_id, qa_enabled_only=True)
            except Exception as e:
                return {"success": False, "error": f"ReadTablefailed: {str(e)}"}

        if not table_metas:
            return {"success": False, "error": "availableTable, inDatabaseAdmininTabledata"}

        # 2. LLM Table
        target_tables = self.select_tables(user_query, table_metas)
        target_metas = [m for m in table_metas if m["table_name"] in target_tables]

        # 3. LLM generate SQL
        sql = self.generate_sql(user_query, target_metas)

        # 4. Execute SQL
        try:
            from core.db_tools import _create_connection
            conn = _create_connection(conn_config)
            cursor = conn.cursor()
            try:
                #  LIMIT 
                final_sql = sql
                if "LIMIT" not in final_sql.upper() and final_sql.strip().upper().startswith("SELECT"):
                    final_sql = final_sql.rstrip(";") + " LIMIT 200"

                cursor.execute(final_sql)
                if cursor.description:
                    columns = [desc[0] for desc in cursor.description]
                    rows_data = cursor.fetchall()
                    data = []
                    for row in rows_data:
                        row_dict = {}
                        for i, v in enumerate(row):
                            if i < len(columns):
                                if isinstance(v, (int, float, str, bool)):
                                    row_dict[columns[i]] = v
                                elif v is None:
                                    row_dict[columns[i]] = None
                                else:
                                    row_dict[columns[i]] = str(v)
                        data.append(row_dict)
                else:
                    columns = []
                    data = []
                    rows_data = []
            finally:
                cursor.close()
                conn.close()

            query_result = {
                "success": True,
                "data": data,
                "columns": columns,
                "row_count": len(data),
                "sql": final_sql,
            }
        except Exception as e:
            return {"success": False, "error": f"SQL Execution failed: {str(e)}", "generated_sql": sql}

        # 5. LLM generate
        summary = self.generate_summary(user_query, query_result)

        return {
            "success": True,
            "data": {
                "data": query_result["data"],
                "columns": query_result["columns"],
                "total": query_result["row_count"],
                "generated_sql": query_result["sql"],
                "summary": summary,
                "table_names": target_tables,
            },
        }

    def full_query_stream(self, user_query: str, config_id: int):
        """ NL2SQL Query"""
        events = []

        def emit(step: str, status: str, message: str, details: dict = None):
            ev = {"type": "step", "step": step, "status": status, "message": message}
            if details:
                ev["details"] = details
            events.append(ev)
            return ev

        try:
            from core.database.db import get_db
            db = get_db()
            config = db.get_decrypted_db_config(config_id)
            if not config:
                yield emit("error", "failed", "Database configuration does not exist")
                return

            conn_config = {
                "db_type": config["db_type"],
                "host": config["host"],
                "port": config["port"],
                "database": config["database_name"],
                "username": config["username"],
                "password": config.get("password", ""),
            }

            yield emit("connect", "running", "inconnect database...")

            try:
                from core.db_tools import _create_connection
                conn = _create_connection(conn_config)
                conn.close()
            except Exception as e:
                yield emit("connect", "failed", f"Database connection failed: {str(e)}")
                yield {"type": "error", "message": str(e)}
                return

            yield emit("connect", "completed", f"connection {config['database_name']}")

            yield emit("metadata", "running", "inReadTabledata...")
            table_metas = db.get_table_metadata(config_id, qa_enabled_only=True)

            if not table_metas:
                yield emit("metadata", "failed", "Table, inDatabaseAdminin")
                yield {"type": "error", "message": "availableTable, Tabledata"}
                return

            yield emit("metadata", "completed", f"Read {len(table_metas)} Table")

            # LLM Table
            yield emit("select_tables", "running", "inanalysisQueryTable...")
            target_tables = self.select_tables(user_query, table_metas)
            yield emit("select_tables", "completed", f"Table: {', '.join(target_tables)}")

            # LLM generateSQL
            target_metas = [m for m in table_metas if m["table_name"] in target_tables]
            yield emit("generate_sql", "running", "ingenerate SQL from table schema...")
            sql = self.generate_sql(user_query, target_metas)
            yield emit("generate_sql", "completed", "SQL generateSuccess", {"sql": sql})

            # ExecuteSQL
            yield emit("execute", "running", "inExecute SQL Query...")
            conn = _create_connection(conn_config)
            cursor = conn.cursor()
            try:
                final_sql = sql
                if "LIMIT" not in final_sql.upper() and final_sql.strip().upper().startswith("SELECT"):
                    final_sql = final_sql.rstrip(";") + " LIMIT 200"
                cursor.execute(final_sql)
                if cursor.description:
                    columns = [desc[0] for desc in cursor.description]
                    rows_data = cursor.fetchall()
                    data = []
                    for row in rows_data:
                        row_dict = {}
                        for i, v in enumerate(row):
                            if i < len(columns):
                                if isinstance(v, (int, float, str, bool)):
                                    row_dict[columns[i]] = v
                                elif v is None:
                                    row_dict[columns[i]] = None
                                else:
                                    row_dict[columns[i]] = str(v)
                        data.append(row_dict)
                else:
                    columns, data = [], []
            finally:
                cursor.close()
                conn.close()

            yield emit("execute", "completed", f"QuerySuccess, Return {len(data)} items")

            query_result = {
                "data": data, "columns": columns,
                "row_count": len(data), "sql": final_sql,
            }

            # AI 
            yield emit("summary", "running", "ingeneratedata...")
            summary = self.generate_summary(user_query, query_result)
            yield emit("summary", "completed", "completed")

            # final result
            yield {"type": "result", "data": {
                "data": data, "columns": columns, "total": len(data),
                "generated_sql": final_sql, "summary": summary,
                "table_names": target_tables,
            }}

        except Exception as e:
            logger.error(f"Smart query error: {e}")
            yield {"type": "error", "message": str(e)}


# 
_smart_query_service: Optional[SmartQueryService] = None


def get_smart_query_service() -> SmartQueryService:
    global _smart_query_service
    if _smart_query_service is None:
        _smart_query_service = SmartQueryService()
    return _smart_query_service
