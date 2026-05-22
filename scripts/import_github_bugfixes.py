"""Real-data importer for the CodeReview task battery — GitHub bug-fix commits.

DATA SOURCE
    Real bug-fix commits from popular, permissively-licensed open-source
    Python repositories, via the GitHub REST API. For each candidate commit
    the script takes the PRE-FIX version of the changed function (the file
    at the commit's parent) as the buggy `code` example. The code is real
    and was written — and broken — by real developers, not a model.

GOLD LABEL
    The CodeReview task uses a CLOSED 5-class vocabulary (tasks/code_review.py
    BUG_TYPES: logic_error, null_pointer, off_by_one, race_condition,
    resource_leak) and scores by exact match. The script proposes a label
    by keyword-matching the commit message, but commit messages are noisy,
    so EVERY entry is marked `# NEEDS LABEL REVIEW`. The proposed label is a
    starting point — a human must confirm the bug category against the
    actual diff. Deriving the label is the one step that genuinely cannot
    be automated reliably.

DIFFICULTY
    Heuristic by function length (easy <= 6 body lines, medium <= 15, hard
    > 15). Re-tier by hand — for CodeReview, difficulty is really about how
    subtle the bug is, which the script cannot judge.

LIMITATIONS — READ BEFORE USING THE OUTPUT
    * The proposed `label` is unreliable (see above). Review every one.
    * The script keeps only commits that touch exactly one .py file with a
      small diff, so it can isolate a single function — this yields a low
      hit rate. Expect to run it across several repos / pages to reach 70.
    * Real code is messier and longer than the existing hand-written
      examples; the size filter helps but a human should still skim.
    * Needs a GitHub token (env GITHUB_TOKEN) for any real volume —
      unauthenticated API access is capped at 60 requests/hour.

OUTPUT
    scripts/staging/code_review_candidates.py — comment-annotated dicts in
    the tasks/code_review.py EXAMPLES format, each with a provenance comment
    (repo, commit URL, commit message) and a NEEDS LABEL REVIEW marker.

USAGE
    GITHUB_TOKEN=ghp_xxx python scripts/import_github_bugfixes.py [--per-repo N]
"""

import argparse
import ast
import base64
import json
import os
import re
import urllib.request
from datetime import date

GH_API = "https://api.github.com"

# Repos to mine — popular, permissively-licensed (BSD/MIT/Apache) Python.
REPOS = [
    "psf/requests", "pallets/flask", "pallets/click", "tornadoweb/tornado",
    "scrapy/scrapy", "sqlalchemy/sqlalchemy", "python-pillow/Pillow", "boto/boto3",
]

# Ordered keyword -> BUG_TYPES label. First match wins; most specific first.
LABEL_KEYWORDS = [
    ("off_by_one", ["off-by-one", "off by one", "index out of range",
                    "indexerror", "boundary", "fencepost"]),
    ("null_pointer", ["nonetype", "attributeerror", "none check", "null check",
                      "missing check", "keyerror", "is none"]),
    ("race_condition", ["race condition", "race", "deadlock", "concurren",
                        "thread-safe", "thread safety", "atomic", "lock"]),
    ("resource_leak", ["leak", "unclosed", "not closed", "file handle",
                       "connection leak", "fd leak", "resource"]),
    ("logic_error", ["incorrect", "wrong", "logic", "should be", "typo",
                     "bug", "fix"]),
]

BUG_RE = re.compile(r"\b(bug|fix|fixes|fixed|incorrect|wrong|error|"
                    r"crash|regression)\b", re.IGNORECASE)
HUNK_RE = re.compile(r"@@ -(\d+),?(\d*) ")

TARGET = {"easy": 23, "medium": 24, "hard": 23}

_HERE = os.path.dirname(os.path.abspath(__file__))
_STAGING = os.path.join(_HERE, "staging")


def _gh(path: str, token: str | None) -> dict | list:
    req = urllib.request.Request(
        f"{GH_API}{path}",
        headers={"Accept": "application/vnd.github+json",
                 "User-Agent": "cacr-importer"},
    )
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=40) as resp:
        return json.loads(resp.read())


def _propose_label(message: str) -> str:
    low = message.lower()
    for label, kws in LABEL_KEYWORDS:
        if any(k in low for k in kws):
            return label
    return "logic_error"  # fallback — definitely needs review


def _tier(body_lines: int) -> str:
    if body_lines <= 6:
        return "easy"
    if body_lines <= 15:
        return "medium"
    return "hard"


def _enclosing_function(src: str, old_start: int, old_end: int):
    """The function in `src` whose line span overlaps the patched range."""
    try:
        tree = ast.parse(src)
    except (SyntaxError, ValueError):
        return None
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        end = node.end_lineno or node.lineno
        if node.lineno <= old_end and end >= old_start:
            code = ast.get_source_segment(src, node)
            if code and "'''" not in code and len(code) <= 1800:
                return code, end - node.lineno
    return None


def _harvest_repo(repo: str, per_repo: int, token: str | None) -> list[dict]:
    out = []
    try:
        commits = _gh(f"/repos/{repo}/commits?per_page=100", token)
    except Exception as exc:  # noqa: BLE001
        print(f"  {repo}: commit list failed ({type(exc).__name__}: {exc})")
        return out

    for c in commits:
        if len(out) >= per_repo:
            break
        message = (c.get("commit", {}) or {}).get("message", "")
        if not BUG_RE.search(message.split("\n")[0]):
            continue
        sha = c.get("sha")
        try:
            detail = _gh(f"/repos/{repo}/commits/{sha}", token)
        except Exception:  # noqa: BLE001
            continue
        files = detail.get("files", [])
        py = [f for f in files if (f.get("filename") or "").endswith(".py")]
        if len(files) != 1 or len(py) != 1:
            continue  # want a single-file, single-function-ish change
        fobj = py[0]
        if (fobj.get("changes") or 0) > 25 or not fobj.get("patch"):
            continue
        m = HUNK_RE.search(fobj["patch"])
        if not m:
            continue
        old_start = int(m.group(1))
        old_end = old_start + (int(m.group(2)) if m.group(2) else 1)
        parents = detail.get("parents", [])
        if not parents:
            continue
        try:
            blob = _gh(f"/repos/{repo}/contents/{fobj['filename']}"
                       f"?ref={parents[0]['sha']}", token)
            src = base64.b64decode(blob["content"]).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            continue
        found = _enclosing_function(src, old_start, old_end)
        if not found:
            continue
        code, body_lines = found
        out.append({
            "complexity": _tier(body_lines),
            "code": code if code.endswith("\n") else code + "\n",
            "label": _propose_label(message),
            "_repo": repo,
            "_url": c.get("html_url", ""),
            "_msg": message.split("\n")[0][:160],
        })
    print(f"  {repo}: {len(out)} candidates")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--per-repo", type=int, default=12)
    ap.add_argument("--token", default=os.environ.get("GITHUB_TOKEN"))
    args = ap.parse_args()

    if not args.token:
        print("WARNING: no GITHUB_TOKEN — unauthenticated API is capped at "
              "60 req/hr; expect to hit the limit before reaching 70.")

    rows = []
    for repo in REPOS:
        rows.extend(_harvest_repo(repo, args.per_repo, args.token))

    os.makedirs(_STAGING, exist_ok=True)
    out_path = os.path.join(_STAGING, "code_review_candidates.py")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("# Auto-generated CodeReview candidates — REVIEW BEFORE "
                "MERGING into tasks/code_review.py\n")
        f.write("# Source: real bug-fix commits (pre-fix code) from "
                "open-source Python repos.\n")
        f.write("# ACTION REQUIRED: the `label` is keyword-guessed from the "
                "commit message and is\n")
        f.write("# UNRELIABLE — confirm every bug category against the diff "
                "at the commit URL.\n")
        f.write(f"# Generated: {date.today().isoformat()} by "
                f"scripts/import_github_bugfixes.py — {len(rows)} candidates.\n")
        f.write("# --- expanded battery (examples 31-100) ---\n\n")
        for r in rows:
            f.write(f"    # {r['_repo']} | {r['_url']}\n")
            f.write(f"    # commit msg: {r['_msg']}\n")
            f.write(f"    # NEEDS LABEL REVIEW — proposed: {r['label']}\n")
            f.write("    {\n")
            f.write(f"        \"complexity\": \"{r['complexity']}\",\n")
            f.write("        \"code\": '''\\\n")
            f.write(r["code"])
            f.write("''',\n")
            f.write(f"        \"label\": \"{r['label']}\",\n")
            f.write("    },\n\n")

    print(f"\nWrote {len(rows)} candidates to {out_path}")
    print(f"Target after human label review: 70 (tiers ~{TARGET}).")
    if len(rows) < 70:
        print("NOTE: fewer than 70 — add repos to REPOS or raise --per-repo, "
              "then re-run.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
