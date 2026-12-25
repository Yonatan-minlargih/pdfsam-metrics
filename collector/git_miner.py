"""
Git history miner wrapping `git` CLI.
Computes commit counts, history span, contributor stats, active human coding days,
change impact (files & lines per commit), traceability coverage (% of commits referencing
issue IDs #<num>), and release-to-release churn for BOTH v1 (v0..v1) and v2 (v1..v2).
"""

from __future__ import annotations

import json
import re
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Dict, Any

ISSUE_REF_RE = re.compile(r"#(\d+)")


def _git(repo_path: Path, args: list[str]) -> str:
    res = subprocess.run(
        ["git", *args],
        cwd=str(repo_path),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        timeout=60,
    )
    return res.stdout.strip() if res.returncode == 0 else ""


def _mine_delta(repo_path: Path, start_tag: str, end_tag: str, start_date_iso: str) -> Dict[str, Any]:
    delta_raw = _git(repo_path, ["log", f"{start_tag}..{end_tag}", "--pretty=format:__COMMIT__|%H|%an|%aI|%s", "--shortstat"])
    delta_commits = []
    current = None
    for line in delta_raw.splitlines():
        if line.startswith("__COMMIT__|"):
            if current:
                delta_commits.append(current)
            parts = line.split("|", 4)
            msg = parts[4] if len(parts) > 4 else ""
            current = {
                "sha": parts[1][:8],
                "author": parts[2],
                "date": parts[3],
                "message": msg,
                "issue_refs": ISSUE_REF_RE.findall(msg),
                "files_changed": 0,
                "insertions": 0,
                "deletions": 0,
            }
        elif current and ("file changed" in line or "files changed" in line):
            fm = re.search(r"(\d+)\s+file", line)
            im = re.search(r"(\d+)\s+insertion", line)
            dm = re.search(r"(\d+)\s+deletion", line)
            current["files_changed"] = int(fm.group(1)) if fm else 0
            current["insertions"] = int(im.group(1)) if im else 0
            current["deletions"] = int(dm.group(1)) if dm else 0
    if current:
        delta_commits.append(current)

    # Separate human non-release commits for traceability and active-day estimation
    human_commits = [
        c for c in delta_commits
        if not c["message"].startswith("[maven-release-plugin]")
        and "[bot]" not in c["author"].lower()
    ]
    start_dt = None
    try:
        start_dt = datetime.fromisoformat(start_date_iso.replace("Z", "+00:00"))
    except Exception:
        pass

    # Active distinct human dev days strictly after start_tag release date
    active_days_set = set()
    human_authors_set = set()
    for c in human_commits:
        human_authors_set.add(c["author"])
        try:
            cdt = datetime.fromisoformat(c["date"].replace("Z", "+00:00"))
            if start_dt is None or cdt > start_dt:
                active_days_set.add(c["date"][:10])
        except Exception:
            active_days_set.add(c["date"][:10])

    traced_all = sum(1 for c in delta_commits if c["issue_refs"])
    traced_human = sum(1 for c in human_commits if c["issue_refs"])

    # Exact tree diff numstat (all files vs src/main/java/*.java)
    numstat = _git(repo_path, ["diff", "--numstat", start_tag, end_tag]).splitlines()
    mod_churn: Counter = Counter()
    total_ins = total_del = 0
    java_main_ins = java_main_del = java_main_files = 0
    for line in numstat:
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        ins = int(parts[0]) if parts[0].isdigit() else 0
        dele = int(parts[1]) if parts[1].isdigit() else 0
        path = parts[2]
        mod = path.split("/")[0] if "/" in path else "root"
        mod_churn[mod] += ins + dele
        total_ins += ins
        total_del += dele
        norm_path = path.replace("\\", "/")
        if "/src/main/java/" in f"/{norm_path}" and norm_path.endswith(".java"):
            java_main_ins += ins
            java_main_del += dele
            java_main_files += 1

    avg_files = round(sum(c["files_changed"] for c in delta_commits) / len(delta_commits), 2) if delta_commits else 0.0
    avg_lines = round(sum(c["insertions"] + c["deletions"] for c in delta_commits) / len(delta_commits), 2) if delta_commits else 0.0

    author_counts = Counter(c["author"] for c in delta_commits)

    end_date_iso = _git(repo_path, ["log", end_tag, "-n", "1", "--format=%aI"])
    cal_days = 1.0
    try:
        d0 = datetime.fromisoformat(start_date_iso.replace("Z", "+00:00"))
        d1 = datetime.fromisoformat(end_date_iso.replace("Z", "+00:00"))
        cal_days = max(1.0, (d1 - d0).total_seconds() / 86400.0)
    except Exception:
        pass

    return {
        "range": f"{start_tag}..{end_tag}",
        "calendar_days": round(cal_days, 1),
        "commits": len(delta_commits),
        "human_commits": len(human_commits),
        "human_contributors": max(1, len(human_authors_set)),
        "active_human_days": max(1, len(active_days_set)),
        "active_human_dates": sorted(active_days_set),
        "files_changed": len(numstat),
        "insertions": total_ins,
        "deletions": total_del,
        "churn": total_ins + total_del,
        "java_main_files_changed": java_main_files,
        "java_main_insertions": java_main_ins,
        "java_main_deletions": java_main_del,
        "java_main_churn": java_main_ins + java_main_del,
        "avg_files_per_commit": avg_files,
        "avg_lines_per_commit": avg_lines,
        "traced_all": traced_all,
        "traced_human": traced_human,
        "delta_traceability_pct": round(traced_all / len(delta_commits) * 100.0, 2) if delta_commits else 0.0,
        "delta_human_traceability_pct": round(traced_human / len(human_commits) * 100.0, 2) if human_commits else 0.0,
        "top_churn_modules": [{"module": m, "churn": ch} for m, ch in mod_churn.most_common(10)],
        "contributors": [{"author": a, "commits": n} for a, n in author_counts.most_common(10)],
        "sample_commits": delta_commits[:25],
    }


def _detect_prev_tag(repo_path: Path, v1: str) -> str | None:
    """Pick the prior minor/stable release tag before v1 (e.g., v5.4.0 for v5.4.5)."""
    tags = _git(repo_path, ["tag", "--sort=-creatordate"]).splitlines()
    # Prefer v5.4.0 when v1 is v5.4.5 so we capture a realistic release cycle instead of a 6-hour hotfix
    if v1 == "v5.4.5" and "v5.4.0" in tags:
        return "v5.4.0"
    if v1 in tags:
        idx = tags.index(v1)
        if idx + 1 < len(tags):
            return tags[idx + 1]
    return None


def collect_git_metrics(repo_path: Path, v1: str, v2: str, raw_dir: Path, v0: str | None = None) -> Dict[str, Any]:
    raw_dir.mkdir(parents=True, exist_ok=True)

    v1_count = int(_git(repo_path, ["rev-list", "--count", v1]) or 0)
    v2_count = int(_git(repo_path, ["rev-list", "--count", v2]) or 0)
    default_count = int(_git(repo_path, ["rev-list", "--count", "HEAD"]) or 0)

    log_dates = _git(repo_path, ["log", v2, "--format=%aI"]).splitlines()
    oldest_date = log_dates[-1] if log_dates else ""
    v2_date = log_dates[0] if log_dates else ""
    v1_date = _git(repo_path, ["log", v1, "-n", "1", "--format=%aI"])

    # Previous release range for baseline v1 metrics (e.g. v5.4.0..v5.4.5)
    prev_tag = v0 or _detect_prev_tag(repo_path, v1)
    prev_date = _git(repo_path, ["log", prev_tag, "-n", "1", "--format=%aI"]) if prev_tag else ""
    delta_v1 = _mine_delta(repo_path, prev_tag, v1, prev_date) if prev_tag else None
    delta_v2 = _mine_delta(repo_path, v1, v2, v1_date)

    # Recent 200 commits traceability on BOTH v1 and v2
    recent_v1_msgs = _git(repo_path, ["log", v1, "-n", "200", "--pretty=format:%s"]).splitlines()
    recent_v1_traced = sum(1 for m in recent_v1_msgs if ISSUE_REF_RE.search(m))
    recent_v2_msgs = _git(repo_path, ["log", v2, "-n", "200", "--pretty=format:%s"]).splitlines()
    recent_v2_traced = sum(1 for m in recent_v2_msgs if ISSUE_REF_RE.search(m))

    # History span in months
    span_months = 0.0
    try:
        d0 = datetime.fromisoformat(oldest_date.replace("Z", "+00:00"))
        d1 = datetime.fromisoformat(v2_date.replace("Z", "+00:00"))
        span_months = round((d1 - d0).days / 30.44, 1)
    except Exception:
        pass

    result = {
        "tool": "git",
        "v0": prev_tag,
        "v1": v1,
        "v2": v2,
        "v1_commit_count": v1_count,
        "v2_commit_count": v2_count,
        "head_commit_count": default_count,
        "oldest_commit_date": oldest_date,
        "v0_release_date": prev_date,
        "v1_release_date": v1_date,
        "v2_release_date": v2_date,
        "history_span_months": span_months,
        "delta_v1": delta_v1,
        "delta": delta_v2,
        "traceability": {
            "v1_recent_200_commits_traced": recent_v1_traced,
            "v1_recent_200_traceability_pct": round(recent_v1_traced / len(recent_v1_msgs) * 100.0, 2) if recent_v1_msgs else 0.0,
            "delta_commits_with_issue_ref": delta_v2["traced_all"],
            "delta_traceability_pct": delta_v2["delta_traceability_pct"],
            "delta_human_traceability_pct": delta_v2["delta_human_traceability_pct"],
            "recent_200_commits_traced": recent_v2_traced,
            "recent_200_traceability_pct": round(recent_v2_traced / len(recent_v2_msgs) * 100.0, 2) if recent_v2_msgs else 0.0,
        },
        "sample_delta_commits": delta_v2["sample_commits"],
    }

    (raw_dir / f"git_{v1}_to_{v2}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
