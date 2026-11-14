import asyncio
import base64

import httpx
import pytest

from app import github
from app.github import MAX_FILE_BYTES, MAX_FILES, MAX_TOTAL_BYTES, GitHubError, RepoRef, TreeFile, parse_repo_url, select_files

# --- URL parsing ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/octo/hello", RepoRef("octo", "hello")),
        ("https://github.com/octo/hello/", RepoRef("octo", "hello")),
        ("https://github.com/octo/hello.git", RepoRef("octo", "hello")),
        ("https://github.com/octo/hello/tree/dev", RepoRef("octo", "hello", "dev")),
        ("https://github.com/octo/hello/tree/feature/x/", RepoRef("octo", "hello", "feature/x")),
        ("https://github.com/my-org_1/repo.name-2", RepoRef("my-org_1", "repo.name-2")),
        ("  https://github.com/octo/hello  ", RepoRef("octo", "hello")),
    ],
)
def test_valid_repo_urls_are_accepted(url, expected):
    assert parse_repo_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "",
        "   ",
        "https://gitlab.com/a/b",
        "http://localhost",
        "http://localhost:8000/a/b",
        "https://github.com.evil.com/a/b",
        "git@github.com:a/b.git",
        "https://github.com/a/../b",
        "https://github.com/../a/b",
        "https://github.com/a/..",
        "https://github.com/a/b/tree/../../etc",
        "https://github.com/a/b/tree/x/../y",
        "http://github.com/a/b",
        "https://127.0.0.1/a/b",
        "https://github.com/a",
        "https://github.com/a/b/blob/main/x.py",
        "https://github.com/a/b?x=1",
        "https://github.com/a/b#readme",
        "https://user:pw@github.com/a/b",
        "https://github.com:443/a/b",
        "https://github.com/a%2F../b",
        "https://github.com/" + "a" * 400 + "/b",
    ],
)
def test_other_urls_are_rejected(url):
    with pytest.raises(ValueError):
        parse_repo_url(url)


# --- file selection ---------------------------------------------------------------------------


def tf(path, size=1000):
    return TreeFile(path=path, size=size, sha=f"sha-{path}")


def test_selection_skips_vendor_tests_minified_and_large_files():
    entries = [
        tf("src/index.js"),
        tf("node_modules/lodash/index.js"),
        tf("web/.next/server.js"),
        tf("dist/bundle.js"),
        tf("venv/lib/site.py"),
        tf("tests/test_app.py"),
        tf("src/__tests__/app.js"),
        tf("src/app.test.ts"),
        tf("src/app.spec.jsx"),
        tf("app/test_utils.py"),
        tf("test.js"),
        tf("src/tests.py"),
        tf("public/jquery.min.js"),
        tf("src/huge.py", MAX_FILE_BYTES + 1),
        tf("README.md"),
        tf("src/weird\"name.js"),
    ]
    sel = select_files(entries)
    assert [f.path for f in sel.chosen] == ["src/index.js"]
    assert sel.skipped == {
        "excluded_dir": 4,
        "test": 7,
        "minified": 1,
        "too_large": 1,
        "unsupported_type": 1,
        "unsafe_path": 1,
    }


def test_names_that_only_contain_test_are_kept():
    sel = select_files([tf("src/contest.js"), tf("latest.py"), tf("testing_utils.ts")])
    assert sel.skipped == {}


def test_selection_caps_file_count():
    entries = [tf(f"src/mod{i}.py", 100) for i in range(12)]
    sel = select_files(entries)
    assert len(sel.chosen) == MAX_FILES
    assert sel.skipped == {"over_file_limit": 4}


def test_selection_caps_total_size():
    entries = [tf(f"src/mod{i}.py", 14 * 1024) for i in range(5)]
    sel = select_files(entries)
    assert sum(f.size for f in sel.chosen) <= MAX_TOTAL_BYTES
    assert len(sel.chosen) == 2  # 3 x 14 KB would be 42 KB
    assert sel.skipped == {"over_size_limit": 3}


def test_selection_fills_remaining_space_with_smaller_files():
    entries = [tf("a.py", 14 * 1024), tf("b.py", 14 * 1024), tf("c.py", 14 * 1024), tf("d.py", 1024)]
    sel = select_files(entries)
    assert [f.path for f in sel.chosen] == ["a.py", "b.py", "d.py"]


def test_selection_prefers_entry_point_names_then_larger_files():
    entries = [
        tf("src/utils.js", 9000),
        tf("src/helpers.ts", 5000),
        tf("src/server.ts", 300),
        tf("main.py", 200),
        tf("src/App.tsx", 100),
    ]
    sel = select_files(entries)
    assert [f.path for f in sel.chosen] == ["src/server.ts", "main.py", "src/App.tsx", "src/utils.js", "src/helpers.ts"]


# --- GitHub API (mocked transport) -----------------------------------------------------------

REF = RepoRef("octo", "hello")


def b64(text: str) -> str:
    return base64.b64encode(text.encode()).decode()


def github_api(overrides=None, tree=None):
    """A fake api.github.com. `overrides` maps a path to an httpx.Response."""
    tree = tree or [
        {"path": "index.js", "type": "blob", "size": 20, "sha": "blob1"},
        {"path": "tests/test_x.py", "type": "blob", "size": 20, "sha": "blob2"},
        {"path": "src", "type": "tree", "sha": "t2"},
    ]
    routes = {
        "/repos/octo/hello": httpx.Response(200, json={"private": False, "visibility": "public", "default_branch": "main"}),
        "/repos/octo/hello/branches/main": httpx.Response(200, json={"commit": {"commit": {"tree": {"sha": "tree1"}}}}),
        "/repos/octo/hello/git/trees/tree1": httpx.Response(200, json={"tree": tree, "truncated": False}),
        "/repos/octo/hello/git/blobs/blob1": httpx.Response(200, json={"encoding": "base64", "content": b64("var x = 1;\n")}),
    }
    routes.update(overrides or {})
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        assert request.url.host == "api.github.com"
        return routes.get(request.url.path, httpx.Response(404, json={"message": "Not Found"}))

    return handler, seen


@pytest.fixture
def fake_github(monkeypatch):
    def install(overrides=None, tree=None):
        handler, seen = github_api(overrides, tree)
        monkeypatch.setattr(
            github,
            "make_client",
            lambda: httpx.AsyncClient(base_url=github.API_BASE, headers=github._headers(), transport=httpx.MockTransport(handler)),
        )
        return seen

    return install


def test_fetch_repo_happy_path(fake_github, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_test")
    seen = fake_github()
    snap = asyncio.run(github.fetch_repo(REF))
    assert snap.branch == "main"
    assert [(f.path, f.language, f.code) for f in snap.files] == [("index.js", "javascript", "var x = 1;\n")]
    assert snap.skipped == {"test": 1}
    assert all(r.headers["authorization"] == "Bearer ghp_test" for r in seen)
    assert all(r.method == "GET" for r in seen)


def test_github_404_becomes_404(fake_github):
    fake_github({"/repos/octo/hello": httpx.Response(404, json={"message": "Not Found"})})
    with pytest.raises(GitHubError) as e:
        asyncio.run(github.fetch_repo(REF))
    assert e.value.status_code == 404
    assert "not found, or it is private" in e.value.message


def test_private_repo_is_refused_as_404(fake_github):
    fake_github({"/repos/octo/hello": httpx.Response(200, json={"private": True, "default_branch": "main"})})
    with pytest.raises(GitHubError) as e:
        asyncio.run(github.fetch_repo(REF))
    assert e.value.status_code == 404


@pytest.mark.parametrize(
    "resp",
    [
        httpx.Response(403, headers={"x-ratelimit-remaining": "0"}, json={"message": "API rate limit exceeded"}),
        httpx.Response(429, json={"message": "Too many requests"}),
        httpx.Response(403, json={"message": "You have exceeded a secondary rate limit."}),
    ],
)
def test_github_rate_limit_becomes_503(fake_github, resp):
    fake_github({"/repos/octo/hello": resp})
    with pytest.raises(GitHubError) as e:
        asyncio.run(github.fetch_repo(REF))
    assert e.value.status_code == 503
    assert "rate limit" in e.value.message


def test_github_timeout_becomes_504(monkeypatch):
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    monkeypatch.setattr(
        github, "make_client", lambda: httpx.AsyncClient(base_url=github.API_BASE, transport=httpx.MockTransport(handler))
    )
    with pytest.raises(GitHubError) as e:
        asyncio.run(github.fetch_repo(REF))
    assert e.value.status_code == 504


def test_redirect_is_not_followed(fake_github):
    seen = fake_github({"/repos/octo/hello": httpx.Response(301, headers={"location": "http://169.254.169.254/"})})
    with pytest.raises(GitHubError) as e:
        asyncio.run(github.fetch_repo(REF))
    assert e.value.status_code == 404
    assert len(seen) == 1


def test_renamed_repo_is_followed_by_numeric_id_only(fake_github):
    moved = httpx.Response(301, headers={"location": "https://api.github.com/repositories/42"}, json={})
    new_meta = {"full_name": "newowner/hello", "private": False, "visibility": "public", "default_branch": "main"}
    seen = fake_github(
        {
            "/repos/octo/hello": moved,
            "/repositories/42": httpx.Response(200, json=new_meta),
            "/repos/newowner/hello/branches/main": httpx.Response(200, json={"commit": {"commit": {"tree": {"sha": "tree1"}}}}),
            "/repos/newowner/hello/git/trees/tree1": httpx.Response(
                200, json={"tree": [{"path": "index.js", "type": "blob", "size": 20, "sha": "blob1"}]}
            ),
            "/repos/newowner/hello/git/blobs/blob1": httpx.Response(200, json={"encoding": "base64", "content": b64("x\n")}),
        }
    )
    snap = asyncio.run(github.fetch_repo(REF))
    assert snap.ref == RepoRef("newowner", "hello")
    assert [r.url.path for r in seen][:2] == ["/repos/octo/hello", "/repositories/42"]


@pytest.mark.parametrize(
    ("location", "full_name"),
    [
        ("https://api.github.com/repositories/42", "../evil"),
        ("https://api.github.com/repositories/42", "a/b/c"),
        ("https://api.github.com/repos/other/x", "other/x"),
        ("https://evil.example/repositories/42", "other/x"),
    ],
)
def test_suspicious_moves_are_not_followed(fake_github, location, full_name):
    fake_github(
        {
            "/repos/octo/hello": httpx.Response(301, headers={"location": location}, json={}),
            "/repositories/42": httpx.Response(200, json={"full_name": full_name, "private": False}),
        }
    )
    with pytest.raises(GitHubError) as e:
        asyncio.run(github.fetch_repo(REF))
    assert e.value.status_code == 404
    assert "has moved" in e.value.message


def test_repo_with_no_roastable_files_is_422(fake_github):
    fake_github(tree=[{"path": "README.md", "type": "blob", "size": 10, "sha": "r"}])
    with pytest.raises(GitHubError) as e:
        asyncio.run(github.fetch_repo(REF))
    assert e.value.status_code == 422


def test_files_larger_than_github_said_are_rejected_not_truncated(fake_github):
    big = "x" * (MAX_TOTAL_BYTES + 1)
    fake_github({"/repos/octo/hello/git/blobs/blob1": httpx.Response(200, json={"encoding": "base64", "content": b64(big)})})
    with pytest.raises(GitHubError) as e:
        asyncio.run(github.fetch_repo(REF))
    assert e.value.status_code == 413


def test_default_client_never_follows_redirects_and_has_a_timeout():
    client = github.make_client()
    try:
        assert client.follow_redirects is False
        assert client.timeout.read == github.GITHUB_TIMEOUT_SECONDS
        assert str(client.base_url).rstrip("/") == "https://api.github.com"
    finally:
        asyncio.run(client.aclose())
