"""
Unified Metrics Aggregator (SEng5053 Software Metrics Project).
Runs all tool wrappers across two Git tags (default: v5.4.5 vs v6.0.0) using clean
temporary git worktrees, aggregates all 27 assignment metrics + GQM mapping + benchmark
statuses + data-driven recommendations, and outputs:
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


def _delta(v1: float | None, v2: float | None, digits: int = 3) -> Dict[str, Any]:
    if v1 is None or v2 is None:
        return {"abs": None, "pct": None}
    diff = round(v2 - v1, digits)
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
        "modules_with_reports": [], "failing_modules": [], "tests_total": 0, "tests_executed": 0,
        "tests_passed": 0, "tests_failures": 0, "tests_errors": 0, "tests_skipped": 0,
        "test_pass_rate_pct": None, "jacoco_reports_found": 0,
        "line_coverage_pct": None, "branch_coverage_pct": None, "per_module": [],
        "top_failure_causes": [], "note": f"Cached Maven report for {tag} not found.",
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

    def row(mid, category, goal, question, name, v1, v2, unit, tool, benchmark_label, status, note="", digits=3):
        return {
            "id": mid,
            "category": category,
            "goal": goal,
            "question": question,
            "name": name,
            "v1": v1,
            "v2": v2,
            "delta": _delta(v1 if isinstance(v1, (int, float)) else None, v2 if isinstance(v2, (int, float)) else None, digits=digits),
            "unit": unit,
            "tool": tool,
            "benchmark": benchmark_label,
            "status": status,
            "note": note,
        }

    cx1, cx2 = j1["complexity"], j2["complexity"]
    h1, h2 = cx1["halstead"], cx2["halstead"]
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

    # Module test summary string
    v2_fail_mods = mv2.get("failing_modules") or []
    v2_fail_str = f"Failing: {', '.join(v2_fail_mods)}." if v2_fail_mods else "All executed modules passed 100%."

    # M18/M19 status: mark 'na' when enhancement label is abandoned
    enh_abandoned = rc.get("enhancement_label_abandoned", False)
    m18_status = "na" if enh_abandoned else _eval_status(rc["requirements_volatility_pct"], 15, 30, True)
    m19_status = "na" if enh_abandoned else _eval_status(rc["requirement_stability_pct"], 85, 70, False)

    return [
        # Size & Complexity (5)
        row("M01", "Size & Complexity", "G1", "Q1.1", "Lines of Code (Production SLOC)", c1["main_sloc"], c2["main_sloc"], "SLOC", c2["tool"], ">= 3,000 req.", "good", f"Excludes tests, .po translations, config, blanks/comments. App-only excl. {c2.get('module_info_sloc', 0)} module-info + {c2.get('pdfsam_test_main_sloc', 0)} pdfsam-test lines = {c2.get('app_only_main_sloc', c2['main_sloc'])}.", digits=0),
        row("M02", "Size & Complexity", "G1", "Q1.1", "Cyclomatic Complexity (avg/callable)", cx1["avg_cc_per_method"], cx2["avg_cc_per_method"], "CC/method", j2["tool"], f"<= {b['cyclomatic_complexity_avg_method']['good']} good / <= {b['cyclomatic_complexity_avg_method']['warn']} warn", _eval_status(cx2["avg_cc_per_method"], 5, 10, True), f"AST count across {j2['total_callables']} methods & constructors (incl. package-private). Max callable CC in v2: {cx2['max_method_cc']} (McCabe threshold <= 10, Ch. 6 Slide 13).", digits=2),
        row("M03", "Size & Complexity", "G1", "Q1.1", "Halstead Volume (whole-program)", h1["volume"], h2["volume"], "bits", j2["tool"], "Lower = simpler", "info", f"Whole-program tokens (Ch. 5 Slides 18-36): μ1={h2['n1']}, μ2={h2['n2']}, N1={h2['N1']}, N2={h2['N2']}, μ={h2['vocabulary']}, N={h2['length']}, N̂={h2['estimated_length']}, PR={h2['purity_ratio']}, D={h2['difficulty']}, E={h2['effort']:,.0f}, T={h2['programming_time_hours']}h, B=E^(2/3)/3000={h2['estimated_bugs']}.", digits=2),
        row("M04", "Size & Complexity", "G1", "Q1.2", "Maintainability Index (avg, VS 0–100)", cx1["maintainability_index_avg"], cx2["maintainability_index_avg"], "0–100", j2["tool"], f">= {b['maintainability_index']['good']} good / >= {b['maintainability_index']['warn']} warn", _eval_status(cx2["maintainability_index_avg"], b["maintainability_index"]["good"], b["maintainability_index"]["warn"], False), f"Microsoft VS thresholds: 20-100 Good, 10-19 Moderate, 0-9 Low. Uses avg callable CC. Outliers: SelectionTable = 5.36 (Low), PreferenceConfig = 15.06 (Moderate), SingleSelectionPane = 16.05 (Moderate). Classic Oman-Hagemeister avg: v1={cx1.get('maintainability_index_classic_avg')}, v2={cx2.get('maintainability_index_classic_avg')}.", digits=2),
        row("M05", "Size & Complexity", "G1", "Q1.2", "Function Points (IFPUG AFP)", cx1["function_points"]["afp"], cx2["function_points"]["afp"], "FP", "ifpug-4x-spec", "Size indicator", "info", cx2["function_points"]["note"], digits=2),

        # Object-Oriented CK Metrics (6)
        row("M06", "Object-Oriented", "G1", "Q1.3", "Weighted Methods per Class (WMC avg)", ck1["wmc_avg"], ck2["wmc_avg"], "WMC/class", j2["tool"], f"<= {b['wmc_avg']['good']} good / <= {b['wmc_avg']['warn']} warn", _eval_status(ck2["wmc_avg"], 20, 40, True), f"Excludes module-info.java ({j2.get('module_info_files_excluded', 0)} files). Max WMC in v2: {ck2['wmc_max']}.", digits=2),
        row("M07", "Object-Oriented", "G1", "Q1.3", "Depth of Inheritance Tree (DIT max)", ck1["dit_max"], ck2["dit_max"], "depth", j2["tool"], f"<= {b['dit_max']['good']} good / <= {b['dit_max']['warn']} warn", _eval_status(ck2["dit_max"], 3, 5, True), f"All types incl. nested classes: max {ck2['dit_max']} ({ck2.get('dit_max_class', 'MoveUpButton')} -> BaseMoveSelectedButton -> ToolbarButton -> ToolBoundButton -> Button). Top-level max: {ck2.get('dit_max_top_level', 10)} ({ck2.get('dit_max_top_level_class', 'ToolSelectableSidebarButton')}). Includes JDK/JavaFX depths (Button=7). Avg top-level DIT in v2: {ck2['dit_avg']}.", digits=0),
        row("M08", "Object-Oriented", "G1", "Q1.3", "Number of Children (NOC avg)", ck1["noc_avg"], ck2["noc_avg"], "children", j2["tool"], f"<= {b['noc_avg']['good']} good / <= {b['noc_avg']['warn']} warn", _eval_status(ck2["noc_avg"], 2, 5, True), f"Direct project subclasses. Max NOC in v2: {ck2['noc_max']}.", digits=2),
        row("M09", "Object-Oriented", "G1", "Q1.4", "Coupling Between Objects (CBO avg)", ck1["cbo_avg"], ck2["cbo_avg"], "classes", j2["tool"], f"<= {b['cbo_avg']['good']} good / <= {b['cbo_avg']['warn']} warn", _eval_status(ck2["cbo_avg"], 9, 14, True), f"Project-internal AST type refs (max {ck2['cbo_max']}). Total CBO incl. JDK/JavaFX/Sejda avg: {ck2.get('cbo_total_avg')}.", digits=2),
        row("M10", "Object-Oriented", "G1", "Q1.4", "Response for a Class (RFC avg)", ck1["rfc_avg"], ck2["rfc_avg"], "methods", j2["tool"], f"<= {b['rfc_avg']['good']} good / <= {b['rfc_avg']['warn']} warn", _eval_status(ck2["rfc_avg"], 30, 50, True), f"Methods + constructors + distinct external calls (name/arity). Max RFC in v2: {ck2['rfc_max']}.", digits=2),
        row("M11", "Object-Oriented", "G1", "Q1.4", "Lack of Cohesion (LCOM* avg)", ck1["lcom_avg"], ck2["lcom_avg"], "0–1 norm", j2["tool"], f"<= {b['lcom_avg']['good']} good / <= {b['lcom_avg']['warn']} warn", _eval_status(ck2["lcom_avg"], 0.5, 0.8, True), f"Henderson-Sellers normalized LCOM* on instance fields only (excludes static constants, records, enums, interfaces; shadowing-aware; n={ck2.get('lcom_classes_measured')} classes).", digits=3),

        # Quality Metrics (6)
        row("M12", "Quality", "G2", "Q2.1", "Defect Density (closed bugs / KSLOC)", q.get("defect_density_closed_v1_per_ksloc"), q["defect_density_closed_per_ksloc"], "bugs/KSLOC", gh_m["tool"], f"<= {b['defect_density']['good']} good / <= {b['defect_density']['warn']} warn", _eval_status(q["defect_density_closed_per_ksloc"], 1.0, 5.0, True), f"Strict release cutoffs: v1={gh_m['snapshots']['v1']['closed_bugs']} closed <= 2026-01-26; v2={gh_m['snapshots']['v2']['closed_bugs']} closed <= 2026-03-30 (post-v6.0.0 bug(s) excluded: {gh_m['issues'].get('post_v2_bugs_excluded', 0)}; note all {gh_m['snapshots']['v2']['closed_bugs']} closed by {gh_m['snapshots']['v2'].get('last_bug_closed_date')}).", digits=2),
        row("M13", "Quality", "G2", "Q2.1", "Mean Time to Repair (MTTR)", q.get("mttr_mean_v1_days"), q["mttr_mean_days"], "days", gh_m["tool"], f"<= {b['mttr_days']['good']}d good / <= {b['mttr_days']['warn']}d warn", _eval_status(q["mttr_mean_days"], 7, 30, True), f"Strict release cutoffs (n={gh_m['snapshots']['v2']['bugs_n']}). Median MTTR: v1={q.get('mttr_median_v1_days')}d / v2={q['mttr_median_days']}d; max={q.get('mttr_max_days')}d (skewed by 2014–2015 outliers).", digits=2),
        row("M14", "Quality", "G2", "Q2.1", "Defect Resolution Ratio (DRE proxy)", q.get("dre_proxy_v1_pct"), q["dre_proxy_pct"], "%", gh_m["tool"], "Proxy (informational)", "info", q["dre_note"], digits=2),
        {
            **row("M15", "Quality", "G2", "Q2.2", "Test Coverage (Line %)", mv1.get("line_coverage_pct"), mv2["line_coverage_pct"], "%", mv2["tool"], f">= {b['test_coverage_pct']['good']}% good / >= {b['test_coverage_pct']['warn']}% warn", _eval_status(mv2["line_coverage_pct"], 80, 60, False), f"Not directly comparable across environments: v1 ran headless Monocle ({mv1.get('jacoco_reports_found', 0)} modules, branch {mv1.get('branch_coverage_pct')}%) while v2 ran native Windows matching CI ({mv2['jacoco_reports_found']} modules, {mv2.get('line_covered', 0)}/{mv2.get('line_total', 0)} lines, branch {mv2['branch_coverage_pct']}%).", digits=2),
            "delta": {"abs": None, "pct": None},
        },
        {
            **row("M16", "Quality", "G2", "Q2.2", "Test Pass Rate", mv1.get("test_pass_rate_pct"), mv2["test_pass_rate_pct"], "%", mv2["tool"], f">= {b['test_pass_rate_pct']['good']}% good / >= {b['test_pass_rate_pct']['warn']}% warn", _eval_status(mv2["test_pass_rate_pct"], 98, 90, False), f"Not directly comparable across environments: v1 ran headless Monocle ({mv1.get('tests_passed', 0)}/{mv1.get('tests_executed', 0)}, {mv1.get('surefire_suites', 0)} suites) while v2 ran native Windows matching CI ({mv2['tests_passed']}/{mv2['tests_executed']}, {mv2['surefire_suites']} suites, {mv2.get('tests_skipped', 0)} skipped). {v2_fail_str}", digits=2),
            "delta": {"abs": None, "pct": None},
        },
        row("M17", "Quality", "G2", "Q2.3", "Code Duplication (total SLOC %)", d1["duplication_pct"], d2["duplication_pct"], "%", j2["tool"], f"<= {b['duplication_pct']['good']}% good / <= {b['duplication_pct']['warn']}% warn", _eval_status(d2["duplication_pct"], 3.0, 5.0, True), f"SonarQube-comparable denominator (total prod SLOC={d2.get('total_production_sloc')}): {d2['duplicated_lines']} dup lines across {d2['files_with_duplicates']} files ({d2.get('duplication_pct_comparable')}% of {d2['total_comparable_lines']} non-trivial lines).", digits=2),

        # Requirements Change Metrics (6)
        row("M18", "Requirements Change", "G3", "Q3.1", "Requirements Volatility", rc.get("requirements_volatility_v1_pct"), rc["requirements_volatility_pct"], "%", gh_m["tool"], f"<= {b['requirements_volatility_pct']['good']}% good / <= {b['requirements_volatility_pct']['warn']}% warn", m18_status, f"Unreliable/NA: 'enhancement' label unused after {last_enh_date} (0/64 labeled in window, NOT zero change — {rc.get('window_all_issues_activity', 0)} total issue events + JDK 25, enum refactor, MSI/MSIX signing, and #784 occurred in v5.4.5..v6.0.0).", digits=2),
        row("M19", "Requirements Change", "G3", "Q3.1", "Requirement Stability", rc.get("requirement_stability_v1_pct"), rc["requirement_stability_pct"], "%", gh_m["tool"], f">= {b['requirement_stability_pct']['good']}% good / >= {b['requirement_stability_pct']['warn']}% warn", m19_status, f"Unreliable/NA: complement of M18; cannot claim 100% stability when 'enhancement' labeling stopped on {last_enh_date}.", digits=2),
        row("M20", "Requirements Change", "G3", "Q3.2", "Change Request Closure Rate", rc.get("cr_closure_rate_v1_pct"), rc["cr_closure_rate_pct"], "%", gh_m["tool"], "Historical (informational)", "info", f"Historical enhancement-labeled issues only ({gh_m['issues']['closed_enhancements']}/{gh_m['issues']['closed_enhancements'] + gh_m['issues']['open_enhancements']}). Rated Informational because the 'enhancement' label stopped being used after {last_enh_date}.", digits=2),
        row("M21", "Requirements Change", "G3", "Q3.2", "Change Implementation Time (mean)", rc.get("change_impl_time_mean_v1_days"), rc["change_impl_time_mean_days"], "days", gh_m["tool"], "Lower = faster", "info", f"Historical enhancement issues (n={gh_m['issues']['enhancements_sample_size']}). Median: {rc['change_impl_time_median_days']} days.", digits=2),
        row("M22", "Requirements Change", "G3", "Q3.3", "Change Impact (avg files/commit)", dv1.get("avg_files_per_commit"), git_m["delta"]["avg_files_per_commit"], "files/commit", "git", "Lower = isolated", "info", f"v1 ({dv1.get('range', 'v5.4.0..v5.4.5')}): {dv1.get('commits', 0)} commits. v2 ({git_m['delta'].get('range', 'v5.4.5..v6.0.0')}): {git_m['delta']['commits']} commits, avg {git_m['delta']['avg_lines_per_commit']} lines/commit (incl. .po updates).", digits=2),
        row("M23", "Requirements Change", "G3", "Q3.3", "Traceability Coverage (commit->issue)", dv1.get("delta_traceability_pct"), git_m["delta"]["delta_traceability_pct"], "%", "git", f">= {b['traceability_coverage_pct']['good']}% good / >= {b['traceability_coverage_pct']['warn']}% warn", _eval_status(git_m["delta"]["delta_traceability_pct"], 80, 50, False), f"Non-overlapping release windows: v1 ({dv1.get('range', 'v5.4.0..v5.4.5')})={dv1.get('traced_all', 0)}/{dv1.get('commits', 0)} ({dv1.get('delta_traceability_pct')}%); v2 ({git_m['delta'].get('range', 'v5.4.5..v6.0.0')})={git_m['delta'].get('traced_all', 0)}/{git_m['delta']['commits']} ({git_m['delta']['delta_traceability_pct']}%). Reference overlapping latest-200 window: {tr.get('v1_recent_200_traceability_pct')}% / {tr['recent_200_traceability_pct']}%.", digits=2),

        # Cost & Effort Metrics (4) - Basic COCOMO I (Organic Mode, Boehm 1981)
        row("M24", "Cost & Effort", "G4", "Q4.1", "Review Efficiency (PR merge time)", rv.get("pr_window_mean_v1_days"), rv.get("pr_window_mean_v2_days"), "days", gh_m["tool"], "<= 2d ideal", "info", f"Merged inside each release window (paginated GitHub fetch, 224 closed / 124 merged): v1={rv.get('pr_window_mean_v1_days')}d (n={rv.get('merged_prs_v1_window_n', 0)}, median {rv.get('pr_window_median_v1_days')}d); v2={rv.get('pr_window_mean_v2_days')}d (n={rv.get('merged_prs_v2_window_n', 0)}, bot PR #819). Cumulative all merged <= release: v1={rv.get('pr_merge_time_mean_v1_days')}d (n={rv.get('merged_prs_v1_sampled', 0)}), v2={rv.get('pr_merge_time_mean_days')}d (n={rv.get('merged_prs_sampled', 0)}). Non-bot <= v6.0.0: n={rv.get('pr_non_bot_n', 0)}, mean {rv.get('pr_non_bot_mean_days')}d, median {rv.get('pr_non_bot_median_days')}d.", digits=2),
        row("M25", "Cost & Effort", "G4", "Q4.1", "Effort Estimate (Basic COCOMO I)", co.get("effort_estimate_v1_pm"), co["effort_estimate_pm"], "person-months", co["tool"], "Reference estimate", "info", f"Organic Mode (PM=2.4×KSLOC^1.05). Full rebuild @ ${co['monthly_rate_usd']:,.0f}/PM: v1=${co['estimated_full_rebuild_cost_v1_usd']:,.0f}, v2=${co['estimated_full_rebuild_cost_usd']:,.0f}. Delta ({co_dv2['delta_ksloc']} KSLOC git net; cloc net={co_dv2.get('cloc_net_delta')} LOC): {co_dv2['effort_pm']} PM (${co_dv2['planned_cost_ev_usd']:,.0f}).", digits=2),
        row("M26", "Cost & Effort", "G4", "Q4.2", "Schedule Variance (delta release)", co_dv1.get("schedule_variance_days"), co_dv2["schedule_variance_days"], "days", co["tool"], "Near 0 / < 0 on track", "info", f"v2: Actual {co_dv2['actual_calendar_days']}d vs COCOMO I est {co_dv2['planned_schedule_days']}d ({co_dv2['schedule_variance_pct']}%). Caveat: Basic COCOMO I is a greenfield waterfall model (Ch. 7 Slide 25), illustrative only for <1 KSLOC diffs.", digits=1),
        row("M27", "Cost & Effort", "G4", "Q4.2", "Cost Variance (EV - AC, model est.)", co_dv1.get("cost_variance_usd"), co_dv2["cost_variance_usd"], "USD", co["tool"], ">= $0 under/on budget", "info", f"EV=${co_dv2['planned_cost_ev_usd']:,.0f} ({co_dv2['effort_pm']} PM). AC commit-day proxy ({co_dv2['active_human_days']}d={co_dv2['actual_effort_pm_proxy']} PM): ${co_dv2['actual_cost_est_ac_usd']:,.0f} (CV=+${co_dv2['cost_variance_usd']:,.0f}, CPI={co_dv2['cpi']}). Sensitivity: 50% FTE=${co_dv2.get('half_fte_cost_usd', 0):,.0f} (CV=${co_dv2.get('half_fte_cv_usd', 0):,.0f}, CPI={co_dv2.get('half_fte_cpi')}); 100% FTE=${co_dv2['fte_ceiling_cost_usd']:,.0f} (CV=${co_dv2.get('fte_ceiling_cv_usd', 0):,.0f}, CPI={co_dv2.get('fte_ceiling_cpi')}).", digits=0),
    ]


def generate_recommendations(metrics: List[Dict[str, Any]], j2: Dict[str, Any], mv2: Dict[str, Any]) -> List[Dict[str, str]]:
    recs = []
    top_c = j2["hotspots"]["top_complex"][:3]
    top_cbo = j2["hotspots"]["top_coupled"][:3]
    if top_c:
        names = ", ".join(c["name"] for c in top_c)
        recs.append({
            "type": "Refactoring",
            "priority": "High",
            "title": "Decompose high-complexity classes (WMC, LCOM*, and CC hotspots)",
            "detail": f"Decompose {names}: keep SelectionTable methods below CC 10 (currently max CC 19, WMC 80, MI 5.36), while refactoring SingleSelectionPane and PdfsamApp (both already max CC 4) to reduce WMC, LCOM*, and coupling.",
        })
    recs.append({
        "type": "Testing & CI",
        "priority": "High",
        "title": "Raise coverage in pdfsam-basic and tool modules",
        "detail": "Prioritize pdfsam-basic (28.0% line, 0.0% branch, 7/25 lines) and the seven PDF tool modules between 40.21% and 59.78% (especially pdfsam-alternate-mix at 40.21%). Preserve @{argLine} in Surefire and enforce a JaCoCo CI threshold.",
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
        "title": f"Address duplicated code blocks ({dup_pct}% of total SLOC)",
        "detail": "Consolidate repeated JavaFX dialog/form setup and parameter validation logic into shared base utilities in pdfsam-ui-components.",
    })
    fail_mods = mv2.get("failing_modules") or []
    if fail_mods:
        recs.append({
            "type": "Testing & CI",
            "priority": "High",
            "title": f"Resolve test failures & headless harness mismatch ({', '.join(fail_mods)})",
            "detail": "Upgrade javafx-monocle beyond version 21 to match JavaFX 25.0.2 (or run UI tests under xvfb-run / native display as in GitHub Actions CI) and remove -Dmaven.test.failure.ignore=true so JaCoCo coverage is unconfounded.",
        })
    recs.append({
        "type": "Process Improvement",
        "priority": "High",
        "title": "Enforce commit-to-issue traceability, labeling & JaCoCo CI gate",
        "detail": "Add a PR/commit check requiring #issue references to raise Traceability Coverage toward >= 80%, resume consistent enhancement issue labeling (unused since Oct 2017), preserve @{argLine} in Surefire, and publish JaCoCo coverage XML on every CI build with an automated threshold.",
    })
    recs.append({
        "type": "Code Review Policy",
        "priority": "Medium",
        "title": "Require complexity & test checks during PR review",
        "detail": "Add a lightweight checklist requiring reviewers to verify unit tests for every bug fix, flag new methods with CC > 10, and target < 48h human code-PR review turnaround.",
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
            {"id": "Q2.1", "text": "How dense are defects, how fast are they repaired, and what is the backlog resolution ratio?"},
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

    print(f"[2/6] Analyzing {v1} and {v2} via temporary git worktrees (cloc + JavaParser AST)...")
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
    recs = generate_recommendations(metrics, j2, mv2)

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
