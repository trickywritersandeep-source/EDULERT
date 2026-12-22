/* EDULERT — Class Management (Class 10: 10-A, 10-B, 10-C, 10-D) & Consolidated Overall Analysis */
const ClassAnalysisUI = (() => {
  let heatmapMode = "subject_topic";
  let weeklySearch = "";

  function sevBadge(sev) {
    if (sev === "HIGH") return `<span class="badge badge-high">High Priority</span>`;
    if (sev === "MEDIUM") return `<span class="badge badge-watch">Moderate</span>`;
    return `<span class="badge badge-ok">On Track</span>`;
  }

  function renderSectionCards(catalog, state, onSectionClick) {
    const activeGrade = state.filters.grade || "all";
    const activeSection = state.filters.section || "all";
    const cards = catalog.section_cards || [];

    return `
      <div class="card mb-18">
        <div class="card-header">
          <div>
            <h3 class="card-title">Class 10 — Sections</h3>
            <p class="card-subtitle">Select a section (<b>10-A, 10-B, 10-C, 10-D</b>) to inspect subject and topic-wise results. Existing database classes are also available below.</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
            ${activeGrade !== "all" || activeSection !== "all"
              ? `<button type="button" class="btn btn-outline btn-sm" onclick="ClassAnalysisUI.selectScope('all','all')">Show All Available Data</button>`
              : ""}
            ${!catalog.has_class_10
              ? `<span class="badge badge-demo">Class 10 not yet in active dataset</span>`
              : `<span class="badge badge-ok">Class 10 Records Loaded</span>`}
          </div>
        </div>
        <div class="section-grid">
          ${cards.map((c) => {
            const isActive = activeSection === c.section;
            return `
              <button type="button" class="section-card ${isActive ? "active" : ""} ${c.available ? "has-data" : "no-data"}"
                onclick="ClassAnalysisUI.selectScope('Class 10','${UI.esc(c.section)}')">
                <div class="section-card-top">
                  <span class="section-name">Class 10 · ${UI.esc(c.section)}</span>
                  <span class="badge ${c.available ? "badge-ok" : "badge-neutral"}">${c.available ? `${c.student_count} students` : "No data"}</span>
                </div>
                <div class="section-card-val">${c.avg_score !== null ? `${c.avg_score}%` : "—"}</div>
                <div class="section-card-meta">${c.available ? `${c.record_count} recorded scores` : "Awaiting Class 10 / section upload"}</div>
              </button>
            `;
          }).join("")}
        </div>

        ${catalog.available_grades?.length ? `
          <div style="margin-top:14px;padding-top:12px;border-top:1px solid var(--border);display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
            <span class="muted" style="font-size:12px;font-weight:700;">Existing DB Classes:</span>
            ${catalog.available_grades.map((g) => `
              <button type="button" class="chip-filter-btn ${activeGrade === g.grade && activeSection === "all" ? "active" : ""}"
                onclick="ClassAnalysisUI.selectScope('${UI.esc(g.grade)}','all')">
                ${UI.esc(g.grade)} <span class="muted">(${g.avg_score}% · ${g.student_count || g.record_count})</span>
              </button>
            `).join("")}
          </div>
        ` : ""}
      </div>
    `;
  }

  function renderEmptyState(message, state, catalog, noDataset = false) {
    const isAdmin = state.user?.role === "admin";
    if (noDataset) {
      return `
        <div class="card empty-state" style="padding:36px 28px;text-align:center;">
          <span class="badge badge-neutral" style="margin-bottom:10px;">Empty Initial State — Real Data Only</span>
          <h3 style="margin-top:6px;">No educational dataset has been uploaded yet.</h3>
          <p style="max-width:520px;margin:8px auto 16px;line-height:1.6;">
            Upload an Excel (<code>.xlsx</code> / <code>.xlsm</code>) or CSV (<code>.csv</code>) file to begin automatic validation and analysis.
            EDULERT never displays fabricated student records or sample statistics.
          </p>
          ${isAdmin
            ? `<button type="button" class="btn btn-primary" onclick="App.navigate('datasets')">Upload Excel or CSV Dataset</button>`
            : `<p class="muted" style="font-size:12.5px;">Please ask an Administrator to upload your school's assessment dataset.</p>`}
        </div>
      `;
    }
    return `
      <div class="card empty-state" style="text-align:left;padding:28px;">
        <div style="display:flex;gap:14px;align-items:flex-start;flex-wrap:wrap;">
          <div style="flex:1;min-width:260px;">
            <span class="badge badge-neutral" style="margin-bottom:8px;">Data Not Available — Zero Fabricated Stats</span>
            <h3 style="margin-top:6px;">No matching assessment records in the active dataset</h3>
            <p style="margin-top:6px;line-height:1.55;">${UI.esc(message)}</p>
            <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:14px;">
              <button type="button" class="btn btn-primary btn-sm" onclick="ClassAnalysisUI.selectScope('all','all')">View All Existing Database Records</button>
              ${isAdmin ? `<button type="button" class="btn btn-outline btn-sm" onclick="App.navigate('datasets')">Upload Class 10 / Section CSV</button>` : ""}
            </div>
          </div>
          ${catalog?.available_grades?.length ? `
            <div style="min-width:220px;background:var(--surface-alt);border:1px solid var(--border);border-radius:10px;padding:12px;">
              <strong style="font-size:12px;text-transform:uppercase;color:var(--text-muted);">Available Right Now</strong>
              <ul style="margin:6px 0 0;padding-left:18px;font-size:12.5px;line-height:1.6;">
                ${catalog.available_grades.map((g) => `<li><b>${UI.esc(g.grade)}</b>: ${g.record_count} records (${g.avg_score}% avg)</li>`).join("")}
              </ul>
            </div>
          ` : ""}
        </div>
      </div>
    `;
  }

  function selectScope(grade, section) {
    App.setFilters({ grade, section, topic: "all" });
  }

  function selectSubject(subject) {
    App.setFilters({ subject, topic: "all" });
  }

  function selectSubjectTopic(subject, topic) {
    const upd = {};
    if (subject) upd.subject = subject;
    if (topic) upd.topic = topic;
    App.setFilters(upd);
  }

  function setHeatmapMode(mode) {
    heatmapMode = mode;
    App.refresh();
  }

  async function renderClassManagement(container, state) {
    UI.loading(container, "Loading Class 10 & section records...");
    const qs = UI.queryString(state.filters);
    const data = await API.get(`/api/classes/overview${qs}`);

    if (data.empty) {
      container.innerHTML = data.no_dataset
        ? renderEmptyState(data.message, state, data.catalog, true)
        : renderSectionCards(data.catalog, state) + renderEmptyState(data.message, state, data.catalog, false);
      return;
    }

    const s = data.summary;
    const activeSubject = state.filters.subject || "all";
    const activeTopic = state.filters.topic || "all";

    container.innerHTML = `
      ${renderSectionCards(data.catalog, state)}

      <div class="grid grid-kpi">
        <div class="kpi-card">
          <div class="kpi-label">Selection Average</div>
          <div class="kpi-value">${s.avg_score}%</div>
          <div class="kpi-meta"><span>Proficiency (≥50%): ${s.proficiency_rate}%</span></div>
        </div>
        <div class="kpi-card indigo">
          <div class="kpi-label">Students Tracked</div>
          <div class="kpi-value">${s.student_count || s.record_count}</div>
          <div class="kpi-meta"><span>${s.record_count.toLocaleString()} assessment records</span></div>
        </div>
        <div class="kpi-card amber">
          <div class="kpi-label">Weakest Topic</div>
          <div class="kpi-value sm">${UI.esc(s.weakest_topic)}</div>
          <div class="kpi-meta"><span>${s.weakest_topic_score}% average score</span></div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-label">Subjects &amp; Topics</div>
          <div class="kpi-value">${s.subject_count} <span style="font-size:15px;">subj</span></div>
          <div class="kpi-meta"><span>${s.topic_count} topics analyzed</span></div>
        </div>
      </div>

      <div class="card mt-18">
        <div class="card-header">
          <div>
            <h3 class="card-title">Select Subject</h3>
            <p class="card-subtitle">Click a subject card to filter topic-wise analysis and student results below.</p>
          </div>
          ${activeSubject !== "all" ? `<button type="button" class="btn btn-outline btn-sm" onclick="ClassAnalysisUI.selectSubject('all')">All Subjects</button>` : ""}
        </div>
        <div class="subject-chip-grid">
          ${data.subjects.map((sub) => `
            <button type="button" class="subject-card-btn ${activeSubject === sub.subject ? "active" : ""}"
              onclick="ClassAnalysisUI.selectSubject('${UI.esc(sub.subject)}')">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                <strong>${UI.esc(sub.subject)}</strong>
                <span style="font-weight:800;color:${sub.avg_score < 50 ? "#dc2626" : (sub.avg_score < 62 ? "#d97706" : "#0d9488")};">${sub.avg_score}%</span>
              </div>
              <div class="muted" style="font-size:11.5px;margin-top:4px;">Weakest: ${UI.esc(sub.weakest_topic)} (${sub.weakest_topic_score}%)</div>
              <div class="muted" style="font-size:11px;">${sub.topic_count} topics · ${sub.record_count} records</div>
            </button>
          `).join("")}
        </div>
      </div>

      <div class="grid grid-main-side mt-18">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Topic-Wise Analysis ${activeSubject !== "all" ? `— ${UI.esc(activeSubject)}` : ""}</h3>
              <p class="card-subtitle">Click any topic row to filter the dashboard to that specific topic.</p>
            </div>
            ${activeTopic !== "all" ? `<button type="button" class="btn btn-outline btn-sm" onclick="ClassAnalysisUI.selectSubjectTopic(null,'all')">Clear Topic</button>` : ""}
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Topic</th>
                  <th>Subject</th>
                  <th class="text-right">Avg %</th>
                  <th class="text-right">Struggling %</th>
                  <th class="text-center">Range</th>
                  <th class="text-center">Priority</th>
                </tr>
              </thead>
              <tbody>
                ${data.topics.map((t) => `
                  <tr class="clickable-row ${activeTopic === t.topic ? "selected-row" : ""}" onclick="ClassAnalysisUI.selectSubjectTopic('${UI.esc(t.subject)}','${UI.esc(t.topic)}')">
                    <td><strong>${UI.esc(t.topic)}</strong></td>
                    <td>${UI.esc(t.subject)}</td>
                    <td class="text-right"><strong>${t.avg_score}%</strong></td>
                    <td class="text-right">${t.struggling_pct}% <span class="muted">(${t.struggling_count})</span></td>
                    <td class="text-center muted" style="font-size:12px;">${t.min_score}–${t.max_score}%</td>
                    <td class="text-center">${sevBadge(t.severity)}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Topic Scores Chart</h3>
              <p class="card-subtitle">Lowest-scoring topics appear first.</p>
            </div>
          </div>
          <div class="chart-box"><canvas id="ch-cls-topics"></canvas></div>
        </div>
      </div>

      ${data.students.length ? `
        <div class="card mt-18">
          <div class="card-header">
            <div>
              <h3 class="card-title">Students in Selection (${data.students.length})</h3>
              <p class="card-subtitle">Click any student row to inspect individual history, topic scores, and remarks.</p>
            </div>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Student ID</th>
                  <th>Class</th>
                  <th>School</th>
                  <th class="text-right">Avg %</th>
                  <th class="text-right">Forecast %</th>
                  <th>Weakest Topic</th>
                  <th class="text-center">Status</th>
                </tr>
              </thead>
              <tbody>
                ${data.students.slice(0, 40).map((st) => `
                  <tr class="clickable-row" onclick="TeacherViews.openEntityDrawer('${UI.esc(st.student_id)}')">
                    <td><strong>${UI.esc(st.student_id)}</strong></td>
                    <td>${UI.esc(st.grade)}</td>
                    <td>${UI.esc(st.school_name)}</td>
                    <td class="text-right"><strong>${st.avg_score}%</strong></td>
                    <td class="text-right">${st.predicted_next}%</td>
                    <td>${UI.esc(st.weakest_topic)} <span class="muted">(${UI.esc(st.weakest_subject)})</span></td>
                    <td class="text-center">${UI.riskBadge(st.risk_level)}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      ` : ""}
    `;

    Charts.renderHorizontalBars(
      "ch-cls-topics",
      data.topics.slice(0, 10).map((t) => t.topic),
      data.topics.slice(0, 10).map((t) => t.avg_score),
      { label: "Avg Score" }
    );
  }

  function renderHeatmapHtml(heatmaps) {
    const mat = heatmaps[heatmapMode] || heatmaps.subject_topic || { rows: [], columns: [] };
    if (!mat.rows?.length || !mat.columns?.length) {
      return `<div class="empty-state"><p>Not enough data for this heatmap view under the current filters.</p></div>`;
    }
    const rowHeader = heatmapMode === "grade_subject" ? "Class / Grade" : (heatmapMode === "student_topic" ? "Student ID" : "Subject");
    return `
      <div class="table-wrap">
        <table class="data-table heatmap-table">
          <thead>
            <tr>
              <th>${rowHeader}</th>
              ${mat.columns.map((c) => `<th class="text-center">${UI.esc(c)}</th>`).join("")}
            </tr>
          </thead>
          <tbody>
            ${mat.rows.map((r) => `
              <tr>
                <td><strong>${UI.esc(r.row)}</strong></td>
                ${r.cells.map((cell) => {
                  const clickFn = heatmapMode === "grade_subject"
                    ? `ClassAnalysisUI.selectScope('${UI.esc(r.row)}','all')`
                    : (heatmapMode === "subject_topic"
                      ? `ClassAnalysisUI.selectSubjectTopic('${UI.esc(r.row)}','${UI.esc(cell.col)}')`
                      : `TeacherViews.openEntityDrawer('${UI.esc(r.row)}')`);
                  const title = cell.value !== null
                    ? `${r.row} · ${cell.col}: ${cell.value}% (${cell.count} records) — click to inspect`
                    : `${r.row} · ${cell.col}: No records`;
                  return `<td class="heatmap-cell interactive-cell ${UI.heatClass(cell.value)}" title="${UI.esc(title)}" ${cell.value !== null ? `onclick="${clickFn}"` : ""}>${cell.value !== null ? `${cell.value}%` : "—"}</td>`;
                }).join("")}
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    `;
  }

  function renderWeeklyRows(weekly, filterText) {
    const q = (filterText || "").toLowerCase().trim();
    const rows = (weekly.reports || []).filter((r) =>
      !q || r.entity_id.toLowerCase().includes(q) || r.grade.toLowerCase().includes(q) || r.school_name.toLowerCase().includes(q)
    );
    if (!weekly.weeks?.length) {
      return `<div class="empty-state"><p>${UI.esc(weekly.note)}</p></div>`;
    }
    if (!rows.length) {
      return `<div class="empty-state"><p>No students match "${UI.esc(filterText)}".</p></div>`;
    }
    return `
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>${weekly.entity_mode === "student" ? "Student ID" : "Class Group"}</th>
              <th>Class</th>
              ${weekly.weeks.map((w) => `<th class="text-center" title="${UI.esc(w.assessment)}">${UI.esc(w.label)}</th>`).join("")}
              <th class="text-right">Avg %</th>
              <th class="text-right">Change</th>
              <th class="text-center">Risk</th>
            </tr>
          </thead>
          <tbody>
            ${rows.slice(0, 50).map((r) => `
              <tr ${weekly.entity_mode === "student" ? `class="clickable-row" onclick="TeacherViews.openEntityDrawer('${UI.esc(r.entity_id)}')"` : ""}>
                <td><strong>${UI.esc(r.entity_id)}</strong></td>
                <td>${UI.esc(r.grade)}</td>
                ${weekly.weeks.map((w) => {
                  const v = r.scores_by_week[w.key];
                  return `<td class="heatmap-cell ${UI.heatClass(v)}" style="font-size:12px;">${v !== null && v !== undefined ? `${v}%` : "—"}</td>`;
                }).join("")}
                <td class="text-right"><strong>${r.avg_score}%</strong></td>
                <td class="text-right">${r.delta !== null ? UI.trendPill(r.delta, "pts") : "—"}</td>
                <td class="text-center">${UI.riskBadge(r.risk_level)}</td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    `;
  }

  async function renderOverallAnalysis(container, state) {
    UI.loading(container, "Building consolidated Overall Analysis...");
    const qs = UI.queryString(state.filters);
    const data = await API.get(`/api/analysis/consolidated${qs}`);

    if (data.empty) {
      container.innerHTML = data.no_dataset
        ? renderEmptyState(data.message, state, data.catalog, true)
        : renderSectionCards(data.catalog, state) + renderEmptyState(data.message, state, data.catalog, false);
      return;
    }

    const k = data.kpis;

    container.innerHTML = `
      ${renderSectionCards(data.catalog, state)}

      <div class="grid grid-kpi-5">
        <div class="kpi-card">
          <div class="kpi-label">Avg Student Performance</div>
          <div class="kpi-value">${k.avg_score}%</div>
          <div class="kpi-meta">${k.trend_delta !== null ? UI.trendPill(k.trend_delta) : `<span>${k.total_records.toLocaleString()} records</span>`}</div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-label">Proficiency Rate</div>
          <div class="kpi-value">${k.proficiency_rate}%</div>
          <div class="kpi-meta"><span>Mastery (≥75%): ${k.mastery_rate}%</span></div>
        </div>
        <div class="kpi-card red">
          <div class="kpi-label">High-Risk Students</div>
          <div class="kpi-value">${k.high_risk_count}</div>
          <div class="kpi-meta"><span>+${k.watchlist_count} watchlist of ${k.total_entities}</span></div>
        </div>
        <div class="kpi-card amber">
          <div class="kpi-label">Weakest Topic</div>
          <div class="kpi-value sm">${UI.esc(k.weakest_topic)}</div>
          <div class="kpi-meta"><span>${UI.esc(k.weakest_subject)} · ${k.weakest_topic_score}%</span></div>
        </div>
        <div class="kpi-card indigo">
          <div class="kpi-label">Data Completeness</div>
          <div class="kpi-value">${k.completeness_pct}%</div>
          <div class="kpi-meta"><span>Core field availability</span></div>
        </div>
      </div>

      <!-- Interactive Performance Heatmap -->
      <div class="card mt-18">
        <div class="card-header">
          <div>
            <h3 class="card-title">Interactive Performance Heatmap</h3>
            <p class="card-subtitle">Hover for exact stats and click any cell to drill down directly into that class, topic, or student.</p>
          </div>
          <div class="tab-pills">
            <button type="button" class="tab-pill ${heatmapMode === "subject_topic" ? "active" : ""}" onclick="ClassAnalysisUI.setHeatmapMode('subject_topic')">Subject × Topic</button>
            <button type="button" class="tab-pill ${heatmapMode === "grade_subject" ? "active" : ""}" onclick="ClassAnalysisUI.setHeatmapMode('grade_subject')">Class × Subject</button>
            ${data.heatmaps.student_topic?.rows?.length
              ? `<button type="button" class="tab-pill ${heatmapMode === "student_topic" ? "active" : ""}" onclick="ClassAnalysisUI.setHeatmapMode('student_topic')">Students × Topics</button>`
              : ""}
          </div>
        </div>
        ${renderHeatmapHtml(data.heatmaps)}
      </div>

      <!-- Weakest Topics & Early-Warning Status -->
      <div class="grid grid-main-side mt-18">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Weakest Topics Identified</h3>
              <p class="card-subtitle">Lowest-scoring topics in your current filter scope. Click to inspect.</p>
            </div>
          </div>
          <div class="alert-list">
            ${data.weak_topics.slice(0, 7).map((t) => `
              <div style="cursor:pointer;" onclick="ClassAnalysisUI.selectSubjectTopic('${UI.esc(t.subject)}','${UI.esc(t.topic)}')">
                <div style="display:flex;justify-content:space-between;align-items:center;font-size:13px;font-weight:600;gap:8px;">
                  <span>${UI.esc(t.topic)} <span class="muted" style="font-weight:400;">(${UI.esc(t.subject)})</span></span>
                  <span>${sevBadge(t.severity)} &nbsp;<b style="color:${t.avg_score < 45 ? "#dc2626" : "#d97706"};">${t.avg_score}%</b></span>
                </div>
                <div class="progress-bar" style="margin-top:5px;">
                  <div class="progress-fill ${t.avg_score < 45 ? "red" : (t.avg_score < 58 ? "amber" : "teal")}" style="width:${Math.min(100, t.avg_score)}%;"></div>
                </div>
                <div class="muted" style="font-size:11.5px;margin-top:2px;">${t.struggling_pct}% below proficiency (${t.struggling_count} of ${t.record_count} scores)</div>
              </div>
            `).join("")}
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Early-Warning Status</h3>
              <p class="card-subtitle">Students grouped by predicted risk level.</p>
            </div>
            <button type="button" class="btn btn-soft btn-sm" onclick="App.navigate('warnings')">All Alerts</button>
          </div>
          <div class="chart-box short"><canvas id="ch-oa-risk"></canvas></div>
          <div style="display:flex;justify-content:space-around;margin-top:8px;font-size:12.5px;color:var(--text-secondary);">
            <span><b style="color:#dc2626">${k.high_risk_count}</b> High Risk</span>
            <span><b style="color:#d97706">${k.watchlist_count}</b> Watchlist</span>
            <span><b style="color:#0d9488">${k.on_track_count}</b> On Track</span>
          </div>
          <div class="alert-list mt-12">
            ${data.early_warnings.profiles.slice(0, 3).map((p) => `
              <div class="alert-card ${p.risk_level === "High Risk" ? "high" : ""}" style="padding:10px 12px;cursor:pointer;" onclick="TeacherViews.openEntityDrawer('${UI.esc(p.entity_id)}')">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                  <strong>${UI.esc(p.label)}</strong>
                  ${UI.riskBadge(p.risk_level)}
                </div>
                <div class="muted" style="font-size:11.5px;margin-top:3px;">${p.current_avg}% → ${p.predicted_next}% · Weakest: ${UI.esc(p.weakest_topic)}</div>
              </div>
            `).join("")}
          </div>
        </div>
      </div>

      <!-- Student-Wise Weekly Performance Reports -->
      <div class="card mt-18">
        <div class="card-header">
          <div>
            <h3 class="card-title">Student-Wise Weekly Performance Reports</h3>
            <p class="card-subtitle">${UI.esc(data.weekly.note)}</p>
          </div>
          <div style="display:flex;gap:8px;align-items:center;">
            <input type="search" id="oa-weekly-search" placeholder="Filter student ID or school..." value="${UI.esc(weeklySearch)}"
              style="padding:6px 10px;border:1px solid var(--border-strong);border-radius:8px;font-size:12.5px;" />
            <span class="badge ${data.weekly.cadence === "weekly" ? "badge-ok" : "badge-neutral"}">
              ${data.weekly.cadence === "weekly" ? "Weekly Cadence" : (data.weekly.cadence === "periodic" ? "Periodic Dates → Weeks" : "No Dates")}
            </span>
          </div>
        </div>
        <div id="oa-weekly-table-wrap">${renderWeeklyRows(data.weekly, weeklySearch)}</div>
      </div>

      <!-- Data Completeness Monitoring & Trend -->
      <div class="grid grid-2 mt-18">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Data Completeness Monitoring</h3>
              <p class="card-subtitle">Live availability of required and optional fields (${data.data_completeness.overall_pct}% core).</p>
            </div>
          </div>
          <div class="completeness-list">
            ${data.data_completeness.fields.map((f) => `
              <div class="comp-row">
                <span>${UI.esc(f.label)}</span>
                <div class="comp-track"><div class="comp-fill ${f.status}" style="width:${f.pct}%"></div></div>
                <span class="text-right" style="font-weight:700;font-size:12px;">${f.pct === 0 ? "Missing" : `${f.pct}%`}</span>
              </div>
            `).join("")}
          </div>
          <p class="muted" style="font-size:11.5px;margin-top:10px;">${UI.esc(data.data_completeness.note)}</p>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Performance Trend Over Recorded Dates</h3>
              <p class="card-subtitle">Average score and proficiency across all assessments in scope.</p>
            </div>
          </div>
          ${data.trend_series.length
            ? `<div class="chart-box short"><canvas id="ch-oa-trend"></canvas></div>`
            : `<div class="empty-state"><p>Assessment dates are not present in this dataset.</p></div>`}
        </div>
      </div>
    `;

    Charts.renderRiskDoughnut("ch-oa-risk", k.high_risk_count, k.watchlist_count, k.on_track_count);
    if (data.trend_series.length) {
      Charts.renderTrendLine("ch-oa-trend", data.trend_series, { showProficiency: true, minY: 20 });
    }
    const searchEl = document.getElementById("oa-weekly-search");
    if (searchEl) {
      searchEl.addEventListener("input", () => {
        weeklySearch = searchEl.value;
        document.getElementById("oa-weekly-table-wrap").innerHTML = renderWeeklyRows(data.weekly, weeklySearch);
      });
    }
  }

  return {
    renderClassManagement,
    renderOverallAnalysis,
    selectScope,
    selectSubject,
    selectSubjectTopic,
    setHeatmapMode,
  };
})();
