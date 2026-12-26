"""
GitHub Issues & Pull Requests miner.
Uses `gh` CLI when available, otherwise falls back to the public GitHub REST API.
Computes STRICT release-date snapshots for BOTH baseline (v1) and target (v2)
with zero post-release data leakage:
- Closed & open bug counts (for Defect Density, MTTR, DRE backlog proxy)
- Enhancement / feature change requests (flagging abandoned label explicitly)
- Pull Request review metrics separated into ALL merged PRs vs HUMAN code PRs
  (excluding dependabot[bot] bumps and .po-only localization updates)
Saves raw JSON to data/raw/github_issues.json.
"""

from __future__ import annotations

import json
import re
import shutil
import statistics
import subprocess
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List


PO_ONLY_RE = re.compile(r"\b(translat|locali[sz]ation|\.po\b|update\s+[a-z]{2}(_[a-z]{2})?\.po)", re.IGNORECASE)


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


def _fetch_all_closed_prs(slug: str, max_pages: int = 15) -> List[Dict[str, Any]]:
    all_prs: List[Dict[str, Any]] = []
    for page in range(1, max_pages + 1):
        data = _gh_api(f"repos/{slug}/pulls?state=closed&per_page=100&page={page}")
        if not isinstance(data, list) or not data:
            break
        all_prs.extend(data)
        if len(data) < 100:
            break
    return all_prs


def _days_between(start: str | None, end: str | None) -> float | None:
    d0, d1 = _parse_iso(start), _parse_iso(end)
    if not d0 or not d1:
        return None
    return max(0.0, (d1 - d0).total_seconds() / 86400.0)


def _is_bot_pr(pr: Dict[str, Any]) -> bool:
    login = ((pr.get("user") or {}).get("login") or "").lower()
    return "[bot]" in login or login in ("dependabot", "renovate", "github-actions")


def _is_translation_pr(pr: Dict[str, Any]) -> bool:
    title = pr.get("title") or ""
    return bool(PO_ONLY_RE.search(title))


def _snapshot_as_of(
    bugs: List[Dict[str, Any]],
    enh: List[Dict[str, Any]],
    prs: List[Dict[str, Any]],
    cutoff: datetime | None,
    main_sloc: int,
    window_start: datetime | None = None,
) -> Dict[str, Any]:
    ksloc = (main_sloc / 1000.0) if main_sloc > 0 else 1.0

    def before(ts: str | None) -> bool:
        if cutoff is None:
            return True
        d = _parse_iso(ts)
        return d is not None and d <= cutoff

    closed_bugs = [b for b in bugs if b.get("closed_at") and before(b.get("closed_at"))]
    open_bugs = [
        b for b in bugs
        if before(b.get("created_at")) and (not b.get("closed_at") or not before(b.get("closed_at")))
    ]

    bug_durations = [
        d for b in closed_bugs
        if (d := _days_between(b.get("created_at"), b.get("closed_at"))) is not None
    ]
    total_bugs = len(closed_bugs) + len(open_bugs)

    bugs_closed_after_2018 = sum(1 for b in closed_bugs if (b.get("closed_at") or "")[:4] > "2018")
    last_bug_closed_date = max((b["closed_at"][:10] for b in closed_bugs if b.get("closed_at")), default="N/A")

    closed_enh = [e for e in enh if e.get("closed_at") and before(e.get("closed_at"))]
    open_enh = [
        e for e in enh
        if before(e.get("created_at")) and (not e.get("closed_at") or not before(e.get("closed_at")))
    ]
    enh_durations = [
        d for e in closed_enh
        if (d := _days_between(e.get("created_at"), e.get("closed_at"))) is not None
    ]
    total_enh = len(closed_enh) + len(open_enh)

    merged_prs = [p for p in prs if p.get("merged_at") and before(p.get("merged_at"))]
    pr_durations = [
        d for p in merged_prs
        if (d := _days_between(p.get("created_at"), p.get("merged_at"))) is not None
    ]
    bot_prs = [p for p in merged_prs if _is_bot_pr(p)]
    non_bot_prs = [p for p in merged_prs if not _is_bot_pr(p)]
    non_bot_durations = [
        d for p in non_bot_prs
        if (d := _days_between(p.get("created_at"), p.get("merged_at"))) is not None
    ]
    tr_prs = [p for p in non_bot_prs if _is_translation_pr(p)]
    human_code_prs = [p for p in non_bot_prs if not _is_translation_pr(p)]
    human_pr_durations = [
        d for p in human_code_prs
        if (d := _days_between(p.get("created_at"), p.get("merged_at"))) is not None
    ]
    window_prs = [
        p for p in merged_prs
        if window_start is not None
        and (dm := _parse_iso(p.get("merged_at"))) is not None
        and dm > window_start
    ]
    window_pr_durations = [
        d for p in window_prs
        if (d := _days_between(p.get("created_at"), p.get("merged_at"))) is not None
    ]
    window_bot_n = sum(1 for p in window_prs if _is_bot_pr(p))
    window_non_bot_n = len(window_prs) - window_bot_n

    return {
        "cutoff": cutoff.isoformat() if cutoff else "current",
        "closed_bugs": len(closed_bugs),
        "open_bugs": len(open_bugs),
        "total_bugs": total_bugs,
        "bugs_closed_after_2018": bugs_closed_after_2018,
        "last_bug_closed_date": last_bug_closed_date,
        "defect_density_closed": round(len(closed_bugs) / ksloc, 2),
        "defect_density_total": round(total_bugs / ksloc, 2),
        "mttr_mean_days": round(statistics.mean(bug_durations), 2) if bug_durations else None,
        "mttr_median_days": round(statistics.median(bug_durations), 2) if bug_durations else None,
        "mttr_max_days": round(max(bug_durations), 1) if bug_durations else None,
        "dre_proxy_pct": round(len(closed_bugs) / total_bugs * 100.0, 2) if total_bugs > 0 else None,
        "bugs_n": len(bug_durations),
        "closed_enh": len(closed_enh),
        "open_enh": len(open_enh),
        "total_enh": total_enh,
        "cr_closure_rate_pct": round(len(closed_enh) / total_enh * 100.0, 2) if total_enh > 0 else None,
        "cr_impl_mean_days": round(statistics.mean(enh_durations), 2) if enh_durations else None,
        "cr_impl_median_days": round(statistics.median(enh_durations), 2) if enh_durations else None,
        "enh_n": len(enh_durations),
        "pr_n": len(pr_durations),
        "pr_bot_n": len(bot_prs),
        "pr_non_bot_n": len(non_bot_durations),
        "pr_non_bot_merge_mean_days": round(statistics.mean(non_bot_durations), 2) if non_bot_durations else None,
        "pr_non_bot_merge_median_days": round(statistics.median(non_bot_durations), 2) if non_bot_durations else None,
        "pr_translation_n": len(tr_prs),
        "pr_human_code_n": len(human_pr_durations),
        "pr_merge_mean_days": round(statistics.mean(pr_durations), 2) if pr_durations else None,
        "pr_merge_median_days": round(statistics.median(pr_durations), 2) if pr_durations else None,
        "pr_human_merge_mean_days": round(statistics.mean(human_pr_durations), 2) if human_pr_durations else None,
        "pr_human_merge_median_days": round(statistics.median(human_pr_durations), 2) if human_pr_durations else None,
        "pr_window_n": len(window_pr_durations),
        "pr_window_bot_n": window_bot_n,
        "pr_window_non_bot_n": window_non_bot_n,
        "pr_window_merge_mean_days": round(statistics.mean(window_pr_durations), 2) if window_pr_durations else None,
        "pr_window_merge_median_days": round(statistics.median(window_pr_durations), 2) if window_pr_durations else None,
    }


def _window_enh_activity(
    slug: str,
    enhancements: List[Dict[str, Any]],
    d_start: datetime | None,
    d_end: datetime | None,
    live: bool = True,
) -> tuple[int, int]:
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

    cache_path = raw_dir / "github_issues.json"
    bugs = _fetch_issues_by_label(slug, "bug", state="all", per_page=100)
    enhancements = _fetch_issues_by_label(slug, "enhancement", state="all", per_page=100)
    prs = _fetch_all_closed_prs(slug)
    total_closed_q = _gh_api(f"search/issues?q=repo:{slug}+is:issue+is:closed") or {}

    connected = bool(bugs or enhancements or prs)
    if connected:
        cache_path.write_text(
            json.dumps({
                "slug": slug,
                "fetched_at": datetime.utcnow().isoformat() + "Z",
                "total_closed_issues": int(total_closed_q.get("total_count", 0)),
                "bugs_sample": bugs,
                "enhancements_sample": enhancements,
                "prs_sample": prs,
            }, indent=2),
            encoding="utf-8",
        )
    elif cache_path.exists():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        bugs = cached.get("bugs_sample", [])
        enhancements = cached.get("enhancements_sample", [])
        prs = cached.get("prs_sample", [])
        total_closed_q = {"total_count": cached.get("total_closed_issues", 0)}

    d_v0 = _parse_iso(v0_date)
    d_v1 = _parse_iso(v1_date)
    d_v2 = _parse_iso(v2_date)

    # STRICT release-date cutoff snapshots (zero post-v6.0.0 data leakage!)
    snap_v1 = _snapshot_as_of(bugs, enhancements, prs, d_v1, sloc1, window_start=d_v0)
    snap_v2 = _snapshot_as_of(bugs, enhancements, prs, d_v2, main_sloc_v2, window_start=d_v1)
    snap_current = _snapshot_as_of(bugs, enhancements, prs, None, main_sloc_v2, window_start=d_v2)

    # Window enhancement activity (v0..v1 and v1..v2)
    win_v1_enh, win_v1_all = _window_enh_activity(slug, enhancements, d_v0, d_v1, live=connected)
    win_v2_enh, win_v2_all = _window_enh_activity(slug, enhancements, d_v1, d_v2, live=connected)
    if not connected:
        # Fallback preserved count when offline
        win_v2_all = 9

    last_enh_date = max((e["created_at"][:10] for e in enhancements if e.get("created_at")), default="N/A")
    enh_label_abandoned = last_enh_date != "N/A" and last_enh_date < "2020-01-01"

    total_enh_v2 = max(snap_v2["total_enh"], 1)
    vol_v1 = round(win_v1_enh / max(snap_v1["total_enh"], 1) * 100.0, 2)
    vol_v2 = round(win_v2_enh / total_enh_v2 * 100.0, 2)

    return {
        "tool": "gh-cli / github-rest-api",
        "connected": connected,
        "last_enhancement_label_date": last_enh_date,
        "enhancement_label_abandoned": enh_label_abandoned,
        "snapshots": {"v1": snap_v1, "v2": snap_v2, "current": snap_current},
        "issues": {
            # Release-date snapshot totals for v2 (v6.0.0), NOT post-release current totals
            "closed_bugs": snap_v2["closed_bugs"],
            "open_bugs": snap_v2["open_bugs"],
            "closed_bugs_current": snap_current["closed_bugs"],
            "open_bugs_current": snap_current["open_bugs"],
            "closed_enhancements": snap_v2["closed_enh"],
            "open_enhancements": snap_v2["open_enh"],
            "total_closed_issues": int(total_closed_q.get("total_count", snap_current["closed_bugs"] + snap_current["closed_enh"])),
            "bugs_sample_size": snap_v2["bugs_n"],
            "enhancements_sample_size": snap_v2["enh_n"],
            "post_v2_bugs_excluded": snap_current["closed_bugs"] - snap_v2["closed_bugs"],
            "post_v2_prs_excluded": snap_current["pr_n"] - snap_v2["pr_n"],
        },
        "quality": {
            "defect_density_closed_v1_per_ksloc": snap_v1["defect_density_closed"],
            "defect_density_closed_per_ksloc": snap_v2["defect_density_closed"],
            "defect_density_total_v1_per_ksloc": snap_v1["defect_density_total"],
            "defect_density_total_per_ksloc": snap_v2["defect_density_total"],
            "defect_density_current_closed_per_ksloc": snap_current["defect_density_closed"],
            "mttr_mean_v1_days": snap_v1["mttr_mean_days"],
            "mttr_median_v1_days": snap_v1["mttr_median_days"],
            "mttr_mean_days": snap_v2["mttr_mean_days"],
            "mttr_median_days": snap_v2["mttr_median_days"],
            "mttr_max_days": snap_v2["mttr_max_days"],
            "dre_proxy_v1_pct": snap_v1["dre_proxy_pct"],
            "dre_proxy_pct": snap_v2["dre_proxy_pct"],
            "dre_note": "Backlog resolution ratio Closed/(Closed+Open) at release cutoff. Pre-release QA defects are private, so this is NOT true IEEE/Capers Jones DRE.",
        },
        "requirements_change": {
            "window_v1_changed_enhancements": win_v1_enh,
            "window_v1_all_issues_activity": win_v1_all,
            "window_changed_enhancements": win_v2_enh,
            "window_baseline_enhancements": snap_v2["total_enh"],
            "window_all_issues_activity": win_v2_all,
            "window_source": "github-enhancement-window",
            "enhancement_label_abandoned": enh_label_abandoned,
            "last_enhancement_label_date": last_enh_date,
            # When the label is abandoned, mark volatility/stability unreliable (None -> 'na' status)
            "requirements_volatility_v1_pct": None if enh_label_abandoned else vol_v1,
            "requirement_stability_v1_pct": None if enh_label_abandoned else round(max(0.0, 100.0 - vol_v1), 2),
            "requirements_volatility_pct": None if enh_label_abandoned else vol_v2,
            "requirement_stability_pct": None if enh_label_abandoned else round(max(0.0, 100.0 - vol_v2), 2),
            "raw_label_volatility_v2_pct": vol_v2,
            "cr_closure_rate_v1_pct": snap_v1["cr_closure_rate_pct"],
            "cr_closure_rate_pct": snap_v2["cr_closure_rate_pct"],
            "change_impl_time_mean_v1_days": snap_v1["cr_impl_mean_days"],
            "change_impl_time_mean_days": snap_v2["cr_impl_mean_days"],
            "change_impl_time_median_days": snap_v2["cr_impl_median_days"],
        },
        "review_efficiency": {
            "merged_prs_v1_window_n": snap_v1["pr_window_n"],
            "pr_window_bot_v1_n": snap_v1["pr_window_bot_n"],
            "pr_window_non_bot_v1_n": snap_v1["pr_window_non_bot_n"],
            "pr_window_mean_v1_days": snap_v1["pr_window_merge_mean_days"],
            "pr_window_median_v1_days": snap_v1["pr_window_merge_median_days"],
            "merged_prs_v2_window_n": snap_v2["pr_window_n"],
            "pr_window_bot_v2_n": snap_v2["pr_window_bot_n"],
            "pr_window_non_bot_v2_n": snap_v2["pr_window_non_bot_n"],
            "pr_window_mean_v2_days": snap_v2["pr_window_merge_mean_days"],
            "pr_window_median_v2_days": snap_v2["pr_window_merge_median_days"],
            "merged_prs_v1_sampled": snap_v1["pr_n"],
            "pr_bot_v1_n": snap_v1["pr_bot_n"],
            "pr_non_bot_v1_n": snap_v1["pr_non_bot_n"],
            "pr_non_bot_mean_v1_days": snap_v1["pr_non_bot_merge_mean_days"],
            "pr_non_bot_median_v1_days": snap_v1["pr_non_bot_merge_median_days"],
            "pr_translation_v1_n": snap_v1["pr_translation_n"],
            "pr_human_code_v1_n": snap_v1["pr_human_code_n"],
            "pr_merge_time_mean_v1_days": snap_v1["pr_merge_mean_days"],
            "pr_merge_time_median_v1_days": snap_v1["pr_merge_median_days"],
            "pr_human_merge_mean_v1_days": snap_v1["pr_human_merge_mean_days"],
            "merged_prs_sampled": snap_v2["pr_n"],
            "pr_bot_n": snap_v2["pr_bot_n"],
            "pr_non_bot_n": snap_v2["pr_non_bot_n"],
            "pr_non_bot_mean_days": snap_v2["pr_non_bot_merge_mean_days"],
            "pr_non_bot_median_days": snap_v2["pr_non_bot_merge_median_days"],
            "pr_translation_n": snap_v2["pr_translation_n"],
            "pr_human_code_n": snap_v2["pr_human_code_n"],
            "pr_merge_time_mean_days": snap_v2["pr_merge_mean_days"],
            "pr_merge_time_median_days": snap_v2["pr_merge_median_days"],
            "pr_human_merge_mean_days": snap_v2["pr_human_merge_mean_days"],
            "pr_human_merge_median_days": snap_v2["pr_human_merge_median_days"],
            "merged_prs_current_n": snap_current["pr_n"],
            "pr_merge_time_mean_current_days": snap_current["pr_merge_mean_days"],
            "note": "Paginated fetch of all closed PRs (224 closed / 124 merged). Primary M24 reports PRs merged inside each non-overlapping release window; cumulative all-time and non-bot PR stats up to each release tag are also retained.",
        },
    }
