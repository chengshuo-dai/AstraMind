"""AstraMind tool adapter for direct imports and CLI fallback execution."""

from __future__ import annotations

import asyncio
import importlib
from pathlib import Path
from typing import Any, Callable

from loguru import logger
from nanobot.agent.tools.base import Tool
from nanobot.agent.tools.registry import ToolRegistry


# Cache imported tool functions at startup.

_FUNC_CACHE: dict[str, Callable] = {}
_MODULES = ["core.new_tools", "core.archive_tools", "core.ocr_tools",
            "core.email_tools", "core.filetools_organize", "core.tools",
            "core.db_tools"]


def _get_func(name: str) -> Callable | None:
    if name in _FUNC_CACHE:
        return _FUNC_CACHE[name]
    for mod_path in _MODULES:
        try:
            mod = importlib.import_module(mod_path)
            fn = getattr(mod, name, None)
            if fn is not None:
                _FUNC_CACHE[name] = fn
                return fn
        except Exception:
            continue
    return None


# ── AstraMind tool wrapper ──

class AstraMindTool(Tool):
    """Execute an AstraMind tool via direct import or CLI fallback."""

    def __init__(self, name: str, description: str, param_schema: dict, required: list[str] | None = None):
        self._name = name
        self._desc = description
        schema: dict = {"type": "object", "properties": param_schema}
        if required:
            schema["required"] = required
        self._schema = schema
        self._func: Callable | None = _get_func(name)

    @property
    def name(self) -> str:
        return self._name

    @property
    def description(self) -> str:
        return self._desc

    @property
    def parameters(self) -> dict[str, Any]:
        return self._schema

    async def execute(self, **kwargs: Any) -> str:
        logger.info("Tool: {} args={}", self._name, str(kwargs)[:200])
        try:
            if self._func is not None:
                result = await asyncio.to_thread(self._func, **kwargs)
                return str(result)[:4000]
            # fallback CLI
            import subprocess, sys, json as _j, os as _os
            cli = str(Path(__file__).resolve().parent.parent / "cli.py")
            env = {**_os.environ, "PYTHONIOENCODING": "utf-8"}
            proc = subprocess.run(
                [sys.executable, cli, self._name, _j.dumps(kwargs, ensure_ascii=False)],
                capture_output=True, text=True, timeout=120,
                encoding="utf-8", errors="replace", env=env,
            )
            out = (proc.stdout or "").strip()
            for line in reversed(out.splitlines()):
                try:
                    obj = _j.loads(line)
                    if obj.get("ok"):
                        return str(obj["result"])[:4000]
                except _j.JSONDecodeError:
                    continue
            return (proc.stderr or "")[-300:] or "(No output)"
        except asyncio.TimeoutError:
            return f"timeout: {self._name}"
        except Exception as e:
            return f"Error: {type(e).__name__}: {str(e)[:200]}"


# ── Tools ──

# (name, description, properties_dict, required_list_or_None)
TOOL_DEFS: list[tuple[str, str, dict, list[str] | None]] = [
    ("create_document", "Create a Word document. save_path must include a .docx filename.",
     {"title": {"type": "string", "description": "Document title"},
      "content": {"type": "string", "description": "Body content"},
      "save_path": {"type": "string", "description": "Save path including .docx"},
      "count": {"type": "integer", "description": "Number of generated items, default 1"}},
     ["title", "save_path"]),
    ("create_table", "create Excel table",
     {"headers": {"type": "string", "description": "Header"},
      "rows": {"type": "string", "description": "Rows|"},
      "save_path": {"type": "string", "description": "SavePath"}},
     ["headers", "save_path"]),
    ("create_presentation", "create presentation",
     {"title": {"type": "string"}, "slides": {"type": "string", "description": "JSON slide list"},
      "save_path": {"type": "string"}},
     ["title", "save_path"]),
    ("read_document", "Read PDF, Word, Excel, or PowerPoint document content",
     {"path": {"type": "string"}},
     ["path"]),
    ("delete_file", "Delete file(requires confirmation)",
     {"path": {"type": "string"}, "confirm": {"type": "boolean", "description": "confirmDelete"}},
     ["path", "confirm"]),
    ("knowledge_stats", "Knowledge Base Stats", {}, []),
    ("list_allowed_directories", "List allowed file-access directories", {}, []),

    # ── BasicTools ──
    ("get_time", "Get the current date and time", {}, []),
    ("calculator", "Calculate an expression", {"expr": {"type": "string", "description": "Example: 1+2*3"}}, ["expr"]),
    ("run_code", "Execute Python code", {"code": {"type": "string", "description": "Python code"}}, ["code"]),

    # ── Data processing ──
    ("analyze_data", "Analyze CSV or Excel data and return statistics", {"data_source": {"type": "string"}, "column": {"type": "string"}}, []),
    ("format_data", "Format data with a supported operation", {"data": {"type": "string"}, "operation": {"type": "string"}}, ["data"]),
    ("clean_data", "Data cleaning", {"data_source": {"type": "string"}}, []),
    ("convert_data", "Format conversion", {"data_source": {"type": "string"}, "target_format": {"type": "string"}}, []),
    ("etl_pipeline", "Run an ETL data-processing pipeline", {"source": {"type": "string"}, "operations": {"type": "string"}}, []),

    # ── Knowledge Base ──
    ("query_knowledge", "Semantic retrieval from the knowledge base", {"query": {"type": "string"}}, ["query"]),
    ("index_knowledge", "Index a file or folder into the knowledge base", {"path": {"type": "string"}}, ["path"]),
    ("remove_from_knowledge", "Delete a document from the knowledge base", {"name": {"type": "string"}}, ["name"]),

    # ── OCR ──
    ("ocr_image", "Image OCR", {"image_path": {"type": "string"}}, ["image_path"]),
    ("ocr_pdf", "PDFOCR", {"pdf_path": {"type": "string"}}, ["pdf_path"]),
    ("ocr_batch", "Run OCR over a folder", {"directory": {"type": "string"}}, ["directory"]),

    # ── Archive ──
    ("browse_archive", "browse archive content", {"path": {"type": "string", "description": "ArchivePath"}}, ["path"]),
    ("extract_archive", "extract archive", {"path": {"type": "string", "description": "ArchivePath"}, "output_dir": {"type": "string"}}, ["path"]),
    ("create_archive", "create archive", {"sources": {"type": "string"}, "output_path": {"type": "string"}}, ["sources", "output_path"]),

    # ── Email ──
    ("parse_email", "Parse an email file", {"file_path": {"type": "string"}}, ["file_path"]),
    ("batch_parse_emails", "batch parse emails", {"directory": {"type": "string"}}, ["directory"]),
    ("extract_email_attachments", "extract email attachment", {"file_path": {"type": "string"}, "output_dir": {"type": "string"}}, ["file_path"]),

    # ── File organization ──
    ("organize_files", "Categorize files by type, date, size, or flat directory", {"source_dir": {"type": "string"}, "mode": {"type": "string"}}, []),
    ("rename_files", "Batch rename files. Modes: prefix, suffix, replace, regex, number.", {"directory": {"type": "string"}, "pattern": {"type": "string", "description": "Mode: prefix/suffix/replace/regex/number"}, "value": {"type": "string", "description": "Mode parameter"}}, ["directory"]),
    ("deduplicate_files", "Deduplicate files", {"directory": {"type": "string"}}, ["directory"]),

    # ── Output validation tool ──
    ("verify_output", "Verify output file data: row count, empty values, column names, and totals.",
     {"path": {"type": "string", "description": "File path to verify"},
      "expect_rows": {"type": "integer", "description": "Expected data row count (0=do not check, excluding header row)"},
      "check_columns": {"type": "string", "description": "Required column names, comma-separated"},
      "sheet_name": {"type": "string", "description": "Excel Sheet name(empty=all sheets)"},
      "check_sum": {"type": "string", "description": "Total check, for example 'Amount=1000' or 'Amount=-' to report only"}},
     ["path"]),

    # ── DatabaseTools ──
    ("db_connect", "Connect to a database (MySQL/PostgreSQL) and return a connection ID",
     {"db_type": {"type": "string", "description": "mysql or postgresql"},
      "host": {"type": "string"}, "port": {"type": "integer"},
      "database": {"type": "string"}, "username": {"type": "string"},
      "password": {"type": "string"}},
     ["db_type", "host", "database", "username", "password"]),
    ("db_list_tables", "List all database tables",
     {"connection_id": {"type": "string"}}, ["connection_id"]),
    ("db_describe_table", "view table schema details",
     {"connection_id": {"type": "string"}, "table_name": {"type": "string"}},
     ["connection_id", "table_name"]),
    ("db_execute_query", "Execute SQL query and return results",
     {"connection_id": {"type": "string"}, "sql": {"type": "string"},
      "limit": {"type": "integer", "description": "Maximum returned rows, default 100"}},
     ["connection_id", "sql"]),
    ("db_test_connection", "Test a database connection",
     {"db_type": {"type": "string"}, "host": {"type": "string"},
      "port": {"type": "integer"}, "database": {"type": "string"},
      "username": {"type": "string"}, "password": {"type": "string"}},
     ["db_type", "host", "database", "username", "password"]),
    ("db_disconnect", "Disconnect database",
     {"connection_id": {"type": "string"}}, ["connection_id"]),
]


def register_astramind_tools(registry: ToolRegistry, project_root: Path):
    for item in TOOL_DEFS:
        name, desc, params, required = item[0], item[1], item[2], item[3] if len(item) > 3 else None
        try:
            registry.register(AstraMindTool(name, desc, params, required))
        except Exception as e:
            logger.warning("Registering tool {} failed: {}", name, e)
    logger.info("Registered {} AstraMind tools", len(TOOL_DEFS))
