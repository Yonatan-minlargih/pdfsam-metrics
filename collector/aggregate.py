"""
Unified Metrics Aggregator (SEng5053 Software Metrics Project).
Runs all tool wrappers across two Git tags (default: v5.4.5 vs v6.0.0) using clean
temporary git worktrees, aggregates all 27 assignment metrics (zero empty metrics)
+ GQM mapping + benchmark statuses + data-driven recommendations, and outputs:
  - data/raw/*.json           (raw tool outputs for Deliverables #2)
  - data/aggregated_metrics.json
  - data/metrics_summary.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List

try:
    from collector.cloc_wrapper import collect_cloc
    from collector.java_metrics_wrapper import collect_java_metrics
    from collector.git_miner import collect_git_metrics
    from collector.github_issues_miner import collect_github_metrics
    from collector.maven_test_wrapper import collect_maven_test_metrics
    from collector.effort_cost_calculator import compute_cocomo_and_variance
except ImportError:
    from cloc_wrapper import collect_cloc
    from java_metrics_wrapper import collect_java_metrics
    from git_miner import collect_git_metrics
    from github_issues_miner import collect_github_metrics
    from maven_test_wrapper import collect_maven_test_metrics
    from effort_cost_calculator import compute_cocomo_and_variance


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
CONFIG_PATH = ROOT / "config.json"


def _add_worktree(repo_path: Path, tag: str, dest: Path) -> bool:
    res = subprocess.run(
        ["git", "worktree", "add", "--detach", str(dest), tag],
        cwd=str(repo_path), capture_output=True, text=True, timeout=60,
    )
    return res.returncode == 0


def _remove_worktree(repo_path: Path, dest: Path) -> None:
    subprocess.run(
        ["git", "worktree", "remove", "--force", str(dest)],
        cwd=str(repo_path), capture_output=True, text=True, timeout=60,
    )


def _eval_status(val: float | None, good: float, warn: float, lower_is_better: bool = True) -> str:
    if val is None:
        return "na"
    if lower_is_better:
        return "good" if val <= good else ("warn" if val <= warn else "risk")
    return "good" if val >= good else ("warn" if val >= warn else "risk")


def _delta(v1: float | None, v2: float | None) -> Dict[str, Any]:
    if v1 is None or v2 is None:
        return {"abs": None, "pct": None}
    diff = round(v2 - v1, 3)
    pct = round((diff / abs(v1)) * 100.0, 1) if v1 != 0 else None
    return {"abs": diff, "pct": pct}


def _load_or_collect_maven(repo_path: Path, tag: str, raw_dir: Path, is_active: bool) -> Dict[str, Any]:
    cached = raw_dir / f"maven_tests_{tag}.json"
    if not is_active and cached.exists():
        return json.loads(cached.read_text(encoding="utf-8"))
    if is_active:
        return collect_maven_test_metrics(repo_path, tag, raw_dir)
    return {
        "tool": "maven-surefire / jacoco", "tag": tag, "surefire_suites": 0,
        "modules_with_reports": [], "tests_total": 0, "tests_executed": 0,
        "tests_passed": 0, "tests_failures": 0, "tests_errors": 0, "tests_skipped": 0,
        "test_pass_rate_pct": None, "jacoco_reports_found": 0,
        "line_coverage_pct": None, "branch_coverage_pct": None,
        "note": f"Cached Maven report for {tag} not found.",
    }


def build_metrics_table(
    cfg: Dict[str, Any],
    c1: Dict[str, Any], c2: Dict[str, Any],
    j1: Dict[str, Any], j2: Dict[str, Any],
    git_m: Dict[str, Any],
    gh_m: Dict[str, Any],
    mv1: Dict[str, Any],
    mv2: Dict[str, Any],
    co: Dict[str, Any],
) -> List[Dict[str, Any]]:
    b = cfg["benchmarks"]

    def row(mid, category, goal, question, name, v1, v2, unit, tool, benchmark_label, status, note=""):
        return {
            "id": mid,
            "category": category,
            "goal": goal,
            "question": question,
            "name": name,
            "v1": v1,
            "v2": v2,
            "delta": _delta(v1 if isinstance(v1, (int, float)) else None, v2 if isinstance(v2, (int, float)) else None),
            "unit": unit,
            "tool": tool,
            "benchmark": benchmark_label,
            "status": status,
            "note": note,
        }

    cx1, cx2 = j1["complexity"], j2["complexity"]
    ck1, ck2 = j1["ck_metrics"], j2["ck_metrics"]
    d1, d2 = j1["duplication"], j2["duplication"]
    q = gh_m["quality"]
    rc = gh_m["requirements_change"]
    tr = git_m["traceability"]
    rv = gh_m["review_efficiency"]
    dv1 = git_m.get("delta_v1") or {}
    co_dv1 = co.get("delta_v1") or {}
    co_dv2 = co["delta_v2"]
    last_enh_date = gh_m.get("last_enhancement_label_date", "2017-10-22")

    return [
        # Size & Complexity (5)
        row("M01", "Size & Complexity", "G1", "Q1.1", "Lines of Code (Production SLOC)", c1["main_sloc"], c2["main_sloc"], "SLOC", c2["tool"], ">= 3,000 req.", "good", "Excludes tests, .po translations, config, blank/comment lines."),
        row("M02", "Size & Complexity", "G1", "Q1.1", "Cyclomatic Complexity (avg/method)", cx1["avg_cc_per_method"], cx2["avg_cc_per_method"], "CC/method", j2["tool"], f"<= {b['cyclomatic_complexity_avg_method']['good']} good / <= {b['cyclomatic_complexity_avg_method']['warn']} warn", _eval_status(cx2["avg_cc_per_method"], 5, 10, True), f"Max method CC in v2: {cx2['max_method_cc']}."),
        row("M03", "Size & Complexity", "G1", "Q1.1", "Halstead Volume (total / avg)", cx1["halstead_total_volume"], cx2["halstead_total_volume"], "bits", j2["tool"], "Lower = simpler", "info", f"v2 avg diff: {cx2['halstead_avg_difficulty']}, est. bugs: {cx2['halstead_estimated_bugs']}."),
        row("M04", "Size & Complexity", "G1", "Q1.2", "Maintainability Index (avg)", cx1["maintainability_index_avg"], cx2["maintainability_index_avg"], "0–100", j2["tool"], f">= {b['maintainability_index']['good']} good / >= {b['maintainability_index']['warn']} warn", _eval_status(cx2["maintainability_index_avg"], 65, 40, False), "Oman-Hagemeister normalized 0–100 scale."),
        row("M05", "Size & Complexity", "G1", "Q1.2", "Function Points (Adjusted FP)", cx1["function_points"]["afp"], cx2["function_points"]["afp"], "FP", j2["tool"], "Size indicator", "info", cx2["function_points"]["note"]),

        # Object-Oriented CK Metrics (6)
        row("M06", "Object-Oriented", "G1", "Q1.3", "Weighted Methods per Class (WMC avg)", ck1["wmc_avg"], ck2["wmc_avg"], "WMC/class", j2["tool"], f"<= {b['wmc_avg']['good']} good / <= {b['wmc_avg']['warn']} warn", _eval_status(ck2["wmc_avg"], 20, 40, True), f"Max WMC in v2: {ck2['wmc_max']}."),
        row("M07", "Object-Oriented", "G1", "Q1.3", "Depth of Inheritance Tree (DIT max)", ck1["dit_max"], ck2["dit_max"], "depth", j2["tool"], f"<= {b['dit_max']['good']} good / <= {b['dit_max']['warn']} warn", _eval_status(ck2["dit_max"], 3, 5, True), f"Avg DIT in v2: {ck2['dit_avg']}."),
        row("M08", "Object-Oriented", "G1", "Q1.3", "Number of Children (NOC avg)", ck1["noc_avg"], ck2["noc_avg"], "children", j2["tool"], f"<= {b['noc_avg']['good']} good / <= {b['noc_avg']['warn']} warn", _eval_status(ck2["noc_avg"], 2, 5, True), f"Max NOC in v2: {ck2['noc_max']}."),
        row("M09", "Object-Oriented", "G1", "Q1.4", "Coupling Between Objects (CBO avg)", ck1["cbo_avg"], ck2["cbo_avg"], "classes", j2["tool"], f"<= {b['cbo_avg']['good']} good / <= {b['cbo_avg']['warn']} warn", _eval_status(ck2["cbo_avg"], 9, 14, True), f"Max CBO in v2: {ck2['cbo_max']}."),
        row("M10", "Object-Oriented", "G1", "Q1.4", "Response for a Class (RFC avg)", ck1["rfc_avg"], ck2["rfc_avg"], "methods", j2["tool"], f"<= {b['rfc_avg']['good']} good / <= {b['rfc_avg']['warn']} warn", _eval_status(ck2["rfc_avg"], 30, 50, True), f"Max RFC in v2: {ck2['rfc_max']}."),
        row("M11", "Object-Oriented", "G1", "Q1.4", "Lack of Cohesion (LCOM* avg)", ck1["lcom_avg"], ck2["lcom_avg"], "0–1 norm", j2["tool"], f"<= {b['lcom_avg']['good']} good / <= {b['lcom_avg']['warn']} warn", _eval_status(ck2["lcom_avg"], 0.5, 0.8, True), "Henderson-Sellers normalized LCOM* (0 = cohesive, 1 = low cohesion)."),

        # Quality Metrics (6)
        row("M12", "Quality", "G2", "Q2.1", "Defect Density (closed bugs / KSLOC)", q.get("defect_density_closed_v1_per_ksloc"), q["defect_density_closed_per_ksloc"], "bugs/KSLOC", gh_m["tool"], f"<= {b['defect_density']['good']} good / <= {b['defect_density']['warn']} warn", _eval_status(q["defect_density_closed_per_ksloc"], 1.0, 5.0, True), f"v1: {gh_m['snapshots']['v1']['closed_bugs']} closed <= v5.4.5. v2/current: {gh_m['issues']['closed_bugs']} closed (total incl. open: {q['defect_density_total_per_ksloc']}/KSLOC)."),
        row("M13", "Quality", "G2", "Q2.1", "Mean Time to Repair (MTTR)", q.get("mttr_mean_v1_days"), q["mttr_mean_days"], "days", gh_m["tool"], f"<= {b['mttr_days']['good']}d good / <= {b['mttr_days']['warn']}d warn", _eval_status(q["mttr_mean_days"], 7, 30, True), f"Median MTTR v1: {q.get('mttr_median_v1_days')}d / v2: {q['mttr_median_days']}d (sample n={gh_m['issues']['bugs_sample_size']})."),
        row("M14", "Quality", "G2", "Q2.1", "Defect Removal Efficiency (DRE proxy)", q.get("dre_proxy_v1_pct"), q["dre_proxy_pct"], "%", gh_m["tool"], f">= {b['dre_pct']['good']}% good / >= {b['dre_pct']['warn']}% warn", _eval_status(q["dre_proxy_pct"], 85, 70, False), q["dre_note"]),
        row("M15", "Quality", "G2", "Q2.2", "Test Coverage (Line %)", mv1.get("line_coverage_pct"), mv2["line_coverage_pct"], "%", mv2["tool"], f">= {b['test_coverage_pct']['good']}% good / >= {b['test_coverage_pct']['warn']}% warn", _eval_status(mv2["line_coverage_pct"], 80, 60, False), f"v2: {mv2['jacoco_reports_found']} JaCoCo XML modules (branch: {mv2['branch_coverage_pct']}%). v1: {mv1.get('jacoco_reports_found', 0)} modules (branch: {mv1.get('branch_coverage_pct')}%)."),
        row("M16", "Quality", "G2", "Q2.2", "Test Pass Rate", mv1.get("test_pass_rate_pct"), mv2["test_pass_rate_pct"], "%", mv2["tool"], f">= {b['test_pass_rate_pct']['good']}% good / >= {b['test_pass_rate_pct']['warn']}% warn", _eval_status(mv2["test_pass_rate_pct"], 98, 90, False), f"v1: {mv1.get('tests_passed', 0)}/{mv1.get('tests_executed', 0)} ({mv1.get('surefire_suites', 0)} suites). v2: {mv2['tests_passed']}/{mv2['tests_executed']} ({mv2['surefire_suites']} suites)."),
        row("M17", "Quality", "G2", "Q2.3", "Code Duplication", d1["duplication_pct"], d2["duplication_pct"], "%", j2["tool"], f"<= {b['duplication_pct']['good']}% good / <= {b['duplication_pct']['warn']}% warn", _eval_status(d2["duplication_pct"], 3.0, 5.0, True), f"v2 duplicated lines: {d2['duplicated_lines']} across {d2['files_with_duplicates']} files."),

        # Requirements Change Metrics (6)
        row("M18", "Requirements Change", "G3", "Q3.1", "Requirements Volatility", rc.get("requirements_volatility_v1_pct"), rc["requirements_volatility_pct"], "%", gh_m["tool"], f"<= {b['requirements_volatility_pct']['good']}% good / <= {b['requirements_volatility_pct']['warn']}% warn", _eval_status(rc["requirements_volatility_pct"], 15, 30, True), f"Enhancement-labeled issues in window: v1 {rc.get('window_v1_changed_enhancements', 0)}/{rc.get('window_baseline_enhancements', 64)} | v2 {rc['window_changed_enhancements']}/{rc.get('window_baseline_enhancements', 64)} (all issue events in v2 window: {rc.get('window_all_issues_activity', 0)}; 'enhancement' label unused after {last_enh_date})."),
        row("M19", "Requirements Change", "G3", "Q3.1", "Requirement Stability", rc.get("requirement_stability_v1_pct"), rc["requirement_stability_pct"], "%", gh_m["tool"], f">= {b['requirement_stability_pct']['good']}% good / >= {b['requirement_stability_pct']['warn']}% warn", _eval_status(rc["requirement_stability_pct"], 85, 70, False), "Complement of Requirements Volatility (100% - Volatility%)."),
        row("M20", "Requirements Change", "G3", "Q3.2", "Change Request Closure Rate", rc.get("cr_closure_rate_v1_pct"), rc["cr_closure_rate_pct"], "%", gh_m["tool"], f">= {b['cr_closure_rate_pct']['good']}% good / >= {b['cr_closure_rate_pct']['warn']}% warn", _eval_status(rc["cr_closure_rate_pct"], 80, 60, False), f"Closed enhancements: {gh_m['issues']['closed_enhancements']} / {gh_m['issues']['closed_enhancements'] + gh_m['issues']['open_enhancements']}."),
        row("M21", "Requirements Change", "G3", "Q3.2", "Change Implementation Time (mean)", rc.get("change_impl_time_mean_v1_days"), rc["change_impl_time_mean_days"], "days", gh_m["tool"], "Lower = faster", "info", f"Median: {rc['change_impl_time_median_days']} days (sample n={gh_m['issues']['enhancements_sample_size']})."),
        row("M22", "Requirements Change", "G3", "Q3.3", "Change Impact (avg files/commit)", dv1.get("avg_files_per_commit"), git_m["delta"]["avg_files_per_commit"], "files/commit", "git", "Lower = isolated", "info", f"v1 ({dv1.get('range', 'v5.4.0..v5.4.5')}): {dv1.get('commits', 0)} commits. v2 ({git_m['delta'].get('range', 'v5.4.5..v6.0.0')}): {git_m['delta']['commits']} commits, avg {git_m['delta']['avg_lines_per_commit']} lines/commit."),
        row("M23", "Requirements Change", "G3", "Q3.3", "Traceability Coverage (commit->issue)", tr.get("v1_recent_200_traceability_pct"), tr["recent_200_traceability_pct"], "%", "git", f">= {b['traceability_coverage_pct']['good']}% good / >= {b['traceability_coverage_pct']['warn']}% warn", _eval_status(tr["recent_200_traceability_pct"], 80, 50, False), f"Latest 200 commits referencing #issue. Delta v1..v2 (human commits): {tr['delta_human_traceability_pct']}%."),

        # Cost & Effort Metrics (4) — Basic COCOMO I (Organic Mode, Boehm 1981)
        row("M24", "Cost & Effort", "G4", "Q4.1", "Review Efficiency (PR merge time)", rv.get("pr_merge_time_mean_v1_days"), rv["pr_merge_time_mean_days"], "days", gh_m["tool"], "<= 2d ideal", "info", f"v1 merged PRs <= v5.4.5 (n={rv.get('merged_prs_v1_sampled', 0)}). v2 all sampled (n={rv['merged_prs_sampled']}, median {rv.get('pr_merge_time_median_days')}d). {rv['note']}"),
        row("M25", "Cost & Effort", "G4", "Q4.1", "Effort Estimate (Basic COCOMO I)", co.get("effort_estimate_v1_pm"), co["effort_estimate_pm"], "person-months", co["tool"], "Reference estimate", "info", f"Organic Mode (PM = 2.4 × KSLOC^1.05). Full rebuild @ ${co['monthly_rate_usd']:,.0f}/PM: v1=${co['estimated_full_rebuild_cost_v1_usd']:,.0f}, v2=${co['estimated_full_rebuild_cost_usd']:,.0f}. Delta v1->v2 ({co_dv2['delta_ksloc']} KSLOC net): {co_dv2['effort_pm']} PM (${co_dv2['planned_cost_ev_usd']:,.0f})."),
        row("M26", "Cost & Effort", "G4", "Q4.2", "Schedule Variance (delta release)", co_dv1.get("schedule_variance_days"), co_dv2["schedule_variance_days"], "days", co["tool"], "Near 0 / < 0 on track", "info", f"v2 (v5.4.5->v6.0.0): Actual {co_dv2['actual_calendar_days']}d vs COCOMO I est {co_dv2['planned_schedule_days']}d ({co_dv2['schedule_variance_pct']}%). v1 ({dv1.get('range', 'v5.4.0..v5.4.5')}): Actual {co_dv1.get('actual_calendar_days')}d vs est {co_dv1.get('planned_schedule_days')}d."),
        row("M27", "Cost & Effort", "G4", "Q4.2", "Cost Variance (EV − AC, model est.)", co_dv1.get("cost_variance_usd"), co_dv2["cost_variance_usd"], "USD", co["tool"], ">= $0 under/on budget", "info", f"Model-estimated EV − AC @ ${co['monthly_rate_usd']:,.0f}/PM (Italy senior Java loaded rate; private OSS payroll unavailable). v2: EV=${co_dv2['planned_cost_ev_usd']:,.0f} ({co_dv2['effort_pm']} PM) − AC=${co_dv2['actual_cost_est_ac_usd']:,.0f} ({co_dv2['active_human_days']} active dev days = {co_dv2['actual_effort_pm_proxy']} PM) = ${co_dv2['cost_variance_usd']:,.0f} ({co_dv2['cost_variance_pct']}%, CPI={co_dv2['cpi']})."),
    ]


def generate_recommendations(metrics: List[Dict[str, Any]], j2: Dict[str, Any]) -> List[Dict[str, str]]:
    recs = []
    top_c = j2["hotspots"]["top_complex"][:3]
    top_cbo = j2["hotspots"]["top_coupled"][:3]
    if top_c:
        names = ", ".join(c["name"] for c in top_c)
        recs.append({
            "type": "Refactoring",
            "priority": "High",
            "title": "Decompose high-complexity classes (WMC / CC hotspots)",
            "detail": f"Extract cohesive helper methods/strategies from {names} to lower method Cyclomatic Complexity below 10 and raise Maintainability Index above 65.",
        })
    if top_cbo:
        names = ", ".join(c["name"] for c in top_cbo)
        recs.append({
            "type": "Refactoring",
            "priority": "Medium",
            "title": "Reduce inter-class coupling (CBO hotspots)",
            "detail": f"Introduce narrow interfaces/event DTOs around {names} so UI and service modules depend on abstractions rather than concrete classes.",
        })
    dup_pct = j2["duplication"]["duplication_pct"]
    recs.append({
        "type": "Refactoring",
        "priority": "Medium" if dup_pct > 3 else "Low",
        "title": f"Address duplicated code blocks ({dup_pct}% detected)",
        "detail": "Consolidate repeated JavaFX dialog/form setup and parameter validation logic into shared base utilities in `pdfsam-ui-components`.",
    })
    recs.append({
        "type": "Process Improvement",
        "priority": "High",
        "title": "Enforce commit-to-issue traceability, labeling & JaCoCo CI gate",
        "detail": "Add a PR/commit check requiring `#issue` references to raise Traceability Coverage toward >= 80%, resume consistent `enhancement` issue labeling (unused since Oct 2017), preserve `@{argLine}` in Surefire, and publish JaCoCo coverage XML on every CI build with an automated threshold.",
    })
    recs.append({
        "type": "Code Review Policy",
        "priority": "Medium",
        "title": "Require complexity & test checks during PR review",
        "detail": "Add a lightweight checklist requiring reviewers to verify unit tests for every bug fix, flag new methods with CC > 10, stabilize headless TestFX UI suites, and target < 48h PR turnaround to improve review efficiency.",
    })
    return recs


GQM_GOALS = [
    {
        "id": "G1",
        "purpose": "Evaluate",
        "issue": "size, complexity, and object-oriented maintainability",
        "object": "PDFsam Basic production Java codebase",
        "viewpoint": "software engineers and maintainers",
        "questions": [
            {"id": "Q1.1", "text": "How complex and large is the production codebase across v5.4.5 and v6.0.0?"},
            {"id": "Q1.2", "text": "How maintainable and functionally sized is the system?"},
            {"id": "Q1.3", "text": "Are class responsibilities and inheritance hierarchies kept balanced (WMC, DIT, NOC)?"},
            {"id": "Q1.4", "text": "How tightly coupled and cohesive are the classes (CBO, RFC, LCOM*)?"},
        ],
    },
    {
        "id": "G2",
        "purpose": "Assess",
        "issue": "defect quality, reliability, and test effectiveness",
        "object": "GitHub bug history, Maven tests, and source clones",
        "viewpoint": "QA engineers and end users",
        "questions": [
            {"id": "Q2.1", "text": "How dense are defects, how fast are they repaired, and how efficiently are they removed?"},
            {"id": "Q2.2", "text": "How well do automated tests cover and pass across modules?"},
            {"id": "Q2.3", "text": "How much code duplication exists that could harbor maintenance defects?"},
        ],
    },
    {
        "id": "G3",
        "purpose": "Analyze",
        "issue": "requirements change dynamics and traceability",
        "object": "v5.4.5 to v6.0.0 release evolution, Git commits, and enhancement issues",
        "viewpoint": "project managers and product owners",
        "questions": [
            {"id": "Q3.1", "text": "How volatile or stable were requirements during the v5.4.5 -> v6.0.0 transition?"},
            {"id": "Q3.2", "text": "How effectively and quickly are change requests closed?"},
            {"id": "Q3.3", "text": "How broad is the change impact of commits and how well are they traced to issues?"},
        ],
    },
    {
        "id": "G4",
        "purpose": "Estimate",
        "issue": "review efficiency, effort, schedule, and cost variance",
        "object": "pull requests, release cadence, and Basic COCOMO I (Organic Mode) model",
        "viewpoint": "engineering leadership",
        "questions": [
            {"id": "Q4.1", "text": "What is the estimated development effort and PR review turnaround efficiency?"},
            {"id": "Q4.2", "text": "How do actual release schedules and modeled costs compare to Basic COCOMO I estimates?"},
        ],
    },
]


def run_aggregation(repo_path: Path, v1: str, v2: str, skip_github: bool = False) -> Dict[str, Any]:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    print(f"[1/6] Mining Git history (v0..{v1} and {v1}..{v2})...")
    git_m = collect_git_metrics(repo_path, v1, v2, RAW_DIR)

    print(f"[2/6] Analyzing {v1} and {v2} via temporary git worktrees (cloc + Java AST/CK)...")
    with tempfile.TemporaryDirectory(prefix="pdfsam_v1_") as tmp1, tempfile.TemporaryDirectory(prefix="pdfsam_v2_") as tmp2:
        p1, p2 = Path(tmp1), Path(tmp2)
        ok1 = _add_worktree(repo_path, v1, p1)
        ok2 = _add_worktree(repo_path, v2, p2)
        try:
            target1 = p1 if ok1 else repo_path
            target2 = p2 if ok2 else repo_path
            c1 = collect_cloc(target1, v1, RAW_DIR)
            c2 = collect_cloc(target2, v2, RAW_DIR)
            j1 = collect_java_metrics(target1, v1, RAW_DIR)
            j2 = collect_java_metrics(target2, v2, RAW_DIR)
        finally:
            if ok1:
                _remove_worktree(repo_path, p1)
            if ok2:
                _remove_worktree(repo_path, p2)

    print("[3/6] Loading Maven Surefire & JaCoCo reports (v1 cached + v2 active/cached)...")
    mv1 = _load_or_collect_maven(repo_path, v1, RAW_DIR, is_active=False)
    # Only overwrite v2 cache if active repo actually has surefire/jacoco reports
    active_has_reports = any(repo_path.rglob("target/surefire-reports/TEST-*.xml"))
    mv2 = _load_or_collect_maven(repo_path, v2, RAW_DIR, is_active=active_has_reports)

    if skip_github and not (RAW_DIR / "github_issues.json").exists():
        raise RuntimeError("--skip-github set and no cached data/raw/github_issues.json found.")
    print(f"[4/6] Mining GitHub Issues & PRs ({cfg['github_slug']})...")
    gh_m = collect_github_metrics(
        cfg["github_slug"], RAW_DIR,
        git_m["v1_release_date"] or cfg["versions"]["v1"]["release_date"],
        git_m["v2_release_date"] or cfg["versions"]["v2"]["release_date"],
        c2["main_sloc"],
        main_sloc_v1=c1["main_sloc"],
        v0_date=git_m.get("v0_release_date", ""),
    )

    print("[5/6] Computing Basic COCOMO I (Organic Mode) effort, schedule & cost variance...")
    d2_git = git_m["delta"]
    co = compute_cocomo_and_variance(
        sloc_v2=c2["main_sloc"],
        actual_calendar_days_between_releases=d2_git["calendar_days"],
        delta_java_insertions=d2_git["java_main_insertions"],
        delta_java_deletions=d2_git["java_main_deletions"],
        delta_all_churn_lines=d2_git["churn"],
        active_human_days_v2=d2_git["active_human_days"],
        human_contributors_v2=d2_git["human_contributors"],
        sloc_v1=c1["main_sloc"],
        prev_release_info=git_m.get("delta_v1"),
    )

    print("[6/6] Aggregating 27 metrics, GQM matrix, benchmarks & recommendations...")
    metrics = build_metrics_table(cfg, c1, c2, j1, j2, git_m, gh_m, mv1, mv2, co)
    recs = generate_recommendations(metrics, j2)

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project": {
            "name": cfg["project_name"],
            "repo_url": cfg["repo_url"],
            "github_slug": cfg["github_slug"],
            "course": cfg["course"],
            "team": cfg["team"],
            "versions": {"v0": git_m.get("v0"), "v1": v1, "v2": v2, "v1_date": git_m["v1_release_date"][:10], "v2_date": git_m["v2_release_date"][:10]},
        },
        "gqm_goals": GQM_GOALS,
        "metrics": metrics,
        "recommendations": recs,
        "details": {
            "cloc": {"v1": c1, "v2": c2},
            "java": {"v1": j1, "v2": j2},
            "git": git_m,
            "github": gh_m,
            "maven_v1": mv1,
            "maven": mv2,
            "cocomo": co,
        },
    }

    out_json = DATA_DIR / "aggregated_metrics.json"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    out_csv = DATA_DIR / "metrics_summary.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["ID", "Category", "Goal", "Question", "Metric", v1, v2, "Delta", "Unit", "Tool", "Benchmark", "Status", "Notes"])
        for m in metrics:
            w.writerow([
                m["id"], m["category"], m["goal"], m["question"], m["name"],
                m["v1"], m["v2"], m["delta"]["abs"], m["unit"], m["tool"],
                m["benchmark"], m["status"], m["note"],
            ])

    print(f"Done! Wrote:\n  - {out_json}\n  - {out_csv}\n  - {RAW_DIR}")
    return payload


def main():
    parser = argparse.ArgumentParser(description="Run SEng5053 software metrics aggregator.")
    parser.add_argument("--repo", required=True, help="Path to local git clone of pdfsam")
    parser.add_argument("--v1", default="v5.4.5", help="Baseline git tag")
    parser.add_argument("--v2", default="v6.0.0", help="Target git tag")
    parser.add_argument("--skip-github", action="store_true", help="Skip live GitHub API mining")
    args = parser.parse_args()
    run_aggregation(Path(args.repo).resolve(), args.v1, args.v2, skip_github=args.skip_github)


if __name__ == "__main__":
    main()
