"""SKILL.md Parse:  Anthropic Format YAML frontmatter + Markdown body Parse."""

import re
from pathlib import Path
from typing import Any

import yaml

from core.skills.models import Skill


def parse_skill(skill_dir: Path) -> Skill | None:
    """ParseSkills, Read SKILL.md extract frontmatter + body.

    Anthropic SKILL.md Format: 
    ```
    ---
    name: skill-name
    description: Skillsdescription
    version: 1.0.0
    ---

    ## Instructions
    ...
    ```
    """
    skill_file = skill_dir / "SKILL.md"
    if not skill_file.is_file():
        return None

    raw = skill_file.read_text(encoding="utf-8").strip()

    # Parse YAML frontmatter(--- ... --- Content)
    frontmatter: dict[str, Any] = {}
    body = raw

    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", raw, re.DOTALL)
    if fm_match:
        fm_text = fm_match.group(1)
        try:
            frontmatter = yaml.safe_load(fm_text) or {}
        except yaml.YAMLError:
            frontmatter = {}
        body = raw[fm_match.end():].strip()

    name = frontmatter.get("name", skill_dir.name)
    description = frontmatter.get("description", "")
    version = str(frontmatter.get("version", "1.0.0"))

    if not name:
        return None

    return Skill(
        name=name,
        description=description,
        version=version,
        path=skill_dir,
        instructions=body,
        raw_frontmatter=frontmatter,
    )
