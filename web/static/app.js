function autoSelectRules(dataVal, rulesElemId) {
  const elem = $(rulesElemId);
  if (!elem || !dataVal) return;
  const options = [...elem.options].map((o) => o.value);
  if (dataVal.includes("r2") || dataVal.includes("round2")) {
    const match = options.find((o) => o.includes("r2") || o.includes("round2"));
    if (match) elem.value = match;
  } else if (dataVal.includes("demo")) {
    const match = options.find((o) => o.includes("demo"));
    if (match) elem.value = match;
  }
}

"use strict";
const $ = (id) => document.getElementById(id);
const PALETTE = ["#2557d6", "#e0662b", "#2a9d6f", "#b6419a", "#c9a227", "#16a3b8", "#8a5cf6", "#d6455d"];
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const fmt = (x, d = 2) => (x === null || x === undefined || Number.isNaN(x)) ? "–" : Number(x).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });
const signed = (x, d = 2) => `<span class="${x > 0 ? "pos" : x < 0 ? "neg" : ""}">${x > 0 ? "+" : ""}${fmt(x, d)}</span>`;

async function api(path, body) {
  const res = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

// ---------------------------------------------------------------- charts with a shared tick range
if (window.ChartZoom) Chart.register(window.ChartZoom);
const charts = {};
const range = { min: null, max: null };

function setRange(min, max, source) {
  range.min = min; range.max = max;
  $("rangeFrom").value = min == null ? "" : Math.round(min);
  $("rangeTo").value = max == null ? "" : Math.round(max);
  for (const [id, ch] of Object.entries(charts)) {
    if (ch === source || !ch.options.scales.x || ch.config._noRange) continue;
    ch.options.scales.x.min = min ?? undefined;
    ch.options.scales.x.max = max ?? undefined;
    ch.update("none");
  }
}

function lineOptions(extra = {}) {
  const text = css("--muted"), grid = css("--grid");
  return {
    animation: false, responsive: true, maintainAspectRatio: false, parsing: false, normalized: true,
    interaction: { mode: "nearest", axis: "x", intersect: false },
    elements: { point: { radius: 0, hoverRadius: 4 }, line: { borderWidth: 1.5, tension: 0 } },
    plugins: {
      legend: { labels: { color: text, boxWidth: 12 } },
      tooltip: { callbacks: { title: (items) => `tick ${items[0].parsed.x}` } },
      zoom: {
        zoom: { drag: { enabled: true, backgroundColor: "rgba(37,87,214,.15)" }, mode: "x",
                onZoomComplete: ({ chart }) => setRange(chart.scales.x.min, chart.scales.x.max, chart) },
        pan: { enabled: true, mode: "x", modifierKey: "shift",
               onPanComplete: ({ chart }) => setRange(chart.scales.x.min, chart.scales.x.max, chart) },
      },
    },
    scales: {
      x: { type: "linear", min: range.min ?? undefined, max: range.max ?? undefined,
           title: { display: true, text: "tick (price_version)", color: text }, ticks: { color: text, maxTicksLimit: 14 }, grid: { color: grid } },
      y: { ticks: { color: text }, grid: { color: grid }, ...(extra.y || {}) },
    },
    ...extra.top,
  };
}

function draw(id, type, datasets, extra = {}, noRange = false) {
  if (charts[id]) charts[id].destroy();
  const cfg = { type, data: { datasets }, options: lineOptions(extra) };
  if (noRange) { cfg._noRange = true; delete cfg.options.scales.x.min; delete cfg.options.scales.x.max; }
  charts[id] = new Chart($(id), cfg);
}

const series = (xs, ys) => xs.map((x, i) => ({ x, y: ys[i] }));
const line = (label, data, color, extra = {}) => ({ label, data, borderColor: color, backgroundColor: color, ...extra });

$("rangeFrom").onchange = $("rangeTo").onchange = () => {
  const a = $("rangeFrom").value, b = $("rangeTo").value;
  setRange(a === "" ? null : +a, b === "" ? null : +b);
};
$("rangeReset").onclick = () => setRange(null, null);

// ---------------------------------------------------------------- tabs
document.querySelectorAll(".tab").forEach((btn) => btn.onclick = () => {
  document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b === btn));
  document.querySelectorAll(".tabpane").forEach((p) => p.classList.toggle("active", p.id === "tab-" + btn.dataset.tab));
  // Charts drawn while hidden have no size; redraw the visible ones.
  Object.values(charts).forEach((c) => c.resize());
});

// ---------------------------------------------------------------- files
let files = { data: [], rules: [], strategies: [] };
const opts = (list, label = (x) => x.name) => list.map((f) => `<option value="${f.path || f}">${label(f)}</option>`).join("");

async function loadFiles(select = {}) {
  files = await api("/api/files");
  const keep = { dsData: $("dsData").value, dsRules: $("dsRules").value, btData: $("btData").value, btRules: $("btRules").value, btStrategy: $("btStrategy").value };
  const dataHtml = opts(files.data, (f) => `${f.folder}/${f.name}`), rulesHtml = opts(files.rules, (f) => `${f.folder}/${f.name}`);
  $("dsData").innerHTML = $("btData").innerHTML = $("arenaData").innerHTML = dataHtml;
  $("dsRules").innerHTML = $("btRules").innerHTML = $("arenaRules").innerHTML = rulesHtml;
  const oppKeep = $("btOppBot").value;
  $("btOppBot").innerHTML = '<option value="">example dealer (random markup)</option>' + opts(files.strategies, (s) => s);
  if ([...$("btOppBot").options].some((o) => o.value === oppKeep)) $("btOppBot").value = oppKeep;
  $("btStrategy").innerHTML = (uploaded ? `<option value="__upload__">uploaded: ${uploaded.name}</option>` : "") + opts(files.strategies, (s) => s);
  for (const [id, v] of Object.entries({ ...keep, ...select })) if (v && [...$(id).options].some((o) => o.value === v)) $(id).value = v;
  if (!select.btData) { $("btData").value = $("dsData").value; $("btRules").value = $("dsRules").value; $("arenaData").value = $("dsData").value; $("arenaRules").value = $("dsRules").value; }
  if (typeof renderArenaSlots === "function") renderArenaSlots();
  if (typeof refreshSimFiles === "function") refreshSimFiles(dataHtml, rulesHtml);
}

// ---------------------------------------------------------------- dataset tab
let ds = null;
async function loadDataset() {
  if (!$("dsData").value) return;
  const q = new URLSearchParams({ data: $("dsData").value, rules: $("dsRules").value || "" });
  try { ds = await api("/api/dataset?" + q); } catch (e) { $("dsInfo").textContent = "Error: " + e.message; return; }
  $("dsInfo").textContent = `${ds.ticks.length} ticks · ${ds.interval[ds.interval.length - 1]} intervals · products ${ds.products.join(", ")}`;
  renderDataset();
}

function renderDataset() {
  if (!ds) return;
  const norm = $("dsNorm").checked;
  const color = (i) => PALETTE[i % PALETTE.length];
  draw("chPrices", "line", ds.products.map((p, i) => {
    const base = ds.prices[p][0];
    return line(p, series(ds.ticks, ds.prices[p].map((v) => norm ? v / base * 100 : v)), color(i));
  }));
  const res = Object.entries(ds.residuals);
  $("residCard").hidden = res.length === 0;
  if (res.length) draw("chResid", "line", res.map(([p, r], i) => line(`${p} − (${r.formula})`, series(ds.ticks, r.values), color(i))));
  const xs = ds.ticks.slice(1);
  draw("chMoves", "line", ds.products.map((p, i) => line(p, series(xs, ds.returns[p]), color(i), { borderWidth: 1 })));
  const W = 20;
  draw("chVol", "line", ds.products.map((p, i) => {
    const r = ds.returns[p], out = [];
    for (let k = W; k <= r.length; k++) {
      const w = r.slice(k - W, k), m = w.reduce((a, b) => a + b, 0) / W;
      out.push({ x: xs[k - 1], y: Math.sqrt(w.reduce((a, b) => a + (b - m) ** 2, 0) / W) });
    }
    return line(p, out, color(i));
  }));
  // Histogram in standard deviations, so products with different price scales share one axis.
  const bins = 31, lim = 4;
  const labels = [...Array(bins).keys()].map((b) => (-lim + (b + .5) * 2 * lim / bins).toFixed(1));
  const hist = ds.products.map((p, i) => {
    const r = ds.returns[p], sd = Math.sqrt(r.reduce((a, b) => a + b * b, 0) / r.length) || 1, c = new Array(bins).fill(0);
    r.forEach((v) => { const b = Math.floor((v / sd + lim) / (2 * lim) * bins); if (b >= 0 && b < bins) c[b]++; });
    return { label: `${p} (σ=${sd.toFixed(3)})`, data: c.map((n) => n / r.length), backgroundColor: color(i) + "99" };
  });
  if (charts.chHist) charts.chHist.destroy();
  charts.chHist = new Chart($("chHist"), { type: "bar", data: { labels, datasets: hist },
    options: { animation: false, responsive: true, maintainAspectRatio: false,
      plugins: { legend: { labels: { color: css("--muted") } } },
      scales: { x: { title: { display: true, text: "tick move in σ", color: css("--muted") }, ticks: { color: css("--muted"), maxTicksLimit: 9 } },
                y: { ticks: { color: css("--muted") }, grid: { color: css("--grid") } } } } });
  charts.chHist.config._noRange = true;

  let t = "<table><tr><th></th><th>start</th><th>end</th><th>min</th><th>max</th><th>σ / tick</th><th>σ / interval</th><th>σ log-ret %</th><th>lag-1 autocorr</th></tr>";
  for (const p of ds.products) {
    const s = ds.stats[p];
    t += `<tr><td>${p}</td><td>${fmt(s.start)}</td><td>${fmt(s.end)}</td><td>${fmt(s.min)}</td><td>${fmt(s.max)}</td><td>${fmt(s.abs_move_per_tick, 4)}</td><td>${fmt(s.abs_move_per_interval, 3)}</td><td>${fmt(s.vol_per_tick_pct, 4)}</td><td>${fmt(s.autocorr_lag1, 3)}</td></tr>`;
  }
  $("dsStats").innerHTML = t + "</table>";
  if (ds.correlation) {
    const c = ds.correlation;
    $("dsCorr").innerHTML = "<h4>Correlation of tick returns</h4><table><tr><th></th>" + c.products.map((p) => `<th>${p}</th>`).join("") + "</tr>" +
      c.matrix.map((row, i) => `<tr><td>${c.products[i]}</td>${row.map((v) => `<td>${v.toFixed(3)}</td>`).join("")}</tr>`).join("") + "</table>";
  } else $("dsCorr").innerHTML = "";
  const rules = Object.entries(ds.rules);
  if (rules.length) $("dsCorr").innerHTML += "<h4>Settlement rules</h4><table>" + rules.map(([p, f]) => `<tr><td>${p}</td><td>${f}</td></tr>`).join("") + "</table>";
}

$("dsData").onchange = () => {
  autoSelectRules($("dsData").value, "dsRules");
  $("btData").value = $("dsData").value;
  $("btRules").value = $("dsRules").value;
  $("arenaData").value = $("dsData").value;
  $("arenaRules").value = $("dsRules").value;
  const sData = $("simData"), sRules = $("simRules");
  if (sData) sData.value = $("dsData").value;
  if (sRules) sRules.value = $("dsRules").value;
  loadDataset();
};
$("dsRules").onchange = () => {
  $("btRules").value = $("dsRules").value;
  $("arenaRules").value = $("dsRules").value;
  const sRules = $("simRules");
  if (sRules) sRules.value = $("dsRules").value;
  loadDataset();
};
$("btData").onchange = () => {
  autoSelectRules($("btData").value, "btRules");
};
$("arenaData").onchange = () => {
  autoSelectRules($("arenaData").value, "arenaRules");
};
$("dsNorm").onchange = renderDataset;
$("dsUpload").onchange = async (e) => {
  const f = e.target.files[0]; if (!f) return;
  const res = await api("/api/upload_csv", { name: f.name, text: await f.text() });
  await loadFiles({ dsData: res.path, dsRules: res.path });
  loadDataset();
};

// ---------------------------------------------------------------- backtest
let uploaded = null, currentJob = null, poll = null, runs = {}, viewSeed = null, viewDealer = "dealer_1", viewProduct = null;

$("btUpload").onchange = async (e) => {
  const f = e.target.files[0]; if (!f) return;
  uploaded = { name: f.name.replace(/\.py$/, ""), source: await f.text() };
  $("btUploaded").textContent = `Loaded ${f.name} (${uploaded.source.length} chars); saved to web/uploads/ when you run it.`;
  await loadFiles({ btStrategy: "__upload__" });
};

$("btRandomize").onclick = () => {
  // Generate 1 to 3 random seeds between 1 and 999
  const numSeeds = Math.random() > 0.4 ? 3 : 1;
  const seeds = Array.from({ length: numSeeds }, () => Math.floor(Math.random() * 950) + 10);
  $("btSeeds").value = seeds.join(", ");

  // Pick a random start row between 0 and 800 in multiples of 40
  const maxRow = 800;
  const step = 40;
  const startRow = Math.floor(Math.random() * (maxRow / step)) * step;
  $("btStart").value = startRow;
};

$("btRun").onclick = async () => {
  const body = {
    name: uploaded && $("btStrategy").value === "__upload__" ? uploaded.name : $("btStrategy").value.split("/").pop().replace(/\.py$/, ""),
    params: $("btParams").value.trim() || "{}", data: $("btData").value, rules: $("btRules").value,
    seeds: $("btSeeds").value, opponents: $("btOpp").value, intervals: $("btIntervals").value,
    interval: $("btInterval").value, start_row: $("btStart").value, rfqs: $("btRfqs").value,
    opp_edges: `${$("btOppLow").value},${$("btOppHigh").value}`, opp_bot: $("btOppBot").value,
    fast: $("btFast") ? $("btFast").checked : true,
  };
  if ($("btStrategy").value === "__upload__") body.source = uploaded.source; else body.strategy = $("btStrategy").value;
  try { JSON.parse(body.params); } catch { return alert("Parameters must be valid JSON"); }
  try {
    const { id } = await api("/api/run", body);
    watch(id);
  } catch (e) { $("btStatus").textContent = "Could not start: " + e.message; }
};
$("btCancel").onclick = () => currentJob && api(`/api/run/${currentJob}/cancel`, {});

function watch(id) {
  currentJob = id; clearInterval(poll); runs = {};
  $("btResults").hidden = true; $("btRun").disabled = true; $("btCancel").hidden = false; $("logBox").open = true;
  const tick = async () => {
    const j = await api("/api/run/" + id);
    $("btLog").textContent = j.log.join("\n"); $("btLog").scrollTop = 1e9;
    $("btStatus").hidden = false;
    $("btStatus").textContent = j.status === "running" ? `Running ${j.name}: ${j.seeds.length}/${j.total_seeds} seeds finished…` : `${j.name}: ${j.status}`;
    if (j.status !== "running") {
      clearInterval(poll); $("btRun").disabled = false; $("btCancel").hidden = true;
      if (j.seeds.length) await showRun(id, j.seeds);
      else $("btStatus").textContent = `${j.name}: no session finished. Read the run log below (pre-flight errors appear there).`;
      loadRuns();
    }
  };
  tick(); poll = setInterval(tick, 300);
}

async function showRun(id, seeds) {
  runs = {};
  for (const s of seeds) runs[s] = await api(`/api/run/${id}/seed/${s}`);
  viewSeed = seeds[0];
  $("btStatus").hidden = true; $("btResults").hidden = false;
  $("btSeedSel").innerHTML = seeds.map((s) => `<option>${s}</option>`).join("");
  $("btSeedSel").value = viewSeed;
  renderSeedTable(seeds);
  renderRun();
}

function mine(a) { return a.summary.dealers.find((d) => d.dealer === a.me); }

function renderSeedTable(seeds) {
  $("seedCard").hidden = seeds.length < 2;
  if (seeds.length < 2) return;
  const rows = seeds.map((s) => ({ s, d: mine(runs[s]), a: runs[s] }));
  const avg = (f) => rows.reduce((a, r) => a + f(r), 0) / rows.length;
  $("seedTable").innerHTML = "<table><tr><th>seed</th><th>PnL</th><th>rank</th><th>customer trades</th><th>RFQs won</th><th>avg markup</th><th>fees</th><th>penalties</th></tr>" +
    rows.map((r) => `<tr class="click" data-seed="${r.s}"><td>${r.s}</td><td>${signed(r.d.pnl, 4)}</td><td>${r.d.rank}/${r.a.summary.dealers.length}</td><td>${r.d.customer_trades}</td><td>${r.a.summary.rfq_won}/${r.a.summary.rfq_total}</td><td>${fmt(r.a.summary.avg_edge, 4)}</td><td>${fmt(r.d.fees, 3)}</td><td>${fmt(r.d.penalties, 2)}</td></tr>`).join("") +
    `<tr><td><b>mean</b></td><td>${signed(avg((r) => r.d.pnl), 4)}</td><td></td><td>${fmt(avg((r) => r.d.customer_trades), 1)}</td><td></td><td></td><td>${fmt(avg((r) => r.d.fees), 3)}</td><td>${fmt(avg((r) => r.d.penalties), 2)}</td></tr></table>`;
  document.querySelectorAll("#seedTable tr.click").forEach((tr) => tr.onclick = () => { viewSeed = +tr.dataset.seed; $("btSeedSel").value = viewSeed; renderRun(); });
}

$("btSeedSel").onchange = () => { viewSeed = +$("btSeedSel").value; renderRun(); };
$("btDealer").onchange = () => { viewDealer = $("btDealer").value; renderRun(); };
$("btProduct").onchange = () => { viewProduct = $("btProduct").value; renderRun(); };

function renderRun() {
  const a = runs[viewSeed]; if (!a) return;
  const dealers = Object.keys(a.dealers);
  if (!dealers.includes(viewDealer)) viewDealer = a.me;
  $("btDealer").innerHTML = dealers.map((d) => `<option>${d}</option>`).join(""); $("btDealer").value = viewDealer;
  if (!a.products.includes(viewProduct)) viewProduct = a.products[0];
  $("btProduct").innerHTML = a.products.map((p) => `<option>${p}</option>`).join(""); $("btProduct").value = viewProduct;

  const S = a.summary, me = mine(a), d = a.dealers[viewDealer], ticks = a.series.ticks;
  const stat = (k, v) => `<div class="stat"><div class="k">${k}</div><div class="v">${v}</div></div>`;
  const vd = S.dealers.find((x) => x.dealer === viewDealer);
  $("btCards").innerHTML = stat("Final PnL", signed(vd.pnl, 4)) + stat("Rank", `${vd.rank} / ${S.dealers.length}`) +
    stat("Customer trades", vd.customer_trades) + stat("Exchange trades", vd.exchange_trades) +
    stat("Customer notional", fmt(vd.customer_notional, 0)) + stat("Fees", fmt(vd.fees, 3)) + stat("Penalties", fmt(vd.penalties, 2)) +
    stat("RFQs won (you)", `${S.rfq_won} / ${S.rfq_total}`) + stat("Avg markup (you)", fmt(S.avg_edge, 4)) +
    stat("Final positions", Object.entries(vd.positions).map(([p, v]) => `${p} ${v}`).join(", ") || "flat");

  // PnL for every dealer; the viewed one is thick.
  draw("chPnl", "line", dealers.map((n, i) => line(n, series(ticks, a.dealers[n].pnl), n === viewDealer ? PALETTE[0] : PALETTE[(i + 3) % PALETTE.length],
    { borderWidth: n === viewDealer ? 3 : 1.2, borderDash: n === viewDealer ? [] : [4, 3] })));

  // Prices with the viewed dealer's fills.
  const fills = a.fills[viewDealer].filter((f) => f.product === viewProduct);
  const pts = (src, side) => fills.filter((f) => f.source === src && f.side === side).map((f) => ({ x: f.tick, y: f.price, f }));
  const marker = (label, data, color, style, rot, size) => ({ type: "scatter", label, data, pointStyle: style, pointRotation: rot, pointRadius: size, pointHoverRadius: size + 2, backgroundColor: color, borderColor: color, showLine: false });
  draw("chFills", "line", [
    line(viewProduct + " exchange price", series(ticks, a.series.prices[viewProduct]), css("--muted"), { borderWidth: 1.2 }),
    marker("customer: you bought", pts("customer", "BUY"), "#14804a", "rectRot", 0, 7),
    marker("customer: you sold", pts("customer", "SELL"), "#c0392b", "rectRot", 0, 7),
    marker("exchange buy", pts("exchange", "BUY"), "#14804a", "triangle", 0, 6),
    marker("exchange sell", pts("exchange", "SELL"), "#c0392b", "triangle", 180, 6),
  ], { top: { plugins: { ...lineOptions().plugins, tooltip: { callbacks: {
    title: (items) => `tick ${items[0].parsed.x}`,
    label: (c) => c.raw.f ? `${c.dataset.label}: ${c.raw.f.qty} @ ${c.raw.f.price}` : `${c.dataset.label}: ${c.parsed.y}` } } } } });

  // Inventory with limits for the chosen product.
  const lim = a.limits[viewProduct], last = ticks[ticks.length - 1];
  draw("chInv", "line", [
    ...a.products.map((p, i) => line(p + " position", series(ticks, d.pos[p]), PALETTE[i % PALETTE.length], { stepped: true, borderWidth: p === viewProduct ? 2.5 : 1.2 })),
    line(viewProduct + " max long", [{ x: ticks[0], y: lim.max_long }, { x: last, y: lim.max_long }], css("--bad"), { borderDash: [6, 4], borderWidth: 1 }),
    line(viewProduct + " max short", [{ x: ticks[0], y: -lim.max_short }, { x: last, y: -lim.max_short }], css("--bad"), { borderDash: [6, 4], borderWidth: 1 }),
  ]);

  draw("chCosts", "line", [line("fees", series(ticks, d.fees), PALETTE[1], { stepped: true }), line("penalties", series(ticks, d.penalties), PALETTE[7], { stepped: true })]);

  const cust = fills.length ? a.fills[viewDealer].filter((f) => f.source === "customer" && f.edge !== undefined) : [];
  draw("chEdge", "scatter", [{ label: "markup", data: cust.map((f) => ({ x: f.tick, y: f.edge })), backgroundColor: PALETTE[0], pointRadius: 4 }]);

  $("btBoard").innerHTML = "<table><tr><th>#</th><th>dealer</th><th>PnL</th><th>cust</th><th>exch</th><th>fees</th></tr>" + S.dealers.map((x) =>
    `<tr class="click ${x.dealer === viewDealer ? "sel" : ""}" data-d="${x.dealer}"><td>${x.rank}</td><td>${x.dealer}${x.dealer === a.me ? " (you)" : ""}</td><td>${signed(x.pnl, 4)}</td><td>${x.customer_trades}</td><td>${x.exchange_trades}</td><td>${fmt(x.fees, 3)}</td></tr>`).join("") + "</table>";
  document.querySelectorAll("#btBoard tr.click").forEach((tr) => tr.onclick = () => { viewDealer = tr.dataset.d; renderRun(); });

  const r = a.rfqs, won = r.filter((x) => x.winner === viewDealer), exp = r.filter((x) => x.status === "expired");
  $("btRfqSummary").innerHTML = `<table><tr><td>RFQs seen</td><td>${r.length}</td></tr><tr><td>won by ${viewDealer}</td><td>${won.length} (${fmt(100 * won.length / (r.length || 1), 0)}%)</td></tr>
    <tr><td>won by others</td><td>${r.length - won.length - exp.length}</td></tr><tr><td>expired (no acceptable quote)</td><td>${exp.length}</td></tr>
    <tr><td>penalty events</td><td>${a.penalties[viewDealer].length}</td></tr><tr><td>total markup earned</td><td>${viewDealer === a.me ? signed(S.total_edge, 4) : "–"}</td></tr></table>`;

  const f = a.fills[viewDealer];
  $("btTrades").innerHTML = "<table><tr><th>tick</th><th>interval</th><th>source</th><th>product</th><th>side</th><th>qty</th><th>price</th><th>ref price</th><th>markup</th><th>fee</th></tr>" +
    f.map((x) => `<tr><td>${x.tick}</td><td>${x.interval}</td><td>${x.source}</td><td>${x.product}</td><td>${x.side}</td><td>${x.qty}</td><td>${fmt(x.price, 2)}</td><td>${fmt(x.ref, 4)}</td><td>${x.edge === undefined ? "–" : signed(x.edge, 4)}</td><td>${fmt(x.fee, 3)}</td></tr>`).join("") + "</table>";
  $("btRfqTable").innerHTML = "<table><tr><th>order</th><th>interval</th><th>product</th><th>customer</th><th>qty</th><th>status</th><th>winner</th><th>winning price</th><th>ref price</th><th>vs ref</th></tr>" +
    r.map((x) => `<tr><td>${x.order_id}</td><td>${x.interval_id}</td><td>${x.product_id}</td><td>${x.side || ""}</td><td>${x.quantity}</td><td>${x.status}</td><td>${x.winner === viewDealer ? "<b>" + x.winner + "</b>" : x.winner || "–"}</td><td>${fmt(x.price, 2)}</td><td>${fmt(x.ref, 4)}</td><td>${x.price && x.ref ? fmt(x.price - x.ref, 3) : "–"}</td></tr>`).join("") + "</table>";
}

// ---------------------------------------------------------------- arena
const ARENA_MAX_BOTS = 40;
const ARENA_BASE_COLORS = ["#2557d6", "#e0662b", "#2a9d6f", "#b6419a", "#c9a227"];
// Beyond the base palette, spread hues with the golden angle so any number of bots stay distinguishable.
const arenaColor = (i) => i < ARENA_BASE_COLORS.length ? ARENA_BASE_COLORS[i]
  : `hsl(${Math.round((i * 137.508) % 360)}, 62%, 48%)`;
const arenaFill = (i) => i < ARENA_BASE_COLORS.length ? ARENA_BASE_COLORS[i] + "bb"
  : `hsla(${Math.round((i * 137.508) % 360)}, 62%, 48%, 0.73)`;
let arenaSlots = [{}, {}];   // [{strategy, name, source}, ...]
let arenaJob = null, arenaPoll = null;

function renderArenaSlots() {
  const container = $("arenaSlots");
  container.innerHTML = "";
  arenaSlots.forEach((slot, i) => {
    const wrap = document.createElement("div");
    wrap.style.cssText = "margin-bottom:8px";

    const lbl = document.createElement("div");
    lbl.style.cssText = "font-size:12px;color:var(--muted);margin-bottom:3px";
    lbl.textContent = `Bot ${i + 1}`;

    const row = document.createElement("div");
    row.style.cssText = "display:flex;gap:6px;align-items:center";

    const sel = document.createElement("select");
    sel.className = "arena-bot-sel";
    sel.style.cssText = "flex:1;min-width:0";
    const uploadOpt = slot.source ? `<option value="__upload_${i}__">⬆ ${slot.name}</option>` : "";
    sel.innerHTML = uploadOpt + opts(files.strategies, (s) => s);
    if (slot.source) sel.value = `__upload_${i}__`;
    else if (slot.strategy) [...sel.options].some((o) => o.value === slot.strategy) && (sel.value = slot.strategy);
    sel.onchange = () => {
      if (!sel.value.startsWith("__upload_")) arenaSlots[i] = { strategy: sel.value };
    };

    const upLbl = document.createElement("label");
    upLbl.className = "btn ghost";
    upLbl.style.cssText = "font-size:11px;padding:4px 8px;white-space:nowrap;cursor:pointer";
    upLbl.textContent = "Upload";
    const fileIn = document.createElement("input");
    fileIn.type = "file"; fileIn.accept = ".py"; fileIn.hidden = true;
    fileIn.onchange = async (e) => {
      const f = e.target.files[0]; if (!f) return;
      arenaSlots[i] = { name: f.name.replace(/\.py$/, ""), source: await f.text() };
      renderArenaSlots();
    };
    upLbl.appendChild(fileIn);

    row.appendChild(sel);
    row.appendChild(upLbl);
    if (arenaSlots.length > 2) {
      const rm = document.createElement("button");
      rm.className = "ghost"; rm.textContent = "×";
      rm.style.cssText = "padding:4px 8px;font-size:13px";
      rm.onclick = () => { arenaSlots.splice(i, 1); renderArenaSlots(); };
      row.appendChild(rm);
    }
    wrap.appendChild(lbl); wrap.appendChild(row);
    container.appendChild(wrap);
  });
}

$("arenaAddBot").onclick = () => {
  if (arenaSlots.length < ARENA_MAX_BOTS) { arenaSlots.push({}); renderArenaSlots(); }
};

function randomizeArena() {
  const numSeeds = Math.max(1, Math.min(50, parseInt($("arenaRandSeedCount").value) || 3));
  const numRows = Math.max(1, Math.min(50, parseInt($("arenaRandRowCount").value) || 10));

  // 1. Generate unique random seeds between 10 and 999
  const seedSet = new Set();
  while (seedSet.size < numSeeds) {
    seedSet.add(Math.floor(Math.random() * 950) + 10);
  }
  const seeds = Array.from(seedSet).sort((a, b) => a - b);
  $("arenaSeeds").value = seeds.join(", ");

  // 2. Generate unique random start rows between 0 and 960 in steps of 20
  const maxRow = 960;
  const step = 20;
  const pool = [];
  for (let r = 0; r <= maxRow; r += step) pool.push(r);
  for (let i = pool.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [pool[i], pool[j]] = [pool[j], pool[i]];
  }
  const rows = pool.slice(0, Math.min(numRows, pool.length)).sort((a, b) => a - b);
  $("arenaRows").value = rows.join(", ");
}

$("arenaRandomize").onclick = () => randomizeArena();
$("arenaRandSeedCount").onchange = () => randomizeArena();
$("arenaRandRowCount").onchange = () => randomizeArena();

$("arenaRun").onclick = async () => {
  const sels = [...$("arenaSlots").querySelectorAll(".arena-bot-sel")];
  const bots = arenaSlots.map((slot, i) => {
    if (slot.source) return { name: slot.name, source: slot.source };
    const v = sels[i] ? sels[i].value : (slot.strategy || "");
    return v.startsWith("__upload_") ? null : { strategy: v };
  });
  if (bots.some((b) => !b)) return alert("Each bot slot needs a strategy selected or a file uploaded.");
  let params; try { params = JSON.parse($("arenaParams").value.trim() || "{}"); } catch { return alert("Params must be valid JSON"); }
  const body = { bots, params, data: $("arenaData").value, rules: $("arenaRules").value,
    seeds: $("arenaSeeds").value, rows: $("arenaRows").value,
    intervals: $("arenaIntervals").value, interval: $("arenaInterval").value, rfqs: $("arenaRfqs").value,
    fast: $("arenaFast") ? $("arenaFast").checked : true };
  try {
    const { id } = await api("/api/arena", body);
    watchArena(id);
  } catch (e) { $("arenaStatus").textContent = "Could not start: " + e.message; }
};

$("arenaCancel").onclick = () => arenaJob && api(`/api/arena/${arenaJob}/cancel`, {});

function watchArena(id) {
  arenaJob = id; clearInterval(arenaPoll);
  $("arenaResults").hidden = true; $("arenaRun").disabled = true;
  $("arenaCancel").hidden = false; $("arenaLogBox").open = true;
  const tick = async () => {
    const j = await api("/api/arena/" + id);
    $("arenaLog").textContent = (j.log || []).join("\n"); $("arenaLog").scrollTop = 1e9;
    $("arenaStatus").hidden = false; $("arenaStatus").className = "card muted";
    $("arenaStatus").textContent = j.status === "running"
      ? `Running: ${j.done} / ${j.total} sessions complete…`
      : `${j.status}  ·  ${j.done} / ${j.total} sessions`;
    if (j.done > 0) renderArenaResults(j);
    if (j.status !== "running") {
      clearInterval(arenaPoll); $("arenaRun").disabled = false; $("arenaCancel").hidden = true;
      loadArenaRuns();
    }
  };
  tick(); arenaPoll = setInterval(tick, 400);
}

function renderArenaResults(j) {
  const botNames = (j.bots || []).map((b) => b.replace(/\\/g, "/").split("/").pop().replace(/\.py$/, ""));
  const n = botNames.length;
  const { stats = {}, pnl_series = {} } = j;
  const order = [...Array(n).keys()].sort((a, b) => (stats[String(b)]?.mean_pnl || -Infinity) - (stats[String(a)]?.mean_pnl || -Infinity));

  $("arenaResults").hidden = false;

  // Stat cards for leading bot
  const bi = order[0], s0 = stats[String(bi)] || {};
  const pnlStr = s0.n ? (s0.mean_pnl >= 0 ? "+" : "") + (s0.mean_pnl || 0).toFixed(3) : "–";
  $("arenaCards").innerHTML = [
    ["Leading bot", botNames[bi] || "–"],
    ["Sessions run", j.done || 0],
    ["Mean PnL", `<span class="${(s0.mean_pnl || 0) >= 0 ? "pos" : "neg"}">${pnlStr}</span>`],
    ["Win rate", s0.n ? (s0.win_rate * 100).toFixed(0) + "%" : "–"],
    ["Mean cust. orders", s0.n ? fmt(s0.mean_cust, 1) : "–"],
  ].map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v">${v}</div></div>`).join("");

  // Leaderboard table
  const th = ["#", "Bot", "N", "Mean PnL", "±SE", "Median", "Min", "Max", "Win%", "Avg rank", "Cust", "Notional", "Edge", "Fees", "Pen"];
  $("arenaTable").innerHTML = "<table><thead><tr>" + th.map((h) => `<th>${h}</th>`).join("") + "</tr></thead><tbody>" +
    order.map((i, rank) => {
      const s = stats[String(i)] || { n: 0 };
      const p = s.mean_pnl;
      return `<tr${rank === 0 ? ' class="sel"' : ""}><td>${rank + 1}</td><td>${botNames[i]}</td>
        <td>${s.n || 0}</td>
        <td>${s.n ? `<span class="${p >= 0 ? "pos" : "neg"}">${p >= 0 ? "+" : ""}${fmt(p, 3)}</span>` : "–"}</td>
        <td>${s.n ? fmt(s.se_pnl, 3) : "–"}</td>
        <td>${s.n ? signed(s.median_pnl, 2) : "–"}</td>
        <td>${s.n ? signed(s.min_pnl, 1) : "–"}</td>
        <td>${s.n ? signed(s.max_pnl, 1) : "–"}</td>
        <td>${s.n ? (s.win_rate * 100).toFixed(0) + "%" : "–"}</td>
        <td>${s.n ? fmt(s.mean_rank, 2) : "–"}</td>
        <td>${s.n ? fmt(s.mean_cust, 1) : "–"}</td>
        <td>${s.n && s.mean_notional != null ? fmt(s.mean_notional, 0) : "–"}</td>
        <td>${s.n ? `<span class="${(s.mean_edge || 0) >= 0 ? "pos" : "neg"}">${(s.mean_edge || 0) >= 0 ? "+" : ""}${fmt(s.mean_edge, 3)}</span>` : "–"}</td>
        <td>${s.n ? fmt(s.mean_fees, 3) : "–"}</td>
        <td>${s.n ? fmt(s.mean_pen, 3) : "–"}</td></tr>`;
    }).join("") + "</tbody></table>";

  // PnL per session — scatter+line
  draw("chArenaPnl", "line",
    [...Array(n).keys()].map((i) => {
      const pts = (pnl_series[String(i)] || []).map((v, xi) => ({ x: xi + 1, y: v }));
      return { label: botNames[i], data: pts, borderColor: arenaColor(i),
               backgroundColor: arenaColor(i),
               pointRadius: 4, pointHoverRadius: 6, borderWidth: 1.5, tension: 0 };
    }),
    { top: { plugins: { ...lineOptions().plugins,
        tooltip: { callbacks: { title: (items) => `Session ${items[0].parsed.x}`,
                                label: (c) => `${c.dataset.label}: ${c.parsed.y >= 0 ? "+" : ""}${c.parsed.y.toFixed(3)}` } } } },
      y: { title: { display: true, text: "PnL", color: css("--muted") } } },
    true);

  // Mean PnL bar chart
  if (charts.chArenaMean) charts.chArenaMean.destroy();
  charts.chArenaMean = new Chart($("chArenaMean"), {
    type: "bar",
    data: {
      labels: order.map((i) => botNames[i]),
      datasets: [{
        label: "Mean PnL",
        data: order.map((i) => stats[String(i)]?.mean_pnl || 0),
        backgroundColor: order.map((i) => arenaFill(i)),
        borderColor: order.map((i) => arenaColor(i)),
        borderWidth: 1.5,
      }],
    },
    options: {
      animation: false, responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (c) => {
          const i = order[c.dataIndex]; const s = stats[String(i)] || {};
          return s.n ? [`Mean: ${s.mean_pnl >= 0 ? "+" : ""}${(s.mean_pnl || 0).toFixed(3)}`,
                        `±SE ${(s.se_pnl || 0).toFixed(3)}`,
                        `Range: [${(s.min_pnl || 0).toFixed(1)}, ${(s.max_pnl || 0).toFixed(1)}]`] : ["–"];
        } } },
      },
      scales: {
        x: { ticks: { color: css("--muted") }, grid: { color: css("--grid") } },
        y: { ticks: { color: css("--muted") }, grid: { color: css("--grid") },
             title: { display: true, text: "PnL", color: css("--muted") } },
      },
    },
  });
  charts.chArenaMean.config._noRange = true;

  // Win rate bar + avg rank line (dual y-axis)
  if (charts.chArenaWin) charts.chArenaWin.destroy();
  charts.chArenaWin = new Chart($("chArenaWin"), {
    type: "bar",
    data: {
      labels: order.map((i) => botNames[i]),
      datasets: [
        { label: "Win rate %", yAxisID: "y",
          data: order.map((i) => ((stats[String(i)]?.win_rate || 0) * 100)),
          backgroundColor: order.map((i) => arenaFill(i)),
          borderColor: order.map((i) => arenaColor(i)), borderWidth: 1.5 },
        { label: "Avg rank", yAxisID: "y2", type: "line",
          data: order.map((i) => stats[String(i)]?.mean_rank || 0),
          borderColor: css("--muted"), backgroundColor: "transparent",
          borderWidth: 2, pointRadius: 5, pointHoverRadius: 7, tension: 0 },
      ],
    },
    options: {
      animation: false, responsive: true, maintainAspectRatio: false,
      plugins: { legend: { labels: { color: css("--muted") } } },
      scales: {
        x: { ticks: { color: css("--muted") }, grid: { color: css("--grid") } },
        y: { min: 0, max: 100, ticks: { color: css("--muted") }, grid: { color: css("--grid") },
             title: { display: true, text: "Win rate %", color: css("--muted") } },
        y2: { position: "right", reverse: true, min: 1,
              ticks: { color: css("--muted") }, grid: { display: false },
              title: { display: true, text: "Avg rank (lower = better)", color: css("--muted") } },
      },
    },
  });
  charts.chArenaWin.config._noRange = true;

  // Customer volume / orders bars (the scored totals) + per-session volume
  const barChart = (id, key, label, digits) => {
    if (charts[id]) charts[id].destroy();
    charts[id] = new Chart($(id), {
      type: "bar",
      data: {
        labels: botNames,
        datasets: [{ label,
          data: botNames.map((_, i) => stats[String(i)]?.[key] || 0),
          backgroundColor: botNames.map((_, i) => arenaFill(i)),
          borderColor: botNames.map((_, i) => arenaColor(i)), borderWidth: 1.5 }],
      },
      options: {
        animation: false, responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: false },
          tooltip: { callbacks: { label: (c) => `${label}: ${fmt(c.parsed.y, digits)}` } } },
        scales: {
          x: { ticks: { color: css("--muted") }, grid: { color: css("--grid") } },
          y: { beginAtZero: true, ticks: { color: css("--muted") }, grid: { color: css("--grid") },
               title: { display: true, text: label, color: css("--muted") } },
        },
      },
    });
    charts[id].config._noRange = true;
  };
  barChart("chArenaVol", "total_notional", "Total customer notional", 0);
  barChart("chArenaOrd", "total_cust", "Total customer orders filled", 0);

  const notionalSeries = j.notional_series || {};
  draw("chArenaVolSess", "line",
    [...Array(n).keys()].map((i) => ({
      label: botNames[i], data: (notionalSeries[String(i)] || []).map((v, xi) => ({ x: xi + 1, y: v })),
      borderColor: arenaColor(i), backgroundColor: arenaColor(i),
      pointRadius: 4, pointHoverRadius: 6, borderWidth: 1.5, tension: 0 })),
    { top: { plugins: { ...lineOptions().plugins,
        tooltip: { callbacks: { title: (items) => `Session ${items[0].parsed.x}`,
                                label: (c) => `${c.dataset.label}: ${fmt(c.parsed.y, 0)}` } } } },
      y: { title: { display: true, text: "Customer notional", color: css("--muted") } } },
    true);
}

async function loadArenaRuns() {
  const list = await api("/api/arenas");
  $("arenaRuns").innerHTML = list.map((r) => {
    const prog = r.status === "running" ? `${r.done}/${r.total}…` : `${r.status} · ${r.done} sessions`;
    return `<li data-id="${r.id}"><span>${r.name}</span><span class="muted">${prog}</span></li>`;
  }).join("") || '<li class="muted">none yet</li>';
  $("arenaRuns").querySelectorAll("li[data-id]").forEach((li) => li.onclick = async () => {
    const j = await api("/api/arena/" + li.dataset.id);
    if (!j) return;
    arenaJob = li.dataset.id;
    $("arenaLog").textContent = (j.log || []).join("\n");
    if (j.status === "running") { watchArena(li.dataset.id); return; }
    if (j.done > 0) renderArenaResults(j);
    else { $("arenaResults").hidden = true; $("arenaStatus").textContent = `${j.status} – no sessions finished.`; }
  });
}

async function loadRuns() {
  const list = await api("/api/runs");
  $("btRuns").innerHTML = list.map((r) => `<li data-id="${r.id}"><span>${r.name}</span><span class="muted">${r.status} · ${r.seeds.length} seed${r.seeds.length === 1 ? "" : "s"}</span></li>`).join("") || '<li class="muted">none yet</li>';
  $("btRuns").querySelectorAll("li[data-id]").forEach((li) => li.onclick = async () => {
    const j = await api("/api/run/" + li.dataset.id);
    currentJob = li.dataset.id; $("btLog").textContent = j.log.join("\n");
    if (j.status === "running") return watch(li.dataset.id);
    if (j.seeds.length) await showRun(li.dataset.id, j.seeds);
    else { $("btResults").hidden = true; $("btStatus").hidden = false; $("btStatus").textContent = `${j.name}: ${j.status}, no finished sessions. See the run log.`; }
  });
}

// ---------------------------------------------------------------- start
(async () => {
  await loadFiles();
  await loadDataset();
  loadRuns();
  renderArenaSlots();
  loadArenaRuns();
  // Deep link: #backtest or #backtest/<run id>
  const [tab, id] = location.hash.slice(1).split("/");
  if (tab === "backtest") {
    document.querySelector('.tab[data-tab="backtest"]').click();
    if (id) { const j = await api("/api/run/" + id); if (j.seeds.length) await showRun(id, j.seeds); }
  }
})();
