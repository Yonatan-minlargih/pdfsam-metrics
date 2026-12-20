"""
Git history miner wrapping `git` CLI.
Computes commit counts, history span, contributor stats, change impact (files & lines per commit),
traceability coverage (% of commits referencing issue IDs #<num>), and release-to-release churn.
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


def collect_git_metrics(repo_path: Path, v1: str, v2: str, raw_dir: Path) -> Dict[str, Any]:
    raw_dir.mkdir(parents=True, exist_ok=True)

    v1_count = int(_git(repo_path, ["rev-list", "--count", v1]) or 0)
    v2_count = int(_git(repo_path, ["rev-list", "--count", v2]) or 0)
    default_count = int(_git(repo_path, ["rev-list", "--count", "HEAD"]) or 0)

    first_date = _git(repo_path, ["log", "--format=%aI", "--reverse", "-n", "1"])
    # Reliable oldest commit date on v2
    log_dates = _git(repo_path, ["log", v2, "--format=%aI"]).splitlines()
    oldest_date = log_dates[-1] if log_dates else first_date
    v2_date = log_dates[0] if log_dates else ""
    v1_date = _git(repo_path, ["log", v1, "-n", "1", "--format=%aI"])

    # Delta between v1 and v2
    delta_raw = _git(repo_path, ["log", f"{v1}..{v2}", "--pretty=format:__COMMIT__|%H|%an|%aI|%s", "--shortstat"])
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

    # Filter out pure maven-release-plugin / translation commits for traceability option
    human_commits = [
        c for c in delta_commits
        if not c["message"].startswith("[maven-release-plugin]")
    ]
    traced_all = sum(1 for c in delta_commits if c["issue_refs"])
    traced_human = sum(1 for c in human_commits if c["issue_refs"])

    # Recent 200 commits on v2 for baseline traceability
    recent_msgs = _git(repo_path, ["log", v2, "-n", "200", "--pretty=format:%s"]).splitlines()
    recent_traced = sum(1 for m in recent_msgs if ISSUE_REF_RE.search(m))

    # Module churn between v1 and v2 (all files vs production Java src/main/java/*.java)
    numstat = _git(repo_path, ["diff", "--numstat", v1, v2]).splitlines()
    mod_churn: Counter = Counter()
    total_ins = 0
    total_del = 0
    java_main_ins = 0
    java_main_del = 0
    java_main_files = 0
    total_files_diff = len(numstat)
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

    # Average change impact per commit in v1..v2
    avg_files_per_commit = (
        round(sum(c["files_changed"] for c in delta_commits) / len(delta_commits), 2)
        if delta_commits else 0.0
    )
    avg_lines_per_commit = (
        round(sum(c["insertions"] + c["deletions"] for c in delta_commits) / len(delta_commits), 2)
        if delta_commits else 0.0
    )

    # Contributors
    author_counts = Counter(c["author"] for c in delta_commits)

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
        "v1": v1,
        "v2": v2,
        "v1_commit_count": v1_count,
        "v2_commit_count": v2_count,
        "head_commit_count": default_count,
        "oldest_commit_date": oldest_date,
        "v1_release_date": v1_date,
        "v2_release_date": v2_date,
        "history_span_months": span_months,
        "delta": {
            "commits": len(delta_commits),
            "human_commits": len(human_commits),
            "files_changed": total_files_diff,
            "insertions": total_ins,
            "deletions": total_del,
            "churn": total_ins + total_del,
            "java_main_files_changed": java_main_files,
            "java_main_insertions": java_main_ins,
            "java_main_deletions": java_main_del,
            "java_main_churn": java_main_ins + java_main_del,
            "avg_files_per_commit": avg_files_per_commit,
            "avg_lines_per_commit": avg_lines_per_commit,
            "top_churn_modules": [{"module": m, "churn": ch} for m, ch in mod_churn.most_common(10)],
            "contributors": [{"author": a, "commits": n} for a, n in author_counts.most_common(10)],
        },
        "traceability": {
            "delta_commits_with_issue_ref": traced_all,
            "delta_traceability_pct": round(traced_all / len(delta_commits) * 100.0, 2) if delta_commits else 0.0,
            "delta_human_traceability_pct": round(traced_human / len(human_commits) * 100.0, 2) if human_commits else 0.0,
            "recent_200_commits_traced": recent_traced,
            "recent_200_traceability_pct": round(recent_traced / len(recent_msgs) * 100.0, 2) if recent_msgs else 0.0,
        },
        "sample_delta_commits": delta_commits[:25],
    }

    (raw_dir / f"git_{v1}_to_{v2}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
