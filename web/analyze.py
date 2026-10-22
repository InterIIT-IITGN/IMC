"""Turn a finished demo session (results.json, trades.csv, audit.sqlite) into per-tick series for the website.

Everything is indexed by price_version, the exchange's tick counter (one tick = one 0.5 s price update).
"""
import csv
import json
import math
import re
import sqlite3
from pathlib import Path

import numpy as np


# --------------------------------------------------------------------------------------------
# Dataset statistics
# --------------------------------------------------------------------------------------------
def load_rules(path):
    rules = {}
    if path and Path(path).is_file():
        with open(path, newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                if row.get("product"):
                    rules[row["product"].strip()] = row["settlement"].strip()
    return rules


def parse_formula(text):
    """Return {product or '': coefficient} for a settlement formula, or None for LAST_PRICE."""
    if text.upper() == "LAST_PRICE":
        return None
    terms = {}
    for sign, body in re.findall(r"([+-]?)\s*([^+-]+)", text.replace(" ", "")):
        sign = -1.0 if sign == "-" else 1.0
        if "*" in body:
            a, b = body.split("*")
            number, name = (a, b) if re.fullmatch(r"[\d.]+", a) else (b, a)
            terms[name] = terms.get(name, 0.0) + sign * float(number)
        elif re.fullmatch(r"[\d.]+", body):
            terms[""] = terms.get("", 0.0) + sign * float(body)
        else:
            terms[body] = terms.get(body, 0.0) + sign
    return terms


def dataset_summary(data_path, rules_path=None):
    with open(data_path, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    meta = {"time_s", "round", "price_version"}
    products = [c for c in rows[0] if c not in meta]
    prices = {p: [float(r[p]) for r in rows] for p in products}
    out = {
        "products": products,
        "ticks": [int(r["price_version"]) for r in rows],
        "time_s": [float(r["time_s"]) for r in rows],
        "interval": [int(r["round"]) for r in rows],
        "prices": prices,
        "rules": load_rules(rules_path),
    }
    arr = {p: np.array(v) for p, v in prices.items()}
    logret = {p: np.diff(np.log(a)) for p, a in arr.items()}
    absret = {p: np.diff(a) for p, a in arr.items()}
    # Per interval (10 ticks) price changes are what a hedge after a fill risks.
    stats = {}
    for p in products:
        r, d = logret[p], absret[p]
        stats[p] = {
            "start": float(arr[p][0]), "end": float(arr[p][-1]),
            "min": float(arr[p].min()), "max": float(arr[p].max()),
            "vol_per_tick_pct": float(r.std() * 100),
            "abs_move_per_tick": float(d.std()),
            "abs_move_per_interval": float((arr[p][10::10] - arr[p][:-10:10]).std()) if len(arr[p]) > 20 else None,
            "mean_return_per_tick_pct": float(r.mean() * 100),
            "autocorr_lag1": float(np.corrcoef(r[:-1], r[1:])[0, 1]) if len(r) > 3 else None,
        }
    out["stats"] = stats
    out["returns"] = {p: [round(float(x), 6) for x in absret[p]] for p in products}
    if len(products) > 1:
        corr = np.corrcoef(np.vstack([logret[p] for p in products]))
        out["correlation"] = {"products": products, "matrix": [[round(float(x), 4) for x in row] for row in corr]}

    # Settlement-formula residuals: trading price minus the value its formula implies.
    residuals = {}
    parsed_rules = {p: parse_formula(f) for p, f in out["rules"].items()}

    def expand_terms(terms):
        if terms is None:
            return None
        expanded = {"": terms.get("", 0.0)}
        for name, coef in terms.items():
            if not name:
                continue
            sub = parsed_rules.get(name)
            if sub is not None:
                sub_exp = expand_terms(sub)
                expanded[""] += coef * sub_exp.get("", 0.0)
                for sub_name, sub_coef in sub_exp.items():
                    if sub_name:
                        expanded[sub_name] = expanded.get(sub_name, 0.0) + coef * sub_coef
            else:
                expanded[name] = expanded.get(name, 0.0) + coef
        return expanded

    for product, formula in out["rules"].items():
        terms = parsed_rules.get(product)
        if terms is None or product not in arr:
            continue
        implied = np.full(len(rows), terms.get("", 0.0))
        try:
            for name, coef in terms.items():
                if name:
                    implied = implied + coef * arr[name]
        except KeyError:
            continue
        residuals[product] = {"formula": formula, "values": [round(float(x), 4) for x in arr[product] - implied]}

        # If a formula references other derived formula products (e.g. E = C + D where C=2*A, D=2*B),
        # also compute the fundamental residual against base LAST_PRICE products (e.g. E vs 2*A + 2*B).
        exp = expand_terms(terms)
        if exp and any(parsed_rules.get(k) is not None for k in terms if k):
            exp_parts = []
            for k in sorted(k for k in exp if k):
                c = exp[k]
                c_str = f"{c:g}*" if c != 1 else ""
                exp_parts.append(f"{c_str}{k}")
            if exp.get("", 0):
                exp_parts.append(f"{exp['']:+g}")
            exp_formula = " + ".join(exp_parts)
            exp_implied = np.full(len(rows), exp.get("", 0.0))
            try:
                for name, coef in exp.items():
                    if name:
                        exp_implied = exp_implied + coef * arr[name]
                residuals[f"{product} (fundamental)"] = {
                    "formula": exp_formula,
                    "values": [round(float(x), 4) for x in arr[product] - exp_implied]
                }
            except KeyError:
                pass

    out["residuals"] = residuals
    return out


# --------------------------------------------------------------------------------------------
# Session analysis
# --------------------------------------------------------------------------------------------
def analyze_session(output_dir, me="dealer_1"):
    output_dir = Path(output_dir)
    results = json.loads((output_dir / "results.json").read_text())
    session = results["session_id"]
    db = sqlite3.connect(output_dir / "audit.sqlite")
    events = [(recipient, json.loads(payload)) for recipient, payload in db.execute(
        "select recipient, payload from events where session_id=? order by seq", (session,))]
    db.close()

    config = next(p for _, p in events if p["type"] == "session_config")
    products = [p["product_id"] for p in config["products"]]
    limits = {p["product_id"]: {"max_long": p["max_long"], "max_short": p["max_short"],
                                "fee": p["fee_per_unit"], "penalty": p["breach_penalty_per_unit"]}
              for p in config["products"]}
    prices = {p["product_id"]: p["initial_price"] for p in config["products"]}
    settlement = results["prices"]
    dealers = list(results["results"])
    start_cash = {}
    for d in dealers:
        r = results["results"][d]
        start_cash[d] = r["equity"] - r["pnl"]

    state = {d: {"cash": start_cash[d], "pos": {p: 0.0 for p in products}, "fees": 0.0, "pen": 0.0,
                 "cust": 0, "exch": 0} for d in dealers}
    series = {"ticks": [], "interval": [], "prices": {p: [] for p in products}}
    per_dealer = {d: {"equity": [], "pnl": [], "cash": [], "fees": [], "penalties": [],
                      "pos": {p: [] for p in products}} for d in dealers}
    fills = {d: [] for d in dealers}
    penalties = {d: [] for d in dealers}
    rfqs = []
    version, interval = 1, 1
    orders = {}
    price_at = {1: dict(prices)}
    per_interval = config["price_ticks_per_interval"]

    def snapshot(v, iv, mark):
        series["ticks"].append(v)
        series["interval"].append(iv)
        for p in products:
            series["prices"][p].append(mark[p])
        for d in dealers:
            s = state[d]
            equity = s["cash"] + sum(s["pos"][p] * mark[p] for p in products)
            out = per_dealer[d]
            out["equity"].append(round(equity, 4))
            out["pnl"].append(round(equity - start_cash[d], 4))
            out["cash"].append(round(s["cash"], 4))
            out["fees"].append(round(s["fees"], 4))
            out["penalties"].append(round(s["pen"], 4))
            for p in products:
                out["pos"][p].append(s["pos"][p])

    for recipient, ev in events:
        kind = ev["type"]
        if kind == "market":
            # The price move at an interval boundary arrives only inside the market message.
            if ev["price_version"] != version:
                snapshot(version, interval, prices)
                version = ev["price_version"]
                prices = ev["prices"]
                price_at[version] = dict(prices)
            for order in ev["active_orders"]:
                orders[order["order_id"]] = {**order, "ref": ev["prices"][order["product_id"]], "version": ev["price_version"]}
            interval = ev["interval_id"]
        elif kind == "prices":
            snapshot(version, interval, prices)       # state at the end of the old tick
            version, interval = ev["price_version"], ev["interval_id"]
            prices = ev["prices"]
            price_at[version] = dict(prices)
        elif kind in ("fill", "ack") and recipient in state:
            for ev in ([ev] if kind == "fill" else ev.get("executions", [])):
                s = state[recipient]
                sign = 1.0 if ev["side"] == "BUY" else -1.0
                s["pos"][ev["product_id"]] += sign * ev["quantity"]
                s["cash"] -= sign * ev["quantity"] * ev["price"] + ev["fee"]
                s["fees"] += ev["fee"]
                s["cust" if ev["source"] == "customer" else "exch"] += 1
                # The reference is the exchange price at the tick the trade executed (a match happens at
                # the old price, one move before you hear of the fill).
                ref = price_at.get(ev["price_version"], {}).get(ev["product_id"])
                fills[recipient].append({
                    "tick": ev["price_version"], "interval": ev["interval_id"], "product": ev["product_id"],
                    "side": ev["side"], "qty": ev["quantity"], "price": ev["price"], "fee": ev["fee"],
                    "source": ev["source"], "order_id": ev.get("order_id", ""), "ref": ref})
        elif kind == "penalty" and recipient in state:
            state[recipient]["cash"] -= ev["charge"]
            state[recipient]["pen"] += ev["charge"]
            penalties[recipient].append({"tick": version, "interval": ev["interval_id"], "product": ev["product_id"],
                                         "excess": ev["excess"], "charge": ev["charge"], "checkpoint": ev["checkpoint"]})
        elif kind == "customer_results":
            for r in ev["results"]:
                o = orders.get(r["order_id"], {})
                match_tick = o.get("version", 1) + per_interval - 1
                rfqs.append({**r, "side": o.get("side"), "ref": price_at.get(match_tick, {}).get(r["product_id"]),
                             "tick": match_tick})
    snapshot(version, interval, prices)
    # Final point: positions valued at settlement prices (what the score uses).
    settle_tick = version + 1
    snapshot(settle_tick, interval, settlement)

    final = {d: results["results"][d] for d in dealers}
    ranking = sorted(dealers, key=lambda d: -final[d]["pnl"])
    mine_fills = fills.get(me, [])
    cust = [f for f in mine_fills if f["source"] == "customer" and f["ref"]]
    edges = [(f["price"] - f["ref"]) * (1 if f["side"] == "SELL" else -1) for f in cust]
    for f, e in zip(cust, edges):
        f["edge"] = round(e, 4)
    my_rfqs = [r for r in rfqs]
    won = [r for r in my_rfqs if r.get("winner") == me]
    summary = {
        "dealers": [{"dealer": d, "pnl": final[d]["pnl"], "rank": ranking.index(d) + 1,
                     "customer_trades": final[d]["customer_trades"], "exchange_trades": final[d]["exchange_trades"],
                     "customer_notional": final[d]["customer_notional"], "exchange_notional": final[d]["exchange_notional"],
                     "fees": final[d]["fees_paid"], "penalties": final[d]["penalties_paid"],
                     "positions": final[d]["positions"]} for d in ranking],
        "rfq_total": len(my_rfqs), "rfq_won": len(won),
        "rfq_expired": sum(1 for r in my_rfqs if r["status"] == "expired"),
        "avg_edge": float(np.mean(edges)) if edges else None,
        "total_edge": float(sum(e * f["qty"] for e, f in zip(edges, cust))) if edges else 0.0,
    }
    return {
        "session_id": session, "me": me, "products": products, "limits": limits, "settlement": settlement,
        "series": series, "dealers": per_dealer, "fills": fills, "penalties": penalties,
        "rfqs": my_rfqs, "summary": summary, "settle_tick": settle_tick,
        "check": {d: round(per_dealer[d]["pnl"][-1] - final[d]["pnl"], 4) for d in dealers},
    }
