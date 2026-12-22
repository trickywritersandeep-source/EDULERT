/* EDULERT — Chart.js visualization manager */
const Charts = (() => {
  const instances = {};

  const PALETTE = {
    navy: "#16324f",
    blue: "#2563eb",
    teal: "#0d9488",
    amber: "#d97706",
    red: "#dc2626",
    indigo: "#4f46e5",
    slate: "#64748b",
    grid: "#e8eef5",
  };

  function destroyAll() {
    Object.keys(instances).forEach((k) => {
      try { instances[k].destroy(); } catch (_) {}
      delete instances[k];
    });
  }

  function destroy(id) {
    if (instances[id]) {
      try { instances[id].destroy(); } catch (_) {}
      delete instances[id];
    }
  }

  function mount(id, config) {
    destroy(id);
    const canvas = document.getElementById(id);
    if (!canvas || typeof Chart === "undefined") return null;
    const ctx = canvas.getContext("2d");
    const chart = new Chart(ctx, config);
    instances[id] = chart;
    return chart;
  }

  const baseFont = { family: "Inter, -apple-system, BlinkMacSystemFont, sans-serif", size: 11.5 };

  function scoreColor(val) {
    if (val >= 70) return PALETTE.teal;
    if (val >= 55) return PALETTE.blue;
    if (val >= 45) return PALETTE.amber;
    return PALETTE.red;
  }

  function renderTrendLine(canvasId, series, opts = {}) {
    if (!series || !series.length) return null;
    const labels = series.map((s) => s.label);
    const scores = series.map((s) => s.avg_score ?? s.score);
    const datasets = [
      {
        label: opts.label || "Average Score (%)",
        data: scores,
        borderColor: PALETTE.blue,
        backgroundColor: "rgba(37, 99, 235, 0.10)",
        borderWidth: 2.5,
        fill: true,
        tension: 0.28,
        pointRadius: 4,
        pointHoverRadius: 6,
        pointBackgroundColor: "#ffffff",
        pointBorderColor: PALETTE.blue,
        pointBorderWidth: 2,
      },
    ];

    if (opts.showProficiency && series.some((s) => s.proficiency_rate !== undefined)) {
      datasets.push({
        label: "Proficiency Rate (%)",
        data: series.map((s) => s.proficiency_rate),
        borderColor: PALETTE.teal,
        backgroundColor: "transparent",
        borderWidth: 2,
        borderDash: [5, 4],
        tension: 0.25,
        pointRadius: 3,
      });
    }

    if (opts.predictedNext !== undefined && opts.predictedNext !== null) {
      labels.push("Predicted Next");
      const last = scores[scores.length - 1];
      datasets[0].data.push(null);
      datasets.push({
        label: "Predicted Next Score",
        data: Array(Math.max(0, scores.length - 1)).fill(null).concat([last, opts.predictedNext]),
        borderColor: PALETTE.amber,
        backgroundColor: PALETTE.amber,
        borderWidth: 2.5,
        borderDash: [6, 5],
        tension: 0,
        pointRadius: 5,
        pointBackgroundColor: [PALETTE.blue, PALETTE.amber],
      });
    }

    return mount(canvasId, {
      type: "line",
      data: { labels, datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { display: datasets.length > 1, position: "top", labels: { font: baseFont, boxWidth: 12, usePointStyle: true } },
          tooltip: {
            backgroundColor: PALETTE.navy,
            padding: 10,
            cornerRadius: 8,
            callbacks: { label: (c) => (c.parsed.y !== null ? `${c.dataset.label}: ${c.parsed.y.toFixed(1)}%` : "") },
          },
        },
        scales: {
          x: { grid: { display: false }, ticks: { font: baseFont, color: PALETTE.slate, maxRotation: 25 } },
          y: { min: opts.minY ?? 0, max: 100, grid: { color: PALETTE.grid }, ticks: { font: baseFont, color: PALETTE.slate, callback: (v) => `${v}%` } },
        },
      },
    });
  }

  function renderRiskDoughnut(canvasId, high, watch, onTrack) {
    return mount(canvasId, {
      type: "doughnut",
      data: {
        labels: ["High Risk", "Watchlist", "On Track"],
        datasets: [{
          data: [high, watch, onTrack],
          backgroundColor: [PALETTE.red, PALETTE.amber, PALETTE.teal],
          borderWidth: 3,
          borderColor: "#ffffff",
          hoverOffset: 5,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "66%",
        plugins: {
          legend: { position: "bottom", labels: { font: baseFont, padding: 14, usePointStyle: true } },
          tooltip: { backgroundColor: PALETTE.navy, padding: 10, cornerRadius: 8 },
        },
      },
    });
  }

  function renderHorizontalBars(canvasId, labels, values, opts = {}) {
    if (!labels || !labels.length) return null;
    return mount(canvasId, {
      type: "bar",
      data: {
        labels,
        datasets: [{
          label: opts.label || "Average Score (%)",
          data: values,
          backgroundColor: opts.color ? opts.color : values.map((v) => scoreColor(v)),
          borderRadius: 6,
          barThickness: opts.barThickness || 22,
        }],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: PALETTE.navy,
            padding: 10,
            cornerRadius: 8,
            callbacks: { label: (c) => `${opts.label || "Score"}: ${c.parsed.x.toFixed(1)}${opts.unit ?? "%"}` },
          },
        },
        scales: {
          x: { min: 0, max: opts.maxX ?? 100, grid: { color: PALETTE.grid }, ticks: { font: baseFont, color: PALETTE.slate, callback: (v) => `${v}${opts.unit ?? "%"}` } },
          y: { grid: { display: false }, ticks: { font: baseFont, color: "#1e293b" } },
        },
      },
    });
  }

  function renderGroupedBars(canvasId, labels, datasets, opts = {}) {
    if (!labels || !labels.length) return null;
    return mount(canvasId, {
      type: "bar",
      data: { labels, datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "top", labels: { font: baseFont, boxWidth: 12, usePointStyle: true } },
          tooltip: {
            backgroundColor: PALETTE.navy,
            padding: 10,
            cornerRadius: 8,
            callbacks: { label: (c) => `${c.dataset.label}: ${c.parsed.y.toFixed(1)}${opts.unit ?? "%"}` },
          },
        },
        scales: {
          x: { grid: { display: false }, ticks: { font: baseFont, color: "#1e293b", maxRotation: 20 } },
          y: { min: 0, max: opts.maxY ?? 100, grid: { color: PALETTE.grid }, ticks: { font: baseFont, color: PALETTE.slate, callback: (v) => `${v}${opts.unit ?? "%"}` } },
        },
      },
    });
  }

  function renderForecastScatter(canvasId, profiles) {
    const highPts = [];
    const watchPts = [];
    const okPts = [];
    profiles.forEach((p) => {
      const pt = { x: p.current_avg, y: p.predicted_next, label: p.label, topic: p.weakest_topic };
      if (p.risk_level === "High Risk") highPts.push(pt);
      else if (p.risk_level === "Watchlist") watchPts.push(pt);
      else okPts.push(pt);
    });
    return mount(canvasId, {
      type: "scatter",
      data: {
        datasets: [
          { label: "High Risk", data: highPts, backgroundColor: "rgba(220, 38, 38, 0.78)", pointRadius: 6 },
          { label: "Watchlist", data: watchPts, backgroundColor: "rgba(217, 119, 6, 0.78)", pointRadius: 6 },
          { label: "On Track", data: okPts, backgroundColor: "rgba(13, 148, 136, 0.72)", pointRadius: 5.5 },
          {
            label: "No-Change Line",
            data: [{ x: 15, y: 15 }, { x: 100, y: 100 }],
            type: "line",
            borderColor: "#94a3b8",
            borderDash: [5, 5],
            borderWidth: 1.5,
            pointRadius: 0,
            fill: false,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "top", labels: { font: baseFont, usePointStyle: true } },
          tooltip: {
            backgroundColor: PALETTE.navy,
            padding: 10,
            cornerRadius: 8,
            callbacks: {
              label: (c) => {
                const raw = c.raw || {};
                if (!raw.label) return null;
                return `${raw.label}: Current ${raw.x}% → Predicted ${raw.y}%`;
              },
            },
          },
        },
        scales: {
          x: { title: { display: true, text: "Current Average (%)", font: baseFont }, min: 15, max: 100, grid: { color: PALETTE.grid } },
          y: { title: { display: true, text: "Predicted Next Assessment (%)", font: baseFont }, min: 15, max: 100, grid: { color: PALETTE.grid } },
        },
      },
    });
  }

  return { PALETTE, destroyAll, destroy, mount, renderTrendLine, renderRiskDoughnut, renderHorizontalBars, renderGroupedBars, renderForecastScatter };
})();
