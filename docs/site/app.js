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
  async function loadReportIndex() {
    const dateSelect = $("#date-select");
    const marketLine = $("#market-line");

    try {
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

      return `
      <div class="card">
        <div class="big">#${rank} ${ticker}</div>
        <div>Score: ${score}</div>
        <div>Phase ${phase} · ${entryQuality}</div>
        <div>Stop ${stopLoss} → Target ${target}</div>
        <div>${reasons}</div>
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

      return `
      <div class="card">
        <div class="big">#${rank} ${ticker}</div>
        <div>Score: ${score}</div>
        <div>Phase ${phase} · ${severity}</div>
        <div>Breakdown ${breakdown}</div>
      </div>`;
    }).join("");
  }

  /**
   * Finviz-style screener: parses latest_full_universe.csv and filters client-side.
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

      const rows = parseCsv(csvText).map((r) => {
        const buy = String(r.buy_signal).toLowerCase() === "true";
        const sell = String(r.sell_signal).toLowerCase() === "true";
        return {
          ticker: r.ticker,
          price: num(r.current_price),
          phase: num(r.phase),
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
    } catch (e) {
      if (info) info.textContent = `Failed to load universe: ${e.message}`;
      if (tbody) tbody.innerHTML = `<tr><td colspan="9" style="color:#f85149;">${e.message}</td></tr>`;
    }
  }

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

    let rows = universeRows.slice();
    if (priceMin != null) rows = rows.filter((r) => r.price != null && r.price >= priceMin);
    if (priceMax != null) rows = rows.filter((r) => r.price != null && r.price <= priceMax);
    if (scoreMin != null) rows = rows.filter((r) => r.score != null && r.score >= scoreMin);
    if (rsMin != null) rows = rows.filter((r) => r.rsSlope != null && r.rsSlope >= rsMin);
    if (phase) rows = rows.filter((r) => String(r.phase) === phase);
    if (signal === "buy") rows = rows.filter((r) => r.isBuy);
    else if (signal === "sell") rows = rows.filter((r) => r.isSell);
    else if (signal === "none") rows = rows.filter((r) => !r.isBuy && !r.isSell);

    rows.sort((a, b) => (b.score ?? -1) - (a.score ?? -1));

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
      return `<tr><td>${i + 1}</td><td><strong>${r.ticker}</strong></td>`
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
    loadScreener();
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
    initTabs();
    initScreener();
    loadSimulation();
    loadReportIndex();
  });

})();
