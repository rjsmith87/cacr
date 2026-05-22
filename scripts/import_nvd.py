"""Real-data importer for the SecurityVuln task battery — NVD CVEs.

DATA SOURCE
    The National Vulnerability Database (NVD) CVE API 2.0:
    https://services.nvd.nist.gov/rest/json/cves/2.0

    The script queries NVD for real CVEs whose CWE maps onto one of the
    SecurityVuln task's five fixed vulnerability classes, and that mention
    Python. For each it records the real CVE id, the real CWE, the real
    CVSS severity, the description, and the reference links.

GOLD LABEL
    The task uses a CLOSED 5-class vocabulary (tasks/security_vuln.py
    VULN_TYPES) and scores by exact match. This script maps NVD's CWE id
    onto that vocabulary:

        CWE-89                      -> sql_injection
        CWE-79                      -> xss
        CWE-22 / CWE-23 / CWE-36    -> path_traversal
        CWE-798 / CWE-259 / CWE-321 -> hardcoded_secret
        CWE-502                     -> insecure_deserialization

    CVEs whose CWE is not in this map are skipped. NOTE: SSRF and timing
    attacks (suggested in the expansion plan) are NOT in VULN_TYPES — adding
    them would require changing the task's class list, prompt and evaluator,
    which is out of scope for an example-only expansion. Flag that decision
    separately if you want those classes.

WHAT THIS SCRIPT CANNOT DO — IMPORTANT
    NVD does not distribute vulnerable code. A CVE record is prose +
    metadata + reference links. So this importer produces, for each CVE, a
    fully-labelled entry with the `code` field left as a TODO marker plus
    the reference URLs. A human must paste in a faithful, representative
    vulnerable snippet from the linked advisory/PoC — that curation step is
    deliberately left to a person (an LLM writing the vulnerable code is the
    exact circular-evaluation problem this whole approach avoids).

    The script does the tedious, automatable part: finding and correctly
    labelling 70+ real, relevant CVEs. The human does the irreducible part.

DIFFICULTY
    Assigned by CVSS base severity as a transparent placeholder
    (LOW/MEDIUM -> easy, HIGH -> medium, CRITICAL -> hard). Re-tier by hand
    once the code snippets are in — snippet subtlety, not CVSS, is what the
    task's difficulty tiers actually mean.

OUTPUT
    scripts/staging/security_vuln_candidates.py — comment-annotated dicts in
    the tasks/security_vuln.py EXAMPLES format, `code` = TODO. Each dict is
    preceded by a provenance comment with the CVE id, CWE, severity and the
    reference URLs to curate the snippet from.

USAGE
    python scripts/import_nvd.py [--per-class N] [--api-key KEY]
    An NVD API key (free, https://nvd.nist.gov/developers/request-an-api-key)
    raises the rate limit; without one the script self-throttles.
"""

import argparse
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import date

NVD_API = "https://services.nvd.nist.gov/rest/json/cves/2.0"

# CWE id -> SecurityVuln VULN_TYPES class. Closed vocabulary; see docstring.
CWE_MAP = {
    "CWE-89": "sql_injection",
    "CWE-79": "xss",
    "CWE-22": "path_traversal", "CWE-23": "path_traversal", "CWE-36": "path_traversal",
    "CWE-798": "hardcoded_secret", "CWE-259": "hardcoded_secret", "CWE-321": "hardcoded_secret",
    "CWE-502": "insecure_deserialization",
}

TARGET = {"easy": 23, "medium": 24, "hard": 23}

_HERE = os.path.dirname(os.path.abspath(__file__))
_STAGING = os.path.join(_HERE, "staging")


def _severity_to_tier(sev: str) -> str:
    return {"LOW": "easy", "MEDIUM": "easy", "HIGH": "medium",
            "CRITICAL": "hard"}.get((sev or "").upper(), "medium")


def _nvd_get(params: dict, api_key: str | None) -> dict:
    url = f"{NVD_API}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "cacr-importer"})
    if api_key:
        req.add_header("apiKey", api_key)
    with urllib.request.urlopen(req, timeout=40) as resp:
        return json.loads(resp.read())


def _extract(cve_item: dict) -> dict | None:
    """Pull the fields we need from one NVD `vulnerabilities[].cve` object."""
    cve = cve_item.get("cve", {})
    cve_id = cve.get("id")

    # CWE — first weakness that maps onto our vocabulary.
    label = None
    for weakness in cve.get("weaknesses", []):
        for desc in weakness.get("description", []):
            if desc.get("value") in CWE_MAP:
                label = CWE_MAP[desc["value"]]
                cwe = desc["value"]
                break
        if label:
            break
    if not label:
        return None

    descriptions = cve.get("descriptions", [])
    text = next((d["value"] for d in descriptions if d.get("lang") == "en"), "")
    # Keep it Python-relevant — the task battery is Python code.
    if "python" not in text.lower():
        return None

    # CVSS severity (prefer v3.1, fall back to v3.0).
    metrics = cve.get("metrics", {})
    sev = ""
    for key in ("cvssMetricV31", "cvssMetricV30"):
        if metrics.get(key):
            sev = metrics[key][0].get("cvssData", {}).get("baseSeverity", "")
            break

    refs = [r.get("url") for r in cve.get("references", []) if r.get("url")]
    return {
        "cve_id": cve_id, "cwe": cwe, "label": label,
        "severity": sev, "complexity": _severity_to_tier(sev),
        "description": " ".join(text.split())[:300],
        "refs": refs[:4],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--per-class", type=int, default=20,
                    help="CVEs to request per CWE class before filtering")
    ap.add_argument("--api-key", default=os.environ.get("NVD_API_KEY"))
    args = ap.parse_args()

    # Politeness delay: NVD allows ~5 req/30s without a key, ~50 with one.
    delay = 1.0 if args.api_key else 6.5

    rows = []
    for cwe in sorted(set(CWE_MAP)):
        try:
            data = _nvd_get(
                {"cweId": cwe, "keywordSearch": "python",
                 "resultsPerPage": args.per_class},
                args.api_key,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"  {cwe}: request failed ({type(exc).__name__}: {exc})")
            time.sleep(delay)
            continue
        for item in data.get("vulnerabilities", []):
            row = _extract(item)
            if row:
                rows.append(row)
        print(f"  {cwe}: {len(data.get('vulnerabilities', []))} CVEs fetched")
        time.sleep(delay)

    # De-dup by CVE id.
    seen, uniq = set(), []
    for r in rows:
        if r["cve_id"] in seen:
            continue
        seen.add(r["cve_id"])
        uniq.append(r)

    os.makedirs(_STAGING, exist_ok=True)
    out_path = os.path.join(_STAGING, "security_vuln_candidates.py")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("# Auto-generated SecurityVuln candidates — REVIEW BEFORE "
                "MERGING into tasks/security_vuln.py\n")
        f.write("# Source: NVD CVE API 2.0. Labels (CWE-derived) and "
                "severity are real.\n")
        f.write("# ACTION REQUIRED: the `code` field is a TODO — paste a "
                "faithful vulnerable\n")
        f.write("# snippet curated by a human from the reference URLs. Do "
                "NOT have a model write it.\n")
        f.write(f"# Generated: {date.today().isoformat()} by "
                f"scripts/import_nvd.py — {len(uniq)} CVEs.\n")
        f.write("# --- expanded battery (examples 31-100) ---\n\n")
        for r in uniq:
            f.write(f"    # {r['cve_id']} | {r['cwe']} -> {r['label']} | "
                    f"severity={r['severity']} | tier={r['complexity']}\n")
            f.write(f"    # desc: {r['description']}\n")
            for url in r["refs"]:
                f.write(f"    # ref: {url}\n")
            f.write("    {\n")
            f.write(f"        \"complexity\": \"{r['complexity']}\",\n")
            f.write("        \"code\": '''\\\n")
            f.write(f"# TODO_REVIEW: paste a faithful vulnerable snippet for "
                    f"{r['cve_id']} from the ref URLs above.\n")
            f.write("''',\n")
            f.write(f"        \"label\": \"{r['label']}\",\n")
            f.write("    },\n\n")

    by_class = {}
    for r in uniq:
        by_class[r["label"]] = by_class.get(r["label"], 0) + 1
    print(f"\nWrote {len(uniq)} CVE candidates to {out_path}")
    print(f"By class: {by_class}")
    print(f"Target after human snippet curation: 70 (tiers ~{TARGET}).")
    if len(uniq) < 70:
        print("NOTE: fewer than 70 — widen --per-class or relax the "
              "Python-keyword filter, then re-run.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
