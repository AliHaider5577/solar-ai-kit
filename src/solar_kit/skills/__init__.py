"""Copy the bundled skills to where AI assistants look for them."""

from __future__ import annotations

import shutil
from pathlib import Path

HERE = Path(__file__).parent
FOLDERS = {"claude": ".claude/skills", "codex": ".agents/skills"}


def available() -> list[str]:
    return sorted(p.parent.name for p in HERE.glob("*/SKILL.md"))


def install_skills(agent: str = "all", only: list[str] | None = None, root: Path = Path(".")) -> list[str]:
    names = available()
    if only:
        wanted = [n if n.startswith("solar-") else f"solar-{n}" for n in only]
        unknown = [n for n in wanted if n not in names]
        if unknown:
            raise ValueError(f"Unknown skill: {', '.join(unknown)}. Choose from: {', '.join(names)}")
        names = wanted
    if not Path(root).is_dir():
        raise FileNotFoundError(f"No such folder: {root}")
    done = []
    for a in FOLDERS if agent == "all" else [agent]:
        for name in names:
            target = Path(root) / FOLDERS[a] / name
            target.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(HERE / name / "SKILL.md", target / "SKILL.md")
            done.append(target.as_posix())
    return done
