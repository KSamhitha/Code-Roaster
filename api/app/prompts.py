"""Load prompt templates from /prompts at runtime and fill {{placeholders}}."""

import os
import re
from pathlib import Path

# Repo layout: <root>/api/app/prompts.py -> <root>/prompts. Override with PROMPTS_DIR (e.g. in Docker).
_DEFAULT_DIR = Path(__file__).resolve().parents[2] / "prompts"
_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


def prompts_dir() -> Path:
    return Path(os.environ.get("PROMPTS_DIR", _DEFAULT_DIR))


def load_template(name: str) -> str:
    path = prompts_dir() / f"{name}.md"
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError as e:
        raise RuntimeError(f"Prompt template not found: {path}") from e


def render(template: str, values: dict[str, str]) -> str:
    """Single-pass substitution, so user code containing '{{findings}}' etc. is never re-expanded."""

    def sub(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in values:
            raise KeyError(f"Missing value for prompt placeholder: {key}")
        return values[key]

    return _PLACEHOLDER.sub(sub, template)


def build_roast_prompt(code: str, language: str, level: str, findings: str = "none yet") -> str:
    return render(
        load_template("roast"),
        {"code": code, "language": language, "level": level, "findings": findings},
    )
