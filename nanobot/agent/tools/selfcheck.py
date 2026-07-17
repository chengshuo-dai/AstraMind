"""SelfCheckTool — Tools"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from nanobot.agent.tools.base import Tool
from nanobot.selfcheck.runner import SelfCheckRunner

if TYPE_CHECKING:
    from nanobot.agent.tools.registry import ToolRegistry


class SelfCheckTool(Tool):
    """rowpage: Toolsreachability, MCPservice, Database, vector store, Ollama, Filesystem, configuration"""

    def __init__(
        self,
        tool_registry: ToolRegistry,
        project_root: Path,
        config: dict[str, Any] | None = None,
    ):
        self._registry = tool_registry
        self._project_root = project_root
        self._config = config or {}

    @property
    def name(self) -> str:
        return "selfcheck_run"

    @property
    def description(self) -> str:
        return (
            "rowpage, checkkeygroupyesnonormal.\n"
            "checkitems: Toolsreachability, MCPservice, Database(astramind.db), "
            "vector store(ChromaDB), Ollamaservice, Filesystem(data/), configuration completeness.\n"
            "User, orTools, callTools.\n"
            "ResultSave data/selfcheck/latest.json."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "scope": {
                    "type": "string",
                    "enum": ["full", "tools", "mcp", "database"],
                    "description": "check: full(all), tools(Tools), mcp(MCP), database(Database)",
                },
            },
        }

    async def execute(self, scope: str = "full", **kwargs: Any) -> str:
        runner = SelfCheckRunner(self._registry, self._project_root, self._config)
        report = runner.run()
        return report.format_text()
