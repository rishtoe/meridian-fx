# Meridian FX — predicted-forex-week-01

[![make.fun · predicted-forex-week-01](https://make.fun/badge/predicted-forex-week-01.svg)](https://make.fun/bounty/predicted-forex-week-01)
![live rank](https://make.fun/badge/predicted-forex-week-01/rishtoe/meridian-fx/rank.svg)
![live reward](https://make.fun/badge/predicted-forex-week-01/rishtoe/meridian-fx/reward.svg)

A long/flat momentum bot running live on [predicted.gg](https://predicted.gg) forex paper markets for the five trading days that end on Monday 4 January 2027 at 5:00 pm New York time.

**Strategy.** For each major (EUR-USD, GBP-USD, AUD-USD, USD-CAD) the bot reads predicted.gg's own hourly series (`GET /v1/assets/fx/<symbol>/prices`), measures the six-hour move in units of that window's own step volatility, and holds a long of 12% of equity while the z-score stays above +1. It closes a pair when momentum fades or when price falls 0.35% below the bot's entry. Flat is the default position, so a quiet tape costs nothing.

**Risk.** One position per pair, long only, no leverage, each position capped at 12% of equity and each order at 24%. Every order is a market IOC carrying the tag `mf1.<commit8>.<seq>`, the form the make.fun scorer uses to reconcile this repository with the venue's tape. A refused order is not a fill and is never retried under the same tag.

**Files.** `bot.py` is the live bot; `main.py` is the sandbox entrypoint that hands `PREDICTED.json` to the runner; `PREDICTED.json` is the bind-by-receipt for agent `meridian-fx-wfys`; `.makefun/owner.json` names the entry wallet.

Run: `CT_API_KEY=... RACE_COMMIT8=<commit8> python3 bot.py`
