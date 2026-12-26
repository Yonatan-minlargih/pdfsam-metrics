"""
Basic COCOMO I (Boehm, 1981) — Organic Mode Effort, Schedule & Cost Variance Estimator.

Includes explicit methodological disclosures & sensitivity analysis per Course Ch. 7:
  - Full-system rebuild estimates: Organic, Semi-Detached, Embedded modes.
  - Release-delta estimates: net added LOC vs modified/replaced LOC vs raw churn,
    reconciling `cloc` net delta vs `git diff --numstat` net delta.
  - Cost Variance (EV - AC) sensitivity across 3 AC assumptions:
      1. Active Git commit days / 22 (lower-bound proxy; excludes non-commit days)
      2. 50% sustained allocation across release calendar days
      3. 100% continuous calendar FTE ceiling (upper-bound)
  - Basic COCOMO I limitations (greenfield waterfall model, 2–50+ KSLOC calibration).
"""

from __future__ import annotations

from typing import Dict, Any

MODES: Dict[str, Dict[str, float]] = {
    "organic": {"a": 2.4, "b": 1.05, "c": 2.5, "d": 0.38},
    "semi_detached": {"a": 3.0, "b": 1.12, "c": 2.5, "d": 0.35},
    "embedded": {"a": 3.6, "b": 1.20, "c": 2.5, "d": 0.32},
}

DEFAULT_MONTHLY_RATE_USD = 6800.0
WORKDAYS_PER_MONTH = 22.0


def _basic_cocomo(ksloc: float, mode: str = "organic", rate_usd: float = DEFAULT_MONTHLY_RATE_USD) -> Dict[str, float]:
    m = MODES[mode]
    pm = m["a"] * (ksloc ** m["b"]) if ksloc > 0 else 0.0
    tdev_mo = m["c"] * (pm ** m["d"]) if pm > 0 else 0.0
    staff = (pm / tdev_mo) if tdev_mo > 0 else 0.0
    return {
        "pm": round(pm, 2),
        "tdev_months": round(tdev_mo, 2),
        "tdev_days": round(tdev_mo * 30.44, 1),
        "avg_team_size": round(staff, 2),
        "cost_usd": round(pm * rate_usd, 0),
    }


def _compute_delta_release(
    insertions: int,
    deletions: int,
    actual_calendar_days: float,
    active_human_days: int,
    human_contributors: int,
    rate_usd: float = DEFAULT_MONTHLY_RATE_USD,
    cloc_net_delta: int | None = None,
) -> Dict[str, Any]:
    net_added_loc = max(0, insertions - deletions)
    modified_loc = max(0, min(insertions, deletions))
    raw_churn_loc = max(0, insertions + deletions)

    delta_ksloc = max(net_added_loc / 1000.0, 0.05)

    m = MODES["organic"]
    delta_pm_raw = m["a"] * (delta_ksloc ** m["b"])
    delta_tdev_mo = m["c"] * (delta_pm_raw ** m["d"])
    delta_planned_days = delta_tdev_mo * 30.44

    actual_days = max(0.1, actual_calendar_days)
    sv_days = actual_days - delta_planned_days
    sv_pct = (sv_days / delta_planned_days) * 100.0 if delta_planned_days > 0 else 0.0

    # Sensitivity alternative using gross insertions (new + replaced lines)
    gross_ksloc = max(insertions / 1000.0, 0.05)
    gross_pm = m["a"] * (gross_ksloc ** m["b"])
    gross_tdev_days = (m["c"] * (gross_pm ** m["d"])) * 30.44

    # Earned Value (EV) vs 3 AC scenarios
    eff_active_days = max(1, active_human_days)
    eff_team = max(1, human_contributors)
    actual_effort_pm = eff_active_days / WORKDAYS_PER_MONTH
    calendar_fte_ceiling_pm = (actual_days / 30.44) * eff_team
    half_fte_pm = calendar_fte_ceiling_pm * 0.5

    ev_usd = delta_pm_raw * rate_usd
    ac_est_usd = actual_effort_pm * rate_usd
    ac_half_usd = half_fte_pm * rate_usd
    ac_ceiling_usd = calendar_fte_ceiling_pm * rate_usd

    cv_usd = ev_usd - ac_est_usd
    cv_pct = (cv_usd / ev_usd) * 100.0 if ev_usd > 0 else 0.0
    cpi = ev_usd / ac_est_usd if ac_est_usd > 0 else 1.0

    return {
        "java_insertions": insertions,
        "java_deletions": deletions,
        "added_loc": net_added_loc,
        "cloc_net_delta": cloc_net_delta,
        "git_vs_cloc_gap_loc": (net_added_loc - cloc_net_delta) if cloc_net_delta is not None else None,
        "modified_loc": modified_loc,
        "raw_java_churn_lines": raw_churn_loc,
        "delta_ksloc": round(delta_ksloc, 3),
        "effort_pm": round(delta_pm_raw, 2),
        "gross_insertions_ksloc": round(gross_ksloc, 3),
        "gross_insertions_effort_pm": round(gross_pm, 2),
        "gross_insertions_tdev_days": round(gross_tdev_days, 1),
        "planned_schedule_months": round(delta_tdev_mo, 2),
        "planned_schedule_days": round(delta_planned_days, 1),
        "actual_calendar_days": round(actual_days, 1),
        "schedule_variance_days": round(sv_days, 1),
        "schedule_variance_pct": round(sv_pct, 1),
        "active_human_days": eff_active_days,
        "human_contributors": eff_team,
        "actual_effort_pm_proxy": round(actual_effort_pm, 2),
        "half_fte_pm": round(half_fte_pm, 2),
        "calendar_fte_ceiling_pm": round(calendar_fte_ceiling_pm, 2),
        "monthly_rate_usd": rate_usd,
        "planned_cost_ev_usd": round(ev_usd, 0),
        "actual_cost_est_ac_usd": round(ac_est_usd, 0),
        "cost_variance_usd": round(cv_usd, 0),
        "cost_variance_pct": round(cv_pct, 1),
        "cpi": round(cpi, 2),
        "half_fte_cost_usd": round(ac_half_usd, 0),
        "half_fte_cv_usd": round(ev_usd - ac_half_usd, 0),
        "half_fte_cpi": round(ev_usd / ac_half_usd, 2) if ac_half_usd > 0 else 1.0,
        "fte_ceiling_cost_usd": round(ac_ceiling_usd, 0),
        "fte_ceiling_cv_usd": round(ev_usd - ac_ceiling_usd, 0),
        "fte_ceiling_cpi": round(ev_usd / ac_ceiling_usd, 2) if ac_ceiling_usd > 0 else 1.0,
    }


def compute_cocomo_and_variance(
    sloc_v2: int,
    actual_calendar_days_between_releases: float,
    delta_java_insertions: int,
    delta_java_deletions: int,
    delta_all_churn_lines: int | None = None,
    active_human_days_v2: int = 8,
    human_contributors_v2: int = 1,
    sloc_v1: int = 0,
    prev_release_info: Dict[str, Any] | None = None,
    monthly_rate_usd: float = DEFAULT_MONTHLY_RATE_USD,
) -> Dict[str, Any]:
    k2 = sloc_v2 / 1000.0
    k1 = sloc_v1 / 1000.0 if sloc_v1 > 0 else k2
    cloc_net_delta = (sloc_v2 - sloc_v1) if sloc_v1 > 0 else None

    full_v1 = _basic_cocomo(k1, "organic", monthly_rate_usd)
    full_v2 = _basic_cocomo(k2, "organic", monthly_rate_usd)
    semi_v2 = _basic_cocomo(k2, "semi_detached", monthly_rate_usd)
    emb_v2 = _basic_cocomo(k2, "embedded", monthly_rate_usd)

    delta_v2 = _compute_delta_release(
        insertions=delta_java_insertions,
        deletions=delta_java_deletions,
        actual_calendar_days=actual_calendar_days_between_releases,
        active_human_days=active_human_days_v2,
        human_contributors=human_contributors_v2,
        rate_usd=monthly_rate_usd,
        cloc_net_delta=cloc_net_delta,
    )

    delta_v1 = None
    if prev_release_info:
        delta_v1 = _compute_delta_release(
            insertions=prev_release_info.get("java_main_insertions", 0),
            deletions=prev_release_info.get("java_main_deletions", 0),
            actual_calendar_days=prev_release_info.get("calendar_days", 124.1),
            active_human_days=prev_release_info.get("active_human_days", 4),
            human_contributors=prev_release_info.get("human_contributors", 1),
            rate_usd=monthly_rate_usd,
        )

    return {
        "tool": "basic-cocomo-i-organic",
        "model_name": "Basic COCOMO I (Organic Mode)",
        "constants": MODES["organic"],
        "monthly_rate_usd": monthly_rate_usd,
        "ksloc_v1": round(k1, 3),
        "ksloc": round(k2, 3),
        "effort_estimate_v1_pm": full_v1["pm"],
        "effort_estimate_pm": full_v2["pm"],
        "estimated_schedule_months_v1": full_v1["tdev_months"],
        "estimated_schedule_months": full_v2["tdev_months"],
        "implied_team_size": full_v2["avg_team_size"],
        "estimated_full_rebuild_cost_v1_usd": full_v1["cost_usd"],
        "estimated_full_rebuild_cost_usd": full_v2["cost_usd"],
        "mode_comparison": {
            "organic": full_v2,
            "semi_detached": semi_v2,
            "embedded": emb_v2,
        },
        "delta_v1": delta_v1,
        "delta_v2": delta_v2,
        "delta_java_churn_lines": delta_v2["raw_java_churn_lines"],
        "delta_all_churn_lines": delta_all_churn_lines,
        "delta_ksloc": delta_v2["delta_ksloc"],
        "delta_effort_estimate_pm": delta_v2["effort_pm"],
        "delta_planned_schedule_days": delta_v2["planned_schedule_days"],
        "delta_actual_calendar_days": delta_v2["actual_calendar_days"],
        "schedule_variance_days": delta_v2["schedule_variance_days"],
        "schedule_variance_pct": delta_v2["schedule_variance_pct"],
        "cost_variance": delta_v2["cost_variance_usd"],
        "cost_variance_pct": delta_v2["cost_variance_pct"],
        "planned_cost_ev_usd": delta_v2["planned_cost_ev_usd"],
        "actual_cost_est_ac_usd": delta_v2["actual_cost_est_ac_usd"],
        "delta_estimated_cost_usd": delta_v2["planned_cost_ev_usd"],
        "limitations": [
            "Basic COCOMO I (Boehm, 1981; Ch. 7 Slides 6, 14–16, 25) was calibrated on 63 greenfield waterfall projects (typically 2–50+ KSLOC). Applying it to a <1 KSLOC maintenance diff is illustrative, not predictive.",
            "Omits 15 Intermediate COCOMO cost drivers, documentation/requirements, personnel turnover, security, and non-Java work (JDK/JavaFX 25 upgrade, GitHub Actions CI migration, MSI/MSIX Azure signing).",
            "Git commit-active days (8 days) is a lower-bound AC proxy because design, debugging, review, and CI testing days without a pushed commit are invisible in Git history.",
        ],
        "assumptions": [
            "Model: Basic COCOMO I Organic Mode (Boehm, 1981): Effort = 2.4 × KSLOC^1.05; Schedule = 2.5 × PM^0.38 months.",
            f"Release delta size: git diff --numstat net added src/main/java = {delta_v2['added_loc']} LOC ({delta_v2['delta_ksloc']} KSLOC; cloc net delta = {cloc_net_delta} LOC, gap = {delta_v2['git_vs_cloc_gap_loc']} lines due to comments/blank classification). Gross insertions = {delta_v2['java_insertions']} LOC ({delta_v2['gross_insertions_effort_pm']} PM), raw churn = {delta_v2['raw_java_churn_lines']} LOC.",
            f"Cost benchmark: ${monthly_rate_usd:,.0f} USD/person-month (Italy loaded senior Java developer employer cost for Sober Lemur S.r.l.).",
            f"EV − AC sensitivity (EV = ${delta_v2['planned_cost_ev_usd']:,.0f}): commit-day proxy ({delta_v2['active_human_days']}d = {delta_v2['actual_effort_pm_proxy']} PM) AC=${delta_v2['actual_cost_est_ac_usd']:,.0f}, CV=${delta_v2['cost_variance_usd']:,.0f} (CPI={delta_v2['cpi']}); 50% FTE ({delta_v2['half_fte_pm']} PM) AC=${delta_v2['half_fte_cost_usd']:,.0f}, CV=${delta_v2['half_fte_cv_usd']:,.0f} (CPI={delta_v2['half_fte_cpi']}); 100% FTE ceiling ({delta_v2['calendar_fte_ceiling_pm']} PM) AC=${delta_v2['fte_ceiling_cost_usd']:,.0f}, CV=${delta_v2['fte_ceiling_cv_usd']:,.0f} (CPI={delta_v2['fte_ceiling_cpi']}).",
        ],
    }
