"""Real-data importer for the CodeSummarization task battery.

DATA SOURCE
    Real Python functions and their human-written docstrings, parsed from a
    real Python codebase with the stdlib `ast` module. The function body is
    the task input; the first paragraph of the function's existing docstring
    is the gold reference summary. Nothing here is model-generated — the
    summaries were written by the library's actual authors.

    Default source: the Python standard library on this machine
    (`sysconfig` stdlib path). Override with --repo PATH to point at any
    checked-out repository.

GOLD LABEL
    `reference` = the first paragraph of the function's real docstring,
    whitespace-collapsed. The task's ROUGE-L evaluator scores model output
    against this string.

DIFFICULTY
    Heuristic by function length: easy <= 6 body lines, medium <= 15, hard
    > 15. This is transparent and crude — adjust by hand in the staging file.

LIMITATIONS — READ BEFORE USING THE OUTPUT
    * The Python standard library is almost certainly in every benchmarked
      model's training data, so testing on it measures memorization as much
      as summarization, and would likely inflate scores. For a cleaner test
      point --repo at a newer or more obscure repository.
    * Docstring quality varies. The script filters obvious noise (doctests,
      over-long or trivial docstrings) but a human should still skim output.
    * The 23/24/23 easy/medium/hard target is approximate — real code won't
      hit it exactly. The script tiers every candidate and selects toward
      the target; rebalance by hand if needed.

OUTPUT
    scripts/staging/code_summarization_candidates.py — comment-annotated
    dicts in the exact tasks/code_summarization.py EXAMPLES format. Review,
    then paste the approved entries into the task file.

USAGE
    python scripts/import_docstrings.py [--repo PATH] [--seed N]
"""

import argparse
import ast
import os
import random
import sysconfig
from datetime import date

# Target counts per difficulty tier (sums to 70).
TARGET = {"easy": 23, "medium": 24, "hard": 23}

_HERE = os.path.dirname(os.path.abspath(__file__))
_STAGING = os.path.join(_HERE, "staging")


def _first_paragraph(docstring: str) -> str:
    """First paragraph of a docstring, whitespace-collapsed — the natural
    one-line summary the original author wrote."""
    para = docstring.strip().split("\n\n")[0]
    return " ".join(para.split())


def _tier(body_lines: int) -> str:
    if body_lines <= 6:
        return "easy"
    if body_lines <= 15:
        return "medium"
    return "hard"


def _harvest_file(path: str) -> list[dict]:
    """Extract (code, reference, complexity) candidates from one .py file."""
    try:
        with open(path, encoding="utf-8") as f:
            src = f.read()
        tree = ast.parse(src)
    except (SyntaxError, UnicodeDecodeError, OSError):
        return []

    out = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name.startswith("_"):
            continue  # skip private + dunder functions
        doc = ast.get_docstring(node, clean=True)
        if not doc:
            continue
        ref = _first_paragraph(doc)
        # Filter: a fair one-sentence-ish summary, not a stub, not an essay.
        if not (25 <= len(ref) <= 250):
            continue
        if ">>>" in doc:
            continue  # doctest noise
        code = ast.get_source_segment(src, node)
        if not code or "'''" in code or len(code) > 1500:
            continue
        body_lines = (node.end_lineno or node.lineno) - node.lineno
        if not (2 <= body_lines <= 60):
            continue
        # Skip abstract stubs (raise NotImplementedError / pass / ...): the
        # docstring describes intended behaviour the code doesn't implement.
        real_body = node.body
        if (real_body and isinstance(real_body[0], ast.Expr)
                and isinstance(real_body[0].value, ast.Constant)
                and isinstance(real_body[0].value.value, str)):
            real_body = real_body[1:]  # drop the docstring statement
        if len(real_body) <= 1:
            only = real_body[0] if real_body else None
            if only is None or isinstance(only, (ast.Raise, ast.Pass)):
                continue
            if isinstance(only, ast.Expr) and isinstance(only.value, ast.Constant):
                continue
        out.append({
            "complexity": _tier(body_lines),
            "code": code if code.endswith("\n") else code + "\n",
            "reference": ref,
            "_source": f"{os.path.basename(path)}:{node.name}",
        })
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default=sysconfig.get_paths()["stdlib"],
                    help="path to a checked-out Python repo (default: stdlib)")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    if not os.path.isdir(args.repo):
        print(f"ERROR: --repo path not found: {args.repo}")
        return 1

    candidates = []
    for root, _dirs, files in os.walk(args.repo):
        if "test" in root.lower() or "site-packages" in root:
            continue
        for fn in files:
            if fn.endswith(".py"):
                candidates.extend(_harvest_file(os.path.join(root, fn)))

    # De-dup by reference text, then select toward the per-tier target.
    seen, uniq = set(), []
    for c in candidates:
        if c["reference"] in seen:
            continue
        seen.add(c["reference"])
        uniq.append(c)

    rng = random.Random(args.seed)
    selected = []
    for tier, want in TARGET.items():
        pool = [c for c in uniq if c["complexity"] == tier]
        rng.shuffle(pool)
        selected.extend(pool[:want])
        if len(pool) < want:
            print(f"WARNING: only {len(pool)} '{tier}' candidates, wanted {want}")

    os.makedirs(_STAGING, exist_ok=True)
    out_path = os.path.join(_STAGING, "code_summarization_candidates.py")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(f"# Auto-generated CodeSummarization candidates — REVIEW "
                f"BEFORE MERGING into tasks/code_summarization.py\n")
        f.write(f"# Source: real docstrings from {args.repo}\n")
        f.write(f"# Generated: {date.today().isoformat()} by "
                f"scripts/import_docstrings.py\n")
        f.write(f"# Selected {len(selected)} of {len(uniq)} unique candidates.\n")
        f.write("# --- expanded battery (examples 31-100) ---\n\n")
        for c in selected:
            f.write(f"    # code_summarization | {c['_source']} | "
                    f"real docstring, {c['complexity']}\n")
            f.write("    {\n")
            f.write(f"        \"complexity\": \"{c['complexity']}\",\n")
            f.write("        \"code\": '''\\\n")
            f.write(c["code"])
            f.write("''',\n")
            f.write(f"        \"reference\": {c['reference']!r},\n")
            f.write("    },\n\n")

    by_tier = {t: sum(1 for c in selected if c["complexity"] == t) for t in TARGET}
    print(f"Wrote {len(selected)} candidates to {out_path}")
    print(f"Distribution: {by_tier}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
