"""AstraMind FastAPI × nanobot AgentRunner adapter"""

from __future__ import annotations

import asyncio
import json
import os
import re
import yaml
from pathlib import Path
from typing import Any, AsyncGenerator

from loguru import logger

from nanobot.agent.hook import AgentHook, AgentHookContext, CompositeHook
from nanobot.agent.runner import AgentRunner, AgentRunSpec
from nanobot.providers.base import LLMProvider, GenerationSettings, ToolCallRequest, LLMResponse
from nanobot.providers.openai_compat_provider import OpenAICompatProvider
from nanobot.session.manager import SessionManager
from nanobot.agent.tools.base import Tool
from nanobot.agent.tools.registry import ToolRegistry
from nanobot.agent.tools.shell import ExecTool
from nanobot.agent.tools.web import WebSearchTool, WebFetchTool
from nanobot.agent.tools.filesystem import ReadFileTool
from nanobot.agent.tools.search import GlobTool, GrepTool
from nanobot.agent.tools.selfcheck import SelfCheckTool
from nanobot.selfcheck.runner import SelfCheckRunner
from nanobot.utils.helpers import estimate_prompt_tokens_chain
from core.skills import get_registry


def _ensure_usage(
    usage: dict[str, int] | None,
    provider: LLMProvider,
    model: str,
    messages: list[dict],
    tools: list | None,
    reply: str,
    *,
    reasoning_content: str | None = None,
    tool_calls_json: str | None = None,
) -> dict[str, int]:
    """such as provider Return usage,  estimate_prompt_tokens_chain """
    if usage and usage.get("prompt_tokens") and usage.get("completion_tokens"):
        out = dict(usage)
        out["source"] = "api"
        return out
    cached = int((usage or {}).get("cached_tokens", 0) or 0)
    pt, _ = estimate_prompt_tokens_chain(provider, model, messages, tools)
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        # CountContains: replytext + Content + Tool callJSON
        text_to_count = (reply or "")
        if reasoning_content:
            text_to_count += "\n" + reasoning_content
        if tool_calls_json:
            text_to_count += "\n" + tool_calls_json
        ct = len(enc.encode(text_to_count))
    except Exception:
        ct = len(reply or "") // 4
    result = {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": pt + ct, "source": "estimated"}
    if cached:
        result["cached_tokens"] = cached
    return result

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_SYSTEM_PROMPT_CACHE: str | None = None


def load_system_prompt() -> str:
    """Load prompts/system.md."""
    global _SYSTEM_PROMPT_CACHE
    if _SYSTEM_PROMPT_CACHE is not None:
        return _SYSTEM_PROMPT_CACHE
    prompt_path = _PROJECT_ROOT / "prompts" / "system.md"
    try:
        _SYSTEM_PROMPT_CACHE = prompt_path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        _SYSTEM_PROMPT_CACHE = "You are AstraMind, an AI assistant."
    return _SYSTEM_PROMPT_CACHE


def load_config() -> dict:
    from core.security.secrets import load_app_config
    return load_app_config(_PROJECT_ROOT / "config.yaml")


def _make_provider(config: dict) -> tuple[LLMProvider, str, int]:
    """From config.yaml Readmodelconfiguration, Source"""
    models_cfg = config.get("models", {})
    default = models_cfg.get("default", "ollama")
    provider_cfg = models_cfg.get(default, {})

    base_url = (provider_cfg.get("base_url") or "").rstrip("/")
    api_key = provider_cfg.get("api_key", "")
    model = provider_cfg.get("model", "")

    # ParseEnvironment variablecitation ${VAR_NAME}
    if isinstance(api_key, str) and api_key.startswith("${") and api_key.endswith("}"):
        api_key = os.environ.get(api_key[2:-1], "")

    if default in ("deepseek", "openai") and not (api_key or "").strip():
        env_name = "DEEPSEEK_API_KEY" if default == "deepseek" else "OPENAI_API_KEY"
        logger.error(
            "configuration {} API Key: in .env Settings {}, orinSettingspageSave API Key ",
            default, env_name,
        )

    if not model:
        model = "gpt-4o-mini" if default == "openai" else "qwen2.5:7b"

    logger.info("Using provider: {} | {} model={}", default, base_url, model)
    p = OpenAICompatProvider(api_key=api_key or None, api_base=base_url, default_model=model)
    p.generation = GenerationSettings(temperature=0.7, max_tokens=8192)
    return p, model, 65536


# ── Tool call: modelReturntool_calls, textJSONextract ──

def _parse_json_calls(text: str) -> list[dict]:
    """textinextract JSON Tool call"""
    for match in re.finditer(r'\{\s*"name"\s*:\s*"(\w+)"\s*,\s*"arguments"\s*:\s*(\{.*?\}|".*?")\s*\}', text, re.DOTALL):
        try:
            obj = json.loads(match.group(0))
            if isinstance(obj, dict) and "name" in obj and "arguments" in obj:
                args = obj["arguments"]
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {"value": args}
                if isinstance(args, dict):
                    yield {"name": obj["name"], "arguments": args}
        except json.JSONDecodeError:
            continue


class TranslatorProvider(LLMProvider):
    """Provider : deepseek-r1 support tools,  tools parameter, text JSON ParseTool call"""

    def __init__(self, inner: LLMProvider):
        self._inner = inner
        self.generation = inner.generation

    def get_default_model(self) -> str:
        return self._inner.get_default_model()

    async def chat(self, messages=None, tools=None, model=None, **kwargs):
        # deepseek support function calling, normal
        resp = await self._inner.chat(messages=messages, tools=tools, model=model, **kwargs)
        # : such as tool_calls, text JSON Parse
        if not resp.has_tool_calls and resp.content:
            parsed = list(_parse_json_calls(resp.content))
            if parsed:
                resp.tool_calls = [ToolCallRequest(id=f"t{i}", name=p["name"], arguments=p["arguments"])
                                   for i, p in enumerate(parsed)]
                logger.info("Translator: textextract {} call: {}", len(parsed), [p["name"] for p in parsed])
        return resp

    async def chat_stream(self, messages=None, tools=None, model=None, **kwargs):
        """Output, deepseek JSON fallback,  reasoning_content"""
        on_delta = kwargs.pop("on_content_delta", None)
        model_id = model or self._inner.get_default_model()
        temperature = kwargs.get("temperature", 0.7)
        max_tokens = kwargs.get("max_tokens", 8192)

        #  reasoning_content(deepseek )
        for msg in (messages or []):
            if msg.get("role") == "assistant" and "reasoning_content" not in msg:
                msg["reasoning_content"] = ""

        content_buf = ""
        reasoning_buf = ""
        tool_calls: list[ToolCallRequest] = []
        finish_reason = "stop"
        usage = {}

        try:
            stream = await self._inner._client.chat.completions.create(
                model=model_id,
                messages=messages,
                tools=tools or [],
                stream=True,
                stream_options={"include_usage": True},
                temperature=temperature,
                max_tokens=max_tokens,
            )
            async for chunk in stream:
                if not chunk.choices:
                    if hasattr(chunk, "usage") and chunk.usage:
                        extracted = OpenAICompatProvider._extract_usage(chunk.usage)
                        if extracted:
                            usage = extracted
                    continue
                delta = chunk.choices[0].delta
                fr = chunk.choices[0].finish_reason
                if fr:
                    finish_reason = fr

                # deepseek :  chunk Save
                rc = getattr(delta, "reasoning_content", None)
                if rc:
                    reasoning_buf += rc
                    if on_delta:
                        await on_delta(rc)

                # Content
                text = getattr(delta, "content", None)
                if text:
                    content_buf += text
                    if on_delta:
                        await on_delta(text)

                # Tool call: parametercharacters, Parse JSON
                tc_delta = getattr(delta, "tool_calls", None)
                if tc_delta:
                    for tc in tc_delta:
                        idx = getattr(tc, "index", 0)
                        if not hasattr(self, "_tc_raw"):
                            self._tc_raw = {}
                        if idx not in self._tc_raw:
                            self._tc_raw[idx] = {"name": "", "raw": ""}
                        if tc.function:
                            if tc.function.name:
                                self._tc_raw[idx]["name"] = tc.function.name
                            if tc.function.arguments:
                                self._tc_raw[idx]["raw"] += tc.function.arguments

            # completed, ParseTool callparameter
            tc_raw = getattr(self, "_tc_raw", {})
            for idx in sorted(tc_raw.keys()):
                b = tc_raw[idx]
                name = b.get("name", "")
                raw = b.get("raw", "")
                args = {}
                if raw:
                    try:
                        args = json.loads(raw)
                    except json.JSONDecodeError:
                        try:
                            import json_repair
                            args = json_repair.loads(raw)
                        except Exception:
                            args = {"raw": raw}
                if isinstance(args, dict) and name:
                    tool_calls.append(ToolCallRequest(id=f"call_{idx}", name=name, arguments=args))
            self._tc_raw = {}
        except Exception as e:
            logger.error("Stream error: {}", e)
            return LLMResponse(content=f"Stream error: {e}", finish_reason="error")

        # : textJSONParseTool call
        if not tool_calls and content_buf:
            parsed = list(_parse_json_calls(content_buf))
            if parsed:
                tool_calls = [ToolCallRequest(id=f"t{i}", name=p["name"], arguments=p["arguments"])
                             for i, p in enumerate(parsed)]

        return LLMResponse(
            content=content_buf or None,
            tool_calls=tool_calls,
            finish_reason=finish_reason,
            usage=usage,
            reasoning_content=reasoning_buf or None,
        )


# ── SSE Hook ──

class SSEHook(AgentHook):
    def __init__(self, q: asyncio.Queue):
        super().__init__(); self.q = q
        self.thinking_content = ""  #  token
    def wants_streaming(self) -> bool: return True

    def emit(self, phase: str, **data) -> None:
        """Send SSE firstcolumn(, )"""
        try:
            self.q.put_nowait(json.dumps({"phase": phase, **data}, ensure_ascii=False))
        except Exception:
            pass

    async def before_iteration(self, ctx: AgentHookContext) -> None:
        await self.q.put(json.dumps({"phase": "thinking", "round": ctx.iteration + 1}, ensure_ascii=False))

    async def on_stream(self, ctx: AgentHookContext, delta: str) -> None:
        if delta:
            self.thinking_content += delta
            await self.q.put(json.dumps({"phase": "think_token", "token": delta}, ensure_ascii=False))

    async def before_execute_tools(self, ctx: AgentHookContext) -> None:
        tools = [tc.name for tc in ctx.tool_calls]
        # tryparameterinextractActualTool name(__tool__ Target)
        actual_names = []
        for tc in ctx.tool_calls:
            args = tc.arguments or {}
            actual = args.get("tool", tc.name)
            actual_names.append(actual)
        counts = {}
        for t in actual_names:
            counts[t] = counts.get(t, 0) + 1
        summary = ", ".join(f"{t}×{c}" if c > 1 else t for t, c in counts.items())
        msg = f"\n🔧 Calling tool: {summary}\n"
        await self.q.put(json.dumps({"phase": "think_token", "token": msg}, ensure_ascii=False))

    async def after_iteration(self, ctx: AgentHookContext) -> None:
        # displayToolsResult
        actual_names = []
        for tc in ctx.tool_calls:
            args = tc.arguments or {}
            actual = args.get("tool", tc.name)
            actual_names.append(actual)
        lines = []
        for i, r in enumerate(ctx.tool_results or []):
            raw = str(r) if r is not None else ""
            n = actual_names[i] if i < len(actual_names) else "?"
            short = raw[:200]
            lines.append(f"  [{n}] {short}")
        if lines:
            msg = "\n".join(lines) + "\n"
            await self.q.put(json.dumps({"phase": "think_token", "token": msg}, ensure_ascii=False))


class RolePermissionHook(AgentHook):
    """Sign inroleWritecategoryTools(Read-onlyQuery/File)."""

    @staticmethod
    def _tool_name(tc) -> str:
        if tc.name == "__tool__":
            args = tc.arguments or {}
            return str(args.get("tool", "") or "")
        return tc.name or ""

    async def before_execute_tools(self, ctx: AgentHookContext) -> None:
        from core.security.permissions import resolve_current_user, tool_allowed_for_user

        user = resolve_current_user()
        if not user or user.is_admin:
            return
        kept = []
        blocked: list[str] = []
        for tc in ctx.tool_calls:
            name = self._tool_name(tc)
            if tool_allowed_for_user(name, user):
                kept.append(tc)
            else:
                blocked.append(name or tc.name)
        if blocked:
            ctx.tool_calls = kept
            msg = (
                f"'{user.display_name or user.username}'Read-onlypermission, "
                f"WritecategoryTools: {', '.join(blocked)}."
                "Read, , analysiscategory, orAdministratorprocessFile."
            )
            pos = 1 if (ctx.messages and ctx.messages[0].get("role") == "system") else 0
            ctx.messages.insert(pos, {"role": "system", "content": f"[permission]\n\n{msg}"})


class ComplianceHook(AgentHook):
    """auto executeandverification — inToolsExecutefirst.

    (2026-05):
    - _selfcheck_done allow(A1)
    - allow SSE User(A2)
    -  N  + ToolsError(A3)
    - Toolscheckprefix(A4)
    """

    COMPLEX_TOOLS = frozenset({"run_code", "db_execute_query", "create_document", "create_table"})
    # Read-only/QuerycategoryTools,  list_allowed_directories etc.
    SAFE_TOOLS = frozenset({
        "list_allowed_directories",
        "browse_files",
        "search_files",
        "read_document",
        "read_file",
        "create_folder",
        "delete_file",
        "mcp_filesystem_list_allowed_directories",
        "mcp_filesystem_list_directory",
        "mcp_filesystem_get_file_info",
        "mcp_filesystem_read_text_file",
        "mcp_filesystem_read_file",
        "mcp_filesystem_read_media_file",
        "mcp_filesystem_read_multiple_files",
        "mcp_filesystem_create_directory",
        "mcp_filesystem_write_file",
        "mcp_filesystem_edit_file",
        "mcp_filesystem_move_file",
    })
    # A4: Data analysis/category MCP ; filesystem global sandbox, etc.
    COMPLEX_PREFIXES = frozenset({
        "mcp_quack_", "mcp_engineer-your-data_",
        "mcp_excel_", "mcp_doc-tools_",
        "mcp_charts_", "mcp_memdb_", "mcp_image-gen_",
    })
    REPORT_TOOLS = frozenset({"create_document", "create_table", "create_presentation"})
    # A3:  N Tools()
    RECHECK_INTERVAL = 3

    # verificationTool name(allowverificationTools)
    VERIFY_TOOLS = frozenset({"verify_output", "selfcheck_run", "__tool__"})

    def __init__(self, tool_registry: ToolRegistry, project_root: Path, config: dict,
                 sse_hook: SSEHook | None = None):
        super().__init__()
        self._runner = SelfCheckRunner(tool_registry, project_root, config)
        self._selfcheck_done = False
        self._selfcheck_round_count = 0  # A3: Tool callCount
        self._verification_reminded = False
        self._verification_pending = False  # strict validation: etc.Validation passed
        self._sse = sse_hook  # A2: SSE 

    @staticmethod
    def _resolve_names(tool_calls: list) -> list[str]:
        names = []
        for tc in tool_calls:
            if tc.name == "__tool__":
                args = tc.arguments or {}
                names.append(args.get("tool", ""))
            else:
                names.append(tc.name)
        return names

    def _has_complex(self, names: list[str]) -> bool:
        for n in names:
            if n in self.SAFE_TOOLS:
                continue
            if n in self.COMPLEX_TOOLS:
                return True
            for p in self.COMPLEX_PREFIXES:
                if n.startswith(p):
                    return True
        return False

    def _has_report(self, names: list[str]) -> bool:
        return any(n in self.REPORT_TOOLS for n in names)

    def _only_safe_tools(self, names: list[str]) -> bool:
        if not names:
            return False
        for n in names:
            if n in self.SAFE_TOOLS:
                continue
            if n in self.COMPLEX_TOOLS:
                return False
            for p in self.COMPLEX_PREFIXES:
                if n.startswith(p):
                    return False
        return True

    # A3: yesno
    def _should_recheck(self) -> bool:
        """allow,  RECHECK_INTERVAL Tool call."""
        if not self._selfcheck_done:
            return False
        self._selfcheck_round_count += 1
        return self._selfcheck_round_count >= self.RECHECK_INTERVAL

    async def after_iteration(self, ctx: AgentHookContext) -> None:
        """A3: checkToolsExecuteError, first."""
        if not ctx.tool_results:
            return
        for r in ctx.tool_results:
            s = str(r or "")[:20]
            if any(kw in s for kw in ("Error", "Error", "failed", "timeout", "deny")):
                # ToolsError → the next before_execute_tools hook will trigger recheck
                self._selfcheck_round_count = self.RECHECK_INTERVAL
                break

    async def before_finalize(self, ctx: AgentHookContext) -> None:
        """modelOutput: such asverification, ToolsExecute."""
        if self._verification_pending:
            #  verify_output call tool_calls, modelExecuteverification
            inject_msg = ("[strict validation]firstcompleted verify_output verification.\n"
                          "call verify_output verificationOutputFileanswer.")
            self._inject(ctx.messages, "FORCED VERIFICATION", inject_msg)
            # emptyContent, model
            ctx.final_content = None
            ctx.stop_reason = None
            ctx.streamed_content = False
            if self._sse:
                self._sse.emit("selfcheck_result", passed=False,
                               summary="strict validation: verificationOutput")

    async def after_iteration(self, ctx: AgentHookContext) -> None:
        """A3: checkToolsExecuteError, first."""
        if not ctx.tool_results:
            return
        for r in ctx.tool_results:
            s = str(r or "")[:20]
            if any(kw in s for kw in ("Error", "Error", "failed", "timeout", "deny")):
                # ToolsError → the next before_execute_tools hook will trigger recheck
                self._selfcheck_round_count = self.RECHECK_INTERVAL
                break

        # ToolsfailedCount, 
        has_failure = False
        if ctx.tool_results:
            fails = sum(1 for r in ctx.tool_results if any(kw in str(r or "")[:20]
                        for kw in ("Error", "Error", "failed", "timeout", "deny", "McpError", "FAIL")))
            if fails >= 2:  # >=2Toolsfailed → 
                self._selfcheck_round_count = self.RECHECK_INTERVAL

        # check verify_output Result, strict validationStatus
        if self._verification_pending:
            for r in ctx.tool_results:
                rs = str(r or "")[:10]
                if rs.startswith("PASS"):
                    self._verification_pending = False
                    if self._sse:
                        self._sse.emit("selfcheck_result", passed=True,
                                       summary="Validation passed")
                elif rs.startswith("FAIL"):
                    # verificationfailed,  pending, verification
                    if self._sse:
                        self._sse.emit("selfcheck_result", passed=False,
                                       summary="verificationfailed, ")

    async def before_execute_tools(self, ctx: AgentHookContext) -> None:
        names = self._resolve_names(ctx.tool_calls)
        is_complex = self._has_complex(names)

        # A3: checkyesno( done check)
        if self._selfcheck_done and is_complex:
            if self._should_recheck():
                self._selfcheck_done = False
                self._selfcheck_round_count = 0

        need_selfcheck = is_complex and not self._selfcheck_done
        need_verify = self._has_report(names)
        if not need_selfcheck and not need_verify:
            # strict validation: verification, verificationToolsallow
            if self._verification_pending:
                if not any(n in self.VERIFY_TOOLS or n.startswith("verify_") for n in names):
                    ctx.tool_calls.clear()
                    self._inject(ctx.messages, "⚠️ strict validation",
                                 "call verify_output verificationgenerate.\n"
                                 "Validation passedrun.")
                    if self._sse:
                        self._sse.emit("selfcheck_result", passed=False,
                                       summary="strict validation: call verify_output")
            return

        # A2:  — Send SSE 
        if need_selfcheck and self._sse:
            self._sse.emit("selfcheck_start")

        if need_selfcheck:
            # A1:  _selfcheck_done = True Success
            try:
                loop = asyncio.get_event_loop()
                report = await loop.run_in_executor(None, self._runner.run)
                if report.is_all_pass:
                    self._selfcheck_done = True
                    self._selfcheck_round_count = 0
                    label, content = "SELF-CHECK PASSED", report.format_text()
                    if self._sse:
                        self._sse.emit("selfcheck_result", passed=True,
                                       summary=f"allow {report.passed_count}/{len(report.results)} items")
                else:
                    failed = [r.label for r in report.results if not r.passed]
                    if self._only_safe_tools(names):
                        label = "SELF-CHECK WARNING"
                        content = (
                            report.format_text()
                            + f"\n\nallow: {', '.join(failed)}."
                            "firstFile/categoryoperation, rowExecute( MCP)."
                        )
                        self._selfcheck_done = True
                        if self._sse:
                            self._sse.emit(
                                "selfcheck_result",
                                passed=True,
                                summary=f"Warningrow {report.passed_count}/{len(report.results)}",
                            )
                    else:
                        ctx.tool_calls.clear()
                        label = "SELF-CHECK FAILED — Tools"
                        content = (report.format_text() +
                                   f"\n\ncheckitemsallow: {', '.join(failed)}."
                                   "ToolsExecute.User, etc..")
                        if self._sse:
                            self._sse.emit(
                                "selfcheck_result",
                                passed=False,
                                summary=f"failed {report.failed_count}/{len(report.results)} items",
                            )
            except Exception as e:
                # A1:  _selfcheck_done = False, 
                self._selfcheck_done = False
                msg = f"Execute: {e}"
                self._inject(ctx.messages, "SELF-CHECK ERROR", msg)
                if self._sse:
                    self._sse.emit("selfcheck_result", passed=False, summary=msg)
                return

            self._inject(ctx.messages, label, content)

        if need_verify:
            self._verification_reminded = True
            self._verification_pending = True  # startstrict validation
            self._inject(ctx.messages, "⚠️ strict validation",
                         "ordata, inmust call verify_output runverification.\n"
                         "verificationContent: Fileyesnoin, row count, keyFieldsEmpty value, Totalmatched.\n"
                         "verify_output Return PASS .\n"
                         "inverificationcompletedfirst, OtherTool call.")

    @staticmethod
    def _inject(messages: list, label: str, content: str) -> None:
        pos = 1 if (messages and messages[0].get("role") == "system") else 0
        messages.insert(pos, {"role": "system", "content": f"[{label}]\n\n{content}"})


# ── Tools ──

class _LazyTool(Tool):
    """Tools: LLM allowcallTools,  token"""

    def __init__(self, full_registry: ToolRegistry):
        self._registry = full_registry
        self._all_names = list(full_registry._tools.keys())
        super().__init__()

    @property
    def name(self) -> str:
        return "__tool__"

    @property
    def description(self) -> str:
        return "ToolsExecute.allow tool Tools, arguments (JSONcharacters).\ncallTools( __tool__):\n- : selfcheck_run(page, firstExecute)\n- Document/Table: create_document(Word), create_table(Excel), read_document(Read)\n- Knowledge Base/analysis: query_knowledge(), analyze_data(analysis), web_search()\n- Database: db_connect(connection), db_execute_query(Query)\n\nallow __tool__ callTools:\n: create_presentation(create presentation)\nFile: delete_file(Delete file), organize_files(File), browse_archive(browseArchive)\nData processing: format_data(Format), clean_data(), convert_data()\nDuckDBData analysis(all15):\n  - data: mcp_quack_load_csv(CSV), mcp_quack_load_multiple_csvs(CSV), mcp_quack_load_excel(Excel), mcp_quack_load_multiple_excels(Excel)\n  - : mcp_quack_list_tables(columnTable), mcp_quack_describe_table(Table), mcp_quack_analyze_csv(columnStats), mcp_quack_discover_csv_files(CSVFile), mcp_quack_discover_excel_files(ExcelFile)\n  - Query: mcp_quack_query_csv(SQLQuery,supportJOIN/GROUP BY/WHERE)\n  - analysis: mcp_quack_detect_anomalies(Anomaly detection:/Empty value/), mcp_quack_optimize_expenses()\n  - : mcp_quack_export_csv(Table→CSVFile), mcp_quack_export_json(SQL→JSONFile)\n  - Database: mcp_quack_attach_database(DuckDBFile,Query)\ndata: mcp_engineer-your-data_validate_schema(verificationTable), mcp_engineer-your-data_check_nulls(Empty valuecheck), mcp_engineer-your-data_data_quality_report(data), mcp_engineer-your-data_detect_duplicates(check)\nData cleaning/: mcp_engineer-your-data_clean_data(), mcp_engineer-your-data_filter_data(), mcp_engineer-your-data_aggregate_data(), mcp_engineer-your-data_join_data(), mcp_engineer-your-data_pivot_data(), mcp_engineer-your-data_analyze_data_schema(Modeanalysis)\nChart: mcp_engineer-your-data_create_chart(generate chart), mcp_engineer-your-data_data_summary(dataSummary), mcp_engineer-your-data_export_visualization()\nOCR: ocr_image(ImageOCR), ocr_pdf(PDF OCR)\nEmail: parse_email(Parse email), batch_parse_emails(Parse)\nKnowledge Base: index_knowledge(), knowledge_stats(Stats)\nOther: run_code(Executecode), get_time(time), calculator()"

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "tool": {
                    "type": "string",
                    "enum": self._all_names,
                    "description": "ExecuteTool name, abovelistin",
                },
                "arguments": {
                    "type": "string",
                    "description": "Toolsparameter, yes JSON charactersFormat.for example {\"path\": \"D:\\\\data\\\\file.csv\"}., characters.",
                },
            },
            "required": ["tool", "arguments"],
        }

    async def execute(self, tool: str = "", arguments: str = "", **kwargs: Any) -> str:
        actual = tool or kwargs.get("tool", "")
        args = {}
        if arguments:
            try:
                args = json.loads(arguments)
            except (json.JSONDecodeError, TypeError):
                args = {"raw": arguments}
        if not isinstance(args, dict):
            args = {}
        if not actual:
            return "Error:  tool parameter"
        from core.security.permissions import resolve_current_user, tool_allowed_for_user

        user = resolve_current_user()
        if user and not tool_allowed_for_user(actual, user):
            return (
                f"Error: first({user.role})UseWritecategoryTools'{actual}'."
                "Read-onlyQueryRead; Membertotal; Administrator."
            )
        t = self._registry.get(actual)
        if not t:
            return f"Error: tool '{actual}' does not exist"
        logger.info("Lazy exec: {} args={}", actual, str(args)[:200])
        try:
            result = await self._registry.execute(actual, args)
            return str(result)[:4000]
        except Exception as e:
            return f"Error: {type(e).__name__}: {str(e)[:200]}"


# ── Adapter ──

class AstraMindAdapter:
    def __init__(self):
        self.config = load_config()
        self.project_root = _PROJECT_ROOT
        raw_provider, self.model, ctx_window = _make_provider(self.config)
        self.provider = TranslatorProvider(raw_provider)
        self.session_manager = SessionManager(self.project_root)

        # full toolsTable(Execute)
        self.tools = self._build_tools()
        # ToolsTable( LLM Chat, Tools)
        self.lazy_tools = self._build_lazy_tools()

        self.max_iterations = self.config.get("agent", {}).get("max_tool_rounds", 15)
        self.max_tool_result_chars = 8000
        self._mcp_stacks: dict[str, Any] = {}
        self._mcp_task: asyncio.Task | None = None
        try:
            self._mcp_task = asyncio.create_task(self._connect_mcp_servers())
        except Exception:
            pass
        logger.info("AstraMindAdapter ready: {} tools total, {} native + __tool__ dispatcher",
                    len(self.tools._tools), len(self.lazy_tools._tools) - 1)

        # Skills:  session_id Skillsnamelist
        self._active_skills: dict[str, list[str]] = {}
        # modelnotificationSkillsStatus(notification)
        self._skill_notified: dict[str, set[str]] = {}
        # Skills(session)
        self._default_skills: list[str] = self.config.get("agent", {}).get("default_skills", [])

        # ── Feishubridge(empty) ──
        self._feishu_bridge: Any = None

        # ── Cancel: session_id → asyncio.Event ──
        self._cancel_events: dict[str, asyncio.Event] = {}

    # ── Feishu ──

    async def start_feishu_bridge(self) -> None:
        """startFeishubridge(such as config.yaml in channels.feishu.enabled = true)"""
        try:
            from nanobot.feishu_bridge import FeishuBridge
            bridge = FeishuBridge(self)
            await bridge.start()
            self._feishu_bridge = bridge
        except ImportError:
            logger.warning("FeishuBridge available(orFile)")
        except Exception as e:
            logger.error("startFeishubridgefailed: {}", e)

    async def stop_feishu_bridge(self) -> None:
        """StopFeishubridge"""
        if self._feishu_bridge:
            await self._feishu_bridge.stop()
            self._feishu_bridge = None

    def _ensure_default_skills(self, sid: str):
        """sessionSkills, Skills"""
        if sid and sid not in self._active_skills:
            self._active_skills[sid] = list(self._default_skills)

    def _make_cost_callback(self, session_key: str):
        """, Tool call statsWriteDatabase.

        Return async callable,  runner.py  cost_callback API.
        """
        model = self.model
        async def _cb(tool_name="", status="", duration_ms=0,
                      prompt_tokens=0, completion_tokens=0, cached_tokens=0,
                      estimated_cost=0.0, model=model, session_key=session_key,
                      turn_id=""):
            try:
                from core.database.db import get_db, estimate_tool_cost
                db = get_db()
                cost = estimated_cost or estimate_tool_cost(
                    model, prompt_tokens, completion_tokens, cached_tokens,
                )
                db.log_tool_usage(
                    session_id=session_key,
                    turn_id=turn_id,
                    tool_name=tool_name,
                    status=status,
                    duration_ms=duration_ms,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    cached_tokens=cached_tokens,
                    estimated_cost=cost,
                    model=model,
                )
            except Exception as exc:
                logger.debug("Cost callback error: {}", exc)
        return _cb

    def _build_lazy_tools(self) -> ToolRegistry:
        """Table: highTools + __tool__ """
        # highTools( function calling, parameter,  JSON Error)
        DIRECT_TOOLS = [
            "selfcheck_run",     # (firstExecute)
            "verify_output",     # Outputverification
            "create_document",   # parameter, 
            "create_table",      # 
            "read_document",     # highRead
            "query_knowledge",   #  RAG 
            "analyze_data",      # Data analysis
            "db_connect",        # Databaseconnection
            "db_execute_query",  # DatabaseQuery
        ]
        t = ToolRegistry()
        # Tools:  function calling
        for name in DIRECT_TOOLS:
            tool = self.tools.get(name)
            if tool:
                t.register(tool)
        # web_search (Querycategory),  _build_tools in provider 
        ws_tool = self.tools.get("web_search")
        if ws_tool:
            t.register(ws_tool)
        else:
            ws_cfg = self.config.get("web_search", {})
            ws_provider = ws_cfg.get("provider", "duckduckgo")
            ws_api_key = ws_cfg.get("api_key", "") or os.environ.get("TAVILY_API_KEY", "")
            if ws_provider == "tavily" and ws_api_key:
                from nanobot.config.schema import WebSearchConfig
                t.register(WebSearchTool(config=WebSearchConfig(provider="tavily", api_key=ws_api_key)))
            else:
                t.register(WebSearchTool())
        # __tool__ : File/Document/Data processingetc.operation
        t.register(_LazyTool(self.tools))
        logger.info("Lazy tools: {} direct + __tool__ dispatcher", len(DIRECT_TOOLS) + 1)
        return t

    def _mcp_tool_prefix(self, server_name: str) -> str:
        return f"mcp_{server_name}_"

    async def _close_mcp_server(self, server_name: str) -> None:
        """Close MCP serviceTools."""
        stack = self._mcp_stacks.pop(server_name, None)
        if stack is not None:
            try:
                await stack.aclose()
            except Exception:
                pass
        prefix = self._mcp_tool_prefix(server_name)
        n = self.tools.unregister_prefix(prefix)
        if n:
            logger.info("MCP {}:  {} Tools", server_name, n)
        self._refresh_lazy_tool_names()

    def _refresh_lazy_tool_names(self) -> None:
        for tool in self.lazy_tools._tools.values():
            if hasattr(tool, "_all_names"):
                tool._all_names = list(self.tools._tools.keys())
                break

    @staticmethod
    def _mcp_server_config_from_dict(cfg: dict):
        from dataclasses import dataclass

        @dataclass
        class _MCPServerConfig:
            type: str | None = None
            command: str = ""
            args: list = None
            env: dict = None
            url: str = ""
            headers: dict = None
            tool_timeout: int = 30
            enabled_tools: list = None

            def __post_init__(self):
                if self.args is None:
                    self.args = []
                if self.env is None:
                    self.env = {}
                if self.headers is None:
                    self.headers = {}
                if self.enabled_tools is None:
                    self.enabled_tools = ["*"]

        return _MCPServerConfig(
            type=cfg.get("type"),
            command=cfg.get("command", ""),
            args=cfg.get("args", []),
            env=cfg.get("env", {}),
            url=cfg.get("url", ""),
            headers=cfg.get("headers", {}),
            tool_timeout=cfg.get("tool_timeout", 30),
            enabled_tools=cfg.get("enabled_tools", ["*"]),
        )

    async def reload_filesystem_mcp(self) -> list[str]:
        """ filesystem MCP(, all npx service)."""
        from core.mcp_paths import apply_filesystem_args_to_mcp_servers, dirs_for_display

        await self._close_mcp_server("filesystem")

        mcp_servers = apply_filesystem_args_to_mcp_servers(
            self.config.get("mcp_servers", {}),
            self.config,
            self.project_root,
        )
        fs_cfg = mcp_servers.get("filesystem")
        if not fs_cfg:
            return dirs_for_display(self.config, self.project_root)

        try:
            import mcp  # noqa: F401
        except ImportError:
            logger.warning("MCP package not installed, skipping filesystem reload")
            return dirs_for_display(self.config, self.project_root)

        from nanobot.agent.tools.mcp import connect_mcp_servers

        server = self._mcp_server_config_from_dict(fs_cfg)
        stacks = await connect_mcp_servers({"filesystem": server}, self.tools)
        self._mcp_stacks.update(stacks)
        self._refresh_lazy_tool_names()
        logger.info("MCP filesystem: ")
        return dirs_for_display(self.config, self.project_root)

    async def reload_mcp_servers(self, *, full: bool = False) -> list[str]:
        """ MCP. filesystem; full=True all()."""
        if not full:
            return await self.reload_filesystem_mcp()
        await self.close_mcp()
        await self._connect_mcp_servers()
        from core.mcp_paths import dirs_for_display
        return dirs_for_display(self.config, self.project_root)

    async def _prepare_session_for_chat(self, session_id: str) -> str | None:
        """auto compactsession; ReturnUserPrompt."""
        if not session_id:
            return None
        from core.context_compact import maybe_auto_compact_before_chat
        return await maybe_auto_compact_before_chat(
            self.session_manager, session_id, self.provider, self.config,
        )

    async def _connect_mcp_servers(self):
        """connectionconfiguration MCP serviceTools"""
        from core.mcp_paths import apply_filesystem_args_to_mcp_servers
        mcp_servers = apply_filesystem_args_to_mcp_servers(
            self.config.get("mcp_servers", {}),
            self.config,
            self.project_root,
        )
        if not mcp_servers:
            return
        # check mcp yesno
        try:
            import mcp  # noqa
        except ImportError:
            logger.warning("MCP package not installed, skipping MCP servers")
            return
        from nanobot.agent.tools.mcp import connect_mcp_servers
        try:
            servers = {
                name: self._mcp_server_config_from_dict(cfg)
                for name, cfg in mcp_servers.items()
            }
            if servers:
                self._mcp_stacks = await connect_mcp_servers(servers, self.tools)
                self._refresh_lazy_tool_names()
                # quack/excel Toolsallow __tool__ call,  function, 
                #  LLM countcount, model.
                for name in servers:
                    logger.info("MCP connected: {}", name)
        except Exception as e:
            logger.error("MCP connection error: {}", e)

    async def close_mcp(self):
        """Close MCP connection"""
        for name, stack in self._mcp_stacks.items():
            try:
                await stack.aclose()
            except Exception:
                pass
        self._mcp_stacks.clear()

    def get_mcp_servers_config(self) -> list[dict]:
        """firstconfiguration MCP servicelist"""
        return [
            {"name": k, **v}
            for k, v in self.config.get("mcp_servers", {}).items()
        ]

    def cancel_chat(self, session_id: str) -> bool:
        """CancelsessioninExecute Agent .

        Return True TableCancel.
        """
        ev = self._cancel_events.get(session_id)
        if ev is not None:
            ev.set()
            logger.info("Cancel event triggered for session: {}", session_id)
            return True
        logger.warning("No active session found for cancel: {}", session_id)
        return False

    def _filesystem_allowed_roots(self) -> list[Path]:
        from core.path_policy import get_allowed_roots
        return get_allowed_roots(self.config, self.project_root)

    def _build_tools(self) -> ToolRegistry:
        t = ToolRegistry()
        roots = self._filesystem_allowed_roots()
        root_strs = [str(p) for p in roots]
        t.register(ExecTool(
            working_dir=str(self.project_root),
            timeout=60,
            allowed_roots=root_strs,
        ))
        # From config.yaml Readconfiguration
        ws_cfg = self.config.get("web_search", {})
        ws_provider = ws_cfg.get("provider", "duckduckgo")
        ws_api_key = ws_cfg.get("api_key", "") or os.environ.get("TAVILY_API_KEY", "")
        if ws_provider == "tavily" and ws_api_key:
            from nanobot.config.schema import WebSearchConfig
            t.register(WebSearchTool(config=WebSearchConfig(provider="tavily", api_key=ws_api_key)))
            logger.info("Web search: Tavily (api_key configured)")
        else:
            t.register(WebSearchTool())
            if ws_provider == "tavily" and not ws_api_key:
                logger.warning("Web search: tavily configured but no api_key, falling back to duckduckgo")
        t.register(WebFetchTool())
        fs_kw = dict(workspace=self.project_root)
        if roots:
            fs_kw["allowed_dir"] = roots[0]
            if len(roots) > 1:
                fs_kw["extra_allowed_dirs"] = roots[1:]
        from nanobot.agent.tools.filesystem import (
            EditFileTool,
            ListDirTool,
            WriteFileTool,
        )
        t.register(ReadFileTool(**fs_kw))
        t.register(WriteFileTool(**fs_kw))
        t.register(EditFileTool(**fs_kw))
        t.register(ListDirTool(**fs_kw))
        t.register(GlobTool(**fs_kw))
        t.register(GrepTool(**fs_kw))
        t.register(SelfCheckTool(
            tool_registry=t,
            project_root=self.project_root,
            config=self.config,
        ))
        from nanobot.adapter_tools import register_astramind_tools
        register_astramind_tools(t, self.project_root)
        return t

    def _build_msgs(self, query: str, sid: str = "", files: list[str] | None = None):
        content = query
        if files:
            content += "\n\nUpload File:\n" + "\n".join(f"- {f}" for f in files)
        history = []
        try:
            from core.context_compact import get_context_settings, prune_history_messages
            s = self.session_manager.get_or_create(sid or "cli:default")
            history = s.get_history(max_messages=20, include_timestamps=False)
            opts = get_context_settings(self.config)
            history = prune_history_messages(history, opts["prune_tool_results"])
        except Exception:
            pass
        import datetime
        today = datetime.date.today().strftime("%Yyear%mmonth%d")
        sys_prompt = load_system_prompt() + f"\n\n## firstDate\nyes {today}.UseDatesearch keyword."
        roots = self._filesystem_allowed_roots()
        if roots:
            dirs_text = "\n".join(f"- {p}" for p in roots)
            sys_prompt += (
                "\n\n## File access scope(global sandbox)\n"
                "column; accessOtherPathdeny.\n"
                f"{dirs_text}\n"
                "QuerylistCalling tool `list_allowed_directories`(prefer MCP nameTools)."
                "columnUsePathor `knowledge`/`data` etc.Path,  `glob` Use `.`(Tableitems, )."
            )
        try:
            from core.security.permissions import resolve_current_user, role_permission_hint

            _u = resolve_current_user()
            _rh = role_permission_hint(_u)
            if _rh:
                sys_prompt += f"\n\n## firstpermission\n{_rh}\n"
        except Exception:
            pass
        msgs = [{"role": "system", "content": sys_prompt}]

        # sessionSkills
        self._ensure_default_skills(sid)

        # checkSkillsStatus, notificationmodel
        skill_names = self._active_skills.get(sid, [])
        skill_set = set(skill_names)
        prev_notified = self._skill_notified.get(sid, set())
        if skill_set != prev_notified:
            activated = skill_set - prev_notified
            deactivated = prev_notified - skill_set
            note_parts = []
            if activated:
                note_parts.append(f"UserSkills: '{'', ''.join(activated)}'")
            if deactivated:
                note_parts.append(f"UserUninstallSkills: '{'', ''.join(deactivated)}'")
            if note_parts:
                logger.info("[Skillsnotification] session={} : {}", sid, "; ".join(note_parts))
                msgs.append({
                    "role": "system",
                    "content": "; ".join(note_parts) + ".UserinChatinUseSkills."
                })
            self._skill_notified[sid] = set(skill_set)

        # firstsessionSkills
        if skill_names:
            registry = get_registry()
            for name in skill_names:
                skill = registry.get_skill(name)
                if skill and skill.instructions:
                    msgs.append({
                        "role": "system",
                        "content": f"## Skills: {skill.name}\n\n{skill.instructions}"
                    })
        msgs.extend(history)
        msgs.append({"role": "user", "content": content})
        return msgs, sid or "cli:default"

    @staticmethod
    def _merge_request_context(session_id: str) -> None:
        from core.security.context import get_request_context, set_request_context

        ctx = get_request_context()
        set_request_context(
            session_id=session_id or ctx.session_id,
            actor=ctx.actor or "api",
            client_ip=ctx.client_ip,
            user_id=ctx.user_id,
            role=ctx.role,
        )

    def _prepare_run_result_usage(self, run_result, *, thinking: str = "") -> None:
        """ run_result.usage(Return,  cached_tokens)."""
        if not run_result:
            return
        reasoning = thinking or ""
        tc_json = None
        reply = run_result.final_content or ""
        for m in reversed(run_result.messages or []):
            if m.get("role") == "assistant":
                if not reasoning:
                    reasoning = m.get("reasoning_content") or m.get("thinking") or ""
                if m.get("tool_calls"):
                    import json as _j
                    tc_json = _j.dumps(m["tool_calls"], ensure_ascii=False)
                break
        inner = getattr(self.provider, "_inner", self.provider)
        original = dict(run_result.usage or {})
        run_result.usage = _ensure_usage(
            run_result.usage,
            inner,
            self.model,
            run_result.messages or [],
            None,
            reply,
            reasoning_content=reasoning or None,
            tool_calls_json=tc_json,
        )
        if original.get("prompt_tokens") and original.get("completion_tokens"):
            run_result.usage["source"] = "api"

    async def chat(self, query: str, sid: str = "", files: list[str] | None = None) -> str:
        sk_pre = sid or "cli:default"
        await self._prepare_session_for_chat(sk_pre)
        msgs, sk = self._build_msgs(query, sid, files)
        self._merge_request_context(sk)
        runner = AgentRunner(self.provider)
        agent_cfg = self.config.get("agent", {})
        cost_cb = self._make_cost_callback(sk)
        role_hook = RolePermissionHook()
        compliance = ComplianceHook(self.tools, self.project_root, self.config)
        r = await runner.run(AgentRunSpec(
            initial_messages=msgs, tools=self.lazy_tools, model=self.model,
            max_iterations=self.max_iterations, max_tool_result_chars=self.max_tool_result_chars,
            hook=CompositeHook([role_hook, compliance]),
            tool_timeout_s=agent_cfg.get("tool_timeout", 120),
            tool_max_retries=agent_cfg.get("tool_max_retries", 2),
            tool_retry_backoff=agent_cfg.get("tool_retry_backoff", 2),
            session_key=sk,
            cost_callback=cost_cb,
        ))
        reply = r.final_content or ""
        # extractContentandTool call
        _reasoning = None
        _tc_json = None
        for m in reversed(r.messages or []):
            if m.get("role") == "assistant":
                _reasoning = m.get("reasoning_content") or None
                if m.get("tool_calls"):
                    import json as _j
                    _tc_json = _j.dumps(m["tool_calls"], ensure_ascii=False)
                break
        from core.chat_persist import persist_chat_turn
        self._prepare_run_result_usage(r)
        persist_chat_turn(self.session_manager, sk, query, r, thinking="")
        return reply

    async def chat_stream(self, query: str, sid: str = "", files: list[str] | None = None) -> AsyncGenerator[str, None]:
        sk_pre = sid or "cli:default"
        compact_note = await self._prepare_session_for_chat(sk_pre)
        msgs, sk = self._build_msgs(query, sid, files)
        self._merge_request_context(sk)
        q: asyncio.Queue[str] = asyncio.Queue()
        if compact_note:
            await q.put(json.dumps({"phase": "system_notice", "message": compact_note}, ensure_ascii=False))
        done = asyncio.Event()
        sse_hook = SSEHook(q)
        role_hook = RolePermissionHook()
        compliance_hook = ComplianceHook(self.tools, self.project_root, self.config, sse_hook=sse_hook)
        hook = CompositeHook([sse_hook, role_hook, compliance_hook])

        cost_cb = self._make_cost_callback(sk)
        async def run():
            agent_cfg = self.config.get("agent", {})
            cancel_ev = asyncio.Event()
            self._cancel_events[sk] = cancel_ev
            if len(self._cancel_events) > 100:
                self._cancel_events.clear()
            reply = ""
            run_result = None
            try:
                run_result = await AgentRunner(self.provider).run(AgentRunSpec(
                    initial_messages=msgs, tools=self.lazy_tools, model=self.model,
                    max_iterations=self.max_iterations, max_tool_result_chars=self.max_tool_result_chars,
                    hook=hook,
                    tool_timeout_s=agent_cfg.get("tool_timeout", 120),
                    tool_max_retries=agent_cfg.get("tool_max_retries", 2),
                    tool_retry_backoff=agent_cfg.get("tool_retry_backoff", 2),
                    session_key=sk,
                    cancel_event=cancel_ev,
                    cost_callback=cost_cb,
                ))
                reply = run_result.final_content or ""
                if reply:
                    for i in range(0, len(reply), 2):
                        await q.put(json.dumps({"phase": "answer", "token": reply[i:i+2]}, ensure_ascii=False))
                        await asyncio.sleep(0)
            except Exception as e:
                await q.put(json.dumps({"phase": "error", "message": str(e)[:200]}, ensure_ascii=False))
            finally:
                self._cancel_events.pop(sk, None)
                if run_result is not None:
                    from core.chat_persist import persist_chat_turn
                    thinking = (
                        sse_hook.thinking_content.strip()
                        if hasattr(sse_hook, "thinking_content")
                        else ""
                    )
                    self._prepare_run_result_usage(run_result, thinking=thinking)
                    persist_chat_turn(
                        self.session_manager, sk, query, run_result, thinking=thinking
                    )
                done.set()

        asyncio.create_task(run())
        while True:
            try:
                item = await asyncio.wait_for(q.get(), timeout=0.5)
                yield item
                continue
            except asyncio.TimeoutError:
                pass
            if done.is_set():
                # empty
                while not q.empty():
                    yield await q.get()
                yield json.dumps({"phase": "done"}, ensure_ascii=False)
                return

    async def reset_session(self, sid: str):
        s = self.session_manager.get_or_create(sid or "cli:default")
        s.clear(); self.session_manager.save(s)


adapter: AstraMindAdapter | None = None


async def get_adapter() -> AstraMindAdapter:
    global adapter
    if adapter is None:
        adapter = AstraMindAdapter()
    return adapter
