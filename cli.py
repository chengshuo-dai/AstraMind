"""AstraMind CLI tool dispatcher.

Usage:
    python cli.py <tool_name> <json_args>

Example:
    python cli.py get_time "{}"
    python cli.py create_document "{\"title\":\"Report\",\"count\":10}"

Output (stdout):  JSON {"ok": true, "result": "..."}  or  {"ok": false, "error": "..."}
Exit code:          0 = Success, 1 = failed
"""

import json
import sys
import os
import logging

# fix Windows GBK output for emoji and CJK text
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# suppress tool registration logs because CLI stdout must contain only result JSON
logging.getLogger('astramind').setLevel(logging.ERROR)

# Ensure the project root is in sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.tools import _tool_registry  # noqa: E402


def main():
    if len(sys.argv) < 2:
        print(json.dumps({"ok": False, "error": "Usage: python cli.py <tool_name> <json_args>"}))
        sys.exit(1)

    tool_name = sys.argv[1]

    # Parse JSON arguments
    args = {}
    if len(sys.argv) >= 3:
        try:
            args = json.loads(sys.argv[2])
        except json.JSONDecodeError as e:
            print(json.dumps({"ok": False, "error": f"Failed to parse argument JSON: {e}"}))
            sys.exit(1)

    # Convert list arguments to named arguments, matching _exec_one behavior.
    meta = _tool_registry.get(tool_name)
    if meta is None:
        print(json.dumps({"ok": False, "error": f"Tool does not exist: {tool_name}"}, ensure_ascii=False))
        sys.exit(1)

    if isinstance(args, list):
        param_names = list(meta["parameters"].keys())
        mapped = {}
        for i, v in enumerate(args):
            if i < len(param_names):
                mapped[param_names[i]] = v
            else:
                mapped[f"arg{i}"] = v
        args = mapped

    # Execute tool
    try:
        result = meta["func"](**args)
        # force flush so result JSON is the final stdout line
        sys.stdout.flush()
        print(json.dumps({"ok": True, "result": str(result)}, ensure_ascii=False), flush=True)
        sys.exit(0)
    except Exception as e:
        sys.stdout.flush()
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False), flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
