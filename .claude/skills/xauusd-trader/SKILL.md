---
name: xauusd-trader
description: XAUUSD (gold) day-trade planner. Reads free Yahoo 5-minute gold bars (GC=F futures by default, XAUUSD=X spot when Yahoo has it), shows the Asia, London and New York session ranges and the 14-day ATR, calls an Asia-range breakout (long or short) on the first completed bar that closes outside the range during London, sets the stop (range midpoint, far side, ATR multiple or your price) and a 2R target, and sizes the trade in spot lots, GC or MGC contracts from your balance and risk percent. Writes trader/xau_plan.json. Never places an order. Use when the user says "trade gold", "XAUUSD", "gold setup", "Asia range breakout", "London breakout on gold", "where's my stop on gold", "how many lots", "size my gold trade", or "what's gold doing".
---

# xauusd-trader

Gold trades almost around the clock, so a stock-market opening range does not
fit it. The usual day-trade structure is the **Asia session range**
(00:00-07:00 UTC): quiet, often tight, and London (from 07:00 UTC) tends to
break it. This skill measures that range, says when a bar closes outside it,
plans the stop and target, and sizes the position. It never sends an order.

```bash
python3 .claude/skills/xauusd-trader/xau.py --help
```

## Steps

1. **Session check.** `xau.py session` shows the last price, each session's
   high, low and width today, and the ATR(14). Say whether the Asia range is
   narrow or wide against the ATR: a range under about a quarter of the ATR
   leaves room for a breakout; one near the full ATR has used the day's move.
2. **Plan.** `xau.py plan` (add `--balance 10000 --risk-pct 1` to size it).
   - `WAITING`: give the range and how far price is from each side.
   - `TRIGGERED`: give side, entry, stop, target, R, size and the trigger time
     in UTC and New York time. If the last close is already past the target
     or the stop, say the trade is gone, not that it is live.
   - `EXPIRED` (no break by 16:00 UTC) or `REFUSED` (stop inside the spread,
     or on the wrong side): say so and stop.
   - Options: `--side long|short`, `--stop mid|range|atr` or `--stop-price`,
     `--r 1.5`, `--setup level --level 4210 --side long --stop-price 4200`,
     `--contract lot|GC|MGC`, `--spread 0.35`, `--write`.
3. **Futures vs spot.** GC=F trades above spot XAUUSD (carry). Always tell the
   user to shift the levels by the gap on their own platform, or run with
   `--symbol XAUUSD=X` if Yahoo serves it.
4. **Event risk.** Before a plan, look for US data due during the trade (CPI,
   NFP, FOMC, PCE: 13:30 UTC releases, 19:00 UTC for FOMC). Name the source.
   A stop does not protect against a spike or gap through it.
5. **Handing off.** Alpaca cannot trade spot gold or COMEX futures. The plan is
   for the user to enter on their own platform; `/trader-alerts` can watch the
   levels on GLD if they want an alert.

## The rules

- Entries need a **completed bar's close** outside the range. A wick is not one.
- Stops round **away** from the entry, targets **toward** it, sizes **down**.
- A stop under 3x the spread is refused, not tightened or widened by the tool.
- When the smallest unit (0.01 lot, 1 MGC, 1 GC) risks more than the budget,
  size is none. Never suggest moving the stop to make a size fit.
- A notional above 20x the balance gets a leverage warning.
- Risk per trade is capped at 5% by the tool. Mention 0.5-1% as the usual range.

## Settings

`trader/config.json` (optional):

```json
{"xau": {"symbol": "GC=F", "spread": 0.30, "contract": "lot", "balance": 10000, "risk_pct": 1}}
```

## Data

Yahoo's chart JSON is free, unofficial and delayed. If it does not answer,
say so; `--offline FILE` replays a saved chart (see `tests/fixtures/gc_5m.json`,
a generated test day, not real prices) and `--now` sets the clock.

## Safety

Education and tooling, not financial advice. Leveraged gold trading can lose
more than the stop suggests. This skill only reads prices and does arithmetic.
