"""Check the model's structured roast against the real lint findings and code facts.

Never trust the model silently: issues that can't be backed up are dropped (and counted),
and a score that breaks the scoring guide is flagged (but not changed).
"""

import logging

from app.linters import Finding
from app.schemas import Issue, RoastOutput, Verification

logger = logging.getLogger("roaster.verify")


def verify(output: RoastOutput, findings: list[Finding], line_count: int) -> tuple[RoastOutput, Verification]:
    """Return (output with only verifiable issues, verification counts)."""
    real = {(f.rule, f.line) for f in findings}
    v = Verification()
    kept: list[Issue] = []

    for issue in output.issues:
        reason = _drop_reason(issue, real, line_count)
        if reason is None:
            kept.append(issue)
            continue
        setattr(v, f"dropped_{reason}", getattr(v, f"dropped_{reason}") + 1)
        logger.warning(
            "verify_drop reason=%s source=%s line=%s rule=%s title=%r",
            reason,
            issue.source,
            issue.line,
            issue.rule,
            issue.title,
        )

    v.score_inconsistent = not score_fits_guide(output.score, kept)
    if v.score_inconsistent:
        sources = sorted({i.source for i in kept})
        logger.warning("verify_score_inconsistent score=%d kept_sources=%s", output.score, sources)

    return output.model_copy(update={"issues": kept}), v


def _drop_reason(issue: Issue, real: set[tuple[str, int]], line_count: int) -> str | None:
    # Line range first: a line that doesn't exist is the most basic failure.
    if issue.line is not None and not 1 <= issue.line <= line_count:
        return "bad_line"
    if issue.source == "linter" and (issue.rule, issue.line) not in real:
        return "invented_linter"
    if issue.source == "suspected" and not (issue.failing_input or "").strip():
        return "missing_input"
    return None


def score_fits_guide(score: int, issues: list[Issue]) -> bool:
    """Scoring guide from prompts/roast.md, applied to the issues that survived verification.

    - any suspected issue (a crash or wrong result): 5 or higher
    - linter issues only: 2-6
    - no linter or suspected issues: 0-3
    """
    sources = {i.source for i in issues}
    if "suspected" in sources:
        return score >= 5
    if "linter" in sources:
        return 2 <= score <= 6
    return score <= 3
