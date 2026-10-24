"use strict";
// Arena tab: many bots in one Round 2 tournament (web/arena_backend.py -> round2/sim/arena.py).
// Relies on helpers from app.js ($, api, fmt, signed, css, draw, line, series, lineOptions, charts, PALETTE).
const A = { opts: null, picked: new Map(), group: {}, job: null, poll: null, run: null, scen: "overall", sel: new Set(),
            sortKey: "points", sortDir: -1, rec: null };
const A_PRODUCTS = ["A", "B", "C", "D", "E"];
const A_GROUP_ORDER = ["candidates/price", "candidates/risk", "candidates/info", "candidates/hyb", "candidates/other",
                       "strategies", "opponents", "kit", "uploaded"];
// column: [key, header, decimals, best (1 = max, -1 = min, 0 = none)]
const A_COLS = [["points", "points", 1, 1], ["pts_pnl", "pts PnL", 1, 1], ["pts_vol", "pts vol", 1, 1], ["pts_ord", "pts ord", 1, 1],
  ["eligible", "elig%", 0, 1], ["orders", "orders", 0, 1], ["notional", "notional", 0, 1], ["score", "score", 1, 1], ["mean", "mean", 1, 1], ["se", "±se", 1, 0], ["sd", "sd", 1, -1], ["p5", "p5", 1, 1],
  ["losing_pct", "lose%", 0, -1], ["win_pct", "win%", 0, 1], ["mean_rank", "rank", 2, -1], ["edge", "edge", 1, 1],
  ["inventory", "inv", 1, 0], ["exch", "exch", 1, 0], ["penalties", "pen", 2, -1], ["fees", "fees", 1, -1],
  ["units", "units", 0, 1], ["fills", "fills", 0, 1], ["edge_per_unit", "edge/u", 3, 1], ["toxic_units", "toxic u", 0, 0],
  ["toxic_pnl", "toxic PnL", 1, 1]];
const aNum = (x, d = 2) => fmt(x, d);

// ------------------------------------------------------------------ bot picker
async function aInit() {
  A.opts = await api("/api/arena/options");
  $("aFields").innerHTML = ['<option value="all">all</option>', ...A.opts.fields.map((f) => `<option${f === "mixed" ? " selected" : ""}>${f}</option>`)].join("");
  $("aToxic").innerHTML = ['<option value="all">all</option>', ...A.opts.toxic.map((t) => `<option${t === "clean" ? " selected" : ""}>${t}</option>`)].join("");
  for (const b of A.opts.bots) {
    if (b.path.endsWith("kalp_r2_v4.py") || b.folder === "candidates" || b.folder === "opponents") A.picked.set(b.path, "{}");
  }
  renderABots();
  aLoadRuns();
  aEstimate();
}

function aGroups() {
  if (!A.opts || !A.opts.bots) return [];
  const by = {};
  for (const b of A.opts.bots) (by[b.group] = by[b.group] || []).push(b);
  const order = [...A_GROUP_ORDER, ...Object.keys(by).filter((g) => !A_GROUP_ORDER.includes(g))];
  return order.filter((g) => by[g]).map((g) => [g, by[g]]);
}

function renderABots() {
  if (!A.opts || !A.opts.bots) return;
  const q = $("aSearch").value.trim().toLowerCase();
  const box = $("aBots");
  box.innerHTML = "";
  const btns = $("aGroupBtns");
  btns.innerHTML = "";
  for (const [g, list] of aGroups()) {
    const shown = list.filter((b) => !q || b.name.toLowerCase().includes(q) || g.includes(q));
    const n = list.filter((b) => A.picked.has(b.path)).length;
    const gb = document.createElement("button");
    gb.className = "ghost"; gb.style.cssText = "padding:2px 8px;font-size:11px"; gb.textContent = `${g.replace("candidates/", "")} ${n}/${list.length}`;
    gb.title = `toggle every bot in ${g}`;
    gb.onclick = () => { const all = list.every((b) => A.picked.has(b.path)); list.forEach((b) => all ? A.picked.delete(b.path) : A.picked.has(b.path) || A.picked.set(b.path, "{}")); renderABots(); aEstimate(); };
    btns.appendChild(gb);
    if (!shown.length) continue;
    const h = document.createElement("div");
    h.className = "grp"; h.innerHTML = `<span>${g}</span><span class="muted small">${n}/${list.length}</span>`;
    box.appendChild(h);
    for (const b of shown) {
      const on = A.picked.has(b.path);
      const row = document.createElement("div");
      row.className = "bot";
      const lab = document.createElement("label");
      const cb = document.createElement("input");
      cb.type = "checkbox"; cb.checked = on;
      cb.onchange = () => { cb.checked ? A.picked.set(b.path, A.picked.get(b.path) || "{}") : A.picked.delete(b.path); renderABots(); aEstimate(); };
      lab.appendChild(cb); lab.appendChild(document.createTextNode(b.name));
      row.appendChild(lab);
      if (on) {
        const p = document.createElement("input");
        p.type = "text"; p.value = A.picked.get(b.path); p.placeholder = 'params JSON, e.g. {"gamma": 1e-4}';
        p.oninput = () => A.picked.set(b.path, p.value);
        row.appendChild(p);
      }
      box.appendChild(row);
    }
  }
  $("aCount").textContent = `${A.picked.size} selected of ${A.opts.bots.length}`;
}

$("aSearch").oninput = renderABots;
$("aAll").onclick = () => { if (!A.opts || !A.opts.bots) return; A.opts.bots.forEach((b) => A.picked.has(b.path) || A.picked.set(b.path, "{}")); renderABots(); aEstimate(); };
$("aNone").onclick = () => { A.picked.clear(); renderABots(); aEstimate(); };
$("aUpload").onchange = async (e) => {
  const f = e.target.files[0]; if (!f) return;
  try {
    const { path } = await api("/api/arena/upload_bot", { name: f.name, text: await f.text() });
    A.opts = await api("/api/arena/options");
    A.picked.set(path, "{}");
    renderABots(); aEstimate();
  } catch (err) { alert("Upload failed: " + err.message); }
};

const aChosen = (id) => [...$(id).selectedOptions].map((o) => o.value);

function aScenarioCount() {
  let f = aChosen("aFields"), t = aChosen("aToxic");
  f = f.includes("all") ? (A.opts ? A.opts.fields.length : 1) : (f.length || 1);
  t = t.includes("all") ? (A.opts ? A.opts.toxic.length : 1) : (t.length || 1);
  return f * t;
}

function aEstimate() {
  if (!A.opts) return;
  const bots = A.picked.size, sc = aScenarioCount(), s = +$("aSessions").value || 0;
  const heats = $("aMode").value === "heats" ? Math.ceil(bots / Math.max(2, +$("aHeat").value || 8)) : 1;
  const tasks = sc * s * heats;
  $("aEstimate").textContent = `${bots} bots · ${sc} scenario${sc === 1 ? "" : "s"} · ${tasks.toLocaleString()} simulated sessions` +
    ($("aMode").value === "pit" && bots > 12 ? " · pit mode with >12 bots is slow and crowded; consider heats" : "");
}
["aMode", "aHeat", "aSessions", "aFields", "aToxic"].forEach((id) => $(id).addEventListener("change", aEstimate));
$("aSessions").addEventListener("input", aEstimate);

// ------------------------------------------------------------------ running
$("aRun").onclick = async () => {
  const bots = [];
  for (const [path, params] of A.picked) {
    try { JSON.parse(params || "{}"); } catch { return alert(`Params for ${path} must be valid JSON`); }
    bots.push({ path, params: params || "{}" });
  }
  if (!bots.length) return alert("Pick at least one bot.");
  const body = {
    bots, fields: aChosen("aFields").length ? aChosen("aFields") : ["mixed"], toxic: aChosen("aToxic").length ? aChosen("aToxic") : ["clean"],
    mode: $("aMode").value, heat_size: $("aHeat").value, sessions: $("aSessions").value, seed0: $("aSeed0").value, round_sessions: $("aRound").value,
    source: $("aSource").value, record: $("aRecord").value, rfqs: $("aRfqs").value, intervals: $("aIntervals").value,
    field_mult: $("aFieldMult").value, limit_offset: $("aLimit").value, name: $("aName").value,
  };
  try { const { id } = await api("/api/arena/run", body); aWatch(id); }
  catch (e) { $("aStatus").hidden = false; $("aStatus").textContent = "Could not start: " + e.message; }
};
$("aCancel").onclick = () => A.job && api(`/api/arena/run/${A.job}/cancel`, {});

function aWatch(id) {
  A.job = id; clearInterval(A.poll);
  $("aRun").disabled = true; $("aCancel").hidden = false; $("aResults").hidden = true; $("aProg").hidden = false;
  const t0 = Date.now();
  const tick = async () => {
    let j;
    try { j = await api("/api/arena/run/" + id); } catch { return; }
    $("aLog").textContent = (j.log || []).join("\n");
    $("aProg").max = j.total || 1; $("aProg").value = j.done || 0;
    $("aStatus").hidden = false;
    $("aStatus").textContent = j.status === "running"
      ? (j.total ? `Running ${j.name}: ${j.done}/${j.total} sessions (${Math.round(100 * j.done / j.total)}%) · ${Math.round((Date.now() - t0) / 1000)} s` : `Running ${j.name}: starting workers…`)
      : `${j.name}: ${j.status}`;
    if (j.status !== "running") {
      clearInterval(A.poll); $("aRun").disabled = false; $("aCancel").hidden = true; $("aProg").hidden = true;
      if (j.result) aShow(j);
      aLoadRuns();
    }
  };
  tick(); A.poll = setInterval(tick, 600);
}

async function aLoadRuns() {
  const list = await api("/api/arena/runs");
  $("aRuns").innerHTML = list.map((r) => `<li data-id="${r.id}" title="${r.name}"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${r.name}</span><span class="muted">${r.status === "running" ? `${r.done}/${r.total}…` : r.status}</span></li>`).join("") || '<li class="muted">none yet</li>';
  $("aRuns").querySelectorAll("li[data-id]").forEach((li) => li.onclick = () => aOpenRun(li.dataset.id));
}

async function aOpenRun(id) {
  const j = await api("/api/arena/run/" + id);
  $("aLog").textContent = (j.log || []).join("\n");
  if (j.status === "running") return aWatch(id);
  if (j.result) aShow(j); else { $("aResults").hidden = true; $("aStatus").hidden = false; $("aStatus").textContent = `${j.name}: ${j.status}, no result. See the run log.`; }
}

// ------------------------------------------------------------------ results
const aScenName = (s) => `${s.field} · ${s.toxic}`;
function aRows() {
  const r = A.run.result;
  return A.scen === "overall" ? r.overall : r.scenarios[+A.scen].leaderboard;
}

function aShow(j) {
  A.run = j; A.scen = "overall";
  const r = j.result;
  $("aStatus").hidden = true; $("aResults").hidden = false;
  $("aScen").innerHTML = '<option value="overall">Overall (all scenarios)</option>' + r.scenarios.map((s, i) => `<option value="${i}">${aScenName(s)}</option>`).join("");
  const c = r.config;
  $("aMeta").textContent = `${c.bots.length} bots · ${c.mode}${c.mode === "heats" ? ` (~${c.heat_size}/heat)` : ""} · ${c.sessions} sessions · ${c.source} · ${c.tasks} sims` +
    (c.failed_sessions ? ` · ${c.failed_sessions} FAILED (${(c.errors || [])[0] || ""})` : "");
  A.sel = new Set(r.overall.slice(0, 5).map((x) => x.label));
  A.rec = null;
  aRender();
  $("aRecSel").innerHTML = (j.recorded || []).map((x) => `<option value="${x.i}">${x.scenario.join(" · ")} · seed ${x.seed}</option>`).join("") || "<option value=''>none recorded</option>";
  $("aRecCard").hidden = !(j.recorded || []).length;
  if ((j.recorded || []).length) aLoadRec();
}

function aRender() {
  aBoard(); aBar(); aScatter(); aRank(); aDist(); aH2h();
}

function aBoard() {
  const rows = [...aRows()];
  const key = A.sortKey, dir = A.sortDir;
  rows.sort((a, b) => dir * ((a[key] ?? -1e18) - (b[key] ?? -1e18)));
  const best = {};
  for (const [k, , , dirBest] of A_COLS) {
    if (!dirBest) continue;
    const vals = rows.map((r) => r[k]).filter((v) => v !== null && v !== undefined);
    if (vals.length > 1) best[k] = dirBest > 0 ? Math.max(...vals) : Math.min(...vals);
  }
  let h = "<table><thead><tr><th>#</th><th>bot</th>" + A_COLS.map(([k, name]) => `<th class="sort ${k === key ? "on" : ""}" data-k="${k}">${name}${k === key ? (dir > 0 ? " ▲" : " ▼") : ""}</th>`).join("") + "<th>stop</th></tr></thead><tbody>";
  rows.forEach((r, i) => {
    h += `<tr class="click ${A.sel.has(r.label) ? "sel" : ""}" data-l="${r.label.replace(/"/g, "&quot;")}"><td>${i + 1}</td><td>${r.label}${r.stopped ? `<span class="badge" title="stopped in ${r.stopped} sessions">stopped</span>` : ""}</td>`;
    for (const [k, , d] of A_COLS) {
      const v = r[k];
      const cls = best[k] !== undefined && v === best[k] ? "best" : "";
      const txt = v === null || v === undefined ? "–" : (["score", "mean", "edge", "inventory", "exch", "toxic_pnl", "p5"].includes(k) ? signed(v, d) : aNum(v, d));
      h += `<td class="${cls}">${txt}</td>`;
    }
    h += `<td>${r.stopped || ""}</td></tr>`;
  });
  $("aBoard").innerHTML = h + "</tbody></table>";
  $("aBoard").querySelectorAll("th.sort").forEach((th) => th.onclick = () => {
    A.sortDir = A.sortKey === th.dataset.k ? -A.sortDir : (th.dataset.k === "mean_rank" || th.dataset.k === "sd" ? 1 : -1);
    A.sortKey = th.dataset.k; aBoard();
  });
  $("aBoard").querySelectorAll("tr[data-l]").forEach((tr) => tr.onclick = () => {
    const l = tr.dataset.l;
    A.sel.has(l) ? A.sel.delete(l) : A.sel.add(l);
    aBoard(); aRank(); aDist(); if (A.rec) aRenderRec();
  });
}

const aErrBars = {
  id: "aErrBars",
  afterDatasetsDraw(chart, _args, opt) {
    const rows = opt && opt.rows; if (!rows) return;
    const { ctx, scales, chartArea: ca } = chart, meta = chart.getDatasetMeta(0), x = scales.x;
    ctx.save();
    ctx.beginPath(); ctx.rect(ca.left, ca.top, ca.right - ca.left, ca.bottom - ca.top); ctx.clip();
    meta.data.forEach((bar, i) => {
      const r = rows[i]; if (!r) return;
      const y = bar.y, h = Math.max(4, bar.height * 0.35);
      const seg = (a, b, color, w) => { ctx.strokeStyle = color; ctx.lineWidth = w; ctx.beginPath(); ctx.moveTo(x.getPixelForValue(a), y); ctx.lineTo(x.getPixelForValue(b), y); ctx.stroke(); };
      const cap = (v, color) => { const px = x.getPixelForValue(v); ctx.strokeStyle = color; ctx.lineWidth = 1.2; ctx.beginPath(); ctx.moveTo(px, y - h); ctx.lineTo(px, y + h); ctx.stroke(); };
      if (opt.whisker) { seg(r.p5, r.mean + r.sd, css("--muted"), 1); cap(r.p5, css("--muted")); cap(r.mean + r.sd, css("--muted")); }
      if (opt.se) { seg(r.mean - r.se, r.mean + r.se, css("--text"), 2.2); }
    });
    ctx.restore();
  },
};

function aBar() {
  const metric = $("aMetric").value, top = +$("aTop").value;
  const asc = metric === "mean_rank";
  const rows = [...aRows()].sort((a, b) => (asc ? 1 : -1) * ((a[metric] ?? -1e18) - (b[metric] ?? -1e18))).slice(0, top);
  $("aBarBox").style.height = Math.max(240, 24 * rows.length + 70) + "px";
  if (charts.chABar) charts.chABar.destroy();
  const text = css("--muted");
  charts.chABar = new Chart($("chABar"), {
    type: "bar", plugins: [aErrBars],
    data: { labels: rows.map((r) => r.label), datasets: [{ data: rows.map((r) => r[metric]),
      backgroundColor: rows.map((r) => (A.sel.has(r.label) ? css("--accent") : css("--accent") + "88")), borderWidth: 0 }] },
    options: { indexAxis: "y", animation: false, responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false }, aErrBars: { rows: (metric === "mean" || metric === "score") ? rows : null, whisker: true, se: metric === "mean" },
        tooltip: { callbacks: { label: (c) => { const r = rows[c.dataIndex]; return [`${metric}: ${aNum(r[metric], 2)}`, `mean ${aNum(r.mean, 1)} ± ${aNum(r.se, 1)} · sd ${aNum(r.sd, 1)} · p5 ${aNum(r.p5, 1)}`, `lose ${aNum(r.losing_pct, 0)}% · win ${aNum(r.win_pct, 0)}% · rank ${aNum(r.mean_rank, 2)}`]; } } } },
      scales: { x: { ticks: { color: text }, grid: { color: css("--grid") } }, y: { ticks: { color: text, autoSkip: false }, grid: { display: false } } } },
  });
  charts.chABar.config._noRange = true;
}

const aLabelPlugin = {
  id: "aLabels",
  afterDatasetsDraw(chart, _a, opt) {
    const pts = opt && opt.points; if (!pts) return;
    const { ctx } = chart; ctx.save(); ctx.fillStyle = css("--text"); ctx.font = "10px system-ui";
    chart.getDatasetMeta(0).data.forEach((el, i) => { if (opt.show.has(pts[i].label)) ctx.fillText(pts[i].label, el.x + 7, el.y - 5); });
    ctx.restore();
  },
};

function aScatter() {
  const rows = aRows();
  if (charts.chAScatter) charts.chAScatter.destroy();
  const text = css("--muted");
  const top5 = new Set([...rows].sort((a, b) => b.score - a.score).slice(0, 5).map((r) => r.label));
  const show = new Set([...top5, ...A.sel]);
  charts.chAScatter = new Chart($("chAScatter"), {
    type: "bubble", plugins: [aLabelPlugin],
    data: { datasets: [{ data: rows.map((r) => ({ x: r.sd, y: r.mean, r: 3 + r.losing_pct / 7 })),
      backgroundColor: rows.map((r) => (A.sel.has(r.label) ? css("--accent") : PALETTE[1] + "88")), borderColor: css("--muted") }] },
    options: { animation: false, responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false }, aLabels: { points: rows, show },
        tooltip: { callbacks: { label: (c) => { const r = rows[c.dataIndex]; return `${r.label}: mean ${aNum(r.mean, 1)}, sd ${aNum(r.sd, 1)}, lose ${aNum(r.losing_pct, 0)}%`; } } } },
      scales: { x: { title: { display: true, text: "sd of session PnL (risk)", color: text }, ticks: { color: text }, grid: { color: css("--grid") } },
                y: { title: { display: true, text: "mean PnL per session", color: text }, ticks: { color: text }, grid: { color: css("--grid") } } } },
  });
  charts.chAScatter.config._noRange = true;
}

function aRank() {
  const r = A.run.result;
  if (charts.chARank) charts.chARank.destroy();
  const text = css("--muted");
  const labels = r.scenarios.map(aScenName);
  const bots = [...A.sel].slice(0, 12);
  const sets = bots.map((b, i) => ({ label: b, borderColor: PALETTE[i % PALETTE.length], backgroundColor: PALETTE[i % PALETTE.length], borderWidth: 2, pointRadius: 4, tension: 0,
    data: r.scenarios.map((s) => { const row = s.leaderboard.find((x) => x.label === b); return row ? row.mean_rank : null; }) }));
  charts.chARank = new Chart($("chARank"), { type: "line", data: { labels, datasets: sets },
    options: { animation: false, responsive: true, maintainAspectRatio: false, plugins: { legend: { labels: { color: text, boxWidth: 12 } } },
      scales: { x: { ticks: { color: text }, grid: { color: css("--grid") } }, y: { reverse: true, title: { display: true, text: "mean rank (1 = best)", color: text }, ticks: { color: text }, grid: { color: css("--grid") } } } } });
  charts.chARank.config._noRange = true;
}

function aDist() {
  const r = A.run.result;
  if (charts.chADist) charts.chADist.destroy();
  const text = css("--muted");
  const lists = {};
  const take = (s) => { for (const [lab, v] of Object.entries(s.pnl)) (lists[lab] = lists[lab] || []).push(...v); };
  if (A.scen === "overall") r.scenarios.forEach(take); else take(r.scenarios[+A.scen]);
  const bots = [...A.sel].filter((b) => lists[b] && lists[b].length).slice(0, 8);
  const all = bots.flatMap((b) => lists[b]);
  if (!all.length) { charts.chADist = new Chart($("chADist"), { type: "line", data: { labels: [], datasets: [] }, options: { animation: false } }); return; }
  const lo = Math.min(...all), hi = Math.max(...all), nb = 24, w = (hi - lo) / nb || 1;
  const labels = [...Array(nb).keys()].map((i) => Math.round(lo + (i + 0.5) * w));
  const sets = bots.map((b, i) => {
    const c = new Array(nb).fill(0);
    lists[b].forEach((v) => { c[Math.min(nb - 1, Math.floor((v - lo) / w))]++; });
    return { label: b, data: c.map((n) => n / lists[b].length), borderColor: PALETTE[i % PALETTE.length], backgroundColor: PALETTE[i % PALETTE.length] + "22", fill: true, borderWidth: 2, pointRadius: 0, tension: 0.3 };
  });
  charts.chADist = new Chart($("chADist"), { type: "line", data: { labels, datasets: sets },
    options: { animation: false, responsive: true, maintainAspectRatio: false, plugins: { legend: { labels: { color: text, boxWidth: 12 } } },
      scales: { x: { title: { display: true, text: "session PnL", color: text }, ticks: { color: text, maxTicksLimit: 12 }, grid: { color: css("--grid") } }, y: { ticks: { color: text }, grid: { color: css("--grid") } } } } });
  charts.chADist.config._noRange = true;
}

function aH2h() {
  const r = A.run.result, n = +$("aH2hN").value;
  const labs = [...r.overall].sort((a, b) => b.score - a.score).slice(0, n).map((x) => x.label);
  const hh = r.head_to_head;
  let h = '<table><tr><th></th>' + labs.map((l) => `<th class="rot"><div>${l}</div></th>`).join("") + "<th>avg</th></tr>";
  for (const a of labs) {
    h += `<tr><td style="text-align:left">${a}</td>`;
    let s = 0, c = 0;
    for (const b of labs) {
      const v = a === b ? null : (hh[a] || {})[b];
      if (v === null || v === undefined) { h += "<td>–</td>"; continue; }
      s += v; c++;
      const hue = Math.round(120 * v);
      h += `<td style="background:hsla(${hue},65%,45%,${0.15 + 0.5 * Math.abs(v - 0.5) * 2});font-weight:${v > 0.6 || v < 0.4 ? 600 : 400}" title="${a} beats ${b} in ${Math.round(100 * v)}% of shared sessions">${Math.round(100 * v)}</td>`;
    }
    h += `<td>${c ? Math.round(100 * s / c) : "–"}</td></tr>`;
  }
  $("aH2h").innerHTML = h + "</table>";
}

$("aScen").onchange = () => { A.scen = $("aScen").value; aRender(); };
$("aMetric").onchange = aBar;
$("aTop").onchange = aBar;
$("aH2hN").onchange = aH2h;

// ------------------------------------------------------------------ recorded sessions
async function aLoadRec() {
  const i = $("aRecSel").value;
  if (i === "" || !A.run) return;
  try { A.rec = await api(`/api/arena/run/${A.run.id}/recorded?i=${i}`); } catch { A.rec = null; return; }
  const prev = $("aRecBot").value;
  $("aRecBot").innerHTML = A.rec.bots.map((b) => `<option>${b.replace(/</g, "&lt;")}</option>`).join("");
  const pick = A.rec.bots.includes(prev) ? prev : ([...A.sel].find((b) => A.rec.bots.includes(b)) || A.rec.bots[0]);
  $("aRecBot").value = pick;
  aRenderRec();
}

function aRenderRec() {
  const s = A.rec; if (!s) return;
  const me = $("aRecBot").value, prod = $("aRecProd").value;
  let bots = s.bots.filter((b) => A.sel.has(b));
  if (!bots.includes(me)) bots = [me, ...bots];
  if (bots.length < 2) bots = [...new Set([me, ...s.bots.slice(0, 5)])];
  draw("chAPnl", "line", bots.map((b, i) => line(b, series(s.pv, s.pnl[b]), PALETTE[i % PALETTE.length], { borderWidth: b === me ? 2.8 : 1.3 })));
  const pos = s.pos[me] || {}, x0 = s.pv[0], x1 = s.pv[s.pv.length - 1], lim = s.limits[prod];
  const hline = (label, y, dash) => line(label, [{ x: x0, y }, { x: x1, y }], css("--bad"), { borderDash: dash, borderWidth: 1 });
  draw("chAInv", "line", [
    ...A_PRODUCTS.map((p, i) => line(p, series(s.pv, pos[p] || []), PALETTE[i % PALETTE.length], { stepped: true, borderWidth: p === prod ? 2.6 : 1.1 })),
    hline(`${prod} end limit`, lim.end, [6, 4]), hline("", -lim.end, [6, 4]),
    hline(`${prod} interval limit`, lim.interval, [2, 3]), hline("", -lim.interval, [2, 3]),
  ], { top: { plugins: { ...lineOptions().plugins, legend: { labels: { color: css("--muted"), boxWidth: 12, filter: (it) => it.text !== "" } } } } });
}
$("aRecSel").onchange = aLoadRec;
$("aRecBot").onchange = $("aRecProd").onchange = aRenderRec;

aInit().then(() => {
  // Deep link: #arena/<run id>
  const [tab, id] = location.hash.slice(1).split("/");
  if (tab === "arena" && id) aOpenRun(id);
}).catch((e) => { $("aStatus").textContent = "Could not load the Arena: " + e.message; });
