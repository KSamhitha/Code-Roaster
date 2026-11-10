"""Facts about the code's shape, computed here so the model never has to guess them.

These are the only formatting facts the roast prompt allows the model to state.
"""

import re
from collections import Counter

from pydantic import BaseModel


class CodeFacts(BaseModel):
    line_count: int
    char_count: int
    # "tabs", "N spaces", or "none" when no line is indented.
    indentation: str
    # True if tabs and spaces are both used for indentation.
    mixed_indentation: bool
    # JS/TS only (None for Python): "always", "never", "mixed", or "n/a" (no statement lines).
    semicolons: str | None
    statement_lines: int | None
    statement_lines_with_semicolon: int | None


def compute_facts(code: str, language: str) -> CodeFacts:
    lines = code.splitlines()
    indentation, mixed = _indentation(lines)
    semicolons = statements = with_semi = None
    if language in ("javascript", "typescript"):
        statements, with_semi = _semicolon_counts(lines)
        if statements == 0:
            semicolons = "n/a"
        elif with_semi == statements:
            semicolons = "always"
        elif with_semi == 0:
            semicolons = "never"
        else:
            semicolons = "mixed"
    return CodeFacts(
        line_count=len(lines),
        char_count=len(code),
        indentation=indentation,
        mixed_indentation=mixed,
        semicolons=semicolons,
        statement_lines=statements,
        statement_lines_with_semicolon=with_semi,
    )


def _indentation(lines: list[str]) -> tuple[str, bool]:
    """Detect the indent unit from the most common step between consecutive indent levels.

    Using steps (not raw widths) means deeply nested 2-space code still reads as "2 spaces"
    even if most lines sit at 4 or 6 spaces.
    """
    tab_lines = space_lines = 0
    steps: Counter[int] = Counter()
    previous = 0
    for line in lines:
        if not line.strip():
            continue
        leading = line[: len(line) - len(line.lstrip(" \t"))]
        if leading.startswith("\t"):
            tab_lines += 1
            continue
        width = len(leading)
        if width:
            space_lines += 1
        if width > previous:
            steps[width - previous] += 1
        previous = width

    mixed = tab_lines > 0 and space_lines > 0
    if tab_lines == 0 and space_lines == 0:
        return "none", False
    if tab_lines > space_lines:
        return "tabs", mixed
    # Most common step; ties go to the smaller step.
    unit = min(steps, key=lambda s: (-steps[s], s))
    return f"{unit} space" + ("" if unit == 1 else "s"), mixed


_COMMENT_START = ("//", "/*", "*")
_BLOCK_HEADER = re.compile(r"^(}\s*)?(if|for|while|else|switch|function|class|try|catch|finally|do)\b")
# A line that ends like a complete statement: identifier, literal, closing paren/bracket or quote.
_STATEMENT_END = re.compile(r"[\w$)\]'\"`]$")


def _semicolon_counts(lines: list[str]) -> tuple[int, int]:
    """Count lines that look like the end of a statement, and how many end with ';'.

    Heuristic: skips blank lines, comments, lines ending in braces/commas/operators
    (continuations and block openers) and control-flow headers like `if (x)`.
    """
    statements = with_semi = 0
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith(_COMMENT_START):
            continue
        line = re.sub(r"\s*//.*$", "", line)  # trailing comment (rough: ignores '//' in strings)
        if line.endswith(";"):
            statements += 1
            with_semi += 1
        elif _STATEMENT_END.search(line) and not _BLOCK_HEADER.match(line):
            statements += 1
    return statements, with_semi


def format_facts(facts: CodeFacts) -> str:
    rows = [
        f"- Lines: {facts.line_count}",
        f"- Characters: {facts.char_count}",
        f"- Indentation: {facts.indentation}" + (" (tabs and spaces are mixed)" if facts.mixed_indentation else ""),
    ]
    if facts.semicolons is not None:
        if facts.semicolons == "n/a":
            rows.append("- Semicolons: no statement lines found")
        else:
            rows.append(
                f"- Semicolons at end of statements: {facts.semicolons} "
                f"({facts.statement_lines_with_semicolon} of {facts.statement_lines} statement lines)"
            )
    return "\n".join(rows)
