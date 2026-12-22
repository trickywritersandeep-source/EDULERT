/* EDULERT — Encouraging Student Portal (Slide 4: Student portal feature) */
const StudentViews = (() => {
  let cachedOverview = null;
  let chatHistory = [];

  async function fetchOverview(force = false) {
    if (!force && cachedOverview) return cachedOverview;
    cachedOverview = await API.get("/api/student/overview");
    return cachedOverview;
  }

  function clearCache() {
    cachedOverview = null;
    chatHistory = [];
  }

  function priorityChip(p) {
    if (p === "HIGH") return `<span class="badge badge-high">High Focus</span>`;
    if (p === "MEDIUM") return `<span class="badge badge-watch">Practice Next</span>`;
    return `<span class="badge badge-ok">On Track</span>`;
  }

  function fmtMd(text) {
    return UI.esc(text || "")
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\*(.+?)\*/g, "<em>$1</em>")
      .replace(/\n/g, "<br/>");
  }

  async function renderHome(container, state) {
    UI.loading(container, "Loading your personal progress...");
    const data = await fetchOverview(true);
    if (data.empty) {
      container.innerHTML = `<div class="card empty-state"><h3>No assessment records linked yet</h3><p>${UI.esc(data.message)}</p></div>`;
      return;
    }
    const s = data.student;
    const diff = s.peer_avg !== null ? Number((s.overall_avg - s.peer_avg).toFixed(1)) : null;

    container.innerHTML = `
      <div class="student-hero">
        <div>
          <h2>Welcome, ${UI.esc(state.user.name.split("(")[0].trim())}!</h2>
          <p>${UI.esc(s.school_name)} · ${UI.esc(s.grade)} · Keep practicing one topic at a time — small steady steps build mastery.</p>
        </div>
        <div class="student-hero-badge">
          <div>Student ID: ${UI.esc(s.student_id)}</div>
          <div style="font-weight:500;opacity:0.85;">${UI.esc(s.total_assessments)} assessments tracked</div>
        </div>
      </div>

      <div class="grid grid-kpi">
        <div class="kpi-card">
          <div class="kpi-label">My Average Score</div>
          <div class="kpi-value">${s.overall_avg}%</div>
          <div class="kpi-meta">${UI.trendPill(s.recent_delta)}<span>vs. first recorded test</span></div>
        </div>
        <div class="kpi-card indigo">
          <div class="kpi-label">Next Score Estimate</div>
          <div class="kpi-value">${s.predicted_next}%</div>
          <div class="kpi-meta"><span>Confidence: ${UI.esc(s.confidence)} · Trend: ${UI.esc(s.trend_label)}</span></div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-label">Strongest Subject</div>
          <div class="kpi-value sm">${UI.esc(s.strongest_subject)}</div>
          <div class="kpi-meta"><span>${s.strongest_score}% average</span></div>
        </div>
        <div class="kpi-card amber">
          <div class="kpi-label">Best Next Focus Topic</div>
          <div class="kpi-value sm">${UI.esc(s.focus_topic)}</div>
          <div class="kpi-meta"><span>${UI.esc(s.focus_subject)} · ${s.focus_score}% avg</span></div>
        </div>
      </div>

      <div class="grid grid-main-side mt-18">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">My Learning Progress Over Time</h3>
              <p class="card-subtitle">Each point shows your average across recorded assessments${s.peer_avg !== null ? ` (anonymous grade avg: ${s.peer_avg}%)` : ""}.</p>
            </div>
            ${diff !== null ? `<span class="badge badge-neutral">${diff >= 0 ? `+${diff}` : diff} pts vs grade avg</span>` : ""}
          </div>
          ${data.trend_series.length
            ? `<div class="chart-box"><canvas id="ch-student-trend"></canvas></div>`
            : `<div class="empty-state"><p>Assessment dates are not recorded in this dataset.</p></div>`}
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Subject Snapshot</h3>
              <p class="card-subtitle">Where you shine and where practice helps most.</p>
            </div>
          </div>
          <div class="completeness-list">
            ${data.subject_stats.map((sub) => `
              <div class="comp-row" style="grid-template-columns: 118px 1fr 48px;">
                <strong style="font-size:12.5px;">${UI.esc(sub.subject)}</strong>
                <div class="comp-track">
                  <div class="comp-fill ${sub.avg_score >= 70 ? "complete" : (sub.avg_score >= 50 ? "partial" : "missing")}" style="width:${Math.min(100, sub.avg_score)}%;${sub.avg_score < 50 ? "background:#204ce5;" : ""}"></div>
                </div>
                <span class="text-right" style="font-weight:700;">${sub.avg_score}%</span>
              </div>
            `).join("")}
          </div>
          <div class="equity-note-box">
            <strong>Growth Tip:</strong> Focus first on <b>${UI.esc(s.focus_topic)}</b> (${UI.esc(s.focus_subject)}) — practicing 15 minutes a day can make a big difference on your next test.
          </div>
          <button type="button" class="btn btn-primary btn-block mt-12" onclick="App.navigate('student-topics')">Open Topics to Practice</button>
        </div>
      </div>

      <div class="info-banner muted mt-18" style="background:#fff;border:1px solid var(--border);color:var(--text-secondary);">
        <div><strong>Privacy &amp; Honest Data:</strong> ${UI.esc(data.data_note)} Only you, your assigned teachers, and school administrators can view your progress.</div>
      </div>
    `;

    if (data.trend_series.length) {
      Charts.renderTrendLine("ch-student-trend", data.trend_series, {
        label: "My Score (%)",
        minY: 0,
        predictedNext: s.predicted_next,
      });
    }
  }

  async function renderTopics(container) {
    UI.loading(container, "Preparing your topic practice guide...");
    const data = await fetchOverview();
    if (data.empty) {
      container.innerHTML = `<div class="card empty-state"><p>${UI.esc(data.message)}</p></div>`;
      return;
    }

    container.innerHTML = `
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Topics Ranked by Practice Priority</h3>
            <p class="card-subtitle">Start with <b>High Focus</b> topics first. Every topic includes concrete practice ideas.</p>
          </div>
        </div>
        <div class="group-grid">
          ${data.topic_stats.map((t) => `
            <div class="group-card sev-${t.priority.toLowerCase()}">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
                <div>
                  <div class="muted" style="font-size:11.5px;font-weight:700;text-transform:uppercase;">${UI.esc(t.subject)}</div>
                  <h4 style="font-size:15.5px;margin-top:2px;">${UI.esc(t.topic)}</h4>
                </div>
                ${priorityChip(t.priority)}
              </div>
              <div style="display:flex;gap:14px;font-size:12.5px;color:var(--text-secondary);">
                <span>Avg: <strong>${t.avg_score}%</strong></span>
                <span>Latest: <strong>${t.latest_score}%</strong></span>
                <span>${t.assessments} test(s)</span>
              </div>
              <div class="comp-track">
                <div class="comp-fill ${t.avg_score >= 62 ? "complete" : (t.avg_score >= 45 ? "partial" : "missing")}" style="width:${Math.min(100, t.avg_score)}%;${t.avg_score < 45 ? "background:#111214;" : ""}"></div>
              </div>
              <div style="font-size:12.5px;color:var(--text-secondary);">
                <strong>Suggested Practice:</strong>
                <ul style="margin:6px 0 0;padding-left:18px;line-height:1.45;">
                  ${t.practice_tips.slice(0, 2).map((tip) => `<li>${UI.esc(tip)}</li>`).join("")}
                </ul>
              </div>
            </div>
          `).join("")}
        </div>
      </div>

      <div class="card mt-18">
        <div class="card-header">
          <div>
            <h3 class="card-title">Recent Assessment History</h3>
            <p class="card-subtitle">Your 10 most recent recorded scores.</p>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr><th>Date</th><th>Assessment</th><th>Subject</th><th>Topic</th><th>Marks</th><th class="text-right">Score %</th></tr>
            </thead>
            <tbody>
              ${data.recent_assessments.map((a) => `
                <tr>
                  <td>${UI.esc(a.date)}</td>
                  <td><strong>${UI.esc(a.assessment_name)}</strong></td>
                  <td>${UI.esc(a.subject)}</td>
                  <td>${UI.esc(a.topic)}</td>
                  <td>${UI.esc(a.marks)}</td>
                  <td class="text-right"><strong>${a.percentage}%</strong></td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  async function renderSupportPlan(container) {
    UI.loading(container, "Loading your support plan...");
    const data = await fetchOverview();
    if (data.empty) {
      container.innerHTML = `<div class="card empty-state"><p>${UI.esc(data.message)}</p></div>`;
      return;
    }

    container.innerHTML = `
      <div class="grid grid-2">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">My Support Activities</h3>
              <p class="card-subtitle">Extra revision, practice sets, and sessions assigned by your teachers.</p>
            </div>
          </div>
          ${data.interventions.length ? `
            <div class="alert-list">
              ${data.interventions.map((it) => `
                <div class="alert-card">
                  <div class="alert-card-top">
                    <div>
                      <div class="alert-card-title">${UI.esc(it.activity_title)}</div>
                      <div class="alert-card-meta">${UI.esc(it.subject || "")}${it.topic ? ` · ${UI.esc(it.topic)}` : ""} · ${UI.esc(it.strategy_type || "")}</div>
                    </div>
                    ${UI.statusBadge(it.status)}
                  </div>
                  ${it.practice_exercises ? `<div style="font-size:12.5px;margin-top:6px;"><b>Practice:</b> ${UI.esc(it.practice_exercises)}</div>` : ""}
                  ${it.revision_materials ? `<div style="font-size:12.5px;margin-top:4px;"><b>Revision:</b> ${UI.esc(it.revision_materials)}</div>` : ""}
                  ${it.gain !== null ? `<div style="font-size:12.5px;margin-top:6px;color:#059669;"><b>Observed change:</b> ${it.baseline_score}% → ${it.followup_score}% (${it.gain >= 0 ? "+" : ""}${it.gain} pts)</div>` : ""}
                </div>
              `).join("")}
            </div>
          ` : `
            <div class="empty-state">
              <h4>No teacher-assigned plans yet</h4>
              <p>Start with your top focus topic: <strong>${UI.esc(data.student.focus_topic)}</strong> (${UI.esc(data.student.focus_subject)}).</p>
              <button type="button" class="btn btn-primary btn-sm mt-12" onclick="App.navigate('student-topics')">View Practice Tips</button>
            </div>
          `}
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Teacher Feedback &amp; Notes</h3>
              <p class="card-subtitle">Helpful observations shared by your educators.</p>
            </div>
          </div>
          ${data.remarks.length ? `
            <div class="alert-list">
              ${data.remarks.map((r) => `
                <div class="alert-card">
                  <div class="alert-card-top">
                    <strong>${UI.esc(r.author_name)}</strong>
                    <span class="badge badge-neutral">${UI.esc(r.tag || "Feedback")}</span>
                  </div>
                  <div style="font-size:13px;color:var(--text-secondary);margin-top:4px;">${UI.esc(r.remark)}</div>
                  <div class="muted" style="font-size:11px;margin-top:6px;">${UI.esc(r.subject || "")}${r.topic ? ` · ${UI.esc(r.topic)}` : ""} · ${UI.fmtDate(r.created_at)}</div>
                </div>
              `).join("")}
            </div>
          ` : `<div class="empty-state"><p>No teacher remarks recorded yet.</p></div>`}
        </div>
      </div>
    `;
  }

  function renderStudyHelper(container) {
    const prompts = [
      "Which topics should I practice first?",
      "What is my strongest subject?",
      "How is my progress trend?",
      "Do I have a support plan?",
      "What is my attendance rate?",
    ];

    container.innerHTML = `
      <div class="chat-shell">
        <div class="card chat-card" style="display:flex;flex-direction:column;height:520px;padding:0;overflow:hidden;">
          <div style="padding:14px 18px;border-bottom:1px solid var(--border);background:var(--surface-alt);">
            <strong>Personal Study Helper</strong>
            <div class="muted" style="font-size:12px;">Answers strictly from <b>your own</b> assessment records. Never shares classmates' scores or invents missing data.</div>
          </div>
          <div id="stu-chat-log" style="flex:1;overflow-y:auto;padding:16px;display:flex;flex-direction:column;gap:10px;">
            ${chatHistory.length ? chatHistory.map((m) => `
              <div style="align-self:${m.role === "user" ? "flex-end" : "flex-start"};max-width:85%;padding:10px 14px;border-radius:12px;background:${m.role === "user" ? "var(--primary)" : "var(--surface-alt)"};color:${m.role === "user" ? "#fff" : "var(--text)"};border:${m.role === "user" ? "none" : "1px solid var(--border)"};font-size:13.5px;line-height:1.5;">
                ${m.tag ? `<div style="font-size:10px;font-weight:800;text-transform:uppercase;letter-spacing:0.05em;color:var(--primary);margin-bottom:4px;">${UI.esc(m.tag)}</div>` : ""}
                ${fmtMd(m.text)}
              </div>
            `).join("") : `
              <div class="empty-state" style="margin:auto;">
                <h4>Ask about your learning progress</h4>
                <p>Click a suggested question on the right or type your own below.</p>
              </div>
            `}
          </div>
          <form id="stu-chat-form" class="chat-input-bar">
            <input type="text" id="stu-chat-input" placeholder="Ask about your weak topics, practice tips, or trend..." maxlength="500" required />
            <button type="submit" class="btn btn-primary">Ask</button>
          </form>
        </div>

        <div class="card">
          <h3 class="card-title" style="margin-bottom:6px;">Suggested Questions</h3>
          <p class="card-subtitle" style="margin-bottom:12px;">Tap any prompt to get an instant personal summary.</p>
          ${prompts.map((p) => `<button type="button" class="prompt-btn stu-prompt-btn">${UI.esc(p)}</button>`).join("")}
        </div>
      </div>
    `;

    const sendQuestion = async (q) => {
      if (!q.trim()) return;
      chatHistory.push({ role: "user", text: q });
      renderStudyHelper(container);
      try {
        const res = await API.post("/api/student/assistant", { question: q });
        chatHistory.push({ role: "assistant", text: res.answer, tag: res.tag });
      } catch (err) {
        chatHistory.push({ role: "assistant", text: err.message, tag: "Error" });
      }
      renderStudyHelper(container);
      const log = document.getElementById("stu-chat-log");
      if (log) log.scrollTop = log.scrollHeight;
    };

    document.getElementById("stu-chat-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const inp = document.getElementById("stu-chat-input");
      sendQuestion(inp.value);
    });
    container.querySelectorAll(".stu-prompt-btn").forEach((btn) => {
      btn.addEventListener("click", () => sendQuestion(btn.textContent));
    });
  }

  return { renderHome, renderTopics, renderSupportPlan, renderStudyHelper, clearCache };
})();
