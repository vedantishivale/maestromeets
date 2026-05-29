/* ═══════════════════════════════════════
   MedInsight AI — Main Application Logic
   ═══════════════════════════════════════ */

function resolveApiBase() {
    const meta = document.querySelector('meta[name="medinsight-api-base"]');
    if (meta && meta.content && meta.content.trim()) {
        return meta.content.trim().replace(/\/$/, '');
    }
    if (typeof window.MEDINSIGHT_API_BASE === 'string' && window.MEDINSIGHT_API_BASE.trim()) {
        return window.MEDINSIGHT_API_BASE.trim().replace(/\/$/, '');
    }
    const { protocol, hostname, port, origin } = window.location;
    if (!origin || origin === 'null' || protocol === 'file:') {
        return 'http://127.0.0.1:8000';
    }
    // Live Server / Vite dev: HTML often on another port while API runs on 8000
    if (port && ['5500', '5501', '5173', '5174'].includes(port)) {
        return `${protocol}//${hostname}:8000`;
    }
    return origin;
}

const API_BASE = resolveApiBase();
let currentReport = null;

async function ensurePaymentForDownload(product) {
    if (!currentReport?.id) {
        showToast('No report available for payment.', 'error');
        return false;
    }
    if (typeof window.Razorpay !== 'function') {
        showToast('Payment SDK not loaded. Refresh and try again.', 'error');
        return false;
    }

    try {
        const orderRes = await fetch(`${API_BASE}/api/payments/create-order`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                report_id: currentReport.id,
                product,
            }),
        });
        if (!orderRes.ok) {
            const err = await orderRes.json().catch(() => ({}));
            throw new Error(err?.detail || 'Could not create payment order');
        }
        const order = await orderRes.json();

        const verified = await new Promise((resolve, reject) => {
            const rz = new window.Razorpay({
                key: order.key_id,
                amount: order.amount,
                currency: order.currency || 'INR',
                name: 'MedInsight AI',
                description: order.description || 'PDF download',
                order_id: order.order_id,
                prefill: {},
                theme: { color: '#16a34a' },
                handler: async function (response) {
                    try {
                        const verifyRes = await fetch(`${API_BASE}/api/payments/verify`, {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify(response),
                        });
                        if (!verifyRes.ok) {
                            const err = await verifyRes.json().catch(() => ({}));
                            throw new Error(err?.detail || 'Payment verification failed');
                        }
                        resolve(true);
                    } catch (e) {
                        reject(e);
                    }
                },
                modal: {
                    ondismiss: function () {
                        resolve(false);
                    },
                },
            });
            rz.open();
        });

        if (!verified) {
            showToast('Payment cancelled.', 'info');
            return false;
        }
        return true;
    } catch (err) {
        showToast(err.message || 'Payment failed', 'error');
        return false;
    }
}

// ─── NAVIGATION ───
document.querySelectorAll('.nav-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        const section = btn.dataset.section;
        showSection(section);
    });
});

function showSection(name) {
    document.querySelectorAll('.section').forEach(s => s.classList.remove('active'));
    document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));

    const sec = document.getElementById('section' + name.charAt(0).toUpperCase() + name.slice(1));
    const btn = document.querySelector(`[data-section="${name}"]`);
    if (sec) sec.classList.add('active');
    if (btn) btn.classList.add('active');

    if (name === 'history') loadHistory();
}

// ─── FILE UPLOAD ───
const uploadZone = document.getElementById('uploadZone');
const fileInput = document.getElementById('fileInput');
const browseBtn = document.getElementById('browseBtn');

browseBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    fileInput.click();
});

uploadZone.addEventListener('click', () => fileInput.click());

uploadZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    uploadZone.classList.add('drag-over');
});

uploadZone.addEventListener('dragleave', () => {
    uploadZone.classList.remove('drag-over');
});

uploadZone.addEventListener('drop', (e) => {
    e.preventDefault();
    uploadZone.classList.remove('drag-over');
    const files = e.dataTransfer.files;
    if (files.length > 0) uploadFile(files[0]);
});

fileInput.addEventListener('change', () => {
    if (fileInput.files.length > 0) uploadFile(fileInput.files[0]);
});

// ─── TEXT ANALYSIS ───
document.getElementById('analyzeTextBtn').addEventListener('click', () => {
    const text = document.getElementById('textInput').value.trim();
    if (!text) {
        showToast('Please enter report text', 'error');
        return;
    }
    analyzeText(text);
});

// ─── DEMO ───
document.getElementById('demoBtn').addEventListener('click', loadDemo);

document.getElementById('downloadPdfBtn').addEventListener('click', async () => {
    if (!currentReport?.id) {
        showToast('No report available to download.', 'error');
        return;
    }

    try {
        const paid = await ensurePaymentForDownload('simplified');
        if (!paid) return;
        const id = currentReport.id;

        let res = null;
        let lastErrMsg = null;
        let lastTriedUrl = null;

        // Try multiple endpoints for backward compatibility with older backend versions.
        const endpoints = [
            () => {
                const url = `${API_BASE}/api/simplified-report-pdf`;
                lastTriedUrl = url;
                return fetch(url, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(currentReport),
                });
            },
            () => {
                const url = `${API_BASE}/api/report/${id}/download`;
                lastTriedUrl = url;
                return fetch(url);
            },
            () => {
                const url = `${API_BASE}/api/report-download/${id}`;
                lastTriedUrl = url;
                return fetch(url);
            },
            () => {
                const url = `${API_BASE}/api/report-download`;
                lastTriedUrl = url;
                return fetch(url, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(currentReport),
                });
            },
        ];

        for (const makeReq of endpoints) {
            res = await makeReq();
            if (res.ok) break;

            // Capture error detail if it's a FastAPI JSON error.
            try {
                const err = await res.json();
                lastErrMsg = err?.detail || lastErrMsg;
            } catch {
                lastErrMsg = lastErrMsg;
            }
        }

        if (!res || !res.ok) {
            const hint = lastTriedUrl ? ` (last: ${lastTriedUrl})` : '';
            throw new Error((lastErrMsg || 'Failed to download PDF') + hint);
        }

        const blob = await res.blob();
        const objectUrl = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = objectUrl;
        // Use the filename suggested by the backend, if present.
        let downloadName = `report_${currentReport.id}.pdf`;
        const contentDisposition = res.headers.get('content-disposition');
        if (contentDisposition) {
            const match = contentDisposition.match(/filename="?([^"]+)"?/i);
            if (match && match[1]) downloadName = match[1];
        }
        link.download = downloadName;
        document.body.appendChild(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(objectUrl);

        showToast('PDF downloaded successfully.', 'success');
    } catch (err) {
        showToast(err.message, 'error');
    }
});

document.getElementById('downloadClinicianPdfBtn').addEventListener('click', async () => {
    if (!currentReport?.id) {
        showToast('No report available to download.', 'error');
        return;
    }

    try {
        const paid = await ensurePaymentForDownload('clinician');
        if (!paid) return;
        const id = currentReport.id;
        let res = null;
        let lastErrMsg = null;
        let lastTriedUrl = null;

        const endpoints = [
            () => {
                const url = `${API_BASE}/api/clinician-report-pdf`;
                lastTriedUrl = url;
                return fetch(url, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(currentReport),
                });
            },
            () => {
                const url = `${API_BASE}/api/report/${id}/download-clinician`;
                lastTriedUrl = url;
                return fetch(url);
            },
        ];

        for (const makeReq of endpoints) {
            res = await makeReq();
            if (res.ok) break;

            try {
                const err = await res.json();
                lastErrMsg = err?.detail || lastErrMsg;
            } catch {
                lastErrMsg = lastErrMsg;
            }
        }

        if (!res || !res.ok) {
            const hint = lastTriedUrl ? ` (last: ${lastTriedUrl})` : '';
            throw new Error((lastErrMsg || 'Failed to download clinician PDF') + hint);
        }

        const blob = await res.blob();
        const objectUrl = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = objectUrl;

        let downloadName = `clinician_${currentReport.id}.pdf`;
        const contentDisposition = res.headers.get('content-disposition');
        if (contentDisposition) {
            const match = contentDisposition.match(/filename="?([^"]+)"?/i);
            if (match && match[1]) downloadName = match[1];
        }
        link.download = downloadName;
        document.body.appendChild(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(objectUrl);

        showToast('Clinician PDF downloaded successfully.', 'success');
    } catch (err) {
        showToast(err.message, 'error');
    }
});

document.getElementById('downloadProPdfBtn').addEventListener('click', async () => {
    if (!currentReport?.id) {
        showToast('No report available to download.', 'error');
        return;
    }

    try {
        const paid = await ensurePaymentForDownload('pro');
        if (!paid) return;

        const id = currentReport.id;
        let res = null;
        let lastErrMsg = null;
        let lastTriedUrl = null;

        const endpoints = [
            () => {
                const url = `${API_BASE}/api/pro-report-pdf`;
                lastTriedUrl = url;
                return fetch(url, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(currentReport),
                });
            },
            () => {
                const url = `${API_BASE}/api/report/${id}/download-pro`;
                lastTriedUrl = url;
                return fetch(url);
            },
        ];

        for (const makeReq of endpoints) {
            res = await makeReq();
            if (res.ok) break;
            try {
                const err = await res.json();
                lastErrMsg = err?.detail || lastErrMsg;
            } catch {
                lastErrMsg = lastErrMsg;
            }
        }

        if (!res || !res.ok) {
            const hint = lastTriedUrl ? ` (last: ${lastTriedUrl})` : '';
            throw new Error((lastErrMsg || 'Failed to download pro detailed PDF') + hint);
        }

        const blob = await res.blob();
        const objectUrl = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = objectUrl;

        let downloadName = `pro_detailed_${currentReport.id}.pdf`;
        const contentDisposition = res.headers.get('content-disposition');
        if (contentDisposition) {
            const match = contentDisposition.match(/filename="?([^"]+)"?/i);
            if (match && match[1]) downloadName = match[1];
        }
        link.download = downloadName;
        document.body.appendChild(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(objectUrl);

        showToast('Pro detailed PDF downloaded successfully.', 'success');
    } catch (err) {
        showToast(err.message, 'error');
    }
});

// ─── API CALLS ───
async function uploadFile(file) {
    showProgress('Extracting text from report...');

    const patientId = localStorage.getItem('medinsight_patient_id') || '';
    const formData = new FormData();
    formData.append('file', file);
    formData.append('patient_id', patientId);

    try {
        animateProgress(30);
        updateProgressText('Analyzing medical parameters...');

        const res = await fetch(`${API_BASE}/api/upload`, {
            method: 'POST',
            body: formData,
        });

        animateProgress(70);
        updateProgressText('Generating explanations...');

        if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || 'Upload failed');
        }

        const data = await res.json();
        animateProgress(100);
        updateProgressText('Dashboard ready!');

        setTimeout(() => {
            hideProgress();
            currentReport = data;
            renderDashboard(data);
            showSection('dashboard');
            showToast('Report analyzed successfully!', 'success');
        }, 500);

    } catch (err) {
        hideProgress();
        showToast(err.message, 'error');
    }
}

async function analyzeText(text) {
    showProgress('Analyzing text...');

    const patientId = localStorage.getItem('medinsight_patient_id') || '';

    try {
        animateProgress(40);

        const res = await fetch(`${API_BASE}/api/analyze-text`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text, patient_id: patientId }),
        });

        animateProgress(80);

        if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || 'Analysis failed');
        }

        const data = await res.json();
        animateProgress(100);

        setTimeout(() => {
            hideProgress();
            currentReport = data;
            renderDashboard(data);
            showSection('dashboard');
            showToast('Text analyzed successfully!', 'success');
        }, 500);

    } catch (err) {
        hideProgress();
        showToast(err.message, 'error');
    }
}

async function loadDemo() {
    showProgress('Loading demo data...');

    const patientId = localStorage.getItem('medinsight_patient_id') || '';

    try {
        animateProgress(50);
        const res = await fetch(`${API_BASE}/api/demo?patient_id=${encodeURIComponent(patientId)}`);

        if (!res.ok) throw new Error('Failed to load demo');

        const data = await res.json();
        animateProgress(100);

        setTimeout(() => {
            hideProgress();
            currentReport = data;
            renderDashboard(data);
            showSection('dashboard');
            showToast('Demo report loaded!', 'info');
        }, 500);

    } catch (err) {
        hideProgress();
        showToast(err.message, 'error');
    }
}

async function loadHistory() {
    const patientId = localStorage.getItem('medinsight_patient_id') || '';
    try {
        const res = await fetch(`${API_BASE}/api/history?patient_id=${encodeURIComponent(patientId)}`);
        const data = await res.json();
        renderHistory(data);
    } catch (err) {
        showToast('Failed to load history', 'error');
    }
}

async function loadReport(reportId) {
    try {
        const res = await fetch(`${API_BASE}/api/report/${reportId}`);
        if (!res.ok) throw new Error('Report not found');
        const data = await res.json();
        currentReport = data;
        renderDashboard(data);
        showSection('dashboard');
    } catch (err) {
        showToast(err.message, 'error');
    }
}

async function loadTrend(paramKey) {
    const patientId = localStorage.getItem('medinsight_patient_id') || '';
    try {
        const res = await fetch(`${API_BASE}/api/trends/${paramKey}?patient_id=${encodeURIComponent(patientId)}`);
        const data = await res.json();
        if (data.trends && data.trends.length > 0) {
            const param = currentReport?.parameters?.find(p => p.key === paramKey);
            createTrendChart(data.trends, param?.name || paramKey);
        }
    } catch (err) {
        console.error('Failed to load trends:', err);
    }
}

// ─── PROGRESS UI ───
function showProgress(text) {
    document.getElementById('uploadZone').style.display = 'none';
    document.getElementById('uploadProgress').style.display = 'block';
    document.getElementById('progressText').textContent = text;
    document.getElementById('progressFill').style.width = '10%';
}

function hideProgress() {
    document.getElementById('uploadZone').style.display = 'block';
    document.getElementById('uploadProgress').style.display = 'none';
}

function updateProgressText(text) {
    document.getElementById('progressText').textContent = text;
}

function animateProgress(percent) {
    document.getElementById('progressFill').style.width = percent + '%';
}

// ─── RENDER DASHBOARD ───
function renderDashboard(data) {
    const { parameters, risk_summary, filename } = data;

    // Report name
    document.getElementById('reportName').textContent = `Report: ${filename || 'Unknown'}`;

    // Health Score Gauge
    createGaugeChart(
        risk_summary.health_score,
        risk_summary.score_label,
        risk_summary.score_color
    );

    // Summary stats
    document.getElementById('statTotalVal').textContent = risk_summary.total_parameters;
    document.getElementById('statNormalVal').textContent = risk_summary.normal_count;
    document.getElementById('statBorderlineVal').textContent = risk_summary.borderline_count;
    document.getElementById('statAbnormalVal').textContent = risk_summary.abnormal_count;

    // Animate stat numbers
    animateCounters();

    // Risk cards
    renderRisks(risk_summary.risks);

    // Parameter cards
    renderParams(parameters);

    // Charts
    createBarChart(parameters);
    createDoughnutChart(risk_summary);

    // Trend select
    populateTrendSelect(parameters);

    // Body map (image/SVG based markers)
    const organFlags = risk_summary.organ_flags || [];
    const bodyMapContainer = document.getElementById('bodyMapContainer');
    if (bodyMapContainer && window.renderBodyMap) {
        window.renderBodyMap(bodyMapContainer, organFlags);
    }
}

function animateCounters() {
    document.querySelectorAll('.stat-value').forEach(el => {
        const target = parseInt(el.textContent);
        let current = 0;
        const step = Math.max(1, Math.ceil(target / 20));
        const interval = setInterval(() => {
            current += step;
            if (current >= target) {
                current = target;
                clearInterval(interval);
            }
            el.textContent = current;
        }, 40);
    });
}

// ─── RENDER RISKS ───
function renderRisks(risks) {
    const container = document.getElementById('riskList');

    if (!risks || risks.length === 0) {
        container.innerHTML = `
            <div style="text-align:center;padding:24px;color:var(--success);">
                <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="margin-bottom:8px;">
                    <path d="M22 11.08V12a10 10 0 11-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>
                </svg>
                <p style="font-weight:600;">No significant health risks detected!</p>
                <p style="font-size:0.8rem;color:var(--text-muted);margin-top:4px;">All your parameters appear to be within acceptable ranges.</p>
            </div>`;
        return;
    }

    container.innerHTML = risks.map(risk => `
        <div class="risk-card severity-${risk.severity}">
            <div class="risk-icon">${risk.icon}</div>
            <div class="risk-content">
                <div class="risk-name">
                    ${risk.name}
                    <span class="risk-badge ${risk.severity}">${risk.severity}</span>
                </div>
                <p class="risk-advice">${risk.advice}</p>
                <div class="risk-params">
                    ${risk.matched_params.map(p => `<span class="risk-param-tag">${p}</span>`).join('')}
                </div>
            </div>
        </div>
    `).join('');
}

// ─── RENDER PARAMETERS ───
function renderParams(parameters) {
    const container = document.getElementById('paramsGrid');
    const filterContainer = document.getElementById('categoryFilter');

    // Category filter buttons
    const categories = [...new Set(parameters.map(p => p.category))];
    filterContainer.innerHTML = `
        <button class="filter-btn active" data-cat="all">All</button>
        ${categories.map(c => `<button class="filter-btn" data-cat="${c}">${c}</button>`).join('')}
    `;

    filterContainer.querySelectorAll('.filter-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            filterContainer.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const cat = btn.dataset.cat;
            renderParamCards(parameters, cat === 'all' ? null : cat);
        });
    });

    renderParamCards(parameters, null);
}

function renderParamCards(parameters, filterCategory) {
    const container = document.getElementById('paramsGrid');
    const filtered = filterCategory ? parameters.filter(p => p.category === filterCategory) : parameters;

    container.innerHTML = filtered.map(p => {
        const statusClass = p.status === 'Normal' ? 'normal' :
            p.status.includes('Borderline') ? 'borderline' : 'abnormal';

        const cardStatusClass = p.status === 'Normal' ? 'status-normal' :
            p.status.includes('Borderline') ? 'status-borderline' : 'status-abnormal';

        // Calculate bar position (percentage)
        const range = p.normal_max - p.normal_min;
        const extendedMin = p.normal_min - range * 0.5;
        const extendedMax = p.normal_max + range * 0.5;
        const totalRange = extendedMax - extendedMin;

        const normalStart = ((p.normal_min - extendedMin) / totalRange * 100);
        const normalWidth = (range / totalRange * 100);
        let markerPos = ((p.value - extendedMin) / totalRange * 100);
        markerPos = Math.max(2, Math.min(98, markerPos));

        return `
        <div class="param-card ${cardStatusClass}">
            <div class="param-header">
                <div>
                    <div class="param-name">${p.name}</div>
                    <div class="param-category">${p.category}</div>
                </div>
                <span class="param-status ${statusClass}">${p.status}</span>
            </div>
            <div class="param-value-row">
                <span class="param-value" style="color:${p.color}">${p.value}</span>
                <span class="param-unit">${p.unit}</span>
            </div>
            <div class="param-range">Normal Range: ${p.normal_min} - ${p.normal_max} ${p.unit}</div>
            <div class="param-bar-track">
                <div class="param-bar-normal" style="left:${normalStart}%;width:${normalWidth}%"></div>
                <div class="param-bar-marker" style="left:${markerPos}%;background:${p.color}"></div>
            </div>
            <div class="param-explanation">${p.explanation || ''}</div>
        </div>`;
    }).join('');
}

// ─── TREND SELECT ───
function populateTrendSelect(parameters) {
    const select = document.getElementById('trendSelect');
    select.innerHTML = '<option value="">Select a parameter to view trends</option>';

    parameters.forEach(p => {
        const opt = document.createElement('option');
        opt.value = p.key;
        opt.textContent = `${p.name} (${p.value} ${p.unit})`;
        select.appendChild(opt);
    });

    select.addEventListener('change', () => {
        if (select.value) loadTrend(select.value);
    });
}

// ─── RENDER HISTORY ───
function renderHistory(reports) {
    const container = document.getElementById('historyList');

    if (!reports || reports.length === 0) {
        container.innerHTML = '<p class="empty-state">No reports saved yet. Upload a medical report to get started.</p>';
        return;
    }

    container.innerHTML = reports.map(r => {
        const date = r.timestamp ? new Date(r.timestamp).toLocaleDateString('en-IN', {
            day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'
        }) : 'Unknown date';

        const scoreColor = r.health_score >= 85 ? 'var(--success)' :
            r.health_score >= 70 ? '#64DD17' :
            r.health_score >= 55 ? 'var(--warning)' :
            r.health_score >= 40 ? '#FF9100' : 'var(--danger)';

        return `
        <div class="history-card" onclick="loadReport('${r.id}')">
            <div class="history-card-header">
                <span class="history-filename">${r.filename || 'Unknown'}</span>
                <span class="history-date">${date}</span>
            </div>
            <div class="history-stats">
                <div>
                    <span class="history-score" style="color:${scoreColor}">${r.health_score}</span>
                    <span class="history-score-label"> / 100</span>
                </div>
                <div>
                    <span class="history-params">${r.total_parameters} parameters • ${r.score_label}</span>
                </div>
            </div>
            <div class="history-actions">
                <button class="btn btn-sm btn-outline" onclick="event.stopPropagation(); loadReport('${r.id}')">View Report</button>
                <button class="btn btn-sm btn-outline" onclick="event.stopPropagation(); createShareLink('${r.id}')">Share</button>
            </div>
        </div>`;
    }).join('');
}

async function createShareLink(reportId) {
    try {
        const protect = window.confirm('Protect this share link with a password?');
        let password = '';
        if (protect) {
            password = window.prompt('Set share password (min 4 chars):', '') || '';
            if (password.length < 4) {
                showToast('Password must be at least 4 characters.', 'error');
                return;
            }
        }

        const res = await fetch(`${API_BASE}/api/share/create`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                report_id: reportId,
                password,
                expires_hours: 24 * 7,
            }),
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err?.detail || 'Failed to create share link');
        }
        const data = await res.json();
        const absoluteUrl = `${window.location.origin}${data.share_url}`;

        try {
            await navigator.clipboard.writeText(absoluteUrl);
            showToast('Share link copied to clipboard.', 'success');
        } catch {
            showToast(`Share link: ${absoluteUrl}`, 'info');
        }
    } catch (err) {
        showToast(err.message || 'Could not create share link', 'error');
    }
}

// ─── TOAST ───
function showToast(message, type = 'info') {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);

    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateY(10px)';
        setTimeout(() => toast.remove(), 300);
    }, 3500);
}

// ─── INIT ───
document.addEventListener('DOMContentLoaded', () => {
    // Auth guard: if not logged in, redirect to login page
    const patientId = localStorage.getItem('medinsight_patient_id');
    if (!patientId) {
        window.location.href = '/';
        return;
    }

    showSection('upload');
    checkUserAuth();

    // Initialize body map early so it is visible before report upload.
    const bodyMapContainer = document.getElementById('bodyMapContainer');
    if (bodyMapContainer && window.renderBodyMap) {
        window.renderBodyMap(bodyMapContainer, []);
    }
});

function checkUserAuth() {
    const userName = localStorage.getItem('medinsight_user');
    const patientId = localStorage.getItem('medinsight_patient_id');
    const loginLink = document.getElementById('loginBtnLink');
    const userProfile = document.getElementById('userProfile');
    const userGreeting = document.getElementById('userGreeting');
    
    // Update Chatbot initial message based on auth
    const botInitialMsg = document.querySelector('.chat-messages .message.bot');

    if (userName && patientId) {
        if (loginLink) loginLink.style.display = 'none';
        if (userProfile) userProfile.style.display = 'flex';
        if (userGreeting) userGreeting.textContent = `${userName} (${patientId})`;
        
        if (botInitialMsg) {
            botInitialMsg.innerHTML = `Hello ${userName}! I'm your AI health assistant. Upload a medical report and then ask me any questions you have about it!`;
        }
    } else {
        // Not logged in — redirect
        window.location.href = '/';
    }
}

const logoutBtn = document.getElementById('logoutBtn');
if (logoutBtn) {
    logoutBtn.addEventListener('click', () => {
        localStorage.removeItem('medinsight_user');
        localStorage.removeItem('medinsight_patient_id');
        localStorage.removeItem('medinsight_email');
        localStorage.removeItem('medinsight_age');
        currentReport = null;
        showToast('Successfully logged out', 'info');
        setTimeout(() => {
            window.location.href = '/';
        }, 600);
    });
}

// ─── CHATBOT WIDGET ───
const chatToggleBtn = document.getElementById('chatToggleBtn');
const chatWindow = document.getElementById('chatWindow');
const closeChatBtn = document.getElementById('closeChatBtn');
const chatInput = document.getElementById('chatInput');
const sendChatBtn = document.getElementById('sendChatBtn');
const chatMessages = document.getElementById('chatMessages');

chatToggleBtn.addEventListener('click', () => {
    chatWindow.style.display = chatWindow.style.display === 'none' ? 'flex' : 'none';
});

closeChatBtn.addEventListener('click', () => {
    chatWindow.style.display = 'none';
});

async function sendChatMessage() {
    const text = chatInput.value.trim();
    if (!text) return;

    // Add user message
    addChatMessage(text, 'user');
    chatInput.value = '';

    // Add loading
    const loadingId = 'loading-' + Date.now();
    addChatMessage('<div class="progress-spinner" style="width:16px;height:16px;margin:0;border-width:2px;"></div>', 'bot', loadingId);

    try {
        const res = await fetch(`${API_BASE}/api/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ 
                message: text,
                report_id: currentReport?.id || null 
            }),
        });

        if (!res.ok) throw new Error('API failed');

        const data = await res.json();
        document.getElementById(loadingId).remove();
        addChatMessage(data.response, 'bot');
    } catch (err) {
        document.getElementById(loadingId).remove();
        addChatMessage('Sorry, I encountered an error connecting to the server.', 'bot');
    }
}

function addChatMessage(html, sender, id = null) {
    const div = document.createElement('div');
    div.className = `message ${sender}`;
    if (id) div.id = id;
    div.innerHTML = html;
    chatMessages.appendChild(div);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

sendChatBtn.addEventListener('click', sendChatMessage);
chatInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') sendChatMessage();
});
