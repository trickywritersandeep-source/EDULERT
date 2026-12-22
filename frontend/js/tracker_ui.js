/* EDULERT — Phase 5: Learning Improvement Tracker & Intervention Effectiveness */
const TrackerUI = (() => {
  let itemCache = {};
  let activeTab = "interventions";

  function outcomeBadge(lbl) {
    if (lbl === "Improved") return `<span class="badge badge-ok">Improved</span>`;
    if (lbl === "Declined") return `<span class="badge badge-high">Declined</span>`;
    if (lbl === "Stable") return `<span class="badge badge-progress">Stable</span>`;
    if (lbl === "Showing Improvement") return `<span class="badge badge-ok">Showing Improvement</span>`;
    if (lbl === "Needs Support") return `<span class="badge badge-high">Needs Support</span>`;
    if (lbl === "Little Change") return `<span class="badge badge-watch">Little Change</span>`;
    return `<span class="badge badge-neutral">${UI.esc(lbl || "Awaiting Follow-up")}</span>`;
  }

  function deltaHeatClass(val) {
    if (val === null || val === undefined) return "";
    if (val >= 10) return "heat-good";
    if (val >= 2) return "heat-mid";
    if (val > -2) return "heat-warn";
    return "heat-bad";
  }

  async function renderTracker(container, state) {
    UI.loading(container, "Measuring before-and-after intervention progress...");
    const qs = UI.queryString(state.filters);
    const data = await API.get(`/api/tracker${qs}`);
    const s = data.summary;
    const items = data.interventions || [];
    itemCache = {};
    items.forEach((it) => { itemCache[it.id] = it; });

    const paired = items.filter((x) => x.has_pair);
    const isDemo = data.dataset?.source_type === "demo";

    container.innerHTML = `
      ${isDemo ? `<div class="info-banner amber"><div><strong>Demonstration Data Active</strong>Baseline and follow-up intervention records shown below come from the built-in demo seed. Upload real follow-up assessments anytime using <b>Upload Follow-Up CSV/XLSX</b>.</div></div>` : ""}

      <div class="info-banner">
        <div>
          <strong>Descriptive Before-and-After Comparison (Non-Causal)</strong>
          ${UI.esc(data.causal_disclaimer)}
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;flex-shrink:0;">
          <button class="btn btn-outline btn-sm" onclick="API.download('/api/tracker/followup-template', 'edulert_followup_template.csv')">Download Follow-Up Template</button>
          <button class="btn btn-primary btn-sm" id="btn-upload-followup">Upload Follow-Up CSV/XLSX</button>
          <input type="file" id="followup-file-input" accept=".csv,.xlsx,.xlsm" class="hidden" />
        </div>
      </div>

      ${s.scale_warnings_count > 0 ? `<div class="info-banner amber"><div><strong>Assessment Scale Notice</strong>${s.scale_warnings_count} intervention(s) have different baseline vs. follow-up max marks. EDULERT compares them strictly in normalized percentage points and suppresses misleading raw-marks deltas.</div></div>` : ""}

      <div class="grid grid-kpi-5 mb-14">
        <div class="kpi-card">
          <div class="kpi-label">Total Interventions</div>
          <div class="kpi-value">${s.total_interventions}</div>
          <div class="kpi-meta"><span>${s.completed_count} completed</span></div>
        </div>
        <div class="kpi-card indigo">
          <div class="kpi-label">With Follow-Up</div>
          <div class="kpi-value">${s.with_followup_count}</div>
          <div class="kpi-meta"><span>${s.missing_followup_count} awaiting data</span></div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-label">Avg Observed Change</div>
          <div class="kpi-value">${s.avg_observed_change_pts !== null ? `${s.avg_observed_change_pts > 0 ? "+" : ""}${s.avg_observed_change_pts}` : "—"} <span style="font-size:14px;">pts</span></div>
          <div class="kpi-meta"><span>${s.avg_baseline_pct !== null ? `${s.avg_baseline_pct}% → ${s.avg_followup_pct}%` : "No paired data yet"}</span></div>
        </div>
        <div class="kpi-card amber">
          <div class="kpi-label">Improved Competencies</div>
          <div class="kpi-value">${data.improved_competencies.length}</div>
          <div class="kpi-meta"><span>${data.remaining_gap_competencies.length} still needing support</span></div>
        </div>
        <div class="kpi-card ${s.declined_count > 0 ? "red" : "teal"}">
          <div class="kpi-label">Positive Change Rate</div>
          <div class="kpi-value">${s.improved_pct !== null ? `${s.improved_pct}%` : "—"}</div>
          <div class="kpi-meta"><span>${s.improved_count}↑ · ${s.unchanged_count}→ · ${s.declined_count}↓</span></div>
        </div>
      </div>

      <div class="grid grid-2 mb-14">
        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">Before vs. After Performance (%)</h3><p class="card-subtitle">Observed baseline and follow-up scores across measured interventions</p></div>
          </div>
          ${paired.length ? `<div class="chart-box"><canvas id="ch-trk-ba"></canvas></div>` : `<div class="empty-state"><p>Record baseline and follow-up scores to view before-and-after comparisons.</p></div>`}
        </div>

        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">Subject-Wise Observed Change (pts)</h3><p class="card-subtitle">Average percentage-point shift by subject</p></div>
          </div>
          ${data.by_subject.some((x) => x.avg_change_pts !== null)
            ? `<div class="chart-box"><canvas id="ch-trk-subj"></canvas></div>`
            : `<div class="empty-state"><p>No paired subject scores recorded yet.</p></div>`}
        </div>
      </div>

      ${data.trend_series.length >= 2 ? `
      <div class="card mb-14">
        <div class="card-header">
          <div><h3 class="card-title">Observed Improvement Trend Over Follow-Up Dates</h3><p class="card-subtitle">Baseline vs. follow-up average (%) grouped by follow-up date</p></div>
        </div>
        <div class="chart-box short"><canvas id="ch-trk-trend"></canvas></div>
      </div>
      ` : ""}

      ${data.progress_heatmap.grades.length && data.progress_heatmap.topics.length ? `
      <div class="card mb-14">
        <div class="card-header">
          <div><h3 class="card-title">Competency × Grade Progress Heatmap (Δ pts)</h3><p class="card-subtitle">Observed percentage-point change; “—” indicates no paired follow-up data yet (never invented).</p></div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr><th>Grade</th>${data.progress_heatmap.topics.map((t) => `<th class="text-center" style="font-size:10.5px;">${UI.esc(t)}</th>`).join("")}</tr>
            </thead>
            <tbody>
              ${data.progress_heatmap.rows.map((r) => `
                <tr>
                  <td><strong>${UI.esc(r.grade)}</strong></td>
                  ${data.progress_heatmap.topics.map((t) => {
                    const v = r.values[t];
                    return `<td class="heatmap-cell ${deltaHeatClass(v)}">${v !== null && v !== undefined ? `${v > 0 ? "+" : ""}${v}` : "—"}</td>`;
                  }).join("")}
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
      ` : ""}

      <div class="card">
        <div class="toolbar">
          <div class="chip-row" id="trk-tabs">
            <button class="chip ${activeTab === "interventions" ? "active" : ""}" data-tab="interventions">Individual Interventions (${items.length})</button>
            <button class="chip ${activeTab === "competencies" ? "active" : ""}" data-tab="competencies">Competency Progress (${data.by_competency.length})</button>
            <button class="chip ${activeTab === "classes" ? "active" : ""}" data-tab="classes">Class &amp; Subject Progress</button>
          </div>
        </div>
        <div id="trk-tab-body"></div>
      </div>
    `;

    // Wire follow-up CSV/XLSX upload
    const fi = document.getElementById("followup-file-input");
    document.getElementById("btn-upload-followup").addEventListener("click", () => fi.click());
    fi.addEventListener("change", async () => {
      if (!fi.files?.length) return;
      const fd = new FormData();
      fd.append("file", fi.files[0]);
      fi.value = "";
      try {
        const res = await API.upload("/api/tracker/upload-followup", fd);
        UI.toast(res.message, res.updated > 0 ? "success" : "warn");
        if (res.errors?.length) {
          UI.openModal("Follow-Up Import Summary", `
            <p><strong>${UI.esc(res.message)}</strong></p>
            <ul class="alert-reasons">${res.errors.map((e) => `<li>${UI.esc(e)}</li>`).join("")}</ul>
          `);
        }
        renderTracker(container, state);
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });

    // Render tab contents
    const tb = document.getElementById("trk-tab-body");
    if (activeTab === "interventions") {
      tb.innerHTML = `
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Target / Activity</th>
                <th>Subject &amp; Competency</th>
                <th>Baseline</th>
                <th>Follow-Up</th>
                <th>Observed Change</th>
                <th>Outcome</th>
                <th class="text-right">Action</th>
              </tr>
            </thead>
            <tbody>
              ${items.length ? items.map((it) => `
                <tr>
                  <td>
                    <strong>${UI.esc(it.target_label)}</strong>
                    <div class="muted" style="font-size:11.5px;">${UI.esc(it.activity_title)}</div>
                    ${it.scale_warning ? `<div style="font-size:11px;color:#b45309;margin-top:2px;">⚠ ${UI.esc(it.scale_warning)}</div>` : ""}
                  </td>
                  <td>${UI.esc(it.subject || "—")}<div class="muted" style="font-size:11.5px;">${UI.esc(it.topic || "")}</div></td>
                  <td>${it.baseline_pct !== null ? `<b>${it.baseline_pct}%</b>` : "<span class='muted'>Missing</span>"}${it.baseline_marks !== null && it.baseline_max_marks ? `<div class="muted" style="font-size:11px;">${it.baseline_marks}/${it.baseline_max_marks} marks</div>` : ""}</td>
                  <td>${it.followup_pct !== null ? `<b>${it.followup_pct}%</b>` : "<span class='muted'>Not recorded</span>"}${it.followup_marks !== null && it.followup_max_marks ? `<div class="muted" style="font-size:11px;">${it.followup_marks}/${it.followup_max_marks} marks</div>` : ""}</td>
                  <td>${it.pct_point_gain !== null ? UI.trendPill(it.pct_point_gain, "pts") : "<span class='muted'>—</span>"}${it.marks_gain !== null ? `<div class="muted" style="font-size:11px;">${it.marks_gain > 0 ? "+" : ""}${it.marks_gain} marks</div>` : ""}</td>
                  <td>${outcomeBadge(it.outcome_label)}</td>
                  <td class="text-right"><button class="btn btn-soft btn-sm" onclick="TrackerUI.openMarksModal(${it.id})">Record Scores</button></td>
                </tr>
              `).join("") : `<tr><td colspan="7" class="text-center muted" style="padding:20px;">No interventions found for these filters.</td></tr>`}
            </tbody>
          </table>
        </div>
      `;
    } else if (activeTab === "competencies") {
      tb.innerHTML = `
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Subject</th><th>Competency / Topic</th><th>Plans (With Follow-Up)</th><th>Avg Baseline</th><th>Avg Follow-Up</th><th>Observed Δ</th><th>Status</th></tr></thead>
            <tbody>
              ${data.by_competency.length ? data.by_competency.map((c) => `
                <tr>
                  <td>${UI.esc(c.subject)}</td>
                  <td><strong>${UI.esc(c.topic)}</strong></td>
                  <td>${c.total_interventions} (${c.with_followup} measured)</td>
                  <td>${c.avg_baseline !== null ? `${c.avg_baseline}%` : "—"}</td>
                  <td>${c.avg_followup !== null ? `<b>${c.avg_followup}%</b>` : "—"}</td>
                  <td>${c.avg_change_pts !== null ? UI.trendPill(c.avg_change_pts, "pts") : "—"}</td>
                  <td>${outcomeBadge(c.status)}</td>
                </tr>
              `).join("") : `<tr><td colspan="7" class="text-center muted">No competency records yet.</td></tr>`}
            </tbody>
          </table>
        </div>
      `;
    } else {
      tb.innerHTML = `
        <div class="grid grid-2">
          <div>
            <h4 class="card-title mb-14">Class-Wise Progress</h4>
            <table class="data-table">
              <thead><tr><th>Grade / School</th><th>Measured</th><th>Before → After</th><th>Δ pts</th></tr></thead>
              <tbody>
                ${data.by_class.map((c) => `
                  <tr>
                    <td><strong>${UI.esc(c.grade)}</strong><div class="muted" style="font-size:11px;">${UI.esc(c.school_id)}</div></td>
                    <td>${c.paired_count}/${c.total_interventions}</td>
                    <td>${c.avg_baseline ?? "—"}% → ${c.avg_followup ?? "—"}%</td>
                    <td>${c.avg_change_pts !== null ? UI.trendPill(c.avg_change_pts, "pts") : "—"}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
          <div>
            <h4 class="card-title mb-14">Subject-Wise Progress</h4>
            <table class="data-table">
              <thead><tr><th>Subject</th><th>Measured</th><th>Before → After</th><th>Δ pts</th></tr></thead>
              <tbody>
                ${data.by_subject.map((sb) => `
                  <tr>
                    <td><strong>${UI.esc(sb.subject)}</strong></td>
                    <td>${sb.paired_count}/${sb.total_interventions}</td>
                    <td>${sb.avg_baseline ?? "—"}% → ${sb.avg_followup ?? "—"}%</td>
                    <td>${sb.avg_change_pts !== null ? UI.trendPill(sb.avg_change_pts, "pts") : "—"}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    document.querySelectorAll("#trk-tabs .chip").forEach((b) => {
      b.addEventListener("click", () => {
        activeTab = b.dataset.tab;
        renderTracker(container, state);
      });
    });

    // Charts
    if (paired.length) {
      const top = paired.slice(0, 10);
      Charts.renderGroupedBars(
        "ch-trk-ba",
        top.map((x) => `${(x.topic || x.target_label).slice(0, 16)}`),
        [
          { label: "Baseline (%)", data: top.map((x) => x.baseline_pct), backgroundColor: "#94a3b8", borderRadius: 5 },
          { label: "Follow-Up (%)", data: top.map((x) => x.followup_pct), backgroundColor: "#0d9488", borderRadius: 5 },
        ]
      );
    }
    const subjWithData = data.by_subject.filter((x) => x.avg_change_pts !== null);
    if (subjWithData.length) {
      Charts.renderHorizontalBars(
        "ch-trk-subj",
        subjWithData.map((x) => x.subject),
        subjWithData.map((x) => x.avg_change_pts),
        { label: "Observed Change", unit: " pts", maxX: Math.max(30, ...subjWithData.map((x) => Math.abs(x.avg_change_pts) + 5)), color: "#0d9488" }
      );
    }
    if (data.trend_series.length >= 2) {
      Charts.renderGroupedBars(
        "ch-trk-trend",
        data.trend_series.map((t) => t.label),
        [
          { label: "Baseline Avg (%)", data: data.trend_series.map((t) => t.baseline_avg), backgroundColor: "#cbd5e1", borderRadius: 5 },
          { label: "Follow-Up Avg (%)", data: data.trend_series.map((t) => t.followup_avg), backgroundColor: "#2563eb", borderRadius: 5 },
        ]
      );
    }
  }

  function openMarksModal(id) {
    const it = itemCache[id];
    if (!it) return;
    UI.openModal("Record Baseline & Follow-Up Assessment", `
      <form id="modal-trk-form" class="form-stack">
        <div style="padding:10px 12px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;font-size:13px;">
          <strong>${UI.esc(it.target_label)}</strong> — ${UI.esc(it.activity_title)}
          <div class="muted">${UI.esc(it.subject || "")} · ${UI.esc(it.topic || "")}</div>
        </div>
        <div class="muted" style="font-size:12px;">Enter either raw <b>Marks / Max Marks</b> (automatically normalized to %) OR direct <b>Percentage (%)</b>.</div>
        <div class="form-grid-2">
          <div class="field"><label>Baseline Marks</label><input type="number" step="0.1" min="0" name="baseline_marks" value="${it.baseline_marks ?? ""}" placeholder="e.g., 20" /></div>
          <div class="field"><label>Baseline Max Marks</label><input type="number" step="0.1" min="1" name="baseline_max_marks" value="${it.baseline_max_marks ?? ""}" placeholder="e.g., 50" /></div>
        </div>
        <div class="field"><label>OR Baseline Percentage (%)</label><input type="number" step="0.1" min="0" max="100" name="baseline_score" value="${it.baseline_score ?? ""}" placeholder="e.g., 40" /></div>
        <hr style="border:none;border-top:1px solid #e2e8f0;margin:4px 0;" />
        <div class="form-grid-2">
          <div class="field"><label>Follow-Up Marks</label><input type="number" step="0.1" min="0" name="followup_marks" value="${it.followup_marks ?? ""}" placeholder="e.g., 32.5" /></div>
          <div class="field"><label>Follow-Up Max Marks</label><input type="number" step="0.1" min="1" name="followup_max_marks" value="${it.followup_max_marks ?? ""}" placeholder="e.g., 50" /></div>
        </div>
        <div class="form-grid-2">
          <div class="field"><label>OR Follow-Up Percentage (%)</label><input type="number" step="0.1" min="0" max="100" name="followup_score" value="${it.followup_score ?? ""}" placeholder="e.g., 65" /></div>
          <div class="field"><label>Follow-Up Date</label><input type="date" name="followup_date" value="${UI.esc(it.followup_date || new Date().toISOString().slice(0, 10))}" /></div>
        </div>
        <div class="field"><label>Observation Notes</label><textarea name="notes" rows="2">${UI.esc(it.notes || "")}</textarea></div>
        <div style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-outline" onclick="UI.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-teal">Save Assessment Results</button>
        </div>
      </form>
    `);

    document.getElementById("modal-trk-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const num = (k) => (fd.get(k) !== "" && fd.get(k) !== null ? Number(fd.get(k)) : null);
      const payload = {
        baseline_marks: num("baseline_marks"),
        baseline_max_marks: num("baseline_max_marks"),
        baseline_score: num("baseline_score"),
        followup_marks: num("followup_marks"),
        followup_max_marks: num("followup_max_marks"),
        followup_score: num("followup_score"),
        followup_date: fd.get("followup_date") || null,
        notes: fd.get("notes") || "",
      };
      if (payload.followup_score !== null || (payload.followup_marks !== null && payload.followup_max_marks)) {
        payload.status = "completed";
      }
      try {
        await API.patch(`/api/interventions/${it.id}`, payload);
        UI.closeModal();
        UI.toast("Assessment scores updated.", "success");
        App.refresh();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });
  }

  return {
    renderTracker,
    openMarksModal,
  };
})();
