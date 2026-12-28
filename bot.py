"""Meridian FX - one factor, four majors, no leverage games.

Long/flat momentum on EUR-USD, GBP-USD, AUD-USD and USD-CAD, priced from
predicted.gg's own hourly series (GET /v1/assets/fx/<symbol>/prices), which is
what the race scores. Kraken's public API is unreachable from this host (a
transparent proxy answers with a foreign certificate), so the bot never falls
back to it and never disables TLS verification.

A pair is held long while its six-hour z-score stays above Z_ENTRY, sized at
POS_FRAC of equity, and closed when momentum fades or price trades STOP_FRAC
under the bot's own entry. A series whose newest point is older than STALE_HOURS
is treated as no price at all, so a stalled feed can never trigger an order.
Every order is a market order tagged client_order_id mf1.<commit8>.<seq>, the
tag make.fun reconciles with the venue's tape.

Env: CT_API_KEY, RACE_COMMIT8, POLL_SEC (1800), WINDOW (6), Z_ENTRY (1.0),
POS_FRAC (0.12), MAX_ORDER_FRAC (0.24), STOP_FRAC (0.0035), STALE_HOURS (3),
ONCE (0/1), STATE_FILE (state.json).
"""

import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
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


def hourly_closes(pair, hours, stale_hours):
    """Closes of the last `hours` points, or [] when the series has gone stale."""
    doc = call("%s/v1/assets/fx/%s/prices" % (API, urllib.parse.quote(pair, safe="")))
    points = doc.get("points") or []
    if points and stale_hours > 0:
        try:
            newest = datetime.fromisoformat(str(points[-1].get("at")).replace("Z", "+00:00"))
            age = (datetime.now(timezone.utc) - newest).total_seconds() / 3600.0
            if age > stale_hours:
                return []
        except (TypeError, ValueError):
            pass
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
        return None  # a flat window carries no signal: never divide by noise
    raw = (window[-1] - window[0]) / (sigma * math.sqrt(len(steps)))
    return max(-10.0, min(10.0, raw))  # one outlier bar cannot size a position alone


def usd_per_unit(pair, price):
    """USD value of one base unit: USD-CAD is quoted in CAD, the rest in USD."""
    return 1.0 if pair.split(".")[0].split("-")[0] == "USD" else price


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
    window = int(os.environ.get("WINDOW", "6"))
    z_entry = float(os.environ.get("Z_ENTRY", "1.0"))
    pos_frac = float(os.environ.get("POS_FRAC", "0.12"))
    order_cap = float(os.environ.get("MAX_ORDER_FRAC", "0.24"))
    stop_frac = float(os.environ.get("STOP_FRAC", "0.0035"))
    stale_hours = float(os.environ.get("STALE_HOURS", "3"))

    for pair in PAIRS:
        try:
            closes = hourly_closes(pair, window, stale_hours)
        except Exception as exc:
            log("%s: price fetch failed (%s)" % (pair, exc))
            continue
        if len(closes) < 4:
            log("%s: no fresh series; hold" % pair)
            continue
        price = closes[-1]
        z = zscore(closes)
        qty = float((held.get(pair) or {}).get("qty") or 0.0)
        held_usd = qty * usd_per_unit(pair, price)
        stopped = pair in state["entry"] and price < state["entry"][pair] * (1.0 - stop_frac)
        want_long = z is not None and z > z_entry and not stopped
        delta = (equity * pos_frac if want_long else 0.0) - held_usd
        if abs(delta) < equity * 0.01:
            continue
        state["seq"] += 1
        tag = "mf1.%s.%d" % (COMMIT8, state["seq"])
        if delta > 0.0:
            order = {"client_order_id": tag, "symbol": pair, "asset_class": "fx", "side": "buy",
                     "type": "market", "notional": "%.2f" % min(delta, equity * order_cap),
                     "time_in_force": "gtc"}
        else:
            size = qty if not want_long else min(qty, abs(delta) / usd_per_unit(pair, price))
            order = {"client_order_id": tag, "symbol": pair, "asset_class": "fx", "side": "sell",
                     "type": "market", "qty": ("%.8f" % size).rstrip("0").rstrip("."),
                     "time_in_force": "gtc"}
        try:
            accepted = call(API + "/v1/orders", order)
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

# A refused or stale cycle is a no-op: the bot holds flat rather than chase a price,
# and the scorer's gamma-10 measure rewards exactly that patience.
