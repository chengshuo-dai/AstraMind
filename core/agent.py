import json
import re
import os
import yaml
import time
from typing import Generator, Optional

from core.models import ModelRouter
from core.tools import call_tools_parallel, list_tools
from core.memory import ConversationMemory, SummaryMemory
from core.logger import setup_logger
from core.rag.vector_store import get_vector_store
from core.database.db import get_db
from prompts.sys_prompt import get_system_prompt, get_json_retry_prompt

logger = setup_logger("astramind.agent")


# ---------------------------------------------------------------------------
# Context compression — tool result pruning (no LLM call)
# ---------------------------------------------------------------------------

from core.context_prune import (  # noqa: E402
    prune_tool_results as _prune_tool_results,
    should_prune_messages as _should_compress,
    summarize_tool_result as _summarize_tool_result,
)


def _format_size(size: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"


def _summarize_messages(messages: list[dict]) -> str:
    """messagelistFormatSummary( system prompt)"""
    parts = []
    for m in messages:
        role = m.get("role", "unknown")
        content = m.get("content", "")
        if isinstance(content, str) and content:
            # first 200 characters
            content = content[:200]
            parts.append(f"[{role}]: {content}")
        elif m.get("tool_calls"):
            tools = [tc.get("function", {}).get("name", "?") for tc in m.get("tool_calls", [])]
            parts.append(f"[{role}]: call {', '.join(tools)}")
    return "\n".join(parts[-20:])  #  20 items


MAX_JSON_RETRIES = 2

# ---------------------------------------------------------------------------
# Plan-and-Execute Prompt
# ---------------------------------------------------------------------------

PLANNING_PROMPT = """You are AstraMind.

Analyze the user request and produce an execution plan.

Return JSON only in this shape:
{
    "title": "plan",
    "steps": [
        {
            "step": 1,
            "description": "User-facing step description",
            "tool": "available tool name",
            "arguments": {"parameter": "value"}
        }
    ]
}

Rules:
1. Use available tools for concrete work.
2. Keep step descriptions concise and useful to the user.
3. Tool names must come from the available tool list.
4. If the user only asks a simple conversational question, return {"title": "plan", "steps": []}.
5. For document, presentation, table, analysis, file, upload, process, statistics, delete, or rename requests, include tool steps.
6. For generated documents, presentations, or tables, prefer run_code that calls create_document, create_presentation, or create_table.
"""

# Keywords that usually indicate a tool call is required.
_MUST_CALL_KEYWORDS = frozenset({
    "", "", "", "Execute", "row", "", "Write", "Read",
    "generate", "", "upload", "process", "", "Stats", "analysis", "",
    "", "Delete", "", "", "rename", "", "",
    "Table", "report", "", "PPT", "demo",
    "help me", "", "", "help me",
})


def _must_use_tool(query: str) -> bool:
    """first: in → Calling tool"""
    if not query:
        return False
    for keyword in _MUST_CALL_KEYWORDS:
        if keyword in query:
            return True
    # match "No.X" "X" etc.count
    if re.search(r'[\d]+[slides]', query):
        return True
    return False


def _load_config() -> dict:
    config_path = os.path.join(os.path.dirname(__file__), "..", "config.yaml")
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    # DatabaseReadmodelconfiguration,  config.yaml
    try:
        from core.database.db import get_db
        db = get_db()
        model_type = db.get_setting("model_type", "")
        if model_type in ("ollama", "openai"):
            config.setdefault("models", {})["default"] = model_type
            if model_type == "ollama":
                ollama_cfg = config.setdefault("models", {}).setdefault("ollama", {})
                url = db.get_setting("ollama_url", "")
                if url:
                    ollama_cfg["base_url"] = url
                model = db.get_setting("chat_model", "")
                if model:
                    ollama_cfg["model"] = model
            elif model_type == "openai":
                openai_cfg = config.setdefault("models", {}).setdefault("openai", {})
                url = db.get_setting("openai_base_url", "")
                if url:
                    openai_cfg["base_url"] = url
                key = db.get_setting("openai_api_key", "")
                if key:
                    openai_cfg["api_key"] = key
                model = db.get_setting("openai_model", "")
                if model:
                    openai_cfg["model"] = model
    except Exception:
        pass

    return config


def _extract_json_object(text: str) -> list[str]:
    """textinextract JSON /countgroup, process

    (highlow): 
    1. ```json code block(yes JSON)
    2. matchextract {} / [](checkyesnoincluding name key)
    3. ()
    """
    results = []

    # 1. extract ```json code block(high)
    for match in re.finditer(r'```(?:json)?\s*(.*?)\s*```', text, re.DOTALL):
        candidate = match.group(1).strip()
        if candidate:
            results.append(candidate)

    # 2. matchextract JSON /countgroup
    i = 0
    while i < len(text):
        if text[i] == '{':
            depth = 0
            start = i
            for j in range(i, len(text)):
                if text[j] == '{':
                    depth += 1
                elif text[j] == '}':
                    depth -= 1
                    if depth == 0:
                        results.append(text[start:j + 1])
                        i = j
                        break
        elif text[i] == '[':
            depth = 0
            start = i
            for j in range(i, len(text)):
                if text[j] == '[':
                    depth += 1
                elif text[j] == ']':
                    depth -= 1
                    if depth == 0:
                        results.append(text[start:j + 1])
                        i = j
                        break
        i += 1

    # 3. ( JSON Outputin)
    cleaned = text.strip().strip("`").strip()
    if cleaned.startswith("json"):
        cleaned = cleaned[4:].strip()
    if cleaned and cleaned not in results:
        results.append(cleaned)

    return results


def _normalize_tool_call(parsed) -> Optional[list[dict]]:
    """Parse JSON Tool calllist"""
    if isinstance(parsed, list):
        calls = []
        for item in parsed:
            if isinstance(item, dict) and "name" in item:
                args = item.get("arguments", {})
                if isinstance(args, list):
                    args = {f"arg{i}": v for i, v in enumerate(args)}
                calls.append({"name": item["name"], "arguments": args})
        return calls if calls else None
    elif isinstance(parsed, dict) and "name" in parsed:
        args = parsed.get("arguments", {})
        if isinstance(args, list):
            args = {f"arg{i}": v for i, v in enumerate(args)}
        return [{"name": parsed["name"], "arguments": args}]
    return None


def _parse_function_calls(text: str) -> tuple[list[dict], Optional[str]]:
    # textinextract JSON 
    candidates = _extract_json_object(text)

    # legacy !TOOL: Format
    if not candidates:
        for match in re.finditer(r'!TOOL:\s*(\{.*?\})', text, re.DOTALL):
            try:
                data = json.loads(match.group(1))
                return [{"name": data.get("tool"), "arguments": data.get("args", {})}], None
            except json.JSONDecodeError:
                pass

    # tryParse
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            calls = _normalize_tool_call(parsed)
            if calls:
                return calls, None
        except json.JSONDecodeError:
            continue

    #  JSON Error
    for candidate in candidates:
        repaired = _repair_json(candidate)
        if repaired:
            try:
                parsed = json.loads(repaired)
                calls = _normalize_tool_call(parsed)
                if calls:
                    return calls, None
            except json.JSONDecodeError:
                continue

    return [], f"OutputinParse JSON Tool call.OutputContent: {text[:300]}"


def _repair_json(text: str) -> Optional[str]:
    """try JSON Error, inrowReturn None"""
    candidates = [text]
    # 
    text2 = re.sub(r'(?<!\\)"(?=\s*[},\]])', '\\"', text)
    if text2 != text:
        candidates.append(text2)
    # 
    text3 = text.replace("'", '"')
    if text3 != text:
        candidates.append(text3)
    # 
    text4 = re.sub(r',\s*}', '}', text)
    text5 = re.sub(r',\s*]', ']', text4)
    if text5 != text:
        candidates.append(text5)
    # keyname: {name: "val"} -> {"name": "val"}
    text6 = re.sub(r'([{,]\s*)(\w+)(\s*:)', r'\1"\2"\3', text)
    if text6 != text:
        candidates.append(text6)

    for c in candidates:
        try:
            json.loads(c)
            return c
        except json.JSONDecodeError:
            continue
    return None


class CoreAgent:
    """AstraMind Agent engine —— ReAct  + rowTools + Output + RAG"""

    def __init__(self, config: Optional[dict] = None):
        self.config = config or _load_config()
        self.agent_config = self.config.get("agent", {})
        self.tools_config = self.config.get("tools", {})
        self.knowledge_config = self.config.get("knowledge", {})

        self.max_rounds = self.agent_config.get("max_tool_rounds", 5)
        self.temperature = self.agent_config.get("temperature", 0.7)
        self.enabled_tools = self.tools_config.get("enabled", [])
        self.use_knowledge = self.agent_config.get("use_knowledge", True)
        self.knowledge_top_k = self.agent_config.get("knowledge_top_k", 3)

        self.router = ModelRouter(self.config)
        self.model = self.router.get()

        self.memory = ConversationMemory(max_messages=40)
        self.summary_memory = SummaryMemory(recent_rounds=4)
        self._current_conv_id = ""
        self._pending_answer_tokens = None
        self._pending_decision = None
        self._gatekeeper_force_tool = False  # first: yesnoTools
        self._self_check_retries = 0  # Count

    def _should_compress(self, messages: list[dict]) -> bool:
        """checkfirstmessagelistyesno"""
        return _should_compress(messages)

    def _compress_context(self, messages: list[dict]) -> list[dict]:
        """Execute: ToolsResult"""
        return _prune_tool_results(messages)

    def _get_knowledge_context(self, query: str) -> str:
        """Knowledge Retrieval"""
        if not self.use_knowledge:
            return ""

        try:
            # check Ollama yesnoavailable, availableKnowledge Base
            try:
                import requests as _req
                _req.get("http://localhost:11434/api/tags", timeout=1)
            except Exception:
                return ""

            vs = get_vector_store()
            if vs.count() == 0:
                return ""
            results = vs.search(query, n_results=self.knowledge_top_k)
            if not results:
                return ""

            parts = []
            for i, r in enumerate(results, 1):
                meta = r.get("metadata", {})
                source = meta.get("file_name", "UnknownDocument")
                parts.append(
                    f"[ {i}] Source: {source}\n{r['content'][:600]}"
                )
            return "\n\n" + "\n---\n".join(parts)
        except Exception as e:
            logger.debug("Knowledge retrieval failed: %s", e)
            return ""

    def _build_tool_prompt(self) -> str:
        tools_info = list_tools(self.enabled_tools)
        if not tools_info:
            return ""

        # run_code yesTools, Otheryes
        main_tools = [t for t in tools_info if t["name"] == "run_code"]
        other_tools = [t for t in tools_info if t["name"] != "run_code"]

        lines = []
        if main_tools:
            lines.append("=== Tools: run_code ===")
            lines.append(" Python codecompletedoperation.")
            lines.append('{"name": "run_code", "arguments": {"code": "your Python code"}}')

        if other_tools:
            names = ", ".join(t["name"] for t in other_tools)
            lines.append(f"\n=== Tools: {names} ===")
            lines.append("Querycall, Format.")

        lines.append("\nToolsOutput JSON, direct answer.")
        return "\n".join(lines)


    def _has_json_attempt(self, text: str) -> bool:
        """checkmodelyesnoOutput JSON FormatTool call(yesTool name)"""
        # Output !TOOL: prefix
        if re.search(r'!TOOL:', text):
            return True
        # ```json code block + /
        if re.search(r'```json\s*[\{\[]', text, re.DOTALL):
            return True
        #  JSON :  { Contains "name" key
        if re.search(r'^\s*\{\s*"name"\s*:', text, re.MULTILINE):
            return True
        #  JSON countgroup:  [ Contains "name" key
        if re.search(r'^\s*\[\s*\{\s*"name"\s*:', text, re.MULTILINE):
            return True
        # row {"name": or [{"name":
        if re.search(r'\{"name"\s*:', text) or re.search(r'\[\s*\{\s*"name"\s*:', text):
            return True
        return False

    def _step_with_retry(self, messages: list[dict]) -> dict:
        enhanced = list(messages)
        for retry in range(MAX_JSON_RETRIES + 1):
            raw = self.model.chat(enhanced, temperature=self.temperature)
            calls, error = _parse_function_calls(raw)

            if calls:
                logger.debug("Parsed %d tool calls (retry=%d)", len(calls), retry)
                return {"content": raw, "function_calls": calls}

            if not self._has_json_attempt(raw):
                logger.debug("No JSON attempt detected, treating as plain answer")
                return {"content": raw, "function_calls": []}

            if retry < MAX_JSON_RETRIES and error:
                logger.warning("JSON parse failed (retry=%d): %.80s", retry, error)
                enhanced.append({"role": "assistant", "content": raw})
                enhanced.append({
                    "role": "user",
                    "content": get_json_retry_prompt(error),
                })
            else:
                logger.warning("JSON parse exhausted, treating as plain answer")
                return {"content": raw, "function_calls": []}

        return {"content": raw, "function_calls": []}

    def _stream_and_decode(self, messages: list[dict]) -> Generator[dict, None, None]:
        """modelOutput,  yield token, yesTool callyesanswer"""
        buffered = ""
        all_tokens = []

        for token in self.model.chat_stream(messages, temperature=self.temperature):
            buffered += token
            all_tokens.append(token)
            yield {"phase": "think_token", "token": token}

        calls, error = _parse_function_calls(buffered)
        if calls:
            yield {"phase": "think_done", "tool_call": True, "tools": [c["name"] for c in calls]}
            self._pending_decision = {"content": buffered, "function_calls": calls}
            return

        for retry in range(MAX_JSON_RETRIES):
            if not self._has_json_attempt(buffered):
                break
            retry_prompt = get_json_retry_prompt(error or "JSONFormatError")
            retry_messages = list(messages)
            retry_messages.append({"role": "assistant", "content": buffered})
            retry_messages.append({"role": "user", "content": retry_prompt})
            buffered = ""
            for token in self.model.chat_stream(retry_messages, temperature=self.temperature):
                buffered += token
                all_tokens.append(token)
                yield {"phase": "think_token", "token": token}
            calls, error = _parse_function_calls(buffered)
            if calls:
                yield {"phase": "think_done", "tool_call": True, "tools": [c["name"] for c in calls]}
                self._pending_decision = {"content": buffered, "function_calls": calls}
                return

        # : firstTools, model → 
        if self._gatekeeper_force_tool:
            gatekeeper_prompt = (
                "[]callTools, firstUseToolscompleted.\n"
                "ToolsOutput JSON call, completed, Output.\n"
                "such asCalling tool, Output."
            )
            gm = list(messages)
            gm.append({"role": "assistant", "content": buffered})
            gm.append({"role": "user", "content": gatekeeper_prompt})
            buffered = ""
            all_tokens = []
            for token in self.model.chat_stream(gm, temperature=self.temperature):
                buffered += token
                all_tokens.append(token)
                yield {"phase": "think_token", "token": token}
            calls, error = _parse_function_calls(buffered)
            if calls:
                yield {"phase": "think_done", "tool_call": True, "tools": [c["name"] for c in calls]}
                self._pending_decision = {"content": buffered, "function_calls": calls}
                return

        yield {"phase": "think_done", "tool_call": False}
        #  yield answer token,  _pending_answer_tokens callOutput
        self._pending_answer_tokens = all_tokens

    def _emit_answer(self):
        """cache answer token Output"""
        if self._pending_answer_tokens:
            for t in self._pending_answer_tokens:
                yield {"phase": "answer", "token": t}
            self._pending_answer_tokens = None

    def _react_loop_stream(self, user_query: str, files: Optional[list] = None) -> Generator[dict, None, None]:
        """ ReAct , Knowledge Base, displayReasoning trace"""
        system_prompt = get_system_prompt("assistant", self.enabled_tools)
        tool_prompt = self._build_tool_prompt()
        if tool_prompt:
            system_prompt += "\n\n" + tool_prompt
        messages = [{"role": "system", "content": system_prompt}]

        knowledge_ctx = self._get_knowledge_context(user_query)
        if knowledge_ctx:
            context_msg = (
                f"yesKnowledge BaseinUser question: \n"
                f"{knowledge_ctx}\n\n"
                f"answerUser question, such as."
            )
            messages.append({"role": "system", "content": context_msg})
            yield {"phase": "knowledge", "context": knowledge_ctx[:200]}

        # Upload File
        file_ctx = self._get_file_context(files or [])
        if file_ctx:
            messages.append({"role": "system", "content": file_ctx})
            yield {"phase": "files", "count": len(files or [])}

        history = self.memory.get_all(self._current_conv_id)

        # inHistory, ToolsResultempty
        if history and _should_compress(history):
            history = _prune_tool_results(history)
            logger.info("Context compressed: %d history messages pruned", len(history))

        messages.extend(history)
        messages.append({"role": "user", "content": user_query})

        # Status
        self._gatekeeper_force_tool = _must_use_tool(user_query)
        self._self_check_done = False

        all_tool_results = []
        self._pending_decision = None

        for round_num in range(1, self.max_rounds + 1):
            logger.info("ReAct round %d/%d", round_num, self.max_rounds)
            yield {"phase": "thinking", "round": round_num}

            for event in self._stream_and_decode(messages):
                yield event

            decision = self._pending_decision
            self._pending_decision = None
            function_calls = decision.get("function_calls", []) if decision else []

            # modelTool callOutput, modeloperation
            if decision and decision.get("content"):
                messages.append({"role": "assistant", "content": decision["content"]})

            # ToolsResult, modelTools → , 
            if function_calls and all_tool_results and decision and decision.get("content", "").strip():
                logger.info("Model answered while calling tools, breaking loop")
                break

            if not function_calls:
                # (): PromptToolsExecuteError, model
                if all_tool_results and not getattr(self, "_self_check_done", False):
                    failed_tools = []
                    for r in all_tool_results:
                        if r["tool"] == "run_code":
                            continue
                        result = r["result"]
                        if result.startswith("Error: ") or result.startswith("ToolsExecuteError") or "Execution timed out" in result or "does not exist" in result:
                            failed_tools.append(r["tool"])
                    if failed_tools:
                        self._self_check_done = True
                        yield {"phase": "self_check", "round": round_num}
                        check_msg = (
                            f": ToolsExecuteError: {', '.join(failed_tools)}."
                            f"such asparametercall, nodirect answerUser."
                        )
                        messages.append({"role": "user", "content": check_msg})
                        for event in self._stream_and_decode(messages):
                            if event.get("phase") in ("think_token", "think_done"):
                                yield event
                        self._pending_answer_tokens = None
                        decision = self._pending_decision
                        self._pending_decision = None
                        function_calls = decision.get("function_calls", []) if decision else []
                        if not function_calls:
                            break
                        # modelTools, 
                    else:
                        # ToolsallSuccess→direct answer
                        break
                else:
                    # Tools, orcompleted→Outputanswer
                    for event in self._emit_answer():
                        yield event
                    return

            yield {"phase": "tool_call", "tools": [c["name"] for c in function_calls]}

            results = call_tools_parallel(function_calls)

            # Result(OCR/Document/Emailetc.ToolsResultContentyesmodel, )
            for r in results:
                if len(r["result"]) > 500 and r["tool"] not in (
                    "ocr_image", "ocr_pdf", "ocr_batch",
                    "read_document", "read_file",
                    "parse_email", "batch_parse_emails",
                ):
                    r["result"] = _summarize_tool_result(r["tool"], r["result"], r.get("args", {}))
            all_tool_results.extend(results)

            for r in results:
                yield {"phase": "tool_result", "tool": r["tool"], "result": r["result"]}

            tool_summary = "\n".join(
                f"[{r['tool']}]: {r['result']}" for r in results
            )

            messages.append({
                "role": "user",
                "content": f"[ToolsReturn]\n{tool_summary}\n\n"
                           f"such asToolsResultininformation, ."
                           f"callTools, callTools.",
            })

        yield {"phase": "answering"}
        self._pending_answer_tokens = None  # answercache
        final_prompt = (
            f"User: {user_query}\n\n"
            f"Tool callResult: \n{json.dumps(all_tool_results, ensure_ascii=False, indent=2)}\n\n"
            "informationanswer."
        )
        final_messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": final_prompt},
        ]
        for token in self.model.chat_stream(final_messages, temperature=self.temperature):
            yield {"phase": "answer", "token": token}

    def _save_conversation(self, query: str, reply: str):
        """SaveChatto database"""
        self._save_conversation_with_id(self._current_conv_id, query, reply)

    def _save_conversation_with_id(self, conv_id: str, query: str, reply: str):
        """SaveChatto database(Use conv_id)"""
        if not conv_id:
            logger.warning("Save conversation skipped: empty conv_id")
            return
        try:
            db = get_db()
            conv = db.get_conversation(conv_id)
            if not conv:
                title = query[:30] + ("..." if len(query) > 30 else "")
                db.create_conversation(conv_id, title)
                logger.info("Conversation created: %s -> %s", conv_id, title)
            db.add_message(conv_id, "user", query)
            db.add_message(conv_id, "assistant", reply)
            logger.info("Conversation saved: %s (%d chars reply)", conv_id, len(reply))
        except Exception as e:
            logger.warning("Save conversation failed: %s", e)

    def _auto_load_memory(self):
        """such asfirstChatHistoryempty,  DB """
        if not self._current_conv_id:
            return
        if self.memory.get_all(self._current_conv_id):
            return  # 
        try:
            from core.database.db import get_db
            db = get_db()
            msgs = db.get_messages(self._current_conv_id)
            if msgs:
                self.memory.load_from_list(self._current_conv_id, msgs)
                logger.info("Auto-loaded memory: conv=%s (%d msgs)", self._current_conv_id, len(msgs))
        except Exception as e:
            logger.debug("Auto-load memory failed: %s", e)

    def _get_file_context(self, files: list[str]) -> str:
        """uploadFilegenerate"""
        if not files:
            return ""

        parts = ["\n\nUseruploadFile, UseFile path: "]
        image_ext = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp"}
        doc_ext = {".pdf", ".docx", ".xlsx", ".pptx", ".txt", ".csv", ".md"}

        for fp in files:
            fp = os.path.abspath(fp)
            if not os.path.isfile(fp):
                continue
            fname = os.path.basename(fp)
            ext = os.path.splitext(fname)[1].lower()
            size = os.path.getsize(fp)
            size_str = _format_size(size)

            if ext in image_ext:
                parts.append(f"- 📷 {fname} ({size_str}) — ImageFile, such asextractcall ocr_image('{fp}')")
            elif ext == ".pdf":
                parts.append(f"- 📄 {fname} ({size_str}) — PDF Document, available read_document('{fp}') Reador ocr_pdf('{fp}') OCR")
            elif ext in doc_ext:
                parts.append(f"- 📄 {fname} ({size_str}) — Document, available read_document('{fp}') Read")
            else:
                parts.append(f"- 📎 {fname} ({size_str}) — File, available read_file('{fp}') Read")

        parts.append("FileTypeToolsprocessFile.")
        return "\n".join(parts)

    def chat(self, query: str, files: Optional[list] = None) -> str:
        logger.info("Chat: %s", query[:100])
        self._auto_load_memory()
        full_reply = ""
        try:
            for event in self._react_loop_stream(query, files=files or []):
                if event.get("phase") == "answer":
                    full_reply += event["token"]
        except Exception as e:
            logger.error("Chat error: %s", e, exc_info=True)
            full_reply = f"modelcallError: {str(e)[:200]}"

        self.memory.add(self._current_conv_id, "user", query)
        self.memory.add(self._current_conv_id, "assistant", full_reply)
        self._save_conversation(query, full_reply)
        return full_reply

    def chat_stream(self, query: str, files: Optional[list] = None) -> Generator[str, None, None]:
        self._auto_load_memory()
        full_reply = ""
        try:
            for event in self._react_loop_stream(query, files=files or []):
                if event.get("phase") == "answer":
                    full_reply += event.get("token", "")
                yield json.dumps(event, ensure_ascii=False)
        except Exception as e:
            logger.error("Stream error: %s", e)
            yield json.dumps({"phase": "error", "message": str(e)}, ensure_ascii=False)

        self.memory.add(self._current_conv_id, "user", query)
        self.memory.add(self._current_conv_id, "assistant", full_reply)
        self._save_conversation(query, full_reply)
        yield json.dumps({"phase": "done"}, ensure_ascii=False)

    def reset(self, conv_id: str = ""):
        cid = conv_id or self._current_conv_id
        self.memory.clear(cid)
        self.summary_memory.clear()
        logger.info("Agent reset: conv=%s", cid)

    def load_conversation(self, conv_id: str):
        """DatabaseHistorymessage"""
        from core.database.db import get_db
        db = get_db()
        messages = db.get_messages(conv_id)
        self.memory.load_from_list(conv_id, messages)
        self._current_conv_id = conv_id
        logger.info("Conversation loaded: conv=%s (%d msgs)", conv_id, len(messages))

    def get_tools(self) -> list[dict]:
        return list_tools(self.enabled_tools)

    # -------- Plan-and-Execute Mode --------

    def generate_plan(self, query: str, files=None) -> dict:
        """generateExecuteplan()"""
        system_prompt = get_system_prompt("assistant", self.enabled_tools)
        messages = [{"role": "system", "content": system_prompt}]
        planning_prompt = PLANNING_PROMPT + chr(10) + "availableTool list: " + chr(10)
        for t in list_tools(self.enabled_tools):
            planning_prompt += "- " + t["name"] + ": " + t["description"] + chr(10)
        messages.append({"role": "system", "content": planning_prompt})
        knowledge_ctx = self._get_knowledge_context(query)
        if knowledge_ctx:
            messages.append({"role": "system", "content": "related references: " + knowledge_ctx[:800]})
        file_ctx = self._get_file_context(files or [])
        if file_ctx:
            messages.append({"role": "system", "content": file_ctx})
        messages.append({"role": "user", "content": query})
        try:
            raw = self.model.chat(messages, temperature=0.3)
        except Exception as e:
            return {"title": "failed", "steps": [], "error": str(e)[:200]}
        plan = self._parse_plan_json(raw)
        if not plan or "steps" not in plan:
            return {"title": "auto execute", "steps": [], "raw": raw[:300]}
        return plan

    def generate_plan_stream(self, query: str, files=None):
        """generateplan, Output think_token Reasoning trace,  yield plan """
        system_prompt = get_system_prompt("assistant", self.enabled_tools)
        messages = [{"role": "system", "content": system_prompt}]
        planning_prompt = PLANNING_PROMPT + chr(10) + "availableTool list: " + chr(10)
        for t in list_tools(self.enabled_tools):
            planning_prompt += "- " + t["name"] + ": " + t["description"] + chr(10)
        messages.append({"role": "system", "content": planning_prompt})
        knowledge_ctx = self._get_knowledge_context(query)
        if knowledge_ctx:
            messages.append({"role": "system", "content": "related references: " + knowledge_ctx[:800]})
        file_ctx = self._get_file_context(files or [])
        if file_ctx:
            messages.append({"role": "system", "content": file_ctx})
        messages.append({"role": "user", "content": query})
        buf = ""
        for token in self.model.chat_stream(messages, temperature=0.3):
            buf += token
            yield {"phase": "think_token", "token": token}
        plan = self._parse_plan_json(buf)
        if not plan or "steps" not in plan:
            plan = {"title": "auto execute", "steps": []}
        yield {"phase": "plan", "plan": plan}

    def _parse_plan_json(self, text: str):
        """modelOutputParseplan JSON"""
        candidates = _extract_json_object(text)
        for candidate in candidates:
            try:
                obj = json.loads(candidate)
                if isinstance(obj, dict) and "steps" in obj:
                    return obj
                if isinstance(obj, list):
                    return {"title": "Executeplan", "steps": obj}
            except json.JSONDecodeError:
                continue
        return None

    def execute_plan_stream(self, plan: dict, query: str):
        """Executeplan: Execute +  + Resultanswer"""
        steps = plan.get("steps", [])

        if not steps:
            yield {"phase": "plan_exec_start", "total_steps": 0, "fallback": True}
            yield {"phase": "plan_fallback", "message": "plan, Execute"}
            for event in self._react_loop_stream(query):
                yield event
            return

        yield {"phase": "plan_exec_start", "total_steps": len(steps)}
        yield {"phase": "thinking", "round": "plan"}

        all_results = []

        for step_data in steps:
            step_num = step_data.get("step", 0)
            desc = step_data.get("description", "")
            tool_name = step_data.get("tool", "")
            args = step_data.get("arguments", {})

            yield {"phase": "plan_step", "step": step_num, "total": len(steps), "description": desc}
            yield {"phase": "tool_call", "tools": [tool_name]}

            if tool_name and tool_name in self.enabled_tools:
                from core.tools import call_tool
                logger.info("Plan step %d: calling %s args=%s", step_num, tool_name, str(args)[:200])
                raw_result = call_tool(tool_name, **args)
            else:
                logger.warning("Plan step %d: tool %s unavailable", step_num, tool_name)
                raw_result = ": Tools[" + tool_name + "]available"

            clean_lines = []
            for _line in raw_result.split(chr(10)):
                _s = _line.strip()
                if _s.startswith('{"timestamp"') and '"level"' in _s and '"logger"' in _s:
                    continue
                clean_lines.append(_line)
            result = chr(10).join(clean_lines).strip() or raw_result[:200]

            logger.info("Plan step %d: %s result=%s", step_num, tool_name, result[:150])
            yield {"phase": "tool_result", "tool": tool_name, "result": result[:2000]}
            all_results.append({"step": step_num, "tool": tool_name, "result": result[:500]})

            # , modelReasoning trace
            yield {"phase": "plan_eval", "step": step_num, "message": "verificationSteps " + str(step_num) + " Result..."}

            eval_system = (
                "yesSteps.ToolsExecuteyesnoSuccess.\n"
                ": \n"
                "- Result contains'Success''Saved''created''generate'→ reply OK\n"
                "- Result containsFile path(such as D:\\xxx\\file.docx)Error → reply OK\n"
                "- Resultyes'codeExecuteError'→ Needs correction(OutputTool callJSON)\n"
                "- Result contains'(No output)'→ Needs correction\n"
                "- Result contains AttributeError/SyntaxError/TypeError → Needs correction\n"
                "- Result contains'Error: ''failed''does not exist''timeout'→ Needs correction\n"
                "- OutputFormat: Successreply OK, failedOutput JSON Tool call\n"
                "- Output"
            )
            eval_msgs = [
                {"role": "system", "content": eval_system},
                {"role": "user", "content":
                    "Steps " + str(step_num) + "(" + desc + ")Execute." + chr(10) +
                    "Tools: " + tool_name + chr(10) +
                    "Result: \n" + result[:2000]},
            ]

            corrected = False
            try:
                eval_buf = ""
                for token in self.model.chat_stream(eval_msgs, temperature=0.2):
                    eval_buf += token
                    yield {"phase": "think_token", "token": token}
                logger.info("Plan step %d eval: %s", step_num, eval_buf[:120])
                calls, _ = _parse_function_calls(eval_buf)
                if calls:
                    corrected = True
                    yield {"phase": "plan_correction", "step": step_num, "tool": calls[0]["name"], "reason": "Steps " + str(step_num) + " , "}
                    from core.tools import call_tools_parallel
                    extra_results = call_tools_parallel(calls)
                    for r in extra_results:
                        logger.info("Plan step %d correction: %s -> %s", step_num, r["tool"], r["result"][:150])
                        yield {"phase": "tool_result", "tool": r["tool"], "result": r["result"][:2000]}
                        all_results.append({"step": step_num, "tool": r["tool"], "result": r["result"][:500]})
            except Exception as eval_err:
                logger.error("Plan step eval failed: %s", eval_err)

            yield {"phase": "plan_eval_done", "step": step_num, "ok": not corrected, "message": ("Steps " + str(step_num) + " Validation passed" if not corrected else "Steps " + str(step_num) + " ")}

        # answer: ExecuteResult, 
        yield {"phase": "plan_answering", "message": "analysisExecuteResult..."}
        yield {"phase": "answering"}

        if not all_results:
            logger.warning("Plan execute: all_results is empty, no tools were executed")
            empty_msg = ", ExecuteplaninStepsResult.checkToolsconfigurationor."
            yield {"phase": "answer", "token": empty_msg}
            return

        final_system = (
            "You are AstraMind, a practical AI assistant.\n"
            "Answer from the executed tool results below.\n"
            "Rules:\n"
            "- If the execution result indicates completion, summarize what was done.\n"
            "- If the result contains a saved file path, include that path.\n"
            "- Use the user's language unless they requested another language.\n"
            "- Keep the answer concise, usually 3-5 sentences."
        )
        summary = ("User request: " + query + chr(10) + chr(10) +
                  "Executed tool results: " + chr(10) +
                  chr(10).join("[" + r["tool"] + "]: " + r["result"] for r in all_results) + chr(10) + chr(10) +
                  "Answer the user from these results.")
        final_msgs = [
            {"role": "system", "content": final_system},
            {"role": "user", "content": summary},
        ]
        logger.info("Plan execute: generating final answer from %d results", len(all_results))
        for token in self.model.chat_stream(final_msgs, temperature=0.5):
            yield {"phase": "answer", "token": token}
agent = CoreAgent()
