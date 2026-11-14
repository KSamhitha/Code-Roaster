"""Load prompt templates from /prompts at runtime and fill {{placeholders}}."""

import os
import re
from dataclasses import dataclass
from pathlib import Path

from app.facts import CodeFacts, format_facts
from app.linters import LintResult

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


LINTER_UNAVAILABLE = "Linter unavailable for this request"
TOOL_NAMES = {"eslint": "ESLint", "ruff": "Ruff"}


def format_findings(lint: LintResult) -> str:
    """Render lint results for the prompt. Never says "no issues" when the linter didn't run."""
    tool = TOOL_NAMES.get(lint.tool, lint.tool)
    if not lint.linter_ok:
        return (
            f"{LINTER_UNAVAILABLE} ({tool} could not run). "
            "This does NOT mean the code is clean: there are no LINTER-level findings, "
            "so report problems only as SUSPECTED (with line, failing input and result) or OPINION."
        )
    if not lint.findings:
        return f"No issues found by {tool}."
    return "\n".join(
        f"- line {f.line}, col {f.column}: [{f.rule}] {f.message} ({tool} {f.severity})"
        for f in sorted(lint.findings, key=lambda f: (f.line, f.column))
    )


def build_roast_prompt(code: str, language: str, level: str, lint: LintResult, facts: CodeFacts) -> str:
    return render(
        load_template("roast"),
        {
            "code": code,
            "language": language,
            "level": level,
            "findings": format_findings(lint),
            "facts": format_facts(facts),
            # Shared with roast_repo.md. Inserted as plain text (render is single-pass).
            "rules": load_template("roast_rules").strip(),
        },
    )


@dataclass
class PromptFile:
    path: str
    language: str
    code: str
    lint: LintResult
    facts: CodeFacts


def format_repo_file(f: PromptFile) -> str:
    return "\n".join(
        [
            f'<file path="{f.path}" language="{f.language}">',
            "Code facts:",
            format_facts(f.facts),
            "Static analysis findings:",
            format_findings(f.lint),
            "<code>",
            f.code.rstrip("\n"),
            "</code>",
            "</file>",
        ]
    )


def build_repo_prompt(repo: str, branch: str, level: str, files: list[PromptFile]) -> str:
    """`repo` and file paths must already be validated (app/github.py allows a safe charset only)."""
    return render(
        load_template("roast_repo"),
        {
            "repo": repo,
            "branch": branch,
            "level": level,
            "file_count": str(len(files)),
            "file_list": "\n".join(f"- {f.path} ({f.language}, {f.facts.line_count} lines)" for f in files),
            "rules": load_template("roast_rules").strip(),
            "files": "\n\n".join(format_repo_file(f) for f in files),
        },
    )
