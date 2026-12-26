let DATA = null;
const charts = {};
const expandedMetrics = new Set();

const TAB_LABELS = {
  overview: "Overview",
  metrics: "All 27 Metrics",
  gqm: "Goal–Question–Metric",
  hotspots: "Charts & Hotspots",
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
  if (typeof val === "number" && unit === "0–1 norm") {
    return val.toFixed(3);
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

// Inline bar value label plugin for crisp readability (even on tiny bars like NOC=0.19)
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
  document.querySelectorAll(".nav-item").forEach(btn => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", active ? "true" : "false");
  });
  document.querySelectorAll(".tab-panel").forEach(panel => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
  document.getElementById("breadcrumbActive").textContent = TAB_LABELS[tabName] || "Overview";
  // Reset scroll position on tab switch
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
    ["Closed Bug Reports (≤ v6.0.0)", `${gh.issues.closed_bugs} closed (median repair: ${fmt(gh.quality.mttr_median_days)}d)`],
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
  ].map(([k, lbl]) => `<span class="badge badge-${k}">${lbl}: ${counts[k]}</span>`).join("");

  // Highlights
  const highlights = [
    `<strong>Code changes:</strong> ${git.delta.commits} commits across ${git.delta.files_changed} files (${fmt(git.delta.java_main_churn)} production Java lines changed; ${fmt(dv2.added_loc)} net added).`,
    `<strong>Defects &amp; PRs (strict cutoff ≤ ${v2}):</strong> ${gh.issues.closed_bugs} closed bugs (post-release bug #845 excluded); ${gh.review_efficiency.merged_prs_sampled} merged PRs (${gh.review_efficiency.pr_human_code_n} human code, ${gh.review_efficiency.pr_bot_n} bot).`,
    `<strong>Commit traceability:</strong> ${fmt(git.traceability.recent_200_traceability_pct)}% of the latest 200 commits reference an issue ID.`,
    `<strong>Automated tests (native display CI):</strong> ${mv.tests_passed}/${mv.tests_executed} passed (100%) across ${mv.surefire_suites} suites; ${mv.line_coverage_pct}% line / ${mv.branch_coverage_pct}% branch coverage.`,
  ];
  document.getElementById("highlightsBox").innerHTML = `<ul>${highlights.map(h => `<li>${h}</li>`).join("")}</ul>`;

  // Basic COCOMO I Mode Comparison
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

  // AC Sensitivity table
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

  // Whole-program Halstead table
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

  // Per-module Surefire & JaCoCo table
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

  // CK Chart with inline value labels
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

  const tbody = document.querySelector("#metricsTable tbody");
  tbody.innerHTML = filtered.map(m => {
    const isOpen = expandedMetrics.has(m.id);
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
        <td><button type="button" class="expand-btn" data-mid="${m.id}">${isOpen ? "Hide" : "Info"}</button></td>
      </tr>
      ${isOpen ? `
      <tr class="metric-detail-row">
        <td colspan="9">
          <div>${m.note || "No additional notes."}</div>
          <div class="detail-meta">
            <span><strong>Tool:</strong> ${m.tool}</span>
            <span><strong>Category:</strong> ${m.category}</span>
            <span><strong>Unit:</strong> ${m.unit}</span>
          </div>
        </td>
      </tr>` : ""}`;
  }).join("");

  tbody.querySelectorAll("tr.metric-row").forEach(tr => {
    tr.addEventListener("click", (e) => {
      const mid = tr.dataset.mid;
      if (expandedMetrics.has(mid)) expandedMetrics.delete(mid);
      else expandedMetrics.add(mid);
      renderMetricsTable(DATA);
    });
  });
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
                <li class="gqm-m-item" data-jump="${m.id}" title="Click to inspect ${m.id} details">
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
}

function renderChurnChart(data) {
  const includeI18n = document.getElementById("includeI18nToggle").checked;
  let churn = data.details.git.delta.top_churn_modules.slice();
  if (!includeI18n) {
    churn = churn.filter(m => m.module !== "pdfsam-i18n");
  }
  churn = churn.slice(0, 10);
  destroyChart("moduleChurnChart");
  charts.moduleChurnChart = new Chart(document.getElementById("moduleChurnChart"), {
    type: "bar",
    data: {
      labels: churn.map(m => m.module),
      datasets: [{
        label: "Lines Changed",
        data: churn.map(m => m.churn),
        backgroundColor: churn.map(m => m.module === "pdfsam-i18n" ? "#8C8A84" : "#1B5E36"),
        borderRadius: 3,
      }],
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

document.getElementById("includeI18nToggle").addEventListener("change", () => {
  if (DATA) renderChurnChart(DATA);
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
