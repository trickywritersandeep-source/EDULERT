/* EDULERT — API client & shared UI helpers */
const API = (() => {
  const TOKEN_KEY = "edulert_token";

  function getToken() {
    return localStorage.getItem(TOKEN_KEY) || "";
  }
  function setToken(tok) {
    if (tok) localStorage.setItem(TOKEN_KEY, tok);
    else localStorage.removeItem(TOKEN_KEY);
  }

  async function request(path, options = {}) {
    const headers = Object.assign({}, options.headers || {});
    const token = getToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;
    if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }
    let resp;
    try {
      resp = await fetch(path, { ...options, headers });
    } catch (_) {
      const err = new Error("Unable to reach the EDULERT server. Please check that the backend is running.");
      err.status = 0;
      throw err;
    }
    if (!resp.ok) {
      let msg = `Request failed (${resp.status})`;
      try {
        const data = await resp.json();
        if (data && data.detail) msg = data.detail;
      } catch (_) {}
      const err = new Error(msg);
      err.status = resp.status;
      throw err;
    }
    const ctype = resp.headers.get("content-type") || "";
    if (ctype.includes("application/json")) return resp.json();
    return resp.text();
  }

  async function download(path, filename) {
    const token = getToken();
    const headers = token ? { Authorization: `Bearer ${token}` } : {};
    const resp = await fetch(path, { headers });
    if (!resp.ok) throw new Error("Failed to download file.");
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return {
    getToken,
    setToken,
    get: (p) => request(p, { method: "GET" }),
    post: (p, data) => request(p, { method: "POST", body: JSON.stringify(data) }),
    patch: (p, data) => request(p, { method: "PATCH", body: JSON.stringify(data) }),
    del: (p) => request(p, { method: "DELETE" }),
    upload: (p, formData) => request(p, { method: "POST", body: formData }),
    download,
  };
})();

const UI = (() => {
  function esc(val) {
    if (val === null || val === undefined) return "";
    return String(val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function toast(message, type = "info") {
    const wrap = document.getElementById("toast-container");
    if (!wrap) return;
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    wrap.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity 0.25s ease";
      setTimeout(() => el.remove(), 260);
    }, 3400);
  }

  function loading(container, text = "Analysing assessment data...") {
    container.innerHTML = `<div class="loading-box"><div class="spinner"></div><div>${esc(text)}</div></div>`;
  }

  function riskBadge(level) {
    const l = String(level || "").toLowerCase();
    if (l.includes("high") || l === "critical") return `<span class="badge badge-high">${esc(level)}</span>`;
    if (l.includes("watch") || l === "moderate") return `<span class="badge badge-watch">${esc(level)}</span>`;
    return `<span class="badge badge-ok">${esc(level || "On Track")}</span>`;
  }

  function statusBadge(status) {
    const s = String(status || "").toLowerCase();
    if (s === "completed") return `<span class="badge badge-completed">Completed</span>`;
    if (s === "in_progress") return `<span class="badge badge-progress">In Progress</span>`;
    if (s === "scheduled") return `<span class="badge badge-scheduled">Scheduled</span>`;
    if (s === "recommended") return `<span class="badge badge-watch">Recommended</span>`;
    return `<span class="badge badge-planned">Planned</span>`;
  }

  function heatClass(val) {
    if (val === null || val === undefined) return "";
    if (val >= 70) return "heat-good";
    if (val >= 58) return "heat-mid";
    if (val >= 48) return "heat-warn";
    return "heat-bad";
  }

  function trendPill(delta, suffix = "pts") {
    if (delta === null || delta === undefined || Number.isNaN(delta)) return "";
    const d = Number(delta);
    if (d > 0.3) return `<span class="trend-pill up">▲ +${d.toFixed(1)} ${suffix}</span>`;
    if (d < -0.3) return `<span class="trend-pill down">▼ ${d.toFixed(1)} ${suffix}</span>`;
    return `<span class="trend-pill flat">● ${d.toFixed(1)} ${suffix}</span>`;
  }

  function openModal(title, htmlContent) {
    document.getElementById("modal-title").textContent = title;
    document.getElementById("modal-body").innerHTML = htmlContent;
    document.getElementById("modal-backdrop").classList.remove("hidden");
  }
  function closeModal() {
    document.getElementById("modal-backdrop").classList.add("hidden");
    document.getElementById("modal-body").innerHTML = "";
  }

  function openDrawer(title, subtitle, htmlContent) {
    document.getElementById("drawer-title").textContent = title;
    document.getElementById("drawer-subtitle").textContent = subtitle || "";
    document.getElementById("drawer-body").innerHTML = htmlContent;
    document.getElementById("drawer-backdrop").classList.remove("hidden");
    document.getElementById("detail-drawer").classList.remove("hidden");
  }
  function closeDrawer() {
    document.getElementById("drawer-backdrop").classList.add("hidden");
    document.getElementById("detail-drawer").classList.add("hidden");
  }

  function fmtDate(d) {
    if (!d) return "—";
    return String(d).slice(0, 10);
  }

  function queryString(params) {
    const sp = new URLSearchParams();
    Object.entries(params || {}).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
    });
    const s = sp.toString();
    return s ? `?${s}` : "";
  }

  return {
    esc,
    toast,
    loading,
    riskBadge,
    statusBadge,
    heatClass,
    trendPill,
    openModal,
    closeModal,
    openDrawer,
    closeDrawer,
    fmtDate,
    queryString,
  };
})();
