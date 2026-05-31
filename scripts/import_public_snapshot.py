#!/usr/bin/env python3
"""Import a manually captured public web snapshot into SQLite."""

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


def import_snapshot(path: Path, db_path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(MIGRATION_PATH.read_text(encoding="utf-8"))

        summary = {"snapshots": 0, "champion_stats": 0, "combo_notes": 0, "site_notes": 0}
        for snapshot in payload["snapshots"]:
            cur = conn.execute(
                """
                INSERT INTO public_stat_snapshots
                  (source_id, source_name, source_url, page_title, patch_label,
                   visible_scope, capture_method, captured_at, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot["source_id"],
                    snapshot["source_name"],
                    snapshot["source_url"],
                    snapshot.get("page_title"),
                    snapshot.get("patch_label"),
                    snapshot["visible_scope"],
                    snapshot["capture_method"],
                    snapshot["captured_at"],
                    snapshot.get("notes"),
                ),
            )
            snapshot_id = int(cur.lastrowid)
            summary["snapshots"] += 1

            for row in snapshot.get("champion_stats", []):
                conn.execute(
                    """
                    INSERT INTO public_champion_stats
                      (snapshot_id, rank, champion_display_name, champion_alias,
                       tier, winrate, pickrate, recommended_augments_json,
                       source_entity_url, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        snapshot_id,
                        row.get("rank"),
                        row["champion_display_name"],
                        row.get("champion_alias"),
                        row.get("tier"),
                        row.get("winrate"),
                        row.get("pickrate"),
                        json_dumps(row.get("recommended_augments", [])),
                        row.get("source_entity_url"),
                        row.get("notes"),
                    ),
                )
                summary["champion_stats"] += 1

            for row in snapshot.get("combo_notes", []):
                conn.execute(
                    """
                    INSERT INTO public_combo_notes
                      (snapshot_id, rank, champion_display_name, augment_name,
                       tier, rating_label, note_summary, source_entity_url)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        snapshot_id,
                        row.get("rank"),
                        row.get("champion_display_name"),
                        row.get("augment_name"),
                        row.get("tier"),
                        row.get("rating_label"),
                        row.get("note_summary"),
                        row.get("source_entity_url"),
                    ),
                )
                summary["combo_notes"] += 1

            for row in snapshot.get("site_notes", []):
                conn.execute(
                    """
                    INSERT INTO public_site_notes
                      (snapshot_id, note_type, note_summary, source_entity_url)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        snapshot_id,
                        row["note_type"],
                        row["note_summary"],
                        row.get("source_entity_url"),
                    ),
                )
                summary["site_notes"] += 1

        conn.commit()
        return summary
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot_json", type=Path)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args()

    summary = import_snapshot(args.snapshot_json, args.db)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
