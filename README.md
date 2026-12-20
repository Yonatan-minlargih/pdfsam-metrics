# PDFsam Basic — Software Metrics Aggregator Dashboard (SEng5053)

Lightweight, **zero-Docker** tool-wrapping pipeline and interactive web dashboard for the **Software Metrics-Based Quality Assessment and Improvement** group project (SEng5053, 5th Year, 2026/2027 Semester I).

## Team Members
| Name | Student ID |
| :--- | :--- |
| Yonatan Ayisheshim Minlargih | `bdu1508377` |
| Mikias Eyayaw Wondifraw | `bdu1507174` |
| Eyob Habtie Honelign | `bdu1506029` |
| Kaleab Desalegn Ayal | `bdu1506637` |
| Amha Kifle Ayalew | `bdu1505095` |

## What It Covers (All 27 Assignment Metrics)
- **Size & Complexity (5):** Lines of Code (`cloc`), Cyclomatic Complexity, Halstead metrics, Maintainability Index, Function Points (IFPUG heuristic)
- **Object-Oriented CK Metrics (6):** WMC, DIT, NOC, CBO, RFC, LCOM* (Henderson-Sellers normalized)
- **Quality Metrics (6):** Defect Density, MTTR, DRE (proxy), Test Coverage (JaCoCo XML), Test Pass Rate (Surefire XML), Code Duplication (clone detector)
- **Requirements Change Metrics (6):** Requirements Volatility, Requirement Stability, CR Closure Rate, Change Implementation Time, Change Impact, Traceability Coverage
- **Cost & Effort Metrics (4):** Review Efficiency (PR merge turnaround proxy), Effort Estimate (COCOMO II), Schedule Variance, Cost Variance (explicitly documented as unavailable)

Every metric is mapped to **4 GQM Goals (`G1–G4`) and 12 Questions**, benchmarked against industry thresholds, and exported as both raw tool JSON and report-ready CSV.

## Architecture
- `collector/cloc_wrapper.py` — wraps `cloc` (with Python fallback)
- `collector/java_metrics_wrapper.py` — Java static analyzer (CC, Halstead, MI, FP, CK metrics, code duplication, module hotspots)
- `collector/git_miner.py` — wraps `git` (commits, history span, churn, change impact, `#issue` traceability)
- `collector/github_issues_miner.py` — wraps `gh` CLI / GitHub REST API (bugs, enhancements, PR review efficiency)
- `collector/maven_test_wrapper.py` — parses Maven Surefire & JaCoCo XML reports
- `collector/effort_cost_calculator.py` — COCOMO II effort, schedule variance & assumptions
- `collector/aggregate.py` — runs all collectors across `v5.4.5` and `v6.0.0` via safe temporary `git worktree` checkouts
- `server.py` — zero-dependency Python HTTP server + `/api/metrics`, `/api/export/csv`, and `/api/run`
- `dashboard/` — interactive HTML/CSS/JS + Chart.js dashboard (no Node build step required)

## Quick Start (Windows PowerShell)

1. **Collect real metrics** (points to your local `pdfsam` clone):
   ```powershell
   cd "c:\Users\Yonat\Desktop\Software metrics\metrics-dashboard"
   python collector/aggregate.py --repo "..\pdfsam" --v1 v5.4.5 --v2 v6.0.0
   ```
   *(Add `--skip-github` if running offline.)*

2. **Launch the interactive dashboard:**
   ```powershell
   python server.py --repo "..\pdfsam" --v1 v5.4.5 --v2 v6.0.0 --port 8080
   ```
   Open **http://127.0.0.1:8080** in your browser. You can also click **Run Analysis** right inside the UI.

3. **Optional — Populate Test Pass Rate & Line Coverage (`M15`, `M16`):**
   Inside your local `pdfsam` clone (with `gettext` installed):
   ```powershell
   mvn test -B -Pno-headless-failing-tests org.jacoco:jacoco-maven-plugin:0.8.12:prepare-agent org.jacoco:jacoco-maven-plugin:0.8.12:report
   ```
   Then re-run step 1 (or click **Run Analysis**).

## Generated Deliverables (`data/`)
- `data/aggregated_metrics.json` — unified dataset for dashboard & report
- `data/metrics_summary.csv` — spreadsheet export of all 27 metrics
- `data/raw/*.json` — raw outputs from each wrapped tool (Deliverable #2)
