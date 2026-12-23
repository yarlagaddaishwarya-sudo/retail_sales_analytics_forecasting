/**
 * static/js/charts.js
 * -------------------
 * Simple reusable Chart.js helper functions used across templates.
 * All charts use calm blue and green accents matching the UI theme.
 */

const THEME_COLORS = {
  blue: "#2563eb",
  blueFill: "rgba(37, 99, 235, 0.12)",
  green: "#10b981",
  greenFill: "rgba(16, 185, 129, 0.12)",
  amber: "#f59e0b",
  slate: "#64748b",
  grid: "#eef2f7",
};

function renderLineTrendChart(canvasId, labels, values, datasetLabel, isCurrency) {
  const ctx = document.getElementById(canvasId);
  if (!ctx) return;

  new Chart(ctx, {
    type: "line",
    data: {
      labels: labels,
      datasets: [
        {
          label: datasetLabel,
          data: values,
          borderColor: THEME_COLORS.blue,
          backgroundColor: THEME_COLORS.blueFill,
          borderWidth: 2.5,
          tension: 0.25,
          fill: true,
          pointRadius: 3.5,
          pointHoverRadius: 5,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: true, position: "top" },
        tooltip: {
          callbacks: {
            label: function (context) {
              const val = Number(context.parsed.y || 0);
              return isCurrency
                ? `${context.dataset.label}: $${val.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                : `${context.dataset.label}: ${val.toLocaleString()} units`;
            },
          },
        },
      },
      scales: {
        x: { grid: { display: false } },
        y: {
          beginAtZero: false,
          grid: { color: THEME_COLORS.grid },
          ticks: {
            callback: function (value) {
              return isCurrency ? `$${Number(value).toLocaleString()}` : value;
            },
          },
        },
      },
    },
  });
}

function renderBarChart(canvasId, labels, values, datasetLabel, colorHex, isCurrency) {
  const ctx = document.getElementById(canvasId);
  if (!ctx) return;

  new Chart(ctx, {
    type: "bar",
    data: {
      labels: labels,
      datasets: [
        {
          label: datasetLabel,
          data: values,
          backgroundColor: colorHex || THEME_COLORS.green,
          borderRadius: 6,
          maxBarThickness: 46,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: function (context) {
              const val = Number(context.parsed.y || 0);
              return isCurrency
                ? `$${val.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                : `${val.toLocaleString()} units`;
            },
          },
        },
      },
      scales: {
        x: { grid: { display: false } },
        y: {
          beginAtZero: true,
          grid: { color: THEME_COLORS.grid },
          ticks: {
            callback: function (value) {
              return isCurrency ? `$${Number(value).toLocaleString()}` : value;
            },
          },
        },
      },
    },
  });
}

function renderForecastComparisonChart(canvasId, labels, actualData, smaData, wmaData) {
  const ctx = document.getElementById(canvasId);
  if (!ctx) return;

  new Chart(ctx, {
    type: "line",
    data: {
      labels: labels,
      datasets: [
        {
          label: "Actual Quantity Sold",
          data: actualData,
          borderColor: THEME_COLORS.slate,
          backgroundColor: "rgba(100, 116, 139, 0.08)",
          borderWidth: 2.5,
          tension: 0.15,
          pointRadius: 4,
          spanGaps: false,
        },
        {
          label: "SMA Prediction",
          data: smaData,
          borderColor: THEME_COLORS.blue,
          borderWidth: 2,
          borderDash: [6, 4],
          tension: 0.2,
          pointRadius: 3.5,
          spanGaps: false,
        },
        {
          label: "WMA Prediction",
          data: wmaData,
          borderColor: THEME_COLORS.green,
          borderWidth: 2.5,
          tension: 0.2,
          pointRadius: 3.5,
          spanGaps: false,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: true, position: "top" },
        tooltip: {
          mode: "index",
          intersect: false,
        },
      },
      scales: {
        x: { grid: { display: false } },
        y: {
          beginAtZero: true,
          title: { display: true, text: "Units Sold" },
          grid: { color: THEME_COLORS.grid },
        },
      },
    },
  });
}

function renderAccuracyBarChart(canvasId, labels, smaValues, wmaValues, yAxisLabel) {
  const ctx = document.getElementById(canvasId);
  if (!ctx) return;

  new Chart(ctx, {
    type: "bar",
    data: {
      labels: labels,
      datasets: [
        {
          label: "SMA",
          data: smaValues,
          backgroundColor: THEME_COLORS.blue,
          borderRadius: 5,
        },
        {
          label: "WMA",
          data: wmaValues,
          backgroundColor: THEME_COLORS.green,
          borderRadius: 5,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: true, position: "top" },
      },
      scales: {
        x: { grid: { display: false } },
        y: {
          beginAtZero: true,
          title: { display: true, text: yAxisLabel },
          grid: { color: THEME_COLORS.grid },
        },
      },
    },
  });
}
