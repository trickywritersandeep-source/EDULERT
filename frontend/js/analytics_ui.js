/* EDULERT — Phase 3: Learning Gap Radar, Performance Analytics & Predictive Risk Lab */
const AnalyticsUI = (() => {
  let riskModelChoice = "auto";
  let riskThreshold = 50;

  function renderCompatWarnings(compat) {
    const warnings = compat?.warnings || [];
    if (!warnings.length) return "";
    return `
      <div class="alert-list mb-14">
        ${warnings.map((w) => `
          <div class="info-banner ${w.severity === "warning" ? "amber" : ""}" style="margin-bottom:0;">
            <div>
              <strong>${UI.esc(w.title)}</strong>
              ${UI.esc(w.message)}
            </div>
          </div>
        `).join("")}
      </div>
    `;
  }

  function severityBadge(sev) {
    const s = String(sev || "").toLowerCase();
    if (s === "critical") return `<span class="badge badge-high">Critical</span>`;
    if (s === "high") return `<span class="badge badge-watch" style="background:#ffedd5;color:#c2410c;border-color:#fdba74;">High</span>`;
    if (s === "medium") return `<span class="badge badge-watch">Medium</span>`;
    return `<span class="badge badge-ok">Low</span>`;
  }

  function evidenceChip(ev) {
    const colors = {
      repeated_low: "badge-high",
      declining_trend: "badge-high",
      sudden_drop: "badge-watch",
      competency_gap: "badge-watch",
      high_volatility: "badge-progress",
      below_peer: "badge-neutral",
      stable: "badge-ok",
    };
    return `<span class="badge ${colors[ev.type] || "badge-neutral"}" title="${UI.esc(ev.detail)}">${UI.esc(ev.label)}</span>`;
  }

  async function renderGapRadar(container, state) {
    UI.loading(container, "Scanning subjects, topics, and competencies for learning gaps...");
    const qs = UI.queryString(state.filters);
    const data = await API.get(`/api/intelligence/gap-radar${qs}`);
    if (data.empty) {
      container.innerHTML = `<div class="card empty-state"><h3>No matching records</h3><p>${UI.esc(data.message)}</p></div>`;
      return;
    }

    const sc = data.severity_counts;
    const isDemo = data.dataset.source_type === "demo";
    const gt = data.grade_topic_heatmap;
    const rh = data.region_subject_heatmap;

    container.innerHTML = `
      ${isDemo ? `<div class="info-banner amber"><div><strong>Demonstration Data</strong>Gap metrics below are computed from the built-in 3-year demo dataset. Upload real records in Dataset Management to inspect your school's actual gaps.</div></div>` : ""}
      ${renderCompatWarnings(data.compatibility)}

      <div class="grid grid-kpi mb-14">
        <div class="kpi-card red">
          <div class="kpi-label">Critical Gaps</div>
          <div class="kpi-value">${sc.Critical}</div>
          <div class="kpi-meta"><span>Avg &lt;42% or ≥60% struggling</span></div>
        </div>
        <div class="kpi-card amber">
          <div class="kpi-label">High Gaps</div>
          <div class="kpi-value">${sc.High}</div>
          <div class="kpi-meta"><span>Avg &lt;52% or ≥42% struggling</span></div>
        </div>
        <div class="kpi-card indigo">
          <div class="kpi-label">Medium Gaps</div>
          <div class="kpi-value">${sc.Medium}</div>
          <div class="kpi-meta"><span>Avg &lt;64% or ≥25% struggling</span></div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-label">Low / Healthy</div>
          <div class="kpi-value">${sc.Low}</div>
          <div class="kpi-meta"><span>Of ${sc.total} competencies tracked</span></div>
        </div>
      </div>

      <div class="grid grid-2">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Weakest Topics &amp; Competencies (Avg %)</h3>
              <p class="card-subtitle">Normalized to percentage so mixed max-marks assessments compare fairly.</p>
            </div>
          </div>
          <div class="chart-box tall"><canvas id="ch-gap-topics"></canvas></div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Subject Gap Breakdown</h3>
              <p class="card-subtitle">% of ${UI.esc(data.unit_label)} scoring below ${data.proficiency_threshold}% threshold</p>
            </div>
          </div>
          <div class="chart-box tall"><canvas id="ch-gap-subjects"></canvas></div>
        </div>
      </div>

      <div class="card mt-18">
        <div class="card-header">
          <div>
            <h3 class="card-title">Learning Gap Radar — Competency Table</h3>
            <p class="card-subtitle">Counts show unique <b>${UI.esc(data.unit_label)}</b> below ${data.proficiency_threshold}% proficiency.</p>
          </div>
        </div>
        <div class="toolbar">
          <div class="chip-row" id="gap-sev-chips">
            <button class="chip active" data-sev="all">All (${sc.total})</button>
            <button class="chip" data-sev="Critical">Critical (${sc.Critical})</button>
            <button class="chip" data-sev="High">High (${sc.High})</button>
            <button class="chip" data-sev="Medium">Medium (${sc.Medium})</button>
            <button class="chip" data-sev="Low">Low (${sc.Low})</button>
          </div>
          <input type="search" id="gap-search" class="search-input" placeholder="Search subject or competency..." />
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Severity</th>
                <th>Subject</th>
                <th>Topic / Competency</th>
                <th>Avg %</th>
                <th>Median %</th>
                <th>Struggling (${UI.esc(data.unit_label)})</th>
                <th>Trend</th>
              </tr>
            </thead>
            <tbody id="gap-tbody"></tbody>
          </table>
        </div>
      </div>

      <div class="card mt-18">
        <div class="card-header">
          <div>
            <h3 class="card-title">Grade × Weakest Competencies Heatmap</h3>
            <p class="card-subtitle">Average score (%) across the lowest-scoring topics.</p>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Grade</th>
                ${gt.topics.map((t) => `<th class="text-center" style="font-size:10.5px;">${UI.esc(t)}</th>`).join("")}
              </tr>
            </thead>
            <tbody>
              ${gt.rows.map((r) => `
                <tr>
                  <td><strong>${UI.esc(r.grade)}</strong></td>
                  ${gt.topics.map((t) => {
                    const v = r.values[t];
                    return `<td class="heatmap-cell ${UI.heatClass(v)}">${v !== null && v !== undefined ? `${v}%` : "—"}</td>`;
                  }).join("")}
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>

      ${rh ? `
      <div class="card mt-18">
        <div class="card-header">
          <div>
            <h3 class="card-title">Regional × Subject Heatmap</h3>
            <p class="card-subtitle">Geographic comparison of average mastery (%)</p>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr><th>Region</th>${rh.subjects.map((s) => `<th class="text-center">${UI.esc(s)}</th>`).join("")}</tr>
            </thead>
            <tbody>
              ${rh.rows.map((r) => `
                <tr>
                  <td><strong>${UI.esc(r.region)}</strong></td>
                  ${rh.subjects.map((s) => {
                    const v = r.values[s];
                    return `<td class="heatmap-cell ${UI.heatClass(v)}">${v !== null && v !== undefined ? `${v}%` : "—"}</td>`;
                  }).join("")}
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
      ` : ""}
    `;

    const drawTable = (sev = "all") => {
      const q = (document.getElementById("gap-search").value || "").trim().toLowerCase();
      const filtered = data.competencies.filter((c) => {
        if (sev !== "all" && c.severity !== sev) return false;
        if (!q) return true;
        return c.subject.toLowerCase().includes(q) || c.topic.toLowerCase().includes(q);
      });
      const tb = document.getElementById("gap-tbody");
      tb.innerHTML = filtered.length ? filtered.map((c) => `
        <tr>
          <td>${severityBadge(c.severity)}</td>
          <td>${UI.esc(c.subject)}</td>
          <td><strong>${UI.esc(c.topic)}</strong><div class="muted" style="font-size:11px;">${c.record_count} assessments · σ=${c.std_dev}</div></td>
          <td><strong>${c.avg_score}%</strong></td>
          <td>${c.median_score}%</td>
          <td><b>${c.struggling_count}/${c.unit_count}</b> <span class="badge ${c.struggling_pct >= 50 ? "badge-high" : c.struggling_pct >= 30 ? "badge-watch" : "badge-ok"}">${c.struggling_pct}%</span></td>
          <td>${c.trend_delta !== null ? UI.trendPill(c.trend_delta) : `<span class="muted">${UI.esc(c.trend_label)}</span>`}</td>
        </tr>
      `).join("") : `<tr><td colspan="7" class="text-center muted" style="padding:20px;">No competencies match this filter.</td></tr>`;
    };

    let curSev = "all";
    drawTable(curSev);
    document.querySelectorAll("#gap-sev-chips .chip").forEach((b) => {
      b.addEventListener("click", () => {
        document.querySelectorAll("#gap-sev-chips .chip").forEach((x) => x.classList.remove("active"));
        b.classList.add("active");
        curSev = b.dataset.sev;
        drawTable(curSev);
      });
    });
    document.getElementById("gap-search").addEventListener("input", () => drawTable(curSev));

    const topWeak = data.competencies.slice(0, 10);
    Charts.renderHorizontalBars(
      "ch-gap-topics",
      topWeak.map((c) => `${c.topic} (${c.subject.slice(0, 4)})`),
      topWeak.map((c) => c.avg_score),
      { label: "Average Score", barThickness: 18 }
    );
    Charts.renderGroupedBars(
      "ch-gap-subjects",
      data.subjects.map((s) => s.subject),
      [
        { label: "Avg Score %", data: data.subjects.map((s) => s.avg_score), backgroundColor: "#2563eb", borderRadius: 6 },
        { label: `Struggling %`, data: data.subjects.map((s) => s.struggling_pct), backgroundColor: "#dc2626", borderRadius: 6 },
      ]
    );
  }

  async function renderPerformance(container, state) {
    UI.loading(container, "Computing cross-grade, subject, school, and regional analytics...");
    const qs = UI.queryString(state.filters);
    const data = await API.get(`/api/intelligence/performance${qs}`);
    if (data.empty) {
      container.innerHTML = `<div class="card empty-state"><h3>No matching records</h3><p>${UI.esc(data.message)}</p></div>`;
      return;
    }

    const rh = data.region_subject_heatmap;
    container.innerHTML = `
      ${renderCompatWarnings(data.compatibility)}

      <div class="grid grid-kpi mb-14">
        <div class="kpi-card">
          <div class="kpi-label">Filtered Average</div>
          <div class="kpi-value">${data.overall_avg}%</div>
          <div class="kpi-meta"><span>Proficiency: ${data.proficiency_rate}%</span></div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-label">Improving Segments</div>
          <div class="kpi-value">${data.improving.length}</div>
          <div class="kpi-meta"><span>≥ +2 pts over period</span></div>
        </div>
        <div class="kpi-card red">
          <div class="kpi-label">Declining Segments</div>
          <div class="kpi-value">${data.declining.length}</div>
          <div class="kpi-meta"><span>≤ −2 pts over period</span></div>
        </div>
        <div class="kpi-card indigo">
          <div class="kpi-label">Assessment Periods</div>
          <div class="kpi-value">${data.by_assessment.length}</div>
          <div class="kpi-meta"><span>${data.compatibility.record_count.toLocaleString()} records</span></div>
        </div>
      </div>

      <div class="grid grid-main-side">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Historical Trend Across Assessments</h3>
              <p class="card-subtitle">Normalized average score (%) and proficiency rate</p>
            </div>
          </div>
          ${data.by_assessment.length
            ? `<div class="chart-box"><canvas id="ch-perf-trend"></canvas></div>`
            : `<div class="empty-state"><p>No assessment dates or names available.</p></div>`}
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Grade-Wise Comparison</h3>
              <p class="card-subtitle">Average score (%) vs. proficiency rate</p>
            </div>
          </div>
          ${data.by_grade.length
            ? `<div class="chart-box"><canvas id="ch-perf-grades"></canvas></div>`
            : `<div class="empty-state"><p>No grade column in active dataset.</p></div>`}
        </div>
      </div>

      <div class="grid grid-2 mt-18">
        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">Top Improving Trends</h3><p class="card-subtitle">Largest positive shifts between earliest and latest assessments</p></div>
          </div>
          <div class="alert-list">
            ${data.improving.length ? data.improving.map((m) => `
              <div style="display:flex;justify-content:space-between;align-items:center;padding:9px 12px;border-radius:8px;background:#f0fdfa;border:1px solid #99f6e4;">
                <div><strong>${UI.esc(m.name)}</strong> <span class="badge badge-neutral" style="margin-left:4px;">${UI.esc(m.dimension)}</span></div>
                <div style="display:flex;align-items:center;gap:8px;"><span>${m.avg_score}%</span>${UI.trendPill(m.trend_delta)}</div>
              </div>
            `).join("") : `<div class="muted">No segments improved by ≥2 pts (or dates are unavailable).</div>`}
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">Declining Trends to Watch</h3><p class="card-subtitle">Segments losing momentum over recorded assessments</p></div>
          </div>
          <div class="alert-list">
            ${data.declining.length ? data.declining.map((m) => `
              <div style="display:flex;justify-content:space-between;align-items:center;padding:9px 12px;border-radius:8px;background:#fef2f2;border:1px solid #fecaca;">
                <div><strong>${UI.esc(m.name)}</strong> <span class="badge badge-neutral" style="margin-left:4px;">${UI.esc(m.dimension)}</span></div>
                <div style="display:flex;align-items:center;gap:8px;"><span>${m.avg_score}%</span>${UI.trendPill(m.trend_delta)}</div>
              </div>
            `).join("") : `<div class="muted">No segments declined by ≥2 pts (or dates are unavailable).</div>`}
          </div>
        </div>
      </div>

      ${data.by_school.length ? `
      <div class="card mt-18">
        <div class="card-header">
          <div><h3 class="card-title">School Performance Comparison</h3><p class="card-subtitle">Ranked by normalized average score (%)</p></div>
        </div>
        <div class="chart-box"><canvas id="ch-perf-schools"></canvas></div>
      </div>
      ` : ""}

      ${rh ? `
      <div class="card mt-18">
        <div class="card-header">
          <div><h3 class="card-title">Regional × Subject Heatmap</h3><p class="card-subtitle">Compare district/block outcomes across subjects</p></div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Region</th>${rh.subjects.map((s) => `<th class="text-center">${UI.esc(s)}</th>`).join("")}</tr></thead>
            <tbody>
              ${rh.rows.map((r) => `
                <tr>
                  <td><strong>${UI.esc(r.region)}</strong></td>
                  ${rh.subjects.map((s) => {
                    const v = r.values[s];
                    return `<td class="heatmap-cell ${UI.heatClass(v)}">${v !== null && v !== undefined ? `${v}%` : "—"}</td>`;
                  }).join("")}
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
      ` : ""}
    `;

    if (data.by_assessment.length) {
      Charts.renderTrendLine("ch-perf-trend", data.by_assessment, { showProficiency: true, minY: 20 });
    }
    if (data.by_grade.length) {
      Charts.renderGroupedBars(
        "ch-perf-grades",
        data.by_grade.map((g) => g.grade),
        [
          { label: "Avg Score %", data: data.by_grade.map((g) => g.avg_score), backgroundColor: "#2563eb", borderRadius: 6 },
          { label: "Proficiency %", data: data.by_grade.map((g) => g.proficiency_rate), backgroundColor: "#0d9488", borderRadius: 6 },
        ]
      );
    }
    if (data.by_school.length) {
      Charts.renderHorizontalBars(
        "ch-perf-schools",
        data.by_school.map((s) => s.school_name),
        data.by_school.map((s) => s.avg_score),
        { label: "Average Score" }
      );
    }
  }

  async function renderPredictiveRisk(container, state) {
    UI.loading(container, "Evaluating predictive risk models on historical assessments...");
    const qs = UI.queryString({
      ...state.filters,
      at_risk_threshold: riskThreshold,
      model: riskModelChoice,
    });
    const data = await API.get(`/api/intelligence/predictive-risk${qs}`);
    if (data.empty) {
      container.innerHTML = `<div class="card empty-state"><h3>No matching records</h3><p>${UI.esc(data.message)}</p></div>`;
      return;
    }

    const isML = data.ml_used;
    const ts = data.training_summary;
    const activeModelKey = data.selected_method.replace(/^ml_/, "");
    const activeModel = data.models_report?.[activeModelKey];

    container.innerHTML = `
      <div class="info-banner ${isML ? "teal" : "amber"}">
        <div>
          <strong>${isML ? `Real Machine Learning Active: ${UI.esc(data.selected_label)}` : "Rule-Based Baseline Estimate Active"}</strong>
          ${isML
            ? `Trained on <b>${ts.window_count}</b> zero-leakage historical windows across <b>${ts.entity_count}</b> ${UI.esc(data.granularity)}s (75% train / 25% holdout test split by entity). Attendance data is <b>not used</b>.`
            : `${UI.esc(data.fallback_reason || "Insufficient labeled historical data for ML.")} Probabilities are clearly labeled as <b>Rule-Based Estimates</b> — no accuracy metrics are fabricated.`}
        </div>
        <span class="badge ${isML ? "badge-uploaded" : "badge-demo"}">${isML ? "ML PROBABILITY" : "RULE-BASED BASELINE"}</span>
      </div>

      ${renderCompatWarnings(data.compatibility)}

      <div class="card mb-14">
        <div style="display:flex;flex-wrap:wrap;gap:16px;align-items:flex-end;justify-content:space-between;">
          <div style="display:flex;flex-wrap:wrap;gap:14px;">
            <div class="field">
              <label>Prediction Method</label>
              <select id="risk-model-select">
                <option value="auto" ${riskModelChoice === "auto" ? "selected" : ""}>Auto (Best Validated Model)</option>
                <option value="logistic_regression" ${riskModelChoice === "logistic_regression" ? "selected" : ""}>Logistic Regression (ML)</option>
                <option value="random_forest" ${riskModelChoice === "random_forest" ? "selected" : ""}>Random Forest (ML)</option>
                <option value="rule_based" ${riskModelChoice === "rule_based" ? "selected" : ""}>Rule-Based Baseline</option>
              </select>
            </div>
            <div class="field">
              <label>At-Risk Threshold</label>
              <select id="risk-thresh-select">
                <option value="45" ${riskThreshold === 45 ? "selected" : ""}>&lt; 45% (Urgent)</option>
                <option value="50" ${riskThreshold === 50 ? "selected" : ""}>&lt; 50% (Standard)</option>
                <option value="55" ${riskThreshold === 55 ? "selected" : ""}>&lt; 55% (Early Warning)</option>
                <option value="60" ${riskThreshold === 60 ? "selected" : ""}>&lt; 60% (Proactive)</option>
              </select>
            </div>
          </div>
          <div class="muted" style="font-size:12px;">Granularity: <b>${UI.esc(data.granularity)}</b> · Target: ${UI.esc(ts.target_definition)}</div>
        </div>
      </div>

      <div class="grid grid-kpi mb-14">
        <div class="kpi-card red">
          <div class="kpi-label">High Risk (≥68%)</div>
          <div class="kpi-value">${data.counts.high_risk}</div>
          <div class="kpi-meta"><span>Of ${data.counts.total} ${UI.esc(data.granularity)}s</span></div>
        </div>
        <div class="kpi-card amber">
          <div class="kpi-label">Watchlist (40–67%)</div>
          <div class="kpi-value">${data.counts.watchlist}</div>
          <div class="kpi-meta"><span>Needs proactive check-in</span></div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-label">On Track (&lt;40%)</div>
          <div class="kpi-value">${data.counts.on_track}</div>
          <div class="kpi-meta"><span>Low predicted risk</span></div>
        </div>
        <div class="kpi-card indigo">
          <div class="kpi-label">${isML ? "Holdout F1 / AUC" : "Baseline Mode"}</div>
          <div class="kpi-value sm">${isML && activeModel ? `${activeModel.metrics.f1.toFixed(2)} / ${activeModel.metrics.roc_auc !== null ? activeModel.metrics.roc_auc.toFixed(2) : "—"}` : "Rule-Based"}</div>
          <div class="kpi-meta"><span>${isML && activeModel ? `Accuracy ${(activeModel.metrics.accuracy * 100).toFixed(1)}% (n=${activeModel.test_samples})` : `${ts.window_count} historical windows`}</span></div>
        </div>
      </div>

      ${isML && Object.keys(data.models_report || {}).length ? `
        <div class="grid grid-main-side mb-14">
          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">Measured Holdout Model Evaluation (No Leakage)</h3>
                <p class="card-subtitle">Evaluated on unseen ${UI.esc(data.granularity)}s held out from training.</p>
              </div>
            </div>
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th>Model</th><th>Accuracy</th><th>Precision</th><th>Recall</th><th>F1</th><th>ROC-AUC</th><th>Test n</th></tr></thead>
                <tbody>
                  ${Object.entries(data.models_report).map(([k, m]) => `
                    <tr style="${k === activeModelKey ? "background:#f0fdfa;" : ""}">
                      <td><strong>${UI.esc(m.name)}</strong> ${k === activeModelKey ? `<span class="badge badge-ok" style="margin-left:4px;">Selected</span>` : ""}</td>
                      <td>${(m.metrics.accuracy * 100).toFixed(1)}%</td>
                      <td>${(m.metrics.precision * 100).toFixed(1)}%</td>
                      <td>${(m.metrics.recall * 100).toFixed(1)}%</td>
                      <td><strong>${m.metrics.f1.toFixed(3)}</strong></td>
                      <td>${m.metrics.roc_auc !== null ? m.metrics.roc_auc.toFixed(3) : "—"}</td>
                      <td>${m.test_samples}</td>
                    </tr>
                  `).join("")}
                </tbody>
              </table>
            </div>
            ${activeModel ? `
              <div style="margin-top:12px;display:flex;gap:14px;flex-wrap:wrap;font-size:12.5px;color:#334155;">
                <span><b>Confusion Matrix (${UI.esc(activeModel.name)}):</b></span>
                <span>TP (Caught At-Risk): <b>${activeModel.metrics.confusion_matrix.tp}</b></span>
                <span>FN (Missed): <b>${activeModel.metrics.confusion_matrix.fn}</b></span>
                <span>FP (False Alarm): <b>${activeModel.metrics.confusion_matrix.fp}</b></span>
                <span>TN (Correct Safe): <b>${activeModel.metrics.confusion_matrix.tn}</b></span>
              </div>
            ` : ""}
          </div>

          <div class="card">
            <div class="card-header">
              <div><h3 class="card-title">Model Feature Importance (%)</h3><p class="card-subtitle">What signals drove ${UI.esc(data.selected_label)} predictions</p></div>
            </div>
            <div class="chart-box short"><canvas id="ch-risk-imp"></canvas></div>
          </div>
        </div>
      ` : ""}

      <div class="grid grid-main-side mb-14">
        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">Risk Distribution</h3><p class="card-subtitle">Across tracked ${UI.esc(data.granularity)}s</p></div>
          </div>
          <div class="chart-box short"><canvas id="ch-risk-dist"></canvas></div>
        </div>

        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">Regional Risk Rollup</h3><p class="card-subtitle">${data.regional_risk?.length ? "Share predicted High Risk by region" : "No region column present"}</p></div>
          </div>
          ${data.regional_risk?.length ? `
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th>Region</th><th>Total</th><th>High Risk</th><th>Watchlist</th><th>Avg Risk Prob</th></tr></thead>
                <tbody>
                  ${data.regional_risk.map((rr) => `
                    <tr>
                      <td><strong>${UI.esc(rr.region)}</strong></td>
                      <td>${rr.total}</td>
                      <td><span class="badge ${rr.high_risk_pct >= 25 ? "badge-high" : "badge-watch"}">${rr.high_risk} (${rr.high_risk_pct}%)</span></td>
                      <td>${rr.watchlist}</td>
                      <td><strong>${rr.avg_risk_prob}%</strong></td>
                    </tr>
                  `).join("")}
                </tbody>
              </table>
            </div>
          ` : `<div class="empty-state"><p>Upload region/district data to view geographic risk concentration.</p></div>`}
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Why-Risk Evidence Board</h3>
            <p class="card-subtitle">Every flagged ${UI.esc(data.granularity)} shows concrete evidence from historical assessment records. Hover badges or inspect full details.</p>
          </div>
        </div>
        <div class="alert-list">
          ${data.entities.slice(0, 30).map((e) => `
            <div class="alert-card ${e.risk_level === "High Risk" ? "high" : e.risk_level === "Watchlist" ? "" : "ok"}">
              <div class="alert-card-top">
                <div>
                  <div class="alert-card-title">${UI.esc(e.label)} &nbsp;${UI.riskBadge(e.risk_level)} <span class="badge ${e.prediction_source.startsWith("ml_") ? "badge-uploaded" : "badge-demo"}">${UI.esc(e.prediction_badge)}</span></div>
                  <div class="alert-card-meta">${UI.esc(e.grade)} · ${UI.esc(e.school_name)} · Avg: <b>${e.current_avg}%</b> (Peer: ${e.peer_avg}%) · Weakest: <b>${UI.esc(e.weakest_topic)}</b></div>
                </div>
                <div class="text-right">
                  <div style="font-family:var(--font-display);font-size:20px;font-weight:800;color:${e.risk_level === "High Risk" ? "#b91c1c" : e.risk_level === "Watchlist" ? "#b45309" : "#0f766e"};">${e.risk_probability}%</div>
                  <div class="muted" style="font-size:11px;">risk likelihood</div>
                </div>
              </div>
              <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;">
                ${e.evidence.map((ev) => evidenceChip(ev)).join("")}
              </div>
              <ul class="alert-reasons" style="margin-top:7px;">
                ${e.evidence.map((ev) => `<li><b>${UI.esc(ev.label)}:</b> ${UI.esc(ev.detail)}</li>`).join("")}
              </ul>
              ${(data.granularity === "student" || data.granularity === "class") ? `
                <div class="alert-actions">
                  <button class="btn btn-soft btn-sm" data-eid="${UI.esc(e.entity_id)}" onclick="TeacherViews.openEntityDrawer(this.dataset.eid)">Inspect Full Profile</button>
                </div>
              ` : ""}
            </div>
          `).join("")}
          ${data.entities.length > 30 ? `<div class="muted text-center" style="padding:10px;">Showing top 30 highest-risk ${UI.esc(data.granularity)}s out of ${data.entities.length}. Use filters above to narrow results.</div>` : ""}
        </div>
      </div>
    `;

    document.getElementById("risk-model-select").addEventListener("change", (ev) => {
      riskModelChoice = ev.target.value;
      renderPredictiveRisk(container, state);
    });
    document.getElementById("risk-thresh-select").addEventListener("change", (ev) => {
      riskThreshold = Number(ev.target.value);
      renderPredictiveRisk(container, state);
    });

    Charts.renderRiskDoughnut("ch-risk-dist", data.counts.high_risk, data.counts.watchlist, data.counts.on_track);
    if (isML && data.feature_importances?.length) {
      Charts.renderHorizontalBars(
        "ch-risk-imp",
        data.feature_importances.map((f) => f.label),
        data.feature_importances.map((f) => f.importance),
        { label: "Importance", unit: "%", maxX: Math.max(40, Math.ceil(data.feature_importances[0].importance / 10) * 10), color: "#4f46e5", barThickness: 16 }
      );
    }
  }

  return {
    renderGapRadar,
    renderPerformance,
    renderPredictiveRisk,
  };
})();
