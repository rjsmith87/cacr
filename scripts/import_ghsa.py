"""Real-data importer for the SecurityVuln battery — GitHub Security Advisories.

DATA SOURCE — fully non-circular
    The GitHub Advisory Database, pip ecosystem (GET /advisories?ecosystem=pip).
    Each advisory gives a real CWE and severity; where the advisory's
    references include a GitHub patch commit / PR, the script follows it and
    extracts the PRE-fix vulnerable function. Real code, real labels from
    security researchers — no model involved.

GOLD LABEL
    Each advisory's `cwes` are mapped onto the closed 5-class SecurityVuln
    vocabulary (import_nvd.CWE_MAP). Advisories with no mapping are skipped.
    The API's `cwes=` query filter is broken (returns 0), so filtering is
    done client-side over paginated pip advisories.

MEASURED LIMITATIONS — read these
    * Only ~6% of pip advisories carry a GitHub commit/PR reference (the
      rest link advisory pages / vendor URLs), so the script must scan many
      pages to extract a useful number — yield is inherently low.
    * sql_injection and hardcoded_secret are genuinely SCARCE for Python in
      both NVD and GHSA — a diagnostic over 300 pip advisories found zero of
      either. Python web code overwhelmingly uses ORMs / parameterised
      queries, and hardcoded secrets are rarely filed as advisories. The
      expansion is therefore xss / path_traversal / insecure_deserialization
      heavy; a balanced 5-class battery is not achievable from real data.

MERGE
    Appends to scripts/staging/security_vuln_candidates.py, preserving the
    NVD-sourced entries and deduplicating by CVE / GHSA id. Prints the
    combined class distribution.

USAGE
    GITHUB_TOKEN=ghp_xxx python scripts/import_ghsa.py [--target N] [--max-pages N]
"""

import argparse
import collections
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _importer_common import (  # noqa: E402
    GHError, gh_get, resolve_github_commit, prefix_function_from_commit,
    tier, format_entry,
)
from import_nvd import CWE_MAP  # noqa: E402

_GH_REF_RE = re.compile(r"github\.com/[^/\s]+/[^/\s]+/(commit|pull)/", re.I)
_CVE_RE = re.compile(r"CVE-\d{4}-\d+")
_LABEL_RE = re.compile(r"->\s*(sql_injection|xss|path_traversal|"
                       r"hardcoded_secret|insecure_deserialization)\b")

_HERE = os.path.dirname(os.path.abspath(__file__))
STAGING = os.path.join(_HERE, "staging", "security_vuln_candidates.py")


def advisory_label(adv):
    """Map an advisory's CWEs onto the 5-class vocab. Returns (label, cwe)."""
    for c in adv.get("cwes", []):
        cid = c.get("cwe_id")
        if cid in CWE_MAP:
            return CWE_MAP[cid], cid
    return None, None


def advisory_refs(adv):
    """github commit/PR URLs from an advisory's references (str or dict)."""
    out = []
    for ref in adv.get("references", []):
        url = ref if isinstance(ref, str) else ref.get("url", "")
        if url and _GH_REF_RE.search(url):
            out.append(url)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--target", type=int, default=42,
                    help="new GHSA examples to collect (>=38 nets n>=70 with NVD)")
    ap.add_argument("--max-pages", type=int, default=30)
    args = ap.parse_args()

    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("WARNING: no GITHUB_TOKEN — GitHub API will rate-limit fast.")

    existing_text, existing_ids = "", set()
    if os.path.exists(STAGING):
        with open(STAGING, encoding="utf-8") as f:
            existing_text = f.read()
        existing_ids = set(_CVE_RE.findall(existing_text))
        print(f"Existing staging file: {len(existing_ids)} NVD CVE ids — "
              f"will dedup against these.")

    seen = set(existing_ids)
    entries, examined, extracted = [], 0, 0

    for page in range(1, args.max_pages + 1):
        if len(entries) >= args.target:
            break
        try:
            advs = gh_get(f"/advisories?ecosystem=pip&type=reviewed"
                          f"&per_page=100&page={page}", token)
        except GHError as exc:
            print(f"  page {page}: advisory query failed ({exc})")
            break
        if not advs:
            break
        for adv in advs:
            if len(entries) >= args.target:
                break
            label, cwe = advisory_label(adv)
            if not label:
                continue
            key = adv.get("cve_id") or adv.get("ghsa_id")
            if not key or key in seen:
                continue
            refs = advisory_refs(adv)
            if not refs:
                continue
            examined += 1
            for url in refs[:5]:
                resolved = resolve_github_commit(url, token)
                if not resolved:
                    continue
                try:
                    fn = prefix_function_from_commit(*resolved, token)
                except GHError:
                    fn = None
                if not fn:
                    continue
                extracted += 1
                seen.add(key)
                entries.append({
                    "comments": [
                        f"{adv.get('cve_id') or adv.get('ghsa_id')} | {cwe} "
                        f"-> {label} | severity={adv.get('severity', 'n/a')} "
                        f"| source: GHSA",
                        f"summary: {' '.join((adv.get('summary') or '').split())[:200]}",
                        f"fix commit: {fn['commit_url']}",
                        f"vulnerable file: {fn['filename']}",
                        f"REVIEW: confirm the snippet is a self-contained "
                        f"{label} case",
                    ],
                    "complexity": tier(fn["body_lines"]),
                    "code": fn["code"],
                    "label": label,
                })
                break
        print(f"  page {page}: {len(entries)} GHSA candidates so far "
              f"(examined {examined}, extracted {extracted})")

    with open(STAGING, "w", encoding="utf-8") as f:
        if existing_text:
            f.write(existing_text.rstrip() + "\n\n")
        else:
            f.write("# Auto-generated SecurityVuln candidates — REVIEW "
                    "BEFORE MERGING into tasks/security_vuln.py\n")
            f.write("# --- expanded battery (examples 31-100) ---\n\n")
        f.write(f"# --- GHSA-sourced (pip ecosystem), added "
                f"{date.today().isoformat()} by scripts/import_ghsa.py — "
                f"{len(entries)} entries ---\n\n")
        for e in entries:
            f.write(format_entry(e))

    with open(STAGING, encoding="utf-8") as f:
        dist = collections.Counter(_LABEL_RE.findall(f.read()))
    total = sum(dist.values())
    print(f"\nGHSA: examined {examined} advisories with commit refs, "
          f"extracted {extracted}.")
    print(f"Appended {len(entries)} GHSA candidates to {STAGING}")
    print(f"\n=== combined SecurityVuln staging — {total} candidates ===")
    for cls in ("sql_injection", "xss", "path_traversal", "hardcoded_secret",
                "insecure_deserialization"):
        print(f"  {cls:26s} {dist.get(cls, 0)}")
    if total < 70:
        print(f"\nNOTE: {total} total — under 70. Raise --max-pages and "
              f"re-run, or accept a smaller expansion.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
