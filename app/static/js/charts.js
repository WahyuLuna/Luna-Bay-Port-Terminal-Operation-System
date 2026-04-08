/**
 * Luna Bay Port TOS — charts.js
 * Chart.js v4 helpers + AJAX refresh untuk semua dashboard chart
 */

// Registry untuk update chart tanpa recreate
const chartRegistry = {};

Chart.defaults.font.family = "'Segoe UI', system-ui, sans-serif";
Chart.defaults.font.size = 12;

// ------------------------------------------------------------------ //
//  HELPERS
// ------------------------------------------------------------------ //

function _getLabelsValues(data, labelKey, valueKey) {
    if (Array.isArray(data)) {
        return {
            labels: data.map(d => d[labelKey]),
            values: data.map(d => d[valueKey])
        };
    }
    // Object (dict) — keys as labels, values as values
    return {
        labels: Object.keys(data),
        values: Object.values(data)
    };
}

function _destroyIfExists(canvasId) {
    if (chartRegistry[canvasId]) {
        chartRegistry[canvasId].destroy();
        delete chartRegistry[canvasId];
    }
}

const PALETTE = [
    '#2b6cb0', '#38a169', '#d69e2e', '#e53e3e', '#805ad5',
    '#38b2ac', '#dd6b20', '#3182ce', '#68d391', '#f6ad55'
];

// ------------------------------------------------------------------ //
//  LINE CHART
// ------------------------------------------------------------------ //
function initLineChart(canvasId, data, labelKey, valueKey, label, color) {
    _destroyIfExists(canvasId);
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const lv = _getLabelsValues(data, labelKey, valueKey);
    const chart = new Chart(canvas, {
        type: 'line',
        data: {
            labels: lv.labels,
            datasets: [{
                label: label,
                data: lv.values,
                borderColor: color || '#2b6cb0',
                backgroundColor: (color || '#2b6cb0') + '22',
                fill: false,
                tension: 0.3,
                pointRadius: lv.labels.length > 30 ? 2 : 4,
                pointHoverRadius: 6,
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
                x: { grid: { display: false }, ticks: { maxTicksLimit: 10 } },
                y: { beginAtZero: true, grid: { color: '#e2e8f0' } }
            }
        }
    });
    chartRegistry[canvasId] = chart;
    return chart;
}

// ------------------------------------------------------------------ //
//  AREA CHART
// ------------------------------------------------------------------ //
function initAreaChart(canvasId, data, labelKey, valueKey, label, color) {
    _destroyIfExists(canvasId);
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const lv = _getLabelsValues(data, labelKey, valueKey);
    const chart = new Chart(canvas, {
        type: 'line',
        data: {
            labels: lv.labels,
            datasets: [{
                label: label,
                data: lv.values,
                borderColor: color || '#38b2ac',
                backgroundColor: (color || '#38b2ac') + '33',
                fill: true,
                tension: 0.4,
                pointRadius: lv.labels.length > 30 ? 2 : 4,
                pointHoverRadius: 6,
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
                x: { grid: { display: false }, ticks: { maxTicksLimit: 10 } },
                y: { beginAtZero: true, grid: { color: '#e2e8f0' } }
            }
        }
    });
    chartRegistry[canvasId] = chart;
    return chart;
}

// ------------------------------------------------------------------ //
//  BAR CHART (untuk doughnut legend-like, e.g. dwell dist)
// ------------------------------------------------------------------ //
function initBarChart(canvasId, data, labelsList, colorsList, label) {
    _destroyIfExists(canvasId);
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    // data may be dict {SHORT:x, NORMAL:y, LONG:z}
    const values = labelsList.map(k => (typeof data === 'object' && !Array.isArray(data)) ? (data[k] || 0) : 0);
    const chart = new Chart(canvas, {
        type: 'bar',
        data: {
            labels: labelsList,
            datasets: [{
                label: label || '',
                data: values,
                backgroundColor: colorsList || PALETTE,
                borderRadius: 4,
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
                x: { grid: { display: false } },
                y: { beginAtZero: true, grid: { color: '#e2e8f0' } }
            }
        }
    });
    chartRegistry[canvasId] = chart;
    return chart;
}

// ------------------------------------------------------------------ //
//  BAR CHART 2 — from array data (date/count pattern)
// ------------------------------------------------------------------ //
function initBarChart2(canvasId, data, labelKey, valueKey, label, color) {
    _destroyIfExists(canvasId);
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const lv = _getLabelsValues(data, labelKey, valueKey);
    const chart = new Chart(canvas, {
        type: 'bar',
        data: {
            labels: lv.labels,
            datasets: [{
                label: label,
                data: lv.values,
                backgroundColor: (color || '#38a169') + 'cc',
                borderColor: color || '#38a169',
                borderWidth: 1,
                borderRadius: 3,
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
                x: { grid: { display: false }, ticks: { maxTicksLimit: 12 } },
                y: { beginAtZero: true, grid: { color: '#e2e8f0' } }
            }
        }
    });
    chartRegistry[canvasId] = chart;
    return chart;
}

// ------------------------------------------------------------------ //
//  DOUGHNUT CHART
// ------------------------------------------------------------------ //
function initDoughnutChart(canvasId, data) {
    _destroyIfExists(canvasId);
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const labels = Object.keys(data);
    const values = Object.values(data);
    const chart = new Chart(canvas, {
        type: 'doughnut',
        data: {
            labels: labels,
            datasets: [{
                data: values,
                backgroundColor: PALETTE.slice(0, labels.length),
                borderWidth: 2,
                borderColor: '#fff',
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'bottom',
                    labels: { boxWidth: 12, padding: 8, font: { size: 11 } }
                }
            },
            cutout: '62%',
        }
    });
    chartRegistry[canvasId] = chart;
    return chart;
}

// ------------------------------------------------------------------ //
//  AJAX REFRESH — update chart dari API
// ------------------------------------------------------------------ //
function refreshChart(canvasId, chartType, days, labelKey, valueKey, color, initFn) {
    fetch('/api/dashboard/data/' + chartType + '?days=' + days)
        .then(function(r) { return r.json(); })
        .then(function(json) {
            // API returns {labels:[], values:[]} OR array
            let data;
            if (Array.isArray(json)) {
                data = json;
            } else if (json.labels && json.values) {
                // Reconstruct array
                data = json.labels.map(function(l, i) {
                    const obj = {};
                    obj[labelKey] = l;
                    obj[valueKey] = json.values[i];
                    return obj;
                });
            } else {
                data = json;
            }
            initFn(canvasId, data, labelKey, valueKey, chartType, color);
        })
        .catch(function(e) { console.warn('refreshChart error:', e); });
}
