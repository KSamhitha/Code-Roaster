"""Structured roast output: the tool schema sent to Claude and the Pydantic models that validate it.

Pydantic checks shape, types and ranges. Rules that depend on the code or the lint results
(a LINTER issue must match a real finding, a SUSPECTED issue needs a failing input, lines must
exist) are checked in verify.py, which drops bad issues and counts them instead of failing the call.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ROAST_TOOL_NAME = "submit_roast"
MAX_ROAST_WORDS = 150
# What the prompt asks for. Lower than the hard limit so a slightly long roast still passes
# validation instead of costing a retry (Day 3: a 150-word roast needed one).
TARGET_ROAST_WORDS = 120

Source = Literal["linter", "suspected", "opinion"]


def word_count(text: str) -> int:
    return len(text.split())


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Categories(_Strict):
    bugs: int = Field(ge=0, le=10)
    readability: int = Field(ge=0, le=10)
    naming: int = Field(ge=0, le=10)
    best_practices: int = Field(ge=0, le=10)


class Issue(_Strict):
    source: Source
    # Repo roasts: the path of the file the issue is in (verify.py drops paths we didn't send).
    # Single snippets: null (verify.py clears it if the model sets one anyway).
    file: str | None = None
    line: int | None
    rule: str | None
    title: str = Field(min_length=1)
    explanation: str
    failing_input: str | None
    fix: str


class RoastOutput(_Strict):
    roast: str = Field(min_length=1)
    score: int = Field(ge=0, le=10)
    categories: Categories
    issues: list[Issue]

    @field_validator("roast")
    @classmethod
    def roast_max_words(cls, v: str) -> str:
        n = word_count(v)
        if n > MAX_ROAST_WORDS:
            raise ValueError(f"roast is {n} words; the limit is {MAX_ROAST_WORDS}")
        return v


class Verification(BaseModel):
    dropped_invented_linter: int = 0
    dropped_bad_line: int = 0
    dropped_missing_input: int = 0
    # Repo roasts only: the issue names a file that wasn't sent (or no file at all).
    dropped_bad_file: int = 0
    score_inconsistent: bool = False
    # True when no linter or suspected issue survived but categories.bugs is above 2.
    category_inconsistent: bool = False


# JSON schema for the tool. Written by hand (not RoastOutput.model_json_schema()) because strict
# tool use doesn't support numeric/length constraints; ranges are stated in descriptions and
# enforced by the Pydantic models above.
_SCORE_DESC = "Integer 0-10. 0 = spotless, 10 = crime scene."
_NULLABLE_STR = {"type": ["string", "null"]}

ROAST_TOOL = {
    "name": ROAST_TOOL_NAME,
    "description": "Submit the finished code roast. Call this exactly once with the complete review.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["roast", "score", "categories", "issues"],
        "properties": {
            "roast": {
                "type": "string",
                "description": f"The funny part only, about {TARGET_ROAST_WORDS} words "
                f"(hard limit {MAX_ROAST_WORDS}). No fixes here.",
            },
            "score": {"type": "integer", "description": f"Code Crimes score. {_SCORE_DESC}"},
            "categories": {
                "type": "object",
                "additionalProperties": False,
                "required": ["bugs", "readability", "naming", "best_practices"],
                "properties": {
                    name: {"type": "integer", "description": _SCORE_DESC}
                    for name in ("bugs", "readability", "naming", "best_practices")
                },
            },
            "issues": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["source", "file", "line", "rule", "title", "explanation", "failing_input", "fix"],
                    "properties": {
                        "source": {"type": "string", "enum": ["linter", "suspected", "opinion"]},
                        "file": {
                            **_NULLABLE_STR,
                            "description": "Repo roasts: the exact path of the file the issue is in. "
                            "Single snippets: null.",
                        },
                        "line": {
                            "type": ["integer", "null"],
                            "description": "1-based line number (in that file, for repo roasts), or null.",
                        },
                        "rule": {
                            **_NULLABLE_STR,
                            "description": "Required for linter issues: the finding's exact rule id. Else null.",
                        },
                        "title": {"type": "string", "description": "Short title."},
                        "explanation": {"type": "string"},
                        "failing_input": {
                            **_NULLABLE_STR,
                            "description": "Required for suspected issues: the exact call and what happens. "
                            "Else null.",
                        },
                        "fix": {"type": "string"},
                    },
                },
            },
        },
    },
}
