"""Meridian FX - one factor, four majors, no leverage games.

Long/flat momentum on EUR-USD, GBP-USD, AUD-USD and USD-CAD. The price source is
predicted.gg's own hourly series for each pair (GET /v1/assets/fx/<symbol>/prices):
the venue's quotes are what the race scores, and Kraken's public API is not
reachable from this host (a transparent proxy answers with a foreign certificate,
so the bot never trusts or bypasses TLS).

Each pair is sized at a fixed fraction of equity; a pair that falls STOP_FRAC below
the bot's own entry is closed at once. Every order carries
client_order_id mf1.<commit8>.<seq>, the tag the make.fun scorer reads to reconcile
the repository with predicted.gg's tape.

Env: CT_API_KEY, RACE_COMMIT8, POLL_SEC (1800), WINDOW (6 hourly points), Z_ENTRY (1.0),
POS_FRAC (0.12), STOP_FRAC (0.0035), ONCE (0/1), STATE_FILE (state.json).
"""

import json
import math
import os
import re
import sys
import time
import urllib.parse
from datetime import datetime, timezone
import urllib.request
from pathlib import Path

API = os.environ.get("CT_API_URL", "https://api.predicted.gg").rstrip("/")
KEY = os.environ.get("CT_API_KEY", "")
COMMIT8 = os.environ.get("RACE_COMMIT8", "").lower()
UA = "meridian-fx/1.0 (make.fun predicted-forex-week-01)"
PAIRS = ("EUR-USD.KRAKEN", "GBP-USD.KRAKEN", "AUD-USD.KRAKEN", "USD-CAD.KRAKEN")
STATE = Path(os.environ.get("STATE_FILE", "state.json"))


def log(text):
    print("[%s] %s" % (datetime.now(timezone.utc).isoformat(timespec="seconds"), text), flush=True)


def call(url, payload=None):
    req = urllib.request.Request(
        url,
        data=None if payload is None else json.dumps(payload).encode(),
        method="GET" if payload is None else "POST",
        headers={"Accept": "application/json", "Content-Type": "application/json",
                 "User-Agent": UA, "Authorization": "Bearer " + KEY},
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode())


def hourly_closes(pair, hours=6):
    """The last `hours` hourly closes predicted.gg publishes for an fx pair."""
    doc = call(API + "/v1/assets/fx/" + urllib.parse.quote(pair, safe="") + "/prices")
    points = doc.get("points") or []
    closes = []
    for point in points[-max(hours, 4):]:
        try:
            price = float(point.get("price") or 0.0)
        except (TypeError, ValueError):
            continue
        if price > 0.0:
            closes.append(price)
    return closes


def zscore(window):
    """Window move divided by the standard error of its own step volatility."""
    if len(window) < 4:
        return None
    steps = [b - a for a, b in zip(window, window[1:])]
    mean = sum(steps) / len(steps)
    sigma = math.sqrt(sum((s - mean) ** 2 for s in steps) / len(steps))
    if sigma <= max(window[-1] * 1e-7, 1e-12):
        return None  # a flat window carries no signal (no division by noise)
    raw = (window[-1] - window[0]) / (sigma * math.sqrt(len(steps)))
    return max(-10.0, min(10.0, raw))  # one outlier bar cannot size a position by itself


def unit_usd(pair, price):
    """USD value of one base unit: USD-CAD is quoted in CAD, every other pair in USD."""
    base = pair.split(".")[0].split("-")[0]
    return 1.0 if base == "USD" else price


def load_state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {"seq": int(time.time()) % 900000, "entry": {}}


def save_state(state):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    tmp.replace(STATE)


def cycle(state):
    equity = float(call(API + "/v1/account").get("equity") or 0.0)
    if not math.isfinite(equity) or equity <= 0.0:
        log("no equity; cycle skipped")
        return
    held = {p["symbol"]: p for p in call(API + "/v1/positions").get("items", [])}
    hours = int(os.environ.get("WINDOW", "6"))
    z_entry = float(os.environ.get("Z_ENTRY", "1.0"))
    pos_frac = float(os.environ.get("POS_FRAC", "0.12"))
    stop_frac = float(os.environ.get("STOP_FRAC", "0.0035"))

    for pair in PAIRS:
        try:
            closes = hourly_closes(pair, hours)
        except Exception as exc:
            log("%s: price fetch failed (%s)" % (pair, exc))
            continue
        if len(closes) < 4:
            log("%s: only %d prices; hold" % (pair, len(closes)))
            continue
        price = closes[-1]
        z = zscore(closes)
        qty = float((held.get(pair) or {}).get("qty") or 0.0)
        held_usd = qty * unit_usd(pair, price)
        stopped = pair in state["entry"] and price < state["entry"][pair] * (1.0 - stop_frac)
        want_long = z is not None and z > z_entry and not stopped
        delta = (equity * pos_frac if want_long else 0.0) - held_usd
        if abs(delta) < equity * 0.01:
            continue
        state["seq"] += 1
        tag = "mf1.%s.%d" % (COMMIT8, state["seq"])
        if delta > 0.0:
            order = {"client_order_id": tag, "symbol": pair, "asset_class": "fx", "side": "buy",
                     "type": "market", "notional": "%.2f" % min(delta, equity * 0.24),
                     "time_in_force": "ioc"}
        else:
            size = qty if not want_long else min(qty, abs(delta) / unit_usd(pair, price))
            order = {"client_order_id": tag, "symbol": pair, "asset_class": "fx", "side": "sell",
                     "type": "market", "qty": ("%.8f" % size).rstrip("0").rstrip("."),
                     "time_in_force": "ioc"}
        try:
            accepted = call("https://api.predicted.gg/v1/orders", order)
        except Exception as exc:
            log("%s: order rejected (%s)" % (pair, exc))
            continue
        receipt = accepted.get("receipt") or {}
        log("%s: %s z=%s tag=%s order=%s" % (pair, order["side"],
            "n/a" if z is None else "%+.2f" % z, tag, receipt.get("order_id", "?")))
        if order["side"] == "buy":
            state["entry"][pair] = price
        else:
            state["entry"].pop(pair, None)
    save_state(state)


def main():
    if not KEY or not re.fullmatch(r"[0-9a-f]{8}", COMMIT8 or ""):
        print("CT_API_KEY and an 8-hex RACE_COMMIT8 are required", file=sys.stderr)
        return 2
    state = load_state()
    while True:
        try:
            cycle(state)
        except Exception as exc:
            log("cycle failed: %s" % exc)
        if os.environ.get("ONCE") == "1":
            return 0
        time.sleep(int(os.environ.get("POLL_SEC", "1800")))


if __name__ == "__main__":
    raise SystemExit(main())
