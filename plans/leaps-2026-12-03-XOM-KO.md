# LEAPS tickets: XOM + KO (written 2026-12-03 after the close)

Budget $5,000. Premiums are Black-Scholes ESTIMATES (no option chain access):
check the real bid/ask on the broker before entering. Not financial advice.

| | XOM | KO |
|---|---|---|
| Contract | XOM Jan 21 2028 142.5 Call | KO Jan 21 2028 87.5 Call |
| OCC symbol | XOM280121C00142500 | KO280121C00087500 |
| Order | Buy to open, 1 contract, LIMIT, day | Buy to open, 1 contract, LIMIT, day |
| Stock at write-up | $161.37 | $94.85 |
| Estimated price | $31.40-36.80 (~$34.05) | $13.55-16.75 (~$15.10) |
| Do not pay above | $36.80 ($3,680) | $16.75 ($1,675) |
| Delta (est.) | ~0.76 | ~0.74 |
| Breakeven at expiry | ~$176.55 | ~$102.61 |
| Max loss | the premium paid | the premium paid |
| Entry zone | 155.52-162.39 (200-day 157.24) | 92.12-95.79 (50-day 93.04) |
| Thesis exit | weekly close under 155.52 | weekly close under 92.12 |
| Time exit | close or roll by Jul 2027 (~6 months left) | same |

Total at the estimates: ~$4,915. If both fill at the cap: $5,355, over budget,
so if the first fills high, skip or lower the second.

Entry method: limit at the bid/ask midpoint, wait 5-10 minutes, then move up
$0.10-0.20 at a time; never above the cap. Avoid the first 15 minutes after the open.
Before entering: IV rank (prefer under ~30) and the next earnings date
(both usually report late Jan / early Feb 2027).

Alerts set (trader-alerts): xom-leaps-broken 155.52, ko-leaps-broken 92.12,
xom-leaps-breakeven 176.55, ko-leaps-breakeven 102.61.
