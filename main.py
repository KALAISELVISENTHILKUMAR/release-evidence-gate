"""Build and check a local release-evidence ledger with an external head pin."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys

GENESIS = "0" * 64
STAGES = ("artifact_inventory", "quality_gate", "release_decision")
HEX = re.compile(r"[0-9a-f]{64}")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def hash_json(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def read_json(file, *, max_bytes=None):
    def unique(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError(f"duplicate key: {key}")
            out[key] = value
        return out
    if max_bytes is None:
        raw = Path(file).read_text(encoding="utf-8")
    else:
        with Path(file).open("rb") as source:
            data = source.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("JSON exceeds size limit")
        raw = data.decode("utf-8")
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError(f"invalid {x}")))


def artifact(root, name, *, max_bytes=None):
    if not isinstance(name, str) or any(c in name for c in "\\\x00:"):
        raise ValueError("invalid artifact name")
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or name in ("", ".") or p.as_posix() != name:
        raise ValueError(f"non-canonical relative path: {name}")
    node = root
    for part in p.parts:
        node = node / part
        if node.is_symlink():
            raise ValueError(f"symlink not allowed: {name}")
    if not node.is_file():
        raise ValueError(f"not a regular file: {name}")
    digest = hashlib.sha256()
    size = 0
    with node.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(block)
            if max_bytes is not None and size > max_bytes:
                raise ValueError("artifact exceeds size limit")
            digest.update(block)
    return {"path": name, "sha256": digest.hexdigest(), "bytes": size}


def inventory(root, names, *, max_files=None, max_bytes=None):
    if (not isinstance(names, list) or not names or
            any(not isinstance(n, str) for n in names) or len(names) != len(set(names))):
        raise ValueError("use unique artifact paths")
    if max_files is not None and len(names) > max_files:
        raise ValueError("artifact count exceeds limit")
    return [artifact(root, name, max_bytes=max_bytes) for name in sorted(names)]


def gate(data, required):
    if (not isinstance(required, list) or not required or
            any(not isinstance(x, str) or not x for x in required) or
            len(required) != len(set(required))):
        raise ValueError("required checks must be unique and nonempty")
    if not isinstance(data, dict) or any(v not in ("pass", "fail") for v in data.values()):
        raise ValueError("checks must map names to pass/fail")
    blocked = [name for name in sorted(required) if data.get(name) != "pass"]
    return {"status": "blocked" if blocked else "approve", "unsatisfied_checks": blocked}


def build(root, plan):
    if not isinstance(plan, dict) or set(plan) != {"artifacts", "checks", "required_checks"}:
        raise ValueError("expected artifacts, checks and required_checks")
    files = inventory(root, plan["artifacts"])
    decision = gate(plan["checks"], plan["required_checks"])
    payloads = (files, {"checks": plan["checks"], "required": sorted(plan["required_checks"])},
                decision)
    entries, prior = [], GENESIS
    for index, (stage, payload) in enumerate(zip(STAGES, payloads)):
        body = {"index": index, "stage": stage, "previous": prior, "data": payload}
        prior = hash_json(body)
        entries.append({**body, "digest": prior})
    return {"schema": 1, "head": prior, "entries": entries}


def verify(root, ledger, pin, *, inventory_reader=inventory):
    if not isinstance(pin, str) or not HEX.fullmatch(pin):
        raise ValueError("expected a trusted lowercase SHA-256 head")
    if not isinstance(ledger, dict) or set(ledger) != {"schema", "head", "entries"}:
        raise ValueError("invalid ledger schema")
    if type(ledger["schema"]) is not int or ledger["schema"] != 1:
        raise ValueError("unsupported ledger schema")
    entries = ledger["entries"]
    if not isinstance(entries, list) or len(entries) != len(STAGES):
        raise ValueError("invalid ledger length")
    prior = GENESIS
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict) or set(entry) != {"index", "stage", "previous", "data", "digest"}:
            raise ValueError("invalid ledger entry")
        body = {k: entry[k] for k in entry if k != "digest"}
        if type(entry["index"]) is not int or entry["index"] != i or entry["stage"] != STAGES[i]:
            raise ValueError("unexpected event order")
        if entry["previous"] != prior or hash_json(body) != entry["digest"]:
            raise ValueError(f"chain mismatch at {STAGES[i]}")
        prior = entry["digest"]
    if prior != ledger["head"] or prior != pin:
        raise ValueError("stored head differs from the trusted pin")
    files, quality, result = (e["data"] for e in entries)
    if not isinstance(files, list) or not all(isinstance(row, dict) for row in files):
        raise ValueError("invalid artifact inventory")
    if files != inventory_reader(root, [row.get("path") for row in files]):
        raise ValueError("artifact inventory differs from the evidence")
    if not isinstance(quality, dict) or set(quality) != {"checks", "required"}:
        raise ValueError("invalid gate evidence")
    if result != gate(quality["checks"], quality["required"]):
        raise ValueError("release decision does not match the gate")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parsers = parser.add_subparsers(dest="op", required=True)
    make = parsers.add_parser("build")
    make.add_argument("plan")
    make.add_argument("--root", default=".")
    check = parsers.add_parser("verify")
    check.add_argument("ledger")
    check.add_argument("--root", default=".")
    check.add_argument("--trusted-head", required=True, help="trusted head pin file")
    args = parser.parse_args()
    try:
        root = Path(args.root).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("root must be a directory")
        if args.op == "build":
            ledger = build(root, read_json(args.plan))
            output, decision = ledger, ledger["entries"][-1]["data"]
        else:
            decision = verify(root, read_json(args.ledger),
                              Path(args.trusted_head).read_text(encoding="ascii").strip())
            output = {"verified": True, "decision": decision}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"Invalid evidence: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(output, indent=2, sort_keys=True))
    return int(decision["status"] == "blocked")


if __name__ == "__main__":
    sys.exit(main())
