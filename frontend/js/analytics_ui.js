/* EDULERT — Predictive Risk Lab & Why-Risk Evidence */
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
    renderPredictiveRisk,
  };
})();
