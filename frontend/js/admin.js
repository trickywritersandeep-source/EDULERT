/* EDULERT — Administrator Portal views */
const AdminViews = (() => {
  let stagedPreview = null;
  let facultyAlertCache = [];
  let trainingPlanCache = {};
  let datasetCache = {};
  let userCache = {};
  let adminInterventionCache = {};
  let renderSnapshotsFn = null;

  function defaultFutureDate(days = 14) {
    const dt = new Date(Date.now() + days * 86400000);
    return dt.toISOString().slice(0, 10);
  }

  function openScheduleByIndex(idx) {
    const alert = facultyAlertCache[idx];
    if (alert) openScheduleTrainingModal(alert);
  }

  function openEditTrainingById(id) {
    const plan = trainingPlanCache[id];
    if (plan) openEditTrainingModal(plan);
  }

  function openDatasetReportById(id) {
    const ds = datasetCache[id];
    if (ds) openDatasetReportModal(ds);
  }

  function openEditUserById(id) {
    const u = userCache[id];
    if (u) openUserModal(u);
  }

  function openAdminFollowupById(id) {
    const it = adminInterventionCache[id];
    if (it) TeacherViews.openFollowupModal(it);
  }

  async function renderOverview(container, state) {
    UI.loading(container);
    const qs = UI.queryString(state.filters);
    const data = await API.get(`/api/dashboard/summary${qs}`);
    if (data.empty) {
      container.innerHTML = `<div class="card empty-state"><h3>No assessment records found</h3><p>${UI.esc(data.message)}</p></div>`;
      return;
    }
    const k = data.kpis;
    const isDemo = data.dataset.source_type === "demo";
    const hasTrend = data.trend_series && data.trend_series.length > 0;
    const hasRegions = data.region_stats && data.region_stats.length > 0;
    const hasGender = data.gender_stats && data.gender_stats.length > 0;
    const intSum = data.intervention_summary;

    container.innerHTML = `
      ${App.renderCycleStrip("admin")}

      ${isDemo ? `
        <div class="info-banner amber">
          <div>
            <strong>Viewing Demonstration Dataset (${k.total_records.toLocaleString()} records)</strong>
            This built-in 3-year sample dataset lets you explore all features right away. Upload your own CSV or Excel file in <b>Dataset Management</b> to analyse official school records.
          </div>
          <button class="btn btn-outline btn-sm" onclick="App.navigate('datasets')">Upload Data</button>
        </div>
      ` : ""}

      <div class="grid grid-kpi-5">
        <div class="kpi-card">
          <div class="kpi-label">Overall Average</div>
          <div class="kpi-value">${k.avg_score}%</div>
          <div class="kpi-meta">${hasTrend ? UI.trendPill(k.year_delta) : `<span>${k.total_records.toLocaleString()} records</span>`}</div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-label">Proficiency Rate</div>
          <div class="kpi-value">${k.proficiency_rate}%</div>
          <div class="kpi-meta"><span>Mastery (≥${data.thresholds.mastery}%): ${k.mastery_rate}%</span></div>
        </div>
        <div class="kpi-card red">
          <div class="kpi-label">High-Risk ${k.entity_mode === "student" ? "Learners" : "Groups"}</div>
          <div class="kpi-value">${k.high_risk_count}</div>
          <div class="kpi-meta"><span>of ${k.total_entities} tracked</span></div>
        </div>
        <div class="kpi-card amber">
          <div class="kpi-label">Faculty Alerts</div>
          <div class="kpi-value">${k.faculty_alert_count}</div>
          <div class="kpi-meta"><span>Systemic class-wide gaps</span></div>
        </div>
        <div class="kpi-card indigo">
          <div class="kpi-label">Intervention Gain</div>
          <div class="kpi-value">${intSum.avg_gain !== null ? `+${intSum.avg_gain}` : "—"} <span style="font-size:14px;">pts</span></div>
          <div class="kpi-meta"><span>${intSum.completed} completed · ${intSum.in_progress} active</span></div>
        </div>
      </div>

      <div class="grid grid-main-side mt-18">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Multi-Year Learning Trend</h3>
              <p class="card-subtitle">System-wide average score and proficiency rate across recorded assessments.</p>
            </div>
            ${data.year_stats?.length ? `<span class="badge badge-neutral">${data.year_stats.map((y) => y.academic_year).join(" · ")}</span>` : ""}
          </div>
          ${hasTrend
            ? `<div class="chart-box"><canvas id="ch-admin-trend"></canvas></div>`
            : `<div class="empty-state"><p>Assessment dates are not present in this dataset.</p></div>`}
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">${hasRegions ? "Regional Performance" : "Risk Distribution"}</h3>
              <p class="card-subtitle">${hasRegions ? "Compare average score and proficiency across regions." : "Learners grouped by predicted risk."}</p>
            </div>
          </div>
          <div class="chart-box"><canvas id="ch-admin-region"></canvas></div>
        </div>
      </div>

      <div class="grid grid-2 mt-18">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Subject-Wise Mastery</h3>
              <p class="card-subtitle">Compare average score vs. % scoring below ${data.thresholds.proficiency}% threshold.</p>
            </div>
          </div>
          <div class="chart-box short"><canvas id="ch-admin-subjects"></canvas></div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Grade × Subject Performance Matrix</h3>
              <p class="card-subtitle">Quickly spot pockets requiring curriculum or teaching support.</p>
            </div>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Grade</th>
                  ${data.heatmap.subjects.map((s) => `<th class="text-center">${UI.esc(s)}</th>`).join("")}
                </tr>
              </thead>
              <tbody>
                ${data.heatmap.rows.map((r) => `
                  <tr>
                    <td><strong>${UI.esc(r.grade)}</strong></td>
                    ${data.heatmap.subjects.map((s) => {
                      const v = r.values[s];
                      return `<td class="heatmap-cell ${UI.heatClass(v)}">${v !== null && v !== undefined ? `${v}%` : "—"}</td>`;
                    }).join("")}
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="grid grid-main-side mt-18">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Top Faculty Training Triggers</h3>
              <p class="card-subtitle">Classes where many learners struggle with the same subject and topic.</p>
            </div>
            <button class="btn btn-soft btn-sm" onclick="App.navigate('faculty')">Manage All (${k.faculty_alert_count})</button>
          </div>
          <div class="alert-list">
            ${data.faculty_alerts_preview.length
              ? data.faculty_alerts_preview.map((a) => `
                <div class="alert-card ${a.priority === "Critical" ? "high" : ""}">
                  <div class="alert-card-top">
                    <div>
                      <div class="alert-card-title">${UI.esc(a.school_name)} · ${UI.esc(a.grade)} — ${UI.esc(a.subject)} ${UI.riskBadge(a.priority)}</div>
                      <div class="alert-card-meta">Topic: <b>${UI.esc(a.topic)}</b> · ${UI.esc(a.region)}</div>
                    </div>
                    <div class="text-right">
                      <div style="font-weight:800;color:#b91c1c;">${a.struggling_pct}% struggling</div>
                      <div class="muted" style="font-size:11.5px;">${a.avg_score}% class avg</div>
                    </div>
                  </div>
                  <div style="font-size:12.5px;color:#475569;">Recommended: <b>${UI.esc(a.recommended_module)}</b></div>
                </div>
              `).join("")
              : `<div class="empty-state"><p>No systemic class-wide alerts detected under current filters.</p></div>`}
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Equity &amp; Data Completeness</h3>
              <p class="card-subtitle">${hasGender ? "Performance disaggregated by recorded gender field." : "Optional demographic breakdown"}</p>
            </div>
          </div>
          ${hasGender
            ? `<div class="chart-box short"><canvas id="ch-admin-gender"></canvas></div>`
            : `<div class="info-banner" style="margin-bottom:12px;"><div><strong>Gender field not present</strong>This dataset does not include a gender column, so EDULERT does not display fabricated demographic splits.</div></div>`}
          <div style="margin-top:12px;padding:12px;border-radius:10px;background:#f8fafc;border:1px solid #e2e8f0;font-size:12.5px;">
            <strong style="color:#111214;">Active Data Quality &amp; Completeness (${data.data_completeness?.overall_pct ?? 0}% core)</strong>
            <div style="display:flex;justify-content:space-between;margin-top:6px;margin-bottom:8px;">
              <span>Quality Score: <b>${data.dataset.quality_score}/100</b></span>
              <span>Attendance field: <b>${data.schema_flags.has_attendance ? "Present" : "Not provided (never invented)"}</b></span>
            </div>
            <div class="completeness-list">
              ${(data.data_completeness?.fields || []).slice(0, 6).map((f) => `
                <div class="comp-row" style="grid-template-columns:115px 1fr 42px;font-size:11.5px;">
                  <span>${UI.esc(f.label)}</span>
                  <div class="comp-track"><div class="comp-fill ${f.status}" style="width:${f.pct}%"></div></div>
                  <span class="text-right" style="font-weight:700;">${f.pct === 0 ? "—" : `${f.pct}%`}</span>
                </div>
              `).join("")}
            </div>
          </div>
          ${data.equity_insights?.has_signal ? `
            <div class="equity-note-box">
              <strong>Fairness &amp; Equity Check:</strong>
              <ul style="margin:5px 0 0;padding-left:16px;line-height:1.45;">
                ${data.equity_insights.notes.map((n) => `<li>${UI.esc(n)}</li>`).join("")}
              </ul>
            </div>
          ` : ""}
          <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn btn-primary btn-sm" onclick="App.navigate('simulator')">Open What-If Simulator</button>
            <button class="btn btn-outline btn-sm" onclick="App.navigate('regions')">Drill Down Regions</button>
          </div>
        </div>
      </div>
    `;

    if (hasTrend) {
      Charts.renderTrendLine("ch-admin-trend", data.trend_series, { showProficiency: true, minY: 20 });
    }
    if (hasRegions) {
      Charts.renderGroupedBars(
        "ch-admin-region",
        data.region_stats.map((r) => r.region),
        [
          { label: "Average Score %", data: data.region_stats.map((r) => r.avg_score), backgroundColor: "#2563eb", borderRadius: 6 },
          { label: "Proficiency %", data: data.region_stats.map((r) => r.proficiency_rate), backgroundColor: "#0d9488", borderRadius: 6 },
        ]
      );
    } else {
      Charts.renderRiskDoughnut("ch-admin-region", k.high_risk_count, k.watchlist_count, k.on_track_count);
    }
    Charts.renderHorizontalBars(
      "ch-admin-subjects",
      data.subject_stats.map((s) => s.subject),
      data.subject_stats.map((s) => s.avg_score),
      { label: "Avg Score" }
    );
    if (hasGender) {
      Charts.renderGroupedBars(
        "ch-admin-gender",
        data.gender_stats.map((g) => g.gender),
        [
          { label: "Avg Score %", data: data.gender_stats.map((g) => g.avg_score), backgroundColor: "#4f46e5", borderRadius: 6 },
          { label: "Proficiency %", data: data.gender_stats.map((g) => g.proficiency_rate), backgroundColor: "#0d9488", borderRadius: 6 },
        ]
      );
    }
  }

  async function renderRegions(container, state) {
    UI.loading(container);
    const qs = UI.queryString(state.filters);
    const data = await API.get(`/api/dashboard/summary${qs}`);
    if (data.empty) {
      container.innerHTML = `<div class="card empty-state"><h3>No matching records</h3></div>`;
      return;
    }

    container.innerHTML = `
      <div class="grid grid-2">
        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">School Comparison</h3><p class="card-subtitle">Average assessment scores across schools</p></div>
          </div>
          ${data.school_stats?.length
            ? `<div class="chart-box tall"><canvas id="ch-reg-schools"></canvas></div>`
            : `<div class="empty-state"><p>No school identifiers in active dataset.</p></div>`}
        </div>
        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">Regional Breakdown</h3><p class="card-subtitle">Average score vs. struggling share</p></div>
          </div>
          ${data.region_stats?.length
            ? `<div class="chart-box tall"><canvas id="ch-reg-areas"></canvas></div>`
            : `<div class="empty-state"><p>No region/district column mapped in active dataset.</p></div>`}
        </div>
      </div>

      <div class="card mt-18">
        <div class="card-header">
          <div><h3 class="card-title">School Performance Table</h3><p class="card-subtitle">Sorted from highest to lowest average score</p></div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr><th>School</th><th>Region</th><th>Avg Score</th><th>Proficiency</th><th>Struggling %</th><th>Learners</th><th>Records</th></tr>
            </thead>
            <tbody>
              ${data.school_stats.length ? data.school_stats.map((s) => `
                <tr>
                  <td><strong>${UI.esc(s.school_name)}</strong><div class="muted" style="font-size:11px;">${UI.esc(s.school_id)}</div></td>
                  <td>${UI.esc(s.region)}</td>
                  <td><strong>${s.avg_score}%</strong></td>
                  <td>${s.proficiency_rate}%</td>
                  <td><span class="badge ${s.struggling_pct >= 40 ? "badge-high" : s.struggling_pct >= 25 ? "badge-watch" : "badge-ok"}">${s.struggling_pct}%</span></td>
                  <td>${s.students ?? "—"}</td>
                  <td>${s.count.toLocaleString()}</td>
                </tr>
              `).join("") : `<tr><td colspan="7" class="text-center muted" style="padding:20px;">No school identifiers present in the active dataset.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>

      <div class="card mt-18">
        <div class="card-header">
          <div><h3 class="card-title">Weakest Topics Across Filtered Scope</h3><p class="card-subtitle">Lowest-performing curriculum areas</p></div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Subject</th><th>Topic / Competency</th><th>Avg Score</th><th>Below Proficiency</th><th>Assessments</th></tr></thead>
            <tbody>
              ${data.weak_topics.length ? data.weak_topics.map((t) => `
                <tr>
                  <td>${UI.esc(t.subject)}</td>
                  <td><strong>${UI.esc(t.topic)}</strong></td>
                  <td><strong>${t.avg_score}%</strong></td>
                  <td><span class="badge ${t.struggling_pct >= 45 ? "badge-high" : "badge-watch"}">${t.struggling_pct}%</span></td>
                  <td>${t.count}</td>
                </tr>
              `).join("") : `<tr><td colspan="5" class="text-center muted" style="padding:20px;">No topic breakdown available for the current filters.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;

    if (data.school_stats?.length) {
      Charts.renderHorizontalBars(
        "ch-reg-schools",
        data.school_stats.map((s) => s.school_name),
        data.school_stats.map((s) => s.avg_score),
        { label: "Avg Score" }
      );
    }
    if (data.region_stats?.length) {
      Charts.renderGroupedBars(
        "ch-reg-areas",
        data.region_stats.map((r) => r.region),
        [
          { label: "Average Score %", data: data.region_stats.map((r) => r.avg_score), backgroundColor: "#2563eb", borderRadius: 6 },
          { label: "Struggling %", data: data.region_stats.map((r) => r.struggling_pct), backgroundColor: "#dc2626", borderRadius: 6 },
        ]
      );
    }
  }

  async function renderFaculty(container, state) {
    UI.loading(container);
    const trigger = state.facultyTrigger || 45;
    const qs = UI.queryString({ ...state.filters, struggling_pct_trigger: trigger });
    const data = await API.get(`/api/faculty-alerts${qs}`);
    const alerts = data.alerts || [];
    facultyAlertCache = alerts;
    const plans = data.training_plans || [];
    trainingPlanCache = {};
    plans.forEach((p) => { trainingPlanCache[p.id] = p; });

    container.innerHTML = `
      <div class="info-banner">
        <div>
          <strong>Systemic Class-Wide Gap vs. Individual Tutoring</strong>
          When a large share of students in the <i>same class</i> struggle with the <i>same topic</i>, the issue often reflects pacing, curriculum alignment, or instructional method — not just individual effort. Adjust the trigger threshold below to inspect recommended faculty workshops.
        </div>
        <button class="btn btn-outline btn-sm" onclick="API.download('/api/export/faculty-alerts', 'edulert_faculty_alerts.csv')">Export CSV</button>
      </div>

      <div class="card mb-14">
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:14px;">
          <div>
            <strong>Detection Threshold: ≥ <span id="fac-thresh-val">${trigger}%</span> of class scoring below 50%</strong>
            <div class="muted">Lower the slider to spot emerging gaps earlier; raise it to focus on urgent bottlenecks.</div>
          </div>
          <div style="display:flex;align-items:center;gap:10px;min-width:240px;">
            <span class="muted">30%</span>
            <input type="range" id="fac-thresh-slider" min="30" max="75" step="5" value="${trigger}" style="flex:1;accent-color:#2563eb;" />
            <span class="muted">75%</span>
          </div>
        </div>
      </div>

      <div class="alert-list">
        ${alerts.length ? alerts.map((a, idx) => `
          <div class="alert-card ${a.priority === "Critical" ? "high" : ""}">
            <div class="alert-card-top">
              <div>
                <div class="alert-card-title">${UI.esc(a.school_name)} · ${UI.esc(a.grade)} — ${UI.esc(a.subject)}: ${UI.esc(a.topic)} &nbsp;${UI.riskBadge(a.priority)} ${a.training_plan ? UI.statusBadge(a.training_plan.status) : ""}</div>
                <div class="alert-card-meta">${UI.esc(a.region)} · ${a.struggling_count} of ${a.learner_count} learners struggling · Average: ${a.avg_score}%</div>
              </div>
              <div class="text-right">
                <div style="font-family:var(--font-display);font-size:20px;font-weight:800;color:#b91c1c;">${a.struggling_pct}%</div>
                <div class="muted" style="font-size:11px;">below proficiency</div>
              </div>
            </div>
            <p style="font-size:13px;color:#334155;margin:6px 0;">${UI.esc(a.explanation)} ${a.trend_note ? `<i>${UI.esc(a.trend_note)}</i>` : ""}</p>
            <div style="padding:9px 12px;border-radius:8px;background:#eef2ff;border:1px solid #c7d2fe;font-size:12.5px;color:#312e81;">
              <strong>Recommended Faculty Training:</strong> ${UI.esc(a.recommended_module)}
            </div>
            <div class="alert-actions">
              ${a.training_plan
                ? `<span class="badge badge-progress">Workshop Plan Active${a.training_plan.scheduled_date ? ` (${UI.esc(a.training_plan.scheduled_date)})` : ""}</span>`
                : `<button class="btn btn-primary btn-sm" onclick="AdminViews.openScheduleByIndex(${idx})">Schedule Faculty Workshop</button>`}
            </div>
          </div>
        `).join("") : `<div class="card empty-state"><h3>No class-wide alerts at ≥${trigger}% threshold</h3><p>All classes are performing better than this trigger threshold. Lower the slider to inspect milder gaps.</p></div>`}
      </div>

      <div class="card mt-18">
        <div class="card-header">
          <div>
            <h3 class="card-title">Scheduled &amp; Tracked Faculty Training Plans</h3>
            <p class="card-subtitle">Monitor workshop progress across schools.</p>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>School &amp; Class</th><th>Subject / Topic</th><th>Workshop Module</th><th>Status</th><th>Date</th><th class="text-right">Action</th></tr></thead>
            <tbody>
              ${plans.length ? plans.map((p) => `
                <tr>
                  <td><strong>${UI.esc(p.school_name || p.school_id)}</strong><div class="muted" style="font-size:11.5px;">${UI.esc(p.grade)} · ${UI.esc(p.region || "")}</div></td>
                  <td>${UI.esc(p.subject)}<div class="muted" style="font-size:11.5px;">${UI.esc(p.topic)}</div></td>
                  <td style="max-width:260px;">${UI.esc(p.recommended_module)}</td>
                  <td>${UI.statusBadge(p.status)}</td>
                  <td>${UI.esc(p.scheduled_date || "TBD")}</td>
                  <td class="text-right" style="white-space:nowrap;">
                    <button class="btn btn-soft btn-sm" onclick="AdminViews.openEditTrainingById(${p.id})">Edit</button>
                    ${p.status !== "completed" ? `<button class="btn btn-teal btn-sm" onclick="AdminViews.markTrainingStatus(${p.id}, 'completed')">Mark Done</button>` : ""}
                    <button class="btn btn-danger-outline btn-sm" onclick="AdminViews.deleteTraining(${p.id})">Remove</button>
                  </td>
                </tr>
              `).join("") : `<tr><td colspan="6" class="text-center muted" style="padding:24px;">No workshops scheduled yet.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;

    const slider = document.getElementById("fac-thresh-slider");
    slider.addEventListener("input", () => {
      document.getElementById("fac-thresh-val").textContent = `${slider.value}%`;
    });
    slider.addEventListener("change", () => {
      state.facultyTrigger = Number(slider.value);
      renderFaculty(container, state);
    });
  }

  function openScheduleTrainingModal(alert) {
    UI.openModal("Schedule Faculty Training Workshop", `
      <form id="modal-ft-form" class="form-stack">
        <div style="padding:10px 12px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;font-size:13px;">
          <strong>${UI.esc(alert.school_name)} · ${UI.esc(alert.grade)}</strong> — ${UI.esc(alert.subject)} (${UI.esc(alert.topic)})
          <div class="muted">${alert.struggling_pct}% struggling · Avg ${alert.avg_score}%</div>
        </div>
        <div class="field">
          <label>Recommended Workshop Module</label>
          <input name="recommended_module" required value="${UI.esc(alert.recommended_module)}" />
        </div>
        <div class="form-grid-2">
          <div class="field">
            <label>Scheduled Date</label>
            <input name="scheduled_date" type="date" value="${defaultFutureDate(14)}" />
          </div>
          <div class="field">
            <label>Status</label>
            <select name="status">
              <option value="scheduled">Scheduled</option>
              <option value="in_progress">In Progress</option>
              <option value="completed">Completed</option>
            </select>
          </div>
        </div>
        <div class="field">
          <label>Facilitator / Mentor Team</label>
          <input name="facilitator" placeholder="e.g., District Curriculum Coach" />
        </div>
        <div class="field">
          <label>Notes</label>
          <textarea name="notes" rows="2" placeholder="Goals, co-teaching schedule, or materials..."></textarea>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-outline" onclick="UI.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Schedule Workshop</button>
        </div>
      </form>
    `);
    document.getElementById("modal-ft-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        await API.post("/api/faculty-training", {
          school_id: alert.school_id,
          school_name: alert.school_name,
          region: alert.region,
          grade: alert.grade,
          subject: alert.subject,
          topic: alert.topic,
          struggling_pct: alert.struggling_pct,
          learner_count: alert.learner_count,
          avg_score: alert.avg_score,
          recommended_module: fd.get("recommended_module"),
          priority: alert.priority,
          status: fd.get("status"),
          scheduled_date: fd.get("scheduled_date") || null,
          facilitator: fd.get("facilitator") || "",
          notes: fd.get("notes") || "",
        });
        UI.closeModal();
        UI.toast("Faculty training workshop scheduled.", "success");
        App.refresh();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });
  }

  function openEditTrainingModal(plan) {
    UI.openModal("Edit / Reschedule Training Plan", `
      <form id="modal-ft-edit-form" class="form-stack">
        <div style="padding:10px 12px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;font-size:13px;">
          <strong>${UI.esc(plan.school_name || plan.school_id || "")} · ${UI.esc(plan.grade || "")}</strong> — ${UI.esc(plan.subject || "")} (${UI.esc(plan.topic || "")})
          <div class="muted">${UI.esc(plan.recommended_module)}</div>
        </div>
        <div class="form-grid-2">
          <div class="field">
            <label>Scheduled Date</label>
            <input name="scheduled_date" type="date" value="${UI.esc(plan.scheduled_date || defaultFutureDate(14))}" />
          </div>
          <div class="field">
            <label>Status</label>
            <select name="status">
              <option value="recommended" ${plan.status === "recommended" ? "selected" : ""}>Recommended</option>
              <option value="scheduled" ${plan.status === "scheduled" ? "selected" : ""}>Scheduled</option>
              <option value="in_progress" ${plan.status === "in_progress" ? "selected" : ""}>In Progress</option>
              <option value="completed" ${plan.status === "completed" ? "selected" : ""}>Completed</option>
            </select>
          </div>
        </div>
        <div class="field">
          <label>Facilitator / Mentor Team</label>
          <input name="facilitator" value="${UI.esc(plan.facilitator || "")}" placeholder="e.g., District Curriculum Coach" />
        </div>
        <div class="field">
          <label>Notes</label>
          <textarea name="notes" rows="2">${UI.esc(plan.notes || "")}</textarea>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-outline" onclick="UI.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Save Changes</button>
        </div>
      </form>
    `);
    document.getElementById("modal-ft-edit-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        await API.patch(`/api/faculty-training/${plan.id}`, {
          scheduled_date: fd.get("scheduled_date") || null,
          status: fd.get("status"),
          facilitator: fd.get("facilitator") || "",
          notes: fd.get("notes") || "",
        });
        UI.closeModal();
        UI.toast("Training plan updated.", "success");
        App.refresh();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });
  }

  async function markTrainingStatus(id, status) {
    try {
      await API.patch(`/api/faculty-training/${id}`, { status });
      UI.toast("Training plan updated.", "success");
      App.refresh();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  async function deleteTraining(id) {
    if (!confirm("Remove this training plan?")) return;
    try {
      await API.del(`/api/faculty-training/${id}`);
      UI.toast("Training plan removed.", "success");
      App.refresh();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  async function renderInterventionsMonitor(container) {
    UI.loading(container);
    const data = await API.get("/api/interventions");
    const list = data.interventions || [];
    adminInterventionCache = {};
    list.forEach((it) => { adminInterventionCache[it.id] = it; });
    const st = data.stats || {};

    container.innerHTML = `
      <div class="grid grid-kpi mb-14">
        <div class="kpi-card">
          <div class="kpi-label">Logged Interventions</div>
          <div class="kpi-value">${st.total || 0}</div>
          <div class="kpi-meta"><span>${st.in_progress || 0} active · ${st.planned || 0} planned</span></div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-label">Measured Outcomes</div>
          <div class="kpi-value">${st.measured_count || 0}</div>
          <div class="kpi-meta"><span>${st.completed || 0} completed</span></div>
        </div>
        <div class="kpi-card indigo">
          <div class="kpi-label">Average Score Gain</div>
          <div class="kpi-value">${st.avg_gain !== null && st.avg_gain !== undefined ? `+${st.avg_gain}` : "—"} <span style="font-size:15px;">pts</span></div>
          <div class="kpi-meta"><span>Baseline → Follow-up</span></div>
        </div>
        <div class="kpi-card amber">
          <div class="kpi-label">Success Rate</div>
          <div class="kpi-value">${st.improved_pct !== null && st.improved_pct !== undefined ? `${st.improved_pct}%` : "—"}</div>
          <div class="kpi-meta"><span>Interventions with + gain</span></div>
        </div>
      </div>

      <div class="grid grid-main-side">
        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">Effectiveness by Strategy Type</h3><p class="card-subtitle">Compare which teaching interventions deliver the strongest gains</p></div>
          </div>
          ${st.strategy_stats?.length
            ? `<div class="chart-box short"><canvas id="ch-admin-strategy"></canvas></div>`
            : `<div class="empty-state"><p>Complete follow-up scores to view strategy impact.</p></div>`}
        </div>
        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">Strategy Benchmarks</h3><p class="card-subtitle">Measured pre- to post-intervention gains</p></div>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Strategy</th><th>Count</th><th>Avg Gain</th><th>% Improved</th></tr></thead>
              <tbody>
                ${st.strategy_stats?.length ? st.strategy_stats.map((s) => `
                  <tr>
                    <td><strong>${UI.esc(s.strategy_type)}</strong></td>
                    <td>${s.count}</td>
                    <td>${UI.trendPill(s.avg_gain)}</td>
                    <td>${s.positive_pct}%</td>
                  </tr>
                `).join("") : `<tr><td colspan="4" class="muted text-center">No measured outcomes yet.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="card mt-18">
        <div class="card-header">
          <div><h3 class="card-title">All Recorded Interventions</h3><p class="card-subtitle">Cross-school log of teacher support actions</p></div>
          <div style="display:flex;gap:8px;">
            <button class="btn btn-outline btn-sm" onclick="API.download('/api/export/interventions', 'edulert_interventions.csv')">Export CSV</button>
            <button class="btn btn-primary btn-sm" onclick="TeacherViews.openNewInterventionModal({})">+ Log Intervention</button>
          </div>
        </div>
        <div class="toolbar">
          <div class="chip-row" id="admin-int-chips">
            <button class="chip active" data-st="all">All (${list.length})</button>
            <button class="chip" data-st="planned">Planned (${st.planned || 0})</button>
            <button class="chip" data-st="in_progress">In Progress (${st.in_progress || 0})</button>
            <button class="chip" data-st="completed">Completed (${st.completed || 0})</button>
          </div>
          <input type="search" id="admin-int-search" class="search-input" placeholder="Search target, school, subject, or teacher..." />
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Target</th><th>Activity</th><th>School / Subject</th><th>Teacher</th><th>Status</th><th>Baseline → Follow-up</th><th>Gain</th><th class="text-right">Actions</th></tr></thead>
            <tbody id="admin-int-tbody"></tbody>
          </table>
        </div>
      </div>
    `;

    let selStatus = "all";
    const drawIntRows = () => {
      const q = (document.getElementById("admin-int-search").value || "").trim().toLowerCase();
      const filtered = list.filter((it) => {
        if (selStatus !== "all" && it.status !== selStatus) return false;
        if (!q) return true;
        return [it.target_label, it.activity_title, it.strategy_type, it.school_id, it.subject, it.topic, it.assigned_by]
          .some((v) => String(v || "").toLowerCase().includes(q));
      });
      const tb = document.getElementById("admin-int-tbody");
      tb.innerHTML = filtered.length ? filtered.map((it) => `
        <tr>
          <td><strong>${UI.esc(it.target_label)}</strong></td>
          <td>${UI.esc(it.activity_title)}<div class="muted" style="font-size:11.5px;">${UI.esc(it.strategy_type)}</div></td>
          <td>${UI.esc(it.school_id || "—")} · ${UI.esc(it.subject || "—")}<div class="muted" style="font-size:11.5px;">${UI.esc(it.topic || "")}</div></td>
          <td>${UI.esc(it.assigned_by)}</td>
          <td>${UI.statusBadge(it.status)}</td>
          <td>${it.baseline_score ?? "—"}% → ${it.followup_score !== null ? `<b>${it.followup_score}%</b>` : "Pending"}</td>
          <td>${it.gain !== null ? UI.trendPill(it.gain) : "—"}</td>
          <td class="text-right" style="white-space:nowrap;">
            <button class="btn btn-soft btn-sm" onclick="AdminViews.openAdminFollowupById(${it.id})">Update</button>
            <button class="btn btn-danger-outline btn-sm" onclick="TeacherViews.deleteIntervention(${it.id})">Delete</button>
          </td>
        </tr>
      `).join("") : `<tr><td colspan="8" class="text-center muted" style="padding:20px;">No matching interventions found.</td></tr>`;
    };
    drawIntRows();
    document.querySelectorAll("#admin-int-chips .chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#admin-int-chips .chip").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        selStatus = btn.dataset.st;
        drawIntRows();
      });
    });
    document.getElementById("admin-int-search").addEventListener("input", drawIntRows);

    if (st.strategy_stats?.length) {
      Charts.renderHorizontalBars(
        "ch-admin-strategy",
        st.strategy_stats.map((s) => s.strategy_type),
        st.strategy_stats.map((s) => s.avg_gain),
        { label: "Avg Gain", unit: " pts", maxX: 30, color: "#0d9488" }
      );
    }
  }

  async function renderSimulator(container, state) {
    UI.loading(container);
    const [filtData, snapData] = await Promise.all([
      API.get("/api/dashboard/filters"),
      API.get("/api/simulator/snapshots"),
    ]);
    const opts = filtData.options || {};
    let currentParams = {
      region: "all",
      grade: "all",
      subject: "all",
      proficiency_threshold: 50,
      tutoring_hours: 2.0,
      remedial_coverage: 60,
      faculty_training_adoption: 50,
      extra_checkins: 1,
    };
    let latestResult = null;

    container.innerHTML = `
      <div class="info-banner">
        <div>
          <strong>What-If Education Simulator — Analytical Projection</strong>
          Explore how targeted tutoring, remedial coverage, faculty training, and extra formative check-ins could lift learning outcomes grounded in the active dataset's real baseline. All results are clearly labeled model estimates using diminishing-returns math.
        </div>
      </div>

      <div class="grid grid-side-main">
        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">Scenario Controls</h3><p class="card-subtitle">Adjust levers or pick a quick preset below.</p></div>
          </div>

          <div class="chip-row mb-14">
            <button class="chip" id="preset-balanced">Balanced Boost</button>
            <button class="chip" id="preset-remedial">Urgent Remedial</button>
            <button class="chip" id="preset-faculty">Faculty Excellence</button>
          </div>

          <div class="form-grid-2 mb-14">
            <div class="field">
              <label>Region Scope</label>
              <select id="sim-region">
                <option value="all">All Regions</option>
                ${(opts.regions || []).map((r) => `<option value="${UI.esc(r)}">${UI.esc(r)}</option>`).join("")}
              </select>
            </div>
            <div class="field">
              <label>Grade Scope</label>
              <select id="sim-grade">
                <option value="all">All Grades</option>
                ${(opts.grades || []).map((g) => `<option value="${UI.esc(g)}">${UI.esc(g)}</option>`).join("")}
              </select>
            </div>
          </div>
          <div class="form-grid-2 mb-14">
            <div class="field">
              <label>Subject Scope</label>
              <select id="sim-subject">
                <option value="all">All Subjects</option>
                ${(opts.subjects || []).map((s) => `<option value="${UI.esc(s)}">${UI.esc(s)}</option>`).join("")}
              </select>
            </div>
            <div class="field">
              <label>Competency / Topic</label>
              <select id="sim-topic">
                <option value="all">All Competencies</option>
                ${(opts.topics || []).map((t) => `<option value="${UI.esc(t)}">${UI.esc(t)}</option>`).join("")}
              </select>
            </div>
          </div>

          <div class="sim-slider-group">
            <div class="sim-slider-head"><label>Additional Teaching Sessions / Week</label><span class="sim-slider-val" id="val-tutor">2.0</span></div>
            <input type="range" id="sim-tutor" min="0" max="8" step="0.5" value="2" />
            <div class="sim-slider-hint">Extra guided sessions per week for learners below proficiency.</div>
          </div>

          <div class="sim-slider-group">
            <div class="sim-slider-head"><label>Resource Allocation Level</label><span class="sim-slider-val" id="val-res">50%</span></div>
            <input type="range" id="sim-res" min="0" max="100" step="5" value="50" />
            <div class="sim-slider-hint">Learning materials, visual kits, and structured practice sets.</div>
          </div>

          <div class="sim-slider-group">
            <div class="sim-slider-head"><label>Intervention Coverage (High-Risk)</label><span class="sim-slider-val" id="val-cov">60%</span></div>
            <input type="range" id="sim-cov" min="0" max="100" step="5" value="60" />
            <div class="sim-slider-hint">Share of struggling learners reached by structured remedial plans.</div>
          </div>

          <div class="sim-slider-group">
            <div class="sim-slider-head"><label>Faculty Training Coverage</label><span class="sim-slider-val" id="val-fac">50%</span></div>
            <input type="range" id="sim-fac" min="0" max="100" step="5" value="50" />
            <div class="sim-slider-hint">Supports systemic weak competencies across classrooms.</div>
          </div>

          <div class="sim-slider-group">
            <div class="sim-slider-head"><label>Extra Formative Check-ins / Term</label><span class="sim-slider-val" id="val-chk">1</span></div>
            <input type="range" id="sim-chk" min="0" max="3" step="1" value="1" />
            <div class="sim-slider-hint">Low-stakes quizzes enabling earlier feedback before exams.</div>
          </div>

          <details style="margin:12px 0;padding:10px 12px;border:1px solid #cbd5e1;border-radius:10px;background:#f8fafc;">
            <summary style="font-weight:700;font-size:12.5px;cursor:pointer;color:#16324f;">Edit Hypothetical Effect Assumptions</summary>
            <div class="muted" style="font-size:11.5px;margin:6px 0 10px;">These are transparent, editable assumption ceilings (pts) — NOT proven causal constants.</div>
            <div class="form-grid-2">
              <div class="field"><label>Max Session Effect (pts)</label><input type="number" id="as-session" min="0" max="18" step="0.5" value="8.5" /></div>
              <div class="field"><label>Max Resource Effect (pts)</label><input type="number" id="as-resource" min="0" max="14" step="0.5" value="4.0" /></div>
              <div class="field"><label>Max Faculty Effect (pts)</label><input type="number" id="as-faculty" min="0" max="18" step="0.5" value="6.5" /></div>
              <div class="field"><label>Max Check-in Effect (pts)</label><input type="number" id="as-checkin" min="0" max="12" step="0.5" value="3.2" /></div>
            </div>
          </details>

          <div style="display:flex;gap:8px;margin-top:8px;">
            <button class="btn btn-primary btn-block" id="btn-sim-save">Save Scenario Snapshot</button>
          </div>
        </div>

        <div style="display:flex;flex-direction:column;gap:18px;">
          <div class="grid grid-kpi">
            <div class="kpi-card">
              <div class="kpi-label">Projected Average</div>
              <div class="kpi-value" id="sim-kpi-avg">—</div>
              <div class="kpi-meta" id="sim-kpi-avg-d">Baseline → Projected</div>
            </div>
            <div class="kpi-card teal">
              <div class="kpi-label">Proficiency Rate</div>
              <div class="kpi-value" id="sim-kpi-prof">—</div>
              <div class="kpi-meta" id="sim-kpi-prof-d"></div>
            </div>
            <div class="kpi-card red">
              <div class="kpi-label">High-Risk Reduction</div>
              <div class="kpi-value" id="sim-kpi-risk">—</div>
              <div class="kpi-meta" id="sim-kpi-risk-d"></div>
            </div>
            <div class="kpi-card indigo">
              <div class="kpi-label">Resource / Effort Tier</div>
              <div class="kpi-value sm" id="sim-kpi-tier">—</div>
              <div class="kpi-meta" id="sim-kpi-lifted"></div>
            </div>
          </div>

          <div class="sim-summary-box" id="sim-summary-text">Adjust sliders to calculate projected impact...</div>

          <div class="grid grid-2">
            <div class="card">
              <h4 class="card-title mb-14">Baseline vs. Projected Distribution (%)</h4>
              <div class="chart-box short"><canvas id="ch-sim-bands"></canvas></div>
            </div>
            <div class="card">
              <h4 class="card-title mb-14">Subject-Wise Projected Uplift</h4>
              <div class="chart-box short"><canvas id="ch-sim-subjects"></canvas></div>
            </div>
          </div>

          <div class="card">
            <div class="card-header">
              <div><h3 class="card-title">Saved Scenario Snapshots</h3><p class="card-subtitle">Compare options side by side</p></div>
            </div>
            <div class="table-wrap" id="sim-snapshots-wrap">
              ${renderSnapshotsTable(snapData.snapshots || [])}
            </div>
          </div>
        </div>
      </div>
    `;

    function renderSnapshotsTable(snaps) {
      if (!snaps.length) return `<div class="muted" style="padding:10px 0;">No saved scenarios yet. Save one to compare options.</div>`;
      return `
        <table class="data-table">
          <thead><tr><th>Scenario</th><th>Effort Tier</th><th>Projected Avg</th><th>Gain</th><th>Proficiency</th><th></th></tr></thead>
          <tbody>
            ${snaps.map((s) => `
              <tr>
                <td><strong>${UI.esc(s.name)}</strong><div class="muted" style="font-size:11px;">${UI.fmtDate(s.created_at)}</div></td>
                <td><span class="badge badge-neutral">${UI.esc(s.results?.effort_tier || "—")}</span></td>
                <td><strong>${s.results?.projected?.avg_score ?? "—"}%</strong></td>
                <td>${UI.trendPill(s.results?.deltas?.avg_score_gain ?? 0)}</td>
                <td>${s.results?.projected?.proficiency_rate ?? "—"}%</td>
                <td class="text-right"><button class="btn btn-danger-outline btn-sm" onclick="AdminViews.deleteSnapshot(${s.id})">Delete</button></td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      `;
    }

    async function runSim() {
      currentParams = {
        scenario_name: document.getElementById("sim-topic").value !== "all" ? `Competency Focus: ${document.getElementById("sim-topic").value}` : "Custom Scenario",
        region: document.getElementById("sim-region").value,
        grade: document.getElementById("sim-grade").value,
        subject: document.getElementById("sim-subject").value,
        topic: document.getElementById("sim-topic").value,
        proficiency_threshold: 50,
        tutoring_hours: Number(document.getElementById("sim-tutor").value),
        resource_allocation: Number(document.getElementById("sim-res").value),
        remedial_coverage: Number(document.getElementById("sim-cov").value),
        faculty_training_adoption: Number(document.getElementById("sim-fac").value),
        extra_checkins: Number(document.getElementById("sim-chk").value),
        assumed_session_effect: Number(document.getElementById("as-session").value),
        assumed_resource_effect: Number(document.getElementById("as-resource").value),
        assumed_faculty_effect: Number(document.getElementById("as-faculty").value),
        assumed_checkin_effect: Number(document.getElementById("as-checkin").value),
      };
      document.getElementById("val-tutor").textContent = `${currentParams.tutoring_hours.toFixed(1)}`;
      document.getElementById("val-res").textContent = `${currentParams.resource_allocation}%`;
      document.getElementById("val-cov").textContent = `${currentParams.remedial_coverage}%`;
      document.getElementById("val-fac").textContent = `${currentParams.faculty_training_adoption}%`;
      document.getElementById("val-chk").textContent = `${currentParams.extra_checkins}`;

      try {
        const res = await API.post("/api/simulator/run", currentParams);
        if (res.empty) {
          document.getElementById("sim-summary-text").textContent = res.message;
          return;
        }
        latestResult = res;
        document.getElementById("sim-kpi-avg").textContent = `${res.projected.avg_score}%`;
        document.getElementById("sim-kpi-avg-d").innerHTML = `From ${res.baseline.avg_score}% ${UI.trendPill(res.deltas.avg_score_gain)}`;
        document.getElementById("sim-kpi-prof").textContent = `${res.projected.proficiency_rate}%`;
        document.getElementById("sim-kpi-prof-d").innerHTML = `From ${res.baseline.proficiency_rate}% ${UI.trendPill(res.deltas.proficiency_gain, "%")}`;
        document.getElementById("sim-kpi-risk").textContent = `-${res.deltas.risk_reduction}%`;
        document.getElementById("sim-kpi-risk-d").textContent = `${res.baseline.high_risk_pct}% → ${res.projected.high_risk_pct}%`;
        document.getElementById("sim-kpi-tier").textContent = res.effort_tier;
        document.getElementById("sim-kpi-lifted").textContent = `~${res.deltas.learners_lifted} ${res.unit_label} lifted`;
        document.getElementById("sim-summary-text").innerHTML = `
          <span class="badge badge-demo" style="margin-bottom:6px;">HYPOTHETICAL ESTIMATE</span><br/>
          <strong>${UI.esc(res.summary_text)}</strong>
          <div class="muted" style="margin-top:6px;font-size:11.5px;"><b>Visible Assumptions Used:</b> Max Session +${res.assumptions_used.assumed_session_effect_max_pts} pts · Resource +${res.assumptions_used.assumed_resource_effect_max_pts} pts · Faculty +${res.assumptions_used.assumed_faculty_effect_max_pts} pts · Check-in +${res.assumptions_used.assumed_checkin_effect_max_pts} pts (diminishing returns, capped at +${res.assumptions_used.cap_max_gain_pts} pts).</div>
          <div class="muted" style="margin-top:4px;font-size:11.5px;">${UI.esc(res.disclaimer)}</div>
        `;

        Charts.renderGroupedBars(
          "ch-sim-bands",
          ["High Risk", "Watchlist", "On Track"],
          [
            { label: "Baseline %", data: [res.baseline.bands.high_risk, res.baseline.bands.watchlist, res.baseline.bands.on_track], backgroundColor: "#94a3b8", borderRadius: 5 },
            { label: "Projected %", data: [res.projected.bands.high_risk, res.projected.bands.watchlist, res.projected.bands.on_track], backgroundColor: "#0d9488", borderRadius: 5 },
          ]
        );
        Charts.renderGroupedBars(
          "ch-sim-subjects",
          res.subject_comparison.map((s) => s.subject),
          [
            { label: "Baseline", data: res.subject_comparison.map((s) => s.baseline_avg), backgroundColor: "#cbd5e1", borderRadius: 5 },
            { label: "Projected", data: res.subject_comparison.map((s) => s.projected_avg), backgroundColor: "#2563eb", borderRadius: 5 },
          ]
        );
      } catch (err) {
        UI.toast(err.message, "error");
      }
    }

    let debounceTimer = null;
    const scheduleRun = () => {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(runSim, 140);
    };
    ["sim-region", "sim-grade", "sim-subject", "sim-topic", "sim-tutor", "sim-res", "sim-cov", "sim-fac", "sim-chk", "as-session", "as-resource", "as-faculty", "as-checkin"].forEach((id) => {
      document.getElementById(id).addEventListener("input", scheduleRun);
      document.getElementById(id).addEventListener("change", scheduleRun);
    });

    const applyPreset = (t, r, c, f, k) => {
      document.getElementById("sim-tutor").value = t;
      document.getElementById("sim-res").value = r;
      document.getElementById("sim-cov").value = c;
      document.getElementById("sim-fac").value = f;
      document.getElementById("sim-chk").value = k;
      runSim();
    };
    document.getElementById("preset-balanced").addEventListener("click", () => applyPreset(2, 50, 60, 50, 1));
    document.getElementById("preset-remedial").addEventListener("click", () => applyPreset(5, 80, 90, 40, 2));
    document.getElementById("preset-faculty").addEventListener("click", () => applyPreset(1.5, 65, 45, 95, 2));

    renderSnapshotsFn = renderSnapshotsTable;

    document.getElementById("btn-sim-save").addEventListener("click", async () => {
      if (!latestResult) return;
      const name = prompt("Name this scenario snapshot:", `Scenario (${latestResult.effort_tier})`);
      if (!name) return;
      try {
        await API.post("/api/simulator/snapshots", { name, params: currentParams, results: latestResult });
        UI.toast("Scenario snapshot saved.", "success");
        const snaps = await API.get("/api/simulator/snapshots");
        document.getElementById("sim-snapshots-wrap").innerHTML = renderSnapshotsTable(snaps.snapshots || []);
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });

    runSim();
  }

  async function deleteSnapshot(id) {
    try {
      await API.del(`/api/simulator/snapshots/${id}`);
      UI.toast("Snapshot deleted.", "success");
      const wrap = document.getElementById("sim-snapshots-wrap");
      if (wrap && renderSnapshotsFn) {
        const snaps = await API.get("/api/simulator/snapshots");
        wrap.innerHTML = renderSnapshotsFn(snaps.snapshots || []);
      }
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  async function renderDatasets(container) {
    UI.loading(container);
    const data = await API.get("/api/datasets");
    const datasets = data.datasets || [];
    datasetCache = {};
    datasets.forEach((ds) => { datasetCache[ds.id] = ds; });

    container.innerHTML = `
      <div class="card mb-14">
        <div class="card-header">
          <div>
            <h3 class="card-title">Upload Assessment Dataset (CSV or Excel)</h3>
            <p class="card-subtitle">Supports flexible column layouts with optional fields. Missing student IDs, gender, or attendance are never fabricated.</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn btn-outline btn-sm" onclick="API.download('/api/datasets/sample-template', 'edulert_sample_template.csv')">Download Sample CSV Template</button>
            <button class="btn btn-danger-outline btn-sm" onclick="AdminViews.resetDemoData()">Reset Demo Data</button>
          </div>
        </div>

        <div id="upload-zone" class="upload-zone">
          <input type="file" id="dataset-file-input" accept=".csv,.xlsx,.xlsm" class="hidden" />
          <div class="upload-icon">
            <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
          </div>
          <strong style="font-size:15px;display:block;margin-bottom:4px;">Drag &amp; drop a CSV or Excel (.xlsx) file here, or click to browse</strong>
          <span class="muted">We'll preview the data, check for missing values &amp; duplicates, and let you confirm column mappings before importing.</span>
        </div>

        <div id="upload-preview-area" class="hidden mt-18"></div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Managed Datasets</h3>
            <p class="card-subtitle">Uploaded real records are always clearly separated from built-in demonstration data.</p>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr><th>Dataset Name</th><th>Source Type</th><th>Records</th><th>Quality Score</th><th>Available Fields</th><th>Status</th><th class="text-right">Actions</th></tr>
            </thead>
            <tbody>
              ${datasets.map((ds) => {
                const f = ds.schema_flags || {};
                const avail = [
                  f.has_student_id ? "Student ID" : null,
                  f.has_grade ? "Grade" : null,
                  f.has_school_id ? "School" : null,
                  f.has_region ? "Region" : null,
                  f.has_subject ? "Subject" : null,
                  f.has_topic ? "Topic" : null,
                  f.has_date ? "Dates" : null,
                  f.has_gender ? "Gender" : null,
                ].filter(Boolean);
                return `
                  <tr>
                    <td><strong>${UI.esc(ds.name)}</strong><div class="muted" style="font-size:11.5px;">${UI.esc(ds.file_name)} · ${UI.fmtDate(ds.uploaded_at)}</div></td>
                    <td><span class="badge ${ds.source_type === "uploaded" ? "badge-uploaded" : "badge-demo"}">${ds.source_type === "uploaded" ? "UPLOADED DATA" : "DEMO DATA"}</span></td>
                    <td><strong>${ds.row_count.toLocaleString()}</strong>${ds.skipped_rows ? `<div class="muted" style="font-size:11px;">${ds.skipped_rows} skipped</div>` : ""}</td>
                    <td><strong>${ds.quality_score}/100</strong></td>
                    <td style="max-width:220px;font-size:12px;color:#475569;">${avail.length ? UI.esc(avail.join(", ")) : "Marks only"}</td>
                    <td>${ds.is_active ? `<span class="badge badge-ok">Active</span>` : `<span class="badge badge-neutral">Inactive</span>`}</td>
                    <td class="text-right" style="white-space:nowrap;">
                      <button class="btn btn-outline btn-sm" onclick="AdminViews.openDatasetReportById(${ds.id})">Quality Report</button>
                      <button class="btn btn-outline btn-sm" onclick="AdminViews.openDatasetRecordsModal(${ds.id})">Records</button>
                      <button class="btn btn-outline btn-sm" onclick="API.download('/api/datasets/${ds.id}/export', 'edulert_dataset_${ds.id}.csv')">Export</button>
                      ${!ds.is_active ? `<button class="btn btn-soft btn-sm" onclick="AdminViews.activateDataset(${ds.id})">Set Active</button>` : ""}
                      ${ds.source_type !== "demo" ? `<button class="btn btn-danger-outline btn-sm" onclick="AdminViews.deleteDataset(${ds.id})">Delete</button>` : ""}
                    </td>
                  </tr>
                `;
              }).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;

    const zone = document.getElementById("upload-zone");
    const input = document.getElementById("dataset-file-input");

    zone.addEventListener("click", () => input.click());
    zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("dragover"); });
    zone.addEventListener("dragleave", () => zone.classList.remove("dragover"));
    zone.addEventListener("drop", (e) => {
      e.preventDefault();
      zone.classList.remove("dragover");
      if (e.dataTransfer.files?.length) handleFileUpload(e.dataTransfer.files[0]);
    });
    input.addEventListener("change", () => {
      if (input.files?.length) {
        handleFileUpload(input.files[0]);
        input.value = "";
      }
    });

    if (stagedPreview) renderUploadPreview(stagedPreview);
  }

  async function handleFileUpload(file) {
    const area = document.getElementById("upload-preview-area");
    area.classList.remove("hidden");
    UI.loading(area, `Inspecting '${file.name}' for quality, missing values, and column layout...`);
    const fd = new FormData();
    fd.append("file", file);
    try {
      const report = await API.upload("/api/datasets/preview", fd);
      stagedPreview = report;
      renderUploadPreview(report);
      UI.toast("File parsed — review validation report below.", "success");
    } catch (err) {
      area.innerHTML = `<div class="form-error">${UI.esc(err.message)}</div>`;
      UI.toast(err.message, "error");
    }
  }

  function renderUploadPreview(r) {
    const area = document.getElementById("upload-preview-area");
    if (!area) return;
    area.classList.remove("hidden");
    const qCls = r.quality_score >= 80 ? "" : r.quality_score >= 60 ? "mid" : "low";
    const cols = r.columns || [];

    area.innerHTML = `
      <div style="border-top:1px solid var(--border);padding-top:18px;">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:14px;margin-bottom:16px;">
          <div class="quality-ring-wrap">
            <div class="quality-score-badge ${qCls}">
              <span>${Math.round(r.quality_score)}</span>
              <span style="font-size:9px;font-weight:600;text-transform:uppercase;">Quality</span>
            </div>
            <div>
              <h4 style="font-size:16px;">Validation Report: ${UI.esc(r.file_name)}</h4>
              <div class="muted">${r.total_rows.toLocaleString()} rows · <b>${r.valid_rows ?? (r.total_rows - r.invalid_marks)} valid</b> · ${cols.length} columns · ${r.duplicate_rows} exact dups${r.key_duplicate_rows > r.duplicate_rows ? ` (${r.key_duplicate_rows} key matches)` : ""} · ${r.invalid_marks} invalid marks · ${r.out_of_range_rows} out-of-range</div>
            </div>
          </div>
          <button class="btn btn-outline btn-sm" id="btn-clear-preview">Clear Upload</button>
        </div>

        ${r.warnings?.length ? `
          <div class="info-banner amber" style="flex-direction:column;gap:5px;">
            <strong>Data Quality Warnings (${r.warnings.length})</strong>
            <ul style="margin:0;padding-left:18px;font-size:12.5px;">
              ${r.warnings.map((w) => `<li>${UI.esc(w)}</li>`).join("")}
            </ul>
          </div>
        ` : `<div class="info-banner teal"><strong>Clean dataset!</strong> No duplicates, invalid marks, or missing-value warnings detected.</div>`}

        <div class="grid grid-2 mb-14">
          <div class="card" style="background:#fafcff;">
            <h4 class="card-title">Step 1: Confirm Column Mapping</h4>
            <p class="card-subtitle mb-14">Only <b>Marks Obtained</b> is strictly required. Leave optional fields unmapped if absent.</p>
            <div class="form-grid-2">
              ${r.canonical_fields.map((f) => {
                const chosen = r.suggested_mapping?.[f.key] || "";
                return `
                  <div class="field">
                    <label>${UI.esc(f.label)} ${f.required ? `<span style="color:#dc2626;">*</span>` : `<span class="muted">(opt)</span>`}</label>
                    <select class="map-select" data-field="${UI.esc(f.key)}">
                      <option value="">— Not in file —</option>
                      ${cols.map((c) => `<option value="${UI.esc(c)}" ${c === chosen ? "selected" : ""}>${UI.esc(c)}</option>`).join("")}
                    </select>
                  </div>
                `;
              }).join("")}
            </div>
            <button class="btn btn-soft btn-sm mt-12" id="btn-revalidate">Re-Validate Mapping</button>
          </div>

          <div class="card" style="background:#fafcff;">
            <h4 class="card-title">Step 2: Missing Values Summary</h4>
            <p class="card-subtitle mb-14">Per-column completeness check</p>
            <div class="table-wrap" style="max-height:280px;overflow-y:auto;">
              <table class="data-table">
                <thead><tr><th>Column</th><th>Type</th><th>Missing</th><th>% Missing</th></tr></thead>
                <tbody>
                  ${cols.map((c) => {
                    const m = r.missing_summary?.[c] || { missing_count: 0, missing_pct: 0 };
                    const ctype = r.column_types?.[c] || "text";
                    return `<tr><td><strong>${UI.esc(c)}</strong></td><td><span class="badge badge-neutral">${UI.esc(ctype)}</span></td><td>${m.missing_count}</td><td><span class="badge ${m.missing_pct > 20 ? "badge-high" : m.missing_pct > 0 ? "badge-watch" : "badge-ok"}">${m.missing_pct}%</span></td></tr>`;
                  }).join("")}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div class="card mb-14">
          <h4 class="card-title mb-14">Step 3: Preview Uploaded Records (First ${r.preview_rows.length} Rows)</h4>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr>${cols.map((c) => `<th>${UI.esc(c)}</th>`).join("")}</tr></thead>
              <tbody>
                ${r.preview_rows.slice(0, 12).map((row) => `
                  <tr>${cols.map((c) => `<td>${row[c] === "" ? `<span class="muted" style="font-style:italic;">missing</span>` : UI.esc(row[c])}</td>`).join("")}</tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card" style="background:#f0fdfa;border-color:#99f6e4;">
          <h4 class="card-title mb-14">Step 4: Import &amp; Activate Dataset</h4>
          <div class="form-grid-2">
            <div class="field">
              <label>Dataset Display Name</label>
              <input id="commit-ds-name" value="${UI.esc(r.file_name.replace(/\.(csv|xlsx|xls)$/i, ""))}" />
            </div>
            <div class="field">
              <label>Optional Note</label>
              <input id="commit-ds-desc" placeholder="e.g., Official District Term 2 Records" />
            </div>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:18px;margin:12px 0;font-size:13px;">
            <label style="display:flex;align-items:center;gap:6px;cursor:pointer;"><input type="checkbox" id="opt-dedup" checked /> Remove duplicate rows (${r.duplicate_rows})</label>
            <label style="display:flex;align-items:center;gap:6px;cursor:pointer;"><input type="checkbox" id="opt-skip-bad" checked /> Skip rows with invalid or out-of-range marks</label>
            <label style="display:flex;align-items:center;gap:6px;cursor:pointer;"><input type="checkbox" id="opt-activate" checked /> Set as active dashboard dataset</label>
          </div>
          <button class="btn btn-teal" id="btn-commit-ds" ${r.can_import ? "" : "disabled"}>Import &amp; Validate Into EDULERT</button>
        </div>
      </div>
    `;

    const collectMapping = () => {
      const m = {};
      document.querySelectorAll(".map-select").forEach((sel) => {
        if (sel.value) m[sel.dataset.field] = sel.value;
      });
      return m;
    };

    document.getElementById("btn-clear-preview").addEventListener("click", () => {
      stagedPreview = null;
      const fi = document.getElementById("dataset-file-input");
      if (fi) fi.value = "";
      area.classList.add("hidden");
      area.innerHTML = "";
    });

    document.getElementById("btn-revalidate").addEventListener("click", async () => {
      try {
        const res = await API.post("/api/datasets/revalidate", {
          upload_id: r.upload_id,
          mapping: collectMapping(),
        });
        stagedPreview = res;
        renderUploadPreview(res);
        UI.toast("Validation report updated.", "info");
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });

    document.getElementById("btn-commit-ds").addEventListener("click", async () => {
      try {
        const res = await API.post("/api/datasets/commit", {
          upload_id: r.upload_id,
          dataset_name: document.getElementById("commit-ds-name").value || r.file_name,
          description: document.getElementById("commit-ds-desc").value || "",
          mapping: collectMapping(),
          drop_duplicates: document.getElementById("opt-dedup").checked,
          skip_invalid_rows: document.getElementById("opt-skip-bad").checked,
          activate: document.getElementById("opt-activate").checked,
        });
        stagedPreview = null;
        UI.toast(`Imported ${res.dataset.row_count} validated records!`, "success");
        await App.reloadMeta();
        App.refresh();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });
  }

  function openDatasetReportModal(ds) {
    const warnings = ds.warnings || [];
    const missEntries = Object.entries(ds.missing_summary || {});
    const mappingEntries = Object.entries(ds.column_mapping || {});
    UI.openModal(`Quality Report: ${ds.name}`, `
      <div class="form-stack">
        <div class="grid grid-3">
          <div class="kpi-card teal"><div class="kpi-label">Quality Score</div><div class="kpi-value sm">${ds.quality_score}/100</div></div>
          <div class="kpi-card"><div class="kpi-label">Stored Rows</div><div class="kpi-value sm">${ds.row_count.toLocaleString()}</div></div>
          <div class="kpi-card amber"><div class="kpi-label">Skipped / Dups</div><div class="kpi-value sm">${ds.skipped_rows || 0} / ${ds.duplicate_count || 0}</div></div>
        </div>
        <div>
          <span class="badge ${ds.source_type === "uploaded" ? "badge-uploaded" : "badge-demo"}">${ds.source_type === "uploaded" ? "UPLOADED DATA" : "DEMO DATA"}</span>
          <span class="muted" style="margin-left:8px;">File: ${UI.esc(ds.file_name || "—")} · Uploaded by ${UI.esc(ds.uploaded_by || "—")} on ${UI.fmtDate(ds.uploaded_at)}</span>
        </div>
        ${warnings.length ? `
          <div class="info-banner amber" style="flex-direction:column;gap:4px;margin-bottom:0;">
            <strong>Recorded Quality Warnings (${warnings.length})</strong>
            <ul style="margin:0;padding-left:18px;font-size:12.5px;">${warnings.map((w) => `<li>${UI.esc(w)}</li>`).join("")}</ul>
          </div>
        ` : `<div class="info-banner teal" style="margin-bottom:0;"><strong>No warnings recorded for this dataset.</strong></div>`}
        ${mappingEntries.length ? `
          <div>
            <h4 class="card-title mb-14" style="font-size:13.5px;">Column Mapping</h4>
            <div style="display:flex;flex-wrap:wrap;gap:6px;">
              ${mappingEntries.map(([k, v]) => `<span class="badge badge-neutral"><b>${UI.esc(k)}</b> ← ${UI.esc(v)}</span>`).join("")}
            </div>
          </div>
        ` : ""}
        ${missEntries.length ? `
          <div class="table-wrap" style="max-height:200px;overflow-y:auto;">
            <table class="data-table">
              <thead><tr><th>Column</th><th>Missing Count</th><th>% Missing</th></tr></thead>
              <tbody>${missEntries.map(([col, m]) => `<tr><td>${UI.esc(col)}</td><td>${m.missing_count}</td><td>${m.missing_pct}%</td></tr>`).join("")}</tbody>
            </table>
          </div>
        ` : ""}
      </div>
    `);
  }

  async function openDatasetRecordsModal(id) {
    UI.openModal("Stored Dataset Records", `<div class="loading-box"><div class="spinner"></div><div>Loading records from database...</div></div>`);
    try {
      const res = await API.get(`/api/datasets/${id}/records?limit=40&offset=0`);
      const recs = res.records || [];
      const cols = ["student_id", "grade", "school_id", "region", "subject", "topic", "assessment_date", "marks_obtained", "max_marks", "percentage", "gender"];
      UI.openModal(`Stored Records: ${res.dataset.name}`, `
        <p class="muted mb-14">Showing first ${recs.length} of ${res.total.toLocaleString()} normalized rows persisted in SQLite.</p>
        <div class="table-wrap" style="max-height:55vh;overflow:auto;">
          <table class="data-table">
            <thead><tr>${cols.map((c) => `<th>${UI.esc(c)}</th>`).join("")}</tr></thead>
            <tbody>
              ${recs.length ? recs.map((r) => `
                <tr>${cols.map((c) => `<td>${r[c] === null || r[c] === undefined || r[c] === "" ? `<span class="muted">—</span>` : UI.esc(r[c])}</td>`).join("")}</tr>
              `).join("") : `<tr><td colspan="${cols.length}" class="text-center muted">No records found.</td></tr>`}
            </tbody>
          </table>
        </div>
      `);
    } catch (err) {
      UI.openModal("Error Loading Records", `<div class="form-error">${UI.esc(err.message)}</div>`);
    }
  }

  async function activateDataset(id) {
    try {
      await API.post(`/api/datasets/${id}/activate`, {});
      UI.toast("Active dataset switched.", "success");
      await App.reloadMeta();
      App.refresh();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  async function deleteDataset(id) {
    if (!confirm("Delete this uploaded dataset and all associated records?")) return;
    try {
      await API.del(`/api/datasets/${id}`);
      UI.toast("Dataset deleted.", "success");
      await App.reloadMeta();
      App.refresh();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  async function renderUsers(container) {
    UI.loading(container);
    const data = await API.get("/api/users");
    const users = data.users || [];
    userCache = {};
    users.forEach((u) => { userCache[u.id] = u; });

    container.innerHTML = `
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">User Accounts &amp; Role Assignments</h3>
            <p class="card-subtitle">Manage teacher class scopes and administrator access.</p>
          </div>
          <button class="btn btn-primary btn-sm" onclick="AdminViews.openNewUserModal()">+ Add User</button>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Assigned Schools</th><th>Grades / Subjects</th><th>Type</th><th class="text-right">Action</th></tr></thead>
            <tbody>
              ${users.map((u) => `
                <tr>
                  <td><strong>${UI.esc(u.name)}</strong><div class="muted" style="font-size:11.5px;">${UI.esc(u.title)}${u.region ? ` · ${UI.esc(u.region)}` : ""}</div></td>
                  <td>${UI.esc(u.email)}</td>
                  <td><span class="badge ${u.role === "admin" ? "badge-progress" : "badge-ok"}">${u.role === "admin" ? "Administrator" : "Teacher"}</span></td>
                  <td>${u.school_ids?.length ? UI.esc(u.school_ids.join(", ")) : (u.role === "admin" ? "All Schools" : "Unrestricted")}</td>
                  <td style="font-size:12px;">${u.grades?.length ? UI.esc(u.grades.join(", ")) : (u.role === "admin" ? "All Grades" : "All")}${u.subjects?.length ? `<div class="muted" style="font-size:11px;">${UI.esc(u.subjects.join(", "))}</div>` : ""}</td>
                  <td>${u.is_demo ? `<span class="badge badge-demo">Demo</span>` : `<span class="badge badge-neutral">Custom</span>`}</td>
                  <td class="text-right" style="white-space:nowrap;">
                    <button class="btn btn-soft btn-sm" onclick="AdminViews.openEditUserById(${u.id})">Edit</button>
                    ${!u.is_demo ? `<button class="btn btn-danger-outline btn-sm" onclick="AdminViews.deleteUser(${u.id})">Delete</button>` : ""}
                  </td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  function openNewUserModal() {
    openUserModal(null);
  }

  function openUserModal(existing = null) {
    const isEdit = Boolean(existing);
    UI.openModal(isEdit ? `Edit Account: ${existing.name}` : "Create New Account", `
      <form id="modal-user-form" class="form-stack">
        <div class="form-grid-2">
          <div class="field"><label>Full Name</label><input name="name" required value="${UI.esc(existing?.name || "")}" placeholder="e.g., Ms. Kavita Patel" /></div>
          <div class="field"><label>Role</label>
            <select name="role">
              <option value="teacher" ${existing?.role === "teacher" || !existing ? "selected" : ""}>Teacher</option>
              <option value="student" ${existing?.role === "student" ? "selected" : ""}>Student (Portal)</option>
              <option value="admin" ${existing?.role === "admin" ? "selected" : ""}>Administrator</option>
            </select>
          </div>
        </div>
        <div class="field"><label>Linked Student ID <span class="muted">(required for Student role)</span></label><input name="student_id" value="${UI.esc(existing?.student_id || "")}" placeholder="e.g., STU-0033" /></div>
        ${!isEdit ? `
        <div class="form-grid-2">
          <div class="field"><label>Email</label><input name="email" type="email" required placeholder="kavita@school.edu" /></div>
          <div class="field"><label>Temporary Password</label><input name="password" type="password" minlength="6" required placeholder="Minimum 6 characters" /></div>
        </div>` : `<div class="muted">Email: <b>${UI.esc(existing.email)}</b> (role and class assignments can be updated below)</div>`}
        <div class="form-grid-2">
          <div class="field"><label>Title / Department</label><input name="title" value="${UI.esc(existing?.title || "")}" placeholder="Grade 8 Mathematics Teacher" /></div>
          <div class="field"><label>Region</label><input name="region" value="${UI.esc(existing?.region || "")}" placeholder="e.g., North Valley" /></div>
        </div>
        <div class="form-grid-2">
          <div class="field"><label>School IDs (comma-separated)</label><input name="school_ids" value="${UI.esc((existing?.school_ids || []).join(", "))}" placeholder="SCH-101, SCH-102" /></div>
          <div class="field"><label>Grades (comma-separated)</label><input name="grades" value="${UI.esc((existing?.grades || []).join(", "))}" placeholder="Grade 7, Grade 8" /></div>
        </div>
        <div class="field"><label>Subjects (comma-separated)</label><input name="subjects" value="${UI.esc((existing?.subjects || []).join(", "))}" placeholder="Mathematics, Science" /></div>
        <div style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-outline" onclick="UI.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">${isEdit ? "Save Changes" : "Create User"}</button>
        </div>
      </form>
    `);
    document.getElementById("modal-user-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const splitList = (v) => String(v || "").split(",").map((x) => x.trim()).filter(Boolean);
      try {
        if (isEdit) {
          await API.patch(`/api/users/${existing.id}`, {
            name: fd.get("name"),
            role: fd.get("role"),
            title: fd.get("title") || "",
            region: fd.get("region") || "",
            school_ids: splitList(fd.get("school_ids")),
            grades: splitList(fd.get("grades")),
            subjects: splitList(fd.get("subjects")),
            student_id: fd.get("student_id") || "",
          });
          UI.toast("Account updated.", "success");
        } else {
          await API.post("/api/users", {
            name: fd.get("name"),
            email: fd.get("email"),
            password: fd.get("password"),
            role: fd.get("role"),
            title: fd.get("title") || "",
            region: fd.get("region") || "",
            school_ids: splitList(fd.get("school_ids")),
            grades: splitList(fd.get("grades")),
            subjects: splitList(fd.get("subjects")),
            student_id: fd.get("student_id") || "",
          });
          UI.toast("Account created.", "success");
        }
        UI.closeModal();
        App.refresh();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });
  }

  async function deleteUser(id) {
    if (!confirm("Delete this user account?")) return;
    try {
      await API.del(`/api/users/${id}`);
      UI.toast("User removed.", "success");
      App.refresh();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  async function resetDemoData() {
    if (!confirm("Reset the demonstration dataset, sample remarks, interventions, and chat history back to clean hackathon state? Uploaded datasets and custom user accounts will be kept.")) return;
    try {
      const res = await API.post("/api/admin/reset-demo", {});
      UI.toast(res.message || "Demo environment reset.", "success");
      await App.reloadMeta();
      App.refresh();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  return {
    renderOverview,
    renderRegions,
    renderFaculty,
    renderInterventionsMonitor,
    renderSimulator,
    renderDatasets,
    renderUsers,
    openScheduleByIndex,
    openScheduleTrainingModal,
    openEditTrainingById,
    openEditTrainingModal,
    openDatasetReportById,
    openDatasetRecordsModal,
    openAdminFollowupById,
    openEditUserById,
    markTrainingStatus,
    deleteTraining,
    deleteSnapshot,
    activateDataset,
    deleteDataset,
    resetDemoData,
    openNewUserModal,
    deleteUser,
  };
})();
