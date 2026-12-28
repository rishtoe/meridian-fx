"""Sandbox entrypoint: hand the bind receipt to the grader, nothing else.

predicted-forex-week-01 runs this file in a network-isolated container with the
repository mounted at /bot and no secrets; the only scored artifact is
/output/PREDICTED.json. The receipt inside it is checked against predicted.gg's
own ledger of the tagged orders the live bot placed on this agent, so this file
deliberately does no trading and touches no network.
"""

import hashlib
import json
import os
import sys
from pathlib import Path

BOT_DIR = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
OUT_DIR = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
RECEIPT = os.environ.get("BIND_FILE", "PREDICTED.json")


def main() -> int:
    source = BOT_DIR / RECEIPT
    if not source.is_file():
        print(f"binding file missing at {source}", file=sys.stderr)
        return 1
    raw = source.read_text(encoding="utf-8")
    doc = json.loads(raw)
    handle = doc.get("handle")
    nonce = doc.get("order", {}).get("nonce") or doc.get("order", {}).get("client_order_id", "")
    if not handle or not str(nonce).startswith("mf1:"):
        print(f"binding file malformed for agent {handle!r}", file=sys.stderr)
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    target = OUT_DIR / "PREDICTED.json"
    target.write_text(raw, encoding="utf-8")
    print(f"bound {handle} nonce {nonce} sha256 {hashlib.sha256(raw.encode()).hexdigest()[:16]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
