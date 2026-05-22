"""Real-data importer for the CodeSummarization task battery — v2.

DATA SOURCE — chosen to dodge training-data contamination
    Real Python functions and their human-written docstrings, harvested
    from GitHub repositories CREATED AFTER 2025-01-01 with a modest star
    count (default 50-500). The point: code written after most models'
    training windows is less likely to be memorized, so the task measures
    summarization rather than recall. The function body is the input; the
    first paragraph of its real docstring is the gold reference summary.

    v1 harvested the Python stdlib — definitely in every model's training
    data — which would inflate scores. This version replaces that source.

GOLD LABEL
    `reference` = the first paragraph of the function's real docstring,
    whitespace-collapsed. ROUGE-L scores model output against it.

LIMITATIONS — REVIEW NOTES
    * "Created after 2025-01-01" REDUCES but does not eliminate
      contamination — a new repo can still contain copied older code, and
      recent models may have 2025 data. Each entry records its repo's
      creation date (`repo_created_date`) so recency is auditable.
    * Docstring quality in small repos is variable; the script filters
      doctests, stubs, and over-/under-long docstrings, but skim the output.
    * The 23/24/23 easy/medium/hard target is approximate.

OUTPUT
    scripts/staging/code_summarization_candidates.py — each entry carries
    its repo, function, and repo_created_date in a provenance comment.

USAGE
    GITHUB_TOKEN=ghp_xxx python scripts/import_docstrings.py [--min-stars N]
"""

import argparse
import ast
import base64
import os
import random
import sys
import urllib.parse
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _importer_common import GHError, gh_get, tier, write_staging  # noqa: E402

TARGET = {"easy": 23, "medium": 24, "hard": 23}
TARGET_TOTAL = sum(TARGET.values())
_HERE = os.path.dirname(os.path.abspath(__file__))


def _first_paragraph(docstring):
    return " ".join(docstring.strip().split("\n\n")[0].split())


def _harvest_source(src, repo, created, path):
    """Extract (complexity, code, reference) candidates from one file's text."""
    try:
        tree = ast.parse(src)
    except (SyntaxError, ValueError):
        return []
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name.startswith("_"):
            continue
        doc = ast.get_docstring(node, clean=True)
        if not doc:
            continue
        ref = _first_paragraph(doc)
        if not (25 <= len(ref) <= 250) or ">>>" in doc:
            continue
        code = ast.get_source_segment(src, node)
        if not code or "'''" in code or len(code) > 1500:
            continue
        body_lines = (node.end_lineno or node.lineno) - node.lineno
        if not (2 <= body_lines <= 60):
            continue
        # Skip abstract stubs (raise/pass/...) — docstring describes intent
        # the code doesn't implement.
        real_body = node.body
        if (real_body and isinstance(real_body[0], ast.Expr)
                and isinstance(real_body[0].value, ast.Constant)
                and isinstance(real_body[0].value.value, str)):
            real_body = real_body[1:]
        if len(real_body) <= 1:
            only = real_body[0] if real_body else None
            if only is None or isinstance(only, (ast.Raise, ast.Pass)):
                continue
            if isinstance(only, ast.Expr) and isinstance(only.value, ast.Constant):
                continue
        out.append({
            "comments": [
                f"code_summarization | {repo}:{path}:{node.name}",
                f"repo_created_date: {created} | real docstring, "
                f"{tier(body_lines)}",
            ],
            "complexity": tier(body_lines),
            "code": code if code.endswith("\n") else code + "\n",
            "reference": ref,
        })
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--min-stars", type=int, default=50)
    ap.add_argument("--max-stars", type=int, default=500)
    ap.add_argument("--max-repos", type=int, default=40)
    ap.add_argument("--files-per-repo", type=int, default=8)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("WARNING: no GITHUB_TOKEN — GitHub search/API will rate-limit.")

    query = (f"language:python created:>2025-01-01 "
             f"stars:{args.min_stars}..{args.max_stars}")
    try:
        search = gh_get(
            f"/search/repositories?q={urllib.parse.quote(query)}"
            f"&sort=updated&order=desc&per_page={args.max_repos}", token)
    except GHError as exc:
        print(f"ERROR: repo search failed ({exc})")
        return 1
    repos = search.get("items", [])
    print(f"Repo search matched {search.get('total_count', '?')} repos; "
          f"scanning {len(repos)}.")

    candidates = []
    for repo in repos:
        if len(candidates) >= TARGET_TOTAL * 2:
            break
        full = repo.get("full_name")
        created = (repo.get("created_at") or "")[:10]
        branch = repo.get("default_branch", "main")
        try:
            tree = gh_get(f"/repos/{full}/git/trees/{branch}?recursive=1", token)
        except GHError:
            continue
        py_files = [
            t for t in tree.get("tree", [])
            if t.get("type") == "blob"
            and (t.get("path") or "").endswith(".py")
            and "test" not in (t.get("path") or "").lower()
            and 200 < (t.get("size") or 0) < 20000
        ]
        got = 0
        for t in py_files:
            if got >= args.files_per_repo:
                break
            try:
                blob = gh_get(f"/repos/{full}/git/blobs/{t['sha']}", token)
                src = base64.b64decode(blob["content"]).decode("utf-8", "replace")
            except (GHError, KeyError, ValueError):
                continue
            found = _harvest_source(src, full, created, t["path"])
            candidates.extend(found)
            if found:
                got += 1
        print(f"  {full} (created {created}): {len(candidates)} total")

    # De-dup by reference, then select toward the per-tier target.
    seen, uniq = set(), []
    for c in candidates:
        if c["reference"] in seen:
            continue
        seen.add(c["reference"])
        uniq.append(c)

    rng = random.Random(args.seed)
    selected = []
    for t, want in TARGET.items():
        pool = [c for c in uniq if c["complexity"] == t]
        rng.shuffle(pool)
        selected.extend(pool[:want])
        if len(pool) < want:
            print(f"  WARNING: only {len(pool)} '{t}' candidates (wanted {want})")

    out = os.path.join(_HERE, "staging", "code_summarization_candidates.py")
    write_staging(out, [
        "Auto-generated CodeSummarization candidates — REVIEW BEFORE "
        "MERGING into tasks/code_summarization.py",
        "Source: real functions + real docstrings from GitHub repos "
        "created after 2025-01-01.",
        "Reduces training-data contamination vs the stdlib — see "
        "repo_created_date per entry.",
        f"Generated: {date.today().isoformat()} by "
        f"scripts/import_docstrings.py v2 — {len(selected)} of {len(uniq)} "
        f"unique candidates.",
    ], selected)

    by_tier = {t: sum(1 for c in selected if c["complexity"] == t) for t in TARGET}
    print(f"\nWrote {len(selected)} candidates to {out}")
    print(f"  By tier: {by_tier}")
    if len(selected) < 70:
        print("  NOTE: under 70 — widen --min-stars/--max-stars or "
              "--max-repos, then re-run.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
