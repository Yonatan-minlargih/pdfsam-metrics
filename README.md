# PDFsam Basic — Software Metrics Aggregator Dashboard (SEng5053)

Lightweight pipeline and interactive web dashboard for the **Software Metrics-Based Quality Assessment and Improvement** group project (SEng5053, 5th Year, 2026/2027 Semester I).

## Team Members
| Name | Student ID |
| :--- | :--- |
| Yonatan Ayisheshim Minlargih | `BDU1508377` |
| Mikias Eyayaw Wondifraw | `BDU1507174` |
| Eyob Habtie Honelign | `BDU1506029` |
| Kaleab Desalegn Ayal | `BDU1506637` |
| Amha Kifle Ayalew | `BDU1505095` |

## What It Covers (All 27 Assignment Metrics)
- **Size & Complexity (5):** Lines of Code (`cloc` with `module-info.java` & `pdfsam-test` breakdown), Cyclomatic Complexity (real AST across methods + constructors), Full Whole-Program Halstead Software Science (Ch. 5 Slides 18–36, `B = E^(2/3)/3000`, `T = E/18`), Maintainability Index (both VS normalized 0–100 & classic Oman-Hagemeister using avg method CC), and IFPUG 4.x User-View Function Points (`config/function_points_spec.json` + Ch. 5 Slide 86 ISBSG cross-check)
- **Object-Oriented CK Metrics (6):** WMC, DIT (with known JDK/JavaFX superclass depths), NOC, CBO (internal + total), RFC (name/arity incl. constructors), LCOM* (Henderson-Sellers normalized on instance fields only, shadowing-aware, excluding static constants, enums, records & interfaces)
- **Quality Metrics (6):** Defect Density (strict release-date cutoff), MTTR (mean & median, strict cutoff), Defect Resolution Ratio (`DRE` backlog proxy, labeled honestly), Test Coverage (JaCoCo XML per-module & total), Test Pass Rate (Surefire XML per-module & total), Code Duplication (8-line clone detector reported as both total-SLOC % and comparable-line %)
- **Requirements Change Metrics (6):** Requirements Volatility & Stability (explicitly flagged `na` / unreliable because GitHub `enhancement` labeling stopped on `2017-10-22`), CR Closure Rate, Change Implementation Time, Change Impact, Traceability Coverage
- **Cost & Effort Metrics (4):** Review Efficiency (strict release-date cutoff separating `dependabot[bot]` & `.po` translation PRs from human code PRs), Effort Estimate (Basic COCOMO I Organic Mode), Schedule Variance, Cost Variance (`EV − AC` with 3-scenario AC sensitivity: commit-day proxy, 50% FTE, 100% FTE ceiling)

## Architecture
- `collector/AstAnalyzer.java` — real Java 21/25 AST analyzer powered by `javaparser-core:3.26.4`
- `collector/java_metrics_wrapper.py` — invokes `AstAnalyzer.java` + evaluates `config/function_points_spec.json`
- `collector/cloc_wrapper.py` — wraps `cloc` with `module-info.java` & `pdfsam-test` breakdown
- `collector/git_miner.py` — wraps `git` (commits, history span, production Java churn, active human dev days, traceability)
- `collector/github_issues_miner.py` — strict release-date snapshot miner (zero post-release leakage)
- `collector/maven_test_wrapper.py` — parses Maven Surefire & JaCoCo XML with per-module breakdown & failure root causes
- `collector/effort_cost_calculator.py` — Basic COCOMO I (Organic Mode) + gross/net delta notes + 3-scenario AC sensitivity
- `collector/aggregate.py` — runs all collectors across `v5.4.5` and `v6.0.0` via temporary `git worktree` checkouts
- `config/function_points_spec.json` — auditable IFPUG 4.x user-view inventory & 14 GSC ratings
- `server.py` — zero-dependency Python HTTP server (`/api/metrics`, `/api/export/csv`, `/api/raw/<file>`, `/api/run`) with no-cache headers
- `dashboard/` — presentation-ready HTML/CSS/JS + Chart.js dashboard featuring:
  - **5 tabs:** Overview, All 27 Metrics (with **Why / How / Interpretation** drawers), Goal–Question–Metric (clickable rows), Charts & Hotspots (with `Include i18n (.po)` toggle), and **Pipeline & Tools** (visual 6-stage flow, live **Inspect JSON** raw tool output modal, Before/After audit corrections, recommendations & acronym glossary)
  - **Interactive acronym tooltips** (hover or keyboard-focus any dotted acronym across the entire site for its expansion and plain-English definition)
  - **Present Mode** toggle for larger classroom/projector readability

## Quick Start (Windows PowerShell)

1. **Ensure `javaparser-core:3.26.4` is cached (one-time):**
   ```powershell
   mvn -q -B dependency:get "-Dartifact=com.github.javaparser:javaparser-core:3.26.4"
   ```

2. **Launch the interactive dashboard:**
   ```powershell
   python server.py --repo "..\pdfsam" --v1 v5.4.5 --v2 v6.0.0 --port 8080
   ```
   Open **http://127.0.0.1:8080** in your browser.

3. **Populate Test Pass Rate & Line Coverage (`M15`, `M16`) matching PDFsam's real CI (`.github/workflows/build.yml`):**
   - **Windows (native display, NO headless Monocle):**
     ```powershell
     mvn -B org.jacoco:jacoco-maven-plugin:0.8.16:prepare-agent test org.jacoco:jacoco-maven-plugin:0.8.16:report
     ```
     *(Note: PDFsam's parent `pom.xml` sets `<argLine>` without `@{argLine}`, so pass `-DargLine="@{argLine} --enable-preview ..."` or use a temporary `pom.xml` edit reverted after report generation. Do NOT pass `-Dmaven.test.failure.ignore=true` when checking CI pass status.)*
   - **Ubuntu Linux CI (headless Xvfb):**
     ```bash
     xvfb-run mvn -Djava.awt.headless=true -Dtestfx.robot=glass -Dtestfx.headless=true -Dprism.order=sw --batch-mode verify
     ```
   - Note that `pdfsam/pom.xml` pins `javafx-monocle:21` against `javafx:25.0.2` in `v6.0.0`, which causes TestFX UI failures when headless Monocle is forced on JDK 25.

## Generated Deliverables (`data/`)
- `data/aggregated_metrics.json` — unified dataset for dashboard & report
- `data/metrics_summary.csv` — spreadsheet export of all 27 metrics
- `data/raw/*.json` — raw outputs from each wrapped tool (Deliverable #2)
