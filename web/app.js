(() => {
  "use strict";

  const PALETTE = [
    "#4da3ff", "#2fd48c", "#ffc94d", "#ff8a5c", "#5ce1e6",
    "#ff6b7a", "#9be15d", "#f2e57c", "#7cc7ff", "#c3d4f5", "#8fa8d8"
  ];

  const esc = (value) => String(value == null ? "" : value).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[ch]);

  const numeric = (value) => {
    if (value === null || value === undefined || value === "") return null;
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
  };

  const fmtUsd = (value) => {
    const n = numeric(value);
    return n === null ? "—" : "$" + new Intl.NumberFormat(undefined, {
      notation: "compact",
      maximumFractionDigits: 2
    }).format(n);
  };

  const fmtPct = (value, digits = 2) => {
    const n = numeric(value);
    return n === null ? "—" : `${n.toFixed(digits)}%`;
  };

  const fmtSigned = (value, digits = 2, suffix = "%") => {
    const n = numeric(value);
    if (n === null) return "—";
    return `${n > 0 ? "+" : ""}${n.toFixed(digits)}${suffix}`;
  };

  const fmtNumber = (value, digits = 2) => {
    const n = numeric(value);
    return n === null ? "—" : n.toLocaleString(undefined, { maximumFractionDigits: digits });
  };

  const signedClass = (value) => {
    const n = numeric(value);
    return n === null || n === 0 ? "" : n > 0 ? "pos" : "neg";
  };

  const safeUrl = (value) => {
    if (!value) return "";
    try {
      const url = new URL(String(value), window.location.href);
      return ["http:", "https:"].includes(url.protocol) ? url.href : "";
    } catch (_) {
      return "";
    }
  };

  const find = (...ids) => ids.map((id) => document.getElementById(id)).find(Boolean) || null;
  const setHtml = (element, html) => {
    if (element) element.innerHTML = html;
  };
  const setText = (element, text) => {
    if (element) element.textContent = text;
  };

  const tableBody = (...ids) => {
    const element = find(...ids);
    if (!element) return null;
    if (element.tagName.toLowerCase() === "tbody") return element;
    if (element.tagName.toLowerCase() === "table") {
      let body = element.tBodies[0];
      if (!body) body = element.createTBody();
      return body;
    }
    return element;
  };

  const scoreBar = (value, label = "") => {
    const n = numeric(value);
    const width = n === null ? 0 : Math.max(0, Math.min(100, n));
    return `<span class="scorebar" aria-label="${esc(label || fmtNumber(value))}"><span class="scorebar-fill" style="width:${width}%"></span></span>`;
  };

  const renderRing = (report) => {
    const target = find("share-ring", "share-chart", "rotation-ring");
    const legend = find("share-legend", "ring-legend");
    const ranked = Array.isArray(report.ranked) ? report.ranked : [];
    const items = ranked
      .map((item) => ({ name: item.name || item.id || "Unnamed", share: Math.max(0, numeric(item.volume_share_pct) || 0) }))
      .filter((item) => item.share > 0);

    const total = items.reduce((sum, item) => sum + item.share, 0);
    if (total < 99.95) items.push({ name: "Other / unscored", share: 100 - total });
    else if (total > 100) {
      const scale = 100 / total;
      items.forEach((item) => { item.share *= scale; });
    }

    const circumference = 2 * Math.PI * 80;
    let offset = 0;
    const circles = items.map((item, index) => {
      const length = circumference * item.share / 100;
      const color = PALETTE[index % PALETTE.length];
      const circle = `<circle cx="100" cy="100" r="80" fill="none" stroke="${color}" stroke-width="24" stroke-dasharray="${length} ${Math.max(0, circumference - length)}" stroke-dashoffset="${-offset}" transform="rotate(-90 100 100)"><title>${esc(item.name)}: ${fmtPct(item.share)}</title></circle>`;
      offset += length;
      return circle;
    }).join("");

    const top = items.find((item) => item.name !== "Other / unscored") || items[0];
    const ringSvg = `<svg viewBox="0 0 200 200" role="img" aria-label="Narrative share donut">${circles}<text x="100" y="94" text-anchor="middle" class="ring-center-name">${esc(top ? top.name : "No data")}</text><text x="100" y="119" text-anchor="middle" class="ring-center-share">${top ? fmtPct(top.share) : "—"}</text></svg>`;
    setHtml(target, ringSvg);
    setHtml(legend, items.map((item, index) =>
      `<div class="legend-item"><span class="legend-chip" style="background:${PALETTE[index % PALETTE.length]}"></span><span>${esc(item.name)}</span><span>${fmtPct(item.share)}</span></div>`
    ).join(""));
  };

  const renderRanked = (report) => {
    const body = tableBody("ranked-table-body", "ranked-body", "ranked-table");
    if (!body) return;

    const ranked = Array.isArray(report.ranked) ? report.ranked : [];
    const unscored = Array.isArray(report.unscored) ? report.unscored : [];

    const rows = ranked.map((item, index) => {
      const score = numeric(item.rotation_score);
      return `<tr class="ranked-row" data-rank-index="${index}" tabindex="0" role="button">
        <td>${index + 1}</td>
        <td>${esc(item.name || item.id || "—")}</td>
        <td><span class="score-value">${score === null ? "—" : fmtNumber(score)}</span>${scoreBar(score)}</td>
        <td>${fmtPct(item.volume_share_pct)}</td>
        <td class="${signedClass(item.momentum_24h)}">${fmtSigned(item.momentum_24h)}</td>
        <td class="${signedClass(item.momentum_7d)}">${fmtSigned(item.momentum_7d)}</td>
        <td>${fmtPct(item.breadth_pct)}</td>
        <td>${item.inflow_ratio == null ? "—" : fmtPct((numeric(item.inflow_ratio) || 0) * 100)}</td>
        <td class="${signedClass(item.delta_share_pp)}">${fmtSigned(item.delta_share_pp, 2, " pp")}</td>
      </tr>`;
    }).join("");

    const unscoredRows = unscored.map((item) =>
      `<tr class="muted-row"><td>—</td><td>${esc(item.name || item.id || "—")}</td><td colspan="7">not scored — ${esc(item.reason || "—")}</td><td>—</td></tr>`
    ).join("");

    body.innerHTML = rows + unscoredRows || `<tr><td colspan="9">No ranked narratives available.</td></tr>`;

    const excluded = Array.isArray(report.excluded_context) ? report.excluded_context : [];
    const excludedText = excluded.length
      ? `Excluded from rotation: ${excluded.map((item) => `${esc(item.name || item.id || "—")} (CG share ${fmtPct(item.cg_share_pct)})`).join(", ")} — context only.`
      : "";
    setHtml(find("excluded-context", "excluded-line"), excludedText);

    body.querySelectorAll(".ranked-row").forEach((row) => {
      const open = () => openDetail(ranked[Number(row.dataset.rankIndex)]);
      row.addEventListener("click", open);
      row.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          open();
        }
      });
    });
  };

  const componentPercent = (value) => {
    const n = numeric(value);
    if (n === null) return null;
    return Math.max(0, Math.min(100, n >= 0 && n <= 1 ? n * 100 : n));
  };

  let modalElement = null;

  const ensureModal = () => {
    modalElement = find("detail-modal", "narrative-modal");
    if (modalElement) return modalElement;

    modalElement = document.createElement("div");
    modalElement.id = "detail-modal";
    modalElement.className = "modal-overlay";
    modalElement.hidden = true;
    modalElement.innerHTML = `<div class="modal-dialog" role="dialog" aria-modal="true" aria-labelledby="detail-modal-title"><button type="button" class="modal-close" aria-label="Close">×</button><h2 id="detail-modal-title"></h2><div class="modal-body"></div></div>`;
    document.body.appendChild(modalElement);
    return modalElement;
  };

  const closeModal = () => {
    if (modalElement) modalElement.hidden = true;
  };

  const openDetail = (item) => {
    if (!item) return;
    const modal = ensureModal();
    const title = find("detail-modal-title", "modal-title") || modal.querySelector("h2");
    const body = find("detail-modal-body", "modal-body") || modal.querySelector(".modal-body");
    setText(title, item.name || item.id || "Narrative details");

    const components = item.components || {};
    const componentRows = ["share", "momentum", "breadth", "inflow"].map((key) => {
      const value = componentPercent(components[key]);
      return `<div class="component-row"><span>${esc(key)}</span><span>${value === null ? "—" : fmtPct(value)}</span>${scoreBar(value)}</div>`;
    }).join("");

    const tokens = Array.isArray(item.top_tokens) ? item.top_tokens : [];
    const pools = Array.isArray(item.top_pools) ? item.top_pools : [];
    const tokenRows = tokens.map((token) =>
      `<tr><td>${esc(token.symbol || token.name || "—")}</td><td class="${signedClass(token.change_24h_pct)}">${fmtSigned(token.change_24h_pct)}</td><td class="${signedClass(token.change_7d_pct)}">${fmtSigned(token.change_7d_pct)}</td><td>${fmtUsd(token.volume_24h_usd)}</td></tr>`
    ).join("");
    const poolRows = pools.map((pool) =>
      `<tr><td>${esc(pool.name || "—")}</td><td>${esc(pool.dex_id || "—")}</td><td class="${signedClass(pool.change_h24_pct)}">${fmtSigned(pool.change_h24_pct)}</td><td>${fmtUsd(pool.reserve_usd)}</td></tr>`
    ).join("");

    setHtml(body, `<section class="detail-components"><h3>Score components</h3>${componentRows}</section>
      <div class="detail-stats"><span>CG volume: ${fmtUsd(item.cg_volume_usd)}</span><span>GT volume: ${fmtUsd(item.gt_volume_usd)}</span><span>Tokens: ${fmtNumber(item.token_count, 0)}</span><span>Pools: ${fmtNumber(item.pool_count, 0)}</span></div>
      <h3>Top tokens</h3><div class="table-scroll"><table><thead><tr><th>Token</th><th>24h</th><th>7d</th><th>Volume</th></tr></thead><tbody>${tokenRows || `<tr><td colspan="4">—</td></tr>`}</tbody></table></div>
      <h3>Top pools</h3><div class="table-scroll"><table><thead><tr><th>Pool</th><th>DEX</th><th>24h</th><th>Reserve</th></tr></thead><tbody>${poolRows || `<tr><td colspan="4">—</td></tr>`}</tbody></table></div>`);

    modal.hidden = false;
    const closeButton = modal.querySelector(".modal-close, [data-modal-close]");
    if (closeButton) closeButton.onclick = closeModal;
  };

  const renderSeries = (series) => {
    const chart = find("series-chart", "series-plot");
    const note = find("series-note");
    const legend = find("series-legend");
    const points = Array.isArray(series.points) ? series.points : [];

    if (!points.length) {
      setHtml(chart, "");
      setText(note, "No snapshots yet.");
      setHtml(legend, "");
      return;
    }

    const latest = points[points.length - 1];
    const ids = new Set();
    points.forEach((point) => {
      Object.keys(point.shares || {}).forEach((id) => ids.add(id));
    });

    const candidates = [...ids].map((id) => ({
      id,
      count: points.filter((point) => numeric((point.shares || {})[id]) !== null).length,
      latest: numeric((latest.shares || {})[id]) || 0
    })).filter((item) => item.count >= 2).sort((a, b) => b.latest - a.latest).slice(0, 6);

    const width = 800;
    const height = 280;
    const left = 48;
    const right = 18;
    const top = 18;
    const bottom = 34;
    const maxShare = Math.max(10, ...points.flatMap((point) =>
      Object.values(point.shares || {}).map((value) => numeric(value) || 0)
    ));
    const xAt = (index) => left + (points.length === 1 ? (width - left - right) / 2 : index * (width - left - right) / (points.length - 1));
    const yAt = (value) => height - bottom - (Math.max(0, value) / maxShare) * (height - top - bottom);

    const axes = `<line x1="${left}" y1="${height - bottom}" x2="${width - right}" y2="${height - bottom}" class="chart-axis"/><text x="${left - 8}" y="${top + 4}" text-anchor="end" class="chart-label">${fmtPct(maxShare, 0)}</text>`;
    let seriesMarkup = "";

    if (points.length === 1) {
      const point = points[0];
      const dots = [...ids].map((id, index) => {
        const value = numeric((point.shares || {})[id]);
        if (value === null) return "";
        const color = PALETTE[index % PALETTE.length];
        return `<circle cx="${xAt(0)}" cy="${yAt(value)}" r="5" fill="${color}"><title>${esc(id)}: ${fmtPct(value)}</title></circle>`;
      }).join("");
      seriesMarkup = dots;
      setText(note, "Series begins with the first snapshot; scheduled runs extend it — one point so far.");
    } else {
      seriesMarkup = candidates.map((item, index) => {
        const color = PALETTE[index % PALETTE.length];
        const coords = points.map((point, pointIndex) => {
          const value = numeric((point.shares || {})[item.id]);
          return value === null ? null : `${xAt(pointIndex)},${yAt(value)}`;
        }).filter(Boolean).join(" ");
        return `<polyline points="${coords}" fill="none" stroke="${color}" stroke-width="2.5"><title>${esc(item.id)}</title></polyline>`;
      }).join("");
      setText(note, candidates.length ? "" : "No narratives have at least two share observations yet.");
    }

    setHtml(chart, `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Narrative share history">${axes}${seriesMarkup}</svg>`);
    setHtml(legend, candidates.map((item, index) =>
      `<span class="legend-item"><span class="legend-chip" style="background:${PALETTE[index % PALETTE.length]}"></span>${esc(item.id)} ${fmtPct(item.latest)}</span>`
    ).join(""));
  };

  const renderLaunch = (report) => {
    const target = find("launch-velocity", "launch-list", "launch-bars");
    const rows = Array.isArray(report.launch_velocity) ? report.launch_velocity : [];
    setHtml(target, rows.map((item) => {
      const share = Math.max(0, Math.min(100, numeric(item.share_pct) || 0));
      const kind = String(item.kind || "default").toLowerCase().replace(/[^a-z0-9_-]/g, "");
      return `<div class="launch-row">
        <div class="launch-label"><strong>${esc(item.name || item.dex_id || "—")}</strong><span>${fmtNumber(item.new_pools, 0)} new · ${fmtPct(item.share_pct)} · ${fmtNumber(item.trending_pools, 0)} trending</span></div>
        <div class="launch-track"><div class="launch-fill kind-${esc(kind)}" style="width:${share}%"></div></div>
      </div>`;
    }).join(""));
  };

  const renderFindings = (report) => {
    const target = find("findings-list", "findings");
    const findings = Array.isArray(report.findings) ? report.findings : [];
    setHtml(target, findings.map((item) =>
      `<li><strong>${esc(item.claim || "—")}</strong> ${esc(item.evidence || "")} <span class="citation">${esc(item.citation || "")}</span></li>`
    ).join(""));
  };

  const renderCategories = (report) => {
    const body = tableBody("category-table-body", "category-body", "category-table");
    if (!body) return;
    const rows = Array.isArray(report.category_context) ? report.category_context : [];
    body.innerHTML = rows.map((item) =>
      `<tr><td>${esc(item.name || item.id || "—")}</td><td>${fmtUsd(item.market_cap_usd)}</td><td>${fmtUsd(item.volume_24h_usd)}</td><td class="${signedClass(item.change_24h_pct)}">${fmtSigned(item.change_24h_pct)}</td></tr>`
    ).join("") || `<tr><td colspan="4">No category context available.</td></tr>`;
  };

  const renderMethods = (report) => {
    const target = find("method-notes", "method-list");
    const notes = Array.isArray(report.method_notes) ? report.method_notes : [];
    setHtml(target, notes.map((note) => `<li>${esc(note)}</li>`).join(""));
  };

  const renderSources = (report) => {
    const body = tableBody("sources-table-body", "sources-body", "sources-table");
    if (!body) return;
    const sources = Array.isArray(report.citations) ? report.citations : [];
    body.innerHTML = sources.map((source) => {
      const url = safeUrl(source.url);
      const fetched = source.fetched_at ? new Date(source.fetched_at) : null;
      const fetchedText = fetched && !Number.isNaN(fetched.getTime()) ? fetched.toLocaleString() : "—";
      const urlCell = url ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(source.url)}</a>` : "—";
      return `<tr><td>${esc(source.name || "—")}</td><td>${fmtNumber(source.records, 0)}</td><td>${esc(fetchedText)}</td><td>${esc(source.mode || "—")}</td><td>${urlCell}</td></tr>`;
    }).join("") || `<tr><td colspan="5">No sources available.</td></tr>`;
  };

  const renderReport = (report, series) => {
    const generated = report.generated_at ? new Date(report.generated_at) : null;
    setText(find("generated-at"), generated && !Number.isNaN(generated.getTime())
      ? `Updated ${generated.toLocaleString()}`
      : "Updated —");
    setText(find("mode-badge"), report.mode || "—");
    setText(find("headline"), report.headline || "—");

    const totals = report.totals || {};
    const top = (Array.isArray(report.ranked) && report.ranked[0]) || null;
    const cards = [
      ["CG tokens", fmtNumber(totals.cg_tokens, 0)],
      ["GT pools", fmtNumber(totals.gt_pools, 0)],
      ["Combined volume", fmtUsd(totals.combined_volume_usd)],
      ["Top narrative", top ? `${top.name || top.id || "—"} · ${fmtNumber(top.rotation_score)}` : "—"]
    ];
    setHtml(find("totals-row"), cards.map(([label, value]) =>
      `<div class="stat-card"><span class="stat-label">${esc(label)}</span><strong class="stat-value">${esc(value)}</strong></div>`
    ).join(""));

    renderRing(report);
    renderRanked(report);
    renderSeries(series);
    renderLaunch(report);
    renderFindings(report);
    renderCategories(report);
    renderMethods(report);
    renderSources(report);
  };

  const showError = () => {
    const banner = find("error-banner");
    if (!banner) return;
    banner.textContent = "Could not load the latest report. Run `OFFLINE_RAW_DIR=data/raw python3 pipeline/run.py --once` then serve the project root.";
    banner.hidden = false;
  };

  document.addEventListener("click", (event) => {
    if (!modalElement || modalElement.hidden) return;
    if (event.target === modalElement || event.target.closest("[data-modal-close]")) closeModal();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeModal();
  });

  function renderDataQualityBanner(report) {
    if (!report.data_quality || report.data_quality === "full") return;

    const messages = {
      partial_cg_missing:
        "Partial data: CoinGecko was unavailable for this snapshot; scores use GeckoTerminal onchain pools only.",
      partial_gt_missing:
        "Partial data: GeckoTerminal was unavailable for this snapshot; scores use CoinGecko market data only.",
      empty: "No data sources were available for this snapshot."
    };
    const message = messages[report.data_quality];
    if (!message) return;

    const banner = document.createElement("div");
    banner.className = "data-warning";
    banner.setAttribute("role", "alert");
    banner.textContent = message;

    const container = document.querySelector("main") || document.body;
    container.insertBefore(banner, container.firstChild);
  }

  function renderShareCard(report) {
    const shareText = document.getElementById("share-text");
    const shareCopy = document.getElementById("share-copy");
    if (!shareText || !shareCopy) return;

    report = report || {};
    const generatedAt = String(report.generated_at || "Unknown");
    const date = generatedAt.split("T")[0];
    const quality = typeof report.data_quality === "string"
      ? report.data_quality
      : report.data_quality?.status || "";
    const ranked = Array.isArray(report.ranked) ? report.ranked.slice(0, 3) : [];
    const launch = Array.isArray(report.launch_velocity)
      ? report.launch_velocity[0]
      : null;
    const share = (item) => item.share_pct ?? item.share ?? "N/A";
    const lines = [];

    if (quality.startsWith("partial_")) {
      lines.push("Partial data snapshot — see dashboard note.");
    }

    lines.push(
      `Solana Narrative Rotation — ${date}`,
      String(report.headline || "Headline unavailable"),
      `Top narratives: ${ranked.length
        ? ranked.map((item, index) =>
          `${index + 1}. ${item.name ?? "Unknown"} ${item.rotation_score != null ? Number(item.rotation_score).toFixed(1) : "N/A"} (share ${item.volume_share_pct != null ? Number(item.volume_share_pct).toFixed(2) : "N/A"}%)`
        ).join(" · ")
        : "Unavailable"}`
    );

    if (launch) {
      lines.push(`Launch velocity: ${launch.name ?? "Unknown"} ${launch.share_pct != null ? Number(launch.share_pct).toFixed(1) : "N/A"}% of new pools`);
    }

    lines.push(
      `Sources: CoinGecko /coins/markets (solana-ecosystem) + GeckoTerminal Solana pools, fetched ${generatedAt}. Method: 13 narratives, score = 35% share + 30% momentum + 20% breadth + 15% inflow.`
    );

    const text = lines.join("\n");
    shareText.textContent = text;

    let resetTimer;
    shareCopy.textContent = "Copy summary";
    shareCopy.onclick = async () => {
      try {
        if (!navigator.clipboard?.writeText) {
          throw new Error("Clipboard unavailable");
        }
        await navigator.clipboard.writeText(text);
        clearTimeout(resetTimer);
        shareCopy.textContent = "Copied";
        resetTimer = setTimeout(() => {
          shareCopy.textContent = "Copy summary";
        }, 2000);
      } catch {
        const selection = window.getSelection();
        if (!selection) return;
        const range = document.createRange();
        range.selectNodeContents(shareText);
        selection.removeAllRanges();
        selection.addRange(range);
      }
    };
  }

  Promise.all([
    fetch("../data/report-latest.json").then((response) => {
      if (!response.ok) throw new Error("Report request failed");
      return response.json();
    }),
    fetch("../data/series.json")
      .then((response) => response.ok ? response.json() : { points: [] })
      .catch(() => ({ points: [] }))
  ]).then(([report, series]) => {
    const banner = find("error-banner");
    if (banner) banner.hidden = true;
    renderDataQualityBanner(report || {});
    renderShareCard(report || {});
    renderReport(report || {}, series || { points: [] });
  }).catch(showError);
})();
