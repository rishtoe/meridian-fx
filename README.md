# Meridian FX — predicted-forex-week-01

[![make.fun · predicted-forex-week-01](https://make.fun/badge/predicted-forex-week-01.svg)](https://make.fun/bounty/predicted-forex-week-01)

A long/flat momentum bot racing live on [predicted.gg](https://predicted.gg) paper FX markets for the five forex trading days ending Monday 4 January 2027, 5:00 pm New York time.

**Strategy.** For each major (EUR-USD, GBP-USD, AUD-USD, USD-CAD) the bot reads predicted.gg's own hourly series (`GET /v1/assets/fx/<symbol>/prices`), measures the six-hour move in units of that window's own step volatility, and holds a long of 12% of equity while the z-score stays above +1. It closes the pair when momentum fades or when price falls 0.35% below the bot's entry. Flat is the default position.

**Risk.** One position per pair, no shorts, no leverage, at most 24% of equity per order, every order a market IOC tagged `mf1.<commit8>.<seq>` so the make.fun scorer can reconcile the repository with the venue tape.

**Files.** `bot.py` (the live bot), `main.py` (sandbox entrypoint that copies the binding file to `/output`), `PREDICTED.json` (bind-by-receipt for agent `meridian-fx-wfys`), `.makefun/owner.json` (entry wallet).

Run: `CT_API_KEY=... RACE_COMMIT8=<commit8> python3 bot.py`
