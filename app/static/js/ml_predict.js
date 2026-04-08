/**
 * Luna Bay Port TOS — ml_predict.js
 * Plotly chart + AJAX untuk halaman prediksi ML
 */

let currentMetric  = 'gate_in';
let currentPeriods = 30;
let lastForecast   = null;

const METRIC_LABELS = {
    gate_in:    'Gate-In Volume',
    gate_out:   'Gate-Out Volume',
    loading:    'Loading Volume',
    discharging:'Discharging Volume',
    throughput: 'Total Throughput',
};

// ------------------------------------------------------------------ //
//  SELECTION HELPERS
// ------------------------------------------------------------------ //

function selectMetric(el) {
    document.querySelectorAll('.metric-card').forEach(c => c.classList.remove('active'));
    el.classList.add('active');
    currentMetric = el.dataset.metric;
}

function selectPeriod(el) {
    document.querySelectorAll('.period-btn').forEach(b => b.classList.remove('active'));
    el.classList.add('active');
    currentPeriods = parseInt(el.dataset.period);
}

function showChart() {
    document.getElementById('chart-area').style.display = '';
    document.getElementById('table-section').style.display = 'none';
    document.getElementById('btn-show-chart').classList.add('active');
    document.getElementById('btn-show-table').classList.remove('active');
}

function showTable() {
    document.getElementById('chart-area').style.display = 'none';
    document.getElementById('table-section').style.display = '';
    document.getElementById('btn-show-chart').classList.remove('active');
    document.getElementById('btn-show-table').classList.add('active');
}

// ------------------------------------------------------------------ //
//  ALERT
// ------------------------------------------------------------------ //

function showAlert(msg, type) {
    const area = document.getElementById('alert-area');
    area.innerHTML = `
        <div class="alert alert-${type} alert-dismissible fade show py-2 px-3" style="font-size:.85rem;">
            ${msg}
            <button type="button" class="btn-close btn-sm" data-bs-dismiss="alert"></button>
        </div>`;
    setTimeout(() => { area.innerHTML = ''; }, 8000);
}

// ------------------------------------------------------------------ //
//  PREDICT
// ------------------------------------------------------------------ //

document.addEventListener('DOMContentLoaded', function () {

    document.getElementById('btn-predict').addEventListener('click', runPredict);

    const btnRetrain = document.getElementById('btn-retrain');
    if (btnRetrain) btnRetrain.addEventListener('click', runRetrain);

    const btnExport = document.getElementById('btn-export-csv');
    if (btnExport) btnExport.addEventListener('click', runExportCsv);
});

function runPredict() {
    const btn = document.getElementById('btn-predict');
    btn.disabled = true;
    btn.textContent = 'Memproses...';

    document.getElementById('spinner').classList.add('show');
    document.getElementById('empty-state').style.display = 'none';
    document.getElementById('chart-section').style.display = '';
    showChart();

    fetch('/api/ml/forecast', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCsrf(),
        },
        body: JSON.stringify({ metric: currentMetric, periods: currentPeriods }),
    })
    .then(r => r.json())
    .then(resp => {
        btn.disabled = false;
        btn.textContent = '▶ Prediksi';
        document.getElementById('spinner').classList.remove('show');

        if (resp.error) {
            showAlert('&#10007; ' + resp.error, 'danger');
            document.getElementById('chart-section').style.display = 'none';
            document.getElementById('empty-state').style.display = '';
            return;
        }

        lastForecast = resp.data;
        renderPlotly(resp.data);
        renderTable(resp.data);
        loadMetrics();
    })
    .catch(e => {
        btn.disabled = false;
        btn.textContent = '▶ Prediksi';
        document.getElementById('spinner').classList.remove('show');
        showAlert('Koneksi error: ' + e, 'danger');
    });
}

// ------------------------------------------------------------------ //
//  PLOTLY CHART
// ------------------------------------------------------------------ //

function renderPlotly(data) {
    const label = METRIC_LABELS[data.metric] || data.metric;
    document.getElementById('chart-title').innerHTML = '&#128202; Prediksi: ' + label;

    // Confidence interval sebagai shaded area
    const ciX = [...data.dates, ...[...data.dates].reverse()];
    const ciY = [...data.upper, ...[...data.lower].reverse()];

    const traces = [
        // Confidence interval fill
        {
            x: ciX,
            y: ciY,
            fill: 'toself',
            fillcolor: 'rgba(43,108,176,0.15)',
            line: { color: 'transparent' },
            name: 'Confidence Interval (80%)',
            type: 'scatter',
            hoverinfo: 'skip',
            showlegend: true,
        },
        // Historical
        {
            x: data.historical_dates,
            y: data.historical_values,
            mode: 'lines',
            name: 'Historis (60 hari)',
            line: { color: '#38a169', width: 2 },
            type: 'scatter',
        },
        // Prediction
        {
            x: data.dates,
            y: data.predicted,
            mode: 'lines+markers',
            name: 'Prediksi (' + data.periods + ' hari)',
            line: { color: '#2b6cb0', width: 2.5, dash: 'dash' },
            marker: { size: 5, color: '#2b6cb0' },
            type: 'scatter',
        },
    ];

    const layout = {
        margin: { t: 20, r: 20, b: 50, l: 50 },
        xaxis: {
            title: 'Tanggal',
            showgrid: false,
            tickangle: -30,
        },
        yaxis: {
            title: 'Volume',
            rangemode: 'tozero',
            gridcolor: '#e2e8f0',
        },
        legend: { orientation: 'h', y: -0.18 },
        plot_bgcolor: '#fff',
        paper_bgcolor: '#fff',
        font: { family: "'Segoe UI', system-ui, sans-serif", size: 12 },
        shapes: [{
            // Vertical line: today / boundary
            type: 'line',
            x0: data.dates[0], x1: data.dates[0],
            y0: 0, y1: 1,
            yref: 'paper',
            line: { color: '#e53e3e', width: 1.5, dash: 'dot' },
        }],
        annotations: [{
            x: data.dates[0],
            y: 1, yref: 'paper',
            text: 'Mulai Prediksi',
            showarrow: false,
            font: { size: 10, color: '#e53e3e' },
            xanchor: 'left',
        }],
    };

    Plotly.react('chart-area', traces, layout, {
        responsive: true,
        displayModeBar: true,
        modeBarButtonsToRemove: ['lasso2d', 'select2d'],
    });
}

// ------------------------------------------------------------------ //
//  TABLE
// ------------------------------------------------------------------ //

function renderTable(data) {
    const tbody = document.getElementById('pred-table-body');
    let html = '';
    data.dates.forEach(function (date, i) {
        const pred  = data.predicted[i];
        const low   = data.lower[i];
        const high  = data.upper[i];
        const range = (high - low).toFixed(1);
        html += `<tr>
            <td>${i + 1}</td>
            <td>${date}</td>
            <td><strong>${pred}</strong></td>
            <td>${low}</td>
            <td>${high}</td>
            <td>± ${(range / 2).toFixed(1)}</td>
        </tr>`;
    });
    tbody.innerHTML = html || '<tr><td colspan="6" class="text-center text-muted">Tidak ada data.</td></tr>';
}

// ------------------------------------------------------------------ //
//  LOAD METRICS
// ------------------------------------------------------------------ //

function loadMetrics() {
    fetch('/api/ml/metrics')
        .then(r => r.json())
        .then(data => {
            const p = data.performances[currentMetric];
            const box = document.getElementById('metrics-bar');
            if (p) {
                document.getElementById('m-mae').textContent  = p.mae;
                document.getElementById('m-rmse').textContent = p.rmse;
                document.getElementById('m-mape').textContent = p.mape + '%';
                document.getElementById('m-trained').textContent =
                    'Dilatih: ' + p.trained_at.slice(0, 10) +
                    ' | Data: ' + p.data_start + ' s.d. ' + p.data_end +
                    ' (' + p.train_size + ' hari)';
                box.style.display = '';

                // Update model info box
                const infoBox = document.getElementById('model-info-box');
                const infoContent = document.getElementById('model-info-content');
                infoContent.innerHTML = `
                    <div class="mb-1"><strong>Model:</strong> ARIMA${JSON.stringify(p.order)}</div>
                    <div class="mb-1"><strong>Metric:</strong> ${METRIC_LABELS[p.metric] || p.metric}</div>
                    <div class="mb-1"><strong>Train size:</strong> ${p.train_size} hari</div>
                    <div class="mb-1"><strong>Test size:</strong> ${p.test_size} hari</div>
                    <div><strong>Terakhir dilatih:</strong> ${p.trained_at.slice(0, 16).replace('T', ' ')}</div>
                `;
                infoBox.style.display = '';
            } else {
                box.style.display = 'none';
            }
        });
}

// ------------------------------------------------------------------ //
//  RETRAIN
// ------------------------------------------------------------------ //

function runRetrain() {
    const btn = document.getElementById('btn-retrain');
    if (!confirm(`Retrain model untuk metric "${METRIC_LABELS[currentMetric]}"?\nProses ini membutuhkan data CSV yang valid.`)) return;

    btn.disabled = true;
    btn.textContent = 'Melatih...';

    fetch('/api/ml/retrain', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCsrf(),
        },
        body: JSON.stringify({ metric: currentMetric }),
    })
    .then(r => r.json())
    .then(data => {
        btn.disabled = false;
        btn.textContent = '🔄 Retrain Model';
        if (data.error) {
            showAlert('&#10007; Retrain gagal: ' + data.error, 'danger');
        } else {
            const m = data.meta;
            showAlert(
                `&#10003; Retrain selesai! MAE: ${m.mae} | RMSE: ${m.rmse} | MAPE: ${m.mape}%`,
                'success'
            );
            // Update metric card score
            document.querySelectorAll('.metric-card').forEach(card => {
                if (card.dataset.metric === currentMetric) {
                    card.querySelector('.metric-score').innerHTML =
                        `MAE ${m.mae} &nbsp;|&nbsp; RMSE ${m.rmse} &nbsp;|&nbsp; <small>${m.trained_at.slice(0,10)}</small>`;
                    card.querySelector('.metric-score').classList.remove('text-danger');
                }
            });
            loadMetrics();
        }
    })
    .catch(e => {
        btn.disabled = false;
        btn.textContent = '🔄 Retrain Model';
        showAlert('Koneksi error: ' + e, 'danger');
    });
}

// ------------------------------------------------------------------ //
//  EXPORT CSV
// ------------------------------------------------------------------ //

function runExportCsv() {
    const btn = document.getElementById('btn-export-csv');
    btn.disabled = true;
    btn.textContent = 'Exporting...';

    fetch('/api/export/csv', {
        method: 'POST',
        headers: { 'X-CSRFToken': getCsrf() },
    })
    .then(r => {
        if (!r.ok) throw new Error('Server error: ' + r.status);
        return r.json();
    })
    .then(data => {
        btn.disabled = false;
        btn.innerHTML = '&#128196; Export CSV Sekarang';
        if (data.error) {
            showAlert('&#10007; Export gagal: ' + data.error, 'danger');
            return;
        }
        showAlert(`&#10003; Export selesai: ${data.success}/${data.total} file.`, 'success');
        // Reload halaman agar status CSV terupdate
        setTimeout(() => location.reload(), 1500);
    })
    .catch(e => {
        btn.disabled = false;
        btn.innerHTML = '&#128196; Export CSV Sekarang';
        showAlert('&#10007; Export gagal: ' + e.message, 'danger');
    });
}

// ------------------------------------------------------------------ //
//  CSRF
// ------------------------------------------------------------------ //

function getCsrf() {
    const el = document.querySelector('meta[name="csrf-token"]');
    return el ? el.getAttribute('content') : '';
}
