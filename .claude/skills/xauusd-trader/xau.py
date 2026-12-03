#!/usr/bin/env python3
"""XAUUSD trader: session ranges, an Asia-range breakout entry, stop, target
and position size for gold. Standard library only. It never places an order.

    python3 xau.py session                         # today's Asia / London / New York ranges, ATR
    python3 xau.py plan                            # Asia-range breakout, long or short, stop at mid, 2R
    python3 xau.py plan --side long --stop range --r 1.5 --write
    python3 xau.py plan --setup level --level 4210.5 --side long
    python3 xau.py plan --balance 10000 --risk-pct 1 --contract lot   # adds the size
    python3 xau.py size --entry 4215.3 --stop 4204.9 --balance 10000 --risk-pct 0.5 --contract MGC
    python3 xau.py plan --offline tests/fixtures/gc_5m.json --now "2026-12-02T10:30Z"

Times are UTC (gold trades around the clock). Sessions:
  Asia    00:00-07:00 UTC  (Tokyo, Singapore, Shanghai)
  London  07:00-16:00 UTC
  NewYork 13:00-21:00 UTC  (overlaps London 13:00-16:00, the busiest hours)
The CME futures (GC=F, MGC=F) trade Sunday 18:00 to Friday 17:00 New York
time with a one-hour break each day at 17:00 New York time.

Setups:
  asia   (default) the range is the high and low of the Asia session. The
         entry is the first COMPLETED bar between 07:00 and --until (16:00 UTC)
         that CLOSES above the high (long) or below the low (short). --side
         long or short takes only that direction; auto (default) takes
         whichever breaks first. A wick through the range is not a trigger.
  level  the first completed bar after --from (07:00 UTC) that closes above
         --level (long) or below it (short). Needs --side.

Stops: mid (default, the Asia range midpoint), range (the far side of the
Asia range), atr (entry -/+ --atr-mult x the 14-day ATR), or --stop-price.
Every stop is rounded AWAY from the entry to the tick. A stop closer than
--min-stop-x (default 3) times --spread is refused: the spread alone would
hit it. The target is --r (default 2) times the risk, rounded TOWARD the entry.

Sizing (--balance and --risk-pct, or --risk-usd). Ounces per unit:
  lot  100 oz (a standard spot / CFD lot, steps of 0.01: $1 on gold = $1/0.01 lot)
  GC   100 oz (COMEX futures, whole contracts)
  MGC   10 oz (COMEX micro futures, whole contracts)
Units are rounded DOWN. When even the smallest unit risks more than the
budget, it says so and sizes nothing: a smaller stop is not its decision.

Data: Yahoo's free chart JSON (unofficial, delayed, can lag):
  https://query2.finance.yahoo.com/v8/finance/chart/GC=F?range=5d&interval=5m
GC=F is the front-month COMEX future. It sits a few dollars to tens of
dollars ABOVE spot XAUUSD (carry), so a level from GC=F is not the same price
on a broker's XAUUSD chart: use --symbol XAUUSD=X when Yahoo has it, or shift
the levels by the gap you see on your platform. --offline PATH reads a saved
chart JSON instead; --offline-daily PATH a saved daily chart for the ATR.

trader/config.json (optional) "xau": {"symbol", "spread", "contract",
"balance", "risk_pct"}. Writes trader/xau_plan.json with --write.

Exit codes: plan 0 = triggered, 1 = waiting, expired, no data or an error.
"""

import argparse
import datetime
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request

UA = "Mozilla/5.0 (compatible; xauusd-trader-skill/1.0)"
HOSTS = ("query2", "query1")
EPOCH = datetime.datetime(1970, 1, 1)
INTERVALS = {"5m": 300, "15m": 900}
SESSIONS = (("Asia", 0, 7), ("London", 7, 16), ("NewYork", 13, 21))
CONTRACTS = {"lot": (100.0, 0.01), "GC": (100.0, 1.0), "MGC": (10.0, 1.0)}
TICKS = {"GC=F": 0.1, "MGC=F": 0.1}
DEFAULT_TICK = 0.01
DEFAULTS = {"symbol": "GC=F", "spread": 0.30, "contract": "lot"}


class XauError(Exception):
    pass


# ---------------------------------------------------------------- time

def utc_of(ts):
    return EPOCH + datetime.timedelta(seconds=int(ts))


def ts_of(dt):
    return int((dt - EPOCH).total_seconds())


def _nth_sunday(year, month, n):
    d = datetime.date(year, month, 1)
    d += datetime.timedelta(days=(6 - d.weekday()) % 7)
    return d + datetime.timedelta(weeks=n - 1)


def ny_offset(utc):
    start = datetime.datetime.combine(_nth_sunday(utc.year, 3, 2), datetime.time(7, 0))
    end = datetime.datetime.combine(_nth_sunday(utc.year, 11, 1), datetime.time(6, 0))
    return -4 if start <= utc < end else -5


def ny(utc):
    return utc + datetime.timedelta(hours=ny_offset(utc))


def fmt(utc):
    return "%s UTC (%s New York)" % (utc.strftime("%H:%M"), ny(utc).strftime("%H:%M"))


def parse_now(text):
    if not text:
        return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None, microsecond=0)
    t = text.strip().replace("Z", "+00:00")
    try:
        dt = datetime.datetime.fromisoformat(t)
    except ValueError:
        raise XauError('--now wants a UTC time like "2026-12-02T10:30Z"')
    if dt.tzinfo is not None:
        dt = (dt - dt.utcoffset()).replace(tzinfo=None)
    return dt


# ---------------------------------------------------------------- data

def _get(path):
    last = "no answer"
    for host in HOSTS:
        url = "https://%s.finance.yahoo.com%s" % (host, path)
        for attempt in (0, 1):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                last = "HTTP %d" % e.code
                e.close()
                if e.code == 429 and attempt == 0:
                    time.sleep(5)
                    continue
                break
            except (urllib.error.URLError, OSError) as e:
                last = "could not connect: %s" % (getattr(e, "reason", e),)
                break
        time.sleep(0.5)
    raise XauError("Yahoo did not answer (%s): try again in a minute, or use --offline" % last)


def parse_chart(text, sym):
    try:
        data = json.loads(text)
        res = data["chart"]["result"]
    except (ValueError, KeyError, TypeError):
        raise XauError("Yahoo returned something unexpected for %s" % sym)
    if not res:
        err = (data.get("chart") or {}).get("error") or {}
        raise XauError("Yahoo has no data for %s: %s" % (sym, err.get("description") or "unknown symbol"))
    r = res[0]
    q = ((r.get("indicators") or {}).get("quote") or [{}])[0] or {}
    bars = []
    for i, t in enumerate(r.get("timestamp") or []):
        def at(k):
            a = q.get(k) or []
            return a[i] if i < len(a) else None
        c = at("close")
        if t is None or c is None:
            continue
        o, h, lo = at("open"), at("high"), at("low")
        bars.append({"t": int(t), "o": float(c if o is None else o), "h": float(c if h is None else h),
                     "l": float(c if lo is None else lo), "c": float(c)})
    return {"symbol": (r.get("meta") or {}).get("symbol") or sym, "meta": r.get("meta") or {}, "bars": bars}


def load(sym, rng, interval, offline):
    if offline:
        with open(offline, encoding="utf-8") as f:
            return parse_chart(f.read(), sym)
    from urllib.parse import quote
    return parse_chart(_get("/v8/finance/chart/%s?range=%s&interval=%s" % (quote(sym), rng, interval)), sym)


def closed_bars(bars, step, now):
    """Bars on the interval grid that have fully closed by now."""
    out = []
    for b in bars:
        if b["t"] % step:
            continue
        if utc_of(b["t"]) + datetime.timedelta(seconds=step) <= now:
            out.append(b)
    return out


# ---------------------------------------------------------------- maths

def tick_of(sym):
    return TICKS.get(sym.upper(), DEFAULT_TICK)


def rnd(x, tick, how):
    n = x / tick
    n = math.floor(n + 1e-9) if how == "down" else math.ceil(n - 1e-9) if how == "up" else round(n)
    return round(n * tick, 2)


def atr14(daily):
    """Wilder-free simple ATR: mean true range of the last 14 completed days."""
    if len(daily) < 2:
        return None
    trs = []
    for prev, b in zip(daily, daily[1:]):
        trs.append(max(b["h"] - b["l"], abs(b["h"] - prev["c"]), abs(b["l"] - prev["c"])))
    trs = trs[-14:]
    return sum(trs) / len(trs)


def days_from_intraday(bars):
    days = {}
    for b in bars:
        d = utc_of(b["t"]).date()
        x = days.get(d)
        if x is None:
            days[d] = dict(b)
        else:
            x["h"], x["l"], x["c"] = max(x["h"], b["h"]), min(x["l"], b["l"]), b["c"]
    return [days[k] for k in sorted(days)]


def session_range(bars, day, start_h, end_h, step):
    s = datetime.datetime.combine(day, datetime.time(0)) + datetime.timedelta(hours=start_h)
    e = datetime.datetime.combine(day, datetime.time(0)) + datetime.timedelta(hours=end_h)
    inside = [b for b in bars if ts_of(s) <= b["t"] and b["t"] + step <= ts_of(e)]
    if not inside:
        return None
    return {"high": max(b["h"] for b in inside), "low": min(b["l"] for b in inside),
            "bars": len(inside), "from": s, "to": e}


# ---------------------------------------------------------------- config

def config():
    cfg = dict(DEFAULTS)
    p = os.path.join("trader", "config.json")
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                cfg.update((json.load(f) or {}).get("xau") or {})
        except (ValueError, OSError):
            raise XauError("trader/config.json is not valid JSON")
    return cfg


# ---------------------------------------------------------------- size

def size(entry, stop, contract, balance=None, risk_pct=None, risk_usd=None):
    if contract not in CONTRACTS:
        raise XauError("--contract is one of %s" % ", ".join(CONTRACTS))
    oz, unit = CONTRACTS[contract]
    if risk_usd is None:
        if balance is None or risk_pct is None:
            return None
        if not (0 < risk_pct <= 5):
            raise XauError("--risk-pct must be above 0 and at most 5 (percent of the balance)")
        risk_usd = balance * risk_pct / 100.0
    dist = abs(entry - stop)
    per_unit = dist * oz * unit
    units = math.floor(risk_usd / per_unit + 1e-9) * unit
    units = round(units, 2)
    out = {"contract": contract, "oz_per_unit": oz, "step": unit, "risk_budget_usd": round(risk_usd, 2),
           "stop_distance": round(dist, 2), "risk_per_step_usd": round(per_unit, 2)}
    if units < unit:
        out.update(units=0, ok=False,
                   reason="the smallest size (%s %s) risks $%.2f at this stop, above the $%.2f budget"
                   % (unit if unit < 1 else int(unit), contract, per_unit, risk_usd))
        return out
    out.update(units=units, ok=True, risk_usd=round(units / unit * per_unit, 2),
               ounces=round(units * oz, 2), notional_usd=round(units * oz * entry, 2))
    return out


def size_line(s):
    if s is None:
        return None
    if not s["ok"]:
        return "Size: none, " + s["reason"] + "."
    u = ("%.2f" % s["units"]) if s["step"] < 1 else "%d" % s["units"]
    return ("Size: %s %s (%s oz), $%.2f at risk of a $%.2f budget, notional $%s."
            % (u, s["contract"], ("%g" % s["ounces"]), s["risk_usd"], s["risk_budget_usd"],
               "{:,.0f}".format(s["notional_usd"])))


# ---------------------------------------------------------------- commands

def cmd_session(a, cfg):
    sym = a.symbol or cfg["symbol"]
    now = parse_now(a.now)
    step = INTERVALS[a.interval]
    ch = load(sym, "5d", a.interval, a.offline)
    bars = closed_bars(ch["bars"], step, now)
    if not bars:
        print("%s: no closed bars yet (market closed or Yahoo sent none)." % sym)
        return 1
    last = bars[-1]
    day = now.date()
    print("%s  last %.2f at %s, %s" % (ch["symbol"], last["c"], fmt(utc_of(last["t"]) + datetime.timedelta(seconds=step)),
                                       day.isoformat()))
    for name, s, e in SESSIONS:
        r = session_range(bars, day, s, e, step)
        if r is None:
            print("  %-8s %02d:00-%02d:00 UTC  no bars yet" % (name, s, e))
        else:
            done = "" if now >= r["to"] else "  (still open)"
            print("  %-8s %02d:00-%02d:00 UTC  high %.2f  low %.2f  range %.2f%s"
                  % (name, s, e, r["high"], r["low"], r["high"] - r["low"], done))
    atr, src = daily_atr(sym, a, bars)
    if atr:
        print("  ATR(14) %.2f (%s)" % (atr, src))
    return 0


def daily_atr(sym, a, intraday):
    try:
        if a.offline_daily:
            d = load(sym, "", "", a.offline_daily)["bars"]
            return atr14(d), "daily bars"
        if not a.offline:
            d = load(sym, "1mo", "1d", None)["bars"]
            return atr14(d[:-1] if len(d) > 1 else d), "daily bars, today left out"
    except XauError:
        pass
    days = days_from_intraday(intraday)[:-1]
    if len(days) >= 2:
        return atr14(days), "only %d days from intraday bars, rough" % len(days)
    return None, None


def cmd_plan(a, cfg):
    sym = a.symbol or cfg["symbol"]
    now = parse_now(a.now)
    step = INTERVALS[a.interval]
    tick = tick_of(sym)
    spread = a.spread if a.spread is not None else float(cfg["spread"])
    ch = load(sym, "5d", a.interval, a.offline)
    bars = closed_bars(ch["bars"], step, now)
    day = now.date()
    if not bars:
        print("NO DATA  %s: no closed bars (market closed or Yahoo sent none)." % sym)
        return 1
    asia = session_range(bars, day, 0, 7, step)
    if a.setup == "asia" and asia is None:
        print("WAITING  %s: no Asia-session bars for %s yet." % (sym, day))
        return 1
    if a.setup == "level":
        if a.level is None or a.side == "auto":
            raise XauError("--setup level needs --level and --side long or short")
    start_h, end_h = 7, a.until
    t0 = datetime.datetime.combine(day, datetime.time(0)) + datetime.timedelta(hours=start_h)
    t1 = datetime.datetime.combine(day, datetime.time(0)) + datetime.timedelta(hours=end_h)
    if now < t0 + datetime.timedelta(seconds=step):
        print("WAITING  Asia range so far %.2f-%.2f; entries open at 07:00 UTC, first bar closes %s."
              % (asia["low"], asia["high"], fmt(t0 + datetime.timedelta(seconds=step))) if asia else
              "WAITING  entries open at 07:00 UTC.")
        return 1
    hi = a.level if a.setup == "level" else asia["high"]
    lo = a.level if a.setup == "level" else asia["low"]
    trig = None
    for b in bars:
        bt = utc_of(b["t"])
        if bt < t0 or bt + datetime.timedelta(seconds=step) > t1:
            continue
        if a.side in ("long", "auto") and b["c"] > hi:
            trig = ("long", b)
            break
        if a.side in ("short", "auto") and b["c"] < lo:
            trig = ("short", b)
            break
    last = bars[-1]
    if trig is None:
        msg = ("range %.2f-%.2f" % (asia["low"], asia["high"])) if a.setup == "asia" else "level %.2f" % a.level
        if now >= t1:
            print("EXPIRED  %s %s: no close beyond it between 07:00 and %02d:00 UTC." % (sym, msg, end_h))
        else:
            if a.setup == "level":
                print("WAITING  %s %s, last close %.2f (%+.2f to the level)." % (sym, msg, last["c"], a.level - last["c"]))
            else:
                print("WAITING  %s %s, last close %.2f (%+.2f to the high, %+.2f to the low)."
                      % (sym, msg, last["c"], hi - last["c"], lo - last["c"]))
        return 1

    side, b = trig
    entry = round(b["c"], 2)
    at = utc_of(b["t"]) + datetime.timedelta(seconds=step)
    sgn = 1 if side == "long" else -1
    # stop
    if a.stop_price is not None:
        raw, how = a.stop_price, "your price"
    elif a.stop == "atr":
        atr, src = daily_atr(sym, a, bars)
        if not atr:
            raise XauError("no ATR: not enough daily data (try --offline-daily or another --stop)")
        raw, how = entry - sgn * a.atr_mult * atr, "%.1f x ATR(14) %.2f, %s" % (a.atr_mult, atr, src)
    elif a.setup == "level":
        raise XauError("--setup level needs --stop atr or --stop-price (there is no Asia range to use)")
    elif a.stop == "range":
        raw, how = (asia["low"] if side == "long" else asia["high"]), "far side of the Asia range"
    else:
        raw, how = (asia["high"] + asia["low"]) / 2, "Asia range midpoint"
    stop = rnd(raw, tick, "down" if side == "long" else "up")
    if sgn * (entry - stop) <= 0:
        print("REFUSED  the stop %.2f is not %s the entry %.2f." % (stop, "below" if side == "long" else "above", entry))
        return 1
    risk = round(abs(entry - stop), 2)
    if risk < a.min_stop_x * spread:
        print("REFUSED  stop %.2f is %.2f from the entry, under %.1f x the %.2f spread: the spread alone could hit it."
              % (stop, risk, a.min_stop_x, spread))
        return 1
    target = rnd(entry + sgn * a.r * risk, tick, "down" if side == "long" else "up")

    contract = a.contract or cfg["contract"]
    bal = a.balance if a.balance is not None else cfg.get("balance")
    rp = a.risk_pct if a.risk_pct is not None else cfg.get("risk_pct")
    sz = size(entry, stop, contract, bal, rp, a.risk_usd)

    setup_txt = ("Asia range %.2f-%.2f (%.2f wide)" % (asia["low"], asia["high"], asia["high"] - asia["low"])
                 if a.setup == "asia" else "level %.2f" % a.level)
    print("TRIGGERED  %s %s  %s" % (sym, side.upper(), setup_txt))
    print("  Entry   %.2f  the %s bar closed %s it, at %s"
          % (entry, utc_of(b["t"]).strftime("%H:%M"), "above" if side == "long" else "below", fmt(at)))
    print("  Stop    %.2f  %s (risk %.2f per oz)" % (stop, how, risk))
    print("  Target  %.2f  %gR" % (target, a.r))
    if last["t"] != b["t"]:
        print("  Last close %.2f at %s: %s"
              % (last["c"], fmt(utc_of(last["t"]) + datetime.timedelta(seconds=step)),
                 "already past the target" if sgn * (last["c"] - target) >= 0 else
                 "already past the stop" if sgn * (last["c"] - stop) <= 0 else
                 "%+.2f from the entry" % (last["c"] - entry)))
    line = size_line(sz)
    if line:
        print("  " + line)
    if sz and sz["ok"] and bal and sz["notional_usd"] > 20 * bal:
        print("  WARNING  notional is %.0fx the balance: a gap past the stop loses more than planned."
              % (sz["notional_usd"] / bal))
    if sym.upper() != "XAUUSD=X":
        print("  NOTE  %s is futures; spot XAUUSD on your platform trades a few to tens of dollars lower."
              " Shift the levels by the gap you see before using them." % sym)
    if a.write:
        os.makedirs("trader", exist_ok=True)
        plan = {"symbol": sym, "side": side, "setup": a.setup, "entry": entry, "stop": stop, "target": target,
                "r": a.r, "risk_per_oz": risk, "triggered_at": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "asia": {"high": asia["high"], "low": asia["low"]} if asia else None,
                "stop_rule": how, "size": sz, "written_at": now.strftime("%Y-%m-%dT%H:%M:%SZ")}
        with open(os.path.join("trader", "xau_plan.json"), "w", encoding="utf-8") as f:
            json.dump(plan, f, indent=2)
        print("  Wrote trader/xau_plan.json")
    return 0


def cmd_size(a, cfg):
    contract = a.contract or cfg["contract"]
    bal = a.balance if a.balance is not None else cfg.get("balance")
    rp = a.risk_pct if a.risk_pct is not None else cfg.get("risk_pct")
    if a.entry == a.stop:
        raise XauError("--entry and --stop are the same price")
    s = size(a.entry, a.stop, contract, bal, rp, a.risk_usd)
    if s is None:
        raise XauError("give --balance and --risk-pct, or --risk-usd")
    if a.json:
        print(json.dumps(s, indent=2))
    else:
        print(size_line(s))
        if s["ok"] and bal and s["notional_usd"] > 20 * bal:
            print("WARNING  notional is %.0fx the balance: a gap past the stop loses more than planned."
                  % (s["notional_usd"] / bal))
    return 0 if s["ok"] else 1


def main(argv=None):
    p = argparse.ArgumentParser(description="XAUUSD session ranges, breakout plan and sizing. Never places orders.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--symbol", help="Yahoo symbol (default GC=F; XAUUSD=X for spot when available)")
        sp.add_argument("--interval", choices=sorted(INTERVALS), default="5m")
        sp.add_argument("--now", help='pretend it is this UTC time, e.g. "2026-12-02T10:30Z"')
        sp.add_argument("--offline", help="read a saved Yahoo chart JSON instead of fetching")
        sp.add_argument("--offline-daily", help="a saved daily chart JSON for the ATR")

    def sizing(sp):
        sp.add_argument("--contract", choices=sorted(CONTRACTS))
        sp.add_argument("--balance", type=float)
        sp.add_argument("--risk-pct", type=float)
        sp.add_argument("--risk-usd", type=float)

    s = sub.add_parser("session", help="today's session ranges and ATR")
    common(s)
    pl = sub.add_parser("plan", help="Asia-range breakout (or level) entry, stop, target, size")
    common(pl)
    sizing(pl)
    pl.add_argument("--setup", choices=("asia", "level"), default="asia")
    pl.add_argument("--level", type=float)
    pl.add_argument("--side", choices=("auto", "long", "short"), default="auto")
    pl.add_argument("--stop", choices=("mid", "range", "atr"), default="mid")
    pl.add_argument("--stop-price", type=float)
    pl.add_argument("--atr-mult", type=float, default=1.0)
    pl.add_argument("--r", type=float, default=2.0)
    pl.add_argument("--until", type=int, default=16, help="last UTC hour for entries (default 16)")
    pl.add_argument("--spread", type=float, help="typical spread in dollars (default 0.30)")
    pl.add_argument("--min-stop-x", type=float, default=3.0)
    pl.add_argument("--write", action="store_true")
    sz = sub.add_parser("size", help="position size for an entry and stop")
    sizing(sz)
    sz.add_argument("--entry", type=float, required=True)
    sz.add_argument("--stop", type=float, required=True)
    sz.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        cfg = config()
        if a.cmd == "plan" and not (0 < a.until <= 24 and a.until > 7):
            raise XauError("--until is a UTC hour after 7, at most 24")
        if a.cmd == "plan" and a.r <= 0:
            raise XauError("--r must be above 0")
        return {"session": cmd_session, "plan": cmd_plan, "size": cmd_size}[a.cmd](a, cfg)
    except XauError as e:
        print("ERROR  %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
