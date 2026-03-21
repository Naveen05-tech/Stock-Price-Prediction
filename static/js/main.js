document.getElementById('predictBtn').addEventListener('click', async () => {
    const ticker = document.getElementById('tickerInput').value.trim().toUpperCase();
    if (!ticker) return;

    const btnText = document.getElementById('btnText');
    const loader = document.getElementById('loader');
    const resultArea = document.getElementById('resultArea');
    const errorArea = document.getElementById('errorArea');

    btnText.style.display = 'none';
    loader.style.display = 'block';
    resultArea.classList.add('hidden');
    errorArea.classList.add('hidden');

    try {
        const response = await fetch('/predict', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ticker }),
        });

        const data = await response.json();

        if (response.ok) {
            displayResults(data);
        } else {
            showError(data.error || 'Something went wrong');
        }
    } catch (error) {
        showError('Network connection error. Ensure backend is running.');
    } finally {
        btnText.style.display = 'block';
        loader.style.display = 'none';
    }
});

function setTicker(ticker) {
    document.getElementById('tickerInput').value = ticker;
    document.getElementById('predictBtn').click();
}

// ── Global state ──────────────────────────────────────────────────────────────
let chartInstance = null;
window.allHistorical = [];
window.allPredicted  = [];

// ── Main display ──────────────────────────────────────────────────────────────
function displayResults(data) {
    document.getElementById('resultArea').classList.remove('hidden');

    const currencySymbol = data.currency === 'INR' ? '₹' : '$';
    document.getElementById('currentPrice').textContent =
        `${currencySymbol}${data.current_price.toFixed(2)}`;

    // Store full datasets globally for range filtering
    window.allHistorical = data.historical;
    window.allPredicted  = data.predicted;

    // Reset range buttons — default to 1Y view
    document.querySelectorAll('.range-btn').forEach(b => b.classList.remove('active'));
    const defaultBtn = document.querySelector('.range-btn[onclick*="1Y"]');
    if (defaultBtn) defaultBtn.classList.add('active');

    // Render with default 1Y range
    const cutoff = new Date();
    cutoff.setFullYear(cutoff.getFullYear() - 1);
    const filtered = window.allHistorical.filter(d => new Date(d.date) >= cutoff);
    renderChart(filtered, window.allPredicted);

    renderMetrics('fundamentalGrid',  data.fundamental);
    renderMetrics('technicalGrid',    data.technical);
    renderMetrics('quantitativeGrid', data.quantitative);
}

// ── Chart renderer (called by range buttons too) ──────────────────────────────
function renderChart(historical, predicted) {
    const histDates  = historical.map(d => d.date);
    const histPrices = historical.map(d => d.price);
    const predDates  = predicted.map(d => d.date);
    const predPrices = predicted.map(d => d.price);

    // Connect last historical point to first predicted point
    const bridgeNulls = new Array(histPrices.length).fill(null);
    bridgeNulls[bridgeNulls.length - 1] = histPrices[histPrices.length - 1];

    const ctx = document.getElementById('stockChart').getContext('2d');
    if (chartInstance) chartInstance.destroy();

    chartInstance = new Chart(ctx, {
        type: 'line',
        data: {
            labels: [...histDates, ...predDates],
            datasets: [
                {
                    label: 'Historical Price',
                    data: [...histPrices, ...new Array(predPrices.length).fill(null)],
                    borderColor: '#3b82f6',
                    backgroundColor: 'rgba(59, 130, 246, 0.08)',
                    borderWidth: 2,
                    tension: 0.4,
                    pointRadius: 0,
                    fill: true,
                },
                {
                    label: 'Predicted Price',
                    data: [...bridgeNulls, ...predPrices],
                    borderColor: '#10b981',
                    borderDash: [5, 5],
                    backgroundColor: 'rgba(16, 185, 129, 0.06)',
                    borderWidth: 2,
                    tension: 0.4,
                    pointRadius: 0,
                    fill: true,
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: {
                legend: {
                    labels: { color: '#94a3b8', font: { family: 'Outfit' } }
                },
                tooltip: {
                    mode: 'index',
                    intersect: false,
                    callbacks: {
                        label: ctx => {
                            const val = ctx.parsed.y;
                            return val !== null ? ` ₹${val.toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : null;
                        }
                    }
                }
            },
            scales: {
                x: {
                    grid: { color: '#1e293b' },
                    ticks: {
                        color: '#64748b',
                        maxTicksLimit: 8,
                        font: { family: 'Outfit', size: 11 }
                    }
                },
                y: {
                    grid: { color: '#1e293b' },
                    ticks: {
                        color: '#64748b',
                        font: { family: 'Outfit', size: 11 },
                        callback: val => '₹' + val.toLocaleString('en-IN')
                    }
                }
            }
        }
    });
}

// ── Range selector ────────────────────────────────────────────────────────────
function setRange(range, btn) {
    document.querySelectorAll('.range-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');

    if (!window.allHistorical.length) return;

    const now = new Date();
    let cutoff = null;

    if (range === '1M') {
        cutoff = new Date(now); cutoff.setMonth(now.getMonth() - 1);
    } else if (range === '6M') {
        cutoff = new Date(now); cutoff.setMonth(now.getMonth() - 6);
    } else if (range === '1Y') {
        cutoff = new Date(now); cutoff.setFullYear(now.getFullYear() - 1);
    } else if (range === '5Y') {
        cutoff = new Date(now); cutoff.setFullYear(now.getFullYear() - 5);
    } else {
        cutoff = null; // MAX
    }

    const filtered = cutoff
        ? window.allHistorical.filter(d => new Date(d.date) >= cutoff)
        : window.allHistorical;

    renderChart(filtered, window.allPredicted);
}

// ── Metrics grid ──────────────────────────────────────────────────────────────
function renderMetrics(elementId, metrics) {
    const container = document.getElementById(elementId);
    container.innerHTML = '';

    if (!metrics || Object.keys(metrics).length === 0) {
        container.innerHTML = '<p class="text-muted">No data available.</p>';
        return;
    }

    for (const [key, value] of Object.entries(metrics)) {
        if (value === null || value === undefined) continue;
        const card = document.createElement('div');
        card.className = 'metric-card';
        card.innerHTML = `
            <div class="metric-label">${key}</div>
            <div class="metric-value">${typeof value === 'number' ? value.toFixed(2) : value}</div>
        `;
        container.appendChild(card);
    }
}

// ── Tabs ──────────────────────────────────────────────────────────────────────
function openTab(tabName) {
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.getElementById(tabName).classList.add('active');
    event.currentTarget.classList.add('active');
}

// ── Error ─────────────────────────────────────────────────────────────────────
function showError(msg) {
    const errorArea = document.getElementById('errorArea');
    errorArea.textContent = msg;
    errorArea.classList.remove('hidden');
}