"""
GitHub Issues & Pull Requests miner.
Uses `gh` CLI when available, otherwise falls back to the public GitHub REST API.
Computes BOTH baseline (v1) and target (v2) snapshots from release-date cutoffs:
- Closed & open bug counts (for Defect Density, MTTR, DRE)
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
    return [item for item in data if "pull_request" not in item]


def _days_between(start: str | None, end: str | None) -> float | None:
    d0, d1 = _parse_iso(start), _parse_iso(end)
    if not d0 or not d1:
        return None
    return max(0.0, (d1 - d0).total_seconds() / 86400.0)


def _snapshot_as_of(bugs: List[Dict[str, Any]], enh: List[Dict[str, Any]], prs: List[Dict[str, Any]], cutoff: datetime | None, main_sloc: int) -> Dict[str, Any]:
    ksloc = (main_sloc / 1000.0) if main_sloc > 0 else 1.0

    def before(ts: str | None) -> bool:
        if cutoff is None:
            return True
        d = _parse_iso(ts)
        return d is not None and d <= cutoff

    closed_bugs = [b for b in bugs if b.get("closed_at") and before(b.get("closed_at"))]
    open_bugs = [b for b in bugs if before(b.get("created_at")) and (not b.get("closed_at") or not before(b.get("closed_at")))]

    bug_durations = [d for b in closed_bugs if (d := _days_between(b.get("created_at"), b.get("closed_at"))) is not None]
    total_bugs = len(closed_bugs) + len(open_bugs)

    closed_enh = [e for e in enh if e.get("closed_at") and before(e.get("closed_at"))]
    open_enh = [e for e in enh if before(e.get("created_at")) and (not e.get("closed_at") or not before(e.get("closed_at")))]
    enh_durations = [d for e in closed_enh if (d := _days_between(e.get("created_at"), e.get("closed_at"))) is not None]
    total_enh = len(closed_enh) + len(open_enh)

    merged_prs = [p for p in prs if p.get("merged_at") and before(p.get("merged_at"))]
    pr_durations = [d for p in merged_prs if (d := _days_between(p.get("created_at"), p.get("merged_at"))) is not None]

    return {
        "closed_bugs": len(closed_bugs),
        "open_bugs": len(open_bugs),
        "defect_density_closed": round(len(closed_bugs) / ksloc, 2),
        "defect_density_total": round(total_bugs / ksloc, 2),
        "mttr_mean_days": round(statistics.mean(bug_durations), 2) if bug_durations else None,
        "mttr_median_days": round(statistics.median(bug_durations), 2) if bug_durations else None,
        "dre_proxy_pct": round(len(closed_bugs) / total_bugs * 100.0, 2) if total_bugs > 0 else None,
        "bugs_n": len(bug_durations),
        "closed_enh": len(closed_enh),
        "open_enh": len(open_enh),
        "cr_closure_rate_pct": round(len(closed_enh) / total_enh * 100.0, 2) if total_enh > 0 else None,
        "cr_impl_mean_days": round(statistics.mean(enh_durations), 2) if enh_durations else None,
        "cr_impl_median_days": round(statistics.median(enh_durations), 2) if enh_durations else None,
        "enh_n": len(enh_durations),
        "pr_merge_mean_days": round(statistics.mean(pr_durations), 2) if pr_durations else None,
        "pr_merge_median_days": round(statistics.median(pr_durations), 2) if pr_durations else None,
        "pr_n": len(pr_durations),
    }


def _window_enh_activity(slug: str, enhancements: List[Dict[str, Any]], d_start: datetime | None, d_end: datetime | None, live: bool = True) -> tuple[int, int]:
    if not d_start or not d_end:
        return 0, 0
    ids: set[int] = set()
    for e in enhancements:
        dc = _parse_iso(e.get("created_at"))
        dcl = _parse_iso(e.get("closed_at"))
        if (dc and d_start <= dc <= d_end) or (dcl and d_start <= dcl <= d_end):
            if "number" in e:
                ids.add(int(e["number"]))
    all_events = 0
    if live:
        s1 = d_start.strftime("%Y-%m-%d")
        s2 = d_end.strftime("%Y-%m-%d")
        win_c = _gh_api(f"search/issues?q=repo:{slug}+is:issue+label:enhancement+created:{s1}..{s2}&per_page=100") or {}
        win_cl = _gh_api(f"search/issues?q=repo:{slug}+is:issue+label:enhancement+closed:{s1}..{s2}&per_page=100") or {}
        for item in (win_c.get("items") or []) + (win_cl.get("items") or []):
            if "number" in item:
                ids.add(int(item["number"]))
        all_c = _gh_api(f"search/issues?q=repo:{slug}+is:issue+created:{s1}..{s2}&per_page=1") or {}
        all_cl = _gh_api(f"search/issues?q=repo:{slug}+is:issue+closed:{s1}..{s2}&per_page=1") or {}
        all_events = int(all_c.get("total_count", 0)) + int(all_cl.get("total_count", 0))
    return len(ids), all_events


def collect_github_metrics(
    slug: str,
    raw_dir: Path,
    v1_date: str,
    v2_date: str,
    main_sloc_v2: int,
    main_sloc_v1: int = 0,
    v0_date: str = "",
) -> Dict[str, Any]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    sloc1 = main_sloc_v1 or main_sloc_v2

    # Exact totals via GitHub Search API
    closed_bugs_q = _gh_api(f"search/issues?q=repo:{slug}+is:issue+is:closed+label:bug") or {}
    open_bugs_q = _gh_api(f"search/issues?q=repo:{slug}+is:issue+is:open+label:bug") or {}
    closed_enh_q = _gh_api(f"search/issues?q=repo:{slug}+is:issue+is:closed+label:enhancement") or {}
    open_enh_q = _gh_api(f"search/issues?q=repo:{slug}+is:issue+is:open+label:enhancement") or {}
    total_closed_q = _gh_api(f"search/issues?q=repo:{slug}+is:issue+is:closed") or {}

    bugs = _fetch_issues_by_label(slug, "bug", state="all", per_page=100)
    enhancements = _fetch_issues_by_label(slug, "enhancement", state="all", per_page=100)
    prs_raw = _gh_api(f"repos/{slug}/pulls?state=closed&per_page=50")
    prs = prs_raw if isinstance(prs_raw, list) else []

    connected = bool(closed_bugs_q or bugs or enhancements)
    # Offline cache fallback if GitHub API is unreachable
    cache_path = raw_dir / "github_issues.json"
    if connected:
        cache_path.write_text(
            json.dumps({"slug": slug, "bugs_sample": bugs, "enhancements_sample": enhancements, "prs_sample": prs}, indent=2),
            encoding="utf-8",
        )
    elif cache_path.exists():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        bugs = cached.get("bugs_sample", [])
        enhancements = cached.get("enhancements_sample", [])
        prs = cached.get("prs_sample", [])

    closed_bugs_total = int(closed_bugs_q.get("total_count", sum(1 for b in bugs if b.get("state") == "closed")))
    open_bugs_total = int(open_bugs_q.get("total_count", sum(1 for b in bugs if b.get("state") == "open")))
    closed_enh_total = int(closed_enh_q.get("total_count", sum(1 for e in enhancements if e.get("state") == "closed")))
    open_enh_total = int(open_enh_q.get("total_count", sum(1 for e in enhancements if e.get("state") == "open")))
    total_closed_issues = int(total_closed_q.get("total_count", closed_bugs_total + closed_enh_total))

    d_v0 = _parse_iso(v0_date)
    d_v1 = _parse_iso(v1_date)
    d_v2 = _parse_iso(v2_date)

    snap_v1 = _snapshot_as_of(bugs, enhancements, prs, d_v1, sloc1)
    snap_v2 = _snapshot_as_of(bugs, enhancements, prs, d_v2, main_sloc_v2)
    snap_all = _snapshot_as_of(bugs, enhancements, prs, None, main_sloc_v2)

    # Window enhancement activity (v0..v1 and v1..v2)
    win_v1_enh, win_v1_all = _window_enh_activity(slug, enhancements, d_v0, d_v1, live=connected)
    win_v2_enh, win_v2_all = _window_enh_activity(slug, enhancements, d_v1, d_v2, live=connected)

    total_enh = max(closed_enh_total + open_enh_total, 1)
    vol_v1 = round(win_v1_enh / total_enh * 100.0, 2)
    stab_v1 = round(max(0.0, 100.0 - vol_v1), 2)
    vol_v2 = round(win_v2_enh / total_enh * 100.0, 2)
    stab_v2 = round(max(0.0, 100.0 - vol_v2), 2)

    last_enh_date = max((e["created_at"][:10] for e in enhancements if e.get("created_at")), default="N/A")

    return {
        "tool": "gh-cli / github-rest-api",
        "connected": connected,
        "last_enhancement_label_date": last_enh_date,
        "snapshots": {"v1": snap_v1, "v2": snap_v2, "all": snap_all},
        "issues": {
            "closed_bugs": closed_bugs_total,
            "open_bugs": open_bugs_total,
            "closed_enhancements": closed_enh_total,
            "open_enhancements": open_enh_total,
            "total_closed_issues": total_closed_issues,
            "bugs_sample_size": snap_all["bugs_n"],
            "enhancements_sample_size": snap_all["enh_n"],
        },
        "quality": {
            "defect_density_closed_v1_per_ksloc": snap_v1["defect_density_closed"],
            "defect_density_closed_per_ksloc": round(closed_bugs_total / (main_sloc_v2 / 1000.0), 2) if main_sloc_v2 > 0 else 0.0,
            "defect_density_total_per_ksloc": round((closed_bugs_total + open_bugs_total) / (main_sloc_v2 / 1000.0), 2) if main_sloc_v2 > 0 else 0.0,
            "mttr_mean_v1_days": snap_v1["mttr_mean_days"],
            "mttr_median_v1_days": snap_v1["mttr_median_days"],
            "mttr_mean_days": snap_all["mttr_mean_days"],
            "mttr_median_days": snap_all["mttr_median_days"],
            "dre_proxy_v1_pct": snap_v1["dre_proxy_pct"],
            "dre_proxy_pct": round(closed_bugs_total / max(1, closed_bugs_total + open_bugs_total) * 100.0, 2),
            "dre_note": "Computed as Closed Bugs / (Closed + Open Bugs) since internal pre-release QA defect counts are not public.",
        },
        "requirements_change": {
            "window_v1_changed_enhancements": win_v1_enh,
            "window_v1_all_issues_activity": win_v1_all,
            "requirements_volatility_v1_pct": vol_v1,
            "requirement_stability_v1_pct": stab_v1,
            "window_changed_enhancements": win_v2_enh,
            "window_baseline_enhancements": closed_enh_total + open_enh_total,
            "window_all_issues_activity": win_v2_all,
            "window_source": "github-enhancement-window",
            "requirements_volatility_pct": vol_v2,
            "requirement_stability_pct": stab_v2,
            "cr_closure_rate_v1_pct": snap_v1["cr_closure_rate_pct"],
            "cr_closure_rate_pct": snap_all["cr_closure_rate_pct"],
            "change_impl_time_mean_v1_days": snap_v1["cr_impl_mean_days"],
            "change_impl_time_mean_days": snap_all["cr_impl_mean_days"],
            "change_impl_time_median_days": snap_all["cr_impl_median_days"],
        },
        "review_efficiency": {
            "merged_prs_v1_sampled": snap_v1["pr_n"],
            "pr_merge_time_mean_v1_days": snap_v1["pr_merge_mean_days"],
            "merged_prs_sampled": snap_all["pr_n"],
            "pr_merge_time_mean_days": snap_all["pr_merge_mean_days"],
            "pr_merge_time_median_days": snap_all["pr_merge_median_days"],
            "note": "Internal code-review hours are unavailable in public OSS repos; PR created-to-merged turnaround is used as the review efficiency proxy.",
        },
    }
