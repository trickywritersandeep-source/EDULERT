/* EDULERT — Phase 6: Evidence-Grounded AI Educational Assistant UI */
const AssistantUI = (() => {
  let chartCounter = 0;

  // Safe markdown-subset formatter (HTML-escapes everything first!)
  function formatMarkdown(text) {
    const escaped = UI.esc(text || "");
    const lines = escaped.split(/\r?\n/);
    const out = [];
    let inList = false;

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (line.startsWith("&gt; ")) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push(`<div class="chat-blockquote">${inlineFmt(line.slice(5))}</div>`);
      } else if (line.startsWith("- ")) {
        if (!inList) { out.push("<ul>"); inList = true; }
        out.push(`<li>${inlineFmt(line.slice(2))}</li>`);
      } else if (line === "") {
        if (inList) { out.push("</ul>"); inList = false; }
      } else {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push(`<p style="margin:0 0 6px;">${inlineFmt(line)}</p>`);
      }
    }
    if (inList) out.push("</ul>");
    return out.join("");
  }

  function inlineFmt(s) {
    return s
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\*(.+?)\*/g, "<em>$1</em>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
  }

  function renderInlineChart(canvasId, chartData) {
    if (!chartData || !document.getElementById(canvasId)) return;
    if (chartData.type === "horizontal_bar") {
      Charts.renderHorizontalBars(canvasId, chartData.labels, chartData.values, {
        label: chartData.title,
        unit: chartData.unit ?? "%",
        color: chartData.color,
        barThickness: 16,
      });
    } else if (chartData.type === "grouped_bar") {
      Charts.renderGroupedBars(
        canvasId,
        chartData.labels,
        chartData.datasets.map((d) => ({
          label: d.label,
          data: d.data,
          backgroundColor: d.color,
          borderRadius: 5,
        }))
      );
    } else if (chartData.type === "doughnut") {
      Charts.renderRiskDoughnut(canvasId, chartData.values[0] || 0, chartData.values[1] || 0, chartData.values[2] || 0);
    } else if (chartData.type === "line") {
      Charts.renderTrendLine(
        canvasId,
        chartData.labels.map((l, i) => ({ label: l, avg_score: chartData.values[i] })),
        { label: chartData.title, minY: 20 }
      );
    }
  }

  function appendMessage(threadEl, msg) {
    const isUser = msg.role === "user";
    const meta = msg.meta || {};
    const div = document.createElement("div");
    div.className = `chat-msg ${isUser ? "user" : "assistant"}`;

    if (isUser) {
      div.textContent = msg.content;
      threadEl.appendChild(div);
      threadEl.scrollTop = threadEl.scrollHeight;
      return;
    }

    let chartHtml = "";
    let chartCanvasId = null;
    if (meta.chart && meta.chart.labels?.length) {
      chartCounter += 1;
      chartCanvasId = `ch-chat-${chartCounter}`;
      chartHtml = `
        <div class="chat-chart-wrap">
          <div style="font-size:11.5px;font-weight:700;color:#334155;margin-bottom:4px;">${UI.esc(meta.chart.title || "Chart")}</div>
          <div style="height:180px;position:relative;"><canvas id="${chartCanvasId}"></canvas></div>
        </div>
      `;
    }

    const evBadges = (meta.evidence_types || []).map((t) => {
      const cls = t.includes("Actual") ? "badge-ok" : t.includes("Prediction") ? "badge-progress" : "badge-watch";
      return `<span class="badge ${cls}" style="font-size:10px;padding:2px 7px;">${UI.esc(t)}</span>`;
    }).join("");

    const modeBadge = meta.engine_mode && meta.engine_mode.startsWith("llm_")
      ? `<span class="badge badge-uploaded" style="font-size:10px;padding:2px 7px;">External LLM</span>`
      : `<span class="badge badge-neutral" style="font-size:10px;padding:2px 7px;">Analytics-Grounded Engine</span>`;

    const sourcesTxt = (meta.sources || []).length ? `Sources: ${meta.sources.map((s) => UI.esc(s)).join(" · ")}` : "";

    div.innerHTML = `
      <div>${formatMarkdown(msg.content)}</div>
      ${chartHtml}
      <div class="chat-meta">
        ${modeBadge}
        ${evBadges}
        ${sourcesTxt ? `<span style="flex:1;min-width:160px;">${sourcesTxt}</span>` : ""}
      </div>
    `;
    threadEl.appendChild(div);
    if (chartCanvasId) renderInlineChart(chartCanvasId, meta.chart);
    threadEl.scrollTop = threadEl.scrollHeight;
  }

  async function renderAssistant(container, state) {
    UI.loading(container, "Starting EDULERT Assistant...");
    const [status, promptsRes, histRes] = await Promise.all([
      API.get("/api/assistant/status"),
      API.get("/api/assistant/prompts"),
      API.get("/api/assistant/history"),
    ]);
    const isAdmin = state.user?.role === "admin";
    const prompts = promptsRes.prompts || [];
    const history = histRes.messages || [];

    container.innerHTML = `
      <div class="info-banner ${status.external_llm_configured ? "teal" : ""}">
        <div>
          <strong>${UI.esc(status.mode_label)}</strong>
          ${status.external_llm_configured
            ? "External LLM responses are strictly grounded in your role-scoped database statistics. API keys remain secured on the server."
            : "No external LLM API key is configured on this server, so EDULERT runs its transparent Analytics-Grounded Fallback — answering directly from your live database, Class Management, Overall Analysis, Predictive Risk, and Tracker modules with zero fabricated numbers."}
        </div>
        <span class="badge ${isAdmin ? "badge-progress" : "badge-ok"}">${isAdmin ? "Admin Scope" : "Teacher Scope"}</span>
      </div>

      <div class="chat-shell">
        <div class="card chat-card">
          <div class="chat-header">
            <div>
              <strong style="font-size:14.5px;">EDULERT Educational Assistant</strong>
              <div class="muted" style="font-size:11.5px;">Grounded in active dataset · History saved per user</div>
            </div>
            <button type="button" class="btn btn-outline btn-sm" id="btn-clear-chat">Clear Chat</button>
          </div>
          <div id="chat-messages" class="chat-messages"></div>
          <form id="chat-form" class="chat-input-bar">
            <input type="text" id="chat-input" maxlength="1000" placeholder="Ask about weak topics, at-risk learners, trends, interventions, or regions..." autocomplete="off" />
            <button type="submit" class="btn btn-primary" id="btn-chat-send">Send</button>
          </form>
        </div>

        <div class="card">
          <h3 class="card-title mb-14">Suggested Questions</h3>
          <div id="chat-prompts">
            ${prompts.map((p, idx) => `<button type="button" class="prompt-btn" data-idx="${idx}">${UI.esc(p)}</button>`).join("")}
          </div>
          <div style="margin-top:14px;padding:10px 12px;border-radius:9px;background:#f8fafc;border:1px solid #e2e8f0;font-size:11.5px;color:#475569;">
            <strong>Evidence Labels:</strong>
            <div style="margin-top:5px;display:flex;flex-wrap:wrap;gap:5px;">
              <span class="badge badge-ok" style="font-size:10px;">Actual Data</span>
              <span class="badge badge-progress" style="font-size:10px;">Model Prediction</span>
              <span class="badge badge-watch" style="font-size:10px;">Suggested Template</span>
            </div>
            <p style="margin:7px 0 0;">Try asking about <i>attendance</i> to see how EDULERT transparently handles missing data.</p>
          </div>
        </div>
      </div>
    `;

    const thread = document.getElementById("chat-messages");
    const input = document.getElementById("chat-input");
    const sendBtn = document.getElementById("btn-chat-send");

    if (!history.length) {
      appendMessage(thread, {
        role: "assistant",
        content: `Hello **${state.user.name}**! I am your evidence-grounded EDULERT Assistant.\n\nAsk me anything about your **${isAdmin ? "district/regional analytics, faculty support alerts, or intervention outcomes" : "assigned classes, weak competencies, learners needing support, or pending interventions"}**. Click a suggested question on the right to begin!`,
        meta: {
          engine_mode: status.external_llm_configured ? `llm_${status.provider}` : "analytics_grounded_fallback",
          evidence_types: [],
          sources: [],
        },
      });
    } else {
      history.forEach((m) => appendMessage(thread, m));
    }

    async function sendMessage(text) {
      const msg = (text || "").trim();
      if (!msg) return;
      input.value = "";
      appendMessage(thread, { role: "user", content: msg });

      const loadingEl = document.createElement("div");
      loadingEl.className = "chat-msg assistant muted";
      loadingEl.innerHTML = `<div style="display:flex;align-items:center;gap:10px;"><div class="spinner" style="width:16px;height:16px;margin:0;border-width:2px;"></div><span>Analysing authorised dataset &amp; computing evidence...</span></div>`;
      thread.appendChild(loadingEl);
      thread.scrollTop = thread.scrollHeight;
      sendBtn.disabled = true;

      try {
        const res = await API.post("/api/assistant/chat", { message: msg });
        loadingEl.remove();
        appendMessage(thread, res);
      } catch (err) {
        loadingEl.remove();
        const errDiv = document.createElement("div");
        errDiv.className = "chat-msg assistant form-error";
        errDiv.textContent = `Could not generate response: ${err.message}`;
        thread.appendChild(errDiv);
        thread.scrollTop = thread.scrollHeight;
      } finally {
        sendBtn.disabled = false;
        input.focus();
      }
    }

    document.getElementById("chat-form").addEventListener("submit", (e) => {
      e.preventDefault();
      sendMessage(input.value);
    });

    document.querySelectorAll("#chat-prompts .prompt-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = prompts[Number(btn.dataset.idx)];
        if (p) sendMessage(p);
      });
    });

    document.getElementById("btn-clear-chat").addEventListener("click", async () => {
      if (!confirm("Clear your chat history for the active dataset?")) return;
      try {
        await API.del("/api/assistant/history");
        UI.toast("Chat history cleared.", "info");
        renderAssistant(container, state);
      } catch (err) {
        UI.toast(err.message, "error");
      }
    });
  }

  return { renderAssistant };
})();
