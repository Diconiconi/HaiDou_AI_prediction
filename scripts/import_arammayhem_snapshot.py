#!/usr/bin/env python3
"""Import ARAM Mayhem structured hero snapshots into SQLite."""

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


def load_champion_map(conn: sqlite3.Connection) -> dict[tuple[str | None, str | None], sqlite3.Row]:
    rows = conn.execute(
        """
        SELECT champion_key, champion_id, name, title
        FROM champions
        WHERE patch = (SELECT value FROM app_metadata WHERE key = 'latest_patch')
        """
    ).fetchall()
    mapping: dict[tuple[str | None, str | None], sqlite3.Row] = {}
    for row in rows:
        mapping[(row["name"], row["title"])] = row
        mapping[(row["name"], None)] = row
        mapping[(None, row["title"])] = row
    return mapping


def delete_existing_source(conn: sqlite3.Connection, source_id: str) -> None:
    child_tables = [
        "public_hero_augment_stats",
        "public_hero_item_stats",
        "public_hero_skill_stats",
        "public_hero_combo_stats",
        "public_hero_history_stats",
    ]
    for table in child_tables:
        conn.execute(
            f"""
            DELETE FROM {table}
            WHERE detail_snapshot_id IN (
                SELECT detail_snapshot_id
                FROM public_hero_detail_snapshots
                WHERE source_id = ?
            )
            """,
            (source_id,),
        )
    conn.execute("DELETE FROM public_hero_detail_snapshots WHERE source_id = ?", (source_id,))


def import_snapshot(path: Path, db_path: Path, replace_source: bool) -> dict[str, int]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(MIGRATION_PATH.read_text(encoding="utf-8"))
        source_id = payload.get("source_id", "arammayhem")
        if replace_source:
            delete_existing_source(conn, source_id)

        champion_map = load_champion_map(conn)
        summary = {
            "hero_details": 0,
            "augment_stats": 0,
            "item_stats": 0,
            "skill_stats": 0,
            "combo_stats": 0,
            "history_stats": 0,
            "unmatched_champions": 0,
        }

        for row in payload["hero_details"]:
            champion = champion_map.get((row.get("champion_display_name"), row.get("champion_alias")))
            if champion is None:
                champion = champion_map.get((row.get("champion_display_name"), None))
            if champion is None:
                champion = champion_map.get((None, row.get("champion_alias")))
            if champion is None:
                summary["unmatched_champions"] += 1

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
                    champion["champion_key"] if champion else None,
                    champion["champion_id"] if champion else None,
                    row["champion_display_name"],
                    row.get("champion_alias"),
                    row.get("page_title"),
                    row.get("patch_label"),
                    row.get("tier"),
                    row.get("winrate"),
                    row.get("pickrate"),
                    json_dumps(row.get("build_archetypes", {})),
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

            for stat in row.get("skill_stats", []):
                conn.execute(
                    """
                    INSERT INTO public_hero_skill_stats
                      (detail_snapshot_id, section, rank, skill_order,
                       data_date, winrate, pickrate)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        detail_snapshot_id,
                        stat.get("section", "skill_order"),
                        stat.get("rank"),
                        stat["skill_order"],
                        stat.get("data_date"),
                        stat.get("winrate"),
                        stat.get("pickrate"),
                    ),
                )
                summary["skill_stats"] += 1

            for stat in row.get("combo_stats", []):
                conn.execute(
                    """
                    INSERT INTO public_hero_combo_stats
                      (detail_snapshot_id, rank, augment_name, combo_tier,
                       rating_label, summary_excerpt, source_entity_url)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        detail_snapshot_id,
                        stat.get("rank"),
                        stat["augment_name"],
                        stat.get("combo_tier"),
                        stat.get("rating_label"),
                        stat.get("summary_excerpt"),
                        stat.get("source_entity_url"),
                    ),
                )
                summary["combo_stats"] += 1

            for stat in row.get("history_stats", []):
                conn.execute(
                    """
                    INSERT INTO public_hero_history_stats
                      (detail_snapshot_id, rank, snapshot_label, patch_label,
                       tier, champion_rank, winrate, pickrate, rank_change,
                       winrate_change, pickrate_change, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        detail_snapshot_id,
                        stat.get("rank"),
                        stat["snapshot_label"],
                        stat.get("patch_label"),
                        stat.get("tier"),
                        stat.get("champion_rank"),
                        stat.get("winrate"),
                        stat.get("pickrate"),
                        stat.get("rank_change"),
                        stat.get("winrate_change"),
                        stat.get("pickrate_change"),
                        stat.get("notes"),
                    ),
                )
                summary["history_stats"] += 1

        conn.commit()
        return summary
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot_json", type=Path)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--append", action="store_true", help="Do not replace existing rows from this source.")
    args = parser.parse_args()
    print(json.dumps(import_snapshot(args.snapshot_json, args.db, not args.append), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
