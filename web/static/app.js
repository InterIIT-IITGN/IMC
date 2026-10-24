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
  const keep = { dsData: $("dsData").value, dsRules: $("dsRules").value };
  $("dsData").innerHTML = opts(files.data, (f) => `${f.folder}/${f.name}`);
  $("dsRules").innerHTML = opts(files.rules, (f) => `${f.folder}/${f.name}`);
  for (const [id, v] of Object.entries({ ...keep, ...select })) if (v && [...$(id).options].some((o) => o.value === v)) $(id).value = v;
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

<<<<<<< HEAD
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
=======
$("dsData").onchange = $("dsRules").onchange = loadDataset;
>>>>>>> main
$("dsNorm").onchange = renderDataset;
$("dsUpload").onchange = async (e) => {
  const f = e.target.files[0]; if (!f) return;
  const res = await api("/api/upload_csv", { name: f.name, text: await f.text() });
  await loadFiles({ dsData: res.path, dsRules: res.path });
  loadDataset();
};

// ---------------------------------------------------------------- start
(async () => {
  await loadFiles();
  await loadDataset();
})();
