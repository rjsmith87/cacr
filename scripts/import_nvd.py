"""Real-data importer for the SecurityVuln task battery — v2.

DATA SOURCE — fully non-circular
    1. The NVD CVE API gives the real CVE, its real CWE, and CVSS severity.
    2. The CVE's GitHub references point at the real fix commit / PR.
    3. The PRE-fix version of the changed function IS the vulnerable code.

    Real vulnerable code, written by real developers; real CWE labels,
    assigned by security researchers. No model authored anything.

GOLD LABEL
    The SecurityVuln task uses a CLOSED 5-class vocabulary (security_vuln.py
    VULN_TYPES), exact-match scored. NVD's CWE maps onto it:

        CWE-89                      -> sql_injection
        CWE-79                      -> xss
        CWE-22 / CWE-23 / CWE-36    -> path_traversal
        CWE-798 / CWE-259 / CWE-321 -> hardcoded_secret
        CWE-502                     -> insecure_deserialization

    CVEs whose CWE is not in this map are skipped. SSRF and timing attacks
    are NOT in VULN_TYPES — adding them needs a task-logic change (class
    list + prompt + evaluator), out of scope here.

DIFFICULTY
    Tiered by the extracted function's line span (easy/medium/hard). The
    CVSS severity is kept as a provenance comment, not the tier.

LIMITATIONS — REVIEW NOTES
    * Hit rate is moderate: many CVEs have no clean GitHub commit/PR
      reference, or the fix touches non-Python / many files. Those skip.
    * The extracted "vulnerable function" is the pre-fix function as-is —
      real code, sometimes longer or messier than the hand-written
      examples. A human should skim for snippets that are genuine,
      self-contained classification cases.
    * The CWE is NVD's primary weakness; some CVEs have several. The first
      that maps wins. Spot-check that the mapped class matches the snippet.

OUTPUT
    scripts/staging/security_vuln_candidates.py

USAGE
    GITHUB_TOKEN=ghp_xxx python scripts/import_nvd.py [--cves-per-cwe N]
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _importer_common import (  # noqa: E402
    GHError, resolve_github_commit, prefix_function_from_commit,
    tier, write_staging,
)

NVD_API = "https://services.nvd.nist.gov/rest/json/cves/2.0"

CWE_MAP = {
    "CWE-89": "sql_injection",
    "CWE-79": "xss",
    "CWE-22": "path_traversal", "CWE-23": "path_traversal", "CWE-36": "path_traversal",
    "CWE-798": "hardcoded_secret", "CWE-259": "hardcoded_secret", "CWE-321": "hardcoded_secret",
    "CWE-502": "insecure_deserialization",
}

TARGET_TOTAL = 80  # collect a buffer; the user trims to 70 at review
_GH_REF_RE = re.compile(r"github\.com/[^/\s]+/[^/\s]+/(commit|pull)/", re.I)

_HERE = os.path.dirname(os.path.abspath(__file__))


def nvd_get(cwe, per_cwe, api_key):
    # keywordSearch="python" is kept on purpose. Measured: dropping it
    # floods the pool with non-Python CVEs whose GitHub refs point at
    # non-Python repos, and the extraction rate collapses (~11% vs ~53%).
    # The keyword caps the addressable pool at ~129 CVEs — that ceiling is
    # a real limit of NVD as a Python-vulnerability source, not a tuning bug.
    params = {"cweId": cwe, "keywordSearch": "python", "resultsPerPage": per_cwe}
    url = f"{NVD_API}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "cacr-importer"})
    if api_key:
        req.add_header("apiKey", api_key)
    with urllib.request.urlopen(req, timeout=50) as resp:
        return json.loads(resp.read())


def cwe_and_severity(cve):
    label, cwe_id = None, None
    for weakness in cve.get("weaknesses", []):
        for desc in weakness.get("description", []):
            if desc.get("value") in CWE_MAP:
                cwe_id = desc["value"]
                label = CWE_MAP[cwe_id]
                break
        if label:
            break
    sev = ""
    metrics = cve.get("metrics", {})
    for key in ("cvssMetricV31", "cvssMetricV30"):
        if metrics.get(key):
            sev = metrics[key][0].get("cvssData", {}).get("baseSeverity", "")
            break
    return label, cwe_id, sev


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cves-per-cwe", type=int, default=800)
    ap.add_argument("--max-examined", type=int, default=700,
                    help="cap on CVEs whose GitHub refs are followed (bounds runtime)")
    ap.add_argument("--api-key", default=os.environ.get("NVD_API_KEY"))
    args = ap.parse_args()

    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("WARNING: no GITHUB_TOKEN — code extraction will rate-limit fast.")
    nvd_delay = 1.0 if args.api_key else 6.5

    entries, examined, extracted = [], 0, 0
    for cwe in sorted(set(CWE_MAP)):
        if len(entries) >= TARGET_TOTAL:
            break
        try:
            data = nvd_get(cwe, args.cves_per_cwe, args.api_key)
        except Exception as exc:  # noqa: BLE001
            print(f"  {cwe}: NVD request failed ({type(exc).__name__})")
            time.sleep(nvd_delay)
            continue
        vulns = data.get("vulnerabilities", [])
        print(f"  {cwe}: {len(vulns)} CVEs from NVD")
        time.sleep(nvd_delay)

        for item in vulns:
            if len(entries) >= TARGET_TOTAL or examined >= args.max_examined:
                break
            cve = item.get("cve", {})
            label, cwe_id, sev = cwe_and_severity(cve)
            if not label:
                continue
            gh_refs = [r["url"] for r in cve.get("references", [])
                       if r.get("url") and _GH_REF_RE.search(r["url"])]
            if not gh_refs:
                continue
            examined += 1
            for url in gh_refs[:6]:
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
                desc = next((d["value"] for d in cve.get("descriptions", [])
                             if d.get("lang") == "en"), "")
                entries.append({
                    "comments": [
                        f"{cve.get('id')} | {cwe_id} -> {label} | "
                        f"CVSS={sev or 'n/a'} | tier from code span",
                        f"desc: {' '.join(desc.split())[:200]}",
                        f"fix commit: {fn['commit_url']}",
                        f"vulnerable file: {fn['filename']}",
                        "REVIEW: confirm the snippet is a self-contained "
                        f"{label} case",
                    ],
                    "complexity": tier(fn["body_lines"]),
                    "code": fn["code"],
                    "label": label,
                })
                break

    out = os.path.join(_HERE, "staging", "security_vuln_candidates.py")
    write_staging(out, [
        "Auto-generated SecurityVuln candidates — REVIEW BEFORE MERGING "
        "into tasks/security_vuln.py",
        "Source: NVD CVE (CWE label + severity) -> GitHub fix commit "
        "(pre-fix vulnerable code).",
        "Code and labels are real; no model authored them. Skim each for "
        "self-containedness.",
        f"Generated: {date.today().isoformat()} by scripts/import_nvd.py "
        f"v2 — {len(entries)} candidates.",
    ], entries)

    by_class, by_tier = {}, {}
    for e in entries:
        by_class[e["label"]] = by_class.get(e["label"], 0) + 1
        by_tier[e["complexity"]] = by_tier.get(e["complexity"], 0) + 1
    print(f"\nWrote {len(entries)} candidates to {out}")
    print(f"  CVEs with GitHub refs examined: {examined} | code extracted: {extracted}")
    print(f"  By class: {by_class}")
    print(f"  By tier:  {by_tier}")
    if len(entries) < 70:
        print("  NOTE: under 70 — raise --cves-per-cwe and re-run.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
