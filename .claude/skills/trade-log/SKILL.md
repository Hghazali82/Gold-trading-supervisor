---
name: trade-log
description: Trade journal for this repo. Logs every trade (stock, call, put, spread) with its setup, exit plan, entry, marks, exit and reason in journal/trades.json, and measures the method: win rate, average win and loss, profit factor, expectancy in dollars and R, results by setup, open risk. Use when the user says "log my trade", "I bought", "I filled at", "I sold", "I closed", "update my position", "how am I doing", "my stats", "trade journal", or reports a fill from their broker.
---

# trade-log

```bash
T=.claude/skills/trade-log/tradelog.py
python3 $T open --symbol AMZN --kind spread --legs "+1 230C / -1 300C, 2028-01-21" --price 33.10 --qty 1 \
  --max-gain 3690 --setup "LEAPS zone" --exit-plan "TP +50-70%; weekly close < 251 or -50%; decide by 2027-10"
python3 $T open ... --status planned     # a ticket not filled yet; later: fill ID --price X, or cancel ID
python3 $T mark ID --price X             # current value, from a broker screenshot
python3 $T close ID --price X --reason "..."
python3 $T note ID "..."
python3 $T list [--all]
python3 $T stats
```

Rules:
- Log only fills the user reports (or shows in a screenshot). Never invent a fill.
- Option and spread prices are per share as the broker quotes them (33.10, not 3310).
- Every open trade needs a setup and an exit plan. Ask for them if missing; plans in
  `plans/` usually have both.
- After open, close or mark: commit journal/trades.json and push, so the log survives
  the session. The journal holds no account numbers or personal details.
- When a trade's exit plan is hit (alerts or a mark), say so plainly; the user decides.
- Report stats as measurements. Under 20 closed trades, say the sample is too small.
