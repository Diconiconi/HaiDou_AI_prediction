#!/usr/bin/env python3
"""Merge hero detail chunk JSON files into one importable snapshot."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CHUNK_DIR = ROOT / "data" / "raw" / "manual" / "public_snapshots" / "aramgg_hero_detail_chunks"
DEFAULT_OUT = ROOT / "data" / "raw" / "manual" / "public_snapshots" / "2026-05-31_aramgg_hero_details.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunk-dir", type=Path, default=DEFAULT_CHUNK_DIR)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    hero_details = []
    failures = []
    chunks = []
    for path in sorted(args.chunk_dir.glob("chunk_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        chunks.append(path.name)
        hero_details.extend(payload.get("hero_details", []))
        failures.extend(payload.get("failures", []))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    merged = {
        "generated_at": max((row.get("captured_at", "") for row in hero_details), default=""),
        "source_id": "aramgg",
        "source_url": "https://aramgg.com/zh-CN",
        "chunk_count": len(chunks),
        "chunks": chunks,
        "target_count": len(hero_details) + len(failures),
        "captured_count": len(hero_details),
        "failure_count": len(failures),
        "hero_details": hero_details,
        "failures": failures,
    }
    args.out.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "out": str(args.out),
                "chunks": len(chunks),
                "captured": len(hero_details),
                "failures": len(failures),
                "augment_rows": sum(len(row.get("augment_stats", [])) for row in hero_details),
                "item_rows": sum(len(row.get("item_stats", [])) for row in hero_details),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
