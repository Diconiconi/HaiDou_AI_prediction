#!/usr/bin/env python3
"""Export aramgg champion detail page targets from the local champion table."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "db" / "sqlite" / "hextech_aram.db"
OUT_PATH = ROOT / "data" / "processed" / "static" / "aramgg_champion_targets.json"


def main() -> int:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT champion_key, champion_id, name, title
            FROM champions
            WHERE patch = (SELECT value FROM app_metadata WHERE key = 'latest_patch')
              AND champion_id IS NOT NULL
            ORDER BY champion_id
            """
        ).fetchall()
    finally:
        conn.close()

    targets = [
        {
            "champion_key": row["champion_key"],
            "champion_id": row["champion_id"],
            "name": row["name"],
            "title": row["title"],
            "source_url": f"https://aramgg.com/zh-CN/champion-stats/{row['champion_id']}",
        }
        for row in rows
    ]
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(targets, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"target_count": len(targets), "out": str(OUT_PATH)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
