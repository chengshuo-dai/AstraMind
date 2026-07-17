"""SkillsTable:  skills/ , AdminSkills."""

from pathlib import Path
from typing import Any

from loguru import logger

from core.skills.loader import parse_skill
from core.skills.models import Skill


class SkillRegistry:
    """cache skills/ Skills."""

    def __init__(self, skills_dir: Path | str | None = None):
        if skills_dir is None:
            # : items skills/
            skills_dir = Path(__file__).resolve().parent.parent.parent / "skills"
        self._skills_dir = Path(skills_dir)
        self._skills: dict[str, Skill] = {}

    def scan(self) -> int:
        """ skills/ ,  SKILL.md."""
        self._skills.clear()
        if not self._skills_dir.is_dir():
            logger.warning("Skillsdirectory does not exist: {}", self._skills_dir)
            return 0

        count = 0
        for entry in sorted(self._skills_dir.iterdir()):
            if not entry.is_dir():
                continue
            try:
                skill = parse_skill(entry)
                if skill is None:
                    continue
                if skill.name in self._skills:
                    logger.warning("Skillsname, first: {}", skill.name)
                self._skills[skill.name] = skill
                count += 1
            except Exception as e:
                logger.warning("ParseSkillsfailed {}: {}", entry.name, e)

        logger.info(" {} Skills: {}", count, list(self._skills.keys()))
        return count

    def list_skills(self) -> list[dict[str, Any]]:
        """ReturnSkills name + description(including instructions)."""
        return [
            {
                "name": s.name,
                "description": s.description,
                "version": s.version,
                "active": False,  # first
            }
            for s in self._skills.values()
        ]

    def get_skill(self, name: str) -> Skill | None:
        """nameSkills(including instructions)."""
        return self._skills.get(name)

    def has_skill(self, name: str) -> bool:
        return name in self._skills

    @property
    def all_skills(self) -> dict[str, Skill]:
        return dict(self._skills)
