"""Sandbox entrypoint: hand the bind receipt to the grader and nothing else.

predicted-forex-week-01 runs this file in a network-isolated container with the
repository at /bot; the only scored artifact is /output/PREDICTED.json, which is
read back from predicted.gg's own ledger of the tagged orders below.
"""

import json
import os
import sys
from pathlib import Path

BOT_DIR = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
OUT_DIR = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))


def main() -> int:
    receipt = BOT_DIR / "PREDICTED.json"
    if not receipt.is_file():
        print(f"binding file missing at {receipt}", file=sys.stderr)
        return 1
    doc = json.loads(receipt.read_text(encoding="utf-8"))
    handle = doc.get("handle")
    nonce = (doc.get("order") or {}).get("client_order_id", "")
    if not handle or not nonce.startswith("mf1:"):
        print(f"binding file is malformed for agent {handle!r}", file=sys.stderr)
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "PREDICTED.json").write_text(receipt.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"bound {handle} ({nonce})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
