import json
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {"host": "127.0.0.1", "port": 8080, "debug": False}


def load_config(path: Path) -> dict[str, Any]:
    """Read a JSON object from `path` and merge it over DEFAULTS.

    A missing file means "use the defaults". Invalid JSON, or JSON that isn't an
    object, raises ValueError naming the file.
    """
    if not path.exists():
        return dict(DEFAULTS)
    with path.open(encoding="utf-8") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError(f"{path}: invalid JSON ({e})") from e
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return {**DEFAULTS, **data}
