import ast
import datetime
import json
import os
import sys
import subprocess
import operator
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutTimeout
from typing import Callable, Optional

import requests

from core.logger import setup_logger

# CLI dispatcherPath
_CLI_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "cli.py"))

logger = setup_logger("astramind.tools")

# ToolsTable
_tool_registry: dict[str, dict] = {}

# Tools
_executor = ThreadPoolExecutor(max_workers=8)

# countTable
_SAFE_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.Mod: operator.mod,
}

_SAFE_FUNCS = {
    "abs": abs, "round": round, "min": min, "max": max,
    "int": int, "float": float,
}


def register_tool(
    name: str,
    description: str,
    parameters: dict,
    category: str = "general",
    timeout: int = 30,
):
    """decorator: ToolsTable

    Usage:
        @register_tool("get_time", "get current time", {}, category="utility", timeout=10)
        def get_time():
            ...
    """

    def decorator(func: Callable):
        _tool_registry[name] = {
            "name": name,
            "description": description,
            "parameters": parameters,
            "category": category,
            "timeout": timeout,
            "func": func,
        }
        logger.info("Tool registered: %s (category=%s, timeout=%ds)", name, category, timeout)
        return func

    return decorator


def get_tool(name: str) -> Optional[dict]:
    return _tool_registry.get(name)


def list_tools(enabled: Optional[list[str]] = None) -> list[dict]:
    tools = []
    for name, meta in _tool_registry.items():
        if enabled is None or name in enabled:
            tools.append({
                "name": meta["name"],
                "description": meta["description"],
                "parameters": meta["parameters"],
                "category": meta["category"],
            })
    return tools


def get_tools_prompt(enabled: Optional[list[str]] = None) -> str:
    tools = list_tools(enabled)
    if not tools:
        return "firstavailableTools."

    lines = ["availableTool list(allow function calling call): "]
    for t in tools:
        params_desc = json.dumps(t["parameters"], ensure_ascii=False)
        lines.append(
            f"- {t['name']}: {t['description']}\n  parameters: {params_desc}"
        )
    return "\n".join(lines)


def call_tool(tool_name: str, **kwargs) -> str:
    """allow CLI processCalling tool, timeout"""
    meta = get_tool(tool_name)
    if meta is None:
        return f"Error: tool'{tool_name}'does not exist"

    timeout = meta.get("timeout", 30)
    args_json = json.dumps(kwargs, ensure_ascii=False)

    try:
        proc = subprocess.run(
            [sys.executable, _CLI_PATH, tool_name, args_json],
            capture_output=True, text=True, timeout=timeout,
            encoding="utf-8", errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
    except subprocess.TimeoutExpired:
        return f"Error: tool'{tool_name}'Execution timed out({timeout})"
    except FileNotFoundError:
        return f"Error:  CLI dispatcher {_CLI_PATH}"
    except OSError as e:
        return f"CLI processstartfailed: {e}"

    #  stdout inextractResult: preferincluding "ok" key JSON row, matchlogsrow
    output = None
    stdout_text = (proc.stdout or "").strip()
    if stdout_text:
        lines = stdout_text.splitlines()
        # first: firstincluding "ok" keyrow(Result)
        for line in reversed(lines):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if "ok" in obj:
                    output = obj
                    break
            except json.JSONDecodeError:
                continue
        # No.: including "ok" ,  JSON()
        if output is None:
            for line in reversed(lines):
                line = line.strip()
                if not line:
                    continue
                try:
                    output = json.loads(line)
                    break
                except json.JSONDecodeError:
                    continue

    if output is None:
        stderr_tail = proc.stderr.strip()[-200:] if proc.stderr else ""
        return f"CLI OutputParsefailed(exit={proc.returncode}): {stderr_tail}"

    if output.get("ok"):
        result = str(output["result"])
        logger.info("Tool call: %s -> %d chars (CLI)", tool_name, len(result))
        return result
    else:
        err = output.get("error", "Unknown error")
        logger.error("Tool error: %s -> %s", tool_name, err)
        return f"ToolsExecuteError: {err}"


def call_tools_parallel(calls: list[dict]) -> list[dict]:
    """rowExecuteTool call, ReturnResultlist"""
    if len(calls) <= 1:
        # Tools
        return [_exec_one(c) for c in calls]

    futures = {}
    for i, c in enumerate(calls):
        futures[_executor.submit(_exec_one, c)] = i

    results = [None] * len(calls)
    for future in futures:
        idx = futures[future]
        try:
            results[idx] = future.result(timeout=60)
        except FutTimeout:
            results[idx] = {"tool": calls[idx].get("name", "unknown"), "result": "Execution timed out"}
    return results


def _exec_one(call: dict) -> dict:
    name = call.get("name", "")
    args = call.get("arguments", {})

    # such asmodelparametercountgroup, Toolsparameter namenameparameter
    if isinstance(args, list):
        meta = get_tool(name)
        if meta:
            param_names = list(meta["parameters"].keys())
            mapped = {}
            for i, v in enumerate(args):
                if i < len(param_names):
                    mapped[param_names[i]] = v
                else:
                    mapped[f"arg{i}"] = v
            args = mapped
        else:
            args = {f"arg{i}": v for i, v in enumerate(args)}

    return {"tool": name, "args": args, "result": call_tool(name, **args)}


def truncate_result(result: str, max_chars: int = 2000) -> str:
    """Result, """
    if len(result) <= max_chars:
        return result
    return result[:max_chars] + f"\n... (Result, first {max_chars} characters, full content {len(result)} characters)"


# ---- Tools ----

@register_tool(
    name="get_time",
    description="firstDateandtime",
    parameters={},
    category="utility",
    timeout=5,
)
def get_time() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@register_tool(
    name="calculator",
    description="countTable, support +-*/% ** and abs/round/min/max/int/float",
    parameters={"expr": {"type": "string", "description": "countTable, such as 1+2*3"}},
    category="utility",
    timeout=5,
)
def calculator(expr: str) -> str:
    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.BinOp):
            op = _SAFE_OPERATORS.get(type(node.op))
            if op is None:
                raise ValueError(f": {type(node.op).__name__}")
            return op(_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp):
            op = _SAFE_OPERATORS.get(type(node.op))
            if op is None:
                raise ValueError(f": {type(node.op).__name__}")
            return op(_eval(node.operand))
        if isinstance(node, ast.Call):
            if node.func.id not in _SAFE_FUNCS:
                raise ValueError(f"count: {node.func.id}")
            args = [_eval(a) for a in node.args]
            return _SAFE_FUNCS[node.func.id](*args)
        raise ValueError(f"supportTableType: {type(node).__name__}")

    try:
        tree = ast.parse(expr.strip(), mode="eval")
        result = _eval(tree)
        return f"Result: {result}"
    except Exception as e:
        return f"Error: {str(e)}"


@register_tool(
    name="read_file",
    description="ReadtextFileContent(supportPathor knowledge Path)",
    parameters={
        "filename": {"type": "string", "description": "File path, such as C:\\Users\\xxx\\Desktop\\note.txt or info.txt"},
        "path": {"type": "string", "description": "File path(filename name)"},
        "file_path": {"type": "string", "description": "File path(filename name)"},
    },
    category="io",
    timeout=10,
)
def read_file(filename: str = "", path: str = "", file_path: str = "", filepath: str = "") -> str:
    if path and not filename:
        filename = path
    if file_path and not filename:
        filename = file_path
    if filepath and not filename:
        filename = filepath
    if not filename:
        return "Error: provide a file path"
    # tryPath
    if os.path.isfile(filename):
        file_path = os.path.abspath(filename)
    else:
        # fallback knowledge 
        base_dir = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "knowledge")
        )
        file_path = os.path.abspath(os.path.join(base_dir, filename))

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        return f"File'{os.path.basename(file_path)}'Content: \n{content}"
    except FileNotFoundError:
        return f"Error: File'{filename}'does not exist"
    except PermissionError:
        return f"Error: permissionRead file'{filename}'"
    except Exception as e:
        return f"Read fileError: {str(e)}"


@register_tool(
    name="web_search",
    description="pageContent, information",
    parameters={
        "query": {"type": "string", "description": "search keyword"},
        "max_results": {"type": "integer", "description": "Resultcount, 3"},
    },
    category="web",
    timeout=20,
)
def web_search(query: str, max_results: int = 3) -> str:
    url = f"https://html.duckduckgo.com/html/?q={query}"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AstraMindAgent/1.0"}
    try:
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
        # extractContent
        from html.parser import HTMLParser

        class TextExtractor(HTMLParser):
            def __init__(self):
                super().__init__()
                self.texts = []
                self.skip = False

            def handle_starttag(self, tag, _attrs):
                if tag in ("script", "style"):
                    self.skip = True

            def handle_endtag(self, tag):
                if tag in ("script", "style"):
                    self.skip = False

            def handle_data(self, data):
                if not self.skip:
                    t = data.strip()
                    if len(t) > 20:
                        self.texts.append(t)

        extractor = TextExtractor()
        extractor.feed(resp.text)
        results = extractor.texts[:max_results * 2]
        if not results:
            return f"'{query}'no related content found"
        return f"'{query}'Result: \n" + "\n---\n".join(results)
    except Exception as e:
        return f"pageError: {str(e)}"


# Tools(decorator registration)
from core import new_tools  # noqa: F401

# Tools — decorator registration
from core import archive_tools  # noqa: F401
from core import ocr_tools  # noqa: F401
from core import email_tools  # noqa: F401
from core import filetools_organize  # noqa: F401
from core import db_tools  # noqa: F401
