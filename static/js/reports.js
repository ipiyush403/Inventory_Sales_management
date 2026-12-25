/* GreenLeaf Grocers — Plotly Analytics Charts with Revenue / Quantity toggle */
(function () {
  const data = window.ANALYTICS_CHARTS;
  if (!data || typeof Plotly === "undefined") return;

  const currency = window.APP_CURRENCY || "₹";
  let currentMode = "revenue"; // 'revenue' | 'quantity'

  function makeBaseLayout() {
    return {
      margin: { t: 16, r: 18, b: 44, l: 58 },
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      font: { family: "Inter, Segoe UI, system-ui, sans-serif", size: 12, color: "#334155" },
      xaxis: { gridcolor: "#edf2ef", linecolor: "#dce5df" },
      yaxis: { gridcolor: "#edf2ef", linecolor: "#dce5df" },
      hoverlabel: { bgcolor: "#0f291c", font: { color: "#fff", size: 12 } },
    };
  }
  const config = { responsive: true, displayModeBar: false };

  function renderDaily(elId) {
    const el = document.getElementById(elId);
    if (!el) return;
    if (!data.daily.dates.length) {
      el.innerHTML = '<div class="empty-state">No sales recorded in the selected date range.</div>';
      return;
    }
    const isRev = currentMode === "revenue";
    const traces = [
      {
        x: data.daily.dates,
        y: isRev ? data.daily.revenue : data.daily.quantity,
        type: "scatter",
        mode: "lines+markers",
        name: "Actual",
        line: { color: "#15803d", width: 2.5, shape: "spline" },
        marker: { size: 5, color: "#15803d" },
        fill: "tozeroy",
        fillcolor: "rgba(21,128,61,0.08)",
        hovertemplate: isRev
          ? `%{x}<br><b>${currency}%{y:,.2f}</b><extra></extra>`
          : "%{x}<br><b>%{y:,} units</b><extra></extra>",
      },
    ];
    if (el.dataset.includeForecast === "true" && data.forecast && data.forecast.dates.length) {
      const lastDate = data.daily.dates[data.daily.dates.length - 1];
      const lastVal = isRev
        ? data.daily.revenue[data.daily.revenue.length - 1]
        : data.daily.quantity[data.daily.quantity.length - 1];
      traces.push({
        x: [lastDate, ...data.forecast.dates],
        y: [lastVal, ...(isRev ? data.forecast.revenue : data.forecast.quantity)],
        type: "scatter",
        mode: "lines+markers",
        name: "7-Day Forecast",
        line: { color: "#d97706", width: 2.2, dash: "dash" },
        marker: { size: 5, color: "#d97706" },
        hovertemplate: isRev
          ? `Forecast %{x}<br><b>${currency}%{y:,.2f}</b><extra></extra>`
          : "Forecast %{x}<br><b>%{y:,} units</b><extra></extra>",
      });
    }
    const layout = makeBaseLayout();
    layout.legend = { orientation: "h", y: 1.12, x: 0 };
    layout.xaxis.type = "date";
    layout.yaxis.type = "linear";
    layout.yaxis.title = isRev ? `Revenue (${currency})` : "Units Sold";
    Plotly.newPlot(el, traces, layout, config);
  }

  function renderMonthly(elId) {
    const el = document.getElementById(elId);
    if (!el) return;
    if (!data.monthly.months.length) {
      el.innerHTML = '<div class="empty-state">No monthly data available.</div>';
      return;
    }
    const isRev = currentMode === "revenue";
    const layout = makeBaseLayout();
    layout.xaxis.type = "category";
    layout.yaxis.type = "linear";
    layout.yaxis.title = isRev ? `Revenue (${currency})` : "Units Sold";
    Plotly.newPlot(
      el,
      [
        {
          x: data.monthly.months,
          y: isRev ? data.monthly.revenue : data.monthly.quantity,
          type: "bar",
          marker: { color: "#0f766e", opacity: 0.9 },
          hovertemplate: isRev
            ? `%{x}<br><b>${currency}%{y:,.2f}</b><extra></extra>`
            : "%{x}<br><b>%{y:,} units</b><extra></extra>",
        },
      ],
      layout,
      config
    );
  }

  function renderTopProducts(elId) {
    const el = document.getElementById(elId);
    if (!el) return;
    const isRev = currentMode === "revenue";
    const series = isRev ? data.top_revenue : data.top_quantity;
    if (!series.names.length) {
      el.innerHTML = '<div class="empty-state">No product sales yet.</div>';
      return;
    }
    const layout = makeBaseLayout();
    layout.margin = { t: 10, r: 24, b: 44, l: 155 };
    layout.xaxis.type = "linear";
    layout.xaxis.title = isRev ? `Revenue (${currency})` : "Quantity Sold";
    layout.yaxis.type = "category";
    layout.yaxis.automargin = true;
    Plotly.newPlot(
      el,
      [
        {
          x: series.values,
          y: series.names,
          type: "bar",
          orientation: "h",
          marker: { color: "#15803d" },
          hovertemplate: isRev
            ? `%{y}<br><b>${currency}%{x:,.2f}</b><extra></extra>`
            : "%{y}<br><b>%{x:,} units</b><extra></extra>",
        },
      ],
      layout,
      config
    );
  }

  function renderCategoryDonut(elId) {
    const el = document.getElementById(elId);
    if (!el) return;
    if (!data.categories.labels.length) {
      el.innerHTML = '<div class="empty-state">No category data available.</div>';
      return;
    }
    const isRev = currentMode === "revenue";
    Plotly.newPlot(
      el,
      [
        {
          labels: data.categories.labels,
          values: isRev ? data.categories.revenue : data.categories.quantity,
          type: "pie",
          hole: 0.54,
          marker: { colors: data.categories.colors },
          textinfo: "percent",
          hovertemplate: isRev
            ? `%{label}<br><b>${currency}%{value:,.2f}</b> (%{percent})<extra></extra>`
            : "%{label}<br><b>%{value:,} units</b> (%{percent})<extra></extra>",
        },
      ],
      {
        margin: { t: 12, r: 12, b: 12, l: 12 },
        paper_bgcolor: "rgba(0,0,0,0)",
        font: { family: "Inter, Segoe UI, system-ui, sans-serif", size: 12 },
        showlegend: true,
        legend: { orientation: "v", x: 1.0, y: 0.5 },
      },
      config
    );
  }

  function renderAll() {
    renderDaily("chart-daily");
    renderMonthly("chart-monthly");
    renderTopProducts("chart-top-products");
    renderCategoryDonut("chart-category");
  }

  document.querySelectorAll("[data-metric-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      currentMode = btn.dataset.metricToggle;
      document
        .querySelectorAll("[data-metric-toggle]")
        .forEach((b) => b.classList.toggle("active", b.dataset.metricToggle === currentMode));
      renderAll();
    });
  });

  // Report table tabs
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
      document
        .querySelectorAll(".tab-panel")
        .forEach((p) => p.classList.toggle("active", p.id === target));
    });
  });

  renderAll();
})();
