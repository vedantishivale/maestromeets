/* ═══════════════════════════════════════
   Chart.js — AI Medical Dashboard
   Hospital Green Theme
   ═══════════════════════════════════════ */

const CHART_COLORS = {
    primary: '#16a34a',
    secondary: '#22c55e',
    success: '#16a34a',
    warning: '#d97706',
    danger: '#dc2626',
    info: '#0891b2',
    grid: 'rgba(0, 0, 0, 0.05)',
    text: '#4b6150',
};

Chart.defaults.color = CHART_COLORS.text;
Chart.defaults.font.family = "'Plus Jakarta Sans', 'Inter', sans-serif";
Chart.defaults.plugins.legend.labels.usePointStyle = true;
Chart.defaults.plugins.legend.labels.pointStyle = 'circle';

// ─── Gauge Chart (Health Score) ───
let gaugeChartInstance = null;

function createGaugeChart(score, label, color) {
    const ctx = document.getElementById('gaugeChart');
    if (!ctx) return;

    if (gaugeChartInstance) gaugeChartInstance.destroy();

    const remaining = 100 - score;

    gaugeChartInstance = new Chart(ctx, {
        type: 'doughnut',
        data: {
            datasets: [{
                data: [score, remaining],
                backgroundColor: [color, '#e8f0ea'],
                borderWidth: 0,
                borderRadius: 6,
            }]
        },
        options: {
            cutout: '78%',
            rotation: -90,
            circumference: 180,
            responsive: false,
            plugins: {
                legend: { display: false },
                tooltip: { enabled: false },
            },
            animation: {
                animateRotate: true,
                duration: 1200,
                easing: 'easeOutQuart',
            }
        }
    });

    document.getElementById('gaugeValue').textContent = score;
    document.getElementById('gaugeLabel').textContent = label;
    document.getElementById('gaugeValue').style.background = `linear-gradient(135deg, ${color}, ${CHART_COLORS.secondary})`;
    document.getElementById('gaugeValue').style.webkitBackgroundClip = 'text';
    document.getElementById('gaugeValue').style.webkitTextFillColor = 'transparent';
}

// ─── Bar Chart (Parameter vs Normal Range) ───
let barChartInstance = null;

function createBarChart(parameters) {
    const ctx = document.getElementById('barChart');
    if (!ctx) return;

    if (barChartInstance) barChartInstance.destroy();

    const relevant = parameters.filter(p => p.status !== 'Normal').slice(0, 10);
    if (relevant.length === 0) {
        relevant.push(...parameters.slice(0, 8));
    }

    const labels = relevant.map(p => p.name.length > 18 ? p.name.substring(0, 18) + '…' : p.name);
    const actualValues = relevant.map(p => p.value);
    const normalMaxValues = relevant.map(p => p.normal_max);
    const barColors = relevant.map(p => p.color);

    barChartInstance = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [
                {
                    label: 'Your Value',
                    data: actualValues,
                    backgroundColor: barColors.map(c => c + '66'),
                    borderColor: barColors,
                    borderWidth: 1.5,
                    borderRadius: 5,
                    borderSkipped: false,
                },
                {
                    label: 'Normal Max',
                    data: normalMaxValues,
                    backgroundColor: 'rgba(22, 163, 74, 0.08)',
                    borderColor: 'rgba(22, 163, 74, 0.35)',
                    borderWidth: 1,
                    borderRadius: 5,
                    borderSkipped: false,
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: 'top', align: 'end' },
                tooltip: {
                    backgroundColor: '#ffffff',
                    titleColor: '#1a2e1f',
                    bodyColor: '#4b6150',
                    borderColor: '#dde8df',
                    borderWidth: 1,
                    titleFont: { weight: '600' },
                    padding: 12,
                    cornerRadius: 8,
                }
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: { maxRotation: 45, font: { size: 10 }, color: '#4b6150' }
                },
                y: {
                    grid: { color: CHART_COLORS.grid },
                    beginAtZero: true,
                    ticks: { color: '#4b6150' }
                }
            }
        }
    });
}

// ─── Doughnut Chart (Status Distribution) ───
let doughnutChartInstance = null;

function createDoughnutChart(summary) {
    const ctx = document.getElementById('doughnutChart');
    if (!ctx) return;

    if (doughnutChartInstance) doughnutChartInstance.destroy();

    doughnutChartInstance = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: ['Normal', 'Borderline', 'Abnormal'],
            datasets: [{
                data: [summary.normal_count, summary.borderline_count, summary.abnormal_count],
                backgroundColor: [
                    'rgba(22, 163, 74, 0.7)',
                    'rgba(217, 119, 6, 0.7)',
                    'rgba(220, 38, 38, 0.7)',
                ],
                borderColor: [CHART_COLORS.success, CHART_COLORS.warning, CHART_COLORS.danger],
                borderWidth: 2,
                hoverOffset: 8,
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: '65%',
            plugins: {
                legend: {
                    position: 'bottom',
                    labels: { padding: 16, font: { size: 12 }, color: '#4b6150' }
                },
                tooltip: {
                    backgroundColor: '#ffffff',
                    titleColor: '#1a2e1f',
                    bodyColor: '#4b6150',
                    borderColor: '#dde8df',
                    borderWidth: 1,
                    padding: 12,
                    cornerRadius: 8,
                }
            },
            animation: { animateScale: true, duration: 800 }
        }
    });
}

// ─── Line Chart (Trends Over Time) ───
let trendChartInstance = null;

function createTrendChart(trendData, paramName) {
    const ctx = document.getElementById('trendChart');
    if (!ctx) return;

    if (trendChartInstance) trendChartInstance.destroy();

    if (!trendData || trendData.length === 0) return;

    const labels = trendData.map(t => t.date);
    const values = trendData.map(t => t.value);
    const normalMin = trendData[0].normal_min;
    const normalMax = trendData[0].normal_max;

    trendChartInstance = new Chart(ctx, {
        type: 'line',
        data: {
            labels: labels,
            datasets: [
                {
                    label: paramName || 'Value',
                    data: values,
                    borderColor: CHART_COLORS.primary,
                    backgroundColor: 'rgba(22, 163, 74, 0.06)',
                    borderWidth: 2.5,
                    pointBackgroundColor: values.map(v =>
                        v >= normalMin && v <= normalMax ? CHART_COLORS.success :
                        CHART_COLORS.danger
                    ),
                    pointBorderColor: '#ffffff',
                    pointBorderWidth: 2,
                    pointRadius: 5,
                    pointHoverRadius: 7,
                    fill: true,
                    tension: 0.35,
                },
                {
                    label: 'Normal Max',
                    data: Array(labels.length).fill(normalMax),
                    borderColor: 'rgba(22, 163, 74, 0.35)',
                    borderWidth: 1.5,
                    borderDash: [6, 4],
                    pointRadius: 0,
                    fill: false,
                },
                {
                    label: 'Normal Min',
                    data: Array(labels.length).fill(normalMin),
                    borderColor: 'rgba(22, 163, 74, 0.35)',
                    borderWidth: 1.5,
                    borderDash: [6, 4],
                    pointRadius: 0,
                    fill: false,
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: 'top', align: 'end' },
                tooltip: {
                    backgroundColor: '#ffffff',
                    titleColor: '#1a2e1f',
                    bodyColor: '#4b6150',
                    borderColor: '#dde8df',
                    borderWidth: 1,
                    padding: 12,
                    cornerRadius: 8,
                }
            },
            scales: {
                x: {
                    grid: { color: CHART_COLORS.grid },
                    ticks: { color: '#4b6150' }
                },
                y: {
                    grid: { color: CHART_COLORS.grid },
                    ticks: { color: '#4b6150' }
                }
            },
            animation: { duration: 1000, easing: 'easeOutQuart' }
        }
    });
}
