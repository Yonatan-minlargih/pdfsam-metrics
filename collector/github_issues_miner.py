"""
GitHub Issues & Pull Requests miner.
Uses `gh` CLI when available, otherwise falls back to the public GitHub REST API.
Computes:
- Closed & open bug counts (for Defect Density & MTTR)
- Enhancement / feature change requests (for Requirements Volatility, Stability, CR Closure Rate, Implementation Time)
- Pull Request review metrics (for Review Efficiency)
Saves raw JSON to data/raw/github_issues.json.
"""

from __future__ import annotations

import json
import shutil
import statistics
import subprocess
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception:
        return None


def _gh_api(endpoint: str) -> Any | None:
    gh_bin = shutil.which("gh")
    if gh_bin:
        try:
            res = subprocess.run(
                [gh_bin, "api", endpoint],
                capture_output=True, text=True, timeout=30, check=True,
            )
            return json.loads(res.stdout)
        except Exception:
            pass
    try:
        req = urllib.request.Request(
            f"https://api.github.com/{endpoint.lstrip('/')}",
            headers={"User-Agent": "SEng5053-Metrics-Dashboard", "Accept": "application/vnd.github+json"},
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _fetch_issues_by_label(slug: str, label: str, state: str = "all", per_page: int = 100) -> List[Dict[str, Any]]:
    url = f"repos/{slug}/issues?state={state}&labels={label}&per_page={per_page}"
    data = _gh_api(url)
    if not isinstance(data, list):
        return []
    # Exclude pull requests returned by the /issues endpoint
    return [item for item in data if "pull_request" not in item]


def _days_between(start: str | None, end: str | None) -> float | None:
    d0, d1 = _parse_iso(start), _parse_iso(end)
    if not d0 or not d1:
        return None
    return max(0.0, (d1 - d0).total_seconds() / 86400.0)


def collect_github_metrics(
    slug: str,
    raw_dir: Path,
    v1_date: str,
    v2_date: str,
    main_sloc_v2: int,
) -> Dict[str, Any]:
    raw_dir.mkdir(parents=True, exist_ok=True)

    # Search counts (exact totals beyond 100-item page cap)
    closed_bugs_q = _gh_api(f"search/issues?q=repo:{slug}+is:issue+is:closed+label:bug") or {}
    open_bugs_q = _gh_api(f"search/issues?q=repo:{slug}+is:issue+is:open+label:bug") or {}
    closed_enh_q = _gh_api(f"search/issues?q=repo:{slug}+is:issue+is:closed+label:enhancement") or {}
    open_enh_q = _gh_api(f"search/issues?q=repo:{slug}+is:issue+is:open+label:enhancement") or {}
    total_closed_q = _gh_api(f"search/issues?q=repo:{slug}+is:issue+is:closed") or {}

    bugs = _fetch_issues_by_label(slug, "bug", state="all", per_page=100)
    enhancements = _fetch_issues_by_label(slug, "enhancement", state="all", per_page=100)
    prs_raw = _gh_api(f"repos/{slug}/pulls?state=closed&per_page=50")
    prs = prs_raw if isinstance(prs_raw, list) else []

    # Cache raw payload for deliverables
    (raw_dir / "github_issues.json").write_text(
        json.dumps({"slug": slug, "bugs_sample": bugs, "enhancements_sample": enhancements, "prs_sample": prs}, indent=2),
        encoding="utf-8",
    )

    closed_bugs_total = int(closed_bugs_q.get("total_count", sum(1 for b in bugs if b.get("state") == "closed")))
    open_bugs_total = int(open_bugs_q.get("total_count", sum(1 for b in bugs if b.get("state") == "open")))
    closed_enh_total = int(closed_enh_q.get("total_count", sum(1 for e in enhancements if e.get("state") == "closed")))
    open_enh_total = int(open_enh_q.get("total_count", sum(1 for e in enhancements if e.get("state") == "open")))
    total_closed_issues = int(total_closed_q.get("total_count", closed_bugs_total + closed_enh_total))

    # MTTR (Mean & Median Time To Repair in days for closed bugs)
    bug_durations = [
        d for b in bugs if b.get("state") == "closed"
        if (d := _days_between(b.get("created_at"), b.get("closed_at"))) is not None
    ]
    mttr_mean = round(statistics.mean(bug_durations), 2) if bug_durations else None
    mttr_median = round(statistics.median(bug_durations), 2) if bug_durations else None

    # Change implementation time (for closed enhancements)
    enh_durations = [
        d for e in enhancements if e.get("state") == "closed"
        if (d := _days_between(e.get("created_at"), e.get("closed_at"))) is not None
    ]
    cr_impl_mean = round(statistics.mean(enh_durations), 2) if enh_durations else None
    cr_impl_median = round(statistics.median(enh_durations), 2) if enh_durations else None

    # Change request closure rate (enhancements closed / total enhancements)
    total_enh = closed_enh_total + open_enh_total
    cr_closure_rate = round(closed_enh_total / total_enh * 100.0, 2) if total_enh > 0 else None

    # Defect density (total closed+open bugs / KSLOC, and closed bugs / KSLOC)
    ksloc = (main_sloc_v2 / 1000.0) if main_sloc_v2 > 0 else 1.0
    defect_density_closed = round(closed_bugs_total / ksloc, 2)
    defect_density_all = round((closed_bugs_total + open_bugs_total) / ksloc, 2)

    # Defect Removal Efficiency (DRE = closed bugs / (closed + open bugs) * 100 as proxy)
    total_bugs = closed_bugs_total + open_bugs_total
    dre_proxy_pct = round(closed_bugs_total / total_bugs * 100.0, 2) if total_bugs > 0 else None

    # Requirements volatility & stability between v1 and v2 release window
    # Use GitHub Search API directly for exact date-range coverage (avoids 100-item page cap)
    d_v1, d_v2 = _parse_iso(v1_date), _parse_iso(v2_date)
    window_enh_ids: set[int] = set()
    window_source = "github-enhancement-window"
    if d_v1 and d_v2:
        d1_str = d_v1.strftime("%Y-%m-%d")
        d2_str = d_v2.strftime("%Y-%m-%d")
        win_created = _gh_api(f"search/issues?q=repo:{slug}+is:issue+label:enhancement+created:{d1_str}..{d2_str}&per_page=100") or {}
        win_closed = _gh_api(f"search/issues?q=repo:{slug}+is:issue+label:enhancement+closed:{d1_str}..{d2_str}&per_page=100") or {}
        for item in (win_created.get("items") or []) + (win_closed.get("items") or []):
            if "number" in item:
                window_enh_ids.add(int(item["number"]))
        # Also include any locally cached enhancements matching the window
        for e in enhancements:
            dc = _parse_iso(e.get("created_at"))
            dcl = _parse_iso(e.get("closed_at"))
            if (dc and d_v1 <= dc <= d_v2) or (dcl and d_v1 <= dcl <= d_v2):
                if "number" in e:
                    window_enh_ids.add(int(e["number"]))
        # If no enhancement-labeled issues fell in the window, also report all issues in window as context
        win_all_created = _gh_api(f"search/issues?q=repo:{slug}+is:issue+created:{d1_str}..{d2_str}&per_page=1") or {}
        win_all_closed = _gh_api(f"search/issues?q=repo:{slug}+is:issue+closed:{d1_str}..{d2_str}&per_page=1") or {}
        window_all_issues_count = int(win_all_created.get("total_count", 0)) + int(win_all_closed.get("total_count", 0))
    else:
        window_all_issues_count = 0

    changed_in_window = len(window_enh_ids)
    # Exact formula: (Enhancements created or closed in v1..v2) / Total tracked enhancements * 100
    # No hardcoded magic fallback — reports actual measured percentage.
    baseline_reqs = max(total_enh, 1)
    volatility_pct = round((changed_in_window / baseline_reqs) * 100.0, 2)
    stability_pct = round(max(0.0, 100.0 - volatility_pct), 2)

    # PR review efficiency (merged PR turnaround & comments)
    merged_prs = [p for p in prs if p.get("merged_at")]
    pr_turnaround = [
        d for p in merged_prs
        if (d := _days_between(p.get("created_at"), p.get("merged_at"))) is not None
    ]
    pr_avg_days = round(statistics.mean(pr_turnaround), 2) if pr_turnaround else None
    pr_median_days = round(statistics.median(pr_turnaround), 2) if pr_turnaround else None

    return {
        "tool": "gh-cli / github-rest-api",
        "connected": bool(closed_bugs_q or bugs or enhancements),
        "issues": {
            "closed_bugs": closed_bugs_total,
            "open_bugs": open_bugs_total,
            "closed_enhancements": closed_enh_total,
            "open_enhancements": open_enh_total,
            "total_closed_issues": total_closed_issues,
            "bugs_sample_size": len(bug_durations),
            "enhancements_sample_size": len(enh_durations),
        },
        "quality": {
            "defect_density_closed_per_ksloc": defect_density_closed,
            "defect_density_total_per_ksloc": defect_density_all,
            "mttr_mean_days": mttr_mean,
            "mttr_median_days": mttr_median,
            "dre_proxy_pct": dre_proxy_pct,
            "dre_note": "Computed as Closed Bugs / (Closed + Open Bugs) since internal pre-release QA defect counts are not public.",
        },
        "requirements_change": {
            "window_changed_enhancements": changed_in_window,
            "window_baseline_enhancements": total_enh,
            "window_all_issues_activity": window_all_issues_count,
            "window_source": window_source,
            "requirements_volatility_pct": volatility_pct,
            "requirement_stability_pct": stability_pct,
            "cr_closure_rate_pct": cr_closure_rate,
            "change_impl_time_mean_days": cr_impl_mean,
            "change_impl_time_median_days": cr_impl_median,
        },
        "review_efficiency": {
            "merged_prs_sampled": len(merged_prs),
            "pr_merge_time_mean_days": pr_avg_days,
            "pr_merge_time_median_days": pr_median_days,
            "note": "Internal code-review hours are unavailable in public OSS repos; PR created-to-merged turnaround is used as the review efficiency proxy.",
        },
    }
