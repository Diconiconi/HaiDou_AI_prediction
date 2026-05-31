#!/usr/bin/env python3
"""Build the local Hextech ARAM assistant SQLite database.

The first database pass uses official Riot Data Dragon static data plus
Community Dragon client static data. It intentionally avoids third-party
statistics sites.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sqlite3
import sys
import time
from http.client import RemoteDisconnected
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "src" / "database" / "schema.sql"
DATA_SOURCES_PATH = ROOT / "configs" / "data_sources.json"
PIPELINE_PATH = ROOT / "configs" / "data_pipeline.json"

DEFAULT_DDRAGON_LOCALE = "zh_CN"
DEFAULT_CDRAGON_LOCALE = "zh_cn"
USER_AGENT = "hextech-aram-assistant/0.1 (+local research; contact: local)"


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def fetch_bytes(url: str, retries: int = 3) -> bytes:
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(req, timeout=45) as response:
                return response.read()
        except (HTTPError, URLError, TimeoutError, RemoteDisconnected) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(1.5 + attempt)
    raise RuntimeError(f"Failed to fetch {url}: {last_error}") from last_error


def fetch_json(url: str, raw_path: Path | None = None, use_cache: bool = True) -> Any:
    if use_cache and raw_path and raw_path.exists():
        return json.loads(raw_path.read_bytes().decode("utf-8-sig"))
    payload = fetch_bytes(url)
    if raw_path:
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_bytes(payload)
    return json.loads(payload.decode("utf-8-sig"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def json_dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def strip_html(text: str | None) -> str:
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def ddragon_icon_url(version: str, kind: str, image_full: str | None) -> str | None:
    if not image_full:
        return None
    return f"https://ddragon.leagueoflegends.com/cdn/{version}/img/{kind}/{image_full}"


def cdragon_asset_url(path: str | None, cdragon_patch: str) -> str | None:
    if not path:
        return None
    lowered = path.replace("/lol-game-data/assets/", "").lower()
    return (
        f"https://raw.communitydragon.org/{cdragon_patch}/plugins/"
        f"rcp-be-lol-game-data/global/default/{lowered}"
    )


def cdragon_mode_hint(icon_path: str | None) -> str | None:
    if not icon_path:
        return None
    lowered = icon_path.lower()
    if "/kiwi/" in lowered or "aram_" in lowered:
        return "kiwi_or_aram_mayhem"
    if "/cherry/" in lowered:
        return "cherry_or_arena"
    if "/strawberry/" in lowered:
        return "strawberry"
    return None


def source_record(
    conn: sqlite3.Connection,
    *,
    source_id: str,
    entity_type: str,
    source_url: str,
    local_path: Path,
    patch: str,
    locale: str,
    retrieved_at: str,
    notes: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO source_records
          (source_id, entity_type, source_url, local_path, patch, locale,
           checksum_sha256, retrieved_at, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            source_id,
            entity_type,
            source_url,
            str(local_path.relative_to(ROOT)).replace("\\", "/"),
            patch,
            locale,
            sha256_file(local_path),
            retrieved_at,
            notes,
        ),
    )


def upsert_search_doc(
    conn: sqlite3.Connection,
    *,
    patch: str,
    locale: str,
    entity_type: str,
    entity_key: str,
    name: str,
    search_text: str,
    source_id: str,
    source_url: str,
    updated_at: str,
) -> None:
    conn.execute(
        """
        INSERT INTO search_documents
          (patch, locale, entity_type, entity_key, name, search_text,
           source_id, source_url, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(patch, locale, entity_type, entity_key, source_id)
        DO UPDATE SET
          name=excluded.name,
          search_text=excluded.search_text,
          source_url=excluded.source_url,
          updated_at=excluded.updated_at
        """,
        (
            patch,
            locale,
            entity_type,
            entity_key,
            name,
            search_text,
            source_id,
            source_url,
            updated_at,
        ),
    )


def refresh_fts(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM search_documents_fts")
    conn.execute(
        """
        INSERT INTO search_documents_fts
          (patch, locale, entity_type, entity_key, name, search_text)
        SELECT patch, locale, entity_type, entity_key, name, search_text
        FROM search_documents
        """
    )


def seed_config(conn: sqlite3.Connection, retrieved_at: str) -> None:
    data_sources = read_json(DATA_SOURCES_PATH)
    for source in data_sources["sources"]:
        conn.execute(
            """
            INSERT INTO data_sources
              (source_id, name, kind, base_url, enabled, priority,
               crawl_policy, notes, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_id) DO UPDATE SET
              name=excluded.name,
              kind=excluded.kind,
              base_url=excluded.base_url,
              enabled=excluded.enabled,
              priority=excluded.priority,
              crawl_policy=excluded.crawl_policy,
              notes=excluded.notes,
              updated_at=excluded.updated_at
            """,
            (
                source["id"],
                source["name"],
                source["kind"],
                source.get("base_url"),
                1 if source.get("enabled") else 0,
                int(source.get("priority", 100)),
                source.get("crawl_policy"),
                source.get("notes"),
                retrieved_at,
            ),
        )


def load_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))


def load_champions(
    conn: sqlite3.Connection,
    *,
    version: str,
    locale: str,
    data: dict[str, Any],
    details: dict[str, Any],
    source_url: str,
    retrieved_at: str,
) -> int:
    count = 0
    for champion_key, champion in sorted(data["data"].items()):
        image_full = champion.get("image", {}).get("full")
        icon_url = ddragon_icon_url(version, "champion", image_full)
        conn.execute(
            """
            INSERT INTO champions
              (patch, champion_key, champion_id, name, title, blurb, partype,
               tags_json, info_json, stats_json, image_full, icon_url,
               source_id, source_url, retrieved_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(patch, champion_key) DO UPDATE SET
              champion_id=excluded.champion_id,
              name=excluded.name,
              title=excluded.title,
              blurb=excluded.blurb,
              partype=excluded.partype,
              tags_json=excluded.tags_json,
              info_json=excluded.info_json,
              stats_json=excluded.stats_json,
              image_full=excluded.image_full,
              icon_url=excluded.icon_url,
              source_url=excluded.source_url,
              retrieved_at=excluded.retrieved_at
            """,
            (
                version,
                champion_key,
                int(champion.get("key", 0) or 0),
                champion.get("name", ""),
                champion.get("title"),
                champion.get("blurb"),
                champion.get("partype"),
                json_dumps(champion.get("tags", [])),
                json_dumps(champion.get("info", {})),
                json_dumps(champion.get("stats", {})),
                image_full,
                icon_url,
                "riot_data_dragon",
                source_url,
                retrieved_at,
            ),
        )

        detail_payload = details.get(champion_key, {}).get("data", {}).get(champion_key, {})
        passive = detail_payload.get("passive") or {}
        passive_image = passive.get("image", {}).get("full")
        if passive:
            conn.execute(
                """
                INSERT INTO champion_passives
                  (patch, champion_key, name, description, image_full, icon_url,
                   source_id, source_url, retrieved_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(patch, champion_key) DO UPDATE SET
                  name=excluded.name,
                  description=excluded.description,
                  image_full=excluded.image_full,
                  icon_url=excluded.icon_url,
                  source_url=excluded.source_url,
                  retrieved_at=excluded.retrieved_at
                """,
                (
                    version,
                    champion_key,
                    passive.get("name", ""),
                    strip_html(passive.get("description")),
                    passive_image,
                    ddragon_icon_url(version, "passive", passive_image),
                    "riot_data_dragon",
                    source_url,
                    retrieved_at,
                ),
            )

        for idx, spell in enumerate(detail_payload.get("spells", [])):
            spell_slot = ["Q", "W", "E", "R"][idx] if idx < 4 else str(idx + 1)
            spell_image = spell.get("image", {}).get("full")
            conn.execute(
                """
                INSERT INTO champion_spells
                  (patch, champion_key, spell_slot, spell_id, name, description,
                   tooltip, maxrank, cooldown_json, cost_json, range_json, resource,
                   image_full, icon_url, source_id, source_url, retrieved_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(patch, champion_key, spell_slot) DO UPDATE SET
                  spell_id=excluded.spell_id,
                  name=excluded.name,
                  description=excluded.description,
                  tooltip=excluded.tooltip,
                  maxrank=excluded.maxrank,
                  cooldown_json=excluded.cooldown_json,
                  cost_json=excluded.cost_json,
                  range_json=excluded.range_json,
                  resource=excluded.resource,
                  image_full=excluded.image_full,
                  icon_url=excluded.icon_url,
                  source_url=excluded.source_url,
                  retrieved_at=excluded.retrieved_at
                """,
                (
                    version,
                    champion_key,
                    spell_slot,
                    spell.get("id", ""),
                    spell.get("name", ""),
                    strip_html(spell.get("description")),
                    strip_html(spell.get("tooltip")),
                    spell.get("maxrank"),
                    json_dumps(spell.get("cooldown", [])),
                    json_dumps(spell.get("cost", [])),
                    json_dumps(spell.get("range", [])),
                    spell.get("resource"),
                    spell_image,
                    ddragon_icon_url(version, "spell", spell_image),
                    "riot_data_dragon",
                    source_url,
                    retrieved_at,
                ),
            )

        search_parts = [
            champion.get("name", ""),
            champion.get("title", ""),
            champion.get("blurb", ""),
            " ".join(champion.get("tags", [])),
            passive.get("name", ""),
            strip_html(passive.get("description")),
        ]
        for spell in detail_payload.get("spells", []):
            search_parts.extend(
                [
                    spell.get("name", ""),
                    strip_html(spell.get("description")),
                    strip_html(spell.get("tooltip")),
                ]
            )
        upsert_search_doc(
            conn,
            patch=version,
            locale=locale,
            entity_type="champion",
            entity_key=champion_key,
            name=champion.get("name", ""),
            search_text=" ".join(part for part in search_parts if part),
            source_id="riot_data_dragon",
            source_url=source_url,
            updated_at=retrieved_at,
        )
        count += 1
    return count


def load_ddragon_items(
    conn: sqlite3.Connection,
    *,
    version: str,
    locale: str,
    data: dict[str, Any],
    source_url: str,
    retrieved_at: str,
) -> int:
    count = 0
    for item_id, item in sorted(data["data"].items(), key=lambda kv: int(kv[0])):
        image_full = item.get("image", {}).get("full")
        icon_url = ddragon_icon_url(version, "item", image_full)
        gold = item.get("gold", {})
        conn.execute(
            """
            INSERT INTO items
              (patch, item_id, source_id, name, description, plaintext, colloq,
               tags_json, maps_json, stats_json, from_json, to_json,
               gold_base, gold_total, gold_sell, purchasable, in_store, active,
               icon_path, icon_url, raw_json, source_url, retrieved_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(patch, item_id, source_id) DO UPDATE SET
              name=excluded.name,
              description=excluded.description,
              plaintext=excluded.plaintext,
              colloq=excluded.colloq,
              tags_json=excluded.tags_json,
              maps_json=excluded.maps_json,
              stats_json=excluded.stats_json,
              from_json=excluded.from_json,
              to_json=excluded.to_json,
              gold_base=excluded.gold_base,
              gold_total=excluded.gold_total,
              gold_sell=excluded.gold_sell,
              purchasable=excluded.purchasable,
              icon_path=excluded.icon_path,
              icon_url=excluded.icon_url,
              raw_json=excluded.raw_json,
              source_url=excluded.source_url,
              retrieved_at=excluded.retrieved_at
            """,
            (
                version,
                str(item_id),
                "riot_data_dragon",
                item.get("name", ""),
                strip_html(item.get("description")),
                item.get("plaintext"),
                item.get("colloq"),
                json_dumps(item.get("tags", [])),
                json_dumps(item.get("maps", {})),
                json_dumps(item.get("stats", {})),
                json_dumps(item.get("from", [])),
                json_dumps(item.get("into", [])),
                gold.get("base"),
                gold.get("total"),
                gold.get("sell"),
                1 if gold.get("purchasable") else 0,
                None,
                None,
                image_full,
                icon_url,
                json_dumps(item),
                source_url,
                retrieved_at,
            ),
        )
        upsert_search_doc(
            conn,
            patch=version,
            locale=locale,
            entity_type="item",
            entity_key=str(item_id),
            name=item.get("name", ""),
            search_text=" ".join(
                part
                for part in [
                    item.get("name", ""),
                    item.get("plaintext", ""),
                    strip_html(item.get("description")),
                    " ".join(item.get("tags", [])),
                ]
                if part
            ),
            source_id="riot_data_dragon",
            source_url=source_url,
            updated_at=retrieved_at,
        )
        count += 1
    return count


def load_cdragon_items(
    conn: sqlite3.Connection,
    *,
    version: str,
    cdragon_patch: str,
    locale: str,
    data: list[dict[str, Any]],
    source_url: str,
    retrieved_at: str,
) -> int:
    count = 0
    for item in data:
        item_id = str(item.get("id"))
        icon_path = item.get("iconPath")
        conn.execute(
            """
            INSERT INTO items
              (patch, item_id, source_id, name, description, plaintext, colloq,
               tags_json, maps_json, stats_json, from_json, to_json,
               gold_base, gold_total, gold_sell, purchasable, in_store, active,
               icon_path, icon_url, raw_json, source_url, retrieved_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(patch, item_id, source_id) DO UPDATE SET
              name=excluded.name,
              description=excluded.description,
              tags_json=excluded.tags_json,
              from_json=excluded.from_json,
              to_json=excluded.to_json,
              gold_base=excluded.gold_base,
              gold_total=excluded.gold_total,
              purchasable=excluded.purchasable,
              in_store=excluded.in_store,
              active=excluded.active,
              icon_path=excluded.icon_path,
              icon_url=excluded.icon_url,
              raw_json=excluded.raw_json,
              source_url=excluded.source_url,
              retrieved_at=excluded.retrieved_at
            """,
            (
                version,
                item_id,
                "community_dragon",
                item.get("name", ""),
                strip_html(item.get("description")),
                None,
                None,
                json_dumps(item.get("categories", [])),
                None,
                None,
                json_dumps(item.get("from", [])),
                json_dumps(item.get("to", [])),
                item.get("price"),
                item.get("priceTotal"),
                None,
                None,
                1 if item.get("inStore") else 0,
                1 if item.get("active") else 0,
                icon_path,
                cdragon_asset_url(icon_path, cdragon_patch),
                json_dumps(item),
                source_url,
                retrieved_at,
            ),
        )
        upsert_search_doc(
            conn,
            patch=version,
            locale=locale,
            entity_type="client_item",
            entity_key=item_id,
            name=item.get("name", ""),
            search_text=" ".join(
                part
                for part in [
                    item.get("name", ""),
                    strip_html(item.get("description")),
                    " ".join(item.get("categories", [])),
                ]
                if part
            ),
            source_id="community_dragon",
            source_url=source_url,
            updated_at=retrieved_at,
        )
        count += 1
    return count


def load_summoner_spells(
    conn: sqlite3.Connection,
    *,
    version: str,
    locale: str,
    data: dict[str, Any],
    source_url: str,
    retrieved_at: str,
) -> int:
    count = 0
    for spell_key, spell in sorted(data["data"].items()):
        image_full = spell.get("image", {}).get("full")
        conn.execute(
            """
            INSERT INTO summoner_spells
              (patch, spell_key, spell_id, name, description, tooltip,
               modes_json, cooldown_json, cost_json, range_json,
               image_full, icon_url, source_id, source_url, retrieved_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(patch, spell_key) DO UPDATE SET
              spell_id=excluded.spell_id,
              name=excluded.name,
              description=excluded.description,
              tooltip=excluded.tooltip,
              modes_json=excluded.modes_json,
              cooldown_json=excluded.cooldown_json,
              cost_json=excluded.cost_json,
              range_json=excluded.range_json,
              image_full=excluded.image_full,
              icon_url=excluded.icon_url,
              source_url=excluded.source_url,
              retrieved_at=excluded.retrieved_at
            """,
            (
                version,
                spell_key,
                int(spell.get("key", 0) or 0),
                spell.get("name", ""),
                strip_html(spell.get("description")),
                strip_html(spell.get("tooltip")),
                json_dumps(spell.get("modes", [])),
                json_dumps(spell.get("cooldown", [])),
                json_dumps(spell.get("cost", [])),
                json_dumps(spell.get("range", [])),
                image_full,
                ddragon_icon_url(version, "spell", image_full),
                "riot_data_dragon",
                source_url,
                retrieved_at,
            ),
        )
        upsert_search_doc(
            conn,
            patch=version,
            locale=locale,
            entity_type="summoner_spell",
            entity_key=spell_key,
            name=spell.get("name", ""),
            search_text=" ".join(
                part
                for part in [
                    spell.get("name", ""),
                    strip_html(spell.get("description")),
                    strip_html(spell.get("tooltip")),
                    " ".join(spell.get("modes", [])),
                ]
                if part
            ),
            source_id="riot_data_dragon",
            source_url=source_url,
            updated_at=retrieved_at,
        )
        count += 1
    return count


def load_augments(
    conn: sqlite3.Connection,
    *,
    version: str,
    cdragon_patch: str,
    locale: str,
    data: list[dict[str, Any]],
    source_url: str,
    retrieved_at: str,
) -> int:
    count = 0
    seen_keys: set[str] = set()
    for idx, augment in enumerate(data):
        raw_id = augment.get("id")
        icon_path = augment.get("augmentSmallIconPath")
        name = augment.get("nameTRA") or augment.get("name") or ""
        # Some client records use id=-1. Keep a stable key based on row and icon/name.
        augment_key = str(raw_id)
        if augment_key == "-1" or augment_key in seen_keys:
            fingerprint = hashlib.sha1(
                f"{raw_id}|{name}|{icon_path}|{idx}".encode("utf-8")
            ).hexdigest()[:12]
            augment_key = f"generated_{fingerprint}"
        seen_keys.add(augment_key)
        conn.execute(
            """
            INSERT INTO augments
              (patch, augment_key, augment_id, name, simple_name, rarity,
               mode_hint, icon_path, icon_url, raw_json, source_id,
               source_url, retrieved_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(patch, augment_key, source_id) DO UPDATE SET
              augment_id=excluded.augment_id,
              name=excluded.name,
              simple_name=excluded.simple_name,
              rarity=excluded.rarity,
              mode_hint=excluded.mode_hint,
              icon_path=excluded.icon_path,
              icon_url=excluded.icon_url,
              raw_json=excluded.raw_json,
              source_url=excluded.source_url,
              retrieved_at=excluded.retrieved_at
            """,
            (
                version,
                augment_key,
                raw_id if isinstance(raw_id, int) and raw_id >= 0 else None,
                name,
                augment.get("simpleNameTRA") or augment.get("simpleName"),
                augment.get("rarity"),
                cdragon_mode_hint(icon_path),
                icon_path,
                cdragon_asset_url(icon_path, cdragon_patch),
                json_dumps(augment),
                "community_dragon",
                source_url,
                retrieved_at,
            ),
        )
        upsert_search_doc(
            conn,
            patch=version,
            locale=locale,
            entity_type="augment",
            entity_key=augment_key,
            name=name,
            search_text=" ".join(
                part
                for part in [
                    name,
                    augment.get("simpleNameTRA") or "",
                    augment.get("rarity") or "",
                    cdragon_mode_hint(icon_path) or "",
                    icon_path or "",
                ]
                if part
            ),
            source_id="community_dragon",
            source_url=source_url,
            updated_at=retrieved_at,
        )
        count += 1
    return count


def get_latest_version(raw_root: Path) -> tuple[str, Path, str]:
    url = "https://ddragon.leagueoflegends.com/api/versions.json"
    raw_path = raw_root / "riot" / "ddragon_versions.json"
    versions = fetch_json(url, raw_path, use_cache=False)
    return versions[0], raw_path, url


def fetch_champion_details(version: str, locale: str, champion_keys: list[str], raw_dir: Path) -> dict[str, Any]:
    details: dict[str, Any] = {}
    for champion_key in champion_keys:
        url = (
            f"https://ddragon.leagueoflegends.com/cdn/{version}/data/"
            f"{locale}/champion/{champion_key}.json"
        )
        raw_path = raw_dir / "champion" / f"{champion_key}.json"
        details[champion_key] = fetch_json(url, raw_path)
    return details


def build_database(args: argparse.Namespace) -> dict[str, Any]:
    pipeline = read_json(PIPELINE_PATH)
    raw_root = ROOT / pipeline["storage"]["raw_root"]
    db_path = ROOT / pipeline["database_targets"]["main_sqlite"]
    db_path.parent.mkdir(parents=True, exist_ok=True)

    retrieved_at = now_iso()
    version, versions_raw_path, versions_url = get_latest_version(raw_root)
    if args.patch:
        version = args.patch
    cdragon_patch = args.cdragon_patch or ".".join(version.split(".")[:2])

    if args.rebuild and db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        load_schema(conn)
        seed_config(conn, retrieved_at)
        conn.execute("DELETE FROM search_documents")
        conn.execute("DELETE FROM search_documents_fts")
        conn.execute(
            """
            INSERT INTO app_metadata (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
            """,
            ("schema_version", "1", retrieved_at),
        )
        conn.execute(
            """
            INSERT INTO app_metadata (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
            """,
            ("latest_patch", version, retrieved_at),
        )
        conn.execute(
            """
            INSERT INTO patches (patch, locale, mode, is_latest, retrieved_at)
            VALUES (?, ?, ?, 1, ?)
            ON CONFLICT(patch) DO UPDATE SET
              locale=excluded.locale,
              mode=excluded.mode,
              is_latest=1,
              retrieved_at=excluded.retrieved_at
            """,
            (version, "zh-CN", pipeline.get("mode", "ARAM: Mayhem"), retrieved_at),
        )

        source_record(
            conn,
            source_id="riot_data_dragon",
            entity_type="version_index",
            source_url=versions_url,
            local_path=versions_raw_path,
            patch=version,
            locale="global",
            retrieved_at=retrieved_at,
        )

        raw_riot_dir = raw_root / "riot" / version / DEFAULT_DDRAGON_LOCALE
        champion_url = (
            f"https://ddragon.leagueoflegends.com/cdn/{version}/data/"
            f"{DEFAULT_DDRAGON_LOCALE}/champion.json"
        )
        item_url = (
            f"https://ddragon.leagueoflegends.com/cdn/{version}/data/"
            f"{DEFAULT_DDRAGON_LOCALE}/item.json"
        )
        summoner_url = (
            f"https://ddragon.leagueoflegends.com/cdn/{version}/data/"
            f"{DEFAULT_DDRAGON_LOCALE}/summoner.json"
        )
        champion_path = raw_riot_dir / "champion.json"
        item_path = raw_riot_dir / "item.json"
        summoner_path = raw_riot_dir / "summoner.json"
        champion_data = fetch_json(champion_url, champion_path)
        item_data = fetch_json(item_url, item_path)
        summoner_data = fetch_json(summoner_url, summoner_path)
        champion_details = fetch_champion_details(
            version,
            DEFAULT_DDRAGON_LOCALE,
            sorted(champion_data["data"].keys()),
            raw_riot_dir,
        )

        source_record(
            conn,
            source_id="riot_data_dragon",
            entity_type="champions",
            source_url=champion_url,
            local_path=champion_path,
            patch=version,
            locale=DEFAULT_DDRAGON_LOCALE,
            retrieved_at=retrieved_at,
        )
        source_record(
            conn,
            source_id="riot_data_dragon",
            entity_type="items",
            source_url=item_url,
            local_path=item_path,
            patch=version,
            locale=DEFAULT_DDRAGON_LOCALE,
            retrieved_at=retrieved_at,
        )
        source_record(
            conn,
            source_id="riot_data_dragon",
            entity_type="summoner_spells",
            source_url=summoner_url,
            local_path=summoner_path,
            patch=version,
            locale=DEFAULT_DDRAGON_LOCALE,
            retrieved_at=retrieved_at,
        )

        champion_count = load_champions(
            conn,
            version=version,
            locale=DEFAULT_DDRAGON_LOCALE,
            data=champion_data,
            details=champion_details,
            source_url=champion_url,
            retrieved_at=retrieved_at,
        )
        ddragon_item_count = load_ddragon_items(
            conn,
            version=version,
            locale=DEFAULT_DDRAGON_LOCALE,
            data=item_data,
            source_url=item_url,
            retrieved_at=retrieved_at,
        )
        summoner_count = load_summoner_spells(
            conn,
            version=version,
            locale=DEFAULT_DDRAGON_LOCALE,
            data=summoner_data,
            source_url=summoner_url,
            retrieved_at=retrieved_at,
        )

        raw_cdragon_dir = raw_root / "communitydragon" / cdragon_patch / DEFAULT_CDRAGON_LOCALE
        cdragon_augment_url = (
            f"https://raw.communitydragon.org/{cdragon_patch}/plugins/"
            f"rcp-be-lol-game-data/global/{DEFAULT_CDRAGON_LOCALE}/v1/cherry-augments.json"
        )
        cdragon_item_url = (
            f"https://raw.communitydragon.org/{cdragon_patch}/plugins/"
            f"rcp-be-lol-game-data/global/{DEFAULT_CDRAGON_LOCALE}/v1/items.json"
        )
        cdragon_augment_path = raw_cdragon_dir / "cherry-augments.json"
        cdragon_item_path = raw_cdragon_dir / "items.json"

        cdragon_augment_data = fetch_json(cdragon_augment_url, cdragon_augment_path)
        cdragon_item_data = fetch_json(cdragon_item_url, cdragon_item_path)
        source_record(
            conn,
            source_id="community_dragon",
            entity_type="augments",
            source_url=cdragon_augment_url,
            local_path=cdragon_augment_path,
            patch=version,
            locale=DEFAULT_CDRAGON_LOCALE,
            retrieved_at=retrieved_at,
            notes=f"Community Dragon path version {cdragon_patch}",
        )
        source_record(
            conn,
            source_id="community_dragon",
            entity_type="client_items",
            source_url=cdragon_item_url,
            local_path=cdragon_item_path,
            patch=version,
            locale=DEFAULT_CDRAGON_LOCALE,
            retrieved_at=retrieved_at,
            notes=f"Community Dragon path version {cdragon_patch}",
        )
        augment_count = load_augments(
            conn,
            version=version,
            cdragon_patch=cdragon_patch,
            locale=DEFAULT_CDRAGON_LOCALE,
            data=cdragon_augment_data,
            source_url=cdragon_augment_url,
            retrieved_at=retrieved_at,
        )
        cdragon_item_count = load_cdragon_items(
            conn,
            version=version,
            cdragon_patch=cdragon_patch,
            locale=DEFAULT_CDRAGON_LOCALE,
            data=cdragon_item_data,
            source_url=cdragon_item_url,
            retrieved_at=retrieved_at,
        )

        refresh_fts(conn)
        conn.commit()

        manifest_path = ROOT / pipeline["database_targets"]["source_manifest"]
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        with manifest_path.open("w", encoding="utf-8") as f:
            for row in conn.execute(
                """
                SELECT source_id, entity_type, source_url, local_path, patch,
                       locale, checksum_sha256, retrieved_at, notes
                FROM source_records
                ORDER BY record_id
                """
            ):
                f.write(json.dumps(dict(row), ensure_ascii=False) + "\n")

        return {
            "database": str(db_path.relative_to(ROOT)).replace("\\", "/"),
            "patch": version,
            "cdragon_patch": cdragon_patch,
            "retrieved_at": retrieved_at,
            "champions": champion_count,
            "ddragon_items": ddragon_item_count,
            "cdragon_items": cdragon_item_count,
            "summoner_spells": summoner_count,
            "augments": augment_count,
            "search_documents": conn.execute("SELECT COUNT(*) FROM search_documents").fetchone()[0],
            "source_records": conn.execute("SELECT COUNT(*) FROM source_records").fetchone()[0],
        }
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patch", help="Override Data Dragon patch version.")
    parser.add_argument("--cdragon-patch", help="Override Community Dragon path version.")
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Delete and recreate the SQLite file before loading data.",
    )
    args = parser.parse_args()
    summary = build_database(args)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
