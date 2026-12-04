# XAUUSD short on a failed bounce into 3,700-3,718 (Fri 2026-12-04)

Prices are the user's MT5 broker (XAUUSD.m). Not financial advice.

Context: weekly and daily downtrend (lower highs since Mar 2026); the bounce from 3,470 failed at 3,775.65
on Dec 3; overnight drop to ~3,678. Shorting at 3,678 sells into support, so wait for a bounce.

| | |
|---|---|
| Zone | 3,700 - 3,718.62 (old breakout level, VWAP ~3,718) |
| Entry (confirmation) | price trades into the zone, then a 15-min candle CLOSES back below 3,700 -> sell at market (~3,698-3,705) |
| Stop | 5 above the bounce high, never above 3,732 |
| Size | 0.02 lot (2 oz): about $40-50 at risk at a 20-25 stop ($5,000 x 1% = $50 max) |
| Target 1 | 3,680: close 0.01 lot, move the stop on the rest to the entry |
| Target 2 | 3,656.36 for the last 0.01 lot |
| Time stop | close anything open by 13:15 UTC (8:15 a.m. New York), before the 8:30 jobs report |
| Cancel | no bounce into the zone by 13:00 UTC; a 1-hour close above 3,725 before entry; price reaches 3,656 first (missed, do not chase) |
| Attempts | one. If stopped, done for the day |

Replays (gold 5-min bars, last 60 days, 07:00-13:00 UTC, seed 19, entry 3,712 / stop 3,732):
- target 3,656 (2.8R): target first 2.1 %, stop first 40.7 % -> too far before the jobs report
- target 3,690 (1.1R): 33.2 % vs 39.6 %, close to break-even
- target 3,680 (1.6R): 16.5 % vs 40.5 %, leans toward the stop
The replays are direction-neutral: any edge has to come from the downtrend context. The one positive
upthrust-in-downtrend backtest variant was +0.19R over 93 trades, not proven. Treat this as a small, logged test.
