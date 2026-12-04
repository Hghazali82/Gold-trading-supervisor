#!/usr/bin/env python3
"""Gold time machine: 10,000 replays of a gold plan from gold's own last 60 days
of 5-minute bars (Yahoo GC=F), the trader-timemachine method adapted to a
23-hour market and to both sides.

    python3 replay.py --side long  --entry 3710 --stop 3680 --target 3745
    python3 replay.py --side short --entry 3680 --stop 3710 --target 3632 --start 07:00 --until 21:00

Each replay starts at --entry at --start (UTC) and walks 5-minute bars to
--until (UTC). For each bar it draws a past bar from the same UTC time of day
(+-2 bars) at random and scales its open/high/low/close ratios to the current
price. Stop is checked before target; a bar touching both counts as the stop.
Levels can be spot prices: only ratios are used, so the futures-spot gap does
not matter.

History: on each past day with bars at --start, the same percentage distances
are applied from that day's --start price and walked on the real bars.

Seed 19 by default. A simulation of the last 60 days, not a prediction.
"""
import argparse, collections, datetime, json, random, statistics as st, sys, urllib.request

EPOCH = datetime.datetime(1970, 1, 1)
p = argparse.ArgumentParser()
p.add_argument("--side", choices=("long", "short"), required=True)
p.add_argument("--entry", type=float, required=True)
p.add_argument("--stop", type=float, required=True)
p.add_argument("--target", type=float, required=True)
p.add_argument("--start", default="07:00")
p.add_argument("--until", default="21:00")
p.add_argument("--symbol", default="GC=F")
p.add_argument("--replays", type=int, default=10000)
p.add_argument("--seed", type=int, default=19)
a = p.parse_args()
sg = 1 if a.side == "long" else -1
if sg * (a.entry - a.stop) <= 0 or sg * (a.target - a.entry) <= 0:
    sys.exit("The stop must be on the losing side of the entry and the target on the winning side.")
hm = lambda s: int(s[:2]) * 60 + int(s[3:5])
t0, t1 = hm(a.start), hm(a.until)
if t1 <= t0:
    sys.exit("--until must be later than --start (UTC, same day)")
R = abs(a.target - a.entry) / abs(a.entry - a.stop)

u = "https://query2.finance.yahoo.com/v8/finance/chart/%s?range=60d&interval=5m" % a.symbol.replace("=", "%3D")
r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read())["chart"]["result"][0]
q = r["indicators"]["quote"][0]
bars = [(EPOCH + datetime.timedelta(seconds=t), o, h, l, c) for t, o, h, l, c in
        zip(r["timestamp"], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c) and t % 300 == 0]
today = datetime.datetime.now(datetime.timezone.utc).date()
pool = collections.defaultdict(list)          # minute-of-day -> ratio tuples
days = collections.defaultdict(list)
prev = None
for t, o, h, l, c in bars:
    if t.date() != today and prev is not None and (t - prev[0]).total_seconds() == 300:
        pool[t.hour * 60 + t.minute].append((o / prev[4], h / prev[4], l / prev[4], c / prev[4]))
    if t.date() != today:
        days[t.date()].append((t.hour * 60 + t.minute, o, h, l, c))
    prev = (t, o, h, l, c)
slots = list(range(t0, t1, 5))
rng = random.Random(a.seed)

def walk(price, steps):
    """-> (outcome, R, price at --until). The path keeps going after an exit so
    the last number is where gold ended, not where the trade closed."""
    out = None
    for o, h, l, c in steps:
        hi, lo = price * h, price * l
        if out is None and ((lo <= a.stop) if sg > 0 else (hi >= a.stop)):
            out = ("stop", -1.0)
        elif out is None and ((hi >= a.target) if sg > 0 else (lo <= a.target)):
            out = ("target", R)
        price *= c
    if out is None:
        out = ("neither", sg * (price - a.entry) / abs(a.entry - a.stop))
    return out[0], out[1], price

res = []
for _ in range(a.replays):
    steps = []
    for m in slots:
        cands = [x for d in (-10, -5, 0, 5, 10) for x in pool.get(m + d, [])]
        if cands:
            steps.append(rng.choice(cands))
    res.append(walk(a.entry, steps))
n = len(res)
cnt = collections.Counter(x[0] for x in res)
tf, sf, nf = (100.0 * cnt[k] / n for k in ("target", "stop", "neither"))
green = 100.0 * sum(1 for x in res if x[0] == "target" or (x[0] == "neither" and x[1] > 0)) / n
ends = sorted(x[2] for x in res)
avgR = sum(x[1] for x in res) / n
print("%s %s %.2f, stop %.2f, target %.2f (%.2fR). %d replays %s to %s UTC, seed %d, %d past days in the pool." % (
    a.side.upper(), "XAUUSD", a.entry, a.stop, a.target, R, n, a.start, a.until, a.seed, len(days)))
print("  target first %5.1f %%\n  stop first   %5.1f %%\n  neither      %5.1f %%   still open at %s UTC\n  green        %5.1f %%"
      % (tf, sf, nf, a.until, green))
print("  Price at %s UTC: median %.2f, 90 %% between %.2f and %.2f.  Average R %+.3f" % (
    a.until, st.median(ends), ends[int(0.05 * n)], ends[int(0.95 * n)], avgR))
# history
h = collections.Counter(); hr = []
for d, bs in sorted(days.items()):
    start = [b for b in bs if b[0] == t0]
    if not start:
        continue
    base = start[0][1]
    ent, stp, tgt = base, base * a.stop / a.entry, base * a.target / a.entry
    out = ("neither", None)
    last = base
    for m, o, hh, l, c in bs:
        if m < t0 or m >= t1:
            continue
        if (l <= stp) if sg > 0 else (hh >= stp):
            out = ("stop", -1.0); break
        if (hh >= tgt) if sg > 0 else (l <= tgt):
            out = ("target", R); break
        last = c
    if out[0] == "neither":
        out = ("neither", sg * (last - ent) / abs(ent - stp))
    h[out[0]] += 1; hr.append(out[1])
if hr:
    print("History: the same distances from the %s UTC price on %d real days: %d target, %d stop, %d neither. Average R %+.3f."
          % (a.start, len(hr), h["target"], h["stop"], h["neither"], sum(hr) / len(hr)))
hit = tf + sf
if hit:
    need = 100.0 / (1 + R); got = 100.0 * tf / hit; gap = got - need
    if abs(gap) < 5:
        v = "Close to a coin flip" if abs(R - 1) < 0.05 else "Close to break-even"
    elif abs(gap) < 15:
        v = "Leans toward the " + ("target" if gap > 0 else "stop")
    else:
        v = "Strongly toward the " + ("target" if gap > 0 else "stop")
    print("%s: target first %.1f %% vs stop first %.1f %% (needs %.0f %% of the replays that hit a side, got %.0f %%)."
          % (v, tf, sf, need, got))
if nf > 40:
    print("%.1f %% of the replays hit neither by %s UTC; the price then decides those." % (nf, a.until))
