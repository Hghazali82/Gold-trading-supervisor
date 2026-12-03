#!/usr/bin/env python3
"""LEAPS entry-zone screener. Standard library only. It never places an order.

    python3 leaps.py                       # the built-in list of liquid optionable stocks
    python3 leaps.py NVDA MSFT GLD NEM     # your own tickers
    python3 leaps.py --json out.json       # every row, machine readable

For each ticker it reads two years of daily bars (Yahoo chart JSON) and asks:
  trend     close above a RISING 200-day average (slope over 20 days > 0) and
            the 50-day above the 200-day
  zone      how far the close is above its nearest support, the 50-day or the
            200-day average, in 14-day ATRs. Within 1.5 ATR = in the zone.
  pullback  drop from the 52-week high (5-25% is a pullback, under 5% is near
            the high, over 25% is damage)
  weekly    14-week RSI (35-55 = cooled off inside an uptrend)
  vol       one-year realised volatility: a rough stand-in for option cost
            (it is NOT implied volatility; check IV rank on your broker)

Status:
  IN ZONE    trend intact, -0.5 to +1.5 ATR from support, pulled back 5-25%
  BELOW      trend intact but the close is more than 0.5 ATR under support:
             support is being tested; wait for a close back inside the zone
  NEAR       trend intact, 1.5-3 ATR above support
  EXTENDED   trend intact, more than 3 ATR above support or under 5% off the high
  NO TREND   below a falling 200-day, or 50-day under 200-day
A score orders the IN ZONE, BELOW and NEAR rows: closer to support, RSI nearer 45,
a steeper 200-day slope and lower volatility each add to it.
This is a screen of price structure, not a recommendation.
"""

import argparse
import datetime
import json
import math
import sys
import time
import urllib.error
import urllib.request

UA = "Mozilla/5.0 (compatible; leaps-zones-skill/1.0)"
UNIVERSE = (
    "AAPL MSFT NVDA GOOGL AMZN META AVGO TSM ORCL CRM ADBE AMD QCOM TXN MU INTC ASML NFLX "
    "V MA JPM BAC GS MS WFC BRK-B AXP "
    "LLY UNH JNJ ABBV MRK PFE TMO ISRG "
    "COST WMT HD MCD NKE SBUX KO PEP PG DIS "
    "XOM CVX COP CAT DE GE BA LMT RTX UPS "
    "TSLA UBER SHOP PLTR PANW CRWD NOW "
    "SPY QQQ IWM GLD SLV NEM GOLD AEM"
).split()


def fetch(sym):
    url = "https://query2.finance.yahoo.com/v8/finance/chart/%s?range=2y&interval=1d" % sym
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                d = json.loads(r.read().decode())
            res = d["chart"]["result"][0]
            q = res["indicators"]["quote"][0]
            bars = []
            for i, t in enumerate(res.get("timestamp") or []):
                c, h, l = q["close"][i], q["high"][i], q["low"][i]
                if None in (c, h, l):
                    continue
                bars.append((datetime.date.fromtimestamp(t), h, l, c))
            return bars
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(5)
                continue
            return None
        except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError, IndexError):
            time.sleep(1)
    return None


def sma(xs, n):
    return sum(xs[-n:]) / n if len(xs) >= n else None


def rsi(closes, n=14):
    if len(closes) <= n:
        return None
    gains = losses = 0.0
    for a, b in zip(closes[:n], closes[1:n + 1]):
        gains += max(b - a, 0)
        losses += max(a - b, 0)
    ag, al = gains / n, losses / n
    for a, b in zip(closes[n:], closes[n + 1:]):
        ag = (ag * (n - 1) + max(b - a, 0)) / n
        al = (al * (n - 1) + max(a - b, 0)) / n
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


def analyse(sym, bars):
    if not bars or len(bars) < 260:
        return {"symbol": sym, "status": "NO DATA"}
    closes = [b[3] for b in bars]
    c = closes[-1]
    s50, s200 = sma(closes, 50), sma(closes, 200)
    s200_prev = sum(closes[-220:-20]) / 200
    slope = (s200 / s200_prev - 1) * 100            # % change of the 200-day over 20 days
    trs = [max(h - l, abs(h - pc), abs(l - pc)) for (_, h, l, _), (_, _, _, pc) in zip(bars[-14:], bars[-15:-1])]
    atr = sum(trs) / 14
    hi52 = max(b[1] for b in bars[-252:])
    off_high = (1 - c / hi52) * 100
    weekly, wk = [], None
    for d, _, _, cl in bars:
        k = d.isocalendar()[:2]
        if k != wk:
            weekly.append(cl)
            wk = k
        else:
            weekly[-1] = cl
    wrsi = rsi(weekly)
    rets = [math.log(b / a) for a, b in zip(closes[-253:-1], closes[-252:])]
    mu = sum(rets) / len(rets)
    vol = math.sqrt(sum((r - mu) ** 2 for r in rets) / (len(rets) - 1)) * math.sqrt(252) * 100
    supports = [("50d", s50), ("200d", s200)]
    below = [(n, v) for n, v in supports if v <= c * 1.0]
    if below:
        name, sup = max(below, key=lambda x: x[1])
    else:
        name, sup = "200d", s200
    dist_atr = (c - sup) / atr
    trend = s200_prev < s200 and s50 > s200 and c > s200 * 0.97
    if not trend:
        status = "NO TREND"
    elif dist_atr < -0.5:
        status = "BELOW"
    elif dist_atr <= 1.5 and 5 <= off_high <= 25:
        status = "IN ZONE"
    elif dist_atr <= 3 and off_high >= 5:
        status = "NEAR"
    else:
        status = "EXTENDED"
    score = None
    if status in ("IN ZONE", "NEAR", "BELOW"):
        score = round(100 - 12 * max(dist_atr, 0) - 0.8 * abs((wrsi or 45) - 45)
                      + 6 * min(slope, 5) - 0.4 * vol, 1)
    return {"symbol": sym, "status": status, "close": round(c, 2), "date": bars[-1][0].isoformat(),
            "sma50": round(s50, 2), "sma200": round(s200, 2), "sma200_slope_pct_20d": round(slope, 2),
            "atr14": round(atr, 2), "support": name, "support_price": round(sup, 2),
            "atr_above_support": round(dist_atr, 2), "off_52w_high_pct": round(off_high, 1),
            "weekly_rsi": round(wrsi, 1) if wrsi is not None else None, "vol_1y_pct": round(vol, 1),
            "zone_low": round(sup - 0.5 * atr, 2), "zone_high": round(sup + 1.5 * atr, 2), "score": score}


def main():
    p = argparse.ArgumentParser(description="LEAPS entry-zone screener (price structure only).")
    p.add_argument("tickers", nargs="*")
    p.add_argument("--json")
    a = p.parse_args()
    syms = [t.upper() for t in a.tickers] or UNIVERSE
    rows = []
    for s in syms:
        rows.append(analyse(s, fetch(s)))
        time.sleep(0.3)
    order = {"IN ZONE": 0, "BELOW": 1, "NEAR": 2, "EXTENDED": 3, "NO TREND": 4, "NO DATA": 5}
    rows.sort(key=lambda r: (order[r["status"]], -(r.get("score") or 0)))
    print("%-6s %-9s %9s %5s %-5s %9s %8s %6s %5s %5s  %s" % (
        "TICKER", "STATUS", "CLOSE", "SCORE", "SUPP", "SUPPORT", "ATRabove", "OFFHI", "wRSI", "VOL", "ZONE"))
    for r in rows:
        if r["status"] == "NO DATA":
            print("%-6s NO DATA" % r["symbol"])
            continue
        print("%-6s %-9s %9.2f %5s %-5s %9.2f %8.2f %5.1f%% %5s %4.0f%%  %.2f-%.2f" % (
            r["symbol"], r["status"], r["close"], "" if r["score"] is None else "%.0f" % r["score"],
            r["support"], r["support_price"], r["atr_above_support"], r["off_52w_high_pct"],
            r["weekly_rsi"], r["vol_1y_pct"], r["zone_low"], r["zone_high"]))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rows, f, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
