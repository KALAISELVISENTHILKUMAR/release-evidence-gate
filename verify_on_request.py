"""Revalidate current local release artifacts against a pinned evidence snapshot."""
import argparse
from functools import partial
import json
from pathlib import Path
import sys

from main import HEX, inventory, read_json, verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--trusted-head", required=True, type=Path)
    parser.add_argument("--root", default=Path("."), type=Path)
    args = parser.parse_args()
    try:
        root = args.root.resolve(strict=True)
        if not root.is_dir():
            raise ValueError("expected local artifact directory")
        if not args.ledger.is_file() or args.ledger.stat().st_size > 65536:
            raise ValueError("ledger must be a regular file ≤64 KiB")
        if not args.trusted_head.is_file() or args.trusted_head.stat().st_size > 80:
            raise ValueError("head pin must be a regular file ≤80 bytes")
        with args.trusted_head.open("rb") as pin_file:
            raw_pin = pin_file.read(81)
        if len(raw_pin) > 80:
            raise ValueError("head pin must be ≤80 bytes")
        pin = raw_pin.decode("ascii").strip()
        if not HEX.fullmatch(pin):
            raise ValueError("invalid trusted head pin")
        ledger = read_json(args.ledger, max_bytes=65536)
    except (OSError, ValueError, RecursionError) as exc:
        parser.exit(2, f"Cannot initialize verification: {exc}\n")
    bounded_inventory = partial(inventory, max_files=64, max_bytes=8 << 20)
    while line := sys.stdin.readline(33):
        if len(line) > 32:
            parser.exit(2, "command too long\n")
        if line.strip() != "check":
            result = {"error": "expected check"}
        else:
            try:
                decision = verify(root, ledger, pin, inventory_reader=bounded_inventory)
                result = {"verified": True, "decision": decision}
            except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
                result = {"verified": False, "why": str(exc)}
        print(json.dumps(result, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
