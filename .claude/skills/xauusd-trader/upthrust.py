#!/usr/bin/env python3
"""Wyckoff upthrust / spring backtest on gold (GC=F 1-hour bars, about 2 years from Yahoo).

    python3 upthrust.py                 # every rule variant, both sides
    python3 upthrust.py --range-bars 48 --cost 0.5

The rules, written down so they can be tested:
  Range      the high and low of the previous --range-bars 1-hour bars (default 24, a day).
             It must be a range, not a trend: its width is between 3 and 12 times the
             14-bar ATR, and the bar before the poke closed inside it.
  Upthrust   a bar's high goes above the range high by at least 0.1 ATR (the poke), and
             within --confirm bars (default 3) a bar CLOSES back below the range high.
             Short at that close.
  Spring     the mirror: a poke below the range low, then a close back above it. Long.
  Stop       beyond the poke's extreme by --buffer ATR (default 0.25).
  Targets    mid (range midpoint), far (the other side of the range), 2R.
  Time stop  out at the close of bar --max-bars (default 24) if neither is hit.
  Filter     'trend' variant: upthrusts only below the 200-bar average, springs only above.
A bar that touches both the stop and the target counts as the stop. --cost (default
$0.40 per oz, spread and slippage) comes off every trade. One trade at a time; a new
setup needs the previous trade closed.

Baseline: the same stop and target distances from random bars with a random side,
to show what the rules add over chance (it should be about minus the cost).
"""
import argparse, json, random, statistics as st, urllib.request

p = argparse.ArgumentParser()
p.add_argument("--range-bars", type=int, default=24)
p.add_argument("--confirm", type=int, default=3)
p.add_argument("--buffer", type=float, default=0.25)
p.add_argument("--max-bars", type=int, default=24)
p.add_argument("--cost", type=float, default=0.40)
p.add_argument("--symbol", default="GC=F")
p.add_argument("--part", choices=("all", "first", "second"), default="all", help="only setups in the first or second half of the data")
a = p.parse_args()

u = "https://query2.finance.yahoo.com/v8/finance/chart/%s?range=2y&interval=1h" % a.symbol.replace("=", "%3D")
r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read())["chart"]["result"][0]
q = r["indicators"]["quote"][0]
B = [(t, o, h, l, c) for t, o, h, l, c in zip(r["timestamp"], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c)]
T = [b[0] for b in B]; H = [b[2] for b in B]; L = [b[3] for b in B]; C = [b[4] for b in B]
n = len(B)
tr = [H[0] - L[0]] + [max(H[i] - L[i], abs(H[i] - C[i - 1]), abs(L[i] - C[i - 1])) for i in range(1, n)]
atr = [None] * n
for i in range(14, n):
    atr[i] = sum(tr[i - 13:i + 1]) / 14
sma200 = [None] * n
for i in range(199, n):
    sma200[i] = sum(C[i - 199:i + 1]) / 200


def walk(i, side, entry, stop, target):
    """From the bar after i: -> R after cost."""
    risk = abs(entry - stop)
    for j in range(i + 1, min(i + 1 + a.max_bars, n)):
        if (H[j] >= stop) if side < 0 else (L[j] <= stop):
            return -1 - a.cost / risk, j
        if (L[j] <= target) if side < 0 else (H[j] >= target):
            return abs(target - entry) / risk - a.cost / risk, j
    j = min(i + a.max_bars, n - 1)
    return side * (C[j] - entry) / risk - a.cost / risk, j


def setups():
    out = []
    N = a.range_bars
    i = max(N, 200) + 1
    while i < n - 2:
        A = atr[i - 1]
        hi, lo = max(H[i - N:i]), min(L[i - N:i])
        w = hi - lo
        if A and 3 * A <= w <= 12 * A and lo < C[i - 1] < hi:
            for side, poke in ((-1, H[i] > hi + 0.1 * A), (1, L[i] < lo - 0.1 * A)):
                if not poke:
                    continue
                ext = H[i] if side < 0 else L[i]
                for k in range(i, min(i + a.confirm, n - 1)):
                    ext = max(ext, H[k]) if side < 0 else min(ext, L[k])
                    if (C[k] < hi) if side < 0 else (C[k] > lo):
                        out.append({"i": k, "side": side, "entry": C[k], "hi": hi, "lo": lo,
                                    "stop": ext + side * -1 * a.buffer * A, "atr": A})
                        break
                break
        i += 1
    return out


def run(S, target_kind, trend=False):
    res, busy = [], -1
    for s in S:
        if s["i"] <= busy:
            continue
        if trend and sma200[s["i"]] is not None:
            if (s["side"] < 0 and C[s["i"]] > sma200[s["i"]]) or (s["side"] > 0 and C[s["i"]] < sma200[s["i"]]):
                continue
        e, sp, sd = s["entry"], s["stop"], s["side"]
        risk = abs(e - sp)
        tgt = {"mid": (s["hi"] + s["lo"]) / 2, "far": s["lo"] if sd < 0 else s["hi"], "2R": e + sd * 2 * risk}[target_kind]
        if sd * (tgt - e) <= 0 or risk <= 0:
            continue
        R, busy = walk(s["i"], sd, e, sp, tgt)
        res.append((sd, R, risk, abs(tgt - e) / risk))
    return res


def report(name, res):
    if not res:
        print("%-34s no trades" % name); return
    Rs = [x[1] for x in res]
    w = [x for x in Rs if x > 0]; l = [x for x in Rs if x <= 0]
    pf = sum(w) / -sum(l) if l and sum(l) else float("inf")
    print("%-34s %4d trades  win %3.0f%%  avg R %+.3f  PF %4.2f  median stop $%.1f  avg target %.2fR" % (
        name, len(Rs), 100 * len(w) / len(Rs), sum(Rs) / len(Rs), pf, st.median(x[2] for x in res),
        sum(x[3] for x in res) / len(res)))


S = setups()
if a.part != "all":
    S = [x for x in S if (x["i"] < n // 2) == (a.part == "first")]
yrs = (T[-1] - T[0]) / 31557600
print("[%s half] " % a.part if a.part != "all" else "", end="")
print("GC=F 1-hour bars: %d bars, %.1f years. Range %d bars, confirm %d, stop buffer %.2f ATR, time stop %d bars, cost $%.2f/oz."
      % (n, yrs, a.range_bars, a.confirm, a.buffer, a.max_bars, a.cost))
for tk in ("mid", "far", "2R"):
    for trend in (False, True):
        allr = run(S, tk, trend)
        tag = "target %-3s%s" % (tk, " + trend filter" if trend else "")
        report(tag + "  both", allr)
        report(tag + "  upthrust (short)", [x for x in allr if x[0] < 0])
        report(tag + "  spring (long)", [x for x in allr if x[0] > 0])
    print()
# baseline: random side and bars, same stop/target geometry as the 'mid' variant
rng = random.Random(19)
base = run(S, "mid")
rb = []
for sd, R, risk, tr_ in base * 20:
    i = rng.randrange(250, n - a.max_bars - 2)
    side = rng.choice((-1, 1))
    e = C[i]
    out, _ = walk(i, side, e, e - side * risk, e + side * tr_ * risk)
    rb.append((side, out, risk, tr_))
report("BASELINE random entries (mid geometry)", rb)
