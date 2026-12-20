"""
COCOMO II (Basic / Semi-Detached) Effort & Cost Estimator.
Since open-source repositories do not disclose internal developer salaries, budgets, or
planned project schedules, this module provides transparent, reproducible estimates and
explicitly documents every assumption required by Section 3 of the assignment.
"""

from __future__ import annotations

import math
from typing import Dict, Any


def compute_cocomo_and_variance(
    sloc: int,
    actual_calendar_days_between_releases: float,
    delta_java_churn_lines: int,
    delta_all_churn_lines: int | None = None,
) -> Dict[str, Any]:
    ksloc = sloc / 1000.0
    # COCOMO II Post-Architecture simplified (A=2.94, E=1.0997 nominal, B=3.67, F=0.3179)
    a, e = 2.94, 1.0997
    effort_pm = round(a * (ksloc ** e), 2) if ksloc > 0 else 0.0
    sched_months = round(3.67 * (effort_pm ** 0.3179), 2) if effort_pm > 0 else 0.0
    avg_team_size = round(effort_pm / sched_months, 2) if sched_months > 0 else 0.0

    # Incremental delta effort estimate for v5.4.5 -> v6.0.0 using production Java churn only
    # (excludes .po translation files, pom.xml, docs, and resources that skew raw git churn)
    effective_delta_lines = max(delta_java_churn_lines, 0)
    delta_ksloc = max(effective_delta_lines / 1000.0, 0.05)
    # Use marginal/equivalent effort ratio against full system (COCOMO II maintenance/delta model)
    delta_effort_pm = round(a * (delta_ksloc ** e), 2)
    delta_planned_days = round(3.67 * (delta_effort_pm ** 0.3179) * 30.44, 1)

    # Schedule variance: compare actual release cadence vs estimated delta schedule
    actual_days = round(actual_calendar_days_between_releases, 1)
    sv_days = round(actual_days - delta_planned_days, 1)
    sv_pct = round((sv_days / delta_planned_days) * 100.0, 1) if delta_planned_days > 0 else None

    # Cost variance unavailable publicly (no disclosed budget/rates) -> modeled transparently
    assumed_monthly_rate_usd = 5000  # illustrative nominal rate for open-source equivalent valuation
    estimated_cost_usd = round(effort_pm * assumed_monthly_rate_usd, 0)
    delta_est_cost_usd = round(delta_effort_pm * assumed_monthly_rate_usd, 0)

    return {
        "tool": "cocomo-ii-model",
        "ksloc": round(ksloc, 3),
        "effort_estimate_pm": effort_pm,
        "estimated_schedule_months": sched_months,
        "implied_team_size": avg_team_size,
        "estimated_full_rebuild_cost_usd": estimated_cost_usd,
        "delta_java_churn_lines": effective_delta_lines,
        "delta_all_churn_lines": delta_all_churn_lines,
        "delta_ksloc": round(delta_ksloc, 3),
        "delta_effort_estimate_pm": delta_effort_pm,
        "delta_planned_schedule_days": delta_planned_days,
        "delta_actual_calendar_days": actual_days,
        "schedule_variance_days": sv_days,
        "schedule_variance_pct": sv_pct,
        "cost_variance": None,
        "delta_estimated_cost_usd": delta_est_cost_usd,
        "assumptions": [
            "COCOMO II nominal parameters: A=2.94, E=1.0997, F=0.3179 (all cost drivers assumed nominal = 1.0).",
            f"Delta effort uses production Java churn only ({effective_delta_lines:,} lines in src/main/java/*.java), excluding translations/configs/docs.",
            "Cost variance is marked N/A (unavailable) because actual developer hours, salaries, and budgets are not publicly disclosed for open-source projects.",
            f"Illustrative equivalent cost uses ${assumed_monthly_rate_usd:,}/person-month nominal baseline.",
        ],
    }
