"""Run ESLint (JS/TS) or Ruff (Python) on submitted code and return structured findings.

Never raises for linter problems: a missing, crashing or slow linter yields linter_ok=False
with an error message, so the roast can still go ahead (with the prompt told the linter was
unavailable, not that the code is clean).
"""

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

logger = logging.getLogger("roaster.linters")

LINT_TIMEOUT_SECONDS = float(os.environ.get("LINT_TIMEOUT_SECONDS", "15"))
LINT_DIR = Path(os.environ.get("LINT_DIR", Path(__file__).resolve().parents[1] / "lint"))
MAX_MESSAGE_CHARS = 300

Language = Literal["javascript", "typescript", "python"]
Severity = Literal["error", "warning"]

# Code with import/export is linted as an ES module (.mjs/.mts); everything else as a script,
# so unused top-level functions in a pasted fragment aren't reported. See lint/eslint.config.js.
_ESM_SYNTAX = re.compile(r"^\s*(import\s*[\w{*'\"]|export\s)", re.MULTILINE)


class Finding(BaseModel):
    tool: str
    rule: str
    line: int
    column: int
    message: str
    severity: Severity


class LintResult(BaseModel):
    findings: list[Finding]
    linter_ok: bool
    tool: str
    error: str | None = None


class LinterError(Exception):
    """Internal: the linter could not produce a usable result."""


def run_linters(code: str, language: Language, path: str | None = None) -> LintResult:
    """Lint one snippet or file. `path` (repo files only) lets .jsx/.tsx keep their extension."""
    tool = "ruff" if language == "python" else "eslint"
    start = time.perf_counter()
    try:
        with tempfile.TemporaryDirectory(prefix="roast-lint-") as tmp:
            filename = _filename(code, language, path)
            (Path(tmp) / filename).write_text(code, encoding="utf-8")
            if tool == "eslint":
                findings = _run_eslint(Path(tmp), filename)
            else:
                findings = _run_ruff(Path(tmp), filename)
    except LinterError as e:
        logger.warning("lint_failed tool=%s error=%s", tool, e)
        return LintResult(findings=[], linter_ok=False, tool=tool, error=str(e))
    except Exception as e:  # never let a linter problem break the roast
        logger.warning("lint_failed tool=%s unexpected error: %r", tool, e)
        return LintResult(findings=[], linter_ok=False, tool=tool, error=f"Unexpected linter error: {e}")

    logger.info(
        "lint_ok tool=%s findings=%d latency_ms=%.0f", tool, len(findings), (time.perf_counter() - start) * 1000
    )
    return LintResult(findings=findings, linter_ok=True, tool=tool)


def _filename(code: str, language: Language, path: str | None = None) -> str:
    if language == "python":
        return "snippet.py"
    # JSX only parses in .jsx/.tsx files (see lint/eslint.config.js). The temp name is always
    # "snippet.*": the real path is never used on disk.
    if path is not None and path.lower().endswith((".jsx", ".tsx")):
        return "snippet" + path[-4:].lower()
    is_module = bool(_ESM_SYNTAX.search(code))
    if language == "typescript":
        return "snippet.mts" if is_module else "snippet.ts"
    return "snippet.mjs" if is_module else "snippet.js"


def _run(cmd: list[str], cwd: Path, tool: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=LINT_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as e:
        raise LinterError(f"{tool} timed out after {LINT_TIMEOUT_SECONDS:.0f}s") from e
    except OSError as e:  # e.g. executable vanished or isn't runnable
        raise LinterError(f"Could not start {tool}: {e}") from e


def _parse_json(stdout: str, tool: str):
    try:
        return json.loads(stdout)
    except json.JSONDecodeError as e:
        raise LinterError(f"{tool} returned invalid JSON") from e


def _clip(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_MESSAGE_CHARS else text[: MAX_MESSAGE_CHARS - 1] + "…"


# --- ESLint ------------------------------------------------------------------------------


def eslint_command() -> list[str]:
    node = shutil.which("node")
    if node is None:
        raise LinterError("Node.js is not installed")
    eslint_js = LINT_DIR / "node_modules" / "eslint" / "bin" / "eslint.js"
    if not eslint_js.is_file():
        raise LinterError(f"ESLint is not installed (expected {eslint_js})")
    return [node, str(eslint_js)]


def _run_eslint(cwd: Path, filename: str) -> list[Finding]:
    config = LINT_DIR / "eslint.config.js"
    cmd = [*eslint_command(), "--config", str(config), "--format", "json", "--no-warn-ignored", filename]
    proc = _run(cmd, cwd, "eslint")
    # 0 = clean, 1 = lint errors found, 2 = config/crash.
    if proc.returncode not in (0, 1):
        raise LinterError(f"eslint exited with code {proc.returncode}: {_clip(proc.stderr or proc.stdout)}")
    results = _parse_json(proc.stdout, "eslint")

    findings: list[Finding] = []
    for file_result in results:
        for m in file_result.get("messages", []):
            if "line" not in m:  # file-level notices (e.g. "file ignored") have no location
                continue
            findings.append(
                Finding(
                    tool="eslint",
                    rule=m.get("ruleId") or ("syntax-error" if m.get("fatal") else "unknown"),
                    line=m["line"],
                    column=m.get("column", 1),
                    message=_clip(m.get("message", "")),
                    severity="error" if m.get("severity") == 2 else "warning",
                )
            )
    return findings


# --- Ruff --------------------------------------------------------------------------------


def ruff_command() -> list[str]:
    exe = os.environ.get("RUFF_BIN") or shutil.which("ruff")
    if exe is None:
        # Fall back to the ruff installed next to this interpreter (e.g. an unactivated venv).
        scripts = Path(sys.executable).parent
        candidates = [scripts / "ruff", scripts / "ruff.exe"]
        exe = next((str(c) for c in candidates if c.is_file()), None)
    if exe is None:
        raise LinterError("Ruff is not installed")
    return [exe]


def _run_ruff(cwd: Path, filename: str) -> list[Finding]:
    config = LINT_DIR / "ruff.toml"
    cmd = [*ruff_command(), "check", "--config", str(config), "--output-format", "json", "--no-cache", filename]
    proc = _run(cmd, cwd, "ruff")
    # 0 = clean, 1 = violations found, 2 = config/crash.
    if proc.returncode not in (0, 1):
        raise LinterError(f"ruff exited with code {proc.returncode}: {_clip(proc.stderr or proc.stdout)}")
    results = _parse_json(proc.stdout, "ruff")

    findings: list[Finding] = []
    for m in results:
        location = m.get("location") or {}
        code = m.get("code") or "syntax-error"
        findings.append(
            Finding(
                tool="ruff",
                rule="syntax-error" if code == "invalid-syntax" else code,
                line=location.get("row", 1),
                column=location.get("column", 1),
                message=_clip(m.get("message", "")),
                severity="warning" if m.get("severity") == "warning" else "error",
            )
        )
    return findings
