"""Check the AstraMind frontend shell follows the dark agent-console UI contract."""

from __future__ import annotations

import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CSS = ROOT / "web" / "css" / "style.css"
HTML = ROOT / "web" / "index.html"


def require(name: str, condition: bool, issues: list[str]) -> None:
    if not condition:
        issues.append(name)


def main() -> int:
    css = CSS.read_text(encoding="utf-8")
    html = HTML.read_text(encoding="utf-8")
    issues: list[str] = []

    require("dark shell token --surface-base", "--surface-base:" in css, issues)
    require("cyan accent token --accent-cyan", "--accent-cyan:" in css, issues)
    require("body uses dark shell background", "background: var(--surface-base)" in css, issues)
    require("main workspace uses grid shell", re.search(r"\.main\s*\{[^}]*display:\s*grid", css, re.S) is not None, issues)
    require("sidebar has rail width token", "--sidebar-width:" in css, issues)
    require("chat body uses two-column grid", re.search(r"\.chat-body\s*\{[^}]*grid-template-columns:", css, re.S) is not None, issues)
    require("input row is a command bar", "command bar" in css.lower(), issues)
    require("responsive mobile breakpoint exists", "@media (max-width: 780px)" in css, issues)
    require("login overlay uses dark theme", re.search(r"\.login-card\s*\{[^}]*background:", css, re.S) is not None, issues)
    require("page header contains system status language", "Checking connection" in html, issues)

    if issues:
        print("Frontend UI contract failed:")
        for issue in issues:
            print(f"- {issue}")
        return 1

    print("Frontend UI contract passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
