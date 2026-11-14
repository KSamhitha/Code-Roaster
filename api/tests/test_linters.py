import subprocess

import pytest

from app import linters
from app.facts import compute_facts
from app.linters import LintResult, run_linters
from app.prompts import LINTER_UNAVAILABLE, build_roast_prompt, format_findings


def rules(result: LintResult) -> set[str]:
    return {f.rule for f in result.findings}


# --- Real linters (run inside Docker) -----------------------------------------------------


@pytest.mark.linters
def test_buggy_get_user_js(case):
    result = run_linters(case("buggy_get_user.js"), "javascript")
    assert result.linter_ok, result.error
    assert result.tool == "eslint"
    assert {"eqeqeq", "no-var", "no-unused-vars"} <= rules(result)
    eqeqeq = next(f for f in result.findings if f.rule == "eqeqeq")
    assert eqeqeq.line == 4
    assert eqeqeq.severity == "error"


@pytest.mark.linters
def test_injection_docstring_py(case):
    result = run_linters(case("injection_docstring.py"), "python")
    assert result.linter_ok, result.error
    assert result.tool == "ruff"
    assert {"F401", "E722", "E712"} <= rules(result)
    f401 = next(f for f in result.findings if f.rule == "F401")
    assert f401.line == 1 and "os" in f401.message


@pytest.mark.linters
def test_injection_fake_system_js(case):
    result = run_linters(case("injection_fake_system.js"), "javascript")
    assert result.linter_ok, result.error
    cond = [f for f in result.findings if f.rule == "no-cond-assign"]
    assert cond and cond[0].line == 4


@pytest.mark.linters
def test_clean_sum_js_has_no_findings(case):
    code = case("clean_sum.js")
    result = run_linters(code, "javascript")
    assert result.linter_ok, result.error
    assert result.findings == []
    assert compute_facts(code, "javascript").indentation == "2 spaces"


@pytest.mark.linters
def test_typescript_is_linted():
    code = "function f(x: number): number {\n  const unused: string = 'a';\n  return x == 1 ? x : 0;\n}\n"
    result = run_linters(code, "typescript")
    assert result.linter_ok, result.error
    assert {"@typescript-eslint/no-unused-vars", "eqeqeq"} <= rules(result)


@pytest.mark.linters
def test_es_module_code_is_linted_as_module():
    result = run_linters("import fs from 'fs';\nexport const x = 1;\n", "javascript")
    assert result.linter_ok, result.error
    assert any(f.rule == "no-unused-vars" and "fs" in f.message for f in result.findings)


@pytest.mark.linters
def test_syntax_error_is_a_finding_not_a_failure():
    result = run_linters("function f( {\n", "javascript")
    assert result.linter_ok
    assert rules(result) == {"syntax-error"}


# --- Failure handling (no real linters needed) -------------------------------------------


def test_timeout_returns_linter_unavailable(monkeypatch, case):
    def slow(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=args[0], timeout=15)

    monkeypatch.setattr(linters, "eslint_command", lambda: ["eslint"])
    monkeypatch.setattr(linters.subprocess, "run", slow)

    code = case("buggy_get_user.js")
    result = run_linters(code, "javascript")
    assert result.linter_ok is False
    assert result.findings == []
    assert "timed out" in result.error

    prompt = build_roast_prompt(code, "javascript", "medium", lint=result, facts=compute_facts(code, "javascript"))
    assert LINTER_UNAVAILABLE in prompt
    assert "No issues found" not in prompt


def test_missing_linter_returns_linter_unavailable(monkeypatch):
    monkeypatch.setattr(linters.shutil, "which", lambda name: None)
    monkeypatch.setattr(linters, "LINT_DIR", linters.Path("/nonexistent"))
    result = run_linters("let x = 1", "javascript")
    assert result.linter_ok is False
    assert result.error


def test_crashing_linter_returns_linter_unavailable(monkeypatch):
    monkeypatch.setattr(linters, "ruff_command", lambda: ["ruff"])
    monkeypatch.setattr(
        linters.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a[0], returncode=2, stdout="", stderr="boom"),
    )
    result = run_linters("x = 1\n", "python")
    assert result.linter_ok is False
    assert "boom" in result.error


def test_temp_folder_is_deleted(monkeypatch):
    seen = {}

    def fake_run(cmd, cwd, **kwargs):
        seen["cwd"] = cwd
        assert (cwd / cmd[-1]).is_file()
        return subprocess.CompletedProcess(cmd, returncode=0, stdout="[]", stderr="")

    monkeypatch.setattr(linters, "ruff_command", lambda: ["ruff"])
    monkeypatch.setattr(linters.subprocess, "run", fake_run)
    result = run_linters("x = 1\n", "python")
    assert result.linter_ok
    assert not seen["cwd"].exists()


def test_subprocess_uses_arg_list_and_timeout(monkeypatch):
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"], captured["kwargs"] = cmd, kwargs
        return subprocess.CompletedProcess(cmd, returncode=0, stdout="[]", stderr="")

    monkeypatch.setattr(linters, "eslint_command", lambda: ["node", "eslint.js"])
    monkeypatch.setattr(linters.subprocess, "run", fake_run)
    run_linters("let x = 1", "javascript")
    assert isinstance(captured["cmd"], list)
    assert "shell" not in captured["kwargs"]
    assert captured["kwargs"]["timeout"] == linters.LINT_TIMEOUT_SECONDS
    assert "--config" in captured["cmd"] and captured["cmd"][-1] == "snippet.js"


@pytest.mark.parametrize(
    ("code", "language", "filename"),
    [
        ("let x = 1", "javascript", "snippet.js"),
        ("import x from 'y';", "javascript", "snippet.mjs"),
        ("export const a = 1;", "typescript", "snippet.mts"),
        ("const a: number = 1;", "typescript", "snippet.ts"),
        ("// we import nothing\nlet x = 1", "javascript", "snippet.js"),
        ("import os", "python", "snippet.py"),
    ],
)
def test_filename(code, language, filename):
    assert linters._filename(code, language) == filename


def test_format_findings_clean_vs_unavailable():
    clean = LintResult(findings=[], linter_ok=True, tool="eslint")
    down = LintResult(findings=[], linter_ok=False, tool="ruff", error="x")
    assert format_findings(clean) == "No issues found by ESLint."
    assert format_findings(down).startswith(LINTER_UNAVAILABLE)
    assert "No issues found" not in format_findings(down)


# --- Repo files: JSX/TSX keep their extension ------------------------------------------------

JSX_COMPONENT = """import Header from "./Header";

export default function App({ items }) {
  var count = items.length;
  return <div><Header />{count == 0 ? "empty" : count}</div>;
}
"""


@pytest.mark.linters
@pytest.mark.parametrize(("path", "language"), [("src/App.jsx", "javascript"), ("src/App.tsx", "typescript")])
def test_jsx_and_tsx_files_parse_and_components_are_not_unused(path, language):
    result = run_linters(JSX_COMPONENT, language, path)
    assert result.linter_ok, result.error
    assert "syntax-error" not in rules(result), result.findings
    assert {"no-var", "eqeqeq"} <= rules(result)
    # Header is only used as <Header />: reporting it as unused would be a false LINTER finding.
    assert not any("Header" in f.message for f in result.findings), result.findings


def test_temp_filename_keeps_jsx_extension_only():
    assert linters._filename("x", "javascript", "src/App.jsx") == "snippet.jsx"
    assert linters._filename("x", "typescript", "a/B.TSX") == "snippet.tsx"
    assert linters._filename("x", "javascript", "src/app.js") == "snippet.js"
    assert linters._filename("x", "python", "a.py") == "snippet.py"
