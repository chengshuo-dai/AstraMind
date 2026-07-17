from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Skill:
    """Skills,  Anthropic SKILL.md Format."""
    name: str
    description: str
    version: str = "1.0.0"
    path: Path | None = None
    instructions: str = ""  # SKILL.md body(including YAML frontmatter)
    raw_frontmatter: dict = field(default_factory=dict)
