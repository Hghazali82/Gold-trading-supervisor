---
name: leaps-zones
description: LEAPS entry-zone screener. Reads two years of free Yahoo daily bars per ticker and sorts stocks by whether their long-term trend is intact (above a rising 200-day, 50-day over 200-day) and how close price is to support (50-day or 200-day average) in ATRs, with the pullback from the 52-week high, 14-week RSI and one-year volatility. Prints IN ZONE / BELOW / NEAR / EXTENDED / NO TREND with a price zone for each. Price structure only, never a recommendation; it cannot see implied volatility or earnings dates. Use when the user says "LEAPS", "leap trades", "long-dated calls", "entry zones", "which stocks are pulling back to support", or "best stocks for leaps".
---

# leaps-zones

```bash
python3 .claude/skills/leaps-zones/leaps.py              # built-in list of ~70 liquid optionable names
python3 .claude/skills/leaps-zones/leaps.py NVDA GLD NEM # your tickers
python3 .claude/skills/leaps-zones/leaps.py --json trader/leaps.json
```

Read the docstring of `leaps.py` for the exact rules. When summarising:

- Lead with the IN ZONE names, give each one's zone, support and weekly RSI.
- BELOW means support is being tested: wait for a close back in the zone.
- Say plainly that the screen does not check implied volatility (IV rank on the
  broker, prefer under ~30) or the next earnings date (avoid buying the week
  before; `/trader-analyst` covers fundamentals). Both are the user's next step.
- Never call a stock a buy. Usual LEAPS structure: 12-24 month expiry, 0.70-0.80
  delta, size so the full premium is an affordable loss.
- Needs query1/query2.finance.yahoo.com on the network.
