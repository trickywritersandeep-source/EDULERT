/* EDULERT — Application shell, routing, auth & global filters */
const App = (() => {
  const ICONS = {
    home: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/></svg>`,
    users: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>`,
    alert: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>`,
    trend: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="23 6 13.5 15.5 8.5 10.5 1 18"/><polyline points="17 6 23 6 23 12"/></svg>`,
    check: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>`,
    globe: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>`,
    award: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="8" r="7"/><polyline points="8.21 13.89 7 23 12 20 17 23 15.79 13.88"/></svg>`,
    sliders: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/></svg>`,
    db: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>`,
    shield: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>`,
  };

  const TEACHER_NAV = [
    { group: "Classroom Insights", items: [
      { id: "overview", label: "Dashboard Overview", icon: "home", title: "Teacher Dashboard", subtitle: "Predict Early. Identify Gaps. Improve Learning.", showFilters: true },
      { id: "gap-radar", label: "Learning Gap Radar", icon: "alert", title: "Learning Gap Radar", subtitle: "Weak subjects, topics, and competencies classified by severity.", showFilters: true },
      { id: "performance", label: "Performance Analytics", icon: "trend", title: "Performance Analytics", subtitle: "Compare grades, subjects, schools, and trends across assessments.", showFilters: true },
      { id: "risk-lab", label: "Predictive Risk Lab", icon: "shield", title: "Predictive Risk Analysis", subtitle: "ML vs. rule-based risk evaluation with Why-Risk evidence.", showFilters: true },
      { id: "classes", label: "My Classes & Students", icon: "users", title: "My Classes & Learners", subtitle: "Inspect performance, weak topics, and individual progress histories.", showFilters: true },
      { id: "warnings", label: "Early Warnings & Gaps", icon: "alert", title: "Early Warnings & Learning Gaps", subtitle: "Plain-language alerts with recommended classroom activities.", showFilters: true },
      { id: "predictions", label: "Score Forecasts", icon: "trend", title: "Next-Assessment Predictions", subtitle: "Transparent trend forecasts with confidence ratings.", showFilters: true },
    ]},
    { group: "Action Tracking", items: [
      { id: "planner", label: "Smart Intervention Planner", icon: "award", title: "Smart Intervention Planner", subtitle: "Accept, customize, and track gap-linked teaching interventions.", showFilters: true },
      { id: "tracker", label: "Improvement Tracker", icon: "trend", title: "Learning Improvement Tracker", subtitle: "Observed before-and-after progress and intervention effectiveness.", showFilters: true },
      { id: "assistant", label: "AI Assistant", icon: "shield", title: "AI Educational Assistant", subtitle: "Ask evidence-grounded questions about your authorised classes.", showFilters: false },
      { id: "interventions", label: "Interventions & Remarks", icon: "check", title: "Interventions & Progress Remarks", subtitle: "Track support plans and follow-up assessment outcomes.", showFilters: false },
    ]},
  ];

  const ADMIN_NAV = [
    { group: "System Overview", items: [
      { id: "overview", label: "Executive Dashboard", icon: "home", title: "Administrator Dashboard", subtitle: "Monitor schools, regions, early warnings, and learning outcomes.", showFilters: true },
      { id: "gap-radar", label: "Learning Gap Radar", icon: "alert", title: "Learning Gap Radar", subtitle: "Weak subjects, topics, and competencies classified by severity.", showFilters: true },
      { id: "performance", label: "Performance Analytics", icon: "trend", title: "Performance Analytics", subtitle: "Compare grades, subjects, schools, regions, and trends.", showFilters: true },
      { id: "risk-lab", label: "Predictive Risk Lab", icon: "shield", title: "Predictive Risk Analysis", subtitle: "ML vs. rule-based risk evaluation with Why-Risk evidence.", showFilters: true },
      { id: "regions", label: "Regions & Schools", icon: "globe", title: "Regions, Schools & Classes", subtitle: "Compare subject-wise and geographic performance.", showFilters: true },
      { id: "faculty", label: "Faculty Training Alerts", icon: "award", title: "Faculty Training Recommendations", subtitle: "Identify classes where many learners struggle with the same subject.", showFilters: true },
    ]},
    { group: "Strategy & Impact", items: [
      { id: "planner", label: "Smart Intervention Planner", icon: "award", title: "Smart Intervention Planner", subtitle: "Recommendations, active plans, and supportive faculty PD alerts.", showFilters: true },
      { id: "tracker", label: "Improvement Tracker", icon: "trend", title: "Learning Improvement Tracker", subtitle: "Observed before-and-after progress and effectiveness across schools.", showFilters: true },
      { id: "assistant", label: "AI Assistant", icon: "shield", title: "AI Educational Assistant", subtitle: "Ask evidence-grounded questions across authorised regions and data.", showFilters: false },
      { id: "interventions", label: "Intervention Monitor", icon: "check", title: "Intervention Effectiveness Monitor", subtitle: "Track outcomes across schools and teaching strategies.", showFilters: false },
      { id: "simulator", label: "What-If Simulator", icon: "sliders", title: "What-If Education Simulator", subtitle: "Model projected policy impact on proficiency and risk levels.", showFilters: false },
    ]},
    { group: "Administration", items: [
      { id: "datasets", label: "Dataset Management", icon: "db", title: "Dataset Management & Upload", subtitle: "Upload CSV/Excel files, validate quality, and switch active datasets.", showFilters: false },
      { id: "users", label: "User Management", icon: "shield", title: "User & Role Management", subtitle: "Manage teacher class assignments and administrator accounts.", showFilters: false },
    ]},
  ];

  const state = {
    user: null,
    dataset: null,
    schemaFlags: {},
    filterOptions: {},
    filters: { region: "all", school_id: "all", grade: "all", subject: "all", assessment_name: "all", academic_year: "all" },
    view: "overview",
    facultyTrigger: 45,
  };

  function getNavConfig() {
    return state.user?.role === "admin" ? ADMIN_NAV : TEACHER_NAV;
  }

  function findNavItem(id) {
    for (const grp of getNavConfig()) {
      for (const it of grp.items) {
        if (it.id === id) return it;
      }
    }
    return getNavConfig()[0].items[0];
  }

  const ADMIN_ONLY_VIEWS = new Set(["regions", "faculty", "simulator", "datasets", "users"]);

  function validViewId(id) {
    if (state.user?.role !== "admin" && ADMIN_ONLY_VIEWS.has(id)) {
      return null;
    }
    for (const grp of getNavConfig()) {
      for (const it of grp.items) {
        if (it.id === id) return it.id;
      }
    }
    return "overview";
  }

  function showLogin() {
    UI.closeModal();
    UI.closeDrawer();
    closeMobileSidebar();
    Charts.destroyAll();
    document.getElementById("login-screen").classList.remove("hidden");
    document.getElementById("app-shell").classList.add("hidden");
    if (window.location.hash) {
      history.replaceState(null, "", window.location.pathname + window.location.search);
    }
  }

  function showApp() {
    document.getElementById("login-screen").classList.add("hidden");
    document.getElementById("app-shell").classList.remove("hidden");
  }

  function updateSidebarUser() {
    const u = state.user;
    if (!u) return;
    const initials = (u.name || "U").split(" ").map((s) => s[0]).join("").slice(0, 2).toUpperCase();
    document.getElementById("user-avatar").textContent = initials;
    document.getElementById("user-name").textContent = u.name;
    document.getElementById("user-title").textContent = u.role === "admin" ? "Administrator" : "Teacher";
    document.getElementById("sidebar-role-label").textContent = u.role === "admin" ? "Admin Portal" : "Teacher Portal";
    document.getElementById("btn-quick-switch").textContent = u.role === "admin" ? "Switch to Teacher View" : "Switch to Admin View";
  }

  function updateDatasetBadge() {
    const ds = state.dataset;
    const badge = document.getElementById("dataset-badge");
    const label = document.getElementById("dataset-badge-label");
    const name = document.getElementById("dataset-badge-name");
    if (!ds) {
      label.textContent = "NO DATA";
      name.textContent = "Upload dataset";
      return;
    }
    const isUploaded = ds.source_type === "uploaded";
    badge.className = `dataset-badge ${isUploaded ? "uploaded" : "demo"}`;
    label.textContent = isUploaded ? "UPLOADED DATA" : "DEMO DATA";
    name.textContent = ds.name;
  }

  function renderSidebar() {
    const nav = document.getElementById("sidebar-nav");
    nav.innerHTML = getNavConfig().map((grp) => `
      <div class="nav-group-label">${UI.esc(grp.group)}</div>
      ${grp.items.map((it) => `
        <button type="button" class="nav-item ${state.view === it.id ? "active" : ""}" data-view="${it.id}">
          ${ICONS[it.icon] || ""}
          <span>${UI.esc(it.label)}</span>
        </button>
      `).join("")}
    `).join("");

    nav.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        navigate(btn.dataset.view);
        closeMobileSidebar();
      });
    });
  }

  function renderFilterBar(show) {
    const bar = document.getElementById("filter-bar");
    if (!show) {
      bar.classList.add("hidden");
      return;
    }
    bar.classList.remove("hidden");
    const opts = state.filterOptions || {};
    const ctrl = document.getElementById("filter-controls");

    const makeSelect = (key, label, values, isObj = false) => {
      if (!values || values.length <= 1) return "";
      return `
        <div class="filter-select-wrap">
          <label for="flt-${key}">${label}</label>
          <select id="flt-${key}" data-key="${key}">
            <option value="all">All</option>
            ${values.map((v) => {
              const val = isObj ? v.school_id : v;
              const txt = isObj ? v.school_name : v;
              return `<option value="${UI.esc(val)}" ${state.filters[key] === val ? "selected" : ""}>${UI.esc(txt)}</option>`;
            }).join("")}
          </select>
        </div>
      `;
    };

    ctrl.innerHTML = [
      makeSelect("academic_year", "Year", opts.academic_years),
      makeSelect("assessment_name", "Assessment", opts.assessment_names),
      makeSelect("region", "Region / District", opts.regions),
      makeSelect("school_id", "School", opts.schools, true),
      makeSelect("grade", "Grade", opts.grades),
      makeSelect("subject", "Subject", opts.subjects),
      `<button type="button" class="btn btn-outline btn-sm" id="btn-reset-filters" style="margin-left:auto;">Reset Filters</button>`,
    ].join("");

    ctrl.querySelectorAll("select").forEach((sel) => {
      sel.addEventListener("change", () => {
        state.filters[sel.dataset.key] = sel.value;
        refresh();
      });
    });
    document.getElementById("btn-reset-filters").addEventListener("click", () => {
      state.filters = { region: "all", school_id: "all", grade: "all", subject: "all", assessment_name: "all", academic_year: "all" };
      renderFilterBar(true);
      refresh();
    });

    // Honest notice about optional fields not present in active dataset
    const f = state.schemaFlags || {};
    const missing = [];
    if (!f.has_student_id) missing.push("Student ID (showing group-level analysis)");
    if (!f.has_topic) missing.push("Topic");
    if (!f.has_date) missing.push("Dates (trend lines hidden)");
    if (!f.has_gender) missing.push("Gender");
    const notice = document.getElementById("schema-notice");
    if (missing.length) {
      notice.classList.remove("hidden");
      notice.textContent = `Adapted to available columns — optional fields absent in this dataset: ${missing.join(", ")}. Missing attendance or student fields are never invented.`;
    } else {
      notice.classList.add("hidden");
    }
  }

  async function reloadMeta() {
    const prevId = state.dataset?.id;
    const res = await API.get("/api/dashboard/filters");
    state.filterOptions = res.options || {};
    state.schemaFlags = res.schema_flags || {};
    state.dataset = res.dataset || null;
    if (prevId && state.dataset?.id && prevId !== state.dataset.id) {
      state.filters = { region: "all", school_id: "all", grade: "all", subject: "all", assessment_name: "all", academic_year: "all" };
    }
    updateDatasetBadge();
  }

  async function navigate(viewId, updateHash = true) {
    let safeView = validViewId(viewId);
    if (safeView === null) {
      UI.toast("Administrator access is required for that page.", "warn");
      safeView = "overview";
    }
    state.view = safeView;
    if (updateHash && window.location.hash !== `#${safeView}`) {
      history.pushState(null, "", `#${safeView}`);
    }
    renderSidebar();
    const item = findNavItem(safeView);
    document.getElementById("page-title").textContent = item.title;
    document.getElementById("page-subtitle").textContent = item.subtitle;
    renderFilterBar(Boolean(item.showFilters));
    await refresh();
  }

  async function refresh() {
    Charts.destroyAll();
    const container = document.getElementById("view-content");
    try {
      if (state.view === "gap-radar") {
        await AnalyticsUI.renderGapRadar(container, state);
      } else if (state.view === "performance") {
        await AnalyticsUI.renderPerformance(container, state);
      } else if (state.view === "risk-lab") {
        await AnalyticsUI.renderPredictiveRisk(container, state);
      } else if (state.view === "planner") {
        await PlannerUI.renderPlanner(container, state);
      } else if (state.view === "tracker") {
        await TrackerUI.renderTracker(container, state);
      } else if (state.view === "assistant") {
        await AssistantUI.renderAssistant(container, state);
      } else if (state.user.role === "admin") {
        if (state.view === "overview") await AdminViews.renderOverview(container, state);
        else if (state.view === "regions") await AdminViews.renderRegions(container, state);
        else if (state.view === "faculty") await AdminViews.renderFaculty(container, state);
        else if (state.view === "interventions") await AdminViews.renderInterventionsMonitor(container, state);
        else if (state.view === "simulator") await AdminViews.renderSimulator(container, state);
        else if (state.view === "datasets") await AdminViews.renderDatasets(container, state);
        else if (state.view === "users") await AdminViews.renderUsers(container, state);
      } else {
        if (state.view === "overview") await TeacherViews.renderOverview(container, state);
        else if (state.view === "classes") await TeacherViews.renderClasses(container, state);
        else if (state.view === "warnings") await TeacherViews.renderWarnings(container, state);
        else if (state.view === "predictions") await TeacherViews.renderPredictions(container, state);
        else if (state.view === "interventions") await TeacherViews.renderInterventions(container, state);
      }
    } catch (err) {
      if (err.status === 401) {
        API.setToken("");
        showLogin();
        return;
      }
      container.innerHTML = `<div class="card form-error">Error loading view: ${UI.esc(err.message)}</div>`;
    }
  }

  async function startSession(token, user) {
    UI.closeModal();
    UI.closeDrawer();
    closeMobileSidebar();
    API.setToken(token);
    state.user = user;
    state.filters = { region: "all", school_id: "all", grade: "all", subject: "all", assessment_name: "all", academic_year: "all" };
    state.view = "overview";
    updateSidebarUser();
    showApp();
    await reloadMeta();
    await navigate("overview");
  }

  async function demoSignIn(role) {
    try {
      const res = await API.post("/api/auth/demo-login", { role });
      await startSession(res.token, res.user);
      UI.toast(`Signed in as ${res.user.name} (${role === "admin" ? "Administrator" : "Teacher"} Demo)`, "success");
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  function closeMobileSidebar() {
    document.getElementById("sidebar").classList.remove("open");
    document.getElementById("sidebar-backdrop").classList.add("hidden");
  }

  function bindGlobalEvents() {
    document.getElementById("btn-demo-teacher").addEventListener("click", () => demoSignIn("teacher"));
    document.getElementById("btn-demo-admin").addEventListener("click", () => demoSignIn("admin"));

    document.getElementById("login-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errBox = document.getElementById("login-error");
      errBox.classList.add("hidden");
      const email = document.getElementById("login-email").value.trim();
      const password = document.getElementById("login-password").value;
      try {
        const res = await API.post("/api/auth/login", { email, password });
        await startSession(res.token, res.user);
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    });

    document.getElementById("btn-logout").addEventListener("click", async () => {
      try { await API.post("/api/auth/logout", {}); } catch (_) {}
      API.setToken("");
      state.user = null;
      showLogin();
    });

    document.getElementById("btn-quick-switch").addEventListener("click", () => {
      const target = state.user?.role === "admin" ? "teacher" : "admin";
      demoSignIn(target);
    });

    document.getElementById("btn-refresh").addEventListener("click", async () => {
      await reloadMeta();
      await refresh();
      UI.toast("Dashboard refreshed.", "info");
    });

    document.getElementById("btn-close-modal").addEventListener("click", UI.closeModal);
    document.getElementById("modal-backdrop").addEventListener("click", (e) => {
      if (e.target.id === "modal-backdrop") UI.closeModal();
    });
    document.getElementById("btn-close-drawer").addEventListener("click", UI.closeDrawer);
    document.getElementById("drawer-backdrop").addEventListener("click", UI.closeDrawer);

    document.getElementById("btn-mobile-menu").addEventListener("click", () => {
      document.getElementById("sidebar").classList.add("open");
      document.getElementById("sidebar-backdrop").classList.remove("hidden");
    });
    document.getElementById("sidebar-backdrop").addEventListener("click", closeMobileSidebar);

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        UI.closeModal();
        UI.closeDrawer();
        closeMobileSidebar();
      }
    });

    window.addEventListener("hashchange", () => {
      if (!state.user) return;
      const hashView = window.location.hash.replace(/^#/, "");
      if (hashView && hashView !== state.view) {
        navigate(hashView, false);
      }
    });
  }

  async function init() {
    bindGlobalEvents();
    const token = API.getToken();
    if (!token) {
      showLogin();
      return;
    }
    try {
      const res = await API.get("/api/auth/me");
      state.user = res.user;
      state.dataset = res.active_dataset;
      updateSidebarUser();
      showApp();
      await reloadMeta();
      const initialHash = window.location.hash.replace(/^#/, "") || "overview";
      await navigate(initialHash, false);
    } catch (_) {
      API.setToken("");
      showLogin();
    }
  }

  return {
    init,
    navigate,
    refresh,
    reloadMeta,
    currentView: () => state.view,
    currentUser: () => state.user,
  };
})();

document.addEventListener("DOMContentLoaded", () => App.init());
