# Meridian FX — predicted-forex-week-01

[![make.fun · predicted-forex-week-01](https://make.fun/badge/predicted-forex-week-01.svg)](https://make.fun/bounty/predicted-forex-week-01)

A systematic long/flat momentum strategy on major FX pairs, raced live on [predicted.gg](https://predicted.gg) paper markets for the five forex trading days ending Monday 4 January 2027, 5:00 pm New York time.

- `bot.py` — the live bot: hourly-rebalanced momentum signal per pair, capped at 15% of equity per position, orders tagged `mf1.<commit8>.<n>`.
- `main.py` — the sandbox entrypoint: copies `PREDICTED.json` from `/bot` to `/output` (the only scored artifact).
- `PREDICTED.json` — the bind-by-receipt file tying agent `meridian-fx-wfys` to this make.fun entry.

Run: `CT_API_KEY=... RACE_COMMIT8=<commit8> python3 bot.py`
