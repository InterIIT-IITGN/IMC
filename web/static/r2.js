"use strict";
// Round 2 tab: backtests on the in-memory Round 2 simulator (web/r2_backend.py -> round2/sim/r2sim.py).
// Relies on helpers from app.js ($, api, fmt, signed, css, files, draw, line, series, lineOptions, PALETTE).
let r2Opts = null, r2Slots = [{ strategy: "", params: "{}" }], r2Job = null, r2Poll = null, r2View = null, r2Sess = null;
const R2_PRODUCTS = ["A", "B", "C", "D", "E"];

function r2DefaultBot() {
  return files.strategies.find((s) => s.startsWith("round2/strategies/")) ||
    files.strategies.find((s) => s.endsWith("r2_participant.py")) || files.strategies[0] || "";
}

function renderR2Slots() {
  const box = $("r2Slots");
  box.innerHTML = "";
  r2Slots.forEach((slot, i) => {
    if (!slot.strategy) slot.strategy = r2DefaultBot();
    const wrap = document.createElement("div");
    wrap.style.cssText = "margin-bottom:8px;display:flex;flex-direction:column;gap:4px";
    const row = document.createElement("div");
    row.style.cssText = "display:flex;gap:6px;align-items:center";
    const sel = document.createElement("select");
    sel.style.cssText = "flex:1;min-width:0";
    sel.innerHTML = opts(files.strategies, (s) => s);
    sel.value = slot.strategy;
    sel.onchange = () => { slot.strategy = sel.value; };
    row.appendChild(sel);
    if (r2Slots.length > 1) {
      const rm = document.createElement("button");
      rm.className = "ghost"; rm.textContent = "×"; rm.style.cssText = "padding:4px 8px";
      rm.onclick = () => { r2Slots.splice(i, 1); renderR2Slots(); };
      row.appendChild(rm);
    }
    const params = document.createElement("textarea");
    params.rows = 1; params.value = slot.params; params.placeholder = `params JSON for bot ${i + 1}, e.g. {"edge": 0.05}`;
    params.oninput = () => { slot.params = params.value; };
    wrap.appendChild(row); wrap.appendChild(params);
    box.appendChild(wrap);
  });
}
$("r2AddBot").onclick = () => { r2Slots.push({ strategy: "", params: "{}" }); renderR2Slots(); };

async function initR2() {
  r2Opts = await api("/api/r2/options");
  $("r2Fields").innerHTML = ['<option value="all">all</option>', ...r2Opts.fields.map((f) => `<option${f === "mixed" ? " selected" : ""}>${f}</option>`)].join("");
  $("r2Toxic").innerHTML = ['<option value="all">all</option>', ...r2Opts.toxic.map((t) => `<option${t === "clean" ? " selected" : ""}>${t}</option>`)].join("");
  renderR2Slots();
  loadR2Runs();
}

const chosen = (id) => [...$(id).selectedOptions].map((o) => o.value);

$("r2Run").onclick = async () => {
  const bots = [];
  for (const s of r2Slots) {
    try { JSON.parse(s.params || "{}"); } catch { return alert(`Params for ${s.strategy} must be valid JSON`); }
    bots.push({ strategy: s.strategy, params: s.params || "{}" });
  }
  let fields = chosen("r2Fields"), toxic = chosen("r2Toxic");
  if (fields.includes("all")) fields = ["all"];
  if (toxic.includes("all")) toxic = ["all"];
  const body = {
    bots, fields: fields.length ? fields : ["mixed"], toxic: toxic.length ? toxic : ["clean"],
    sessions: $("r2Sessions").value, seed0: $("r2Seed0").value, source: $("r2Source").value,
    record: $("r2Record").value, rfqs: $("r2Rfqs").value, intervals: $("r2Intervals").value,
    field_mult: $("r2FieldMult").value, limit_offset: $("r2Limit").value, arena: $("r2Arena").checked,
  };
  try { const { id } = await api("/api/r2/run", body); watchR2(id); }
  catch (e) { $("r2Status").hidden = false; $("r2Status").textContent = "Could not start: " + e.message; }
};
$("r2Cancel").onclick = () => r2Job && api(`/api/r2/run/${r2Job}/cancel`, {});

function watchR2(id) {
  r2Job = id; clearInterval(r2Poll);
  $("r2Run").disabled = true; $("r2Cancel").hidden = false; $("r2Results").hidden = true;
  const tick = async () => {
    let j;
    try { j = await api("/api/r2/run/" + id); } catch { return; }
    $("r2Log").textContent = j.log.join("\n");
    $("r2Status").hidden = false;
    $("r2Status").textContent = j.status === "running" ? `Running ${j.name}: ${j.done}/${j.total || "?"} sessions…` : `${j.name}: ${j.status}`;
    if (j.status !== "running") {
      clearInterval(r2Poll); $("r2Run").disabled = false; $("r2Cancel").hidden = true;
      if (j.summary) showR2(j);
      loadR2Runs();
    }
  };
  tick(); r2Poll = setInterval(tick, 500);
}

function showR2(j) {
  r2View = j;
  $("r2Status").hidden = true; $("r2Results").hidden = false;
  const n = (x, d = 2) => fmt(x, d);
  let h = "";
  for (const sc of j.summary) {
    h += `<h4>field: ${sc.field} · customers: ${sc.toxic}</h4><table><tr><th>bot</th><th>sessions</th><th>mean PnL</th><th>±se</th><th>edge</th><th>inv</th><th>exch</th><th>pen</th><th>fees</th><th>units</th><th>fills</th><th>edge/unit</th><th>toxic units</th><th>toxic PnL</th><th>worst</th><th>stopped</th></tr>`;
    for (const r of sc.rows) {
      h += `<tr><td>${r.bot}</td><td>${r.n}</td><td>${signed(r.pnl)}</td><td>${n(r.se)}</td><td>${signed(r.edge_fair)}</td><td>${signed(r.inventory)}</td><td>${signed(r.exch_pnl)}</td><td title="interval ${n(r.pen_interval)} / end ${n(r.pen_end)}">${n(r.penalties)}</td><td>${n(r.fees)}</td><td>${n(r.cust_units, 0)}</td><td>${n(r.cust_trades, 0)}</td><td>${n(r.edge_per_unit, 3)}</td><td>${r.toxic_units === undefined ? "–" : n(r.toxic_units, 0)}</td><td>${r.toxic_pnl === undefined ? "–" : signed(r.toxic_pnl)}</td><td>${n(r.worst, 1)}</td><td title="${r.stop_reason || ""}">${r.stopped}</td></tr>`;
    }
    h += "</table>";
    for (const p of sc.paired) h += `<div class="small">paired <b>${p.bot}</b> − ${p.base}: ${signed(p.diff)} ± ${n(p.se)} (better in ${p.better}/${p.n})</div>`;
  }
  $("r2Summary").innerHTML = h;
  // recorded sessions: [[ "field|toxic", seed ], ...]
  $("r2Sess").innerHTML = j.recorded.map(([sk, seed]) => {
    const [f, t] = sk.split("|");
    return `<option value="${sk}#${seed}">${f} · ${t} · seed ${seed}</option>`;
  }).join("") || "<option value=''>none recorded</option>";
  $("r2Bot").innerHTML = j.cfg.bots.map((b) => `<option>${b}</option>`).join("");
  loadR2Session();
}

async function loadR2Session() {
  const v = $("r2Sess").value;
  if (!v || !r2View) return;
  const [sk, seed] = v.split("#"), [field, toxic] = sk.split("|");
  try { r2Sess = await api(`/api/r2/run/${r2View.id}/session?` + new URLSearchParams({ field, toxic, seed })); }
  catch (e) { r2Sess = null; return; }
  renderR2Session();
}

function renderR2Session() {
  const s = r2Sess; if (!s) return;
  const bots = Object.keys(s.pnl), me = $("r2Bot").value || bots[0], prod = $("r2Product").value;
  draw("chR2Pnl", "line", bots.map((b, i) => line(b, series(s.pv, s.pnl[b]), PALETTE[i % PALETTE.length],
    { borderWidth: b === me ? 2.8 : 1.3 })));
  const pos = s.pos[me] || {}, x0 = s.pv[0], x1 = s.pv[s.pv.length - 1], lim = s.limits[prod];
  const hline = (label, y, dash) => line(label, [{ x: x0, y }, { x: x1, y }], css("--bad"), { borderDash: dash, borderWidth: 1 });
  draw("chR2Inv", "line", [
    ...R2_PRODUCTS.map((p, i) => line(p, series(s.pv, pos[p] || []), PALETTE[i % PALETTE.length],
      { stepped: true, borderWidth: p === prod ? 2.6 : 1.1 })),
    hline(`${prod} end limit`, lim.end, [6, 4]), hline("", -lim.end, [6, 4]),
    hline(`${prod} interval limit`, lim.interval, [2, 3]), hline("", -lim.interval, [2, 3]),
  ], { top: { plugins: { ...lineOptions().plugins, legend: { labels: { color: css("--muted"), boxWidth: 12, filter: (it) => it.text !== "" } } } } });
  const fills = (s.fills[me] || []).filter((f) => f.product === prod);
  const pts = (src, side) => fills.filter((f) => f.source === src && f.side === side).map((f) => ({ x: f.pv, y: f.price, f }));
  const marker = (label, data, color, style, rot, size) => ({ type: "scatter", label, data, pointStyle: style, pointRotation: rot,
    pointRadius: size, pointHoverRadius: size + 2, backgroundColor: color, borderColor: color, showLine: false });
  draw("chR2Fills", "line", [
    line(prod + " exchange price", series(s.pv, s.prices[prod]), css("--muted"), { borderWidth: 1.2 }),
    marker("customer: bot bought", pts("customer", "BUY"), "#14804a", "rectRot", 0, 5),
    marker("customer: bot sold", pts("customer", "SELL"), "#c0392b", "rectRot", 0, 5),
    marker("exchange buy", pts("exchange", "BUY"), "#14804a", "triangle", 0, 6),
    marker("exchange sell", pts("exchange", "SELL"), "#c0392b", "triangle", 180, 6),
  ], { top: { plugins: { ...lineOptions().plugins, tooltip: { callbacks: {
    title: (items) => `tick ${items[0].parsed.x}`,
    label: (c) => c.raw.f ? `${c.dataset.label}: ${c.raw.f.qty} @ ${c.raw.f.price} (pos → ${c.raw.f.pos_after})` : `${c.dataset.label}: ${fmt(c.parsed.y, 3)}` } } } } });
}

$("r2Sess").onchange = loadR2Session;
$("r2Bot").onchange = $("r2Product").onchange = renderR2Session;

async function loadR2Runs() {
  const list = await api("/api/r2/runs");
  $("r2Runs").innerHTML = list.map((r) => `<li data-id="${r.id}"><span>${r.name}</span><span class="muted">${r.status === "running" ? `${r.done}/${r.total}…` : `${r.status} · ${r.done}`}</span></li>`).join("") || '<li class="muted">none yet</li>';
  $("r2Runs").querySelectorAll("li[data-id]").forEach((li) => li.onclick = async () => {
    const j = await api("/api/r2/run/" + li.dataset.id);
    $("r2Log").textContent = j.log.join("\n");
    if (j.status === "running") return watchR2(li.dataset.id);
    if (j.summary) showR2(j);
  });
}

(async () => {
  // app.js loads the file lists first; wait for them.
  for (let i = 0; i < 50 && !files.strategies.length; i++) await new Promise((r) => setTimeout(r, 100));
  await initR2();
})();
