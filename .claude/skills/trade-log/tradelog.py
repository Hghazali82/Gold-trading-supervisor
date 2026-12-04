#!/usr/bin/env python3
"""Trade log: every trade, its plan, its result, and whether the method has an edge.
Standard library only. Data lives in journal/trades.json (committed to git).

    python3 tradelog.py open --symbol AMZN --kind spread --legs "+1 AMZN 2028-01-21 230C / -1 AMZN 2028-01-21 300C" \
        --price 33.10 --qty 1 --max-loss 3310 --max-gain 3690 --setup "LEAPS zone: 50-day support" \
        --exit-plan "TP +50-70%; weekly close < 251 or -50%; decide by 2027-10"
    python3 tradelog.py mark 1 --price 38.40          # current value per unit, for open P&L
    python3 tradelog.py close 1 --price 49.80 --reason "take profit +50%"
    python3 tradelog.py note 1 "held through earnings, IV crush hurt less than feared"
    python3 tradelog.py list [--all]
    python3 tradelog.py stats

Kinds and the multiplier used for dollars:
  stock 1 (price per share), metal 1 (qty in ounces: 0.01 lot = 1 oz), call / put / spread 100 (price per share of the
  option, as the broker quotes it). Override with --mult.
Prices: for a debit trade (stock, bought option, debit spread) --price is what
was paid per unit; close --price is what it was sold for. Use --side short for
a credit trade (price received at open, paid at close).
P&L = (exit - entry) x qty x mult for long, reversed for short, minus --fees.
R = P&L / max loss (the planned risk). With no --max-loss, R is left out.

stats: win rate, average win and loss, profit factor (gross wins / gross
losses), expectancy per trade in dollars and in R, best and worst, and the
same by setup. Under 20 closed trades it says the sample is too small to judge.
"""

import argparse
import datetime
import json
import os
import sys

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "journal", "trades.json")
PATH = os.path.normpath(PATH)
MULT = {"stock": 1, "metal": 1, "call": 100, "put": 100, "spread": 100}


def today():
    return datetime.date.today().isoformat()


def load():
    if not os.path.exists(PATH):
        return {"trades": []}
    with open(PATH, encoding="utf-8") as f:
        return json.load(f)


def save(db):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=2)
        f.write("\n")
    os.replace(tmp, PATH)


def find(db, tid):
    for t in db["trades"]:
        if t["id"] == tid:
            return t
    sys.exit("No trade #%d. See: tradelog.py list --all" % tid)


def pnl(t, price):
    sgn = 1 if t["side"] == "long" else -1
    return round(sgn * (price - t["entry_price"]) * t["qty"] * t["mult"] - t.get("fees", 0), 2)


def money(x):
    return ("-$%s" if x < 0 else "+$%s") % "{:,.2f}".format(abs(x))


def cmd_open(a, db):
    if a.price <= 0 or a.qty <= 0:
        sys.exit("--price and --qty must be above 0")
    mult = a.mult or MULT[a.kind]
    cost = round(a.price * a.qty * mult, 2)
    t = {"id": max([x["id"] for x in db["trades"]] or [0]) + 1, "status": a.status,
         "opened": a.date or today(), "symbol": a.symbol.upper(), "kind": a.kind, "side": a.side,
         "legs": a.legs or "", "qty": a.qty, "mult": mult, "entry_price": a.price, "cost": cost,
         "fees": a.fees, "max_loss": a.max_loss if a.max_loss is not None else (cost if a.side == "long" and a.kind != "stock" else None),
         "max_gain": a.max_gain, "setup": a.setup or "", "exit_plan": a.exit_plan or "",
         "notes": [], "mark": None, "closed": None, "exit_price": None, "pnl": None, "r": None, "reason": None}
    db["trades"].append(t)
    save(db)
    print("Logged #%d %s %s %s x%g at %.2f (%s %s). Max loss %s." % (
        t["id"], t["status"].upper(), t["symbol"], t["kind"], t["qty"], t["entry_price"],
        "cost" if a.side == "long" else "credit", "${:,.2f}".format(cost),
        "${:,.2f}".format(t["max_loss"]) if t["max_loss"] is not None else "not set"))


def cmd_fill(a, db):
    t = find(db, a.id)
    if t["status"] != "planned":
        sys.exit("#%d is %s, not planned" % (t["id"], t["status"]))
    t["status"], t["opened"] = "open", a.date or today()
    if a.price is not None:
        old = t["cost"]
        t["entry_price"], t["cost"] = a.price, round(a.price * t["qty"] * t["mult"], 2)
        if t["max_loss"] == old:
            t["max_loss"] = t["cost"]
    save(db)
    print("#%d is OPEN at %.2f, cost ${:,.2f}".format(t["cost"]) % (t["id"], t["entry_price"]))


def cmd_mark(a, db):
    t = find(db, a.id)
    t["mark"] = {"price": a.price, "date": a.date or today()}
    save(db)
    p = pnl(t, a.price)
    print("#%d %s marked %.2f: open P&L %s (%+.1f%%)" % (t["id"], t["symbol"], a.price, money(p), 100 * p / t["cost"]))


def cmd_close(a, db):
    t = find(db, a.id)
    if t["status"] not in ("open", "planned"):
        sys.exit("#%d is already %s" % (t["id"], t["status"]))
    t["fees"] = round(t.get("fees", 0) + a.fees, 2)
    t.update(status="closed", closed=a.date or today(), exit_price=a.price, reason=a.reason or "")
    t["pnl"] = pnl(t, a.price)
    t["r"] = round(t["pnl"] / t["max_loss"], 2) if t["max_loss"] else None
    save(db)
    print("Closed #%d %s at %.2f: %s (%+.1f%%)%s" % (t["id"], t["symbol"], a.price, money(t["pnl"]),
          100 * t["pnl"] / t["cost"], "" if t["r"] is None else ", %+.2fR" % t["r"]))


def cmd_cancel(a, db):
    t = find(db, a.id)
    t["status"] = "cancelled"
    t["reason"] = a.reason or ""
    save(db)
    print("#%d cancelled" % t["id"])


def cmd_note(a, db):
    t = find(db, a.id)
    t["notes"].append({"date": today(), "text": a.text})
    save(db)
    print("Note added to #%d" % t["id"])


def cmd_list(a, db):
    rows = [t for t in db["trades"] if a.all or t["status"] in ("open", "planned")]
    if not rows:
        print("No %strades logged yet." % ("" if a.all else "open or planned "))
        return
    for t in rows:
        line = "#%-3d %-9s %-5s %-6s x%-3g entry %8.2f  cost %10s" % (
            t["id"], t["status"].upper(), t["symbol"], t["kind"], t["qty"], t["entry_price"], "${:,.0f}".format(t["cost"]))
        if t["status"] == "closed":
            line += "  exit %.2f  %s%s" % (t["exit_price"], money(t["pnl"]), "" if t["r"] is None else " (%+.2fR)" % t["r"])
        elif t.get("mark"):
            p = pnl(t, t["mark"]["price"])
            line += "  mark %.2f (%s)  %s" % (t["mark"]["price"], t["mark"]["date"], money(p))
        print(line)
        if t["legs"]:
            print("      %s" % t["legs"])
        if t["exit_plan"] and t["status"] != "closed":
            print("      exit plan: %s" % t["exit_plan"])


def summary(ts):
    wins = [t["pnl"] for t in ts if t["pnl"] > 0]
    losses = [t["pnl"] for t in ts if t["pnl"] <= 0]
    rs = [t["r"] for t in ts if t["r"] is not None]
    gw, gl = sum(wins), -sum(losses)
    return {"n": len(ts), "win_rate": 100.0 * len(wins) / len(ts), "avg_win": gw / len(wins) if wins else 0,
            "avg_loss": -gl / len(losses) if losses else 0, "pf": (gw / gl) if gl else None,
            "exp": sum(t["pnl"] for t in ts) / len(ts), "exp_r": sum(rs) / len(rs) if rs else None,
            "total": sum(t["pnl"] for t in ts)}


def cmd_stats(a, db):
    closed = [t for t in db["trades"] if t["status"] == "closed"]
    opened = [t for t in db["trades"] if t["status"] == "open"]
    print("Trades: %d closed, %d open, %d planned." % (
        len(closed), len(opened), sum(t["status"] == "planned" for t in db["trades"])))
    if opened:
        at_risk = sum(t["max_loss"] or t["cost"] for t in opened)
        print("Open risk (sum of max losses): ${:,.2f}".format(at_risk))
    if not closed:
        print("No closed trades yet: nothing to measure.")
        return
    s = summary(closed)
    print("Total P&L %s | win rate %.0f%% | avg win %s | avg loss %s" % (
        money(s["total"]), s["win_rate"], money(s["avg_win"]), money(s["avg_loss"])))
    print("Profit factor %s | expectancy %s per trade%s" % (
        "n/a (no losses)" if s["pf"] is None else "%.2f" % s["pf"], money(s["exp"]),
        "" if s["exp_r"] is None else " (%+.2fR)" % s["exp_r"]))
    best = max(closed, key=lambda t: t["pnl"])
    worst = min(closed, key=lambda t: t["pnl"])
    print("Best #%d %s %s | worst #%d %s %s" % (best["id"], best["symbol"], money(best["pnl"]),
                                              worst["id"], worst["symbol"], money(worst["pnl"])))
    setups = {}
    for t in closed:
        setups.setdefault(t["setup"] or "(no setup)", []).append(t)
    if len(setups) > 1:
        print("By setup:")
        for k, ts in sorted(setups.items()):
            x = summary(ts)
            print("  %-32s %3d trades  win %3.0f%%  %s" % (k[:32], x["n"], x["win_rate"], money(x["total"])))
    if len(closed) < 20:
        print("Only %d closed trades: too few to say whether the method has an edge (aim for 20-30)." % len(closed))


def main():
    p = argparse.ArgumentParser(description="Trade log")
    sub = p.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("open", help="log a new trade (or --status planned)")
    o.add_argument("--symbol", required=True)
    o.add_argument("--kind", choices=sorted(MULT), required=True)
    o.add_argument("--side", choices=("long", "short"), default="long")
    o.add_argument("--legs")
    o.add_argument("--qty", type=float, required=True)
    o.add_argument("--price", type=float, required=True, help="per share / per option share")
    o.add_argument("--mult", type=float)
    o.add_argument("--fees", type=float, default=0.0)
    o.add_argument("--max-loss", type=float)
    o.add_argument("--max-gain", type=float)
    o.add_argument("--setup")
    o.add_argument("--exit-plan")
    o.add_argument("--status", choices=("open", "planned"), default="open")
    o.add_argument("--date")
    f = sub.add_parser("fill", help="a planned trade filled")
    f.add_argument("id", type=int)
    f.add_argument("--price", type=float)
    f.add_argument("--date")
    m = sub.add_parser("mark", help="current value for open P&L")
    m.add_argument("id", type=int)
    m.add_argument("--price", type=float, required=True)
    m.add_argument("--date")
    c = sub.add_parser("close")
    c.add_argument("id", type=int)
    c.add_argument("--price", type=float, required=True)
    c.add_argument("--reason")
    c.add_argument("--fees", type=float, default=0.0)
    c.add_argument("--date")
    x = sub.add_parser("cancel", help="a planned trade that never filled")
    x.add_argument("id", type=int)
    x.add_argument("--reason")
    n = sub.add_parser("note")
    n.add_argument("id", type=int)
    n.add_argument("text")
    li = sub.add_parser("list")
    li.add_argument("--all", action="store_true")
    sub.add_parser("stats")
    a = p.parse_args()
    db = load()
    {"open": cmd_open, "fill": cmd_fill, "mark": cmd_mark, "close": cmd_close, "cancel": cmd_cancel,
     "note": cmd_note, "list": cmd_list, "stats": cmd_stats}[a.cmd](a, db)


if __name__ == "__main__":
    main()
