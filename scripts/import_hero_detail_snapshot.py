#!/usr/bin/env python3
"""Import manually captured hero detail page snapshots into SQLite."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "db" / "sqlite" / "hextech_aram.db"
MIGRATION_PATH = ROOT / "src" / "database" / "migrations" / "001_public_stats.sql"


def json_dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def import_details(path: Path, db_path: Path) -> dict[str, int]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(MIGRATION_PATH.read_text(encoding="utf-8"))
        summary = {"hero_details": 0, "augment_stats": 0, "item_stats": 0}

        for row in payload["hero_details"]:
            cur = conn.execute(
                """
                INSERT INTO public_hero_detail_snapshots
                  (source_id, source_name, source_url, champion_key, champion_id,
                   champion_display_name, champion_alias, page_title, patch_label,
                   tier, winrate, pickrate, build_archetypes_json,
                   related_articles_json, captured_at, capture_method, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["source_id"],
                    row["source_name"],
                    row["source_url"],
                    row.get("champion_key"),
                    row.get("champion_id"),
                    row["champion_display_name"],
                    row.get("champion_alias"),
                    row.get("page_title"),
                    row.get("patch_label"),
                    row.get("tier"),
                    row.get("winrate"),
                    row.get("pickrate"),
                    json_dumps(row.get("build_archetypes", [])),
                    json_dumps(row.get("related_articles", [])),
                    row["captured_at"],
                    row["capture_method"],
                    row.get("notes"),
                ),
            )
            detail_snapshot_id = int(cur.lastrowid)
            summary["hero_details"] += 1

            for stat in row.get("augment_stats", []):
                conn.execute(
                    """
                    INSERT INTO public_hero_augment_stats
                      (detail_snapshot_id, rank, augment_name, augment_url,
                       tier, winrate, pickrate)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        detail_snapshot_id,
                        stat["rank"],
                        stat["augment_name"],
                        stat.get("augment_url"),
                        stat.get("tier"),
                        stat.get("winrate"),
                        stat.get("pickrate"),
                    ),
                )
                summary["augment_stats"] += 1

            for stat in row.get("item_stats", []):
                conn.execute(
                    """
                    INSERT INTO public_hero_item_stats
                      (detail_snapshot_id, section, rank, item_name, item_id,
                       item_names_json, item_ids_json, winrate, pickrate)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        detail_snapshot_id,
                        stat["section"],
                        stat.get("rank"),
                        stat.get("item_name"),
                        stat.get("item_id"),
                        json_dumps(stat.get("item_names", [])),
                        json_dumps(stat.get("item_ids", [])),
                        stat.get("winrate"),
                        stat.get("pickrate"),
                    ),
                )
                summary["item_stats"] += 1

        conn.commit()
        return summary
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot_json", type=Path)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args()
    print(json.dumps(import_details(args.snapshot_json, args.db), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
