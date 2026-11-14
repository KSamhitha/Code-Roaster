"""Fetch a small, representative set of source files from a public GitHub repo.

Security rules:
- The user's URL is only ever PARSED, never fetched. Owner and repo come out of a strict regex,
  and every request goes to a URL we build ourselves on https://api.github.com.
- Redirects are not followed, so a response can't send us to another host.
- GITHUB_TOKEN (optional) is only used for read-only API calls and never logged.
- Private repos are refused even if the token could read them: we don't roast or store private code.
"""

import asyncio
import base64
import binascii
import logging
import os
import posixpath
import re
from collections import Counter
from dataclasses import dataclass, field
from urllib.parse import quote

import httpx

logger = logging.getLogger("roaster.github")

API_BASE = "https://api.github.com"
GITHUB_TIMEOUT_SECONDS = float(os.environ.get("GITHUB_TIMEOUT_SECONDS", "10"))

MAX_FILES = 8
MAX_FILE_BYTES = 15 * 1024
MAX_TOTAL_BYTES = 40 * 1024
MAX_URL_CHARS = 300

LANGUAGES = {".js": "javascript", ".jsx": "javascript", ".ts": "typescript", ".tsx": "typescript", ".py": "python"}
SKIP_DIRS = {"node_modules", "dist", "build", ".next", "venv", ".venv", "__pycache__", "vendor", "coverage"}
TEST_DIRS = {"test", "tests", "__tests__"}
PREFERRED_NAMES = {"index", "main", "app", "server", "api"}

# Paths go into the prompt inside <file path="...">; anything outside this set is skipped so a
# file name can't smuggle quotes or tags into it.
_SAFE_PATH = re.compile(r"^[A-Za-z0-9_.\-/ ]+$")
_NAME = r"[A-Za-z0-9_.-]+"
_REPO_URL = re.compile(
    rf"^https://github\.com/(?P<owner>{_NAME})/(?P<repo>{_NAME})(?:/tree/(?P<branch>[A-Za-z0-9_./-]+?))?/?$"
)
# app.test.js, app.spec.ts, test_app.py, app_test.py, and files named test/tests/spec (e.g. a root test.js).
_TEST_FILE = re.compile(r"(\.(test|spec)\.[^/]+$)|(^test_[^/]*\.py$)|(_test\.py$)|(^(test|tests|spec)\.[^.]+$)")


class GitHubError(Exception):
    """Raised for any failure fetching the repo. `status_code` is what the API should return."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class RepoRef:
    owner: str
    repo: str
    branch: str | None = None

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.repo}"

    @property
    def url(self) -> str:
        return f"https://github.com/{self.owner}/{self.repo}"


def parse_repo_url(url: str) -> RepoRef:
    """Parse https://github.com/{owner}/{repo}[.git][/tree/{branch}][/]. Raises ValueError otherwise."""
    if not isinstance(url, str) or not url.strip() or len(url) > MAX_URL_CHARS:
        raise ValueError("Enter a GitHub repo URL like https://github.com/owner/repo.")
    m = _REPO_URL.match(url.strip())
    if m is None:
        raise ValueError("Only https://github.com/{owner}/{repo} URLs are supported.")
    owner, repo, branch = m["owner"], m["repo"], m["branch"]
    if repo.endswith(".git") and branch is None:
        repo = repo[: -len(".git")]
    for part in (owner, repo):
        if not part or set(part) == {"."}:
            raise ValueError("Invalid owner or repo name.")
    if ".." in owner or ".." in repo:
        raise ValueError("Invalid owner or repo name.")
    if branch is not None:
        segments = branch.split("/")
        if any(s in ("", ".", "..") for s in segments) or ".." in branch:
            raise ValueError("Invalid branch name.")
    return RepoRef(owner=owner, repo=repo, branch=branch)


# --- File selection (pure; no network) ------------------------------------------------------


@dataclass
class TreeFile:
    path: str
    size: int
    sha: str


@dataclass
class Selection:
    chosen: list[TreeFile]
    skipped: dict[str, int] = field(default_factory=dict)


def skip_reason(path: str, size: int) -> str | None:
    """Why a single file is never eligible, or None if it is."""
    name = posixpath.basename(path)
    ext = posixpath.splitext(name)[1].lower()
    dirs = path.split("/")[:-1]
    if ext not in LANGUAGES:
        return "unsupported_type"
    if any(d in SKIP_DIRS for d in dirs):
        return "excluded_dir"
    if any(d in TEST_DIRS for d in dirs) or _TEST_FILE.search(name):
        return "test"
    if name.lower().endswith(".min.js"):
        return "minified"
    if not _SAFE_PATH.match(path) or ".." in path.split("/"):
        return "unsafe_path"
    if size == 0:
        return "empty"
    if size > MAX_FILE_BYTES:
        return "too_large"
    return None


def _rank(f: TreeFile) -> tuple:
    stem = posixpath.splitext(posixpath.basename(f.path))[0].lower()
    # Preferred names first, then larger files, then path for a stable order.
    return (stem not in PREFERRED_NAMES, -f.size, f.path)


def select_files(entries: list[TreeFile]) -> Selection:
    """Pick up to MAX_FILES files totalling at most MAX_TOTAL_BYTES; count everything else by reason."""
    skipped: Counter[str] = Counter()
    eligible: list[TreeFile] = []
    for f in entries:
        reason = skip_reason(f.path, f.size)
        if reason:
            skipped[reason] += 1
        else:
            eligible.append(f)

    chosen: list[TreeFile] = []
    total = 0
    for f in sorted(eligible, key=_rank):
        if len(chosen) >= MAX_FILES:
            skipped["over_file_limit"] += 1
        elif total + f.size > MAX_TOTAL_BYTES:
            skipped["over_size_limit"] += 1
        else:
            chosen.append(f)
            total += f.size
    return Selection(chosen=chosen, skipped=dict(skipped))


# --- GitHub API -------------------------------------------------------------------------------


@dataclass
class RepoFile:
    path: str
    language: str
    code: str


@dataclass
class RepoSnapshot:
    ref: RepoRef
    branch: str
    files: list[RepoFile]
    skipped: dict[str, int]
    tree_truncated: bool


def _headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "code-roaster-api",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def make_client() -> httpx.AsyncClient:
    """Separate function so tests can swap in a mock transport."""
    return httpx.AsyncClient(
        base_url=API_BASE, headers=_headers(), timeout=GITHUB_TIMEOUT_SECONDS, follow_redirects=False
    )


def _is_rate_limited(resp: httpx.Response) -> bool:
    if resp.status_code == 429:
        return True
    if resp.status_code == 403:
        if resp.headers.get("x-ratelimit-remaining") == "0":
            return True
        try:
            message = str(resp.json().get("message", ""))
        except ValueError:
            message = ""
        return "rate limit" in message.lower()
    return False


async def _get_json(client: httpx.AsyncClient, path: str, ref: RepoRef, resp: httpx.Response | None = None) -> dict:
    """GET `path` (or check an already-received `resp`) and map errors to GitHubError."""
    if resp is None:
        try:
            resp = await client.get(path)
        except httpx.TimeoutException as e:
            raise GitHubError(f"GitHub didn't answer within {GITHUB_TIMEOUT_SECONDS:.0f}s. Try again.", 504) from e
        except httpx.HTTPError as e:
            raise GitHubError("Could not reach GitHub.", 502) from e

    logger.info("github_call path=%s status=%d", path, resp.status_code)
    if resp.status_code == 200:
        try:
            return resp.json()
        except ValueError as e:
            raise GitHubError("GitHub returned an invalid response.", 502) from e
    if _is_rate_limited(resp):
        raise GitHubError("GitHub rate limit reached. Try again in a few minutes.", 503)
    if resp.status_code in (404, 451):
        raise GitHubError(f"Repo {ref.full_name} was not found, or it is private. Only public repos can be roasted.", 404)
    if resp.status_code in (301, 302, 307, 308):
        raise GitHubError(f"Repo {ref.full_name} has moved. Use its new GitHub URL.", 404)
    if resp.status_code == 401:
        raise GitHubError("GitHub rejected the server's token. Check GITHUB_TOKEN.", 502)
    if resp.status_code == 409:  # empty repository
        raise GitHubError(f"Repo {ref.full_name} is empty.", 422)
    raise GitHubError(f"GitHub error ({resp.status_code}).", 502)


# A renamed or transferred repo answers 301 with a Location like this. It's the only redirect we
# follow, and only by rebuilding the URL ourselves from the numeric id.
_MOVED_LOCATION = re.compile(r"^https://api\.github\.com/repositories/(?P<id>\d{1,20})$")
_FULL_NAME = re.compile(rf"^(?P<owner>{_NAME})/(?P<repo>{_NAME})$")


async def _repo_meta(client: httpx.AsyncClient, ref: RepoRef) -> tuple[RepoRef, dict]:
    """Repo metadata, following one rename/transfer redirect. Returns the (possibly new) ref."""
    path = f"/repos/{quote(ref.owner, safe='')}/{quote(ref.repo, safe='')}"
    try:
        resp = await client.get(path)
    except httpx.TimeoutException as e:
        raise GitHubError(f"GitHub didn't answer within {GITHUB_TIMEOUT_SECONDS:.0f}s. Try again.", 504) from e
    except httpx.HTTPError as e:
        raise GitHubError("Could not reach GitHub.", 502) from e
    if resp.status_code != 301:
        return ref, await _get_json(client, path, ref, resp)

    moved = _MOVED_LOCATION.match(resp.headers.get("location", ""))
    if moved is None:
        raise GitHubError(f"Repo {ref.full_name} has moved. Use its new GitHub URL.", 404)
    meta = await _get_json(client, f"/repositories/{moved['id']}", ref)
    name = _FULL_NAME.match(str(meta.get("full_name", "")))
    if name is None or ".." in name["owner"] or ".." in name["repo"]:
        raise GitHubError(f"Repo {ref.full_name} has moved. Use its new GitHub URL.", 404)
    new_ref = RepoRef(owner=name["owner"], repo=name["repo"], branch=ref.branch)
    logger.info("github_repo_moved from=%s to=%s", ref.full_name, new_ref.full_name)
    return new_ref, meta


async def fetch_repo(ref: RepoRef) -> RepoSnapshot:
    """Repo metadata -> branch -> recursive tree -> chosen blobs. Raises GitHubError.

    The snapshot's ref is the repo's current name if it was renamed or transferred.
    """
    async with make_client() as client:
        ref, meta = await _repo_meta(client, ref)
        o, r = quote(ref.owner, safe=""), quote(ref.repo, safe="")
        if meta.get("private") or meta.get("visibility", "public") != "public":
            raise GitHubError(
                f"Repo {ref.full_name} was not found, or it is private. Only public repos can be roasted.", 404
            )
        branch = ref.branch or meta.get("default_branch")
        if not branch:
            raise GitHubError(f"Repo {ref.full_name} is empty.", 422)

        try:
            branch_info = await _get_json(client, f"/repos/{o}/{r}/branches/{quote(branch, safe='/')}", ref)
        except GitHubError as e:
            if e.status_code == 404:
                raise GitHubError(f"Branch {branch!r} was not found in {ref.full_name}.", 404) from e
            raise
        try:
            tree_sha = branch_info["commit"]["commit"]["tree"]["sha"]
        except (KeyError, TypeError) as e:
            raise GitHubError("GitHub returned an unexpected branch response.", 502) from e

        tree = await _get_json(client, f"/repos/{o}/{r}/git/trees/{quote(tree_sha, safe='')}?recursive=1", ref)
        entries = [
            TreeFile(path=e["path"], size=int(e.get("size") or 0), sha=e["sha"])
            for e in tree.get("tree", [])
            if e.get("type") == "blob" and isinstance(e.get("path"), str) and isinstance(e.get("sha"), str)
        ]
        selection = select_files(entries)
        if not selection.chosen:
            raise GitHubError(
                f"No roastable files in {ref.full_name}: need .js, .jsx, .ts, .tsx or .py files under 15 KB "
                "outside tests and build folders.",
                422,
            )

        blobs = await asyncio.gather(*(_get_json(client, f"/repos/{o}/{r}/git/blobs/{quote(f.sha, safe='')}", ref) for f in selection.chosen))

    skipped = dict(selection.skipped)
    files: list[RepoFile] = []
    for f, blob in zip(selection.chosen, blobs, strict=True):
        code = _decode_blob(blob)
        if code is None:
            skipped["not_text"] = skipped.get("not_text", 0) + 1
            continue
        ext = posixpath.splitext(f.path)[1].lower()
        files.append(RepoFile(path=f.path, language=LANGUAGES[ext], code=code))

    if not files:
        raise GitHubError(f"No readable text files in {ref.full_name}.", 422)
    total = sum(len(f.code.encode("utf-8")) for f in files)
    if total > MAX_TOTAL_BYTES:
        # Selection uses GitHub's sizes; this guards against them being wrong. Never truncate.
        raise GitHubError(f"The selected files are {total:,} bytes; the limit is {MAX_TOTAL_BYTES:,}.", 413)

    logger.info(
        "github_repo repo=%s branch=%s files=%d bytes=%d skipped=%s truncated=%s",
        ref.full_name,
        branch,
        len(files),
        total,
        skipped,
        bool(tree.get("truncated")),
    )
    return RepoSnapshot(
        ref=ref, branch=branch, files=files, skipped=skipped, tree_truncated=bool(tree.get("truncated"))
    )


def _decode_blob(blob: dict) -> str | None:
    if blob.get("encoding") != "base64":
        return None
    try:
        raw = base64.b64decode(blob.get("content", ""), validate=False)
        text = raw.decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return None
    return None if "\x00" in text else text
