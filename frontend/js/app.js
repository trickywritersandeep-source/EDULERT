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
    { group: "Class-Wise Analysis", items: [
      { id: "overall-analysis", label: "Overall Analysis", icon: "home", title: "Overall Analysis Dashboard", subtitle: "Average performance, weekly reports, weakest topics, warnings, completeness & heatmap.", showFilters: true },
      { id: "class-management", label: "Class Management", icon: "users", title: "Class Management — Class 10 & Sections", subtitle: "Select sections (10-A, 10-B, 10-C, 10-D), subjects, and topic-wise analysis.", showFilters: true },
      { id: "groups", label: "Gap-Based Groups", icon: "users", title: "Group Students by Learning Gap", subtitle: "Learners automatically grouped by shared weak topics for targeted teaching.", showFilters: true },
      { id: "classes", label: "Students & Histories", icon: "users", title: "My Classes & Learners", subtitle: "Inspect individual histories, weak topics, and progress notes.", showFilters: true },
    ]},
    { group: "Early Warnings & AI", items: [
      { id: "risk-lab", label: "Predictive & Why-Risk AI", icon: "shield", title: "Predictive Risk & Why-Risk AI", subtitle: "ML vs. rule-based risk evaluation with plain-language evidence.", showFilters: true },
      { id: "warnings", label: "Early Warnings", icon: "alert", title: "Early Warnings & Alerts", subtitle: "Plain-language alerts with recommended classroom activities.", showFilters: true },
      { id: "predictions", label: "Score Forecasts", icon: "trend", title: "Next-Assessment Forecasts", subtitle: "Transparent trend forecasts with confidence ratings.", showFilters: true },
    ]},
    { group: "Tracking & Assistant", items: [
      { id: "tracker", label: "Improvement Tracker", icon: "check", title: "Learning Improvement Tracker", subtitle: "Check before-and-after results to see if support helped.", showFilters: true },
      { id: "interventions", label: "Plans & Remarks Log", icon: "check", title: "Interventions & Progress Remarks", subtitle: "Track support logs and add teacher feedback.", showFilters: false },
      { id: "assistant", label: "AI Assistant", icon: "shield", title: "AI Educational Assistant", subtitle: "Ask evidence-grounded questions about your authorised classes.", showFilters: false },
    ]},
  ];

  const STUDENT_NAV = [
    { group: "My Learning Portal", items: [
      { id: "student-home", label: "My Dashboard", icon: "home", title: "My Learning Dashboard", subtitle: "See your strengths, progress trend, and best next focus topic.", showFilters: false },
      { id: "student-topics", label: "Topics to Practice", icon: "alert", title: "Topics to Practice", subtitle: "Exact topics ranked by priority with practical study tips.", showFilters: false },
      { id: "student-plan", label: "My Support Plan", icon: "check", title: "My Support Plan & Feedback", subtitle: "Extra activities and teacher feedback shared with you.", showFilters: false },
      { id: "student-helper", label: "Study Helper", icon: "shield", title: "Personal Study Helper", subtitle: "Ask questions about your own progress and practice tips.", showFilters: false },
    ]},
  ];

  const ADMIN_NAV = [
    { group: "Class-Wise & System Overview", items: [
      { id: "overall-analysis", label: "Overall Analysis", icon: "home", title: "Overall Analysis Dashboard", subtitle: "Consolidated class-wise averages, weekly reports, weakest topics, warnings & heatmap.", showFilters: true },
      { id: "class-management", label: "Class Management", icon: "users", title: "Class Management — Class 10 & Sections", subtitle: "Select sections (10-A, 10-B, 10-C, 10-D), subjects, and topic-wise analysis.", showFilters: true },
      { id: "overview", label: "Executive Summary", icon: "home", title: "Administrator Summary", subtitle: "Monitor regions, equity, data completeness, and learning outcomes.", showFilters: true },
      { id: "regions", label: "Regions & Schools", icon: "globe", title: "Regions, Schools & Equity", subtitle: "Compare districts, find areas needing support, and spot inequalities.", showFilters: true },
    ]},
    { group: "AI, Faculty & Impact", items: [
      { id: "risk-lab", label: "Predictive & Why-Risk AI", icon: "shield", title: "Predictive Risk & Why-Risk AI", subtitle: "ML vs. rule-based risk evaluation with plain-language evidence.", showFilters: true },
      { id: "faculty", label: "Faculty Training Signal", icon: "award", title: "Faculty Training Recommendations", subtitle: "Supportive alerts when many learners struggle in the same subject.", showFilters: true },
      { id: "tracker", label: "Improvement Tracker", icon: "check", title: "Learning Improvement Tracker", subtitle: "Observed before-and-after progress across schools.", showFilters: true },
      { id: "interventions", label: "Intervention Monitor", icon: "check", title: "Intervention Effectiveness Monitor", subtitle: "Track outcomes across schools and teaching strategies.", showFilters: false },
      { id: "simulator", label: "What-If Simulator", icon: "sliders", title: "What-If Education Simulator", subtitle: "Plan resources and model hypothetical policy impact.", showFilters: false },
      { id: "assistant", label: "AI Assistant", icon: "shield", title: "AI Educational Assistant", subtitle: "Ask evidence-grounded questions across authorised regions.", showFilters: false },
    ]},
    { group: "Data & Accounts", items: [
      { id: "datasets", label: "Dataset Management", icon: "db", title: "Dataset Management & Upload", subtitle: "Collect, clean & validate CSV/Excel files, and switch active data.", showFilters: false },
      { id: "users", label: "User Management", icon: "shield", title: "User & Role Management", subtitle: "Manage teacher, student, and administrator accounts.", showFilters: false },
    ]},
  ];

  const state = {
    user: null,
    dataset: null,
    schemaFlags: {},
    filterOptions: {},
    filters: { region: "all", school_id: "all", grade: "all", section: "all", subject: "all", topic: "all", assessment_name: "all", academic_year: "all" },
    view: "overall-analysis",
    facultyTrigger: 45,
  };

  function getNavConfig() {
    if (state.user?.role === "admin") return ADMIN_NAV;
    if (state.user?.role === "student") return STUDENT_NAV;
    return TEACHER_NAV;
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
  const STUDENT_ONLY_VIEWS = new Set(["student-home", "student-topics", "student-plan", "student-helper"]);

  function validViewId(id) {
    if (state.user?.role === "student") {
      return STUDENT_ONLY_VIEWS.has(id) ? id : "student-home";
    }
    if (state.user?.role !== "admin" && ADMIN_ONLY_VIEWS.has(id)) {
      return null;
    }
    for (const grp of getNavConfig()) {
      for (const it of grp.items) {
        if (it.id === id) return it.id;
      }
    }
    return "overall-analysis";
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
    const roleLabel = u.role === "admin" ? "Administrator" : (u.role === "student" ? "Student" : "Teacher");
    const portalLabel = u.role === "admin" ? "Admin Portal" : (u.role === "student" ? "Student Portal" : "Teacher Portal");
    document.getElementById("user-title").textContent = roleLabel;
    document.getElementById("sidebar-role-label").textContent = portalLabel;
  }

  function updateDatasetBadge() {
    const ds = state.dataset;
    const badge = document.getElementById("dataset-badge");
    const label = document.getElementById("dataset-badge-label");
    const name = document.getElementById("dataset-badge-name");
    if (!ds) {
      badge.className = "dataset-badge";
      label.textContent = "NO DATASET";
      name.textContent = "Upload Excel/CSV";
      return;
    }
    badge.className = "dataset-badge uploaded";
    label.textContent = `REAL DATA · v${ds.version || 1}`;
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

    const gradeOptions = Array.from(new Set(["Class 10", ...(opts.grades || [])]));
    const sectionOptions = Array.from(new Set(["10-A", "10-B", "10-C", "10-D", ...(opts.sections || [])]));

    const makeSelect = (key, label, values, isObj = false, alwaysShow = false) => {
      if (!values || (!alwaysShow && values.length <= 1)) return "";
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
      makeSelect("grade", "Class / Grade", gradeOptions, false, true),
      makeSelect("section", "Section", sectionOptions, false, true),
      makeSelect("subject", "Subject", opts.subjects, false, true),
      makeSelect("topic", "Topic", opts.topics, false, true),
      makeSelect("academic_year", "Year", opts.academic_years),
      makeSelect("assessment_name", "Assessment", opts.assessment_names),
      makeSelect("region", "Region / District", opts.regions),
      makeSelect("school_id", "School", opts.schools, true),
      `<button type="button" class="btn btn-outline btn-sm" id="btn-reset-filters" style="margin-left:auto;">Reset Filters</button>`,
    ].join("");

    ctrl.querySelectorAll("select").forEach((sel) => {
      sel.addEventListener("change", () => {
        state.filters[sel.dataset.key] = sel.value;
        if (sel.dataset.key === "subject") state.filters.topic = "all";
        refresh();
      });
    });
    document.getElementById("btn-reset-filters").addEventListener("click", () => {
      state.filters = { region: "all", school_id: "all", grade: "all", section: "all", subject: "all", topic: "all", assessment_name: "all", academic_year: "all" };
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
    if (state.user?.role === "student") {
      try {
        const res = await API.get("/api/auth/me");
        state.dataset = res.active_dataset || null;
        updateDatasetBadge();
      } catch (_) {}
      return;
    }
    const prevId = state.dataset?.id;
    const res = await API.get("/api/dashboard/filters");
    state.filterOptions = res.options || {};
    state.schemaFlags = res.schema_flags || {};
    state.dataset = res.dataset || null;
    if (prevId && state.dataset?.id && prevId !== state.dataset.id) {
      state.filters = { region: "all", school_id: "all", grade: "all", section: "all", subject: "all", topic: "all", assessment_name: "all", academic_year: "all" };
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
      if (state.user?.role === "student") {
        if (state.view === "student-topics") await StudentViews.renderTopics(container, state);
        else if (state.view === "student-plan") await StudentViews.renderSupportPlan(container, state);
        else if (state.view === "student-helper") StudentViews.renderStudyHelper(container, state);
        else await StudentViews.renderHome(container, state);
      } else if (state.view === "overall-analysis") {
        await ClassAnalysisUI.renderOverallAnalysis(container, state);
      } else if (state.view === "class-management") {
        await ClassAnalysisUI.renderClassManagement(container, state);
      } else if (state.view === "risk-lab") {
        await AnalyticsUI.renderPredictiveRisk(container, state);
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
        if (state.view === "groups") await TeacherViews.renderLearningGroups(container, state);
        else if (state.view === "classes") await TeacherViews.renderClasses(container, state);
        else if (state.view === "warnings") await TeacherViews.renderWarnings(container, state);
        else if (state.view === "predictions") await TeacherViews.renderPredictions(container, state);
        else if (state.view === "interventions") await TeacherViews.renderInterventions(container, state);
        else await ClassAnalysisUI.renderOverallAnalysis(container, state);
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
    if (typeof StudentViews !== "undefined") StudentViews.clearCache();
    state.user = user;
    state.filters = { region: "all", school_id: "all", grade: "all", section: "all", subject: "all", topic: "all", assessment_name: "all", academic_year: "all" };
    state.view = user.role === "student" ? "student-home" : "overall-analysis";
    updateSidebarUser();
    showApp();
    await reloadMeta();
    await navigate(state.view);
  }

  function closeMobileSidebar() {
    document.getElementById("sidebar").classList.remove("open");
    document.getElementById("sidebar-backdrop").classList.add("hidden");
  }

  async function refreshSetupScreen() {
    try {
      const st = await API.get("/api/auth/setup-status");
      const signin = document.getElementById("signin-panel");
      const setup = document.getElementById("setup-panel");
      if (st.needs_setup) {
        signin?.classList.add("hidden");
        setup?.classList.remove("hidden");
      } else {
        signin?.classList.remove("hidden");
        setup?.classList.add("hidden");
      }
    } catch (_) {}
  }

  let selectedPortal = "admin";
  const PORTAL_META = {
    admin: {
      heading: "Administrator Portal",
      subtitle: "Manage datasets, users, system analytics, and OULAD benchmarks.",
      idLabel: "Administrator Email",
      placeholder: "admin@institution.edu",
      pwLabel: "Administrator Password",
      btn: "Sign In to Admin Portal",
      hint: "Only authorised Administrator accounts can sign in here.",
      isStudent: false,
    },
    teacher: {
      heading: "Teacher Portal",
      subtitle: "Access Class Management, weekly reports, warnings, and gap groups.",
      idLabel: "Faculty Email",
      placeholder: "teacher@institution.edu",
      pwLabel: "Faculty Password",
      btn: "Sign In to Teacher Portal",
      hint: "Sign in with the Faculty Email & Password assigned by your Administrator.",
      isStudent: false,
    },
    student: {
      heading: "Student Portal",
      subtitle: "View your personal progress, weak topics, support plan, and study helper.",
      pwLabel: "Student Password",
      btn: "Sign In to Student Portal",
      hint: "Use your Student ID / Roll Number (not email) and password set by your Administrator.",
      isStudent: true,
    },
  };

  function bindGlobalEvents() {
    document.querySelectorAll(".portal-tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedPortal = btn.dataset.portal || "admin";
        const meta = PORTAL_META[selectedPortal] || PORTAL_META.admin;
        document.querySelectorAll(".portal-tab-btn").forEach((b) => {
          const isAct = b === btn;
          b.classList.toggle("active", isAct);
          b.setAttribute("aria-pressed", isAct ? "true" : "false");
        });
        document.getElementById("login-error")?.classList.add("hidden");
        const h = document.getElementById("signin-heading");
        const s = document.getElementById("signin-subtitle");
        const emailWrap = document.getElementById("login-id-field");
        const emailLabel = document.getElementById("login-id-label");
        const emailInput = document.getElementById("login-email");
        const stuWrap = document.getElementById("login-student-field");
        const stuInput = document.getElementById("login-student-id");
        const pwLabel = document.getElementById("login-password-label");
        const b = document.getElementById("btn-login-submit");
        const hint = document.getElementById("portal-hint");
        if (h) h.textContent = meta.heading;
        if (s) s.textContent = meta.subtitle;
        if (pwLabel) pwLabel.textContent = meta.pwLabel;
        if (b) b.textContent = meta.btn;
        if (hint) hint.textContent = meta.hint;
        if (meta.isStudent) {
          emailWrap?.classList.add("hidden");
          emailInput.required = false;
          stuWrap?.classList.remove("hidden");
          stuInput.required = true;
        } else {
          stuWrap?.classList.add("hidden");
          stuInput.required = false;
          emailWrap?.classList.remove("hidden");
          emailInput.required = true;
          if (emailLabel) emailLabel.textContent = meta.idLabel;
          emailInput.placeholder = meta.placeholder;
        }
      });
    });

    document.getElementById("login-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errBox = document.getElementById("login-error");
      errBox.classList.add("hidden");
      const password = document.getElementById("login-password").value;
      const body = selectedPortal === "student"
        ? {
            portal: "student",
            student_id: document.getElementById("login-student-id").value.trim(),
            email: "",
            password,
          }
        : {
            portal: selectedPortal,
            email: document.getElementById("login-email").value.trim(),
            password,
          };
      try {
        const res = await API.post("/api/auth/login", body);
        await startSession(res.token, res.user);
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    });

    const bootstrapForm = document.getElementById("bootstrap-form");
    if (bootstrapForm) {
      bootstrapForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const errBox = document.getElementById("setup-error");
        errBox.classList.add("hidden");
        try {
          const res = await API.post("/api/auth/bootstrap-admin", {
            name: document.getElementById("setup-name").value.trim(),
            email: document.getElementById("setup-email").value.trim(),
            password: document.getElementById("setup-password").value,
          });
          await startSession(res.token, res.user);
          UI.toast("Administrator account created. Upload an Excel or CSV file in Dataset Management to begin.", "success");
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
        }
      });
    }

    document.getElementById("btn-logout").addEventListener("click", async () => {
      try { await API.post("/api/auth/logout", {}); } catch (_) {}
      API.setToken("");
      state.user = null;
      showLogin();
      await refreshSetupScreen();
    });

    // Accessibility / Tier-3 Lite Mode popover
    const a11yBtn = document.getElementById("btn-a11y-toggle");
    const a11yPop = document.getElementById("a11y-popover");
    if (a11yBtn && a11yPop) {
      const applyA11y = () => {
        let prefs = { large: false, contrast: false, lite: false };
        try { prefs = Object.assign(prefs, JSON.parse(localStorage.getItem("edulert_a11y") || "{}")); } catch (_) {}
        document.body.classList.toggle("a11y-large", Boolean(prefs.large));
        document.body.classList.toggle("a11y-contrast", Boolean(prefs.contrast));
        document.body.classList.toggle("a11y-lite", Boolean(prefs.lite));
        document.getElementById("chk-a11y-large").checked = Boolean(prefs.large);
        document.getElementById("chk-a11y-contrast").checked = Boolean(prefs.contrast);
        document.getElementById("chk-a11y-lite").checked = Boolean(prefs.lite);
      };
      const saveA11y = () => {
        const prefs = {
          large: document.getElementById("chk-a11y-large").checked,
          contrast: document.getElementById("chk-a11y-contrast").checked,
          lite: document.getElementById("chk-a11y-lite").checked,
        };
        try { localStorage.setItem("edulert_a11y", JSON.stringify(prefs)); } catch (_) {}
        applyA11y();
      };
      applyA11y();
      a11yBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        a11yPop.classList.toggle("hidden");
      });
      ["chk-a11y-large", "chk-a11y-contrast", "chk-a11y-lite"].forEach((id) => {
        document.getElementById(id).addEventListener("change", saveA11y);
      });
      document.addEventListener("click", (e) => {
        if (!a11yPop.classList.contains("hidden") && !a11yPop.contains(e.target) && e.target !== a11yBtn) {
          a11yPop.classList.add("hidden");
        }
      });
    }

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
      await refreshSetupScreen();
      return;
    }
    try {
      const res = await API.get("/api/auth/me");
      state.user = res.user;
      state.dataset = res.active_dataset;
      updateSidebarUser();
      showApp();
      await reloadMeta();
      const defaultView = state.user.role === "student" ? "student-home" : "overall-analysis";
      const initialHash = window.location.hash.replace(/^#/, "") || defaultView;
      await navigate(initialHash, false);
    } catch (_) {
      API.setToken("");
      showLogin();
      await refreshSetupScreen();
    }
  }

  // PPT Slide 3: Interactive 8-Step EDULERT Cycle (updated to remaining active routes)
  const WORKFLOW_STEPS = [
    { num: 1, title: "Collect", desc: "Gather previous exam and assessment results (CSV/Excel).", route: "datasets", adminOnly: true },
    { num: 2, title: "Clean & Organise", desc: "Tidy missing values, duplicates, and scales so data can be compared.", route: "datasets", adminOnly: true },
    { num: 3, title: "Find Weak Topics", desc: "Analyse class, section & subject marks to spot weak topics.", route: "class-management" },
    { num: 4, title: "Predict", desc: "Use AI to predict possible future difficulties where data supports it.", route: "risk-lab" },
    { num: 5, title: "Explain Why", desc: "Show plain-language reasons behind each identified risk.", route: "risk-lab" },
    { num: 6, title: "Track Plans", desc: "Log and review targeted support plans and teacher remarks.", route: "interventions" },
    { num: 7, title: "Show Dashboards", desc: "Share consolidated analysis with teachers, admins, and students.", route: "overall-analysis" },
    { num: 8, title: "Check Improvement", desc: "Analyse future results to see if support actually worked.", route: "tracker", accent: true },
  ];

  function renderCycleStrip(role) {
    return `
      <div class="cycle-strip" aria-label="EDULERT 8-step workflow">
        ${WORKFLOW_STEPS.map((st) => {
          const target = (st.adminOnly && role !== "admin") ? "overall-analysis" : st.route;
          return `
            <button type="button" class="cycle-step-btn ${st.accent ? "accent" : ""}" onclick="App.navigate('${target}')" title="${UI.esc(st.desc)}">
              <span class="cycle-step-num">Step ${st.num}</span>
              <span class="cycle-step-label">${UI.esc(st.title)}</span>
            </button>
          `;
        }).join("")}
      </div>
    `;
  }

  function openWorkflowModal() {
    const loggedIn = Boolean(state.user);
    const isAdmin = state.user?.role === "admin";
    UI.openModal("How Does EDULERT Work? (8-Step Cycle)", `
      <p class="muted" style="margin-bottom:14px;">The cycle repeats with every new assessment, so each round of support is measured.</p>
      <div class="workflow-grid">
        ${WORKFLOW_STEPS.map((st) => {
          const target = (st.adminOnly && !isAdmin) ? "overall-analysis" : st.route;
          const clickAttr = loggedIn ? `onclick="UI.closeModal();App.navigate('${target}')"` : "";
          return `
            <button type="button" class="workflow-card ${st.accent ? "last" : ""}" ${clickAttr}>
              <span class="step-kicker">Step ${st.num}</span>
              <h4>${UI.esc(st.title)}</h4>
              <p>${UI.esc(st.desc)}</p>
            </button>
          `;
        }).join("")}
      </div>
      <div style="margin-top:16px;font-size:12.5px;color:var(--text-muted);">
        <span>${loggedIn ? "Click any step to jump straight to that feature." : "Sign in above to use each step with real uploaded data."}</span>
      </div>
    `);
  }

  function setFilters(patch) {
    Object.entries(patch || {}).forEach(([k, v]) => {
      if (v !== undefined && v !== null) state.filters[k] = v;
    });
    const item = findNavItem(state.view);
    renderFilterBar(Boolean(item.showFilters));
    refresh();
  }

  return {
    init,
    navigate,
    refresh,
    reloadMeta,
    setFilters,
    renderCycleStrip,
    openWorkflowModal,
    currentView: () => state.view,
    currentUser: () => state.user,
  };
})();

document.addEventListener("DOMContentLoaded", () => App.init());
