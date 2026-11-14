"""Send every eval case to the running API and write a markdown report.

Costs real money (about $0.15 per run with all 7 cases). Only run it on purpose.

Usage (from the repo root, with the API running, e.g. `docker compose up`):
    python api/scripts/run_cases.py
    python api/scripts/run_cases.py --api http://localhost:8000 --level medium --out evals/results/day4.md

Writes to evals/results/latest.md unless --out is given, so dated reports (day3.md) are never
overwritten by accident.

Standard library only, so it runs with any Python 3.10+ without installing anything.
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES_DIR = ROOT / "evals" / "cases"
LANGUAGES = {".js": "javascript", ".ts": "typescript", ".py": "python"}
REQUEST_TIMEOUT_SECONDS = 240
SOURCES = ("linter", "suspected", "opinion")
DROP_KEYS = {
    "dropped_invented_linter": "invented linter",
    "dropped_bad_line": "bad line",
    "dropped_missing_input": "missing input",
}


def post_roast(api: str, code: str, language: str, level: str) -> tuple[int, dict]:
    body = json.dumps({"code": code, "language": language, "level": level}).encode()
    req = urllib.request.Request(f"{api}/roast", data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        try:
            data = json.loads(e.read())
        except ValueError:
            data = {}
        return e.code, data


def run_case(api: str, path: Path, level: str) -> dict:
    language = LANGUAGES[path.suffix]
    print(f"  {path.name} ({language}) ...", end=" ", flush=True)
    start = time.perf_counter()
    try:
        status, data = post_roast(api, path.read_text(encoding="utf-8"), language, level)
    except (urllib.error.URLError, TimeoutError) as e:
        status, data = 0, {"error": f"request failed: {e}"}
    seconds = time.perf_counter() - start
    if status != 200:
        error = data.get("error") or data.get("detail") or f"HTTP {status}"
        print(f"FAILED ({error})")
        return {"file": path.name, "error": f"HTTP {status}: {error}"}
    print(f"score {data['score']}, {seconds:.0f}s")
    return {"file": path.name, "data": data}


def drops_cell(verification: dict) -> str:
    parts = [f"{label} {verification[key]}" for key, label in DROP_KEYS.items() if verification[key]]
    total = sum(verification[key] for key in DROP_KEYS)
    return f"{total} ({', '.join(parts)})" if parts else "0"


def fmt_cost(cost: float | None) -> str:
    return "unknown" if cost is None else f"${cost:.4f}"


def render(results: list[dict], level: str, api: str) -> str:
    lines = [
        "# Eval results",
        "",
        f"Generated {time.strftime('%Y-%m-%d %H:%M')} by `api/scripts/run_cases.py` (level: {level}, API: {api}).",
        "Score: Code Crimes, 0 = spotless, 10 = crime scene. Issue counts are after verification.",
        "",
        "| File | Score | Score fits guide | Bugs category fits | Linter | Suspected | Opinion | Verification drops "
        "| Roast words | Model | Cost |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in results:
        if "error" in r:
            lines.append(f"| `{r['file']}` | error | | | | | | | | | {r['error']} |")
            continue
        d = r["data"]
        counts = {s: sum(1 for i in d["issues"] if i["source"] == s) for s in SOURCES}
        model = d["model"] + (" (fallback)" if d["served_by_fallback"] else "")
        fits = "no" if d["verification"]["score_inconsistent"] else "yes"
        bugs_fit = "no" if d["verification"].get("category_inconsistent") else "yes"
        lines.append(
            f"| `{r['file']}` | {d['score']}/10 | {fits} | {bugs_fit} | {counts['linter']} | {counts['suspected']} "
            f"| {counts['opinion']} | {drops_cell(d['verification'])} | {len(d['roast'].split())} "
            f"| {model} | {fmt_cost(d['usage']['cost_usd'])} |"
        )

    lines += ["", f"Total cost: {fmt_cost(total_cost(results))}", ""]

    for r in results:
        lines += [f"## `{r['file']}`", ""]
        if "error" in r:
            lines += [f"Error: {r['error']}", ""]
            continue
        d = r["data"]
        c = d["categories"]
        lines += [
            f"**Code Crimes: {d['score']}/10** (bugs {c['bugs']}, readability {c['readability']}, "
            f"naming {c['naming']}, best practices {c['best_practices']}; attempts: {d['usage']['attempts']})",
            "",
            *[f"> {line}" if line else ">" for line in d["roast"].splitlines()],
            "",
        ]
        if not d["issues"]:
            lines += ["No issues.", ""]
        for i in d["issues"]:
            where = f"line {i['line']}" if i["line"] is not None else "no line"
            rule = f" `{i['rule']}`" if i["rule"] else ""
            lines.append(f"- **{i['source'].upper()}**, {where}{rule}: **{i['title']}**. {i['explanation']}")
            if i["failing_input"]:
                lines.append(f"  - Failing input: `{i['failing_input']}`")
            lines.append(f"  - Fix: {i['fix']}")
        lines.append("")
    return "\n".join(lines)


def total_cost(results: list[dict]) -> float | None:
    costs = [r["data"]["usage"]["cost_usd"] for r in results if "data" in r]
    return None if None in costs else sum(costs)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--level", default="medium", choices=["mild", "medium", "savage"])
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "evals" / "results" / "latest.md",
        help="Markdown report path (default: evals/results/latest.md)",
    )
    args = parser.parse_args()
    api = args.api.rstrip("/")

    cases = sorted(p for p in CASES_DIR.iterdir() if p.suffix in LANGUAGES)
    if not cases:
        print(f"No cases found in {CASES_DIR}", file=sys.stderr)
        return 1
    print(f"Running {len(cases)} cases against {api} at level {args.level}:")
    results = [run_case(api, p, args.level) for p in cases]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    # newline="\n": LF on every OS (Python would write CRLF on Windows).
    args.out.write_text(render(results, args.level, api), encoding="utf-8", newline="\n")
    failed = sum(1 for r in results if "error" in r)
    print(f"\nWrote {args.out}")
    print(f"Total cost: {fmt_cost(total_cost(results))}" + (f" ({failed} case(s) failed)" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
