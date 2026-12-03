#!/usr/bin/env python3
"""Daily 200-day watch: for each ticker in watch/200day.json, compare the latest
daily close with that day's 200-day average (recomputed every run, since the
average moves). Reports CROSSED (first close above), CONFIRMED (confirm_days
closes in a row above), HELD 10 (10 closes in a row: the entry the backtest favoured), STILL BELOW (gap in % and ATR) or FELL BACK.
Exit 0 when anything crossed or confirmed, 1 otherwise.

    python3 .claude/skills/leaps-zones/watch200.py [--file watch/200day.json]
"""
import argparse, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import leaps

p = argparse.ArgumentParser()
p.add_argument("--file", default="watch/200day.json")
a = p.parse_args()
cfg = json.load(open(a.file))
need = int(cfg.get("confirm_days", 2))
hit = False
for s in cfg["tickers"]:
    bars = leaps.fetch(s)
    time.sleep(0.3)
    if not bars or len(bars) < 230:
        print("%-5s no data" % s)
        continue
    cl = [b[3] for b in bars]
    def above(i):  # close i vs the 200-day ending at i
        return cl[i] > sum(cl[i - 199:i + 1]) / 200
    n = len(cl) - 1
    s200 = sum(cl[-200:]) / 200
    run = 0
    while run < 30 and above(n - run):
        run += 1
    was_above_before = above(n - run - 1) if run == 0 else False
    tr = [max(h - l, abs(h - pc), abs(l - pc)) for (_, h, l, _), (_, _, _, pc) in zip(bars[-14:], bars[-15:-1])]
    atr = sum(tr) / 14
    gap = (cl[-1] / s200 - 1) * 100
    day = bars[-1][0].isoformat()
    if run == 10:
        status, hit = "HELD 10", True
        msg = "10 closes in a row above: the tested entry point (fewest failed crosses)"
    elif run >= need:
        status = "CONFIRMED" if run == need else "ABOVE"
        hit = hit or run == need
        msg = "%d closes in a row above%s" % (run, "" if run > 10 else ", %d more to the 10-day hold" % (10 - run))
    elif run >= 1:
        status, hit = "CROSSED", True
        msg = "first close above, needs %d more to confirm" % (need - run)
    elif was_above_before:
        status = "FELL BACK"
        msg = "closed back under after being above"
    else:
        status = "STILL BELOW"
        msg = "%.2f ATR to go" % ((s200 - cl[-1]) / atr)
    print("%-5s %-11s close %9.2f  200d %9.2f  gap %+5.2f%%  %s  (%s)" % (s, status, cl[-1], s200, gap, msg, day))
sys.exit(0 if hit else 1)
