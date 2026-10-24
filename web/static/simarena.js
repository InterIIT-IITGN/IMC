"use strict";
// sim-arena tab: your bot against a field of placeholder rivals (strategies/sim_arena/).
// Relies on helpers from app.js ($, api, fmt, signed, css, files, Chart).
const SIM_ME_COLOR = "#e0662b", SIM_FIELD_COLOR = "#8b95a7";
let simUpload = null, simJob = null, simPoll = null, simField = [];
const simCharts = {};

function refreshSimFiles(dataHtml, rulesHtml) {
  const keep = { d: $("simData").value, r: $("simRules").value, m: $("simMe").value };
  $("simData").innerHTML = dataHtml; $("simRules").innerHTML = rulesHtml;
  $("simData").value = keep.d || $("dsData").value;
  $("simRules").value = keep.r || $("dsRules").value;
  const mine = files.strategies.filter((s) => !s.includes("/sim_arena/"));
  $("simMe").innerHTML = (simUpload ? `<option value="__upload__">uploaded: ${simUpload.name}</option>` : "") +
    mine.map((s) => `<option value="${s}">${s}</option>`).join("");
  if (keep.m && [...$("simMe").options].some((o) => o.value === keep.m)) $("simMe").value = keep.m;
}

async function loadSimField() {
  simField = await api("/api/simfield");
  $("simField").innerHTML = simField.map((f) =>
    `<label><input type="checkbox" class="simf" value="${f.id}" checked><span><b>${f.id}</b><br><span class="persona">${f.persona}</span></span></label>`).join("")
    || '<span class="muted small">No bots found in strategies/sim_arena/.</span>';
  $("simField").querySelectorAll(".simf").forEach((c) => c.onchange = updateSimCount);
  updateSimCount();
}
const simChosen = () => [...$("simField").querySelectorAll(".simf:checked")].map((c) => c.value);
function updateSimCount() { $("simFieldCount").textContent = `(${simChosen().length} of ${simField.length} + you)`; }
$("simAll").onclick = (e) => { e.preventDefault(); $("simField").querySelectorAll(".simf").forEach((c) => c.checked = true); updateSimCount(); };
$("simNone").onclick = (e) => { e.preventDefault(); $("simField").querySelectorAll(".simf").forEach((c) => c.checked = false); updateSimCount(); };

$("simUpload").onchange = async (e) => {
  const f = e.target.files[0]; if (!f) return;
  simUpload = { name: f.name.replace(/\.py$/, ""), source: await f.text() };
  $("simUploaded").textContent = "Uploaded: " + f.name;
  refreshSimFiles($("simData").innerHTML, $("simRules").innerHTML);
  $("simMe").value = "__upload__";
};

function simRandomize() {
  const ns = Math.max(1, Math.min(50, parseInt($("simRandSeedCount").value) || 3));
  const nr = Math.max(1, Math.min(50, parseInt($("simRandRowCount").value) || 10));
  $("simSeeds").value = Array.from({ length: ns }, () => 1 + Math.floor(Math.random() * 9999)).join(", ");
  $("simRows").value = Array.from({ length: nr }, () => Math.floor(Math.random() * 900)).sort((a, b) => a - b).join(", ");
}
$("simRandomize").onclick = simRandomize;
$("simData").onchange = () => { if (typeof autoSelectRules === "function") autoSelectRules($("simData").value, "simRules"); };

$("simRun").onclick = async () => {
  let params; try { params = JSON.parse($("simParams").value.trim() || "{}"); } catch { return alert("Params must be valid JSON"); }
  const me = $("simMe").value === "__upload__" && simUpload ? { name: simUpload.name, source: simUpload.source } : { strategy: $("simMe").value };
  if (!me.source && !me.strategy) return alert("Choose or upload your bot");
  const field = simChosen();
  if (!field.length) return alert("Pick at least one rival");
  const body = { me, field, params, data: $("simData").value, rules: $("simRules").value,
    seeds: $("simSeeds").value, rows: $("simRows").value, intervals: $("simIntervals").value,
    interval: 1, rfqs: $("simRfqs").value, fast: $("simFast").checked };
  try { const { id } = await api("/api/simarena", body); watchSim(id); }
  catch (e) { $("simStatus").textContent = "Could not start: " + e.message; }
};
$("simCancel").onclick = () => simJob && api(`/api/arena/${simJob}/cancel`, {});

function watchSim(id) {
  simJob = id; clearInterval(simPoll);
  $("simResults").hidden = true; $("simRun").disabled = true; $("simCancel").hidden = false;
  const tick = async () => {
    const j = await api("/api/arena/" + id);
    $("simLog").textContent = (j.log || []).join("\n"); $("simLog").scrollTop = 1e9;
    $("simStatus").hidden = false; $("simStatus").className = "card muted";
    $("simStatus").textContent = j.status === "running" ? `Running: ${j.done} / ${j.total} sessions complete…`
      : `${j.status}  ·  ${j.done} / ${j.total} sessions`;
    if (j.done > 0) renderSim(j);
    if (j.status !== "running") { clearInterval(simPoll); $("simRun").disabled = false; $("simCancel").hidden = true; loadSimRuns(); }
  };
  tick(); simPoll = setInterval(tick, 400);
}

const quantile = (sorted, q) => {
  if (!sorted.length) return NaN;
  const pos = (sorted.length - 1) * q, lo = Math.floor(pos), hi = Math.ceil(pos);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
};
const ordinal = (n) => n + (n % 100 >= 11 && n % 100 <= 13 ? "th" : ["th", "st", "nd", "rd"][n % 10] || "th");

function renderSim(j) {
  const labels = j.labels || (j.bots || []).map((b) => b.split(/[\\/]/).pop().replace(/\.py$/, ""));
  const n = labels.length, stats = j.stats || {}, pnl = j.pnl_series || {};
  const nSess = (pnl["0"] || []).length;
  const order = [...Array(n).keys()].sort((a, b) => (stats[b]?.mean_pnl ?? -Infinity) - (stats[a]?.mean_pnl ?? -Infinity));
  const myPos = order.indexOf(0) + 1, me = stats["0"] || {};
  $("simResults").hidden = false;

  // Rank of my bot in each session (1 = best) and the field's spread, from the PnL series.
  const ranks = [], band = [];
  for (let s = 0; s < nSess; s++) {
    const mine = pnl["0"][s], others = [];
    for (let i = 1; i < n; i++) if (pnl[i] && pnl[i][s] !== undefined) others.push(pnl[i][s]);
    ranks.push(1 + others.filter((x) => x > mine).length);
    others.sort((a, b) => a - b);
    band.push([quantile(others, 0.1), quantile(others, 0.5), quantile(others, 0.9)]);
  }
  const fieldMean = n > 1 ? order.filter((i) => i !== 0).reduce((a, i) => a + (stats[i]?.mean_pnl || 0), 0) / (n - 1) : 0;
  const wins = ranks.filter((r) => r === 1).length, top3 = ranks.filter((r) => r <= 3).length;
  const mp = me.mean_pnl || 0;
  $("simCards").innerHTML = [
    ["Overall rank (mean PnL)", `${ordinal(myPos)} of ${n}`],
    ["Mean PnL", `<span class="${mp >= 0 ? "pos" : "neg"}">${mp >= 0 ? "+" : ""}${fmt(mp, 2)}</span> ±${fmt(me.se_pnl, 2)}`],
    ["Field mean PnL", fmt(fieldMean, 2)],
    ["Avg session rank", me.n ? fmt(me.mean_rank, 2) : "–"],
    ["Sessions won / top 3", `${wins} / ${top3} of ${nSess}`],
    ["Mean cust. orders", me.n ? fmt(me.mean_cust, 1) : "–"],
  ].map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v">${v}</div></div>`).join("");

  const th = ["#", "Bot", "Mean PnL", "±SE", "Median", "Win%", "Avg rank", "Cust", "Notional", "Edge", "Fees", "Pen"];
  $("simTable").innerHTML = "<table><thead><tr>" + th.map((h) => `<th>${h}</th>`).join("") + "</tr></thead><tbody>" +
    order.map((i, r) => {
      const s = stats[i] || { n: 0 };
      if (!s.n) return `<tr><td>${r + 1}</td><td>${labels[i]}</td><td colspan="10">–</td></tr>`;
      return `<tr${i === 0 ? ' class="me"' : ""}><td>${r + 1}</td><td>${i === 0 ? "▶ " : ""}${labels[i]}</td>
        <td>${signed(s.mean_pnl, 2)}</td><td>${fmt(s.se_pnl, 2)}</td><td>${signed(s.median_pnl, 2)}</td>
        <td>${(s.win_rate * 100).toFixed(0)}%</td><td>${fmt(s.mean_rank, 2)}</td><td>${fmt(s.mean_cust, 1)}</td>
        <td>${fmt(s.mean_notional, 0)}</td><td>${signed(s.mean_edge || 0, 2)}</td><td>${fmt(s.mean_fees, 2)}</td><td>${fmt(s.mean_pen, 2)}</td></tr>`;
    }).join("") + "</tbody></table>";

  const axis = (extra = {}) => ({ ticks: { color: css("--muted") }, grid: { color: css("--grid") }, ...extra });
  const make = (id, cfg) => { if (simCharts[id]) simCharts[id].destroy(); simCharts[id] = new Chart($(id), cfg); simCharts[id].config._noRange = true; };
  const base = { responsive: true, maintainAspectRatio: false, animation: false, plugins: { legend: { display: false } } };

  make("chSimMean", { type: "bar", data: { labels: order.map((i) => labels[i]),
    datasets: [{ data: order.map((i) => stats[i]?.mean_pnl ?? 0),
      backgroundColor: order.map((i) => i === 0 ? SIM_ME_COLOR : SIM_FIELD_COLOR + "bb") }] },
    options: { ...base, indexAxis: "y", scales: { x: axis(), y: { ticks: { color: css("--muted"), font: { size: 10 }, autoSkip: false }, grid: { display: false } } } } });

  const counts = Array(n).fill(0); ranks.forEach((r) => counts[r - 1]++);
  make("chSimRank", { type: "bar", data: { labels: counts.map((_, k) => k + 1), datasets: [{ data: counts, backgroundColor: SIM_ME_COLOR + "cc" }] },
    options: { ...base, scales: { x: axis({ title: { display: true, text: "final rank (1 = best)", color: css("--muted") } }),
      y: axis({ beginAtZero: true, ticks: { precision: 0, color: css("--muted") } }) } } });

  make("chSimSess", { type: "line", data: { labels: ranks.map((_, k) => k + 1), datasets: [
    { label: "field p90", data: band.map((b) => b[2]), borderColor: SIM_FIELD_COLOR + "66", backgroundColor: SIM_FIELD_COLOR + "33", fill: "+2", pointRadius: 0, borderWidth: 1 },
    { label: "field median", data: band.map((b) => b[1]), borderColor: SIM_FIELD_COLOR, pointRadius: 0, borderWidth: 1.5, borderDash: [4, 3] },
    { label: "field p10", data: band.map((b) => b[0]), borderColor: SIM_FIELD_COLOR + "66", pointRadius: 0, borderWidth: 1 },
    { label: labels[0], data: pnl["0"], borderColor: SIM_ME_COLOR, backgroundColor: SIM_ME_COLOR, pointRadius: 3, borderWidth: 2 }] },
    options: { ...base, plugins: { legend: { display: true, labels: { color: css("--muted"), filter: (it) => it.text !== "field p10" } } },
      scales: { x: axis({ title: { display: true, text: "session", color: css("--muted") } }),
                y: axis({ title: { display: true, text: "PnL", color: css("--muted") } }) } } });
}

async function loadSimRuns() {
  const list = await api("/api/simarenas");
  $("simRuns").innerHTML = list.map((r) => {
    const prog = r.status === "running" ? `${r.done}/${r.total}…` : `${r.status} · ${r.done} sessions`;
    return `<li data-id="${r.id}"><span>${r.name}</span><span class="muted">${prog}</span></li>`;
  }).join("") || '<li class="muted">none yet</li>';
  $("simRuns").querySelectorAll("li[data-id]").forEach((li) => li.onclick = async () => {
    const j = await api("/api/arena/" + li.dataset.id);
    if (!j) return;
    simJob = li.dataset.id; $("simLog").textContent = (j.log || []).join("\n");
    if (j.status === "running") return watchSim(li.dataset.id);
    if (j.done > 0) renderSim(j); else { $("simResults").hidden = true; $("simStatus").textContent = `${j.status} – no sessions finished.`; }
  });
}

loadSimField(); loadSimRuns();
