document.getElementById('predictBtn').addEventListener('click', async () => {
    const ticker = document.getElementById('tickerInput').value.trim().toUpperCase();
    if (!ticker) return;

    // UI States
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
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ ticker: ticker }),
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

let chartInstance = null;

function displayResults(data) {
    const resultArea = document.getElementById('resultArea');
    const currentPrice = document.getElementById('currentPrice');

    resultArea.classList.remove('hidden');

    const currencySymbol = data.currency === 'INR' ? '₹' : '$';
    currentPrice.textContent = `${currencySymbol}${data.current_price.toFixed(2)}`;

    // Prepare chart data
    const histDates = data.historical.map(d => d.date);
    const histPrices = data.historical.map(d => d.price);
    const predDates = data.predicted.map(d => d.date);
    const predPrices = data.predicted.map(d => d.price);

    const ctx = document.getElementById('stockChart').getContext('2d');

    if (chartInstance) {
        chartInstance.destroy();
    }

    chartInstance = new Chart(ctx, {
        type: 'line',
        data: {
            labels: [...histDates, ...predDates],
            datasets: [
                {
                    label: 'Historical Price',
                    data: [...histPrices, ...new Array(predPrices.length).fill(null)],
                    borderColor: '#3b82f6',
                    backgroundColor: 'rgba(59, 130, 246, 0.1)',
                    borderWidth: 2,
                    tension: 0.4,
                    pointRadius: 0
                },
                {
                    label: 'Predicted Price',
                    data: [...new Array(histPrices.length).fill(null).map((_, i) => i === histPrices.length - 1 ? histPrices[i] : null), ...predPrices],
                    borderColor: '#10b981',
                    borderDash: [5, 5],
                    borderWidth: 2,
                    tension: 0.4,
                    pointRadius: 0
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: {
                mode: 'index',
                intersect: false,
            },
            plugins: {
                legend: {
                    labels: { color: '#94a3b8' }
                },
                tooltip: {
                    mode: 'index',
                    intersect: false
                }
            },
            scales: {
                x: {
                    grid: { color: '#334155' },
                    ticks: { color: '#94a3b8' }
                },
                y: {
                    grid: { color: '#334155' },
                    ticks: { color: '#94a3b8' }
                }
            }
        }
    });

    renderMetrics('fundamentalGrid', data.fundamental);
    renderMetrics('technicalGrid', data.technical);
    renderMetrics('quantitativeGrid', data.quantitative);
}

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

function openTab(tabName) {
    // Hide all tab content
    const contents = document.getElementsByClassName('tab-content');
    for (let content of contents) {
        content.classList.remove('active');
    }

    // Deactivate all buttons
    const buttons = document.getElementsByClassName('tab-btn');
    for (let btn of buttons) {
        btn.classList.remove('active');
    }

    // Show specific tab content and activate button
    document.getElementById(tabName).classList.add('active');
    event.currentTarget.classList.add('active');
}

function showError(msg) {
    const errorArea = document.getElementById('errorArea');
    errorArea.textContent = msg;
    errorArea.classList.remove('hidden');
}
