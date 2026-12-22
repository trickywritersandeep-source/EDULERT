/* EDULERT — Phase 4: Smart Intervention Planner & Supportive Faculty Training Alerts */
const PlannerUI = (() => {
  let recCache = [];
  let planCache = {};
  let alertCache = [];
  let activeTab = "recommended";
  let showRejected = false;
  let priorityFilter = "all";
  let topicFilter = "all";

  function priorityBadge(p) {
    const k = String(p || "Medium").toLowerCase();
    if (k === "critical") return `<span class="badge badge-high">Critical</span>`;
    if (k === "high") return `<span class="badge badge-watch" style="background:#ffedd5;color:#c2410c;border-color:#fdba74;">High</span>`;
    if (k === "medium") return `<span class="badge badge-watch">Medium</span>`;
    return `<span class="badge badge-ok">Low</span>`;
  }

  function statusPill(st) {
    if (st === "completed") return `<span class="badge badge-completed">Completed</span>`;
    if (st === "in_progress") return `<span class="badge badge-progress">In Progress</span>`;
    return `<span class="badge badge-planned">Pending</span>`;
  }

  function defaultDates(days = 21) {
    const now = new Date();
    const due = new Date(now.getTime() + days * 86400000);
    return { start: now.toISOString().slice(0, 10), due: due.toISOString().slice(0, 10) };
  }

  async function renderPlanner(container, state) {
    UI.loading(container, "Building intervention recommendations from active learning gaps...");
    const baseFilters = {
      region: state.filters.region || "all",
      school_id: state.filters.school_id || "all",
      grade: state.filters.grade || "all",
      subject: state.filters.subject || "all",
      topic: topicFilter,
      priority: priorityFilter,
      include_rejected: showRejected ? "true" : "false",
    };

    const [recData, intData] = await Promise.all([
      API.get(`/api/planner/recommendations${UI.queryString(baseFilters)}`),
      API.get("/api/interventions"),
    ]);

    const recs = recData.recommendations || [];
    recCache = recs;
    const alerts = recData.faculty_alerts || [];
    alertCache = alerts;
    const plans = intData.interventions || [];
    planCache = {};
    plans.forEach((p) => { planCache[p.id] = p; });

    const ist = intData.stats || { total: 0, planned: 0, in_progress: 0, completed: 0, by_priority: { Critical: 0, High: 0, Medium: 0, Low: 0 } };
    const isAdmin = App.currentUser()?.role === "admin";
    const isDemo = recData.dataset?.source_type === "demo";

    // Filter topic dropdown options dynamically from recommendations
    const topics = state.filterOptions?.topics || [];

    // Filter saved plans by current global scope + priority + topic
    const matchPlan = (p) => {
      if (state.filters.grade && state.filters.grade !== "all" && p.grade !== state.filters.grade) return false;
      if (state.filters.subject && state.filters.subject !== "all" && p.subject !== state.filters.subject) return false;
      if (state.filters.region && state.filters.region !== "all" && p.region && p.region !== state.filters.region) return false;
      if (topicFilter !== "all" && p.topic !== topicFilter) return false;
      if (priorityFilter !== "all" && (p.priority || "Medium") !== priorityFilter) return false;
      return true;
    };
    const pendingPlans = plans.filter((p) => p.status !== "completed" && matchPlan(p));
    const completedPlans = plans.filter((p) => p.status === "completed" && matchPlan(p));

    // Combine priority distribution for saved plans
    const planByPrio = ist.by_priority || { Critical: 0, High: 0, Medium: 0, Low: 0 };
    const recByPrio = recData.by_priority || { Critical: 0, High: 0, Medium: 0, Low: 0 };

    container.innerHTML = `
      ${isDemo ? `<div class="info-banner amber"><div><strong>Demonstration Data Active</strong>Learning gaps and priority levels below are computed from the built-in 3-year demo dataset. Recommended teaching materials and extra sessions are clearly labeled as suggested instructional templates.</div></div>` : ""}

      <div class="grid grid-kpi-5 mb-14">
        <div class="kpi-card amber">
          <div class="kpi-label">Pending Plans</div>
          <div class="kpi-value">${ist.planned || 0}</div>
          <div class="kpi-meta"><span>Saved &amp; awaiting start</span></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">In Progress</div>
          <div class="kpi-value">${ist.in_progress || 0}</div>
          <div class="kpi-meta"><span>Active classroom support</span></div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-label">Completed</div>
          <div class="kpi-value">${ist.completed || 0}</div>
          <div class="kpi-meta"><span>${ist.avg_gain !== null && ist.avg_gain !== undefined ? `Avg gain +${ist.avg_gain} pts` : "Log follow-ups for gain"}</span></div>
        </div>
        <div class="kpi-card indigo">
          <div class="kpi-label">Open Suggestions</div>
          <div class="kpi-value">${recData.total_suggested || 0}</div>
          <div class="kpi-meta"><span>${recData.total_accepted || 0} accepted · ${recData.total_rejected || 0} dismissed</span></div>
        </div>
        <div class="kpi-card red">
          <div class="kpi-label">Faculty Support Alerts</div>
          <div class="kpi-value">${recData.faculty_alerts_total || 0}</div>
          <div class="kpi-meta"><span>Possible PD opportunities</span></div>
        </div>
      </div>

      <div class="grid grid-main-side mb-14">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Priority-Wise Intervention Distribution</h3>
              <p class="card-subtitle">Saved intervention plans vs. open analytics recommendations by severity</p>
            </div>
            <button class="btn btn-primary btn-sm" onclick="PlannerUI.openCustomPlanModal()">+ Create Custom Plan</button>
          </div>
          <div class="chart-box short"><canvas id="ch-planner-prio"></canvas></div>
        </div>

        <div class="card">
          <h3 class="card-title mb-14">Priority Classification Guide</h3>
          <div class="alert-list" style="gap:9px;">
            <div style="display:flex;gap:10px;align-items:flex-start;">${priorityBadge("Critical")}<div style="font-size:12.5px;"><b>Immediate attention recommended</b><div class="muted">Avg &lt;42% or ≥60% below proficiency</div></div></div>
            <div style="display:flex;gap:10px;align-items:flex-start;">${priorityBadge("High")}<div style="font-size:12.5px;"><b>Early intervention recommended</b><div class="muted">Avg &lt;52% or ≥42% below proficiency</div></div></div>
            <div style="display:flex;gap:10px;align-items:flex-start;">${priorityBadge("Medium")}<div style="font-size:12.5px;"><b>Monitor and support</b><div class="muted">Avg &lt;64% or ≥25% below proficiency</div></div></div>
            <div style="display:flex;gap:10px;align-items:flex-start;">${priorityBadge("Low")}<div style="font-size:12.5px;"><b>Continue regular monitoring</b><div class="muted">Most learners meet proficiency target</div></div></div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="toolbar">
          <div class="chip-row" id="planner-tabs">
            <button class="chip ${activeTab === "recommended" ? "active" : ""}" data-tab="recommended">Recommended (${recs.length})</button>
            <button class="chip ${activeTab === "pending" ? "active" : ""}" data-tab="pending">Pending &amp; Active (${pendingPlans.length})</button>
            <button class="chip ${activeTab === "completed" ? "active" : ""}" data-tab="completed">Completed History (${completedPlans.length})</button>
            <button class="chip ${activeTab === "faculty" ? "active" : ""}" data-tab="faculty">Faculty Support Alerts (${alerts.length})</button>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
            <select id="planner-prio-filter" class="search-input" style="min-width:140px;">
              <option value="all" ${priorityFilter === "all" ? "selected" : ""}>All Priorities</option>
              <option value="Critical" ${priorityFilter === "Critical" ? "selected" : ""}>Critical</option>
              <option value="High" ${priorityFilter === "High" ? "selected" : ""}>High</option>
              <option value="Medium" ${priorityFilter === "Medium" ? "selected" : ""}>Medium</option>
              <option value="Low" ${priorityFilter === "Low" ? "selected" : ""}>Low</option>
            </select>
            ${topics.length ? `
              <select id="planner-topic-filter" class="search-input" style="min-width:170px;">
                <option value="all" ${topicFilter === "all" ? "selected" : ""}>All Competencies</option>
                ${topics.map((t) => `<option value="${UI.esc(t)}" ${topicFilter === t ? "selected" : ""}>${UI.esc(t)}</option>`).join("")}
              </select>
            ` : ""}
          </div>
        </div>

        <div id="planner-tab-body"></div>
      </div>
    `;

    Charts.renderGroupedBars(
      "ch-planner-prio",
      ["Critical", "High", "Medium", "Low"],
      [
        { label: "Saved Plans", data: [planByPrio.Critical, planByPrio.High, planByPrio.Medium, planByPrio.Low], backgroundColor: "#2563eb", borderRadius: 6 },
        { label: "Open Suggestions", data: [recByPrio.Critical, recByPrio.High, recByPrio.Medium, recByPrio.Low], backgroundColor: "#d97706", borderRadius: 6 },
      ],
      { unit: "", maxY: Math.max(8, ...Object.values(planByPrio), ...Object.values(recByPrio)) + 2 }
    );

    const body = document.getElementById("planner-tab-body");

    if (activeTab === "recommended") {
      body.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px;">
          <div class="muted">Generated from real <b>Learning Gap Radar</b> analytics. Teaching materials &amp; extra sessions are suggested templates you can customize before accepting.</div>
          <label style="font-size:12.5px;display:flex;align-items:center;gap:6px;cursor:pointer;">
            <input type="checkbox" id="chk-show-rej" ${showRejected ? "checked" : ""} /> Show dismissed (${recData.total_rejected || 0})
          </label>
        </div>
        <div class="alert-list">
          ${recs.length ? recs.map((r, idx) => `
            <div class="alert-card ${r.priority === "Critical" ? "high" : r.priority === "Low" ? "ok" : ""}">
              <div class="alert-card-top">
                <div>
                  <div class="alert-card-title">${UI.esc(r.title)} &nbsp;${priorityBadge(r.priority)} ${r.status === "accepted" ? `<span class="badge badge-ok">Accepted</span>` : (r.status === "rejected" ? `<span class="badge badge-neutral">Dismissed</span>` : "")}</div>
                  <div class="alert-card-meta">${UI.esc(r.school_name)} · ${UI.esc(r.region)} · <b>${UI.esc(r.priority_action)}</b></div>
                </div>
                <div class="text-right">
                  <div style="font-weight:800;font-size:16px;color:${r.avg_score < 45 ? "#b91c1c" : r.avg_score < 55 ? "#b45309" : "#0f766e"};">${r.avg_score}% avg</div>
                  <div class="muted" style="font-size:11.5px;">${r.struggling_count}/${r.unit_count} ${UI.esc(r.unit_label)} (${r.struggling_pct}%)</div>
                </div>
              </div>
              <div style="font-size:13px;margin:6px 0;color:#1e293b;"><b>Measured Learning Gap:</b> ${UI.esc(r.learning_gap)}</div>
              ${r.affected_learners.length ? `
                <div style="display:flex;flex-wrap:wrap;gap:5px;margin:6px 0;align-items:center;">
                  <span class="muted" style="font-size:11.5px;margin-right:4px;">Affected learners:</span>
                  ${r.affected_learners.slice(0, 6).map((l) => `<span class="badge badge-neutral" style="cursor:pointer;" data-eid="${UI.esc(l.student_id)}" onclick="TeacherViews.openEntityDrawer(this.dataset.eid)">${UI.esc(l.student_id)} (${l.avg_score}%)</span>`).join("")}
                  ${r.struggling_count > 6 ? `<span class="muted" style="font-size:11.5px;">+${r.struggling_count - 6} more</span>` : ""}
                </div>
              ` : ""}
              <div style="margin-top:8px;padding:10px 12px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;font-size:12.5px;display:grid;gap:4px;">
                <div><b>Suggested Activity:</b> ${UI.esc(r.recommended_activity)} <span class="badge badge-neutral" style="margin-left:4px;font-size:10px;">Instructional Template</span></div>
                <div><b>Revision Materials:</b> ${UI.esc(r.revision_materials)}</div>
                <div><b>Practice Exercises:</b> ${UI.esc(r.practice_exercises)}</div>
                <div><b>Extra Sessions:</b> ${UI.esc(r.remedial_sessions)}</div>
              </div>
              <div class="alert-actions">
                ${r.status === "suggested" ? `
                  <button class="btn btn-teal btn-sm" onclick="PlannerUI.openAcceptModal(${idx})">Accept &amp; Customize Plan</button>
                  <button class="btn btn-danger-outline btn-sm" onclick="PlannerUI.rejectRecommendation(${idx})">Reject</button>
                ` : r.status === "rejected" ? `
                  <button class="btn btn-outline btn-sm" onclick="PlannerUI.restoreRecommendation(${idx})">Restore Suggestion</button>
                ` : `
                  <span class="badge badge-progress">Saved in Pending / Active Plans</span>
                `}
              </div>
            </div>
          `).join("") : `<div class="empty-state"><h3>No open recommendations match these filters</h3><p>All gaps are either addressed or outside the selected priority/topic filter.</p></div>`}
        </div>
      `;
      const chk = document.getElementById("chk-show-rej");
      if (chk) chk.addEventListener("change", () => { showRejected = chk.checked; renderPlanner(container, state); });
    } else if (activeTab === "pending") {
      body.innerHTML = renderPlansTable(pendingPlans, "No pending or in-progress interventions match the selected filters. Accept a recommendation or create a custom plan.");
    } else if (activeTab === "completed") {
      body.innerHTML = renderPlansTable(completedPlans, "No completed interventions yet. Mark active plans completed and log follow-up scores to build outcome history.");
    } else if (activeTab === "faculty") {
      body.innerHTML = `
        <div class="info-banner" style="margin-bottom:14px;">
          <div>
            <strong>Supportive Professional Development Framing</strong>
            The alerts below highlight competencies where a large share of learners need extra reinforcement together. They represent <b>possible curriculum pacing, prerequisite, or resource support needs — NOT evidence of poor individual teacher performance</b>.
          </div>
        </div>
        <div class="alert-list">
          ${alerts.length ? alerts.map((a, idx) => `
            <div class="alert-card ${a.priority === "Critical" ? "high" : ""}">
              <div class="alert-card-top">
                <div>
                  <div class="alert-card-title">${UI.esc(a.school_name)} · ${UI.esc(a.grade)} — ${UI.esc(a.subject)}: ${UI.esc(a.topic)} &nbsp;${priorityBadge(a.priority)} ${a.training_plan ? UI.statusBadge(a.training_plan.status) : ""}</div>
                  <div class="alert-card-meta">${UI.esc(a.region)} · ${a.struggling_count} of ${a.learner_count} ${UI.esc(a.unit_label)} struggling (${a.struggling_pct}%) · Avg ${a.avg_score}%</div>
                </div>
              </div>
              <p style="font-size:13px;color:#334155;margin:6px 0;">${UI.esc(a.support_rationale)}</p>
              <div style="padding:9px 12px;border-radius:8px;background:#eef2ff;border:1px solid #c7d2fe;font-size:12.5px;color:#312e81;">
                <strong>Suggested Faculty Support / PD Activity:</strong> ${UI.esc(a.recommended_module)}
                <div class="muted" style="font-size:11px;margin-top:3px;">${UI.esc(a.non_blame_note)}</div>
              </div>
              ${isAdmin ? `
                <div class="alert-actions">
                  ${a.training_plan
                    ? `<span class="badge badge-progress">Workshop Plan Active${a.training_plan.scheduled_date ? ` (${UI.esc(a.training_plan.scheduled_date)})` : ""}</span>`
                    : `<button class="btn btn-primary btn-sm" onclick="PlannerUI.scheduleFromPlanner(${idx})">Schedule Support Workshop</button>`}
                </div>
              ` : ""}
            </div>
          `).join("") : `<div class="empty-state"><h3>No class-wide faculty support alerts under these filters</h3><p>Fewer than 45% of learners are struggling together on any competency in this scope.</p></div>`}
        </div>
      `;
    }

    document.querySelectorAll("#planner-tabs .chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeTab = btn.dataset.tab;
        renderPlanner(container, state);
      });
    });
    document.getElementById("planner-prio-filter").addEventListener("change", (e) => {
      priorityFilter = e.target.value;
      renderPlanner(container, state);
    });
    const tsel = document.getElementById("planner-topic-filter");
    if (tsel) {
      tsel.addEventListener("change", (e) => {
        topicFilter = e.target.value;
        renderPlanner(container, state);
      });
    }
  }

  function renderPlansTable(list, emptyMsg) {
    if (!list.length) return `<div class="empty-state"><p>${UI.esc(emptyMsg)}</p></div>`;
    return `
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Priority</th>
              <th>Title &amp; Learning Gap</th>
              <th>Target / Subject</th>
              <th>Assigned</th>
              <th>Schedule</th>
              <th>Status</th>
              <th>Outcome</th>
              <th class="text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            ${list.map((p) => `
              <tr>
                <td>${priorityBadge(p.priority)}</td>
                <td style="max-width:260px;">
                  <strong>${UI.esc(p.activity_title)}</strong>
                  <div class="muted" style="font-size:11.5px;">${UI.esc(p.learning_gap || p.strategy_type)}</div>
                  ${p.notes ? `<div style="font-size:11.5px;color:#334155;margin-top:2px;"><i>Note: ${UI.esc(p.notes)}</i></div>` : ""}
                </td>
                <td>${UI.esc(p.target_label)}<div class="muted" style="font-size:11.5px;">${UI.esc(p.subject || "—")}${p.topic ? ` · ${UI.esc(p.topic)}` : ""}</div></td>
                <td>${UI.esc(p.assigned_teacher || p.assigned_by)}</td>
                <td style="font-size:12px;">${UI.esc(p.start_date || "—")}<div class="muted" style="font-size:11px;">Due: ${UI.esc(p.due_date || "—")}</div></td>
                <td>${statusPill(p.status)}</td>
                <td>${p.baseline_score !== null ? `${p.baseline_score}%` : "—"} → ${p.followup_score !== null ? `<b>${p.followup_score}%</b>` : "Pending"}${p.gain !== null && p.gain !== undefined ? `<div>${UI.trendPill(p.gain)}</div>` : ""}</td>
                <td class="text-right" style="white-space:nowrap;">
                  <button class="btn btn-soft btn-sm" onclick="PlannerUI.openEditPlanModal(${p.id})">Edit</button>
                  <button class="btn btn-danger-outline btn-sm" onclick="PlannerUI.deletePlan(${p.id})">Delete</button>
                </td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    `;
  }

  function openAcceptModal(idx) {
    const r = recCache[idx];
    if (!r) return;
    openPlanModal({
      mode: "accept",
      title: `Accept Plan: ${r.topic}`,
      target_type: r.target_type,
      target_label: r.target_label,
      grade: r.grade,
      school_id: r.school_id,
      region: r.region,
      subject: r.subject,
      topic: r.topic,
      activity_title: r.recommended_activity,
      strategy_type: r.strategy_type,
      priority: r.priority,
      learning_gap: r.learning_gap,
      revision_materials: r.revision_materials,
      practice_exercises: r.practice_exercises,
      remedial_sessions: r.remedial_sessions,
      baseline_score: r.avg_score,
      start_date: r.suggested_start_date,
      due_date: r.suggested_due_date,
      assigned_teacher: App.currentUser()?.name || "",
      recommendation_key: r.recommendation_key,
      source_type: "recommended",
      status: "planned",
    });
  }

  function openCustomPlanModal() {
    const d = defaultDates(21);
    openPlanModal({
      mode: "create",
      title: "Create Custom Intervention Plan",
      target_type: "class",
      priority: "Medium",
      start_date: d.start,
      due_date: d.due,
      assigned_teacher: App.currentUser()?.name || "",
      source_type: "custom",
      status: "planned",
    });
  }

  function openEditPlanModal(id) {
    const p = planCache[id];
    if (!p) return;
    openPlanModal({ ...p, mode: "edit", title: `Edit Intervention Plan` });
  }

  function openPlanModal(p) {
    UI.openModal(p.title, `
      <form id="modal-plan-form" class="form-stack">
        <div class="field">
          <label>Intervention Title / Activity</label>
          <input name="activity_title" required value="${UI.esc(p.activity_title || "")}" placeholder="e.g., Visual Linear Equations Clinic" />
        </div>
        <div class="form-grid-2">
          <div class="field"><label>Target Grade / Class / Group</label><input name="target_label" required value="${UI.esc(p.target_label || "")}" placeholder="e.g., Grade 7 — SCH-102" /></div>
          <div class="field"><label>Priority Level</label>
            <select name="priority">
              <option value="Critical" ${p.priority === "Critical" ? "selected" : ""}>Critical — Immediate attention</option>
              <option value="High" ${p.priority === "High" ? "selected" : ""}>High — Early intervention</option>
              <option value="Medium" ${p.priority === "Medium" || !p.priority ? "selected" : ""}>Medium — Monitor &amp; support</option>
              <option value="Low" ${p.priority === "Low" ? "selected" : ""}>Low — Regular monitoring</option>
            </select>
          </div>
        </div>
        <div class="form-grid-2">
          <div class="field"><label>Subject</label><input name="subject" value="${UI.esc(p.subject || "")}" placeholder="Mathematics" /></div>
          <div class="field"><label>Competency / Topic</label><input name="topic" value="${UI.esc(p.topic || "")}" placeholder="Linear Equations" /></div>
        </div>
        <div class="field">
          <label>Identified Learning Gap</label>
          <input name="learning_gap" value="${UI.esc(p.learning_gap || "")}" placeholder="e.g., 46.8% avg · 5 of 8 learners below 50%" />
        </div>
        <div class="form-grid-2">
          <div class="field"><label>Strategy Type</label>
            <select name="strategy_type">
              ${["Small-Group Remedial", "Targeted Tutoring", "Scaffolded Practice", "Concept Visual Lab", "Guided Discussion Clinic", "Peer Mentoring", "Class-Wide Reteach"].map((s) => `<option ${p.strategy_type === s ? "selected" : ""}>${s}</option>`).join("")}
            </select>
          </div>
          <div class="field"><label>Status</label>
            <select name="status">
              <option value="planned" ${p.status === "planned" || !p.status ? "selected" : ""}>Pending</option>
              <option value="in_progress" ${p.status === "in_progress" ? "selected" : ""}>In Progress</option>
              <option value="completed" ${p.status === "completed" ? "selected" : ""}>Completed</option>
            </select>
          </div>
        </div>
        <div class="form-grid-2">
          <div class="field"><label>Start Date</label><input type="date" name="start_date" value="${UI.esc(p.start_date || defaultDates().start)}" /></div>
          <div class="field"><label>Due Date</label><input type="date" name="due_date" value="${UI.esc(p.due_date || defaultDates().due)}" /></div>
        </div>
        <div class="form-grid-2">
          <div class="field"><label>Assigned Teacher</label><input name="assigned_teacher" value="${UI.esc(p.assigned_teacher || App.currentUser()?.name || "")}" /></div>
          <div class="field"><label>Grade</label><input name="grade" value="${UI.esc(p.grade || "")}" placeholder="Grade 7" /></div>
        </div>
        <div class="field"><label>Revision Materials</label><textarea name="revision_materials" rows="2">${UI.esc(p.revision_materials || "")}</textarea></div>
        <div class="field"><label>Practice Exercises &amp; Extra Sessions</label><textarea name="practice_exercises" rows="2">${UI.esc(p.practice_exercises || "")}</textarea></div>
        <div class="field"><label>Remedial Session Plan</label><input name="remedial_sessions" value="${UI.esc(p.remedial_sessions || "")}" /></div>
        <div class="form-grid-2">
          <div class="field"><label>Baseline Score (%)</label><input type="number" step="0.1" min="0" max="100" name="baseline_score" value="${p.baseline_score ?? ""}" /></div>
          <div class="field"><label>Follow-up Score (%)</label><input type="number" step="0.1" min="0" max="100" name="followup_score" value="${p.followup_score ?? ""}" /></div>
        </div>
        <div class="field"><label>Progress Notes</label><textarea name="notes" rows="2" placeholder="Track response, attendance at session (if observed), or next step...">${UI.esc(p.notes || "")}</textarea></div>
        <div style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-outline" onclick="UI.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">${p.mode === "edit" ? "Save Changes" : "Save Intervention Plan"}</button>
        </div>
      </form>
    `);

    document.getElementById("modal-plan-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const b = fd.get("baseline_score");
      const f = fd.get("followup_score");
      const payload = {
        activity_title: fd.get("activity_title"),
        target_label: fd.get("target_label"),
        grade: fd.get("grade") || null,
        subject: fd.get("subject") || null,
        topic: fd.get("topic") || null,
        priority: fd.get("priority"),
        learning_gap: fd.get("learning_gap") || "",
        strategy_type: fd.get("strategy_type"),
        status: fd.get("status"),
        start_date: fd.get("start_date") || null,
        due_date: fd.get("due_date") || null,
        assigned_teacher: fd.get("assigned_teacher") || "",
        revision_materials: fd.get("revision_materials") || "",
        practice_exercises: fd.get("practice_exercises") || "",
        remedial_sessions: fd.get("remedial_sessions") || "",
        baseline_score: b !== "" ? Number(b) : null,
        followup_score: f !== "" ? Number(f) : null,
        notes: fd.get("notes") || "",
      };
      try {
        if (p.mode === "edit") {
          await API.patch(`/api/interventions/${p.id}`, payload);
          UI.toast("Intervention plan updated.", "success");
        } else {
          await API.post("/api/interventions", {
            ...payload,
            target_type: p.target_type || "class",
            school_id: p.school_id || null,
            region: p.region || null,
            recommendation_key: p.recommendation_key || null,
            source_type: p.source_type || "custom",
          });
          UI.toast(p.mode === "accept" ? "Recommendation accepted and saved!" : "Custom intervention created.", "success");
        }
        UI.closeModal();
        App.refresh();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });
  }

  async function rejectRecommendation(idx) {
    const r = recCache[idx];
    if (!r) return;
    const reason = prompt(`Optional reason for dismissing "${r.title}":`, "Already covered in current lesson plan");
    if (reason === null) return;
    try {
      await API.post("/api/planner/recommendations/reject", {
        recommendation_key: r.recommendation_key,
        reason,
      });
      UI.toast("Recommendation dismissed.", "info");
      App.refresh();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  async function restoreRecommendation(idx) {
    const r = recCache[idx];
    if (!r) return;
    try {
      await API.del(`/api/planner/recommendations/reject/${encodeURIComponent(r.recommendation_key)}`);
      UI.toast("Recommendation restored.", "success");
      App.refresh();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  async function deletePlan(id) {
    if (!confirm("Delete this intervention plan?")) return;
    try {
      await API.del(`/api/interventions/${id}`);
      UI.toast("Intervention plan deleted.", "success");
      App.refresh();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  function scheduleFromPlanner(idx) {
    const a = alertCache[idx];
    if (a) AdminViews.openScheduleTrainingModal(a);
  }

  return {
    renderPlanner,
    openAcceptModal,
    openCustomPlanModal,
    openEditPlanModal,
    rejectRecommendation,
    restoreRecommendation,
    deletePlan,
    scheduleFromPlanner,
  };
})();
