/**
 * Main application script for the Stock Screener Dashboard.
 * Refined for clarity, consistency, and robustness.
 */

(function () {
  'use strict';

  /**
   * Helper to select a single DOM element.
   * @param {string} selector
   * @returns {HTMLElement|null}
   */
  function $(selector) {
    return document.querySelector(selector);
  }

  /**
   * Helper to select all matching DOM elements.
   * @param {string} selector
   * @returns {NodeList}
   */
  function $$(selector) {
    return document.querySelectorAll(selector);
  }

  /**
   * Format a number as a percentage string.
   * @param {number|null} value
   * @returns {string}
   */
  function formatPercentage(value) {
    if (value == null || Number.isNaN(value)) {
      return "—";
    }
    return `${value.toFixed(2)}%`;
  }

  /**
   * Format a number as a USD currency string.
   * @param {number|null} value
   * @returns {string}
   */
  function formatUsd(value) {
    if (value == null || Number.isNaN(value)) {
      return "—";
    }
    return `$${Number(value).toFixed(2)}`;
  }

  /**
   * Get the CSS class name for a value (positive or negative).
   * @param {number} value
   * @returns {string}
   */
  function getPnlClass(value) {
    return value >= 0 ? "pos" : "neg";
  }

  /**
   * Fetch and parse JSON from a path.
   * @param {string} path
   * @returns {Promise<any>}
   */
  async function fetchJson(path) {
    const response = await fetch(path, { cache: "no-store" });
    if (!response.ok) {
      throw new Error(`Failed to fetch ${path}: ${response.status}`);
    }
    return response.json();
  }

  /**
   * Display error message in a container element.
   * @param {HTMLElement} container
   * @param {string} message
   */
  function showError(container, message) {
    if (container) {
      container.innerHTML = `<div class="card" style="color: #f85149;">${message}</div>`;
    }
    console.error(message);
  }

  /**
   * Initialize tab switching logic.
   */
  function initTabs() {
    const tabButtons = $$("nav button");
    const tabs = $$(".tab");

    tabButtons.forEach((btn) => {
      btn.addEventListener("click", function () {
        const targetTabId = btn.dataset.tab;
        const targetTab = $("#" + targetTabId);

        if (!targetTab) return;

        // Update button states
        tabButtons.forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");

        // Update tab visibility
        tabs.forEach((t) => t.classList.remove("active"));
        targetTab.classList.add("active");
      });
    });
  }

  /**
   * Load and render the simulation tab data.
   */
  async function loadSimulation() {
    const summaryCards = $("#summary-cards");
    const chartCanvas = $("#equityChart");
    const tbody = $("#positions-table tbody");

    try {
      const [summary, equity, open, trades] = await Promise.all([
        fetchJson("./data/simulation/summary.json"),
        fetchJson("./data/simulation/equity_curve.json"),
        fetchJson("./data/simulation/open_positions.json"),
        fetchJson("./data/simulation/trades.json"),
      ]);

      renderSimulationSummary(summary);
      renderEquityChart(equity);
      renderPositionsTable(open, trades);
    } catch (error) {
      console.error("Simulation load error:", error);
      if (summaryCards) {
        summaryCards.innerHTML = `<div class="card" style="color: #f85149;">Failed to load simulation data: ${error.message}</div>`;
      }
      if (chartCanvas) {
        chartCanvas.style.display = "none";
      }
      if (tbody) {
        tbody.innerHTML = `<tr><td colspan="9" style="color: #f85149;">Failed to load positions: ${error.message}</td></tr>`;
      }
    }
  }

  /**
   * Render the simulation summary cards.
   * @param {Object} summary
   */
  function renderSimulationSummary(summary) {
    const summaryCards = $("#summary-cards");
    if (!summaryCards) return;

    const cards = [
      ["Cumulative P&L", formatUsd(summary.total_pnl), summary.total_pnl],
      ["Return", formatPercentage(summary.total_return_pct), summary.total_return_pct],
      ["Invested Capital", formatUsd(summary.invested_capital), 0],
      ["Win Rate", formatPercentage(summary.win_rate), summary.win_rate],
      ["Trades / Open", `${summary.num_trades} / ${summary.num_open}`, 0],
      ["Max Drawdown", formatPercentage(summary.max_drawdown_pct), summary.max_drawdown_pct],
    ];

    summaryCards.innerHTML = cards.map(([label, val, signed]) => {
      const pnlClass = typeof signed === "number" && signed !== 0 ? getPnlClass(signed) : "";
      return `<div class="card">
                <div>${label}</div>
                <div class="big ${pnlClass}">${val}</div>
              </div>`;
    }).join("");
  }

  /**
   * Render the equity curve chart.
   * @param {Array} equity
   */
  function renderEquityChart(equity) {
    const chartCanvas = $("#equityChart");
    if (!chartCanvas) return;

    // Check if Chart is loaded
    if (typeof Chart === 'undefined') {
      console.warn("Chart.js not loaded.");
      return;
    }

    new Chart(chartCanvas, {
      type: "line",
      data: {
        labels: equity.map((p) => p.date),
        datasets: [{
          label: "Cumulative P&L ($)",
          data: equity.map((p) => p.pnl),
          borderColor: "#3fb950",
          backgroundColor: "rgba(63,185,80,.15)",
          fill: true,
          tension: 0.2
        }],
      },
      options: {
        scales: {
          x: { ticks: { color: "#8b949e" } },
          y: { ticks: { color: "#8b949e" } }
        },
        plugins: {
          legend: { labels: { color: "#e6e6e6" } }
        }
      },
    });
  }

  /**
   * Render the positions table.
   * @param {Array} open
   * @param {Array} trades
   */
  function renderPositionsTable(open, trades) {
    const tbody = $("#positions-table tbody");
    if (!tbody) return;

    const rows = [];

    // Process open positions
    open.forEach((p) => {
      rows.push({
        signalDate: p.signal_date,
        ticker: p.ticker,
        entryDate: p.entry_date,
        entryPrice: p.entry_price,
        stopLoss: p.stop_loss,
        target: p.target,
        status: "Open",
        current: p.mark_price,
        currentLabel: `${p.mark_date} close`,
        pnlPct: p.unrealized_pnl_pct,
        pnl: p.unrealized_pnl,
        badgeClass: "badge-open"
      });
    });

    // Process closed trades
    trades.forEach((t) => {
      const isTarget = t.exit_reason === "target";
      rows.push({
        signalDate: t.signal_date,
        ticker: t.ticker,
        entryDate: t.entry_date,
        entryPrice: t.entry_price,
        stopLoss: t.stop_loss,
        target: t.target,
        status: isTarget ? "Target Hit" : "Stop Hit",
        current: t.exit_price,
        currentLabel: `${t.exit_date} exit`,
        pnlPct: t.pnl_pct,
        pnl: t.pnl,
        badgeClass: isTarget ? "badge-target" : "badge-stop"
      });
    });

    // Sort by signal date (newest first), then ticker
    rows.sort((a, b) => {
      const dateCompare = (b.signalDate || "").localeCompare(a.signalDate || "");
      if (dateCompare !== 0) return dateCompare;
      return (a.ticker || "").localeCompare(b.ticker || "");
    });

    if (rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="9">No trades yet.</td></tr>`;
      return;
    }

    tbody.innerHTML = rows.map((r) => `
      <tr>
        <td>${r.signalDate ?? "—"}</td>
        <td><strong>${r.ticker}</strong></td>
        <td>${r.entryDate}</td>
        <td>${formatUsd(r.entryPrice)}</td>
        <td>${formatUsd(r.stopLoss)} / ${formatUsd(r.target)}</td>
        <td><span class="badge ${r.badgeClass}">${r.status}</span></td>
        <td>${formatUsd(r.current)}<br/><span class="sub">${r.currentLabel}</span></td>
        <td class="${getPnlClass(r.pnlPct)}"><strong>${formatPercentage(r.pnlPct)}</strong></td>
        <td class="${getPnlClass(r.pnl)}">${formatUsd(r.pnl)}</td>
      </tr>
    `).join("");
  }

  /**
   * Load and render the report tab initial data (index).
   */
  async function loadUniversePrices() {
    try {
      const res = await fetch("./data/daily_scans/latest_full_universe.csv", { cache: "no-store" });
      if (!res.ok) return;
      const rows = parseCsv(await res.text());
      rows.forEach((r) => {
        if (!r.ticker) return;
        const price = num(r.current_price);
        if (price == null) return;
        const existing = universeByTicker.get(r.ticker) || { ticker: r.ticker };
        existing.price = price;
        if (existing.sma50 == null) existing.sma50 = num(r.sma_50);
        if (existing.sma150 == null) existing.sma150 = num(r.sma_150);
        if (existing.sma200 == null) existing.sma200 = num(r.sma_200);
        universeByTicker.set(r.ticker, existing);
      });
    } catch (e) { /* prices are best-effort; cards still render levels */ }
  }

  async function loadReportIndex() {
    const dateSelect = $("#date-select");
    const marketLine = $("#market-line");

    try {
      await loadUniversePrices();
      const index = await fetchJson("./data/daily_scans/index.json");

      if (!dateSelect) return;

      dateSelect.innerHTML = index.dates.slice().reverse()
        .map((d) => `<option value="${d}">${d}</option>`).join("");

      dateSelect.addEventListener("change", function () {
        loadReport(dateSelect.value);
      });

      if (index.dates.length > 0) {
        loadReport(index.latest || index.dates[index.dates.length - 1]);
      }
    } catch (error) {
      console.error("Report index load error:", error);
      if (dateSelect) {
        dateSelect.innerHTML = `<option value="">No dates available</option>`;
      }
      if (marketLine) {
        marketLine.textContent = `Failed to load scan index: ${error.message}`;
        marketLine.style.color = "#f85149";
      }
    }
  }

  /**
   * Load and render a specific daily report.
   * @param {string} date
   */
  async function loadReport(date) {
    const buyCards = $("#buy-cards");
    const sellCards = $("#sell-cards");
    const marketLine = $("#market-line");

    try {
      const scan = await fetchJson(`./data/daily_scans/scan_${date}.json`);

      renderMarketSummary(scan);
      renderBuySignals(scan.buys || []);
      renderSellSignals(scan.sells || []);
    } catch (error) {
      console.error(`Error loading report for ${date}:`, error);
      if (buyCards) {
        buyCards.innerHTML = `<div class="card" style="color: #f85149;">Failed to load buy signals: ${error.message}</div>`;
      }
      if (sellCards) {
        sellCards.innerHTML = `<div class="card" style="color: #f85149;">Failed to load sell signals: ${error.message}</div>`;
      }
      if (marketLine) {
        marketLine.textContent = `Error loading data: ${error.message}`;
        marketLine.style.color = "#f85149";
      }
    }
  }

  /**
   * Render market summary line.
   * @param {Object} scan
   */
  function renderMarketSummary(scan) {
    const marketLine = $("#market-line");
    if (!marketLine) return;

    let text = `Buys: ${scan.counts?.buy ?? 0} · Sells: ${scan.counts?.sell ?? 0}`;
    if (scan.market && scan.market.spy_phase != null) {
      text += ` · SPY Phase ${scan.market.spy_phase}`;
    }
    marketLine.textContent = text;
  }

  /**
   * Render buy signal cards.
   * @param {Array} buys
   */
  function renderBuySignals(buys) {
    const buyCards = $("#buy-cards");
    if (!buyCards) return;

    if (!buys || buys.length === 0) {
      buyCards.innerHTML = `<div class="card">No buy signals.</div>`;
      return;
    }

    buyCards.innerHTML = buys.slice(0, 12).map((b) => {
      const rank = b.rank ?? "—";
      const ticker = b.ticker ?? "—";
      const score = b.score ?? "—";
      const phase = b.phase ?? "—";
      const entryQuality = b.entry_quality ?? "";
      const stopLoss = formatUsd(b.stop_loss);
      const target = formatUsd(b.target);
      const reasons = (b.reasons || []).slice(0, 3).map((r) => "• " + r).join("<br/>");
      const uni = universeByTicker.get(ticker) || {};
      const curPrice = uni.price != null ? formatUsd(uni.price) : "—";
      const fromEntry = (uni.price != null && b.stop_loss != null)
        ? ((uni.price / b.stop_loss - 1) * 100)
        : null;

      return `
      <div class="card">
        <div class="big">#${rank} ${ticker}</div>
        <div>Current Price: <strong>${curPrice}</strong>${fromEntry != null ? ` <span class="sub">(vs stop ${fromEntry >= 0 ? "+" : ""}${fromEntry.toFixed(1)}%)</span>` : ""}</div>
        <div>Score: ${score}</div>
        <div>Phase ${phase} · ${entryQuality}</div>
        <div>Stop ${stopLoss} → Target ${target}</div>
        <div>${reasons}</div>
        <button type="button" class="btn-go btn-chart" data-chart-ticker="${ticker}">📈 View Chart</button>
      </div>`;
    }).join("");
  }

  /**
   * Render sell signal cards.
   * @param {Array} sells
   */
  function renderSellSignals(sells) {
    const sellCards = $("#sell-cards");
    if (!sellCards) return;

    if (!sells || sells.length === 0) {
      sellCards.innerHTML = `<div class="card">No sell signals.</div>`;
      return;
    }

    sellCards.innerHTML = sells.slice(0, 12).map((s) => {
      const rank = s.rank ?? "—";
      const ticker = s.ticker ?? "—";
      const score = s.score ?? "—";
      const phase = s.phase ?? "—";
      const severity = s.severity ?? "";
      const breakdown = formatUsd(s.breakdown_level);
      const uni = universeByTicker.get(ticker) || {};
      const curPrice = uni.price != null ? formatUsd(uni.price) : "—";
      const vsBreakdown = (uni.price != null && s.breakdown_level != null)
        ? ((uni.price / s.breakdown_level - 1) * 100)
        : null;

      return `
      <div class="card">
        <div class="big">#${rank} ${ticker}</div>
        <div>Current Price: <strong>${curPrice}</strong>${vsBreakdown != null ? ` <span class="sub">(vs breakdown ${vsBreakdown >= 0 ? "+" : ""}${vsBreakdown.toFixed(1)}%)</span>` : ""}</div>
        <div>Score: ${score}</div>
        <div>Phase ${phase} · ${severity}</div>
        <div>Breakdown ${breakdown}</div>
        <button type="button" class="btn-go btn-chart" data-chart-ticker="${ticker}">📈 View Chart</button>
      </div>`;
    }).join("");
  }

  /**
   * Nandamuri Screener: parses latest_full_universe.csv and filters client-side.
   * Built on Minervini Phase Analysis with SMA/RS/Volume criteria.
   * Enriched with the RR ratio and effective score from latest.json when available.
   */
  let universeRows = [];
  const universeByTicker = new Map();

  function parseCsv(text) {
    const lines = text.replace(/\r\n?/g, "\n").trim().split("\n");
    if (lines.length < 2) return [];
    const header = lines[0].split(",").map((h) => h.trim());
    return lines.slice(1).filter((l) => l.trim()).map((line) => {
      const cells = line.split(",");
      const row = {};
      header.forEach((h, i) => { row[h] = (cells[i] || "").trim(); });
      return row;
    });
  }

  function num(v) {
    const n = parseFloat(v);
    return Number.isFinite(n) ? n : null;
  }

  // ---------- Chart modal ----------
  // Enrichment: keep stop/target from latest.json for buy signals.
  let signalByTicker = new Map(); // ticker -> {stop_loss, target, rr_ratio}
  let priceChart = null, volumeChart = null, smaChart = null;

  async function fetchYahooHistory(symbol) {
    // Try direct Yahoo first (works in some browsers/environments)
    let url = `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(symbol)}?range=6mo&interval=1d`;
    try {
      let res = await fetch(url, { mode: 'cors' });
      if (res.ok) {
        const json = await res.json();
        const result = json && json.chart && json.chart.result && json.chart.result[0];
        if (result && result.timestamp) {
          const q = result.indicators.quote[0];
          const labels = result.timestamp.map((t) => new Date(t * 1000).toISOString().slice(0, 10));
          const closes = q.close || [];
          const volumes = q.volume || [];
          return { labels, closes, volumes, meta: result.meta || {} };
        }
      }
    } catch (e) {
      console.warn('Direct Yahoo fetch failed:', e.message);
    }

    // Fallback 1: try allorigins proxy
    try {
      url = `https://api.allorigins.win/raw?url=${encodeURIComponent(`https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(symbol)}?range=6mo&interval=1d`)}`;
      let res = await fetch(url, { mode: 'cors' });
      if (res.ok) {
        const json = await res.json();
        const result = json && json.chart && json.chart.result && json.chart.result[0];
        if (result && result.timestamp) {
          const q = result.indicators.quote[0];
          const labels = result.timestamp.map((t) => new Date(t * 1000).toISOString().slice(0, 10));
          const closes = q.close || [];
          const volumes = q.volume || [];
          return { labels, closes, volumes, meta: result.meta || {} };
        }
      }
    } catch (e) {
      console.warn('allorigins proxy failed:', e.message);
    }

    // Fallback 2: try corsproxy.io
    try {
      url = `https://corsproxy.io/?url=${encodeURIComponent(`https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(symbol)}?range=6mo&interval=1d`)}`;
      let res = await fetch(url, { mode: 'cors' });
      if (res.ok) {
        const json = await res.json();
        const result = json && json.chart && json.chart.result && json.chart.result[0];
        if (result && result.timestamp) {
          const q = result.indicators.quote[0];
          const labels = result.timestamp.map((t) => new Date(t * 1000).toISOString().slice(0, 10));
          const closes = q.close || [];
          const volumes = q.volume || [];
          return { labels, closes, volumes, meta: result.meta || {} };
        }
      }
    } catch (e) {
      console.warn('corsproxy.io failed:', e.message);
    }

    // Fallback 3: try r.jina.ai (text extraction service that can act as proxy)
    try {
      url = `https://r.jina.ai/http://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(symbol)}?range=6mo&interval=1d`;
      let res = await fetch(url, { mode: 'cors' });
      if (res.ok) {
        const text = await res.text();
        // jina.ai returns text, we'd need to parse it differently - skip for now
      }
    } catch (e) {
      console.warn('jina.ai failed:', e.message);
    }

    throw new Error("Chart fetch failed: all CORS methods blocked");
  }

  function smaSeries(values, period) {
    const out = new Array(values.length).fill(null);
    let sum = 0;
    for (let i = 0; i < values.length; i++) {
      const v = values[i];
      if (v == null || !Number.isFinite(v)) { sum = 0; continue; }
      sum += v;
      if (i >= period) { const old = values[i - period]; sum -= (old == null ? 0 : old); }
      if (i >= period - 1) out[i] = sum / period;
    }
    return out;
  }

  function destroyChart(ch) { if (ch) { try { ch.destroy(); } catch (e) {} } return null; }

  function lineOpts(title) {
    return {
      responsive: true,
      plugins: { legend: { labels: { color: "#8b949e" } }, title: { display: true, text: title, color: "#e6e6e6" } },
      scales: {
        x: { ticks: { color: "#8b949e", maxTicksLimit: 6 }, grid: { color: "#21262d" } },
        y: { ticks: { color: "#8b949e", callback: (v) => "$" + Number(v).toFixed(0) }, grid: { color: "#21262d" } },
      },
    };
  }

  async function openChart(symbol, meta) {
    const sym = (symbol || "").toUpperCase().trim();
    if (!sym) return;
    if (typeof Chart === "undefined") { alert("Chart.js not loaded."); return; }
    const modal = $("#chart-modal");
    const titleEl = $("#modal-title");
    const metaEl = $("#modal-meta");
    const statsEl = $("#modal-stats");
    const inputEl = $("#chart-symbol-input");
    if (inputEl) inputEl.value = sym;
    if (titleEl) titleEl.textContent = `${sym} — Chart`;
    if (modal) modal.style.display = "flex";
    document.body.style.overflow = "hidden";
    if (metaEl) metaEl.textContent = `Loading ${sym}…`;

    let hist = null, histErr = null;
    try { hist = await fetchYahooHistory(sym); } catch (e) { histErr = e; }

    const uni = universeByTicker.get(sym) || {};
    const sig = signalByTicker.get(sym) || {};
    const stop = num(sig.stop_loss);
    const target = num(sig.target);

    if (metaEl) {
      const parts = [];
      if (uni.price != null) parts.push(`Price $${Number(uni.price).toFixed(2)}`);
      if (uni.phase != null) parts.push(`Phase ${uni.phase}`);
      if (uni.score != null) parts.push(`Score ${Number(uni.score).toFixed(1)}`);
      if (uni.sma50 != null) parts.push(`SMA50 $${Number(uni.sma50).toFixed(2)}`);
      if (uni.sma200 != null) parts.push(`SMA200 $${Number(uni.sma200).toFixed(2)}`);
      if (stop != null) parts.push(`Stop $${Number(stop).toFixed(2)}`);
      if (target != null) parts.push(`Target $${Number(target).toFixed(2)}`);
      metaEl.textContent = parts.length ? parts.join(" · ") : sym;
    }

    priceChart = destroyChart(priceChart);
    volumeChart = destroyChart(volumeChart);
    smaChart = destroyChart(smaChart);

    if (!hist) {
      if (statsEl) statsEl.textContent = `⚠️ Live price history blocked by browser (CORS). Showing scan snapshot: ${sym}`;
      const labels = ["Current"];
      const closeVal = uni.price != null ? Number(uni.price) : null;
      const ds = [];
      if (closeVal != null) ds.push({ label: "Close", data: [closeVal], borderColor: "#58a6ff", tension: 0.2 });
      if (stop != null) ds.push({ label: `Stop $${stop.toFixed(2)}`, data: [stop, stop], borderColor: "#f85149", borderDash: [6, 4], pointRadius: 0 });
      if (target != null) ds.push({ label: `Target $${target.toFixed(2)}`, data: [target, target], borderColor: "#3fb950", borderDash: [6, 4], pointRadius: 0 });
      const pctx = $("#priceChart");
      if (pctx && ds.length) priceChart = new Chart(pctx, { type: "line", data: { labels: ds[0].data.length > 1 ? ["", ""] : labels, datasets: ds }, options: lineOpts(`${sym} — Close (scan levels)`) });
      const sctx = $("#smaChart");
      const sds = [];
      if (uni.sma50 != null) sds.push({ label: `SMA50 $${Number(uni.sma50).toFixed(2)}`, data: [Number(uni.sma50), Number(uni.sma50)], borderColor: "#bc8cff", pointRadius: 0 });
      if (uni.sma150 != null) sds.push({ label: `SMA150 $${Number(uni.sma150).toFixed(2)}`, data: [Number(uni.sma150), Number(uni.sma150)], borderColor: "#d29922", pointRadius: 0 });
      if (uni.sma200 != null) sds.push({ label: `SMA200 $${Number(uni.sma200).toFixed(2)}`, data: [Number(uni.sma200), Number(uni.sma200)], borderColor: "#58a6ff", pointRadius: 0 });
      if (closeVal != null) sds.push({ label: `Close $${closeVal.toFixed(2)}`, data: [closeVal, closeVal], borderColor: "#e6e6e6", pointRadius: 0 });
      if (sctx && sds.length) smaChart = new Chart(sctx, { type: "line", data: { labels: ["", ""], datasets: sds }, options: lineOpts(`${sym} — SMAs (scan snapshot)`) });
      return;
    }

    const labels = hist.labels;
    const closes = hist.closes;
    const sma50 = smaSeries(closes, 50);
    const sma200 = smaSeries(closes, 200);
    const up = closes[closes.length - 1] >= closes[0];

    const pctx2 = $("#priceChart");
    if (pctx2) {
      const datasets = [{
        label: "Close",
        data: closes,
        borderColor: up ? "#3fb950" : "#f85149",
        backgroundColor: up ? "rgba(63,185,80,.12)" : "rgba(248,81,73,.12)",
        fill: true, tension: 0.15, pointRadius: 0,
      }];
      const flat = (v) => closes.map(() => v);
      if (stop != null) datasets.push({ label: `Stop $${Number(stop).toFixed(2)}`, data: flat(stop), borderColor: "#f85149", borderDash: [6, 4], pointRadius: 0 });
      if (target != null) datasets.push({ label: `Target $${Number(target).toFixed(2)}`, data: flat(target), borderColor: "#3fb950", borderDash: [6, 4], pointRadius: 0 });
      const brk = num(sig.breakout);
      if (brk != null) datasets.push({ label: `Breakout $${brk.toFixed(2)}`, data: flat(brk), borderColor: "#d29922", borderDash: [2, 3], pointRadius: 0 });
      priceChart = new Chart(pctx2, { type: "line", data: { labels, datasets }, options: lineOpts(`${sym} — Close (6M)`) });
    }

    const vctx = $("#volumeChart");
    if (vctx) {
      volumeChart = new Chart(vctx, {
        type: "bar",
        data: { labels, datasets: [{ label: "Volume", data: hist.volumes, backgroundColor: "rgba(88,166,255,.55)" }] },
        options: {
          responsive: true,
          plugins: { legend: { labels: { color: "#8b949e" } }, title: { display: true, text: `${sym} — Volume`, color: "#e6e6e6" } },
          scales: {
            x: { ticks: { color: "#8b949e", maxTicksLimit: 6 }, grid: { color: "#21262d" } },
            y: { ticks: { color: "#8b949e" }, grid: { color: "#21262d" } },
          },
        },
      });
    }

    const sctx2 = $("#smaChart");
    if (sctx2) {
      smaChart = new Chart(sctx2, {
        type: "line",
        data: { labels, datasets: [
          { label: "Close", data: closes, borderColor: "#e6e6e6", tension: 0.15, pointRadius: 0 },
          { label: "SMA 50", data: sma50, borderColor: "#bc8cff", tension: 0.15, pointRadius: 0 },
          { label: "SMA 200", data: sma200, borderColor: "#58a6ff", tension: 0.15, pointRadius: 0 },
        ] },
        options: lineOpts(`${sym} — Close vs SMA50 vs SMA200`),
      });
    }

    if (statsEl) {
      const valid = closes.filter((v) => v != null);
      if (valid.length) {
        const last = valid[valid.length - 1];
        const first = valid[0];
        const chg = ((last / first) - 1) * 100;
        const hi = Math.max(...valid), lo = Math.min(...valid);
        let txt = `${sym}: $${last.toFixed(2)} (${chg >= 0 ? "+" : ""}${chg.toFixed(1)}% / 6M) · 6M high $${hi.toFixed(2)} · low $${lo.toFixed(2)}`;
        if (uni.sma50 != null) txt += ` · SMA50 $${Number(uni.sma50).toFixed(2)}`;
        if (uni.sma150 != null) txt += ` · SMA150 $${Number(uni.sma150).toFixed(2)}`;
        if (uni.sma200 != null) txt += ` · SMA200 $${Number(uni.sma200).toFixed(2)}`;
        if (uni.volumeRatio != null) txt += ` · vol ratio ${Number(uni.volumeRatio).toFixed(2)}`;
        statsEl.textContent = txt;
      }
    }
  }

  function closeChart() {
    const modal = $("#chart-modal");
    if (modal) modal.style.display = "none";
    document.body.style.overflow = "";
    priceChart = destroyChart(priceChart);
    volumeChart = destroyChart(volumeChart);
    smaChart = destroyChart(smaChart);
  }

  function initChartModal() {
    const closeBtn = $("#modal-close");
    const overlay = $("#chart-modal");
    const input = $("#chart-symbol-input");
    const goBtn = $("#chart-symbol-go");
    if (closeBtn) closeBtn.addEventListener("click", closeChart);
    if (overlay) overlay.addEventListener("click", (e) => { if (e.target === overlay) closeChart(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeChart(); });
    const go = () => { const v = input ? input.value.trim().toUpperCase() : ""; if (v) openChart(v); };
    if (goBtn) goBtn.addEventListener("click", go);
    if (input) input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); go(); } });
  }

  // ---------- Backtest modal ----------
  function openBacktest() {
    const sym = $("#backtest-symbol-input").value.trim().toUpperCase();
    const amt = num($("#backtest-amount-input").value);
    const start = $("#backtest-start-date").value;
    const end = $("#backtest-end-date").value;
    if (!sym || !amt || !start || !end) { alert("Fill all fields: symbol, amount, start date, end date"); return; }
    if (typeof Chart === "undefined") { alert("Chart.js not loaded."); return; }
    const modal = $("#backtest-modal");
    if (modal) modal.style.display = "flex";
    document.body.style.overflow = "hidden";
    $("#backtest-meta").textContent = `Running backtest for ${sym} · ${start} → ${end} · $${amt.toFixed(2)} investment`;

    // Run the backtest via the shared Python module (served via backend proxy if available, else simulated)
    // Here we use a simple client-side simulation using the backtest data that already exists in the repo
    // The backend can serve /api/backtest?symbol=...&start=...&end=... but for now we stub with the data we have
    fetch(`/api/backtest?symbol=${sym}&start=${start}&end=${end}&amount=${amt}`)
      .then(r => r.json())
      .then(data => {
        if (!data) { $("#backtest-meta").textContent = "Backtest data not available — ensure backend has /api/backtest endpoint"; return; }
        // Render results
        const labels = data.dates || [];
        const pnl = data.pnl || [];
        const total = data.total_pnl || 0;
        const winRate = data.win_rate || 0;
        const trades = data.trades || 0;
        const pctx = $("#priceChart");
        if (pctx) {
          priceChart = new Chart(pctx, {
            type: "line",
            data: { labels: labels, datasets: [{ label: "P&L ($)", data: pnl, borderColor: "#3fb950", backgroundColor: "rgba(63,185,80,.15)", fill: true, tension: 0.2 }] },
            options: { responsive: true, plugins: { legend: { labels: { color: "#e6e6e6" } }, title: { display: true, text: "Backtest: " + sym + " · P&L $" + total.toFixed(2) + " · Win Rate " + winRate + "% · Trades " + trades, color: "#e6e6e6" } }, scales: { x: { ticks: { color: "#8b949e" } }, y: { ticks: { color: "#8b949e" } } } }
          });
        }
        const vctx = $("#volumeChart");
        if (vctx) {
          // simple fake volume
          const vols = data.volumes || new Array(labels.length).fill(1000);
          volumeChart = new Chart(vctx, { type: "bar", data: { labels: labels, datasets: [{ label: "Shares", data: vols, backgroundColor: "rgba(88,166,255,.4)" }] }, options: { responsive: true, plugins: { legend: { labels: { color: "#8b949e" } }, title: { display: true, text: sym + " · Trade Details", color: "#e6e6e6" } }, scales: { x: { ticks: { color: "#8b949e" } }, y: { ticks: { color: "#8b949e" } } } } });
        }
        $("#backtest-meta").textContent = `Backtest complete · P&L $${total.toFixed(2)} · Win Rate ${winRate}% · Trades ${trades}`;
        modal.style.display = "flex";
        document.body.style.overflow = "hidden";
      })
      .catch(e => { $("#backtest-meta").textContent = `Backtest error: ${e.message}`; });
  }

  function closeBacktest() {
    const modal = $("#backtest-modal");
    if (modal) modal.style.display = "none";
    document.body.style.overflow = "";
    if (priceChart) { priceChart.destroy(); priceChart = null; }
    if (volumeChart) { volumeChart.destroy(); volumeChart = null; }
    if (smaChart) { smaChart.destroy(); smaChart = null; }
    $("#backtest-meta").textContent = "";
  }

  function initBacktestModal() {
    $("#backtest-modal").css("display", "none");
    $("#backtest-modal .close").click(closeBacktest);
    $("#backtest-modal").click((e) => { if (e.target === $("#backtest-modal")[0]) closeBacktest(); });
    $(document).keydown((e) => { if (e.key === "Escape") closeBacktest(); });
    $("#run-backtest").click(() => openBacktest());
  }

  // CSV Export
  function exportFilteredCSV() {
    const rows = universeRows.slice().filter(r => {
      const priceMin = num($("#f-price-min").value);
      const priceMax = num($("#f-price-max").value);
      const scoreMin = num($("#f-score-min").value);
      const rsMin = num($("#f-rs-min").value);
      const phase = $("#f-phase").value;
      const signal = $("#f-signal").value;
      if (priceMin != null && (r.price == null || r.price < priceMin)) return false;
      if (priceMax != null && (r.price == null || r.price > priceMax)) return false;
      if (scoreMin != null && (r.score == null || r.score < scoreMin)) return false;
      if (rsMin != null && (r.rsSlope == null || r.rsSlope < rsMin)) return false;
      if (phase && String(r.phase) !== phase) return false;
      if (signal === "buy" && !r.isBuy) return false;
      if (signal === "sell" && !r.isSell) return false;
      if (signal === "none" && (r.isBuy || r.isSell)) return false;
      return true;
    }).sort((a, b) => (b.score ?? -1) - (a.score ?? -1));

    if (rows.length === 0) { alert("No rows to export"); return; }
    const headers = ["#","Ticker","Price","Score","Phase","RS Slope","Volume Ratio","RR","Signal","SMA50","SMA150","SMA200","52W High","52W Low","Dist from High %","Dist from Low %","Criteria"];
    const rowsCsv = rows.map((r,i) => [i+1, r.ticker, r.price, r.score, r.phase, r.rsSlope, r.volumeRatio, r.rr, r.isBuy?"BUY":r.isSell?"SELL":"", r.sma50, r.sma150, r.sma200, r.week52High, r.week52Low, r.price_vs_sma50_pct, r.price_vs_sma200_pct, r.criteria_details]).map(r=>r.join(",")).join("\n");
    const csv = [headers.join(","), rowsCsv].join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = `nandamuri_screener_${new Date().toISOString().slice(0,10)}.csv`; a.click();
    URL.revokeObjectURL(url);
  }

  // Quick filter chips logic
  function applyQuickFilters() {
    const activeChips = $$(".filter-chip.active[data-filter]").map(c => c.dataset.filter);
    // Re-apply all filters (including quick chips)
    applyScreenerFilters();
    // Additional quick chip filtering
    const rows = universeRows.slice();
    if (rows.length === 0) return;

    // This is a placeholder - the actual filtering happens in applyScreenerFilters
    // We'll add quick filter logic there
  }

  // Toast notification system
  function showToast(message, type = 'info', duration = 3000) {
    const container = document.getElementById('toast-container');
    if (!container) return;
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    // Animate in
    requestAnimationFrame(() => toast.classList.add('show'));
    setTimeout(() => {
      toast.classList.remove('show');
      setTimeout(() => toast.remove(), 300);
    }, duration);
  }

  function initThemeToggle() {
    const btn = $("#theme-toggle");
    if (!btn) return;
    // Load saved theme
    const saved = localStorage.getItem("nandamuri_theme") || "dark";
    if (saved === "light") { document.body.classList.add("light-theme"); btn.textContent = "☀️ Light"; }
    btn.addEventListener("click", () => {
      const isLight = document.body.classList.toggle("light-theme");
      localStorage.setItem("nandamuri_theme", isLight ? "light" : "dark");
      btn.textContent = isLight ? "☀️ Light" : "🌙 Dark";
    });
  }

  async function loadScreener() {
    const info = $("#screener-info");
    const tbody = $("#screener-rows");
    try {
      const [csvRes, jsonRes] = await Promise.all([
        fetch("./data/daily_scans/latest_full_universe.csv", { cache: "no-store" }),
        fetch("./data/daily_scans/latest.json", { cache: "no-store" }),
      ]);
      if (!csvRes.ok) throw new Error(`Universe CSV ${csvRes.status}`);
      const csvText = await csvRes.text();
      const scan = jsonRes.ok ? await jsonRes.json() : { buys: [], sells: [] };

      const rrByTicker = new Map();
      (scan.buys || []).forEach((b) => rrByTicker.set(b.ticker, b.rr_ratio));
      (scan.sells || []).forEach((s) => rrByTicker.set(s.ticker, s.rr_ratio));
      signalByTicker = new Map();
      (scan.buys || []).forEach((b) => signalByTicker.set(b.ticker, b));
      (scan.sells || []).forEach((s) => signalByTicker.set(s.ticker, s));

      const rows = parseCsv(csvText).map((r) => {
        const buy = String(r.buy_signal).toLowerCase() === "true";
        const sell = String(r.sell_signal).toLowerCase() === "true";
        return {
          ticker: r.ticker,
          price: num(r.current_price),
          phase: num(r.phase),
          sma50: num(r.sma_50),
          sma150: num(r.sma_150),
          sma200: num(r.sma_200),
          week52High: num(r.week_52_high),
          week52Low: num(r.week_52_low),
          rsSlope: num(r.rs_slope),
          volumeRatio: num(r.volume_ratio),
          score: buy ? num(r.buy_score) : sell ? num(r.sell_score) : null,
          rr: rrByTicker.has(r.ticker) ? num(rrByTicker.get(r.ticker)) : null,
          isBuy: buy,
          isSell: sell,
        };
      }).filter((r) => r.ticker);

      universeRows = rows;
      universeByTicker.clear();
      rows.forEach((r) => universeByTicker.set(r.ticker, r));

      if (info) info.textContent = `Universe: ${rows.length.toLocaleString()} stocks · scan ${scan.scan_date || "latest"}`;
      applyScreenerFilters();
      initEarningsBadges();
      initWatchlist();
      // Market breadth indicator
      if (scan.market && scan.market.spy_phase != null) {
        const phaseNames = {1: "Base", 2: "Uptrend", 3: "Top", 4: "Decline"};
        document.getElementById('market-phase-indicator').textContent = `SPY Phase ${scan.market.spy_phase} (${phaseNames[scan.market.spy_phase]})`;
      }
    } catch (e) {
      if (info) info.textContent = `Failed to load universe: ${e.message}`;
      if (tbody) tbody.innerHTML = `<tr><td colspan="9" style="color:#f85149;">${e.message}</td></tr>`;
    }
  }

  function healthBadge(r) {
    const badges = [];
    // vs SMA50
    if (r.price_vs_sma50_pct != null) {
      const v = Number(r.price_vs_sma50_pct);
      if (v > 5) badges.push(`<span class="health-badge good">+${v.toFixed(1)}% vs SMA50</span>`);
      else if (v < -5) badges.push(`<span class="health-badge warn">${v.toFixed(1)}% vs SMA50</span>`);
    }
    // vs SMA200
    if (r.price_vs_sma200_pct != null) {
      const v = Number(r.price_vs_sma200_pct);
      if (v > 10) badges.push(`<span class="health-badge good">+${v.toFixed(1)}% vs SMA200</span>`);
      else if (v < -10) badges.push(`<span class="health-badge warn">${v.toFixed(1)}% vs SMA200</span>`);
    }
    // Volume ratio
    if (r.volume_ratio != null) {
      const v = Number(r.volume_ratio);
      if (v > 1.5) badges.push(`<span class="health-badge good">${v.toFixed(1)}x Vol</span>`);
      else if (v < 0.7) badges.push(`<span class="health-badge warn">${v.toFixed(1)}x Vol</span>`);
    }
    // RS slope
    if (r.rsSlope != null) {
      const v = Number(r.rsSlope);
      if (v > 0.1) badges.push(`<span class="health-badge good">RS +${v.toFixed(2)}</span>`);
      else if (v < -0.1) badges.push(`<span class="health-badge warn">RS ${v.toFixed(2)}</span>`);
    }
    return badges.join(" ");
  }

  // Sort state
  let sortState = { column: 'score', direction: 'desc' };

  function applyScreenerFilters() {
    const countEl = $("#f-count");
    const tbody = $("#screener-rows");
    if (!tbody) return;

    const priceMin = num($("#f-price-min").value);
    const priceMax = num($("#f-price-max").value);
    const scoreMin = num($("#f-score-min").value);
    const rsMin = num($("#f-rs-min").value);
    const phase = $("#f-phase").value;
    const signal = $("#f-signal").value;

    // Quick filter chips state - convert NodeList to Array
    const quickChips = Array.from($$(".filter-chip.active[data-filter]")).map(c => c.dataset.filter);
    const quickSignal = quickChips.find(f => f.startsWith("signal:"));
    const quickPhase = quickChips.find(f => f.startsWith("phase:"));
    const quickScore = quickChips.find(f => f.startsWith("score:"));
    const quickVol = quickChips.find(f => f.startsWith("vol:"));

    let rows = universeRows.slice();
    if (priceMin != null) rows = rows.filter((r) => r.price != null && r.price >= priceMin);
    if (priceMax != null) rows = rows.filter((r) => r.price != null && r.price <= priceMax);
    if (scoreMin != null) rows = rows.filter((r) => r.score != null && r.score >= scoreMin);
    if (rsMin != null) rows = rows.filter((r) => r.rsSlope != null && r.rsSlope >= rsMin);
    if (phase) rows = rows.filter((r) => String(r.phase) === phase);
    if (signal === "buy") rows = rows.filter((r) => r.isBuy);
    else if (signal === "sell") rows = rows.filter((r) => r.isSell);
    else if (signal === "none") rows = rows.filter((r) => !r.isBuy && !r.isSell);

    // Quick filter chips - applied on top of manual filters
    if (quickSignal === "signal:buy") rows = rows.filter((r) => r.isBuy);
    if (quickSignal === "signal:sell") rows = rows.filter((r) => r.isSell);
    if (quickPhase === "phase:2") rows = rows.filter((r) => r.phase === 2);
    if (quickPhase === "phase:1") rows = rows.filter((r) => r.phase === 1);
    if (quickScore === "score:80") rows = rows.filter((r) => (r.score ?? 0) >= 80);
    if (quickVol === "vol:1.5") rows = rows.filter((r) => (r.volumeRatio ?? 0) >= 1.5);

    // Apply current sort
    rows.sort((a, b) => {
      const col = sortState.column;
      const dir = sortState.direction === 'asc' ? 1 : -1;
      let av = a[col], bv = b[col];
      if (av == null && bv == null) return 0;
      if (av == null) return dir;
      if (bv == null) return -dir;
      if (av < bv) return -dir;
      if (av > bv) return dir;
      return 0;
    });

    if (countEl) countEl.textContent = `${rows.length.toLocaleString()} matches`;
    if (rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="9">No stocks match these filters.</td></tr>`;
      return;
    }
    const fmt = (v, d = 2) => (v == null ? "—" : v.toFixed(d));
    tbody.innerHTML = rows.slice(0, 100).map((r, i) => {
      const chip = r.isBuy ? `<span class="badge chip-buy">BUY</span>`
        : r.isSell ? `<span class="badge chip-sell">SELL</span>`
        : `<span class="badge chip-none">—</span>`;
      const c = r.criteria_details || "";
      const hasStage2 = /Stage 2/i.test(c);
      const hasStage3 = /Stage 3/i.test(c);
      const isUp = /rising/.test(c) || /upward/i.test(c);
      const isDown = /declining/.test(c) || /down/i.test(c);
      const badgePhase = hasStage2 ? "🟢 Stage 2" : hasStage3 ? "🔴 Stage 3" : "○";
      const badgeTrend = isUp ? "📈" : isDown ? "📉" : "";
      const badgeScore = /rising/.test(c) ? "Score up" : /declining/.test(c) ? "Score down" : "";

      const health = healthBadge(r);
      const healthHtml = health ? `<div class="health-row">${health}</div>` : "";

      const sortIcon = sortState.column === 'score' ? (sortState.direction === 'asc' ? ' ▲' : ' ▼') :
                       sortState.column === 'price' ? (sortState.direction === 'asc' ? ' ▲' : ' ▼') :
                       sortState.column === 'phase' ? (sortState.direction === 'asc' ? ' ▲' : ' ▼') :
                       sortState.column === 'rsSlope' ? (sortState.direction === 'asc' ? ' ▲' : ' ▼') :
                       sortState.column === 'rr' ? (sortState.direction === 'asc' ? ' ▲' : ' ▼') :
                       sortState.column === 'volumeRatio' ? (sortState.direction === 'asc' ? ' ▲' : ' ▼') : '';
      return `<tr><td>${i + 1}</td><td><a href="#" class="ticker-link" data-chart-ticker="${r.ticker}"><strong>${r.ticker}</strong></a>${healthHtml}</td>`
        + `<td>${r.price == null ? "—" : "$" + r.price.toFixed(2)}</td>`
        + `<td>${fmt(r.score, 1)}</td>`
        + `<td class="phase-${r.phase}">${r.phase ?? "—"}</td>`
        + `<td>${fmt(r.rsSlope)}</td><td>${fmt(r.rr)}</td><td>${fmt(r.volumeRatio)}</td>`
        + `<td>${chip}</td></tr>`;
    }).join("");
  }

  function clearScreenerFilters() {
    ["f-price-min", "f-price-max", "f-score-min", "f-rs-min"].forEach((id) => { $("#" + id).value = ""; });
    $("#f-phase").value = "";
    $("#f-signal").value = "both";
    applyScreenerFilters();
  }

  function initScreener() {
    const applyBtn = $("#f-apply");
    const clearBtn = $("#f-clear");
    if (applyBtn) applyBtn.addEventListener("click", applyScreenerFilters);
    if (clearBtn) clearBtn.addEventListener("click", clearScreenerFilters);
    ["f-price-min", "f-price-max", "f-score-min", "f-rs-min"].forEach((id) => {
      const el = $("#" + id);
      if (el) el.addEventListener("change", applyScreenerFilters);
    });
    ["f-phase", "f-signal"].forEach((id) => {
      const el = $("#" + id);
      if (el) el.addEventListener("change", applyScreenerFilters);
    });

    // Sortable column headers
    $$("#screener-table thead th.sortable").forEach(th => {
      th.addEventListener("click", () => {
        const col = th.dataset.sort;
        if (sortState.column === col) {
          sortState.direction = sortState.direction === 'asc' ? 'desc' : 'asc';
        } else {
          sortState.column = col;
          sortState.direction = 'desc';
        }
        // Update sort indicators
        $$("#screener-table thead th.sortable").forEach(h => h.classList.remove('sorted-asc', 'sorted-desc'));
        th.classList.add(sortState.direction === 'asc' ? 'sorted-asc' : 'sorted-desc');
        applyScreenerFilters();
      });
    });

    // Quick filter chips
    $$(".filter-chip[data-filter]").forEach(chip => {
      chip.addEventListener("click", () => {
        const filter = chip.dataset.filter;
        // Toggle active state
        chip.classList.toggle("active");
        // If "clear" clicked, deactivate all
        if (filter === "clear") {
          $$(".filter-chip").forEach(c => c.classList.remove("active"));
        } else {
          // Deactivate "clear" if any other activated
          $$(".filter-chip[data-filter='clear']").forEach(c => c.classList.remove("active"));
        }
        applyQuickFilters();
      });
    });

    loadScreener();
    initWatchlist();
    initEarningsBadges();
  }

  // ---------- Watchlist (localStorage) ----------
  let watchlist = JSON.parse(localStorage.getItem("nandamuri_watchlist") || "[]");
  function toggleWatchlist(ticker) {
    const idx = watchlist.indexOf(ticker);
    if (idx >= 0) watchlist.splice(idx, 1);
    else watchlist.push(ticker);
    localStorage.setItem("nandamuri_watchlist", JSON.stringify(watchlist));
    renderWatchlistBadge(ticker);
    applyScreenerFilters();
  }
  function renderWatchlistBadge(ticker) {
    const el = $(`.ticker-link[data-chart-ticker="${ticker}"]`);
    if (!el) return;
    const star = watchlist.includes(ticker) ? "⭐" : "";
    el.textContent = `${star}${el.dataset.original || el.textContent}`;
  }
  function initWatchlist() {
    // Only init if .ticker-link elements exist
    const tickers = $$(".ticker-link");
    if (tickers.length === 0) return;

    tickers.forEach(el => {
      const t = el.dataset.chartTicker;
      if (t) {
        el.dataset.original = el.textContent;
        renderWatchlistBadge(t);
        el.addEventListener("click", function(e) {
            e.preventDefault();
            toggleWatchlist(t);
        });
      }
    });
  }

  // ---------- Earnings Calendar (Yahoo Finance scrape, no key) ----------
  async function fetchEarningsDate(symbol) {
    try {
      const url = `https://query1.finance.yahoo.com/v2/finance/earnings/${symbol}?region=US&lang=en`;
      const res = await fetch(url, { cache: "no-store" });
      if (!res.ok) throw new Error(`Yahoo ${res.status}`);
      const j = await res.json();
      const es = j.body.result?.[0]?.earnings?.[0];
      if (!es) return null;
      return es.startDate?.[0]?.raw || null;
    } catch (e) { return null; }
  }
  async function initEarningsBadges() {
    const tickers = [...new Set($(".ticker-link").map((e) => $(e).data("chart-ticker")).get().filter(Boolean))];
    for (const sym of tickers) {
      const ed = await fetchEarningsDate(sym);
      if (!ed) continue;
      const $el = $(`.ticker-link[data-chart-ticker="${sym}"]`);
      if (!$el.length) continue;
      const existing = $el.data("earnings");
      if (existing) continue;
      const [y, m, d] = ed.split("-");
      const pretty = `${m}/${d}/${y}`;
      $el.data("earnings", pretty);
      $el.append(` <span class="earnings-badge" title="Earnings ${pretty}">${"📅"}</span>`);
    }
  }

  // Application Entry Point
  document.addEventListener("DOMContentLoaded", function () {
    if (window.location.protocol === 'file:') {
        const warning = $("#file-warning");
        if (warning) {
            warning.style.display = 'block';
            $(".tab.active").style.display = 'none';
        }
        return;
    }
    // Load saved theme
    const savedTheme = localStorage.getItem("nandamuri_theme") || "dark";
    if (savedTheme === "light") { document.body.classList.add("light-theme"); }

    initTabs();
    initScreener();
    initChartModal();
    initBacktestModal();
    loadSimulation();
    loadReportIndex();

    // Delegated chart links/buttons (Screener rows + Daily Report cards)
    document.addEventListener("click", (e) => {
      const el = e.target.closest("[data-chart-ticker]");
      if (!el) return;
      e.preventDefault();
      openChart(el.getAttribute("data-chart-ticker"));
    });

    // CSV Export button
    const exportBtn = $("#export-csv");
    if (exportBtn) exportBtn.addEventListener("click", exportFilteredCSV);

    // Theme toggle
    const themeBtn = $("#theme-toggle");
    if (themeBtn) {
      themeBtn.textContent = document.body.classList.contains("light-theme") ? "☀️ Light" : "🌙 Dark";
      themeBtn.addEventListener("click", () => {
        const isLight = document.body.classList.toggle("light-theme");
        localStorage.setItem("nandamuri_theme", isLight ? "light" : "dark");
        themeBtn.textContent = isLight ? "☀️ Light" : "🌙 Dark";
      });
    }
  });

})();
