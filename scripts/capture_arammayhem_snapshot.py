#!/usr/bin/env python3
"""Record structured public-page stats from ARAM Mayhem hero build pages.

This script reads visible HTML pages only. It does not call hidden APIs, does
not store full-page HTML, and keeps only compact structured stats plus links.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin
from urllib.error import URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "raw" / "manual" / "public_snapshots" / "2026-05-31_arammayhem_hero_details.json"
INDEX_URL = "https://arammayhem.com/zh-cn/build/"
SOURCE_ID = "arammayhem"
SOURCE_NAME = "ARAM Mayhem"
USER_AGENT = "Mozilla/5.0 public-page-manual-snapshot"

PERCENT_RE = re.compile(r"(-?\+?\d+(?:\.\d+)?)%")
STAT_RE = re.compile(
    r"^(?P<label>.+?)\s+登场率:\s*(?P<pickrate>\d+(?:\.\d+)?)%\s+胜率:\s*(?P<winrate>\d+(?:\.\d+)?)%"
)
ITEM_STAT_RE = re.compile(r"^登场率:\s*(?P<pickrate>\d+(?:\.\d+)?)%\s+胜率:\s*(?P<winrate>\d+(?:\.\d+)?)%")
SUMMARY_RE = re.compile(
    r"^(?P<roles>.+?)\s+(?P<winrate>\d+(?:\.\d+)?)%\s+WR\s+"
    r"(?P<pickrate>\d+(?:\.\d+)?)%\s+PR\s+补丁：(?P<patch>[\d.]+)"
)
TIER_TITLE_RE = re.compile(r"^(?P<display>.+?)\s+(?P<tier>S\+|S|A|B|C|D)\s+级")
COMBO_RE = re.compile(r"^(?P<augment>.+?)\s+(?P<tier>S\+|S|A|B|C|D)\s*(?P<rest>.*)$")
HISTORY_HEAD_RE = re.compile(
    r"^(?P<label>\d{8}_\d{6})\s+•\s+补丁:\s*(?P<patch>[\d.]+)\s+•\s+"
    r"(?P<tier>S\+|S|A|B|C|D)(?P<notes>.*)$"
)
HISTORY_STAT_RE = re.compile(
    r"排名:\s*(?P<rank>\d+)\s+胜率:\s*(?P<winrate>\d+(?:\.\d+)?)%\s+"
    r"登场率:\s*(?P<pickrate>\d+(?:\.\d+)?)%"
)
HISTORY_CHANGE_RE = re.compile(
    r"排名变化:\s*(?P<rank_change>[-+]?\d+(?:\.\d+)?)\s+"
    r"胜率变化:\s*(?P<winrate_change>[-+]?\d+(?:\.\d+)?)%\s+"
    r"登场率变化:\s*(?P<pickrate_change>[-+]?\d+(?:\.\d+)?)%"
)


class TextAndAnchorParser(HTMLParser):
    """Small HTML-to-lines parser for already-public rendered page content."""

    block_tags = {"p", "div", "section", "article", "h1", "h2", "h3", "h4", "li", "tr", "br"}
    skip_tags = {"script", "style", "svg"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self.anchors: list[tuple[str, str]] = []
        self._current: list[str] = []
        self._anchor_stack: list[list[Any]] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.skip_tags:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag in self.block_tags:
            self._flush()
        if tag == "a":
            href = dict(attrs).get("href")
            self._anchor_stack.append([href, []])

    def handle_endtag(self, tag: str) -> None:
        if tag in self.skip_tags and self._skip_depth:
            self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if tag == "a" and self._anchor_stack:
            href, parts = self._anchor_stack.pop()
            text = " ".join(" ".join(parts).split())
            if text and href:
                self.anchors.append((text, href))
            if text:
                self._current.append(text)
        if tag in self.block_tags:
            self._flush()

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        text = " ".join(data.split())
        if not text:
            return
        if self._anchor_stack:
            self._anchor_stack[-1][1].append(text)
        else:
            self._current.append(text)

    def _flush(self) -> None:
        line = " ".join(self._current).strip()
        if line:
            self.lines.append(line)
        self._current = []

    def finish(self) -> None:
        self._flush()


@dataclass(frozen=True)
class ParsedPage:
    lines: list[str]
    anchors: list[tuple[str, str]]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fetch_page(url: str, timeout: int = 30, attempts: int = 4) -> ParsedPage:
    last_error: Exception | None = None
    raw = ""
    for attempt in range(1, attempts + 1):
        req = Request(url, headers={"User-Agent": USER_AGENT})
        try:
            raw = urlopen(req, timeout=timeout).read().decode("utf-8", "replace")
            break
        except (OSError, URLError) as exc:
            last_error = exc
            if attempt == attempts:
                raise
            time.sleep(1.5 * attempt)
    if not raw and last_error:
        raise last_error
    parser = TextAndAnchorParser()
    parser.feed(raw)
    parser.finish()
    return ParsedPage(lines=parser.lines, anchors=parser.anchors)


def pct(value: str | None) -> float | None:
    if value is None:
        return None
    return float(value.replace("+", ""))


def parse_percent_pairs(line: str) -> list[dict[str, Any]]:
    pairs = []
    cursor = 0
    for match in PERCENT_RE.finditer(line):
        name = line[cursor : match.start()].strip()
        if name:
            pairs.append({"name": name, "winrate": pct(match.group(1))})
        cursor = match.end()
    return pairs


def shorten(text: str, limit: int = 180) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def find_targets(index: ParsedPage) -> list[dict[str, str]]:
    targets: dict[str, dict[str, str]] = {}
    for text, href in index.anchors:
        if not re.fullmatch(r"/zh-cn/build/[a-z0-9-]+/?", href):
            continue
        if href.rstrip("/") == "/zh-cn/build":
            continue
        url = urljoin(INDEX_URL, href)
        targets[url] = {"url": url, "link_text": text}
    return [targets[url] for url in sorted(targets)]


def anchor_url_map(page: ParsedPage, path_fragment: str) -> dict[str, str]:
    result = {}
    for text, href in page.anchors:
        if path_fragment in href:
            result[text] = urljoin(INDEX_URL, href)
    return result


def parse_skill_stats(lines: list[str], data_date: str | None) -> list[dict[str, Any]]:
    stats = []
    try:
        start = lines.index("技能主升顺序") + 1
    except ValueError:
        return stats

    stop_labels = {"出门装", "鞋子", "核心出装", "后期出装"}
    rank = 1
    for line in lines[start:]:
        if line in stop_labels:
            break
        if line.startswith("数据日期:"):
            continue
        match = STAT_RE.match(line)
        if not match:
            continue
        stats.append(
            {
                "section": "skill_order",
                "rank": rank,
                "skill_order": match.group("label").strip(),
                "data_date": data_date,
                "pickrate": pct(match.group("pickrate")),
                "winrate": pct(match.group("winrate")),
            }
        )
        rank += 1
    return stats


def parse_item_stats(lines: list[str]) -> list[dict[str, Any]]:
    sections = {"出门装", "鞋子", "核心出装", "后期出装"}
    section_keys = {
        "出门装": "starting_items",
        "鞋子": "boots",
        "核心出装": "core_items",
        "后期出装": "late_items",
    }
    stats = []
    current_section: str | None = None
    candidate: str | None = None
    ranks: dict[str, int] = {value: 0 for value in section_keys.values()}

    for line in lines:
        if line in sections:
            current_section = section_keys[line]
            candidate = None
            continue
        if current_section and line.endswith("最佳强化符文"):
            break
        if not current_section:
            continue
        match = ITEM_STAT_RE.match(line)
        if match and candidate:
            ranks[current_section] += 1
            item_names = candidate.split()
            stats.append(
                {
                    "section": current_section,
                    "rank": ranks[current_section],
                    "item_name": candidate if len(item_names) == 1 else None,
                    "item_names": item_names,
                    "winrate": pct(match.group("winrate")),
                    "pickrate": pct(match.group("pickrate")),
                }
            )
            candidate = None
            continue
        if not line.startswith("登场率:") and not line.startswith("胜率:"):
            candidate = line
    return stats


def parse_combo_stats(lines: list[str], augment_urls: dict[str, str]) -> list[dict[str, Any]]:
    stats = []
    start = None
    for idx, line in enumerate(lines):
        if re.fullmatch(r"\d+\s+个组合", line):
            start = idx + 1
            break
    if start is None:
        return stats

    rank = 1
    for line in lines[start:]:
        if line.startswith("+ 提交组合") or "海克斯大乱斗出装与强化" in line:
            break
        match = COMBO_RE.match(line)
        if not match:
            continue
        rest = match.group("rest").strip()
        rating_label = None
        summary = rest
        if rest:
            parts = rest.split(maxsplit=1)
            if parts and len(parts[0]) <= 6:
                rating_label = parts[0]
                summary = parts[1] if len(parts) > 1 else ""
        augment_name = match.group("augment").strip()
        stats.append(
            {
                "rank": rank,
                "augment_name": augment_name,
                "combo_tier": match.group("tier"),
                "rating_label": rating_label,
                "summary_excerpt": shorten(summary),
                "source_entity_url": augment_urls.get(augment_name),
            }
        )
        rank += 1
    return stats


def parse_augment_stats(lines: list[str], augment_urls: dict[str, str]) -> list[dict[str, Any]]:
    starts = [idx for idx, line in enumerate(lines) if line.endswith("最佳强化符文")]
    if not starts:
        return []
    start = starts[-1] + 1
    rarity: str | None = None
    rank = 1
    stats = []
    for line in lines[start:]:
        if line.startswith("为 ") and line.endswith("提交组合"):
            break
        if line in {"棱彩", "金色", "银色"}:
            rarity = line
            continue
        if line == "评级 + 登场率" or not rarity or "胜率:" not in line:
            continue
        name_part, rest = line.split("胜率:", maxsplit=1)
        percent_match = PERCENT_RE.search(rest)
        if not percent_match:
            continue
        name = name_part.strip()
        stats.append(
            {
                "rank": rank,
                "augment_name": name,
                "augment_url": augment_urls.get(name),
                "tier": rarity,
                "winrate": pct(percent_match.group(1)),
                "pickrate": None,
            }
        )
        rank += 1
    return stats


def parse_history_stats(lines: list[str]) -> list[dict[str, Any]]:
    try:
        idx = lines.index("近期快照点") + 1
    except ValueError:
        return []
    stats = []
    rank = 1
    while idx < len(lines):
        line = lines[idx]
        if line.startswith("继续探索"):
            break
        head = HISTORY_HEAD_RE.match(line)
        if not head:
            idx += 1
            continue
        entry: dict[str, Any] = {
            "rank": rank,
            "snapshot_label": head.group("label"),
            "patch_label": head.group("patch"),
            "tier": head.group("tier"),
            "notes": head.group("notes").strip(" •"),
            "champion_rank": None,
            "winrate": None,
            "pickrate": None,
            "rank_change": None,
            "winrate_change": None,
            "pickrate_change": None,
        }
        if idx + 1 < len(lines):
            stat = HISTORY_STAT_RE.match(lines[idx + 1])
            if stat:
                entry.update(
                    {
                        "champion_rank": int(stat.group("rank")),
                        "winrate": pct(stat.group("winrate")),
                        "pickrate": pct(stat.group("pickrate")),
                    }
                )
                idx += 1
        if idx + 1 < len(lines):
            change = HISTORY_CHANGE_RE.match(lines[idx + 1])
            if change:
                entry.update(
                    {
                        "rank_change": pct(change.group("rank_change")),
                        "winrate_change": pct(change.group("winrate_change")),
                        "pickrate_change": pct(change.group("pickrate_change")),
                    }
                )
                idx += 1
        stats.append(entry)
        rank += 1
        idx += 1
    return stats


def parse_hero_detail(url: str, page: ParsedPage, captured_at: str) -> dict[str, Any]:
    lines = page.lines
    augment_urls = anchor_url_map(page, "/zh-cn/augments/")
    page_title = next((line for line in lines if "ARAM Mayhem" in line and "海克斯大乱斗" in line), None)
    display_name = None
    alias = None
    tier = None
    winrate = None
    pickrate = None
    patch_label = None
    roles: list[str] = []
    data_date = None
    balance_modifiers: list[str] = []

    for idx, line in enumerate(lines):
        if " · " in line and not alias:
            left, right = line.split(" · ", maxsplit=1)
            display_name = display_name or left.strip()
            alias = right.strip()
        title_match = TIER_TITLE_RE.match(line)
        if title_match:
            tier = title_match.group("tier")
            display_name = display_name or title_match.group("display")
        summary_match = SUMMARY_RE.match(line)
        if summary_match:
            roles = summary_match.group("roles").split()
            winrate = pct(summary_match.group("winrate"))
            pickrate = pct(summary_match.group("pickrate"))
            patch_label = summary_match.group("patch")
            if idx + 1 < len(lines) and ("↑" in lines[idx + 1] or "↓" in lines[idx + 1]):
                balance_modifiers.append(lines[idx + 1])
        if line.startswith("数据日期:"):
            data_date = line.split(":", maxsplit=1)[1].strip()

    if not display_name:
        raise ValueError(f"could not parse champion display name: {url}")

    top_augments: list[dict[str, Any]] = []
    for idx, line in enumerate(lines):
        if line.endswith("最佳强化符文") and idx + 1 < len(lines):
            top_augments = [
                {
                    "rank": rank,
                    "augment_name": pair["name"],
                    "augment_url": augment_urls.get(pair["name"]),
                    "winrate": pair["winrate"],
                }
                for rank, pair in enumerate(parse_percent_pairs(lines[idx + 1]), start=1)
            ]
            break

    return {
        "source_id": SOURCE_ID,
        "source_name": SOURCE_NAME,
        "source_url": url,
        "champion_display_name": display_name,
        "champion_alias": alias,
        "page_title": page_title,
        "patch_label": patch_label,
        "tier": tier,
        "winrate": winrate,
        "pickrate": pickrate,
        "build_archetypes": {
            "roles": roles,
            "balance_modifiers": balance_modifiers,
            "data_date": data_date,
            "top_augments": top_augments,
        },
        "related_articles": [],
        "captured_at": captured_at,
        "capture_method": "manual_public_page_structured_snapshot",
        "notes": "Visible ARAM Mayhem hero page stats only; full page text and long guide prose are not stored.",
        "augment_stats": parse_augment_stats(lines, augment_urls),
        "item_stats": parse_item_stats(lines),
        "skill_stats": parse_skill_stats(lines, data_date),
        "combo_stats": parse_combo_stats(lines, augment_urls),
        "history_stats": parse_history_stats(lines),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--limit", type=int, default=0, help="Capture only the first N hero pages for testing.")
    parser.add_argument("--delay", type=float, default=0.25, help="Delay between hero page reads.")
    args = parser.parse_args()

    captured_at = now_iso()
    index = fetch_page(INDEX_URL)
    targets = find_targets(index)
    if args.limit:
        targets = targets[: args.limit]

    hero_details = []
    failures = []
    for idx, target in enumerate(targets, start=1):
        url = target["url"]
        try:
            detail = parse_hero_detail(url, fetch_page(url), captured_at)
            hero_details.append(detail)
            print(f"[{idx}/{len(targets)}] ok {detail['champion_display_name']} {url}")
        except Exception as exc:  # noqa: BLE001 - keep snapshot moving and record failure.
            failures.append({"url": url, "link_text": target.get("link_text"), "error": str(exc)})
            print(f"[{idx}/{len(targets)}] fail {url}: {exc}", file=sys.stderr)
        if args.delay:
            time.sleep(args.delay)

    payload = {
        "generated_at": now_iso(),
        "source_id": SOURCE_ID,
        "source_name": SOURCE_NAME,
        "source_url": INDEX_URL,
        "target_count": len(targets),
        "captured_count": len(hero_details),
        "failure_count": len(failures),
        "hero_details": hero_details,
        "failures": failures,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "out": str(args.out),
                "targets": len(targets),
                "captured": len(hero_details),
                "failures": len(failures),
                "augment_rows": sum(len(row["augment_stats"]) for row in hero_details),
                "item_rows": sum(len(row["item_stats"]) for row in hero_details),
                "skill_rows": sum(len(row["skill_stats"]) for row in hero_details),
                "combo_rows": sum(len(row["combo_stats"]) for row in hero_details),
                "history_rows": sum(len(row["history_stats"]) for row in hero_details),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
