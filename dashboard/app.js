let DATA = null;
const charts = {};

const TAB_LABELS = {
  overview: "Overview",
  metrics: "All 27 Metrics",
  gqm: "Goal–Question–Metric",
  hotspots: "Charts & Hotspots",
};

const UNIT_LABELS = {
  "SLOC": "source lines",
  "CC/method": "branches per method",
  "bits": "Halstead bits",
  "0–100": "score (0–100)",
  "FP": "function points",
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

function fmt(val) {
  if (val === null || val === undefined) return "Not available";
  if (typeof val === "number") {
    return Number.isInteger(val) ? val.toLocaleString() : val.toLocaleString(undefined, { maximumFractionDigits: 2 });
  }
  return String(val);
}

function fmtMetricValue(val, unit = "") {
  if (val === null || val === undefined) return "—";
  if (typeof val === "number" && unit === "USD") {
    const absStr = Math.abs(val).toLocaleString(undefined, { maximumFractionDigits: 0 });
    return val < 0 ? `-$${absStr}` : `+$${absStr}`;
  }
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
  if (charts[id]) {
    charts[id].destroy();
    delete charts[id];
  }
}

function setChartDefaults() {
  if (window.Chart) {
    Chart.defaults.font.family = 'ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif';
    Chart.defaults.font.size = 12;
    Chart.defaults.color = "#52504A";
  }
}

function switchTab(tabName) {
  document.querySelectorAll(".nav-item").forEach(btn => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", active ? "true" : "false");
  });
  document.querySelectorAll(".tab-panel").forEach(panel => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
  document.getElementById("breadcrumbActive").textContent = TAB_LABELS[tabName] || "Overview";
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
  const co = data.details.cocomo;

  const mv1 = data.details.maven_v1 || {};
  const dv2 = co.delta_v2 || {};

  const kpis = [
    { label: `Source Lines of Code (${v2})`, val: fmt(c2.main_sloc), sub: `${v1}: ${fmt(c1.main_sloc)}` },
    { label: "Java Classes & Types", val: fmt(j2.total_type_declarations), sub: `${j2.files_analyzed} source files` },
    { label: "Test Line Coverage", val: mv.line_coverage_pct !== null ? `${mv.line_coverage_pct}%` : "N/A", sub: mv1.line_coverage_pct != null ? `${v1}: ${mv1.line_coverage_pct}% · Branch: ${mv.branch_coverage_pct}%` : (mv.branch_coverage_pct !== null ? `Branch: ${mv.branch_coverage_pct}%` : "") },
    { label: "Test Pass Rate", val: mv.test_pass_rate_pct !== null ? `${mv.test_pass_rate_pct}%` : "N/A", sub: `${mv.tests_passed}/${mv.tests_executed} passed` },
    { label: "Full Rebuild Cost (COCOMO I)", val: `$${fmt(co.estimated_full_rebuild_cost_usd)}`, sub: `${fmt(co.effort_estimate_pm)} person-months` },
    { label: "Cost Variance (Earned Value)", val: dv2.cost_variance_usd != null ? `${dv2.cost_variance_usd >= 0 ? "+" : "-"}$${fmt(Math.abs(dv2.cost_variance_usd))}` : "N/A", sub: dv2.cpi != null ? `Cost Performance Index: ${dv2.cpi}` : "" },
  ];
  document.getElementById("kpiGrid").innerHTML = kpis
    .map(k => `<div class="kpi"><div class="kpi-label">${k.label}</div><div class="kpi-val">${k.val}</div>${k.sub ? `<div class="kpi-sub">${k.sub}</div>` : ""}</div>`)
    .join("");

  const details = [
    ["Repository", data.project.github_slug],
    ["Baseline Release", `${v1} (${data.project.versions.v1_date || "—"})`],
    ["Target Release", `${v2} (${data.project.versions.v2_date || "—"})`],
    ["History Span", `${(git.history_span_months / 12).toFixed(1)} years (${git.v2_commit_count.toLocaleString()} commits)`],
    ["Closed Bug Reports", `${gh.issues.closed_bugs} (median repair: ${fmt(gh.quality.mttr_median_days)} days)`],
    ["Maintainability / Duplication", `${fmt(j2.complexity.maintainability_index_avg)} / 100 · ${fmt(j2.duplication.duplication_pct)}% dup`],
  ];
  document.getElementById("essentialsGrid").innerHTML = details
    .map(([k, v]) => `<div class="detail-item"><dt>${k}</dt><dd>${v}</dd></div>`)
    .join("");

  // Health Donut
  const counts = { good: 0, warn: 0, risk: 0, info: 0, na: 0 };
  data.metrics.forEach(m => { counts[m.status] = (counts[m.status] || 0) + 1; });
  destroyChart("healthChart");
  charts.healthChart = new Chart(document.getElementById("healthChart"), {
    type: "doughnut",
    data: {
      labels: ["Good", "Warning", "At Risk", "Informational", "Not Available"],
      datasets: [{
        data: [counts.good, counts.warn, counts.risk, counts.info, counts.na],
        backgroundColor: ["#1B5E36", "#C68400", "#99221F", "#1F6FEB", "#8C8A84"],
        borderWidth: 2,
        borderColor: "#FFFFFF",
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "62%",
      plugins: { legend: { display: false } },
    },
  });
  document.getElementById("healthLegend").innerHTML = [
    ["good", "Good"], ["warn", "Warning"], ["risk", "At Risk"], ["info", "Informational"], ["na", "Not Available"],
  ].filter(([k]) => k !== "na" || counts.na > 0)
   .map(([k, lbl]) => `<span class="badge badge-${k}">${lbl}: ${counts[k]}</span>`).join("");

  // Highlights
  const highlights = [
    `<strong>Code changes:</strong> ${git.delta.commits} commits across ${git.delta.files_changed} files (${fmt(git.delta.java_main_churn)} production Java lines changed; ${fmt(dv2.added_loc)} net added lines).`,
    `<strong>Defects &amp; enhancements:</strong> ${gh.issues.closed_bugs} closed bugs (${gh.quality.dre_proxy_pct}% Defect Removal Efficiency) and ${gh.issues.closed_enhancements}/${gh.issues.closed_enhancements + gh.issues.open_enhancements} enhancements closed.`,
    `<strong>Commit traceability:</strong> ${fmt(git.traceability.recent_200_traceability_pct)}% of the latest 200 commits reference an issue ID.`,
    `<strong>Automated tests:</strong> ${mv.tests_passed}/${mv.tests_executed} passed across ${mv.surefire_suites} suites; JaCoCo line coverage measured across ${mv.jacoco_reports_found} modules.`,
  ];
  document.getElementById("highlightsBox").innerHTML = `<ul>${highlights.map(h => `<li>${h}</li>`).join("")}</ul>`;

  // Basic COCOMO I Mode Comparison & Release Delta Earned Value
  const mc = co.mode_comparison || {};
  const modelRows = [
    ["Organic Mode (Selected — small, familiar team, < 50 KSLOC)", mc.organic],
    ["Semi-Detached Mode (Comparison)", mc.semi_detached],
    ["Embedded Mode (Comparison)", mc.embedded],
  ].filter(([, r]) => r);
  document.querySelector("#cocomoModelTable tbody").innerHTML = modelRows.map(([name, r], idx) => `
    <tr>
      <td>${idx === 0 ? `<strong>${name}</strong>` : name}</td>
      <td>${idx === 0 ? `<strong>${fmt(r.pm)}</strong>` : fmt(r.pm)}</td>
      <td>${fmt(r.tdev_months)}</td>
      <td>${fmt(r.avg_team_size)}</td>
      <td>${idx === 0 ? `<strong>$${fmt(r.cost_usd)}</strong>` : `$${fmt(r.cost_usd)}`}</td>
    </tr>
  `).join("");

  const deltaItems = [
    ["Net Added Java Size", `${fmt(dv2.added_loc)} lines (${fmt(dv2.delta_ksloc)} thousand lines)`],
    ["Planned Release Effort", `${fmt(dv2.effort_pm)} person-months (${fmt(dv2.planned_schedule_days)} days est.)`],
    ["Observed Active Effort (Proxy)", `${fmt(dv2.actual_effort_pm_proxy)} person-months (${dv2.active_human_days} active dev days)`],
    ["Benchmark Labor Rate", `$${fmt(co.monthly_rate_usd)} / person-month (Italy loaded rate)`],
    ["Planned Value (Earned Value)", `$${fmt(dv2.planned_cost_ev_usd)}`],
    ["Estimated Actual Cost", `$${fmt(dv2.actual_cost_est_ac_usd)}`],
  ];
  document.getElementById("cocomoDeltaGrid").innerHTML = deltaItems
    .map(([k, v]) => `<div class="detail-item"><dt>${k}</dt><dd>${v}</dd></div>`)
    .join("");

  // CK Chart
  const ck1 = data.details.java.v1.ck_metrics;
  const ck2 = j2.ck_metrics;
  destroyChart("overviewCkChart");
  charts.overviewCkChart = new Chart(document.getElementById("overviewCkChart"), {
    type: "bar",
    data: {
      labels: [
        "Weighted Methods (WMC)",
        "Inheritance Depth (DIT max)",
        "Children (NOC)",
        "Coupling (CBO)",
        "Response (RFC)",
        "Lack of Cohesion (LCOM* ×10)",
      ],
      datasets: [
        { label: v1, data: [ck1.wmc_avg, ck1.dit_max, ck1.noc_avg, ck1.cbo_avg, ck1.rfc_avg, +(ck1.lcom_avg * 10).toFixed(2)], backgroundColor: "#CFCFC9" },
        { label: v2, data: [ck2.wmc_avg, ck2.dit_max, ck2.noc_avg, ck2.cbo_avg, ck2.rfc_avg, +(ck2.lcom_avg * 10).toFixed(2)], backgroundColor: "#1F6FEB" },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { grid: { display: false }, ticks: { color: "#52504A" } },
        y: { beginAtZero: true, grid: { color: "#E9E9E7" }, ticks: { color: "#52504A" } },
      },
      plugins: { legend: { labels: { color: "#2F2E2B" } } },
    },
  });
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
    if (q && !`${m.id} ${m.category} ${m.name} ${m.tool} ${m.note} ${m.goal} ${m.question}`.toLowerCase().includes(q)) return false;
    return true;
  });

  document.getElementById("metricsCountLabel").textContent = `${filtered.length} of ${data.metrics.length}`;

  document.querySelector("#metricsTable tbody").innerHTML = filtered.map(m => `
    <tr>
      <td><strong>${m.id}</strong></td>
      <td>${m.category}</td>
      <td>
        <strong>${m.name}</strong>
        <div class="unit-sub">${UNIT_LABELS[m.unit] || m.unit}</div>
      </td>
      <td><code>${m.goal} / ${m.question}</code></td>
      <td>${fmtMetricValue(m.v1, m.unit)}</td>
      <td><strong>${fmtMetricValue(m.v2, m.unit)}</strong></td>
      <td>${fmtDelta(m.delta, m.unit)}</td>
      <td>${m.tool}</td>
      <td>${m.benchmark}</td>
      <td><span class="badge badge-${m.status}">${statusLabel(m.status)}</span></td>
      <td class="note-col">${m.note || ""}</td>
    </tr>
  `).join("");
}

function renderGQM(data) {
  document.getElementById("gqmContainer").innerHTML = data.gqm_goals.map(g => `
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
                <li class="gqm-m-item">
                  <span><strong>${m.id}</strong> ${m.name}</span>
                </li>
              `).join("")}
            </ul>
          </div>`;
      }).join("")}
    </div>
  `).join("");
}

function renderHotspots(data) {
  const j2 = data.details.java.v2;
  const mods = j2.modules.slice(0, 10);
  destroyChart("moduleSlocChart");
  charts.moduleSlocChart = new Chart(document.getElementById("moduleSlocChart"), {
    type: "bar",
    data: {
      labels: mods.map(m => m.module),
      datasets: [{ label: "Source Lines of Code", data: mods.map(m => m.sloc), backgroundColor: "#1F6FEB" }],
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

  const churn = data.details.git.delta.top_churn_modules.slice(0, 10);
  destroyChart("moduleChurnChart");
  charts.moduleChurnChart = new Chart(document.getElementById("moduleChurnChart"), {
    type: "bar",
    data: {
      labels: churn.map(m => m.module),
      datasets: [{ label: "Lines Changed", data: churn.map(m => m.churn), backgroundColor: "#63615B" }],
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

  document.querySelector("#hotspotComplexTable tbody").innerHTML = j2.hotspots.top_complex.map(c => `
    <tr>
      <td><strong>${c.name}</strong></td><td>${c.module}</td><td>${c.sloc}</td><td>${c.methods}</td>
      <td><strong>${c.wmc}</strong></td><td>${c.cc_max_method}</td><td>${c.cbo}</td><td>${c.rfc}</td><td>${c.lcom}</td><td>${c.mi}</td>
    </tr>
  `).join("");

  document.querySelector("#hotspotCoupledTable tbody").innerHTML = j2.hotspots.top_coupled.map(c => `
    <tr>
      <td><strong>${c.name}</strong></td><td>${c.module}</td><td>${c.sloc}</td>
      <td><strong>${c.cbo}</strong></td><td>${c.rfc}</td><td>${c.wmc}</td><td>${c.dit}</td><td>${c.noc}</td><td>${c.mi}</td>
    </tr>
  `).join("");
}

function renderAll(data) {
  DATA = data;
  setChartDefaults();
  document.getElementById("emptyState").classList.add("hidden");
  renderOverview(data);
  renderMetricsTable(data);
  renderGQM(data);
  renderHotspots(data);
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

["searchInput", "categoryFilter", "statusFilter"].forEach(id => {
  document.getElementById(id).addEventListener("input", () => DATA && renderMetricsTable(DATA));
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