"""self-check engine — health checkgenerate"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from loguru import logger

from nanobot.agent.tools.registry import ToolRegistry

# ── checkitems ──────────────────────────────────────────

# inkeyTools(prefixgroup)
CRITICAL_TOOL_PREFIXES = {
    "mcp_quack_":                "DuckDBData analysis",
    "mcp_filesystem_":           "Filesystemoperation",
    "mcp_engineer-your-data_":  "Data processingengine",
}

# MCP servicename(prefix → configurationname)
MCP_SERVER_NAMES = {
    "mcp_quack_":                "quack",
    "mcp_filesystem_":           "filesystem",
    "mcp_memdb_":                "memdb",
    "mcp_excel_":                "excel",
    "mcp_charts_":               "charts",
    "mcp_doc-tools_":            "doc-tools",
    "mcp_image-gen_":            "image-gen",
    "mcp_engineer-your-data_":  "engineer-your-data",
}

# : connectionWarning, File/Chatetc.Basic
DEFAULT_OPTIONAL_MCP_SERVERS = frozenset({"engineer-your-data", "image-gen", "charts"})


class CheckResult:
    """itemscheckResult"""

    def __init__(self, name: str, label: str):
        self.name = name
        self.label = label
        self.passed: bool = False
        self.warning: bool = False
        self.detail: str = ""

    def ok(self, detail: str = "") -> CheckResult:
        self.passed = True
        self.detail = detail
        return self

    def warn(self, detail: str = "") -> CheckResult:
        self.passed = True
        self.warning = True
        self.detail = detail
        return self

    def fail(self, detail: str = "") -> CheckResult:
        self.passed = False
        self.detail = detail
        return self

    @property
    def icon(self) -> str:
        if self.warning:
            return "⚠️"
        return "✅" if self.passed else "❌"

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "label": self.label,
                "passed": self.passed, "warning": self.warning, "detail": self.detail}


class SelfCheckReport:
    """"""

    def __init__(self):
        self.timestamp: str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.results: list[CheckResult] = []
        self.errors: list[str] = []

    def add(self, result: CheckResult) -> None:
        self.results.append(result)

    def add_error(self, msg: str) -> None:
        self.errors.append(msg)

    @property
    def passed_count(self) -> int:
        return sum(1 for r in self.results if r.passed)

    @property
    def failed_count(self) -> int:
        return sum(1 for r in self.results if not r.passed)

    @property
    def is_all_pass(self) -> bool:
        return self.failed_count == 0 and not self.errors

    def format_text(self) -> str:
        lines = [
            "━━━ AstraMind ━━━━━━━━━━━━━━━━━━━━━━━━━━",
            f"time: {self.timestamp}",
        ]
        if self.errors:
            lines.append(f"row: {len(self.errors)} ")
        else:
            total = len(self.results)
            passed = self.passed_count
            icon = "✅" if self.is_all_pass else "⚠️"
            lines.append(f"Result: {icon} allow {passed}/{total}")
        lines.append("")
        for r in self.results:
            lines.append(f"{r.icon} {r.label:<12} {r.detail}")
        if self.errors:
            lines.append("")
            for e in self.errors:
                lines.append(f"  ⚠️  {e}")
        lines.append("")
        lines.append("━━━  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "passed": self.passed_count,
            "failed": self.failed_count,
            "is_all_pass": self.is_all_pass,
            "results": [r.to_dict() for r in self.results],
            "errors": self.errors,
        }


class SelfCheckRunner:
    """self-check engine — Executecheckitemsgenerate"""

    def __init__(
        self,
        tool_registry: ToolRegistry,
        project_root: Path,
        config: dict[str, Any] | None = None,
    ):
        self.tools = tool_registry
        self.project_root = project_root
        self.config = config or {}

    def _configured_mcp_servers(self) -> set[str]:
        servers = self.config.get("mcp_servers") or {}
        return {str(k) for k in servers.keys()}

    def _optional_mcp_servers(self) -> set[str]:
        sc = self.config.get("selfcheck") or {}
        raw = sc.get("optional_mcp_servers")
        if raw is None:
            return set(DEFAULT_OPTIONAL_MCP_SERVERS)
        return {str(x) for x in raw}

    def _required_mcp_servers(self) -> set[str]:
        configured = self._configured_mcp_servers()
        return configured - self._optional_mcp_servers()

    def run(self) -> SelfCheckReport:
        report = SelfCheckReport()
        for method in [
            self._check_tools,
            self._check_mcp,
            self._check_database,
            self._check_vector_store,
            self._check_ollama,
            self._check_filesystem,
            self._check_config,
        ]:
            try:
                result = method()
                report.add(result)
            except Exception as e:
                name = method.__name__.removeprefix("_check_")
                report.add(CheckResult(name, name).fail(str(e)[:200]))
                logger.warning("SelfCheck {} failed: {}", name, e)
        self._save_report(report)
        return report

    # ── ① Toolsreachability ──────────────────────────────

    def _check_tools(self) -> CheckResult:
        r = CheckResult("tools", "Toolsreachability")
        all_names = self.tools.tool_names
        total = len(all_names)
        missing: list[str] = []
        optional_srv = self._optional_mcp_servers()
        configured = self._configured_mcp_servers()
        # checkkeyprefixgroup(configurationor MCP)
        for prefix, label in CRITICAL_TOOL_PREFIXES.items():
            srv = MCP_SERVER_NAMES.get(prefix)
            if srv and srv not in configured:
                continue
            if srv and srv in optional_srv:
                continue
            found = any(n.startswith(prefix) for n in all_names)
            if not found:
                missing.append(label)
        # check DIRECT_TOOLS
        for name in ("create_document", "create_table", "read_document",
                     "query_knowledge", "analyze_data", "web_search"):
            if not self.tools.has(name):
                missing.append(name)
        if missing:
            return r.fail(f" {len(missing)} keyTools: {', '.join(missing)}")
        return r.ok(f"✓ {total}/{total} Tools")

    # ── ② MCP service ───────────────────────────

    def _check_mcp(self) -> CheckResult:
        r = CheckResult("mcp", "MCPservice")
        all_names = self.tools.tool_names
        found_servers: set[str] = set()
        for prefix, srv in MCP_SERVER_NAMES.items():
            if any(n.startswith(prefix) for n in all_names):
                found_servers.add(srv)
        configured = self._configured_mcp_servers()
        if not configured:
            return r.warn("configuration mcp_servers")
        required = self._required_mcp_servers()
        optional = self._optional_mcp_servers() & configured
        missing_required = required - found_servers
        missing_optional = optional - found_servers
        if missing_required:
            return r.fail(f" MCP connection: {', '.join(sorted(missing_required))}")
        if missing_optional:
            return r.warn(
                f" MCP connection {len(missing_optional)} : {', '.join(sorted(missing_optional))}"
                "(affectedFolder, Documentetc.Basicoperation)"
            )
        online = len(found_servers & configured)
        return r.ok(f"✓ {online}/{len(configured)} configuration MCP in")

    # ── ③ Database ──────────────────────────────────

    def _check_database(self) -> CheckResult:
        r = CheckResult("database", "Database")
        try:
            from core.database.db import get_db
            db = get_db()
            convs = db.list_conversations(limit=1)
            return r.ok(f"✓ astramind.db normal({len(convs)} itemsChat)")
        except ImportError as e:
            return r.fail(f"module import failed: {e}")

    # ── ④ vector store ────────────────────────────────

    def _check_vector_store(self) -> CheckResult:
        r = CheckResult("vector_store", "vector store")
        try:
            from core.rag.vector_store import get_vector_store
            vs = get_vector_store()
            count = vs.count()
            return r.ok(f"✓ ChromaDB normal({count} documents)")
        except ImportError as e:
            return r.fail(f"module import failed: {e}")
        except Exception as e:
            return r.fail(str(e)[:200])

    # ── ⑤ embedding modelservice ─────────────────────────

    def _check_ollama(self) -> CheckResult:
        r = CheckResult("embedding", "embedding model")
        models_cfg = self.config.get("models", {})
        default_provider = models_cfg.get("default", "deepseek")
        # embedding model Ollama (nomic-embed-text)
        ollama_cfg = models_cfg.get("ollama", {})
        base_url = ollama_cfg.get("base_url", "http://localhost:11434")
        try:
            import requests
            resp = requests.get(f"{base_url}/api/tags", timeout=5)
            if resp.status_code == 200:
                model = self.config.get("knowledge", {}).get("embedding_model", "nomic-embed-text")
                return r.ok(f"✓ Ollama ({model}) @ {base_url}")
            return r.warn(f"Ollama {base_url} (affected, Chataffected)")
        except Exception as e:
            #  Ollama scenario(API)
            if default_provider != "ollama":
                return r.ok(f"✓ UseAPI({default_provider}), Ollama")
            return r.warn(f"Ollama {base_url} Connection failed: {str(e)[:80]}")

    # ── ⑥ Filesystem ────────────────────────────────

    def _check_filesystem(self) -> CheckResult:
        r = CheckResult("filesystem", "Filesystem")
        data_dir = self.project_root / "data"
        issues: list[str] = []
        if not data_dir.exists():
            issues.append("data/ directory does not exist")
        elif not os.access(str(data_dir), os.R_OK):
            issues.append("data/ ")
        elif not os.access(str(data_dir), os.W_OK):
            issues.append("data/ ")
        if issues:
            return r.fail("; ".join(issues))
        return r.ok(f"✓ {data_dir.name}/ normal")

    # ── ⑦ configuration completeness ──────────────────────────────

    def _check_config(self) -> CheckResult:
        r = CheckResult("config", "configuration completeness")
        warnings: list[str] = []
        if not self.config:
            return r.fail("configurationempty")
        # modelconfigurationcheck
        models = self.config.get("models", {})
        default_provider = models.get("default", "")
        if not default_provider:
            warnings.append("is not setdefault model( models.default )")
        elif default_provider not in models:
            warnings.append(f"default model '{default_provider}' configurationdoes not exist")
        else:
            provider_cfg = models.get(default_provider, {})
            if not provider_cfg.get("model"):
                warnings.append(f"{default_provider} modelname")
        # MCP service
        mcp_servers = self.config.get("mcp_servers", {})
        if not mcp_servers:
            warnings.append("configurationMCPservice")
        # Toolsconfiguration
        if not self.config.get("tools"):
            warnings.append("configurationTools")
        # Agent rowconfiguration
        agent_cfg = self.config.get("agent", {})
        if not agent_cfg.get("max_tool_rounds"):
            warnings.append("configuration max_tool_rounds")
        if warnings:
            return r.fail("⚠️ " + "; ".join(warnings))
        return r.ok(f"✓ default model={default_provider}({provider_cfg.get('model','')}), {len(mcp_servers)}MCP")

    # ──  ────────────────────────────────

    def _save_report(self, report: SelfCheckReport) -> None:
        try:
            self_dir = self.project_root / "data" / "selfcheck"
            self_dir.mkdir(parents=True, exist_ok=True)
            # latest.json
            (self_dir / "latest.json").write_text(
                json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            # history/ time
            hist_dir = self_dir / "history"
            hist_dir.mkdir(exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            (hist_dir / f"{ts}.json").write_text(
                json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception as e:
            logger.warning("Save selfcheck report failed: {}", e)
