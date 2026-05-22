"""Shared helpers for the real-data task-battery importers.

Read-only GitHub REST API access, plus the routine that turns a fix
commit into the PRE-fix version of the changed function — the buggy or
vulnerable code the importers use as test input. No model is involved
anywhere in here; everything is real code fetched from GitHub.
"""

import ast
import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

GH_API = "https://api.github.com"

_HUNK_RE = re.compile(r"@@ -(\d+),?(\d*) ")
_COMMIT_URL_RE = re.compile(r"github\.com/([^/\s]+)/([^/\s]+)/commit/([0-9a-f]{7,40})")
_PR_URL_RE = re.compile(r"github\.com/([^/\s]+)/([^/\s]+)/pull/(\d+)")


class GHError(Exception):
    """Any GitHub API failure — callers skip the candidate and move on."""


def gh_get(path, token, accept="application/vnd.github+json"):
    """GET the GitHub API (or an absolute github URL). Returns parsed JSON."""
    url = path if path.startswith("http") else f"{GH_API}{path}"
    req = urllib.request.Request(
        url, headers={"Accept": accept, "User-Agent": "cacr-importer"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        raise GHError(f"HTTP {exc.code} on {url[:80]}")
    except Exception as exc:  # noqa: BLE001
        raise GHError(f"{type(exc).__name__} on {url[:80]}")


def tier(body_lines):
    """Difficulty tier from a function's line span. Transparent + crude."""
    if body_lines <= 6:
        return "easy"
    if body_lines <= 15:
        return "medium"
    return "hard"


def enclosing_function(src, old_start, old_end):
    """Smallest function in `src` whose line span overlaps the patched
    range [old_start, old_end]. Returns (code, body_lines) or None."""
    try:
        tree = ast.parse(src)
    except (SyntaxError, ValueError):
        return None
    best = None
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        end = node.end_lineno or node.lineno
        if node.lineno <= old_end and end >= old_start:
            code = ast.get_source_segment(src, node)
            if code and "'''" not in code and 3 <= len(code) <= 2000:
                span = end - node.lineno
                if best is None or span < best[1]:
                    best = (code, span)
    return best


def resolve_github_commit(url, token):
    """Resolve a github.com commit-or-PR URL to (owner, repo, sha)."""
    m = _COMMIT_URL_RE.search(url)
    if m:
        return m.group(1), m.group(2), m.group(3)
    m = _PR_URL_RE.search(url)
    if m:
        owner, repo, num = m.groups()
        try:
            commits = gh_get(f"/repos/{owner}/{repo}/pulls/{num}/commits", token)
            if commits:
                return owner, repo, commits[-1]["sha"]
        except GHError:
            return None
    return None


def prefix_function_from_commit(owner, repo, sha, token, max_changes=80):
    """For a fix commit, return the PRE-fix version of the smallest changed
    Python function: {code, body_lines, patch, filename, commit_url} or None."""
    try:
        detail = gh_get(f"/repos/{owner}/{repo}/commits/{sha}", token)
    except GHError:
        return None
    parents = detail.get("parents", [])
    if not parents:
        return None
    files = [
        f for f in detail.get("files", [])
        if (f.get("filename") or "").endswith(".py")
        and f.get("patch")
        and "test" not in (f.get("filename") or "").lower()
    ]
    files.sort(key=lambda f: f.get("changes") or 999)
    for fobj in files:
        if (fobj.get("changes") or 0) > max_changes:
            continue
        m = _HUNK_RE.search(fobj["patch"])
        if not m:
            continue
        old_start = int(m.group(1))
        old_end = old_start + (int(m.group(2)) if m.group(2) else 1)
        try:
            blob = gh_get(
                f"/repos/{owner}/{repo}/contents/"
                f"{urllib.parse.quote(fobj['filename'])}"
                f"?ref={parents[0]['sha']}", token)
            src = base64.b64decode(blob["content"]).decode("utf-8", "replace")
        except (GHError, KeyError, ValueError):
            continue
        found = enclosing_function(src, old_start, old_end)
        if found:
            return {
                "code": found[0],
                "body_lines": found[1],
                "patch": fobj["patch"],
                "filename": fobj["filename"],
                "commit_url": detail.get("html_url", ""),
            }
    return None


def format_entry(e):
    """One EXAMPLES dict (with provenance comments) as a text block.

    `e`: {comments: [str], complexity, code, and label OR reference}.
    """
    out = []
    for c in e.get("comments", []):
        out.append(f"    # {c}\n")
    out.append("    {\n")
    out.append(f"        \"complexity\": \"{e['complexity']}\",\n")
    out.append("        \"code\": '''\\\n")
    code = e["code"]
    out.append(code if code.endswith("\n") else code + "\n")
    out.append("''',\n")
    if "label" in e:
        out.append(f"        \"label\": \"{e['label']}\",\n")
    else:
        out.append(f"        \"reference\": {e['reference']!r},\n")
    out.append("    },\n\n")
    return "".join(out)


def write_staging(out_path, header_lines, entries):
    """Write candidates as a .py snippet in the exact EXAMPLES dict format."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        for line in header_lines:
            f.write(f"# {line}\n")
        f.write("# --- expanded battery (examples 31-100) ---\n\n")
        for e in entries:
            f.write(format_entry(e))
