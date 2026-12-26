let DATA = null;
const charts = {};
const expandedMetrics = new Set();

const TAB_LABELS = {
  overview: "Overview",
  metrics: "All 27 Metrics",
  gqm: "Goal–Question–Metric",
  hotspots: "Charts & Hotspots",
  pipeline: "Pipeline & Tools",
};

const UNIT_LABELS = {
  "SLOC": "source lines",
  "CC/method": "decisions per callable",
  "bits": "Halstead bits",
  "0–100": "score (0–100)",
  "FP": "IFPUG function points",
  "WMC/class": "complexity per class",
  "depth": "inheritance levels",
  "children": "direct subclasses",
  "classes": "coupled classes",
  "methods": "callable methods",
  "0–1 norm": "cohesion score (0–1)",
  "bugs/KSLOC": "bugs per 1,000 lines",
  "days": "days",
  "%": "percent",
  "files/commit": "files per commit",
  "person-months": "person-months",
  "USD": "US dollars",
};

// Complete acronym dictionary for hover/focus tooltips & Glossary panel
const ACRONYMS = {
  "LCOM*": { full: "Normalized Lack of Cohesion in Methods", desc: "Henderson-Sellers metric in [0, 1]; 0 = cohesive, 1 = unrelated methods." },
  "KSLOC": { full: "Thousand Source Lines of Code", desc: "1,000 non-blank, non-comment source lines used in COCOMO and defect density." },
  "NCLOC": { full: "Non-Commented Lines of Code", desc: "Executable and declaration lines excluding blanks and comments." },
  "IFPUG": { full: "International Function Point Users Group", desc: "Standard body governing Function Point Analysis (FPA) counting rules." },
  "ISBSG": { full: "International Software Benchmarking Standards Group", desc: "Research organization providing Java productivity benchmarks (10.6 h/FP)." },
  "COCOMO": { full: "Constructive Cost Model", desc: "Boehm's (1981) algorithmic effort, schedule, and cost estimation model." },
  "SLOC": { full: "Source Lines of Code", desc: "Physical code length excluding blank lines and comments." },
  "TDEV": { full: "Development Time", desc: "Estimated calendar duration (months) in COCOMO: 2.5 × PM^0.38." },
  "MTTR": { full: "Mean Time to Repair", desc: "Average elapsed days from bug creation to closure." },
  "JPMS": { full: "Java Platform Module System", desc: "Java 9+ module system defined by module-info.java descriptors." },
  "AGPL": { full: "GNU Affero General Public License", desc: "Copyleft open-source license used by PDFsam Basic (v3.0)." },
  "JSON": { full: "JavaScript Object Notation", desc: "Structured text format used for raw tool outputs and API responses." },
  "WMC": { full: "Weighted Methods per Class", desc: "Sum of Cyclomatic Complexity across all methods and constructors in a class." },
  "DIT": { full: "Depth of Inheritance Tree", desc: "Longest inheritance path from a class to java.lang.Object." },
  "NOC": { full: "Number of Children", desc: "Count of direct project subclasses extending a class or interface." },
  "CBO": { full: "Coupling Between Objects", desc: "Count of distinct external types referenced by a class." },
  "RFC": { full: "Response for a Class", desc: "Class callables plus distinct external methods/constructors invoked." },
  "DRE": { full: "Defect Removal Efficiency", desc: "Ratio of defects removed before release (proxied via backlog closure ratio here)." },
  "GQM": { full: "Goal-Question-Metric", desc: "Basili et al. (1994) paradigm linking goals to questions and metrics." },
  "GSC": { full: "General System Characteristics", desc: "14 factors (F1–F14, rated 0–5) used to compute IFPUG TCF." },
  "AFP": { full: "Adjusted Function Points", desc: "Unadjusted Function Points multiplied by TCF (AFP = UFP × TCF)." },
  "UFP": { full: "Unadjusted Function Points", desc: "Weighted sum of ILF, EIF, EI, EO, and EQ components before TCF." },
  "TCF": { full: "Technical Complexity Factor", desc: "IFPUG adjustment factor: 0.65 + 0.01 × ΣGSC (also called VAF)." },
  "VAF": { full: "Value Adjustment Factor", desc: "Synonym for IFPUG Technical Complexity Factor (TCF)." },
  "ILF": { full: "Internal Logical File", desc: "Logically related data maintained inside the application boundary." },
  "EIF": { full: "External Interface File", desc: "Reference data residing outside the application boundary." },
  "CPI": { full: "Cost Performance Index", desc: "Earned Value divided by Actual Cost (CPI ≥ 1.0 indicates under/on budget)." },
  "JDK": { full: "Java Development Kit", desc: "Java compiler and runtime; PDFsam migrated from JDK 21 to JDK 25." },
  "GUI": { full: "Graphical User Interface", desc: "Interactive JavaFX desktop interface." },
  "CLI": { full: "Command-Line Interface", desc: "Terminal tools wrapped by the collector (cloc, git, gh, mvn, java)." },
  "CSV": { full: "Comma-Separated Values", desc: "Spreadsheet-friendly export format for metrics_summary.csv." },
  "XML": { full: "Extensible Markup Language", desc: "Report format emitted by Maven Surefire and JaCoCo." },
  "API": { full: "Application Programming Interface", desc: "HTTP/JSON endpoints exposed by server.py and GitHub." },
  "AST": { full: "Abstract Syntax Tree", desc: "Structured compiler tree parsed by JavaParser 3.26.4." },
  "FTE": { full: "Full-Time Equivalent", desc: "Standard full-time developer workload (~22 workdays per month)." },
  "OSS": { full: "Open-Source Software", desc: "Publicly licensed software with inspectable source and issue history." },
  "LOC": { full: "Lines of Code", desc: "Count of source lines representing software length." },
  "CC": { full: "Cyclomatic Complexity", desc: "McCabe's count of linearly independent paths (1 + decision points)." },
  "MI": { full: "Maintainability Index", desc: "Composite maintainability score from Halstead Volume, CC, and LOC." },
  "FP": { full: "Function Points", desc: "Language-independent measure of user-visible software functionality." },
  "EI": { full: "External Input", desc: "User or external process entering data that updates internal state." },
  "EO": { full: "External Output", desc: "Process producing derived data or files sent outside the boundary." },
  "EQ": { full: "External Inquiry", desc: "Interactive read/query returning stored data without derivation." },
  "CK": { full: "Chidamber and Kemerer", desc: "Foundational suite of 6 object-oriented metrics (WMC, DIT, NOC, CBO, RFC, LCOM*)." },
  "CR": { full: "Change Request", desc: "Feature enhancement or modification request tracked in GitHub." },
  "PR": { full: "Pull Request", desc: "Code or dependency change proposed for review and merge on GitHub." },
  "QA": { full: "Quality Assurance", desc: "Testing and verification activities that prevent/detect defects." },
  "CI": { full: "Continuous Integration", desc: "Automated build and test workflow (.github/workflows/build.yml)." },
  "OO": { full: "Object-Oriented", desc: "Software design paradigm centered on classes, inheritance, and encapsulation." },
  "PM": { full: "Person-Months", desc: "Standard effort unit (~160 hours or 22 workdays per developer-month)." },
  "EV": { full: "Earned Value", desc: "Planned monetary value of delivered software work." },
  "AC": { full: "Actual Cost", desc: "Modeled or incurred cost to deliver the release increment." },
  "CV": { full: "Cost Variance", desc: "Earned Value minus Actual Cost (EV − AC; positive = under budget)." },
  "SV": { full: "Schedule Variance", desc: "Actual minus planned calendar days (negative = ahead of schedule)." },
};

// Detailed metric interpretations for ALL 27 metrics (displayed in expandable drawers)
const METRIC_INTERPRETATIONS = {
  M01: { why: "Physical code size normalizes defect density, duplication, and COCOMO effort.", how: "cloc 2.12 on src/main/java/*.java excluding tests, .po translations, blanks, and comments.", meaning: "Grew +453 SLOC (+2.9%) to 16,099 (15,449 app-only excl. module-info.java and pdfsam-test), indicating disciplined, incremental evolution in the lower band of a large desktop system." },
  M02: { why: "Measures linearly independent execution paths, predicting testability and defect risk (McCabe threshold ≤ 10).", how: "JavaParser AST count of 1 + decisions across all 1,423 methods and constructors (incl. package-private).", meaning: "Stable at 1.37 per callable (Good). Most routines are short and readable; only isolated methods in SelectionTable (max CC = 19) and PdfListParser (13) exceed 10." },
  M03: { why: "Quantifies lexical token size, mental comparisons, difficulty, effort, and predicted defects.", how: "Whole-program AST token counters per Ch. 5 rules (brackets, delimiters, keywords, and calls as operators; B = E^(2/3)/3000).", meaning: "Volume rose +3.8% to 1,598,240.79 bits alongside SLOC. Extreme derived bugs (B = 1,480.91) illustrate Ch. 5 Slide 49: Halstead was calibrated on small C/assembly routines, not 130K-token Java systems." },
  M04: { why: "Combines Volume, CC, and LOC into a single maintainability indicator.", how: "Normalized Visual Studio 0–100 scale using avg callable CC (not WMC sum). Classic Oman-Hagemeister (incl. comments) also recorded.", meaning: "Slightly dipped to 47.57 (Warning band 40–65), pulled down by large UI classes (SelectionTable = 5.36, PreferenceConfig = 15.06). Classic MI averaged 123.44 thanks to AGPL/Javadoc comments." },
  M05: { why: "Language-independent functional size reflecting user-visible capabilities.", how: "Auditable IFPUG 4.x user-view spec (config/function_points_spec.json) + 14 GSC ratings, cross-checked with ISBSG 10.6 h/FP.", meaning: "Increased from 235.62 to 244.11 AFP (+3.6%), matching real v6.0.0 additions (#784 folder drop, 3-state Compress enum, signed MSI/MSIX). ISBSG check gives 16.17 PM (replacing the 10×-inflated 2,958 FP regex heuristic)." },
  M06: { why: "Captures total complexity concentrated inside a class to gauge maintenance effort.", how: "Sum of CC across all methods and constructors per top-level non-module type.", meaning: "Avg WMC is 5.25 (Good ≤ 20), showing well-distributed responsibilities. SelectionTable (WMC = 80) is the primary outlier warranting decomposition." },
  M07: { why: "Deeper inheritance aids reuse but complicates understanding inherited behavior.", how: "AST inheritance path to Object incorporating real JDK/JavaFX depths (TableView = 5, VBox = 5, Button = 7).", meaning: "Max DIT is 10 (At Risk vs generic ≤ 5), driven by ToolSelectableSidebarButton. Seven of ten levels belong to standard JavaFX controls, leaving only three project-authored layers." },
  M08: { why: "High subclass fan-out magnifies regression risk whenever a base class changes.", how: "Direct project subclasses extending each class or interface via AST.", meaning: "Steady at 0.19 (Good ≤ 2; max 8), showing a flat hierarchy that favors composition and events over wide inheritance trees." },
  M09: { why: "High coupling creates ripple effects and weakens modularity.", how: "Distinct AST type references (imports, fields, params, returns, casts, news) excluding self; internal and total tracked.", meaning: "Internal CBO averages 3.17 (Good ≤ 9; total incl. JDK/JavaFX/Sejda = 8.77). Coupling concentrates naturally in orchestrators (PdfsamApp = 31, SelectionTable = 28, ServicesConfig = 25)." },
  M10: { why: "Large response sets increase testing and debugging complexity.", how: "Callables defined in class plus distinct invoked method/constructor signatures (name/arity).", meaning: "Rose modestly from 15.86 to 16.47 (Good ≤ 30). Elevated peaks sit in UI coordinators (SelectionTable = 242, SingleSelectionPane = 118, PdfsamApp = 104)." },
  M11: { why: "Identifies classes mixing unrelated responsibilities.", how: "Henderson-Sellers normalized LCOM* on instance fields only (n = 163 regular classes; excludes static constants, enums, records, interfaces; shadowing-aware).", meaning: "Improved slightly from 0.475 to 0.474 (Good ≤ 0.500). Removing non-applicable types exposed true cohesion in UI controllers like SelectionTable (0.940) and SingleSelectionPane (0.921)." },
  M12: { why: "Normalizes bugs by code size for fair cross-release quality comparison.", how: "Closed GitHub 'bug' issues strictly ≤ release cutoff divided by KSLOC (bug #845 closed July 2026 excluded).", meaning: "Declined from 2.94 to 2.86 bugs/KSLOC (Warning 1.0–5.0) due to SLOC growth. Caveat: all 46 closed bug-labeled issues closed on or before Oct 2018." },
  M13: { why: "Measures responsiveness in fixing reported defects.", how: "Mean and median elapsed days from created_at to closed_at on closed bug issues ≤ release cutoff (n = 46).", meaning: "Mean is 38.76d (At Risk > 30d), heavily skewed by 2014–2015 outliers (max 405.4d). Median repair is only 0.99 days (< 24h), showing fast routine fixes." },
  M14: { why: "Classic DRE evaluates pre-release QA interception effectiveness.", how: "Backlog resolution ratio Closed/(Closed+Open) at release cutoff (internal QA defect logs are private in OSS).", meaning: "95.83% (46/48). Relabeled Informational because a public backlog ratio is not equivalent to true pre-release Capers Jones DRE." },
  M15: { why: "Shows how much executable code and branching logic automated tests exercise.", how: "JaCoCo 0.8.16 XML LINE & BRANCH counters across 17 instrumented modules (v6.0.0 run natively on Windows matching CI).", meaning: "75.28% line / 65.57% branch (Warning, near 80% target). Service (88.49%), UI components (83.74%), i18n (82.69%), and GUI (81.10%) exceed 80%; 7 tool modules trail (40–60%). Note v5.4.5 (53.85%) reflects a headless Monocle baseline." },
  M16: { why: "Measures reliability of the automated test suite.", how: "Maven Surefire TEST-*.xml: passed / (total − skipped), run without -Dmaven.test.failure.ignore=true.", meaning: "100.00% (918/918 passed, 0 failures, 0 errors across 226 suites; Good). Refutes earlier 90.16% headless Monocle-21 mismatch results that wrongly blamed pdfsam-gui." },
  M17: { why: "Duplicated code multiplies defect-fix effort and divergence risk.", how: "Exact normalized 8-line clone detector divided by total non-module-info SLOC (15,725; SonarQube-comparable).", meaning: "3.34% (526 dup lines across 29 files; Warning just above 3.0% gate; 5.58% of comparable non-trivial lines). Good candidate for shared utilities in pdfsam-ui-components." },
  M18: { why: "Tracks requirement churn affecting schedule and rework risk.", how: "Enhancement-labeled issues created/closed in release window / total enhancements.", meaning: "Marked Not Available (N/A): GitHub's 'enhancement' label stopped being applied after 2017-10-22. Reporting 0% would falsely imply zero change despite JDK 25, Compress enum, MSI/MSIX signing, and #784." },
  M19: { why: "Complement of Requirements Volatility (100% − Volatility%).", how: "Derived directly from M18 enhancement-labeled issue window.", meaning: "Marked Not Available (N/A) because M18 lacks valid labeling after October 2017." },
  M20: { why: "Reflects long-term completion effectiveness for feature requests.", how: "Closed / (Closed + Open) enhancement-labeled issues at release cutoff.", meaning: "96.88% (62/64; Good ≥ 80%) across the historical enhancement backlog prior to label abandonment." },
  M21: { why: "Measures lead time to deliver accepted feature requests.", how: "Mean and median elapsed days from created_at to closed_at (n = 62 historical enhancements).", meaning: "Mean 161.11d (Informational), heavily skewed by long-deferred ideas; median delivery is a far healthier 7.21 days." },
  M22: { why: "Indicates whether commits are isolated or touch many modules at once.", how: "Average files modified per commit across two 34-commit windows (v5.4.0..v5.4.5 and v5.4.5..v6.0.0).", meaning: "Rose from 9.00 to 15.15 files/commit (+68.3%), driven by cross-cutting v6.0.0 changes (Compress enum 34 files, GitHub Actions MSI/MSIX 65 files, and 54 .po translation files)." },
  M23: { why: "Enables auditability, root-cause analysis, and impact tracing between code and tickets.", how: "Percentage of the latest 200 commit messages at each tag referencing #<issue_id>.", meaning: "Dropped from 13.50% to 7.50% (At Risk, target ≥ 80%). Only 1 of 26 human commits in v5.4.5..v6.0.0 referenced an issue (#784)." },
  M24: { why: "Measures code-review responsiveness using PR turnaround as a public proxy.", how: "Mean/median days from PR creation to merge strictly ≤ release cutoff, separating dependabot[bot] from human PRs.", meaning: "9.94d overall across 34 PRs ≤ v6.0.0 (29 bot, 5 human code PRs). Human code PRs averaged 7.69d (median 7.15d), reflecting a solo-maintainer cadence." },
  M25: { why: "Estimates development effort (PM) and monetary rebuild value.", how: "Basic COCOMO I Organic Mode: PM = 2.4 × KSLOC^1.05 at $6,800/PM (Italy loaded senior Java rate).", meaning: "Full rebuild: 43.09 PM ($292,984) in v5.4.5 and 44.40 PM ($301,897) in v6.0.0. Delta (0.463 KSLOC git net; cloc = 453 LOC): 1.07 PM ($7,271 EV). Larger than ISBSG FP estimate (16.17 PM)." },
  M26: { why: "Compares actual release calendar duration against planned COCOMO duration.", how: "Actual calendar days minus COCOMO I TDEV days (negative = ahead of schedule).", meaning: "v6.0.0 delta finished in 62.9d vs 78.1d estimated (SV = −15.2d, ahead). Caveat: Ch. 7 Slide 25 notes greenfield waterfall TDEV is illustrative only for <1 KSLOC OSS maintenance cycles." },
  M27: { why: "Compares Earned Value (EV) against Actual Cost (AC) for budget efficiency.", how: "EV ($7,271) − AC across 3 sensitivity scenarios because private OSS payroll is unavailable.", meaning: "Commit-day proxy (8d = 0.36 PM = $2,473) yields +$4,798 (CPI = 2.94) but ignores non-commit days. 50% FTE ($7,026) yields +$245 (CPI = 1.04); 100% FTE ceiling ($14,051) yields −$6,780 (CPI = 0.52)." },
};

const PIPELINE_STEPS = [
  { num: "Step 1", title: "Clean Worktrees", desc: "git worktree isolates v5.4.5 & v6.0.0 detached snapshots safely." },
  { num: "Step 2", title: "SLOC + Real AST", desc: "cloc 2.12 + JavaParser 3.26.4 AST (0 parse errors, records, pkg-private methods)." },
  { num: "Step 3", title: "CI-Parity Tests", desc: "Maven Surefire 3.5.5 + JaCoCo 0.8.16 XML parsed per module." },
  { num: "Step 4", title: "Git & GitHub", desc: "Churn, traceability & strict release-cutoff issue/PR mining." },
  { num: "Step 5", title: "FP & COCOMO I", desc: "IFPUG 4.x user-view spec + Boehm Organic Mode w/ AC sensitivity." },
  { num: "Step 6", title: "Aggregate & UI", desc: "Outputs JSON, CSV & live GQM dashboard with raw-output inspector." },
];

const WRAPPED_TOOLS = [
  { tool: "cloc 2.12", metrics: "M01", purpose: "Production SLOC excl. tests, .po, blanks/comments + module-info breakdown (cloc_wrapper.py).", files: ["cloc_v5.4.5.json", "cloc_v6.0.0.json"] },
  { tool: "JavaParser 3.26.4 AST", metrics: "M02–M04, M06–M11, M17", purpose: "Real Java 21/25 AST analyzer (AstAnalyzer.java + java_metrics_wrapper.py).", files: ["java_metrics_v5.4.5.json", "java_metrics_v6.0.0.json"] },
  { tool: "IFPUG 4.x Spec", metrics: "M05", purpose: "Auditable user-view EI/EO/EQ/ILF/EIF count + 14 GSC ratings + ISBSG check.", files: [] },
  { tool: "Maven Surefire 3.5.5 & JaCoCo 0.8.16", metrics: "M15, M16", purpose: "Per-module test pass rates & line/branch coverage (maven_test_wrapper.py).", files: ["maven_tests_v5.4.5.json", "maven_tests_v6.0.0.json"] },
  { tool: "Git CLI", metrics: "M22, M23", purpose: "Commit churn, active human days & #issue traceability (git_miner.py).", files: ["git_v5.4.5_to_v6.0.0.json"] },
  { tool: "GitHub CLI / REST API", metrics: "M12–M14, M18–M21, M24", purpose: "Strict release-date cutoffs & bot PR filtering (github_issues_miner.py).", files: ["github_issues.json"] },
  { tool: "Basic COCOMO I Script", metrics: "M25–M27", purpose: "Organic Mode effort, SV & 3-scenario EV − AC sensitivity (effort_cost_calculator.py).", files: [] },
];

const AUDIT_CORRECTIONS = [
  { area: "M16 Test Pass Rate & M15 Coverage", before: "90.16% (715/793), 53.42% line (blamed pdfsam-gui)", after: "100.00% (918/918, 226 suites), 75.28% line", fix: "Headless javafx-monocle:21 mismatched JavaFX 25.0.2 and excluded 26 suites. Re-running on native Windows display matching build.yml CI fixed all 78 false failures." },
  { area: "Java Type & Method Parsing", before: "361 types; ServicesConfig = 0 methods; LongColumn hotspot", after: "371 top-level / 411 total (48 records); ServicesConfig = 9", fix: "Replaced regex scanner with JavaParser 3.26.4 AST; excluded 19 module-info.java files and static enum fields." },
  { area: "M05 Function Points", before: "2,958 FP (regex heuristic ≈ 196 PM ISBSG)", after: "244.11 AFP (IFPUG 4.x ≈ 16.17 PM ISBSG)", fix: "Cross-check against Ch. 5 Slide 86 caught a 10× overcount; replaced with auditable user-view feature inventory." },
  { area: "M03 Halstead & M07 DIT", before: "Summed per-file V = 357K; B = V/3000; DIT max = 5", after: "Whole-program V = 1.60M; B = E^(2/3)/3000; DIT max = 10", fix: "Followed Ch. 5 counting rules globally and encoded real JDK/JavaFX superclass chains (e.g., Button = 7, TableView = 5)." },
  { area: "M12 Defect Density & M24 PR Time", before: "47 bugs (leaked #845); 14 PRs (8 post-v6.0.0)", after: "46 bugs ≤ v6.0.0; 34 PRs ≤ v6.0.0 (5 human)", fix: "Enforced strict release-date cutoff (2026-03-30) and separated dependabot[bot] bumps from human code PRs." },
  { area: "M18/M19 Req. Volatility & Stability", before: "0% / 100% marked Good", after: "Not Available (N/A)", fix: "Enhancement label was abandoned on 2017-10-22; zero labeled issues does not mean zero requirements change." },
];

// Build regex matching longest acronyms first (case-sensitive word boundary)
const ACR_KEYS = Object.keys(ACRONYMS).sort((a, b) => b.length - a.length);
const ACR_PATTERN = new RegExp(`(?<![A-Za-z0-9_])(${ACR_KEYS.map(k => k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})(?![A-Za-z0-9_])`, "g");

function annotateAcronyms(rootEl) {
  if (!rootEl) return;
  const walker = document.createTreeWalker(rootEl, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      const parent = node.parentElement;
      if (!parent) return NodeFilter.FILTER_REJECT;
      const tag = parent.tagName;
      if (["SCRIPT", "STYLE", "CODE", "PRE", "ABBR", "INPUT", "SELECT", "OPTION", "TEXTAREA", "CANVAS", "BUTTON"].includes(tag)) {
        return NodeFilter.FILTER_REJECT;
      }
      if (parent.closest(".glossary-item") && tag === "STRONG") {
        return NodeFilter.FILTER_REJECT;
      }
      if (!node.nodeValue || node.nodeValue.trim().length < 2) return NodeFilter.FILTER_REJECT;
      ACR_PATTERN.lastIndex = 0;
      return ACR_PATTERN.test(node.nodeValue) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
    },
  });
  const nodes = [];
  let n;
  while ((n = walker.nextNode())) nodes.push(n);
  nodes.forEach(textNode => {
    const val = textNode.nodeValue;
    ACR_PATTERN.lastIndex = 0;
    const frag = document.createDocumentFragment();
    let lastIdx = 0;
    let match;
    while ((match = ACR_PATTERN.exec(val)) !== null) {
      const acr = match[1];
      if (!ACRONYMS[acr]) continue;
      if (match.index > lastIdx) frag.appendChild(document.createTextNode(val.slice(lastIdx, match.index)));
      const abbr = document.createElement("abbr");
      abbr.className = "acr";
      abbr.dataset.acr = acr;
      abbr.tabIndex = 0;
      abbr.textContent = acr;
      frag.appendChild(abbr);
      lastIdx = match.index + acr.length;
    }
    if (lastIdx < val.length) frag.appendChild(document.createTextNode(val.slice(lastIdx)));
    textNode.replaceWith(frag);
  });
}

// Floating tooltip event delegation
const tooltipEl = document.getElementById("acrTooltip");
function showTooltip(target) {
  const acr = target.dataset.acr;
  const info = ACRONYMS[acr];
  if (!info || !tooltipEl) return;
  tooltipEl.innerHTML = `<strong>${acr} — ${info.full}</strong><span>${info.desc}</span>`;
  tooltipEl.classList.remove("hidden");
  tooltipEl.setAttribute("aria-hidden", "false");
  const rect = target.getBoundingClientRect();
  const tw = tooltipEl.offsetWidth || 280;
  const th = tooltipEl.offsetHeight || 60;
  let left = rect.left + rect.width / 2 - tw / 2;
  left = Math.max(10, Math.min(window.innerWidth - tw - 10, left));
  let top = rect.top - th - 8;
  if (top < 8) top = rect.bottom + 8;
  tooltipEl.style.left = `${left}px`;
  tooltipEl.style.top = `${top}px`;
}
function hideTooltip() {
  if (!tooltipEl) return;
  tooltipEl.classList.add("hidden");
  tooltipEl.setAttribute("aria-hidden", "true");
}
document.addEventListener("mouseover", e => {
  const el = e.target.closest && e.target.closest("abbr.acr");
  if (el) showTooltip(el);
});
document.addEventListener("mouseout", e => {
  if (e.target.closest && e.target.closest("abbr.acr")) hideTooltip();
});
document.addEventListener("focusin", e => {
  const el = e.target.closest && e.target.closest("abbr.acr");
  if (el) showTooltip(el);
});
document.addEventListener("focusout", e => {
  if (e.target.closest && e.target.closest("abbr.acr")) hideTooltip();
});

// Raw JSON preview modal
async function openRawModal(filename) {
  const modal = document.getElementById("rawModal");
  const title = document.getElementById("rawModalTitle");
  const meta = document.getElementById("rawModalMeta");
  const body = document.getElementById("rawModalBody");
  title.textContent = filename;
  meta.textContent = "Loading raw tool output...";
  body.textContent = "";
  modal.classList.remove("hidden");
  try {
    const res = await fetch(`/api/raw/${encodeURIComponent(filename)}`);
    const out = await res.json();
    if (!res.ok) throw new Error(out.error || "Unable to load raw file");
    const kb = (out.size_bytes / 1024).toFixed(1);
    meta.textContent = `${kb} KB${out.truncated ? " (showing first 120 KB preview)" : ""} — data/raw/${out.name}`;
    body.textContent = out.preview;
  } catch (err) {
    meta.textContent = "Error";
    body.textContent = err.message;
  }
}
function closeRawModal() {
  document.getElementById("rawModal").classList.add("hidden");
}

function fmt(val, maxDigits = 2) {
  if (val === null || val === undefined) return "Not available";
  if (typeof val === "number") {
    if (Number.isInteger(val)) return val.toLocaleString();
    return val.toLocaleString(undefined, { maximumFractionDigits: maxDigits });
  }
  return String(val);
}

function fmtMetricValue(val, unit = "") {
  if (val === null || val === undefined) return "N/A";
  if (typeof val === "number" && unit === "USD") {
    const absStr = Math.abs(val).toLocaleString(undefined, { maximumFractionDigits: 0 });
    return val < 0 ? `-$${absStr}` : `+$${absStr}`;
  }
  if (typeof val === "number" && unit === "0–1 norm") return val.toFixed(3);
  return fmt(val);
}

function fmtDelta(delta, unit = "") {
  if (!delta || delta.abs === null || delta.abs === undefined) return "—";
  const sign = delta.abs > 0 ? "+" : "";
  if (unit === "USD") {
    const absStr = Math.abs(delta.abs).toLocaleString(undefined, { maximumFractionDigits: 0 });
    const valStr = delta.abs < 0 ? `-$${absStr}` : `+$${absStr}`;
    const pct = delta.pct !== null && delta.pct !== undefined ? ` (${sign}${delta.pct}%)` : "";
    return `${valStr}${pct}`;
  }
  if (unit === "0–1 norm") {
    const pct = delta.pct !== null && delta.pct !== undefined ? ` (${sign}${delta.pct}%)` : "";
    return `${sign}${delta.abs.toFixed(3)}${pct}`;
  }
  const pct = delta.pct !== null && delta.pct !== undefined ? ` (${sign}${delta.pct}%)` : "";
  return `${sign}${fmt(delta.abs)}${pct}`;
}

function statusLabel(s) {
  return { good: "Good", warn: "Warning", risk: "At Risk", info: "Informational", na: "Not Available" }[s] || s;
}

function showBanner(msg, isError = false) {
  const el = document.getElementById("statusBanner");
  el.textContent = msg;
  el.classList.toggle("error", isError);
  el.classList.remove("hidden");
}

function destroyChart(id) {
  if (charts[id]) { charts[id].destroy(); delete charts[id]; }
}

function setChartDefaults() {
  if (window.Chart) {
    Chart.defaults.font.family = 'ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif';
    Chart.defaults.font.size = 12;
    Chart.defaults.color = "#52504A";
  }
}

const barValuePlugin = {
  id: "barValueLabels",
  afterDatasetsDraw(chart) {
    if (chart.config.type !== "bar" || chart.options.indexAxis === "y") return;
    const { ctx } = chart;
    ctx.save();
    ctx.font = '600 10.5px ui-sans-serif, "Segoe UI", Helvetica, Arial, sans-serif';
    ctx.fillStyle = "#4A4842";
    ctx.textAlign = "center";
    chart.data.datasets.forEach((ds, di) => {
      const meta = chart.getDatasetMeta(di);
      if (meta.hidden) return;
      meta.data.forEach((bar, idx) => {
        const val = ds.data[idx];
        if (val === null || val === undefined) return;
        ctx.fillText(String(val), bar.x, bar.y - 5);
      });
    });
    ctx.restore();
  },
};

function switchTab(tabName) {
  hideTooltip();
  document.querySelectorAll(".nav-item").forEach(btn => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", active ? "true" : "false");
  });
  document.querySelectorAll(".tab-panel").forEach(panel => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
  document.getElementById("breadcrumbActive").textContent = TAB_LABELS[tabName] || "Overview";
  window.scrollTo({ top: 0, behavior: "instant" });
  const mainEl = document.querySelector(".main");
  if (mainEl) mainEl.scrollTop = 0;
}

function jumpToMetric(metricId) {
  expandedMetrics.add(metricId);
  document.getElementById("searchInput").value = "";
  document.getElementById("categoryFilter").value = "all";
  document.getElementById("statusFilter").value = "all";
  switchTab("metrics");
  if (DATA) renderMetricsTable(DATA);
  requestAnimationFrame(() => {
    const row = document.getElementById(`metric-row-${metricId}`);
    if (row) {
      row.scrollIntoView({ behavior: "smooth", block: "center" });
      row.classList.add("metric-highlight");
      setTimeout(() => row.classList.remove("metric-highlight"), 1800);
    }
  });
}

function renderOverview(data) {
  const v1 = data.project.versions.v1;
  const v2 = data.project.versions.v2;
  document.getElementById("versionBadge").textContent = `${v1} → ${v2}`;
  document.getElementById("thV1").textContent = v1;
  document.getElementById("thV2").textContent = v2;

  const c1 = data.details.cloc.v1;
  const c2 = data.details.cloc.v2;
  const j2 = data.details.java.v2;
  const git = data.details.git;
  const gh = data.details.github;
  const mv = data.details.maven;
  const mv1 = data.details.maven_v1 || {};
  const co = data.details.cocomo;
  const dv2 = co.delta_v2 || {};

  const kpis = [
    { label: `Production SLOC (${v2})`, val: fmt(c2.main_sloc), sub: `${v1}: ${fmt(c1.main_sloc)} · ${fmt(c2.app_only_main_sloc || c2.main_sloc)} app-only` },
    { label: "Top-Level Java Types", val: fmt(j2.top_level_types || j2.total_type_declarations), sub: `${fmt(j2.total_type_declarations)} incl. nested (${j2.type_breakdown ? j2.type_breakdown.record : 0} records)` },
    { label: "Test Line Coverage", val: mv.line_coverage_pct !== null ? `${mv.line_coverage_pct}%` : "N/A", sub: `Branch: ${mv.branch_coverage_pct}% · ${v1}: ${mv1.line_coverage_pct}% (headless)` },
    { label: "Test Pass Rate", val: mv.test_pass_rate_pct !== null ? `${mv.test_pass_rate_pct}%` : "N/A", sub: `${mv.tests_passed}/${mv.tests_executed} passed (${mv.surefire_suites} suites)` },
    { label: "IFPUG Function Points", val: fmt((j2.complexity.function_points || {}).afp), sub: `UFP ${(j2.complexity.function_points || {}).ufp} · TCF ${(j2.complexity.function_points || {}).tcf}` },
    { label: "Full Rebuild (COCOMO I)", val: `$${fmt(co.estimated_full_rebuild_cost_usd)}`, sub: `${fmt(co.effort_estimate_pm)} PM · ${fmt(co.estimated_schedule_months)} mo` },
  ];
  document.getElementById("kpiGrid").innerHTML = kpis
    .map(k => `<div class="kpi"><div class="kpi-label">${k.label}</div><div class="kpi-val">${k.val}</div><div class="kpi-sub">${k.sub}</div></div>`)
    .join("");

  const details = [
    ["Repository", data.project.github_slug],
    ["Baseline Release", `${v1} (${data.project.versions.v1_date || "—"})`],
    ["Target Release", `${v2} (${data.project.versions.v2_date || "—"})`],
    ["History Span", `${(git.history_span_months / 12).toFixed(1)} years (${git.v2_commit_count.toLocaleString()} commits)`],
    ["Closed Bug Reports (≤ v6.0.0)", `${gh.issues.closed_bugs} closed (median MTTR: ${fmt(gh.quality.mttr_median_days)}d)`],
    ["MI / Duplication", `${fmt(j2.complexity.maintainability_index_avg)} / 100 · ${fmt(j2.duplication.duplication_pct)}% dup`],
  ];
  document.getElementById("essentialsGrid").innerHTML = details
    .map(([k, v]) => `<div class="detail-item"><dt>${k}</dt><dd>${v}</dd></div>`)
    .join("");

  const counts = { good: 0, warn: 0, risk: 0, info: 0, na: 0 };
  data.metrics.forEach(m => { counts[m.status] = (counts[m.status] || 0) + 1; });
  destroyChart("healthChart");
  charts.healthChart = new Chart(document.getElementById("healthChart"), {
    type: "doughnut",
    data: {
      labels: ["Good", "Warning", "At Risk", "Informational", "Not Available"],
      datasets: [{ data: [counts.good, counts.warn, counts.risk, counts.info, counts.na], backgroundColor: ["#1B5E36", "#C68400", "#99221F", "#1F6FEB", "#8C8A84"], borderWidth: 2, borderColor: "#FFFFFF" }],
    },
    options: { responsive: true, maintainAspectRatio: false, cutout: "62%", plugins: { legend: { display: false } } },
  });
  document.getElementById("healthLegend").innerHTML = [
    ["good", "Good"], ["warn", "Warning"], ["risk", "At Risk"], ["info", "Informational"], ["na", "Not Available"],
  ].map(([k, lbl]) => `<span class="badge badge-${k}">${lbl}: ${counts[k]}</span>`).join("");

  const highlights = [
    `<strong>Code changes:</strong> ${git.delta.commits} commits across ${git.delta.files_changed} files (${fmt(git.delta.java_main_churn)} production Java lines changed; ${fmt(dv2.added_loc)} net added).`,
    `<strong>Defects &amp; PRs (strict cutoff ≤ ${v2}):</strong> ${gh.issues.closed_bugs} closed bugs (post-release #845 excluded); ${gh.review_efficiency.merged_prs_sampled} merged PRs (${gh.review_efficiency.pr_human_code_n} human, ${gh.review_efficiency.pr_bot_n} bot).`,
    `<strong>Commit traceability:</strong> ${fmt(git.traceability.recent_200_traceability_pct)}% of the latest 200 commits reference an issue ID.`,
    `<strong>Automated tests (native display CI):</strong> ${mv.tests_passed}/${mv.tests_executed} passed (100%) across ${mv.surefire_suites} suites; ${mv.line_coverage_pct}% line / ${mv.branch_coverage_pct}% branch coverage.`,
  ];
  document.getElementById("highlightsBox").innerHTML = `<ul>${highlights.map(h => `<li>${h}</li>`).join("")}</ul>`;

  const mc = co.mode_comparison || {};
  const modelRows = [
    ["Organic Mode (Selected — small, familiar team, < 50 KSLOC)", mc.organic],
    ["Semi-Detached Mode (Comparison)", mc.semi_detached],
    ["Embedded Mode (Comparison)", mc.embedded],
  ].filter(([, r]) => r);
  document.querySelector("#cocomoModelTable tbody").innerHTML = modelRows.map(([name, r], idx) => `
    <tr>
      <td>${idx === 0 ? `<strong>${name}</strong>` : name}</td>
      <td class="num">${idx === 0 ? `<strong>${fmt(r.pm)}</strong>` : fmt(r.pm)}</td>
      <td class="num">${fmt(r.tdev_months)}</td>
      <td class="num">${fmt(r.avg_team_size)}</td>
      <td class="num">${idx === 0 ? `<strong>$${fmt(r.cost_usd)}</strong>` : `$${fmt(r.cost_usd)}`}</td>
    </tr>
  `).join("");

  const deltaItems = [
    ["Net Added Java Size (git / cloc)", `${fmt(dv2.added_loc)} / ${fmt(dv2.cloc_net_delta)} LOC`],
    ["Planned Release Effort", `${fmt(dv2.effort_pm)} PM (${fmt(dv2.planned_schedule_days)}d est.)`],
    ["Active Commit-Day Proxy", `${fmt(dv2.actual_effort_pm_proxy)} PM (${dv2.active_human_days} days)`],
    ["Benchmark Labor Rate", `$${fmt(co.monthly_rate_usd)} / PM (Italy loaded)`],
    ["Planned Value (EV)", `$${fmt(dv2.planned_cost_ev_usd)}`],
    ["Actual Cost Proxy (AC)", `$${fmt(dv2.actual_cost_est_ac_usd)}`],
  ];
  document.getElementById("cocomoDeltaGrid").innerHTML = deltaItems
    .map(([k, v]) => `<div class="detail-item"><dt>${k}</dt><dd>${v}</dd></div>`)
    .join("");

  const acRows = [
    ["Commit-active days proxy (lower bound)", dv2.actual_effort_pm_proxy, dv2.planned_cost_ev_usd, dv2.actual_cost_est_ac_usd, dv2.cost_variance_usd, dv2.cpi],
    ["50% sustained allocation", dv2.half_fte_pm, dv2.planned_cost_ev_usd, dv2.half_fte_cost_usd, dv2.half_fte_cv_usd, dv2.half_fte_cpi],
    ["100% continuous calendar FTE ceiling", dv2.calendar_fte_ceiling_pm, dv2.planned_cost_ev_usd, dv2.fte_ceiling_cost_usd, dv2.fte_ceiling_cv_usd, dv2.fte_ceiling_cpi],
  ].filter(r => r[1] != null);
  document.querySelector("#acSensitivityTable tbody").innerHTML = acRows.map(([lbl, pm, ev, ac, cv, cpi]) => `
    <tr>
      <td>${lbl}</td>
      <td class="num">${fmt(pm)}</td>
      <td class="num">$${fmt(ev)}</td>
      <td class="num">$${fmt(ac)}</td>
      <td class="num"><strong>${cv >= 0 ? "+" : "-"}$${fmt(Math.abs(cv))}</strong></td>
      <td class="num">${fmt(cpi)}</td>
    </tr>
  `).join("");

  const h1 = (data.details.java.v1.complexity || {}).halstead || {};
  const h2 = (j2.complexity || {}).halstead || {};
  document.getElementById("thHalV1").textContent = v1;
  document.getElementById("thHalV2").textContent = v2;
  const hRows = [
    ["Distinct operators", "μ₁", h1.n1, h2.n1, 0],
    ["Distinct operands", "μ₂", h1.n2, h2.n2, 0],
    ["Total operator occurrences", "N₁", h1.N1, h2.N1, 0],
    ["Total operand occurrences", "N₂", h1.N2, h2.N2, 0],
    ["Program vocabulary", "μ = μ₁ + μ₂", h1.vocabulary, h2.vocabulary, 0],
    ["Program length", "N = N₁ + N₂", h1.length, h2.length, 0],
    ["Estimated length", "N̂ = μ₁·log₂(μ₁) + μ₂·log₂(μ₂)", h1.estimated_length, h2.estimated_length, 2],
    ["Purity ratio", "PR = N̂ / N", h1.purity_ratio, h2.purity_ratio, 4],
    ["Program volume", "V = N·log₂(μ)", h1.volume, h2.volume, 2],
    ["Program difficulty", "D = (μ₁/2)·(N₂/μ₂)", h1.difficulty, h2.difficulty, 2],
    ["Program level", "L = 1 / D", h1.program_level, h2.program_level, 6],
    ["Intelligence content", "I = V / D", h1.intelligence_content, h2.intelligence_content, 2],
    ["Programming effort", "E = V × D", h1.effort, h2.effort, 0],
    ["Programming time (hours)", "T = E / 18 (sec) ÷ 3600", h1.programming_time_hours, h2.programming_time_hours, 2],
    ["Estimated delivered bugs", "B = E^(2/3) / 3000", h1.estimated_bugs, h2.estimated_bugs, 2],
  ];
  document.querySelector("#halsteadTable tbody").innerHTML = hRows.map(([name, sym, a, b, dg]) => `
    <tr>
      <td>${name}</td>
      <td><code>${sym}</code></td>
      <td class="num">${fmt(a, dg)}</td>
      <td class="num"><strong>${fmt(b, dg)}</strong></td>
    </tr>
  `).join("");

  const pms = mv.per_module || [];
  document.querySelector("#moduleTestTable tbody").innerHTML = pms.map(m => {
    const failCnt = (m.tests_failures || 0) + (m.tests_errors || 0);
    const cls = failCnt > 0 ? "badge-risk" : "badge-good";
    return `
      <tr>
        <td><strong>${m.module}</strong></td>
        <td class="num">${m.suites}</td>
        <td class="num">${m.tests_passed}/${m.tests_executed}</td>
        <td class="num">${m.tests_skipped}</td>
        <td class="num">${m.tests_failures} / ${m.tests_errors}</td>
        <td class="num"><span class="badge ${cls}">${m.pass_rate_pct != null ? m.pass_rate_pct.toFixed(1) + "%" : "N/A"}</span></td>
        <td class="num">${m.line_coverage_pct != null ? `${m.line_coverage_pct.toFixed(2)}% (${m.jacoco_line_covered}/${m.jacoco_line_total})` : "N/A"}</td>
        <td class="num">${m.branch_coverage_pct != null ? `${m.branch_coverage_pct.toFixed(2)}%` : "n/a"}</td>
      </tr>`;
  }).join("");

  const ck1 = data.details.java.v1.ck_metrics;
  const ck2 = j2.ck_metrics;
  destroyChart("overviewCkChart");
  charts.overviewCkChart = new Chart(document.getElementById("overviewCkChart"), {
    type: "bar",
    plugins: [barValuePlugin],
    data: {
      labels: ["WMC (avg)", "DIT (max)", "NOC (avg)", "CBO (avg int.)", "RFC (avg)", "LCOM* (×10)"],
      datasets: [
        { label: v1, data: [ck1.wmc_avg, ck1.dit_max, ck1.noc_avg, ck1.cbo_avg, ck1.rfc_avg, +(ck1.lcom_avg * 10).toFixed(2)], backgroundColor: "#CFCFC9", borderRadius: 3 },
        { label: v2, data: [ck2.wmc_avg, ck2.dit_max, ck2.noc_avg, ck2.cbo_avg, ck2.rfc_avg, +(ck2.lcom_avg * 10).toFixed(2)], backgroundColor: "#1F6FEB", borderRadius: 3 },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      layout: { padding: { top: 20 } },
      scales: {
        x: { grid: { display: false }, ticks: { color: "#52504A" } },
        y: { beginAtZero: true, grid: { color: "#E9E9E7" }, ticks: { color: "#52504A" } },
      },
      plugins: { legend: { labels: { color: "#2F2E2B" } } },
    },
  });

  annotateAcronyms(document.getElementById("tab-overview"));
}

function renderMetricsTable(data) {
  const catSel = document.getElementById("categoryFilter");
  if (catSel.options.length <= 1) {
    [...new Set(data.metrics.map(m => m.category))].forEach(c => {
      const opt = document.createElement("option");
      opt.value = c;
      opt.textContent = c;
      catSel.appendChild(opt);
    });
  }
  const q = document.getElementById("searchInput").value.trim().toLowerCase();
  const cat = catSel.value;
  const st = document.getElementById("statusFilter").value;

  const filtered = data.metrics.filter(m => {
    if (cat !== "all" && m.category !== cat) return false;
    if (st !== "all" && m.status !== st) return false;
    const interp = METRIC_INTERPRETATIONS[m.id];
    const interpTxt = interp ? `${interp.why} ${interp.how} ${interp.meaning}` : "";
    if (q && !`${m.id} ${m.category} ${m.name} ${m.tool} ${m.note} ${interpTxt} ${m.goal} ${m.question}`.toLowerCase().includes(q)) return false;
    return true;
  });

  document.getElementById("metricsCountLabel").textContent = `${filtered.length} of ${data.metrics.length}`;

  const tbody = document.querySelector("#metricsTable tbody");
  tbody.innerHTML = filtered.map(m => {
    const isOpen = expandedMetrics.has(m.id);
    const interp = METRIC_INTERPRETATIONS[m.id] || {};
    return `
      <tr id="metric-row-${m.id}" class="metric-row" data-mid="${m.id}">
        <td><strong>${m.id}</strong></td>
        <td>
          <strong>${m.name}</strong>
          <div class="cat-tag">${m.category} · ${UNIT_LABELS[m.unit] || m.unit}</div>
        </td>
        <td><code>${m.goal}/${m.question}</code></td>
        <td class="num">${fmtMetricValue(m.v1, m.unit)}</td>
        <td class="num"><strong>${fmtMetricValue(m.v2, m.unit)}</strong></td>
        <td class="num">${fmtDelta(m.delta, m.unit)}</td>
        <td>${m.benchmark}</td>
        <td><span class="badge badge-${m.status}">${statusLabel(m.status)}</span></td>
        <td><button type="button" class="expand-btn" data-mid="${m.id}">${isOpen ? "Hide" : "Interpret"}</button></td>
      </tr>
      ${isOpen ? `
      <tr class="metric-detail-row">
        <td colspan="9">
          <div class="interp-grid">
            <div class="interp-box">
              <div class="interp-label">Why It Is Measured</div>
              <p>${interp.why || "Core assignment quality attribute."}</p>
            </div>
            <div class="interp-box">
              <div class="interp-label">How It Was Measured</div>
              <p>${interp.how || m.tool}</p>
            </div>
            <div class="interp-box">
              <div class="interp-label">Interpretation (${data.project.versions.v2})</div>
              <p>${interp.meaning || m.note || "No additional interpretation."}</p>
            </div>
          </div>
          <div class="detail-meta">
            <span><strong>Tool:</strong> ${m.tool}</span>
            <span><strong>Category:</strong> ${m.category}</span>
            <span><strong>Unit:</strong> ${m.unit}</span>
          </div>
        </td>
      </tr>` : ""}`;
  }).join("");

  tbody.querySelectorAll("tr.metric-row").forEach(tr => {
    tr.addEventListener("click", () => {
      const mid = tr.dataset.mid;
      if (expandedMetrics.has(mid)) expandedMetrics.delete(mid);
      else expandedMetrics.add(mid);
      renderMetricsTable(DATA);
    });
  });

  annotateAcronyms(document.getElementById("tab-metrics"));
}

function renderGQM(data) {
  const container = document.getElementById("gqmContainer");
  container.innerHTML = data.gqm_goals.map(g => `
    <div class="panel gqm-goal">
      <h2>${g.id}: ${g.purpose} ${g.issue}</h2>
      <div class="gqm-meta"><strong>Object:</strong> ${g.object} · <strong>Viewpoint:</strong> ${g.viewpoint}</div>
      ${g.questions.map(q => {
        const linked = data.metrics.filter(m => m.question === q.id);
        return `
          <div class="gqm-q">
            <div class="gqm-q-title">${q.id} — ${q.text}</div>
            <ul class="gqm-m-list">
              ${linked.map(m => `
                <li class="gqm-m-item" data-jump="${m.id}" title="Click to inspect ${m.id} interpretation">
                  <span><strong>${m.id}</strong> ${m.name}</span>
                  <span class="gqm-m-right">
                    <span class="gqm-m-val">${fmtMetricValue(m.v2, m.unit)}</span>
                    <span class="badge badge-${m.status}">${statusLabel(m.status)}</span>
                  </span>
                </li>
              `).join("")}
            </ul>
          </div>`;
      }).join("")}
    </div>
  `).join("");

  container.querySelectorAll(".gqm-m-item").forEach(item => {
    item.addEventListener("click", () => jumpToMetric(item.dataset.jump));
  });

  annotateAcronyms(document.getElementById("tab-gqm"));
}

function renderChurnChart(data) {
  const includeI18n = document.getElementById("includeI18nToggle").checked;
  let churn = data.details.git.delta.top_churn_modules.slice();
  if (!includeI18n) churn = churn.filter(m => m.module !== "pdfsam-i18n");
  churn = churn.slice(0, 10);
  destroyChart("moduleChurnChart");
  charts.moduleChurnChart = new Chart(document.getElementById("moduleChurnChart"), {
    type: "bar",
    data: {
      labels: churn.map(m => m.module),
      datasets: [{ label: "Lines Changed", data: churn.map(m => m.churn), backgroundColor: churn.map(m => m.module === "pdfsam-i18n" ? "#8C8A84" : "#1B5E36"), borderRadius: 3 }],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { grid: { color: "#E9E9E7" }, ticks: { color: "#52504A" } },
        y: { grid: { display: false }, ticks: { color: "#2F2E2B" } },
      },
      plugins: { legend: { display: false } },
    },
  });
}

function renderHotspots(data) {
  const j2 = data.details.java.v2;
  const mods = j2.modules.slice(0, 10);
  destroyChart("moduleSlocChart");
  charts.moduleSlocChart = new Chart(document.getElementById("moduleSlocChart"), {
    type: "bar",
    data: {
      labels: mods.map(m => m.module),
      datasets: [{ label: "Source Lines of Code", data: mods.map(m => m.sloc), backgroundColor: "#1F6FEB", borderRadius: 3 }],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { grid: { color: "#E9E9E7" }, ticks: { color: "#52504A" } },
        y: { grid: { display: false }, ticks: { color: "#2F2E2B" } },
      },
      plugins: { legend: { display: false } },
    },
  });

  renderChurnChart(data);

  document.querySelector("#hotspotComplexTable tbody").innerHTML = j2.hotspots.top_complex.map(c => `
    <tr>
      <td><strong>${c.name}</strong></td>
      <td class="mod-cell">${c.module}</td>
      <td class="num">${c.sloc}</td>
      <td class="num">${c.methods}</td>
      <td class="num"><strong>${c.wmc}</strong></td>
      <td class="num">${c.cc_max_method}</td>
      <td class="num">${c.cbo}</td>
      <td class="num">${c.rfc}</td>
      <td class="num">${c.lcom.toFixed(3)}</td>
      <td class="num">${c.mi.toFixed(2)}</td>
    </tr>
  `).join("");

  document.querySelector("#hotspotCoupledTable tbody").innerHTML = j2.hotspots.top_coupled.map(c => `
    <tr>
      <td><strong>${c.name}</strong></td>
      <td class="mod-cell">${c.module}</td>
      <td class="num">${c.sloc}</td>
      <td class="num"><strong>${c.cbo}</strong></td>
      <td class="num">${c.rfc}</td>
      <td class="num">${c.wmc}</td>
      <td class="num">${c.dit}</td>
      <td class="num">${c.noc}</td>
      <td class="num">${c.mi.toFixed(2)}</td>
    </tr>
  `).join("");

  annotateAcronyms(document.getElementById("tab-hotspots"));
}

function renderPipeline(data) {
  document.getElementById("pipelineFlow").innerHTML = PIPELINE_STEPS.map(s => `
    <div class="flow-step">
      <span class="flow-num">${s.num}</span>
      <div class="flow-title">${s.title}</div>
      <div class="flow-desc">${s.desc}</div>
    </div>
  `).join("");

  const tbody = document.querySelector("#toolsTable tbody");
  tbody.innerHTML = WRAPPED_TOOLS.map(t => `
    <tr>
      <td><strong>${t.tool}</strong></td>
      <td>${t.metrics}</td>
      <td>${t.purpose}</td>
      <td>${t.files.length ? t.files.map(f => `<button type="button" class="expand-btn raw-btn" data-file="${f}" style="margin:2px 4px 2px 0;">Inspect ${f}</button>`).join("") : `<span class="unit-sub">In-repo spec / model</span>`}</td>
    </tr>
  `).join("");
  tbody.querySelectorAll(".raw-btn").forEach(btn => {
    btn.addEventListener("click", () => openRawModal(btn.dataset.file));
  });

  document.querySelector("#auditTable tbody").innerHTML = AUDIT_CORRECTIONS.map(r => `
    <tr>
      <td><strong>${r.area}</strong></td>
      <td>${r.before}</td>
      <td><strong>${r.after}</strong></td>
      <td>${r.fix}</td>
    </tr>
  `).join("");

  const recs = data.recommendations || [];
  document.getElementById("recsContainer").innerHTML = recs.map(r => `
    <div class="rec-card">
      <div class="rec-head">
        <span class="badge badge-info">${r.type}</span>
        <span class="badge ${r.priority === "High" ? "badge-risk" : "badge-warn"}">Priority: ${r.priority}</span>
      </div>
      <div class="rec-title">${r.title}</div>
      <p class="rec-detail">${r.detail}</p>
    </div>
  `).join("");

  document.getElementById("glossaryGrid").innerHTML = Object.entries(ACRONYMS)
    .sort((a, b) => a[0].localeCompare(b[0]))
    .map(([acr, info]) => `<div class="glossary-item"><strong>${acr}</strong> — ${info.full}<span>${info.desc}</span></div>`)
    .join("");

  annotateAcronyms(document.getElementById("tab-pipeline"));
}

function renderAll(data) {
  DATA = data;
  setChartDefaults();
  document.getElementById("emptyState").classList.add("hidden");
  renderOverview(data);
  renderMetricsTable(data);
  renderGQM(data);
  renderHotspots(data);
  renderPipeline(data);
}

async function loadMetrics() {
  try {
    const res = await fetch("/api/metrics");
    if (!res.ok) {
      document.getElementById("emptyState").classList.remove("hidden");
      return;
    }
    renderAll(await res.json());
  } catch {
    document.getElementById("emptyState").classList.remove("hidden");
  }
}

document.querySelectorAll(".nav-item").forEach(btn => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

document.getElementById("sidebarToggle").addEventListener("click", (e) => {
  const collapsed = document.getElementById("sidebar").classList.toggle("collapsed");
  e.currentTarget.setAttribute("aria-expanded", collapsed ? "false" : "true");
});

document.getElementById("presentBtn").addEventListener("click", () => {
  const on = document.body.classList.toggle("present-mode");
  document.getElementById("presentBtn").textContent = on ? "Exit Present" : "Present Mode";
  // Trigger Chart.js resize cleanly
  Object.values(charts).forEach(ch => ch && ch.resize && ch.resize());
});

["searchInput", "categoryFilter", "statusFilter"].forEach(id => {
  document.getElementById(id).addEventListener("input", () => DATA && renderMetricsTable(DATA));
});

document.getElementById("includeI18nToggle").addEventListener("change", () => {
  if (DATA) renderChurnChart(DATA);
});

document.getElementById("rawModalClose").addEventListener("click", closeRawModal);
document.getElementById("rawModal").addEventListener("click", (e) => {
  if (e.target.id === "rawModal") closeRawModal();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { closeRawModal(); hideTooltip(); }
});

document.getElementById("refreshBtn").addEventListener("click", async () => {
  await loadMetrics();
  showBanner("Metrics refreshed.");
});

document.getElementById("exportJsonBtn").addEventListener("click", () => {
  if (!DATA) return;
  const blob = new Blob([JSON.stringify(DATA, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "pdfsam_aggregated_metrics.json";
  a.click();
});

document.getElementById("runBtn").addEventListener("click", async () => {
  const btn = document.getElementById("runBtn");
  btn.disabled = true;
  btn.textContent = "Running...";
  showBanner("Running metric collection...");
  try {
    const res = await fetch("/api/run", { method: "POST" });
    const out = await res.json();
    if (!res.ok) throw new Error(out.error || "Collection failed");
    showBanner(`Analysis complete (${out.metrics_count} metrics updated).`);
    await loadMetrics();
  } catch (err) {
    showBanner(`Error: ${err.message}`, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "Run Analysis";
  }
});

loadMetrics();
