"""Fail when source-facing project files still contain CJK text or punctuation."""

from __future__ import annotations

import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CJK_OR_PUNCT = re.compile(
    r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
    r"\u3000-\u303f\uff00-\uffef]"
)
SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "offline_packages",
    "data",
    "logs",
    "sessions",
    ".memdb",
    "__pycache__",
}
TEXT_SUFFIXES = {
    ".bat",
    ".css",
    ".html",
    ".js",
    ".jsx",
    ".json",
    ".md",
    ".mjs",
    ".cjs",
    ".ps1",
    ".py",
    ".txt",
    ".ts",
    ".tsx",
    ".yaml",
    ".yml",
}


def should_skip(path: Path) -> bool:
    rel_parts = path.relative_to(ROOT).parts
    return any(part in SKIP_DIRS for part in rel_parts)


def iter_text_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if should_skip(path):
            continue
        if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
            files.append(path)
    return files


def main() -> int:
    issues: list[str] = []
    for path in iter_text_files():
        rel = path.relative_to(ROOT)
        if CJK_OR_PUNCT.search(str(rel)):
            issues.append(f"{rel}: filename contains CJK text or punctuation")
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            if CJK_OR_PUNCT.search(line):
                issues.append(f"{rel}:{lineno}: {line.strip()[:160]}")

    if issues:
        print("CJK text or punctuation remains in source-facing files:")
        print("\n".join(issues[:300]))
        if len(issues) > 300:
            print(f"... and {len(issues) - 300} more")
        return 1

    print("No CJK text or punctuation found in source-facing files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
