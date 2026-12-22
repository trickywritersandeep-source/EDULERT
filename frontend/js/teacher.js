/* EDULERT — Teacher Portal views & shared Learner Detail Drawer */
const TeacherViews = (() => {
  let lastRiskProfiles = [];
  let entityCache = {};
  let interventionCache = {};
  let openDrawerId = null;

  function cacheProfile(p) {
    entityCache[p.entity_id] = p;
    return p.entity_id;
  }

  function isDrawerOpen() {
    const el = document.getElementById("detail-drawer");
    return Boolean(el && !el.classList.contains("hidden") && openDrawerId);
  }

  async function refreshAfterMutation() {
    if (isDrawerOpen()) {
      await openEntityDrawer(openDrawerId);
    }
    if (App.currentView() !== "simulator") {
      await App.refresh();
    }
  }

  function openEntityByIndex(idx) {
    const p = lastRiskProfiles[idx];
    if (p) openEntityDrawer(p.entity_id);
  }

  function openInterventionForEntity(id, isIdx = false) {
    const p = isIdx ? lastRiskProfiles[id] : entityCache[id];
    if (!p) return openNewInterventionModal({});
    openNewInterventionModal({
      target_type: p.entity_mode === "student" ? "student" : "class",
      target_label: p.label,
      student_id: p.entity_mode === "student" ? p.entity_id : null,
      grade: p.grade,
      school_id: p.school_id,
      region: p.region,
      subject: p.weakest_topic_subject,
      topic: p.weakest_topic,
      activity_title: (p.recommended_activities && p.recommended_activities[0]) || "Targeted Remedial Support",
      baseline_score: p.current_avg,
    });
  }

  function openRemarkForEntity(id) {
    const p = entityCache[id];
    if (!p) return openRemarkModal({});
    openRemarkModal({
      student_id: p.entity_mode === "student" ? p.entity_id : null,
      target_label: p.label,
      grade: p.grade,
      school_id: p.school_id,
      subject: p.weakest_topic_subject,
      topic: p.weakest_topic,
    });
  }

  function openFollowupById(id) {
    const it = interventionCache[id];
    if (it) openFollowupModal(it);
  }

  async function renderOverview(container, state) {
    UI.loading(container);
    const qs = UI.queryString(state.filters);
    const data = await API.get(`/api/dashboard/summary${qs}`);
    if (data.empty) {
      container.innerHTML = `<div class="card empty-state"><h3>No records match these filters</h3><p>${UI.esc(data.message)}</p></div>`;
      return;
    }
    const k = data.kpis;
    const entityLabel = k.entity_mode === "student" ? "Students" : "Class Groups";
    const intSum = data.intervention_summary;
    const hasTrend = data.trend_series && data.trend_series.length > 0;

    container.innerHTML = `
      ${App.renderCycleStrip("teacher")}

      <div class="info-banner teal">
        <div>
          <strong>Welcome back, ${UI.esc(state.user.name)}</strong>
          Showing your assigned classes${state.user.grades?.length ? ` (${UI.esc(state.user.grades.join(", "))})` : ""}.
          ${k.high_risk_count > 0
            ? `<b>${k.high_risk_count}</b> ${entityLabel.toLowerCase()} need early attention based on score trends and topic mastery.`
            : `All tracked ${entityLabel.toLowerCase()} are currently above the early-warning mark.`}
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-outline btn-sm" onclick="App.navigate('groups')">Group by Gap</button>
          <button class="btn btn-teal btn-sm" onclick="App.navigate('warnings')">Review Alerts</button>
        </div>
      </div>

      <div class="grid grid-kpi">
        <div class="kpi-card">
          <div class="kpi-label">Class Average</div>
          <div class="kpi-value">${k.avg_score}%</div>
          <div class="kpi-meta">${hasTrend ? UI.trendPill(k.year_delta) : ""}<span>Proficiency: ${k.proficiency_rate}%</span></div>
        </div>
        <div class="kpi-card red">
          <div class="kpi-label">${entityLabel} Needing Support</div>
          <div class="kpi-value">${k.high_risk_count}</div>
          <div class="kpi-meta"><span>+ ${k.watchlist_count} on watchlist (of ${k.total_entities})</span></div>
        </div>
        <div class="kpi-card amber">
          <div class="kpi-label">Weakest Topic</div>
          <div class="kpi-value sm">${UI.esc(k.weakest_topic)}</div>
          <div class="kpi-meta"><span>${UI.esc(k.weakest_topic_subject)} · ${k.weakest_topic_score}% avg</span></div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-label">Active Interventions</div>
          <div class="kpi-value">${intSum.planned + intSum.in_progress}</div>
          <div class="kpi-meta"><span>${intSum.completed} completed${intSum.avg_gain !== null ? ` · Avg gain +${intSum.avg_gain} pts` : ""}</span></div>
        </div>
      </div>

      <div class="grid grid-main-side mt-18">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Performance Trend Across Assessments</h3>
              <p class="card-subtitle">Track class average and proficiency rate over time to catch slipping momentum early.</p>
            </div>
          </div>
          ${hasTrend
            ? `<div class="chart-box"><canvas id="ch-teacher-trend"></canvas></div>`
            : `<div class="empty-state"><p>No assessment dates present in the active dataset. Upload dates to view chronological trends.</p></div>`}
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Early-Warning Status</h3>
              <p class="card-subtitle">${entityLabel} grouped by predicted risk level</p>
            </div>
          </div>
          <div class="chart-box short"><canvas id="ch-teacher-risk"></canvas></div>
          <div style="display:flex;justify-content:space-around;margin-top:8px;font-size:12.5px;color:#475569;">
            <span><b style="color:#dc2626">${k.high_risk_count}</b> High Risk</span>
            <span><b style="color:#d97706">${k.watchlist_count}</b> Watchlist</span>
            <span><b style="color:#0d9488">${k.on_track_count}</b> On Track</span>
          </div>
        </div>
      </div>

      <div class="grid grid-2 mt-18">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Subject-Wise Performance</h3>
              <p class="card-subtitle">Lowest scoring subjects appear at the top for quick focus.</p>
            </div>
          </div>
          <div class="chart-box short"><canvas id="ch-teacher-subjects"></canvas></div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Topics Requiring Reteaching</h3>
              <p class="card-subtitle">Specific skills with the highest share of learners below ${data.thresholds.proficiency}%</p>
            </div>
          </div>
          <div class="alert-list">
            ${data.weak_topics.slice(0, 5).map((t) => `
              <div style="display:flex;align-items:center;gap:12px;">
                <div style="flex:1;min-width:0;">
                  <div style="display:flex;justify-content:space-between;font-size:13px;font-weight:600;">
                    <span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${UI.esc(t.topic)} <span class="muted" style="font-weight:400;">(${UI.esc(t.subject)})</span></span>
                    <span style="color:${t.avg_score < 48 ? "#dc2626" : "#d97706"};">${t.avg_score}%</span>
                  </div>
                  <div class="progress-bar" style="margin-top:5px;">
                    <div class="progress-fill ${t.avg_score < 48 ? "red" : t.avg_score < 58 ? "amber" : "teal"}" style="width:${Math.min(100, t.avg_score)}%;"></div>
                  </div>
                </div>
                <span class="badge ${t.struggling_pct >= 50 ? "badge-high" : "badge-watch"}">${t.struggling_pct}% low</span>
              </div>
            `).join("")}
          </div>
        </div>
      </div>

      <div class="grid grid-main-side mt-18">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Priority Early-Warning Alerts</h3>
              <p class="card-subtitle">Plain-language explanations for why EDULERT recommends extra support. Click any item to open the full learning profile.</p>
            </div>
            <button class="btn btn-outline btn-sm" onclick="App.navigate('warnings')">View All Alerts</button>
          </div>
          <div class="alert-list">
            ${data.top_alerts.slice(0, 5).map((p) => renderAlertCardHtml(p, true)).join("")}
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Data Completeness Monitor</h3>
              <p class="card-subtitle">Exact field availability in your class records (${data.data_completeness?.overall_pct ?? 0}% core completeness).</p>
            </div>
          </div>
          <div class="completeness-list">
            ${(data.data_completeness?.fields || []).map((f) => `
              <div class="comp-row">
                <span>${UI.esc(f.label)}</span>
                <div class="comp-track"><div class="comp-fill ${f.status}" style="width:${f.pct}%"></div></div>
                <span class="text-right" style="font-weight:700;font-size:12px;">${f.pct === 0 ? "—" : `${f.pct}%`}</span>
              </div>
            `).join("")}
          </div>
          <div class="muted" style="font-size:11.5px;margin-top:10px;">
            ${UI.esc(data.data_completeness?.note || "Missing fields are reported honestly and never invented.")}
          </div>
          <button type="button" class="btn btn-soft btn-sm btn-block mt-12" onclick="App.openCaseStudyModal()">See 100-Student Walkthrough</button>
        </div>
      </div>
    `;

    if (hasTrend) {
      Charts.renderTrendLine("ch-teacher-trend", data.trend_series, { showProficiency: true, minY: 20 });
    }
    Charts.renderRiskDoughnut("ch-teacher-risk", k.high_risk_count, k.watchlist_count, k.on_track_count);
    Charts.renderHorizontalBars(
      "ch-teacher-subjects",
      data.subject_stats.map((s) => s.subject),
      data.subject_stats.map((s) => s.avg_score),
      { label: "Average Score" }
    );
  }

  function renderAlertCardHtml(p, compact = false) {
    const cls = p.risk_level === "High Risk" ? "high" : p.risk_level === "Watchlist" ? "" : "ok";
    const key = cacheProfile(p);
    const keyAttr = UI.esc(key);
    const acts = compact ? p.recommended_activities.slice(0, 1) : p.recommended_activities;
    return `
      <div class="alert-card ${cls}">
        <div class="alert-card-top">
          <div>
            <div class="alert-card-title">${UI.esc(p.label)} &nbsp;${UI.riskBadge(p.risk_level)}</div>
            <div class="alert-card-meta">${UI.esc(p.grade)} · ${UI.esc(p.school_name)} · Weakest: <b>${UI.esc(p.weakest_topic)}</b> (${UI.esc(p.weakest_topic_subject)})</div>
          </div>
          <div class="text-right">
            <div style="font-weight:800;font-size:15px;">${p.current_avg}% <span style="color:#64748b;font-weight:500;">→</span> <span style="color:${p.predicted_next < 45 ? "#dc2626" : p.predicted_next < 55 ? "#d97706" : "#0d9488"};">${p.predicted_next}%</span></div>
            <div class="muted" style="font-size:11.5px;">Current → Predicted (${UI.esc(p.confidence)} conf.)</div>
          </div>
        </div>
        <ul class="alert-reasons">
          ${p.reasons.map((r) => `<li>${UI.esc(r)}</li>`).join("")}
        </ul>
        ${!compact ? `
          <div style="margin-top:9px;padding:9px 12px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;font-size:12.5px;">
            <strong style="color:#16324f;">Recommended Classroom Activities:</strong>
            <ul style="margin:5px 0 0;padding-left:18px;color:#334155;">
              ${acts.map((a) => `<li>${UI.esc(a)}</li>`).join("")}
            </ul>
          </div>
        ` : ""}
        <div class="alert-actions">
          <button class="btn btn-soft btn-sm" data-eid="${keyAttr}" onclick="TeacherViews.openEntityDrawer(this.dataset.eid)">View Full Profile</button>
          <button class="btn btn-outline btn-sm" data-eid="${keyAttr}" onclick="TeacherViews.openInterventionForEntity(this.dataset.eid)">Log Intervention</button>
          <button class="btn btn-outline btn-sm" data-eid="${keyAttr}" onclick="TeacherViews.openRemarkForEntity(this.dataset.eid)">Add Remark</button>
        </div>
      </div>
    `;
  }

  async function renderClasses(container, state) {
    UI.loading(container);
    const qs = UI.queryString(state.filters);
    const [summary, risk] = await Promise.all([
      API.get(`/api/dashboard/summary${qs}`),
      API.get(`/api/risk-profiles${qs}`),
    ]);
    lastRiskProfiles = risk.profiles || [];
    const isStudent = risk.entity_mode === "student";

    container.innerHTML = `
      ${!isStudent ? `
        <div class="info-banner amber">
          <div>
            <strong>Group-Level Analysis Mode</strong>
            The active dataset does not include individual <code>student_id</code> values. EDULERT automatically displays class/subject groups instead of inventing individual students.
          </div>
        </div>
      ` : ""}

      ${summary.class_stats && summary.class_stats.length ? `
        <div class="grid grid-3 mb-14">
          ${summary.class_stats.map((c) => `
            <div class="card">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;">
                <div>
                  <div class="card-title">${UI.esc(c.grade)}</div>
                  <div class="card-subtitle">${UI.esc(c.school_name)}</div>
                </div>
                <span class="badge ${c.avg_score < 50 ? "badge-high" : c.avg_score < 62 ? "badge-watch" : "badge-ok"}">${c.avg_score}% avg</span>
              </div>
              <div style="margin-top:12px;display:flex;justify-content:space-between;font-size:12.5px;color:#475569;">
                <span>Proficiency: <b>${c.proficiency_rate}%</b></span>
                <span>${c.students !== null ? `<b>${c.students}</b> students` : `<b>${c.records}</b> records`}</span>
              </div>
              <div class="progress-bar" style="margin-top:7px;">
                <div class="progress-fill ${c.avg_score < 50 ? "red" : c.avg_score < 62 ? "amber" : "teal"}" style="width:${c.avg_score}%;"></div>
              </div>
            </div>
          `).join("")}
        </div>
      ` : ""}

      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">${isStudent ? "Students Directory & Risk Status" : "Class & Subject Groups"}</h3>
            <p class="card-subtitle">Click any row to inspect longitudinal score trends, topic gaps, AI explanations, remarks, and interventions.</p>
          </div>
          <button class="btn btn-outline btn-sm" onclick="API.download('/api/export/risk-report', 'edulert_risk_report.csv')">Export CSV</button>
        </div>

        <div class="toolbar">
          <div class="chip-row" id="class-risk-chips">
            <button class="chip active" data-risk="all">All (${risk.counts.total})</button>
            <button class="chip" data-risk="High Risk">High Risk (${risk.counts.high_risk})</button>
            <button class="chip" data-risk="Watchlist">Watchlist (${risk.counts.watchlist})</button>
            <button class="chip" data-risk="On Track">On Track (${risk.counts.on_track})</button>
          </div>
          <input type="search" id="class-search" class="search-input" placeholder="Search ID, grade, school, or topic..." />
        </div>

        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>${isStudent ? "Student ID" : "Group"}</th>
                <th>Grade &amp; School</th>
                <th>Current Avg</th>
                <th>Predicted Next</th>
                <th>Trend</th>
                <th>Weakest Topic</th>
                <th>Risk Level</th>
                <th class="text-right">Action</th>
              </tr>
            </thead>
            <tbody id="class-table-body"></tbody>
          </table>
        </div>
      </div>
    `;

    let selectedRisk = "all";
    const drawRows = () => {
      const q = (document.getElementById("class-search").value || "").trim().toLowerCase();
      const filtered = lastRiskProfiles.filter((p) => {
        if (selectedRisk !== "all" && p.risk_level !== selectedRisk) return false;
        if (!q) return true;
        return p.label.toLowerCase().includes(q) || p.grade.toLowerCase().includes(q) || p.school_name.toLowerCase().includes(q) || p.weakest_topic.toLowerCase().includes(q) || p.weakest_subject.toLowerCase().includes(q);
      });
      const tbody = document.getElementById("class-table-body");
      if (!filtered.length) {
        tbody.innerHTML = `<tr><td colspan="8" class="text-center muted" style="padding:28px;">No matching records found.</td></tr>`;
        return;
      }
      const shown = filtered.slice(0, 120);
      tbody.innerHTML = shown.map((p) => {
        const keyAttr = UI.esc(cacheProfile(p));
        return `
        <tr class="clickable" data-eid="${keyAttr}" onclick="TeacherViews.openEntityDrawer(this.dataset.eid)">
          <td><strong>${UI.esc(p.label)}</strong><div class="muted" style="font-size:11.5px;">${p.assessment_count} records</div></td>
          <td>${UI.esc(p.grade)}<div class="muted" style="font-size:11.5px;">${UI.esc(p.school_name)}</div></td>
          <td><strong>${p.current_avg}%</strong></td>
          <td><strong style="color:${p.predicted_next < 45 ? "#dc2626" : p.predicted_next < 55 ? "#d97706" : "#0d9488"};">${p.predicted_next}%</strong><div class="muted" style="font-size:11px;">${UI.esc(p.confidence)} conf.</div></td>
          <td>${UI.esc(p.trend_label)}</td>
          <td>${UI.esc(p.weakest_topic)}<div class="muted" style="font-size:11.5px;">${UI.esc(p.weakest_subject)} (${p.weakest_topic_score}%)</div></td>
          <td>${UI.riskBadge(p.risk_level)}</td>
          <td class="text-right"><button class="btn btn-soft btn-sm" data-eid="${keyAttr}" onclick="event.stopPropagation(); TeacherViews.openEntityDrawer(this.dataset.eid)">Open</button></td>
        </tr>
      `;
      }).join("") + (filtered.length > 120
        ? `<tr><td colspan="8" class="text-center muted" style="padding:12px;">Showing first 120 of ${filtered.length} matching records. Use the search box or filters above to narrow results.</td></tr>`
        : "");
    };
    drawRows();

    document.querySelectorAll("#class-risk-chips .chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#class-risk-chips .chip").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        selectedRisk = btn.dataset.risk;
        drawRows();
      });
    });
    document.getElementById("class-search").addEventListener("input", drawRows);
  }

  async function renderWarnings(container, state) {
    UI.loading(container);
    const qs = UI.queryString(state.filters);
    const risk = await API.get(`/api/risk-profiles${qs}`);
    const profiles = risk.profiles || [];

    container.innerHTML = `
      <div class="info-banner amber">
        <div>
          <strong>How to Use Early Warnings</strong>
          Each alert combines recent score level, rate of decline, sudden drops, and peer comparison — explained in plain English alongside classroom activities you can assign in one click.
        </div>
        <button class="btn btn-outline btn-sm" onclick="API.download('/api/export/risk-report', 'edulert_risk_report.csv')">Download Report</button>
      </div>

      <div class="toolbar">
        <div class="chip-row" id="warn-chips">
          <button class="chip active" data-mode="needs">Needs Support (${risk.counts.high_risk + risk.counts.watchlist})</button>
          <button class="chip" data-mode="high">High Risk (${risk.counts.high_risk})</button>
          <button class="chip" data-mode="declining">Declining Trend</button>
          <button class="chip" data-mode="watch">Watchlist (${risk.counts.watchlist})</button>
        </div>
        <input type="search" id="warn-search" class="search-input" placeholder="Filter by topic, grade, or ID..." />
      </div>

      <div id="warn-list" class="alert-list"></div>
    `;

    let mode = "needs";
    const draw = () => {
      const q = (document.getElementById("warn-search").value || "").trim().toLowerCase();
      const filtered = profiles.filter((p) => {
        if (mode === "needs" && p.risk_level === "On Track") return false;
        if (mode === "high" && p.risk_level !== "High Risk") return false;
        if (mode === "watch" && p.risk_level !== "Watchlist") return false;
        if (mode === "declining" && !p.trend_label.toLowerCase().includes("declin")) return false;
        if (!q) return true;
        return p.label.toLowerCase().includes(q) || p.weakest_topic.toLowerCase().includes(q) || p.weakest_subject.toLowerCase().includes(q) || p.grade.toLowerCase().includes(q);
      });
      const el = document.getElementById("warn-list");
      if (!filtered.length) {
        el.innerHTML = `<div class="card empty-state"><h3>No alerts in this category</h3><p>Try another filter chip above.</p></div>`;
        return;
      }
      const shown = filtered.slice(0, 40);
      el.innerHTML = shown.map((p) => renderAlertCardHtml(p, false)).join("") +
        (filtered.length > 40
          ? `<div class="muted text-center" style="padding:10px;">Showing top 40 of ${filtered.length} alerts. Use search or filter chips to narrow further.</div>`
          : "");
    };
    draw();

    document.querySelectorAll("#warn-chips .chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#warn-chips .chip").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        mode = btn.dataset.mode;
        draw();
      });
    });
    document.getElementById("warn-search").addEventListener("input", draw);
  }

  async function renderPredictions(container, state) {
    UI.loading(container);
    const qs = UI.queryString(state.filters);
    const risk = await API.get(`/api/risk-profiles${qs}`);
    const profiles = risk.profiles || [];
    const declining = profiles.filter((p) => p.predicted_next < p.current_avg - 2).length;
    const improving = profiles.filter((p) => p.predicted_next > p.current_avg + 2).length;
    const avgPred = profiles.length ? (profiles.reduce((s, p) => s + p.predicted_next, 0) / profiles.length).toFixed(1) : "0";

    container.innerHTML = `
      <div class="info-banner">
        <div>
          <strong>How EDULERT Predicts Next Scores</strong>
          Using a transparent damped linear trend model across chronological assessments, EDULERT estimates the next likely score and labels confidence (High / Medium / Low) based on how many past assessments exist. Points <b>below the diagonal line</b> are projected to decline unless supported early.
        </div>
      </div>

      <div class="grid grid-kpi mb-14">
        <div class="kpi-card">
          <div class="kpi-label">Avg Predicted Next Score</div>
          <div class="kpi-value">${avgPred}%</div>
          <div class="kpi-meta"><span>Across ${profiles.length} ${risk.entity_mode === "student" ? "students" : "groups"}</span></div>
        </div>
        <div class="kpi-card red">
          <div class="kpi-label">Projected to Slip (&gt;2 pts)</div>
          <div class="kpi-value">${declining}</div>
          <div class="kpi-meta"><span>Early intervention recommended</span></div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-label">Projected to Improve (&gt;2 pts)</div>
          <div class="kpi-value">${improving}</div>
          <div class="kpi-meta"><span>Positive momentum</span></div>
        </div>
        <div class="kpi-card indigo">
          <div class="kpi-label">High-Confidence Forecasts</div>
          <div class="kpi-value">${profiles.filter((p) => p.confidence === "High").length}</div>
          <div class="kpi-meta"><span>6+ historical periods</span></div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Current Average vs. Predicted Next Assessment</h3>
            <p class="card-subtitle">Hover over any dot to see who may slip below the proficiency line.</p>
          </div>
        </div>
        <div class="chart-box tall"><canvas id="ch-pred-scatter"></canvas></div>
      </div>

      <div class="card mt-18">
        <div class="card-header">
          <div>
            <h3 class="card-title">Steepest Projected Declines</h3>
            <p class="card-subtitle">Sorted by largest forecasted drop from current average.</p>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>${risk.entity_mode === "student" ? "Student" : "Group"}</th>
                <th>Grade</th>
                <th>Current Avg</th>
                <th>Predicted Next</th>
                <th>Change</th>
                <th>Confidence</th>
                <th>Primary Risk Driver</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              ${[...profiles].sort((a, b) => (a.predicted_next - a.current_avg) - (b.predicted_next - b.current_avg)).slice(0, 15).map((p) => {
                const diff = p.predicted_next - p.current_avg;
                const keyAttr = UI.esc(cacheProfile(p));
                return `
                  <tr class="clickable" data-eid="${keyAttr}" onclick="TeacherViews.openEntityDrawer(this.dataset.eid)">
                    <td><strong>${UI.esc(p.label)}</strong></td>
                    <td>${UI.esc(p.grade)}</td>
                    <td>${p.current_avg}%</td>
                    <td><strong>${p.predicted_next}%</strong></td>
                    <td>${UI.trendPill(diff)}</td>
                    <td><span class="badge ${p.confidence === "High" ? "badge-ok" : p.confidence === "Medium" ? "badge-progress" : "badge-neutral"}">${UI.esc(p.confidence)}</span></td>
                    <td style="max-width:260px;font-size:12.5px;color:#475569;">${UI.esc(p.reasons[0] || "")}</td>
                    <td><button class="btn btn-soft btn-sm" data-eid="${keyAttr}" onclick="event.stopPropagation(); TeacherViews.openEntityDrawer(this.dataset.eid)">Inspect</button></td>
                  </tr>
                `;
              }).join("")}
            </tbody>
          </table>
        </div>
        ${profiles.length > 15 ? `<div class="muted text-center" style="padding:10px 0 0;">Showing top 15 steepest projected declines out of ${profiles.length} tracked.</div>` : ""}
      </div>
    `;

    Charts.renderForecastScatter("ch-pred-scatter", profiles.slice(0, 120));
  }

  async function renderInterventions(container, state) {
    UI.loading(container);
    const [intData, remData] = await Promise.all([
      API.get("/api/interventions"),
      API.get("/api/remarks"),
    ]);
    const list = intData.interventions || [];
    const st = intData.stats || {};
    const remarks = remData.remarks || [];

    container.innerHTML = `
      <div class="grid grid-kpi mb-14">
        <div class="kpi-card">
          <div class="kpi-label">Total Interventions</div>
          <div class="kpi-value">${st.total || 0}</div>
          <div class="kpi-meta"><span>${st.planned || 0} planned · ${st.in_progress || 0} active</span></div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-label">Completed &amp; Measured</div>
          <div class="kpi-value">${st.measured_count || 0}</div>
          <div class="kpi-meta"><span>${st.completed || 0} marked completed</span></div>
        </div>
        <div class="kpi-card indigo">
          <div class="kpi-label">Average Score Gain</div>
          <div class="kpi-value">${st.avg_gain !== null && st.avg_gain !== undefined ? `${st.avg_gain > 0 ? "+" : ""}${st.avg_gain}` : "—"} <span style="font-size:15px;">pts</span></div>
          <div class="kpi-meta"><span>Baseline → Follow-up check</span></div>
        </div>
        <div class="kpi-card amber">
          <div class="kpi-label">Positive Outcome Rate</div>
          <div class="kpi-value">${st.improved_pct !== null && st.improved_pct !== undefined ? `${st.improved_pct}%` : "—"}</div>
          <div class="kpi-meta"><span>Share showing improvement</span></div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Interventions &amp; Follow-Up Assessments</h3>
            <p class="card-subtitle">Record support activities, update progress status, and log follow-up scores to prove what works.</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn btn-outline btn-sm" onclick="API.download('/api/export/interventions', 'edulert_interventions.csv')">Export CSV</button>
            <button class="btn btn-primary btn-sm" onclick="TeacherViews.openNewInterventionModal({})">+ New Intervention</button>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Target</th>
                <th>Activity &amp; Strategy</th>
                <th>Subject / Topic</th>
                <th>Status</th>
                <th>Baseline → Follow-up</th>
                <th>Gain</th>
                <th class="text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              ${list.length ? list.map((it) => {
                interventionCache[it.id] = it;
                return `
                <tr>
                  <td><strong>${UI.esc(it.target_label)}</strong><div class="muted" style="font-size:11.5px;">${UI.esc(it.assigned_by)}</div></td>
                  <td><strong>${UI.esc(it.activity_title)}</strong><div class="muted" style="font-size:11.5px;">${UI.esc(it.strategy_type)}</div></td>
                  <td>${UI.esc(it.subject || "—")}<div class="muted" style="font-size:11.5px;">${UI.esc(it.topic || "")}</div></td>
                  <td>${UI.statusBadge(it.status)}</td>
                  <td>${it.baseline_score !== null ? `${it.baseline_score}%` : "—"} → ${it.followup_score !== null ? `<b>${it.followup_score}%</b>` : "<span class='muted'>Pending</span>"}</td>
                  <td>${it.gain !== null ? UI.trendPill(it.gain) : "<span class='muted'>—</span>"}</td>
                  <td class="text-right" style="white-space:nowrap;">
                    <button class="btn btn-soft btn-sm" onclick="TeacherViews.openFollowupById(${it.id})">Log Follow-up</button>
                    <button class="btn btn-danger-outline btn-sm" onclick="TeacherViews.deleteIntervention(${it.id})">Delete</button>
                  </td>
                </tr>
              `;
              }).join("") : `<tr><td colspan="7" class="text-center muted" style="padding:26px;">No interventions logged yet.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>

      <div class="grid grid-main-side mt-18">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Teacher Progress Remarks</h3>
              <p class="card-subtitle">Qualitative observations alongside assessment data</p>
            </div>
            <button class="btn btn-outline btn-sm" onclick="TeacherViews.openRemarkModal({})">+ Add Remark</button>
          </div>
          <div class="alert-list">
            ${remarks.length ? remarks.slice(0, 15).map((r) => {
              const curUser = App.currentUser();
              const canDel = curUser && (curUser.role === "admin" || (r.author_email || "").toLowerCase() === (curUser.email || "").toLowerCase());
              return `
              <div style="border:1px solid #e2e8f0;border-radius:10px;padding:12px 14px;background:#fafcff;">
                <div style="display:flex;justify-content:space-between;gap:10px;margin-bottom:4px;align-items:center;">
                  <div><strong>${UI.esc(r.target_label || r.student_id || "Class Note")}</strong> <span class="badge badge-neutral" style="margin-left:4px;">${UI.esc(r.tag)}</span></div>
                  <div style="display:flex;align-items:center;gap:8px;">
                    <span class="muted" style="font-size:11.5px;">${UI.fmtDate(r.created_at)}</span>
                    ${canDel ? `<button class="btn btn-danger-outline btn-sm" style="padding:2px 8px;font-size:11px;" onclick="TeacherViews.deleteRemark(${r.id})">Delete</button>` : ""}
                  </div>
                </div>
                <div style="font-size:13px;color:#334155;">${UI.esc(r.remark)}</div>
                <div class="muted" style="font-size:11.5px;margin-top:5px;">By ${UI.esc(r.author_name)}${r.subject ? ` · ${UI.esc(r.subject)}` : ""}${r.topic ? ` — ${UI.esc(r.topic)}` : ""}</div>
              </div>
            `;
            }).join("") : `<div class="empty-state"><p>No remarks recorded yet.</p></div>`}
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Effectiveness by Strategy</h3>
              <p class="card-subtitle">Average point gain from completed follow-up checks</p>
            </div>
          </div>
          ${st.strategy_stats && st.strategy_stats.length
            ? `<div class="chart-box short"><canvas id="ch-strategy-eff"></canvas></div>`
            : `<div class="empty-state"><p>Record follow-up assessment scores to compare intervention strategies.</p></div>`}
        </div>
      </div>
    `;

    if (st.strategy_stats && st.strategy_stats.length) {
      Charts.renderHorizontalBars(
        "ch-strategy-eff",
        st.strategy_stats.map((s) => s.strategy_type),
        st.strategy_stats.map((s) => s.avg_gain),
        { label: "Avg Gain", unit: " pts", maxX: 30, color: "#0d9488" }
      );
    }
  }

  async function openEntityDrawer(entityId) {
    openDrawerId = entityId;
    UI.openDrawer("Loading profile...", "", `<div class="loading-box"><div class="spinner"></div><div>Loading longitudinal history...</div></div>`);
    try {
      const d = await API.get(`/api/entities/${encodeURIComponent(entityId)}`);
      const p = d.profile;
      const keyAttr = UI.esc(cacheProfile(p));
      (d.interventions || []).forEach((it) => { interventionCache[it.id] = it; });
      const html = `
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-bottom:16px;">
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
            ${UI.riskBadge(p.risk_level)}
            <span class="badge badge-neutral">Risk Score: ${p.risk_score}/100</span>
            <span class="badge badge-progress">${UI.esc(p.trend_label)}</span>
          </div>
          <div style="display:flex;gap:8px;">
            <button class="btn btn-primary btn-sm" data-eid="${keyAttr}" onclick="TeacherViews.openInterventionForEntity(this.dataset.eid)">+ Intervention</button>
          </div>
        </div>

        <div class="grid grid-3 mb-14">
          <div class="kpi-card">
            <div class="kpi-label">Current Avg</div>
            <div class="kpi-value sm">${p.current_avg}%</div>
            <div class="kpi-meta">Peer: ${p.peer_avg}%</div>
          </div>
          <div class="kpi-card ${p.predicted_next < 50 ? "red" : "teal"}">
            <div class="kpi-label">Predicted Next</div>
            <div class="kpi-value sm">${p.predicted_next}%</div>
            <div class="kpi-meta">${UI.esc(p.confidence)} confidence</div>
          </div>
          <div class="kpi-card amber">
            <div class="kpi-label">Weakest Area</div>
            <div class="kpi-value sm" style="font-size:15px;">${UI.esc(p.weakest_topic)}</div>
            <div class="kpi-meta">${p.weakest_topic_score}% avg</div>
          </div>
        </div>

        <div class="card mb-14">
          <h4 class="card-title mb-14">Assessment History &amp; Next-Assessment Forecast</h4>
          <div class="chart-box short"><canvas id="ch-drawer-timeline"></canvas></div>
        </div>

        <div class="card mb-14">
          <h4 class="card-title">Why EDULERT Flagged This Profile</h4>
          <ul class="alert-reasons" style="margin-top:8px;">
            ${p.reasons.map((r) => `<li>${UI.esc(r)}</li>`).join("")}
          </ul>
          <div style="margin-top:12px;padding:10px 12px;border-radius:8px;background:#f0fdfa;border:1px solid #99f6e4;font-size:12.5px;">
            <strong style="color:#115e59;">Recommended Learning Activities:</strong>
            <ul style="margin:6px 0 0;padding-left:18px;color:#134e4a;">
              ${p.recommended_activities.map((a) => `<li>${UI.esc(a)}</li>`).join("")}
            </ul>
          </div>
        </div>

        <div class="card mb-14">
          <h4 class="card-title mb-14">Subject Performance vs. Grade Peer Average</h4>
          <div class="chart-box short"><canvas id="ch-drawer-subjects"></canvas></div>
        </div>

        ${d.topic_breakdown && d.topic_breakdown.length ? `
        <div class="card mb-14">
          <h4 class="card-title mb-14">Topic / Competency Mastery (Lowest First)</h4>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Topic</th><th>Subject</th><th>Avg Score</th><th>Attempts</th></tr></thead>
              <tbody>
                ${d.topic_breakdown.slice(0, 8).map((t) => `
                  <tr>
                    <td><strong>${UI.esc(t.topic)}</strong></td>
                    <td>${UI.esc(t.subject)}</td>
                    <td><span class="badge ${t.avg_score < 45 ? "badge-high" : t.avg_score < 58 ? "badge-watch" : "badge-ok"}">${t.avg_score}%</span></td>
                    <td>${t.count}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
        ` : ""}

        <div class="card mb-14">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
            <h4 class="card-title">Logged Interventions</h4>
            <button class="btn btn-soft btn-sm" data-eid="${keyAttr}" onclick="TeacherViews.openInterventionForEntity(this.dataset.eid)">+ Log</button>
          </div>
          ${d.interventions && d.interventions.length ? `
            <div class="alert-list">
              ${d.interventions.map((it) => {
                const gain = (it.baseline_score !== null && it.followup_score !== null)
                  ? (Number(it.followup_score) - Number(it.baseline_score)).toFixed(1)
                  : null;
                return `
                  <div style="padding:10px 12px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;font-size:12.5px;">
                    <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;">
                      <strong>${UI.esc(it.activity_title)}</strong>
                      ${UI.statusBadge(it.status)}
                    </div>
                    <div class="muted" style="margin-top:3px;">${UI.esc(it.strategy_type)} · ${UI.esc(it.subject || "")}${it.topic ? ` — ${UI.esc(it.topic)}` : ""}</div>
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-top:6px;">
                      <span>${it.baseline_score !== null ? `${it.baseline_score}%` : "—"} → ${it.followup_score !== null ? `<b>${it.followup_score}%</b>` : "Pending"} ${gain !== null ? UI.trendPill(Number(gain)) : ""}</span>
                      <button class="btn btn-outline btn-sm" onclick="TeacherViews.openFollowupById(${it.id})">Update</button>
                    </div>
                  </div>
                `;
              }).join("")}
            </div>
          ` : `<div class="muted" style="font-size:12.5px;">No interventions logged for this learner yet.</div>`}
        </div>

        <div class="card mb-14">
          <h4 class="card-title mb-14">Add Progress Remark</h4>
          <form id="drawer-remark-form" class="form-stack">
            <div class="form-grid-2">
              <div class="field">
                <label>Tag</label>
                <select name="tag">
                  <option>Needs Support</option>
                  <option>Progress Check</option>
                  <option>Improvement Observed</option>
                  <option>Family Follow-up</option>
                </select>
              </div>
              <div class="field">
                <label>Topic Focus</label>
                <input name="topic" value="${UI.esc(p.weakest_topic)}" />
              </div>
            </div>
            <div class="field">
              <label>Observation</label>
              <textarea name="remark" rows="2" placeholder="Write a brief note about progress, misconceptions, or support response..." required></textarea>
            </div>
            <div><button type="submit" class="btn btn-teal btn-sm">Save Remark</button></div>
          </form>
          ${d.remarks.length ? `
            <div class="alert-list mt-12">
              ${d.remarks.map((r) => `
                <div style="padding:9px 11px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;font-size:12.5px;">
                  <strong>${UI.esc(r.tag)}</strong> · <span class="muted">${UI.fmtDate(r.created_at)} by ${UI.esc(r.author_name)}</span>
                  <div style="margin-top:3px;">${UI.esc(r.remark)}</div>
                </div>
              `).join("")}
            </div>
          ` : ""}
        </div>

        <div class="card">
          <h4 class="card-title mb-14">Recent Assessment Records</h4>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Date</th><th>Subject</th><th>Topic</th><th>Marks</th><th>%</th></tr></thead>
              <tbody>
                ${d.recent_assessments.slice(0, 10).map((r) => `
                  <tr>
                    <td>${UI.esc(r.date)}</td>
                    <td>${UI.esc(r.subject)}</td>
                    <td>${UI.esc(r.topic)}</td>
                    <td>${r.marks_obtained}/${r.max_marks}</td>
                    <td><strong>${r.percentage}%</strong></td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;

      UI.openDrawer(p.label, `${p.grade} · ${p.school_name} · ${p.region}`, html);
      if (d.timeline.length) {
        Charts.renderTrendLine("ch-drawer-timeline", d.timeline, {
          label: "Observed Score (%)",
          predictedNext: p.predicted_next,
          minY: 15,
        });
      }
      if (d.subject_breakdown.length) {
        Charts.renderGroupedBars(
          "ch-drawer-subjects",
          d.subject_breakdown.map((s) => s.subject),
          [
            { label: "This Learner/Group", data: d.subject_breakdown.map((s) => s.avg_score), backgroundColor: "#2563eb", borderRadius: 5 },
            { label: "Grade Peer Avg", data: d.subject_breakdown.map((s) => s.peer_avg), backgroundColor: "#cbd5e1", borderRadius: 5 },
          ]
        );
      }

      document.getElementById("drawer-remark-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await API.post("/api/remarks", {
            student_id: p.entity_mode === "student" ? p.entity_id : null,
            target_label: p.label,
            grade: p.grade,
            school_id: p.school_id,
            subject: p.weakest_topic_subject,
            topic: fd.get("topic"),
            tag: fd.get("tag"),
            remark: fd.get("remark"),
          });
          UI.toast("Progress remark saved.", "success");
          openEntityDrawer(entityId);
        } catch (err) {
          UI.toast(err.message, "error");
        }
      });
    } catch (err) {
      UI.openDrawer("Unable to load profile", "", `<div class="form-error">${UI.esc(err.message)}</div>`);
    }
  }

  function openNewInterventionModal(preset = {}) {
    UI.openModal("Log Learning Intervention", `
      <form id="modal-int-form" class="form-stack">
        <div class="field">
          <label>Target (Student ID or Class Group)</label>
          <input name="target_label" required value="${UI.esc(preset.target_label || "")}" placeholder="e.g., STU-0012 — Grade 7" />
        </div>
        <div class="form-grid-2">
          <div class="field">
            <label>Subject</label>
            <input name="subject" value="${UI.esc(preset.subject || "")}" placeholder="Mathematics" />
          </div>
          <div class="field">
            <label>Topic / Competency</label>
            <input name="topic" value="${UI.esc(preset.topic || "")}" placeholder="Linear Equations" />
          </div>
        </div>
        <div class="field">
          <label>Intervention Activity</label>
          <input name="activity_title" required value="${UI.esc(preset.activity_title || "")}" placeholder="e.g., Small-group balance scale practice" />
        </div>
        <div class="form-grid-2">
          <div class="field">
            <label>Strategy Type</label>
            <select name="strategy_type">
              <option>Targeted Tutoring</option>
              <option>Small-Group Remedial</option>
              <option>Scaffolded Practice</option>
              <option>Peer Mentoring</option>
              <option>Class-Wide Reteach</option>
              <option>Concept Visual Lab</option>
            </select>
          </div>
          <div class="field">
            <label>Status</label>
            <select name="status">
              <option value="planned">Planned</option>
              <option value="in_progress">In Progress</option>
              <option value="completed">Completed</option>
            </select>
          </div>
        </div>
        <div class="form-grid-2">
          <div class="field">
            <label>Baseline Score (%)</label>
            <input name="baseline_score" type="number" step="0.1" min="0" max="100" value="${preset.baseline_score ?? ""}" placeholder="e.g., 41.5" />
          </div>
          <div class="field">
            <label>Follow-up Score (%) (Optional)</label>
            <input name="followup_score" type="number" step="0.1" min="0" max="100" placeholder="Fill after check-in" />
          </div>
        </div>
        <div class="field">
          <label>Teacher Notes</label>
          <textarea name="notes" rows="2" placeholder="Schedule, materials needed, or initial response..."></textarea>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:6px;">
          <button type="button" class="btn btn-outline" onclick="UI.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Save Intervention</button>
        </div>
      </form>
    `);

    document.getElementById("modal-int-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const base = fd.get("baseline_score");
      const fol = fd.get("followup_score");
      try {
        await API.post("/api/interventions", {
          target_type: preset.target_type || "student",
          target_label: fd.get("target_label"),
          student_id: preset.student_id || null,
          grade: preset.grade || null,
          school_id: preset.school_id || null,
          region: preset.region || null,
          subject: fd.get("subject") || null,
          topic: fd.get("topic") || null,
          activity_title: fd.get("activity_title"),
          strategy_type: fd.get("strategy_type"),
          status: fol ? "completed" : fd.get("status"),
          baseline_score: base !== "" ? Number(base) : null,
          followup_score: fol !== "" ? Number(fol) : null,
          notes: fd.get("notes") || "",
        });
        UI.closeModal();
        UI.toast("Intervention saved.", "success");
        await refreshAfterMutation();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });
  }

  function openFollowupModal(it) {
    UI.openModal("Update Status & Follow-Up Score", `
      <form id="modal-followup-form" class="form-stack">
        <div style="padding:10px 12px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;font-size:13px;">
          <strong>${UI.esc(it.target_label)}</strong> — ${UI.esc(it.activity_title)}
        </div>
        <div class="form-grid-2">
          <div class="field">
            <label>Status</label>
            <select name="status">
              <option value="planned" ${it.status === "planned" ? "selected" : ""}>Planned</option>
              <option value="in_progress" ${it.status === "in_progress" ? "selected" : ""}>In Progress</option>
              <option value="completed" ${it.status === "completed" ? "selected" : ""}>Completed</option>
            </select>
          </div>
          <div class="field">
            <label>Follow-up Date</label>
            <input type="date" name="followup_date" value="${UI.esc(it.followup_date || new Date().toISOString().slice(0, 10))}" />
          </div>
        </div>
        <div class="form-grid-2">
          <div class="field">
            <label>Baseline Score (%)</label>
            <input type="number" step="0.1" min="0" max="100" name="baseline_score" value="${it.baseline_score ?? ""}" />
          </div>
          <div class="field">
            <label>Follow-up Assessment Score (%)</label>
            <input type="number" step="0.1" min="0" max="100" name="followup_score" value="${it.followup_score ?? ""}" placeholder="e.g., 61.5" />
          </div>
        </div>
        <div class="field">
          <label>Follow-up Assessment Name</label>
          <input name="followup_assessment_name" value="${UI.esc(it.followup_assessment_name || "")}" placeholder="e.g., Post-Remedial Quiz" />
        </div>
        <div class="field">
          <label>Outcome Notes</label>
          <textarea name="notes" rows="2">${UI.esc(it.notes || "")}</textarea>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-outline" onclick="UI.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-teal">Save Follow-Up</button>
        </div>
      </form>
    `);

    document.getElementById("modal-followup-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const b = fd.get("baseline_score");
      const f = fd.get("followup_score");
      try {
        await API.patch(`/api/interventions/${it.id}`, {
          status: fd.get("status"),
          followup_date: fd.get("followup_date") || null,
          baseline_score: b !== "" ? Number(b) : null,
          followup_score: f !== "" ? Number(f) : null,
          followup_assessment_name: fd.get("followup_assessment_name") || null,
          notes: fd.get("notes") || "",
        });
        UI.closeModal();
        UI.toast("Intervention updated.", "success");
        await refreshAfterMutation();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });
  }

  function openRemarkModal(preset = {}) {
    UI.openModal("Add Progress Remark", `
      <form id="modal-remark-form" class="form-stack">
        <div class="field">
          <label>Student or Class Label</label>
          <input name="target_label" required value="${UI.esc(preset.target_label || "")}" placeholder="e.g., STU-0008 or Grade 7 Math" />
        </div>
        <div class="form-grid-2">
          <div class="field">
            <label>Tag</label>
            <select name="tag">
              <option>Observation</option>
              <option>Needs Support</option>
              <option>Improvement Observed</option>
              <option>Family Follow-up</option>
            </select>
          </div>
          <div class="field">
            <label>Subject</label>
            <input name="subject" value="${UI.esc(preset.subject || "")}" placeholder="Science" />
          </div>
        </div>
        <div class="field">
          <label>Remark</label>
          <textarea name="remark" rows="3" required placeholder="Share qualitative progress details..."></textarea>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-outline" onclick="UI.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Save Remark</button>
        </div>
      </form>
    `);
    document.getElementById("modal-remark-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        await API.post("/api/remarks", {
          student_id: preset.student_id || null,
          target_label: fd.get("target_label"),
          grade: preset.grade || null,
          school_id: preset.school_id || null,
          subject: fd.get("subject") || null,
          topic: preset.topic || null,
          tag: fd.get("tag"),
          remark: fd.get("remark"),
        });
        UI.closeModal();
        UI.toast("Remark added.", "success");
        await refreshAfterMutation();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });
  }

  async function deleteIntervention(id) {
    if (!confirm("Delete this intervention record?")) return;
    try {
      await API.del(`/api/interventions/${id}`);
      UI.toast("Intervention removed.", "success");
      await refreshAfterMutation();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  async function deleteRemark(id) {
    if (!confirm("Delete this progress remark?")) return;
    try {
      await API.del(`/api/remarks/${id}`);
      UI.toast("Remark deleted.", "success");
      await refreshAfterMutation();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  let lastGroups = [];

  async function renderLearningGroups(container, state, threshold = 55) {
    UI.loading(container, "Grouping students by shared learning gaps...");
    const qs = UI.queryString({ ...state.filters, threshold });
    const data = await API.get(`/api/teacher/learning-groups${qs}`);
    lastGroups = data.groups || [];

    container.innerHTML = `
      <div class="info-banner teal">
        <div>
          <strong>Group Students by Common Learning Gaps</strong>
          Instead of planning one-by-one, EDULERT groups learners who struggle with the same topic so you can run focused small-group practice sessions.
          Showing <b>${data.total_groups}</b> group(s) covering <b>${data.total_flagged_learners}</b> ${data.entity_mode === "student" ? "students" : "class cohorts"} below <b>${threshold}%</b>.
        </div>
        <div style="display:flex;align-items:center;gap:8px;">
          <label for="grp-threshold" style="font-size:12px;font-weight:700;">Gap cutoff:</label>
          <select id="grp-threshold" style="padding:5px 8px;border-radius:7px;border:1px solid var(--border-strong);background:#fff;">
            ${[45, 50, 55, 60, 65].map((v) => `<option value="${v}" ${Number(threshold) === v ? "selected" : ""}>Below ${v}%</option>`).join("")}
          </select>
        </div>
      </div>

      ${lastGroups.length ? `
        <div class="group-grid">
          ${lastGroups.map((g, idx) => `
            <div class="group-card sev-${g.severity.toLowerCase()}">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
                <div>
                  <div class="muted" style="font-size:11px;font-weight:800;text-transform:uppercase;">${UI.esc(g.subject)} · ${UI.esc(g.grade || "Multiple Grades")}</div>
                  <h3 style="font-size:16px;margin-top:2px;">${UI.esc(g.topic)}</h3>
                </div>
                <span class="badge ${g.severity === "HIGH" ? "badge-high" : (g.severity === "MEDIUM" ? "badge-watch" : "badge-ok")}">${g.severity}</span>
              </div>
              <div style="display:flex;gap:14px;font-size:12.5px;color:var(--text-secondary);">
                <span><strong>${g.learner_count}</strong> ${data.entity_mode === "student" ? "students" : "cohorts"}</span>
                <span>Avg: <strong>${g.avg_score}%</strong></span>
                <span>${g.share_pct}% of tested</span>
              </div>
              <p style="margin:0;font-size:12.5px;color:var(--text-secondary);line-height:1.45;">${UI.esc(g.rationale)}</p>
              <div class="group-members">
                ${g.members.slice(0, 10).map((m) => `
                  <span class="member-pill" ${data.entity_mode === "student" ? `style="cursor:pointer;" onclick="TeacherViews.openEntityDrawer('${UI.esc(m.student_id)}')"` : ""}>
                    ${UI.esc(m.student_id)} (${m.avg_score}%)
                  </span>
                `).join("")}
                ${g.learner_count > 10 ? `<span class="member-pill">+${g.learner_count - 10} more</span>` : ""}
              </div>
              <div style="font-size:12px;color:var(--text-muted);background:var(--surface-alt);border-radius:8px;padding:8px 10px;">
                <strong>Suggested activity:</strong> ${UI.esc((g.recommended_activities && g.recommended_activities[0]) || "Small-group guided revision")}
              </div>
              <button type="button" class="btn btn-primary btn-sm" onclick="TeacherViews.openGroupIntervention(${idx})">
                Create Group Support Plan
              </button>
            </div>
          `).join("")}
        </div>
      ` : `
        <div class="card empty-state">
          <h3>No shared learning-gap groups below ${threshold}%</h3>
          <p>Try raising the gap cutoff above, or reset your dashboard filters to inspect more classes.</p>
        </div>
      `}
    `;

    document.getElementById("grp-threshold").addEventListener("change", (e) => {
      renderLearningGroups(container, state, Number(e.target.value));
    });
  }

  function openGroupIntervention(idx) {
    const g = lastGroups[idx];
    if (!g) return;
    openNewInterventionModal({
      target_type: "class",
      target_label: `${g.topic} Group (${g.learner_count} learners)`,
      grade: g.grade,
      school_id: g.school_id,
      region: g.region,
      subject: g.subject,
      topic: g.topic,
      activity_title: (g.recommended_activities && g.recommended_activities[0]) || `Small-Group Practice: ${g.topic}`,
      baseline_score: g.avg_score,
    });
  }

  return {
    renderOverview,
    renderLearningGroups,
    openGroupIntervention,
    renderClasses,
    renderWarnings,
    renderPredictions,
    renderInterventions,
    openEntityDrawer,
    openEntityByIndex,
    openInterventionForEntity,
    openRemarkForEntity,
    openFollowupById,
    openNewInterventionModal,
    openFollowupModal,
    openRemarkModal,
    deleteIntervention,
    deleteRemark,
  };
})();
