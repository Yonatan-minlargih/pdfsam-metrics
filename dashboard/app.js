let DATA = null;
const charts = {};
const expandedMetrics = new Set();

const TAB_LABELS = {
  overview: "Overview",
  metrics: "All 27 Metrics",
  gqm: "GQM Framework",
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
  "LCOM*": { full: "Normalized Lack of Cohesion in Methods", desc: "Measures how well a class's methods belong together (0 = cohesive, 1 = unrelated)." },
  "KSLOC": { full: "Thousand Source Lines of Code", desc: "1,000 lines of real code, excluding blanks and comments." },
  "NCLOC": { full: "Non-Commented Lines of Code", desc: "Code lines without blanks or comments." },
  "IFPUG": { full: "International Function Point Users Group", desc: "Standard organization for counting Function Points." },
  "ISBSG": { full: "International Software Benchmarking Standards Group", desc: "Source of industry Java productivity data (10.6 hours per FP)." },
  "COCOMO": { full: "Constructive Cost Model", desc: "Model that estimates effort, time, and cost from code size." },
  "SLOC": { full: "Source Lines of Code", desc: "Count of code lines, excluding blanks and comments." },
  "TDEV": { full: "Development Time", desc: "Estimated calendar months needed to build software." },
  "MTTR": { full: "Mean Time to Repair", desc: "Average days taken to close a reported bug." },
  "JPMS": { full: "Java Platform Module System", desc: "Java feature for organizing code into modules (module-info.java)." },
  "AGPL": { full: "GNU Affero General Public License", desc: "Open-source license used by PDFsam Basic." },
  "JSON": { full: "JavaScript Object Notation", desc: "Simple text format used to store structured tool outputs." },
  "WMC": { full: "Weighted Methods per Class", desc: "Total complexity of all methods inside a single class." },
  "DIT": { full: "Depth of Inheritance Tree", desc: "Number of parent classes between a class and Object." },
  "NOC": { full: "Number of Children", desc: "Number of direct subclasses extending a class or interface." },
  "CBO": { full: "Coupling Between Objects", desc: "How many other classes a class depends on." },
  "RFC": { full: "Response for a Class", desc: "Count of a class's own methods plus external methods it calls." },
  "DRE": { full: "Defect Removal Efficiency", desc: "Share of bugs caught and fixed before release." },
  "GQM": { full: "Goal-Question-Metric", desc: "Framework linking project goals to questions and measurable metrics." },
  "GSC": { full: "General System Characteristics", desc: "14 system factors rated 0 to 5 to adjust Function Points." },
  "AFP": { full: "Adjusted Function Points", desc: "Final Function Points after technical adjustment (UFP x TCF)." },
  "UFP": { full: "Unadjusted Function Points", desc: "Raw count of user-visible features before adjustment." },
  "TCF": { full: "Technical Complexity Factor", desc: "Adjustment multiplier derived from the 14 GSC ratings." },
  "VAF": { full: "Value Adjustment Factor", desc: "Another name for Technical Complexity Factor (TCF)." },
  "ILF": { full: "Internal Logical File", desc: "Data stored and managed inside the app." },
  "EIF": { full: "External Interface File", desc: "External data read by the app but owned elsewhere." },
  "CPI": { full: "Cost Performance Index", desc: "Earned Value divided by Actual Cost (1.0 or higher is on budget)." },
  "JDK": { full: "Java Development Kit", desc: "Tools to build and run Java apps (upgraded from 21 to 25)." },
  "GUI": { full: "Graphical User Interface", desc: "The desktop windows, buttons, and screens users interact with." },
  "CLI": { full: "Command-Line Interface", desc: "Text-based tools run from a terminal." },
  "CSV": { full: "Comma-Separated Values", desc: "Spreadsheet-friendly table export format." },
  "XML": { full: "Extensible Markup Language", desc: "Structured report format produced by Maven and JaCoCo." },
  "API": { full: "Application Programming Interface", desc: "Web endpoints connecting the dashboard, server, and GitHub." },
  "AST": { full: "Abstract Syntax Tree", desc: "Exact code tree parsed by JavaParser for accurate measurements." },
  "FTE": { full: "Full-Time Equivalent", desc: "One full-time developer workload (about 22 workdays per month)." },
  "OSS": { full: "Open-Source Software", desc: "Software with publicly viewable code and issue history." },
  "LOC": { full: "Lines of Code", desc: "Total count of source lines." },
  "CC": { full: "Cyclomatic Complexity", desc: "Number of independent code paths through a method." },
  "MI": { full: "Maintainability Index", desc: "0 to 100 score showing how easy code is to maintain." },
  "FP": { full: "Function Points", desc: "Measure of user-visible features independent of language." },
  "EI": { full: "External Input", desc: "User action that adds or updates data in the app." },
  "EO": { full: "External Output", desc: "Process that generates derived output or files." },
  "EQ": { full: "External Inquiry", desc: "Simple lookup that reads data without changing it." },
  "CK": { full: "Chidamber and Kemerer", desc: "Classic set of six object-oriented design metrics (WMC, DIT, NOC, CBO, RFC, LCOM*)." },
  "CR": { full: "Change Request", desc: "Proposed feature or update tracked in GitHub." },
  "PR": { full: "Pull Request", desc: "Proposed code or dependency change submitted for review." },
  "QA": { full: "Quality Assurance", desc: "Testing and checks that keep software reliable." },
  "CI": { full: "Continuous Integration", desc: "Automated build and test checks run on every push." },
  "OO": { full: "Object-Oriented", desc: "Design style built around classes, inheritance, and encapsulation." },
  "PM": { full: "Person-Months", desc: "Effort of one developer working for one month (about 160 hours)." },
  "EV": { full: "Earned Value", desc: "Estimated monetary value of the completed work." },
  "AC": { full: "Actual Cost", desc: "Estimated or real cost spent to deliver the update." },
  "CV": { full: "Cost Variance", desc: "Earned Value minus Actual Cost (positive means under budget)." },
  "SV": { full: "Schedule Variance", desc: "Actual minus estimated days (negative means ahead of schedule)." },
};

// Clear, plain interpretations for all 27 metrics
const METRIC_INTERPRETATIONS = {
  M01: { why: "Tracks code size and normalizes defect, clone, and cost metrics.", how: "Counted production Java lines with cloc 2.12 (no tests, blanks, or comments).", meaning: "Grew by 453 lines (+2.9%) to 16,099 (15,449 app-only). Growth is steady and manageable." },
  M02: { why: "Counts decision paths to spot hard-to-test methods (target: 10 or less).", how: "Parsed all 1,423 methods and constructors using JavaParser AST.", meaning: "Average is 1.37 (Good). Only a few methods exceed 10, led by SelectionTable (19)." },
  M03: { why: "Estimates code size, effort, and bugs from raw code tokens.", how: "Global Halstead count over all production Java tokens.", meaning: "Volume rose 3.8% to 1.60M bits. High predicted bugs (1,481) reflect a known limit of Halstead on large Java apps." },
  M04: { why: "Summarizes how easy the codebase is to read and maintain.", how: "Visual Studio 0 to 100 Maintainability Index using average method CC.", meaning: "Score is 47.57 (Good on Microsoft VS 20/10 thresholds). Outliers need work: SelectionTable (5.36, Low), PreferenceConfig (15.06), and SingleSelectionPane (16.05)." },
  M05: { why: "Measures user-visible features regardless of programming language.", how: "Manual IFPUG 4.x feature count checked against ISBSG benchmarks.", meaning: "Rose from 235.62 to 244.11 AFP (+3.6%), matching new v6.0.0 features like folder drop and signed installers." },
  M06: { why: "Shows how much logic is packed inside each class.", how: "Summed Cyclomatic Complexity across every method in a class.", meaning: "Average is 5.25 (Good). SelectionTable (80) is the main class to simplify." },
  M07: { why: "Deep inheritance trees are harder to understand and change.", how: "Measured longest parent chain to Object across all types, including nested classes and JavaFX.", meaning: "Max depth is 11 (MoveUpButton and MoveDownButton in SelectionTableToolbar; top-level max is 10). Seven levels come from JavaFX controls." },
  M08: { why: "Wide inheritance trees increase regression risk when changing base classes.", how: "Counted direct project subclasses per class or interface.", meaning: "Average is 0.19 (Good). The codebase stays flat and prefers composition." },
  M09: { why: "High coupling means changes ripple across many classes.", how: "Counted distinct classes each class references via AST.", meaning: "Internal average is 3.17 (Good; 8.77 including libraries). Coupling centers in PdfsamApp (31) and SelectionTable (28)." },
  M10: { why: "Large call sets make classes harder to test and debug.", how: "Counted a class's own methods plus unique external calls.", meaning: "Average is 16.47 (Good). UI coordinators carry the highest values, led by SelectionTable (242)." },
  M11: { why: "Flags classes that mix unrelated responsibilities.", how: "Henderson-Sellers LCOM* on 163 regular classes (instance fields only).", meaning: "Average is 0.474 (Good). SelectionTable (0.940) and SingleSelectionPane (0.921) should be split up." },
  M12: { why: "Tracks reported bugs per 1,000 lines of code.", how: "Closed GitHub bug issues up to the release date divided by KSLOC.", meaning: "2.86 bugs/KSLOC (Warning), slightly lower due to code growth. All 46 closed bug labels are from 2018 or earlier." },
  M13: { why: "Shows how quickly reported bugs get fixed.", how: "Average and median days from issue open to close (46 bugs).", meaning: "Mean is 38.76 days (At Risk) due to old outliers, but the median fix takes under 1 day (0.99d)." },
  M14: { why: "Shows what share of tracked defects have been closed.", how: "Closed bug issues divided by total bug issues at release.", meaning: "95.83% (46 of 48). Marked Informational because public GitHub issues do not capture private QA bugs." },
  M15: { why: "Shows how much code automated tests actually run.", how: "JaCoCo 0.8.16 line and branch reports across 17 modules (archived XMLs included).", meaning: "v6.0.0 is 75.28% line / 65.57% branch (Warning, close to 80%). Change from v5.4.5 is not comparable (headless vs native Windows). Lowest module: pdfsam-basic (28.0%)." },
  M16: { why: "Shows how reliably the automated test suite passes.", how: "Maven Surefire XML results from a native Windows run matching CI (archived XMLs included).", meaning: "v6.0.0 is 100% passed (918 of 918 across 226 suites; Good). Change from headless v5.4.5 is not comparable." },
  M17: { why: "Duplicate code increases maintenance work and bug risk.", how: "Detected exact repeated 8-line blocks across Java files.", meaning: "3.34% duplication (Warning, just above 3%). 526 repeated lines appear across 29 files." },
  M18: { why: "Tracks how often requirements change during a release.", how: "Checked GitHub enhancement-labeled issues in each release window.", meaning: "Not Available: the project stopped using the enhancement label after October 2017." },
  M19: { why: "Shows how stable requirements stayed (100% minus volatility).", how: "Derived directly from M18 enhancement-labeled issues.", meaning: "Not Available because enhancement labels stopped in 2017." },
  M20: { why: "Measures how many requested features were completed.", how: "Closed enhancement issues divided by total enhancement issues.", meaning: "96.88% (62 of 64; Informational). Based only on the old backlog before enhancement labels stopped in 2017." },
  M21: { why: "Tracks typical time to complete a feature request.", how: "Average and median days from opening to closing (62 items).", meaning: "Average is 161.11 days due to long-deferred items, while the median is only 7.21 days." },
  M22: { why: "Checks whether commits are small and focused or widespread.", how: "Average files touched per commit across 34 commits per release.", meaning: "Rose from 9.00 to 15.15 files/commit because of installer, Compress enum, and translation updates." },
  M23: { why: "Links code changes to tickets for easier debugging and audits.", how: "Share of commits in each non-overlapping release window referencing an issue number.", meaning: "8.82% (3/34) in v5.4.0..v5.4.5 and 2.94% (1/34) in v5.4.5..v6.0.0 (At Risk, target 80%)." },
  M24: { why: "Tracks how fast proposed code changes get reviewed and merged.", how: "Paginated fetch of all 224 closed PRs (124 merged); measures PRs merged inside each release window.", meaning: "v5.4.5 window: 6.53d (n=13). v6.0.0 window: 1.27d (n=1, bot PR #819). Cumulative <= v6.0.0: 14.04d (n=116); 23 non-bot PRs averaged 44.77d (median 4.86d)." },
  M25: { why: "Estimates effort and cost to rebuild the app or add the update.", how: "Basic COCOMO I Organic Mode at $6,800 per person-month.", meaning: "Full rebuild: 44.40 PM ($301,897). Update delta: 1.07 PM ($7,271 earned value)." },
  M26: { why: "Compares actual release days with the COCOMO estimate.", how: "Actual calendar days minus estimated schedule days.", meaning: "Finished 15.2 days ahead of the 78.1-day estimate (illustrative only for small open-source updates)." },
  M27: { why: "Checks if work delivered matches estimated cost.", how: "Earned Value ($7,271) minus Actual Cost across three effort scenarios.", meaning: "Commit-day proxy: +$4,798 (CPI 2.94). 50% time: +$245 (CPI 1.03). 100% full-time ceiling: -$6,780 (CPI 0.52)." },
};

const PIPELINE_STEPS = [
  { num: "Step 1", title: "Snapshot Code", desc: "Isolates v5.4.5 and v6.0.0 in clean Git worktrees." },
  { num: "Step 2", title: "Size & Structure", desc: "Runs cloc 2.12 and JavaParser AST analysis." },
  { num: "Step 3", title: "Tests & Coverage", desc: "Reads Maven Surefire and JaCoCo module reports." },
  { num: "Step 4", title: "History & Issues", desc: "Mines Git commits, bugs, and PRs up to release date." },
  { num: "Step 5", title: "Size & Cost Models", desc: "Applies IFPUG Function Points and COCOMO I." },
  { num: "Step 6", title: "Build Dashboard", desc: "Saves JSON, CSV, and updates all interactive views." },
];

const WRAPPED_TOOLS = [
  { tool: "cloc 2.12", metrics: "M01", purpose: "Counts production Java lines (excludes tests, blanks, and comments).", files: ["cloc_v5.4.5.json", "cloc_v6.0.0.json"] },
  { tool: "JavaParser 3.26.4", metrics: "M02-M04, M06-M11, M17", purpose: "Parses Java 21/25 syntax trees for complexity, OO metrics, and clones.", files: ["java_metrics_v5.4.5.json", "java_metrics_v6.0.0.json"] },
  { tool: "IFPUG 4.x Spec", metrics: "M05", purpose: "Counts user-visible features and cross-checks with ISBSG data.", files: [] },
  { tool: "Maven & JaCoCo", metrics: "M15, M16", purpose: "Reads unit test pass rates and line/branch coverage per module.", files: ["maven_tests_v5.4.5.json", "maven_tests_v6.0.0.json"] },
  { tool: "Git CLI", metrics: "M22, M23", purpose: "Measures file churn, active days, and issue link coverage.", files: ["git_v5.4.5_to_v6.0.0.json"] },
  { tool: "GitHub API", metrics: "M12-M14, M18-M21, M24", purpose: "Collects bugs, enhancements, and PR review times by release date.", files: ["github_issues.json"] },
  { tool: "COCOMO I Model", metrics: "M25-M27", purpose: "Calculates effort, schedule, and three cost scenarios.", files: [] },
];

const AUDIT_CORRECTIONS = [
  { area: "Tests & Coverage (M15, M16)", before: "90.16% pass rate, 53.42% coverage", after: "100% pass (918/918), 75.28% coverage", fix: "Headless Monocle 21 conflicted with JavaFX 25. Re-ran on Windows matching CI." },
  { area: "Java Parsing", before: "361 types; missed records & methods", after: "371 top-level / 411 total (48 records)", fix: "Replaced regex scanner with JavaParser AST." },
  { area: "Function Points (M05)", before: "2,958 FP (about 196 PM)", after: "244.11 AFP (about 16.17 PM)", fix: "ISBSG check caught a 10x overcount; replaced with manual IFPUG count." },
  { area: "Halstead & DIT (M03, M07)", before: "V = 357K; max DIT = 5", after: "V = 1.60M; max DIT = 11 (10 top-level)", fix: "Counted tokens globally, included nested classes (MoveUpButton), and added JavaFX depths." },
  { area: "Bugs & PRs (M12, M24)", before: "100-PR cap (9.94d, n=34); 47 bugs", after: "224 closed PRs paginated; 46 bugs <= v6.0.0", fix: "Added pagination, reported release windows (6.53d n=13 / 1.27d n=1), and separated 23 non-bot PRs." },
  { area: "Enhancements (M18, M19)", before: "0% / 100% shown as Good", after: "Not Available (N/A)", fix: "Enhancement label was unused after October 2017." },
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
  tooltipEl.innerHTML = `<strong>${acr}: ${info.full}</strong><span>${info.desc}</span>`;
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
    meta.textContent = `${kb} KB${out.truncated ? " (first 120 KB preview)" : ""} | data/raw/${out.name}`;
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

function fmtDelta(delta, unit = "", mid = "") {
  if (!delta || delta.abs === null || delta.abs === undefined) {
    return (mid === "M15" || mid === "M16") ? "Not comparable" : "N/A";
  }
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
    Chart.defaults.font.family = '"Inter", "Segoe UI Variable Text", "Segoe UI", -apple-system, sans-serif';
    Chart.defaults.font.size = 11.5;
    Chart.defaults.color = "#605E5C";
  }
}

function renderSegBar(barId, legendId, items) {
  const barEl = document.getElementById(barId);
  const legEl = document.getElementById(legendId);
  if (!barEl || !legEl) return;
  const total = items.reduce((s, it) => s + Math.max(0, Number(it.value) || 0), 0) || 1;
  barEl.innerHTML = items
    .filter(it => (Number(it.value) || 0) > 0)
    .map(it => `<div class="seg-piece" style="width:${((it.value / total) * 100).toFixed(2)}%;background:${it.color};" title="${it.label}: ${it.display ?? it.value}"></div>`)
    .join("");
  legEl.innerHTML = items
    .map(it => `<span class="seg-leg-item"><span class="seg-swatch" style="background:${it.color};"></span><span>${it.label} (${it.display ?? it.value})</span></span>`)
    .join("");
}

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
  const label = TAB_LABELS[tabName] || "Overview";
  document.getElementById("breadcrumbActive").textContent = label;
  const bladeTitle = document.getElementById("bladeViewTitle");
  if (bladeTitle) bladeTitle.textContent = label;
  window.scrollTo({ top: 0, behavior: "instant" });
  const mainEl = document.querySelector(".main");
  if (mainEl) mainEl.scrollTop = 0;
  // Resize charts cleanly when switching tabs
  setTimeout(() => Object.values(charts).forEach(ch => ch && ch.resize && ch.resize()), 30);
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
  document.getElementById("versionBadge").textContent = `${v1} to ${v2}`;
  const wsEl = document.getElementById("workspaceSlug");
  if (wsEl) wsEl.textContent = data.project.github_slug;
  document.getElementById("thV1").textContent = v1;
  document.getElementById("thV2").textContent = v2;

  const c1 = data.details.cloc.v1;
  const c2 = data.details.cloc.v2;
  const j2 = data.details.java.v2;
  const tb = j2.type_breakdown || { class: 0, record: 0, interface: 0, enum: 0 };
  const git = data.details.git;
  const gh = data.details.github;
  const mv = data.details.maven;
  const co = data.details.cocomo;
  const dv2 = co.delta_v2 || {};
  const fp = (j2.complexity.function_points || {});

  // Hero KPIs (Row 1 Wide Card)
  const heroItems = [
    {
      icon: `<svg viewBox="0 0 18 18" width="18" height="18" fill="none" stroke="#0078D4" stroke-width="1.6"><path d="M5 4L2 9l3 5M13 4l3 5-3 5M10.5 3l-3 12" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
      val: fmt(c2.main_sloc),
      label: `Production SLOC`,
    },
    {
      icon: `<svg viewBox="0 0 18 18" width="18" height="18" fill="none" stroke="#00B7C3" stroke-width="1.6"><rect x="2.5" y="2.5" width="5.5" height="5.5" rx="1"/><rect x="10" y="2.5" width="5.5" height="5.5" rx="1"/><rect x="6.25" y="10" width="5.5" height="5.5" rx="1"/></svg>`,
      val: fmt(j2.top_level_types || j2.total_type_declarations),
      label: `Top-level Java types`,
    },
    {
      icon: `<svg viewBox="0 0 18 18" width="18" height="18" fill="#107C10"><path d="M9 1.5a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15zm3.3 5.8l-3.9 4a.65.65 0 0 1-.92 0L5.7 9.5a.65.65 0 1 1 .92-.92l1.32 1.32 3.44-3.52a.65.65 0 0 1 .92.92z"/></svg>`,
      val: `${mv.tests_passed}/${mv.tests_executed}`,
      label: `Tests passed (${mv.test_pass_rate_pct}%)`,
    },
  ];
  document.getElementById("sentinelHeroKpis").innerHTML = heroItems.map(k => `
    <div class="hero-kpi">
      <div class="hero-kpi-top">${k.icon}<span>${k.val}</span></div>
      <div class="hero-kpi-label">${k.label}</div>
    </div>
  `).join("");

  // Counts for Benchmark Status
  const counts = { good: 0, warn: 0, risk: 0, info: 0, na: 0 };
  data.metrics.forEach(m => { counts[m.status] = (counts[m.status] || 0) + 1; });

  // Segmented bar 1: Benchmark Status
  renderSegBar("statusSegBar", "statusSegLegend", [
    { label: "At Risk", value: counts.risk, color: "#C42B1C" },
    { label: "Warning", value: counts.warn, color: "#F7941D" },
    { label: "Good", value: counts.good, color: "#7FBA00" },
    { label: "Informational", value: counts.info, color: "#0078D4" },
    { label: "N/A", value: counts.na, color: "#C8C6C4" },
  ]);

  // Segmented bar 2: Type Breakdown
  renderSegBar("typesSegBar", "typesSegLegend", [
    { label: "Classes", value: tb.class, color: "#0078D4" },
    { label: "Records", value: tb.record, color: "#00B7C3" },
    { label: "Interfaces", value: tb.interface, color: "#004E8C" },
    { label: "Enums", value: tb.enum, color: "#C8C6C4" },
  ]);

  // Turnaround / Quality Mini KPIs
  document.getElementById("turnaroundRow").innerHTML = `
    <div>
      <div class="turn-label">Median MTTR (bugs)</div>
      <div class="turn-val-line">
        <span class="turn-val">${fmt(gh.quality.mttr_median_days)}d</span>
        <span class="trend-pill trend-good">Fast fix</span>
      </div>
    </div>
    <div>
      <div class="turn-label">Code duplication</div>
      <div class="turn-val-line">
        <span class="turn-val">${fmt(j2.duplication.duplication_pct)}%</span>
        <span class="trend-pill ${j2.duplication.duplication_pct <= 3 ? "trend-good" : "trend-warn"}">${j2.duplication.duplication_pct <= 3 ? "Within gate" : "Above 3%"}</span>
      </div>
    </div>
  `;

  // Row 1 Right Card: Cost & Effort
  document.getElementById("costHeroKpis").innerHTML = `
    <div>
      <div class="side-kpi-label">Full rebuild cost</div>
      <div class="side-kpi-num">$${fmt(co.estimated_full_rebuild_cost_usd)}</div>
      <div class="side-kpi-sub">${fmt(co.effort_estimate_pm)} PM (${fmt(co.estimated_schedule_months)} mo)</div>
    </div>
    <div>
      <div class="side-kpi-label">Function Points</div>
      <div class="side-kpi-num">${fmt(fp.afp)}</div>
      <div class="side-kpi-sub">UFP ${fp.ufp} | TCF ${fp.tcf}</div>
    </div>
    <div>
      <div class="side-kpi-label">Delta effort (v6.0.0)</div>
      <div class="side-kpi-num">${fmt(dv2.effort_pm)} PM</div>
      <div class="side-kpi-sub">${fmt(dv2.added_loc)} net LOC added</div>
    </div>
    <div>
      <div class="side-kpi-label">Planned value (EV)</div>
      <div class="side-kpi-num">$${fmt(dv2.planned_cost_ev_usd)}</div>
      <div class="side-kpi-sub">@ $${fmt(co.monthly_rate_usd)}/PM rate</div>
    </div>
  `;

  const acTitleEl = document.getElementById("acSegTitle");
  if (acTitleEl) acTitleEl.textContent = `AC sensitivity scenarios (USD)`;
  renderSegBar("acSegBar", "acSegLegend", [
    { label: "Commit-day", value: dv2.actual_cost_est_ac_usd || 0, display: `$${fmt(dv2.actual_cost_est_ac_usd)}`, color: "#00B7C3" },
    { label: "50% FTE", value: dv2.half_fte_cost_usd || 0, display: `$${fmt(dv2.half_fte_cost_usd)}`, color: "#0078D4" },
    { label: "100% ceiling", value: dv2.fte_ceiling_cost_usd || 0, display: `$${fmt(dv2.fte_ceiling_cost_usd)}`, color: "#002050" },
  ]);

  document.getElementById("costCallout").innerHTML = `
    <span style="flex-shrink:0;margin-top:1px;" aria-hidden="true">
      <svg viewBox="0 0 20 20" width="20" height="20" fill="#0078D4">
        <path d="M10 2a6 6 0 0 0-3.5 10.87c.4.3.67.74.75 1.24l.14.89h5.22l.14-.89c.08-.5.35-.94.75-1.24A6 6 0 0 0 10 2zm-2 14.5a.5.5 0 0 0 .5.5h3a.5.5 0 0 0 .5-.5V16H8v.5z"/>
      </svg>
    </span>
    <div>
      <div class="insight-callout-title">Midpoint CPI is ${fmt(dv2.half_fte_cpi)} (+$${fmt(dv2.half_fte_cv_usd)})</div>
      <div class="insight-callout-body">At 50% sustained allocation, actual cost ($${fmt(dv2.half_fte_cost_usd)}) closely tracks earned value ($${fmt(dv2.planned_cost_ev_usd)}).</div>
    </div>
  `;

  // Row 2 Wide Card: Coverage Bar Chart + Connector KPIs + Band Bar
  const pms = mv.per_module || [];
  const covMods = pms
    .filter(m => m.line_coverage_pct != null)
    .slice()
    .sort((a, b) => b.line_coverage_pct - a.line_coverage_pct)
    .slice(0, 10);

  destroyChart("overviewCovChart");
  charts.overviewCovChart = new Chart(document.getElementById("overviewCovChart"), {
    type: "bar",
    data: {
      labels: covMods.map(m => m.module
        .replace(/^pdfsam-tools\//, "")
        .replace(/^pdfsam-/, "")
        .replace("ui-components", "ui-comp")
        .replace("persistence", "persist.")
        .replace("split-by-bookmarks", "bookmarks")),
      datasets: [
        { label: "Line %", data: covMods.map(m => m.line_coverage_pct), backgroundColor: "#0078D4", borderRadius: 2, barPercentage: 0.72, categoryPercentage: 0.62 },
        { label: "Branch %", data: covMods.map(m => m.branch_coverage_pct ?? 0), backgroundColor: "#002050", borderRadius: 2, barPercentage: 0.72, categoryPercentage: 0.62 },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { grid: { display: false }, ticks: { color: "#605E5C", font: { size: 10.5 }, maxRotation: 30, minRotation: 0 } },
        y: { beginAtZero: true, max: 100, grid: { color: "#EDEBE9" }, ticks: { color: "#605E5C", callback: v => `${v}%` } },
      },
      plugins: { legend: { position: "bottom", align: "start", labels: { boxWidth: 8, boxHeight: 10, padding: 14, color: "#605E5C", font: { size: 11 } } } },
    },
  });

  document.getElementById("covConnectorKpis").innerHTML = `
    <div>
      <div class="conn-kpi-label">Line coverage</div>
      <div class="conn-kpi-val">
        <svg viewBox="0 0 18 18" width="17" height="17" fill="#0078D4" aria-hidden="true"><rect x="2" y="2" width="6" height="6" rx="1"/><rect x="10" y="2" width="6" height="6" rx="1"/><rect x="2" y="10" width="6" height="6" rx="1"/><rect x="10" y="10" width="6" height="6" rx="1" fill-opacity="0.35"/></svg>
        <span>${mv.line_coverage_pct}%</span>
      </div>
    </div>
    <div>
      <div class="conn-kpi-label">Branch coverage</div>
      <div class="conn-kpi-val">
        <svg viewBox="0 0 18 18" width="17" height="17" fill="#002050" aria-hidden="true"><path d="M5 3v7a2 2 0 0 0 2 2h6M11 10l2 2-2 2M5 3l-2 2m2-2l2 2" fill="none" stroke="#002050" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>
        <span>${mv.branch_coverage_pct}%</span>
      </div>
    </div>
  `;

  const b80 = pms.filter(m => m.line_coverage_pct >= 80).length;
  const b60 = pms.filter(m => m.line_coverage_pct >= 60 && m.line_coverage_pct < 80).length;
  const b40 = pms.filter(m => m.line_coverage_pct >= 40 && m.line_coverage_pct < 60).length;
  const bLow = pms.filter(m => m.line_coverage_pct < 40).length;
  renderSegBar("covBandBar", "covBandLegend", [
    { label: ">= 80%", value: b80, color: "#7FBA00" },
    { label: "60-79%", value: b60, color: "#0078D4" },
    { label: "40-59%", value: b40, color: "#F7941D" },
    { label: "< 40%", value: bLow, color: "#C42B1C" },
  ]);

  // Row 2 Right Card: Sentinel Analytics Donut
  document.getElementById("donutTotal").textContent = String(data.metrics.length);
  destroyChart("healthChart");
  charts.healthChart = new Chart(document.getElementById("healthChart"), {
    type: "doughnut",
    data: {
      labels: ["At Risk", "Warning", "Good", "Informational", "Not Available"],
      datasets: [{
        data: [counts.risk, counts.warn, counts.good, counts.info, counts.na],
        backgroundColor: ["#C42B1C", "#F7941D", "#7FBA00", "#0078D4", "#C8C6C4"],
        borderWidth: 2,
        borderColor: "#FFFFFF",
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: true,
      cutout: "74%",
      plugins: { legend: { display: false } },
    },
  });
  document.getElementById("healthLegend").innerHTML = [
    ["risk", "At Risk", "#C42B1C"],
    ["warn", "Warning", "#F7941D"],
    ["good", "Good", "#7FBA00"],
    ["info", "Informational", "#0078D4"],
    ["na", "Not Available", "#C8C6C4"],
  ].map(([k, lbl, col]) => `
    <div class="v-leg-item">
      <span class="v-leg-bar" style="background:${col};"></span>
      <div>
        <div class="v-leg-num">${counts[k]}</div>
        <div class="v-leg-lbl">${lbl}</div>
      </div>
    </div>
  `).join("");

  // Project Details & Highlights
  const details = [
    ["Repository", data.project.github_slug],
    ["Baseline Release", `${v1} (${data.project.versions.v1_date || "N/A"})`],
    ["Target Release", `${v2} (${data.project.versions.v2_date || "N/A"})`],
    ["History Span", `${(git.history_span_months / 12).toFixed(1)} years (${git.v2_commit_count.toLocaleString()} commits)`],
    ["Closed Bug Reports (<= v6.0.0)", `${gh.issues.closed_bugs} closed (median MTTR: ${fmt(gh.quality.mttr_median_days)}d)`],
    ["MI / App-Only SLOC", `${fmt(j2.complexity.maintainability_index_avg)} / 100 | ${fmt(c2.app_only_main_sloc || c2.main_sloc)} LOC`],
  ];
  document.getElementById("essentialsGrid").innerHTML = details
    .map(([k, v]) => `<div class="detail-item"><dt>${k}</dt><dd>${v}</dd></div>`)
    .join("");

  const highlights = [
    `<strong>Code changes:</strong> ${git.delta.commits} commits, ${git.delta.files_changed} files touched, ${fmt(dv2.added_loc)} net Java lines added.`,
    `<strong>Bugs &amp; PRs:</strong> ${gh.issues.closed_bugs} closed bugs up to ${v2}; ${gh.review_efficiency.merged_prs_v2_window_n} PR merged in v6.0.0 window (${gh.review_efficiency.merged_prs_sampled} cumulative, ${gh.review_efficiency.pr_non_bot_n} non-bot).`,
    `<strong>Traceability:</strong> ${fmt(git.delta.delta_traceability_pct)}% (${git.delta.traced_all}/${git.delta.commits}) in v5.4.5..v6.0.0 vs ${fmt(git.delta_v1.delta_traceability_pct)}% (${git.delta_v1.traced_all}/${git.delta_v1.commits}) in v5.4.0..v5.4.5.`,
    `<strong>Tests &amp; coverage:</strong> ${mv.tests_passed}/${mv.tests_executed} passed (100%); ${mv.line_coverage_pct}% line and ${mv.branch_coverage_pct}% branch (not directly comparable to headless ${v1}).`,
  ];
  document.getElementById("highlightsBox").innerHTML = `<ul>${highlights.map(h => `<li>${h}</li>`).join("")}</ul>`;

  // COCOMO Table
  const mc = co.mode_comparison || {};
  const modelRows = [
    ["Organic Mode (Selected: small team, < 50 KSLOC)", mc.organic],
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

  // Halstead Table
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

  // Module Test Table with Sentinel inline coverage micro-bars
  document.querySelector("#moduleTestTable tbody").innerHTML = pms.map(m => {
    const failCnt = (m.tests_failures || 0) + (m.tests_errors || 0);
    const cls = failCnt > 0 ? "badge-risk" : "badge-good";
    const lcov = m.line_coverage_pct;
    const barColor = lcov >= 80 ? "#7FBA00" : (lcov >= 60 ? "#0078D4" : (lcov >= 40 ? "#F7941D" : "#C42B1C"));
    return `
      <tr>
        <td><strong>${m.module}</strong></td>
        <td class="num">${m.suites}</td>
        <td class="num">${m.tests_passed}/${m.tests_executed}</td>
        <td class="num">${m.tests_skipped}</td>
        <td class="num">${m.tests_failures} / ${m.tests_errors}</td>
        <td class="num"><span class="badge ${cls}">${m.pass_rate_pct != null ? m.pass_rate_pct.toFixed(1) + "%" : "N/A"}</span></td>
        <td>${lcov != null ? `<div class="cov-cell"><div class="cov-track"><div class="cov-fill" style="width:${Math.min(100, lcov)}%;background:${barColor};"></div></div><span class="cov-text">${lcov.toFixed(2)}% (${m.jacoco_line_covered}/${m.jacoco_line_total})</span></div>` : "N/A"}</td>
        <td class="num">${m.branch_coverage_pct != null ? `${m.branch_coverage_pct.toFixed(2)}%` : "n/a"}</td>
      </tr>`;
  }).join("");

  // CK OO Metrics Bar Chart (Sentinel Cyan + Deep Navy)
  const ck1 = data.details.java.v1.ck_metrics;
  const ck2 = j2.ck_metrics;
  destroyChart("overviewCkChart");
  charts.overviewCkChart = new Chart(document.getElementById("overviewCkChart"), {
    type: "bar",
    data: {
      labels: ["WMC", "DIT max", "NOC", "CBO", "RFC", "LCOM* x10"],
      datasets: [
        { label: v1, data: [ck1.wmc_avg, ck1.dit_max, ck1.noc_avg, ck1.cbo_avg, ck1.rfc_avg, +(ck1.lcom_avg * 10).toFixed(2)], backgroundColor: "#00B7C3", borderRadius: 2, barPercentage: 0.7, categoryPercentage: 0.56 },
        { label: v2, data: [ck2.wmc_avg, ck2.dit_max, ck2.noc_avg, ck2.cbo_avg, ck2.rfc_avg, +(ck2.lcom_avg * 10).toFixed(2)], backgroundColor: "#004E8C", borderRadius: 2, barPercentage: 0.7, categoryPercentage: 0.56 },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { grid: { display: false }, ticks: { color: "#605E5C", font: { size: 11 } } },
        y: { beginAtZero: true, grid: { color: "#EDEBE9" }, ticks: { color: "#605E5C" } },
      },
      plugins: { legend: { position: "bottom", align: "start", labels: { boxWidth: 8, boxHeight: 10, padding: 14, color: "#605E5C", font: { size: 11 } } } },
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
        <td class="num">${fmtDelta(m.delta, m.unit, m.id)}</td>
        <td>${m.benchmark}</td>
        <td><span class="badge badge-${m.status}">${statusLabel(m.status)}</span></td>
        <td><button type="button" class="expand-btn" data-mid="${m.id}">${isOpen ? "Hide" : "Interpret"}</button></td>
      </tr>
      ${isOpen ? `
      <tr class="metric-detail-row">
        <td colspan="9">
          <div class="interp-grid">
            <div class="interp-box">
              <div class="interp-label">Why It Matters</div>
              <p>${interp.why || "Core assignment quality attribute."}</p>
            </div>
            <div class="interp-box">
              <div class="interp-label">How It Was Measured</div>
              <p>${interp.how || m.tool}</p>
            </div>
            <div class="interp-box">
              <div class="interp-label">What It Means (${data.project.versions.v2})</div>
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
            <div class="gqm-q-title">${q.id}: ${q.text}</div>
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
      datasets: [{ label: "Lines Changed", data: churn.map(m => m.churn), backgroundColor: churn.map(m => m.module === "pdfsam-i18n" ? "#C8C6C4" : "#00B7C3"), borderRadius: 2 }],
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
      datasets: [{ label: "Source Lines of Code", data: mods.map(m => m.sloc), backgroundColor: "#0078D4", borderRadius: 2 }],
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
    .map(([acr, info]) => `<div class="glossary-item"><strong>${acr}</strong>: ${info.full}<span>${info.desc}</span></div>`)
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

const bcHome = document.getElementById("bcHome");
if (bcHome) bcHome.addEventListener("click", (e) => { e.preventDefault(); switchTab("overview"); });
const linkAllMetrics = document.getElementById("linkAllMetrics");
if (linkAllMetrics) linkAllMetrics.addEventListener("click", () => switchTab("metrics"));
const linkGqm = document.getElementById("linkGqm");
if (linkGqm) linkGqm.addEventListener("click", () => switchTab("gqm"));
const linkModuleTable = document.getElementById("linkModuleTable");
if (linkModuleTable) linkModuleTable.addEventListener("click", () => {
  const sec = document.getElementById("moduleTableSection");
  if (sec) sec.scrollIntoView({ behavior: "smooth", block: "start" });
});
const sidebarSearch = document.getElementById("sidebarSearch");
if (sidebarSearch) sidebarSearch.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    const q = e.currentTarget.value.trim();
    document.getElementById("searchInput").value = q;
    switchTab("metrics");
    if (DATA) renderMetricsTable(DATA);
  }
});

document.getElementById("sidebarToggle").addEventListener("click", (e) => {
  const collapsed = document.getElementById("sidebar").classList.toggle("collapsed");
  e.currentTarget.setAttribute("aria-expanded", collapsed ? "false" : "true");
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
