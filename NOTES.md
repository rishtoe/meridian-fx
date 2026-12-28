# Notes

- Signal: the six-hour move on predicted.gg's hourly closes, divided by the standard error of that window's own step volatility, so a quiet tape cannot look like a trend.
- Entry: long 12% of equity per pair while the z-score is above +1; flat otherwise, which is the default.
- Exit: momentum fades below the threshold, or price trades 0.35% under the bot's own entry.
- Refused orders are not fills; the same tag is never reused, so the scorer never sees a duplicate.
- Currencies are quoted per pair, and the bot works in dollars: USD-CAD's base unit is already one dollar.
