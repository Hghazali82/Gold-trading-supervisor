#!/usr/bin/env python3
"""Gold level alerts without stored state: reads watch/gold_alerts.json and
reports every level that a GC=F 5-minute bar crossed within the last --minutes
(default 65), using bar highs and lows, so a wick that crossed between two
checks is still caught. Spot levels are converted with futures_minus_spot.
Exit 0 when something crossed.

    python3 .claude/skills/xauusd-trader/levels.py [--minutes 65]
"""
import argparse, datetime, json, sys, urllib.request
p = argparse.ArgumentParser(); p.add_argument("--minutes", type=int, default=65); p.add_argument("--file", default="watch/gold_alerts.json")
a = p.parse_args()
cfg = json.load(open(a.file)); gap = cfg["futures_minus_spot"]
r = json.loads(urllib.request.urlopen(urllib.request.Request(
    "https://query2.finance.yahoo.com/v8/finance/chart/GC%3DF?range=1d&interval=5m", headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read())["chart"]["result"][0]
q = r["indicators"]["quote"][0]
now = datetime.datetime.now(datetime.timezone.utc).timestamp()
bars = [(t, h, l, c) for t, h, l, c in zip(r["timestamp"], q["high"], q["low"], q["close"]) if None not in (h, l, c) and t >= now - a.minutes * 60]
if not bars:
    print("No GC=F bars in the last %d minutes (market closed or Yahoo lagging)." % a.minutes); sys.exit(1)
last = bars[-1]; ts = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%H:%M UTC")
print("GC=F last %.2f at %s (spot about %.2f). Window: last %d minutes." % (last[3], ts(last[0]), last[3] - gap, a.minutes))
hit = False
for al in cfg["alerts"]:
    f = al["level"] + gap
    for t, h, l, c in bars:
        if (al["dir"] == "down" and l <= f) or (al["dir"] == "up" and h >= f):
            hit = True
            print("ALERT spot %.2f %s, at %s: %s" % (al["level"], "crossed DOWN" if al["dir"] == "down" else "crossed UP", ts(t), al["why"]))
            break
if not hit:
    print("No alert level crossed.")
sys.exit(0 if hit else 1)
