PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS public_stat_snapshots (
    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_url TEXT NOT NULL,
    page_title TEXT,
    patch_label TEXT,
    visible_scope TEXT NOT NULL,
    capture_method TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    notes TEXT,
    FOREIGN KEY (source_id) REFERENCES data_sources(source_id)
);

CREATE TABLE IF NOT EXISTS public_champion_stats (
    public_stat_id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id INTEGER NOT NULL,
    rank INTEGER,
    champion_display_name TEXT NOT NULL,
    champion_alias TEXT,
    tier TEXT,
    winrate REAL,
    pickrate REAL,
    recommended_augments_json TEXT,
    source_entity_url TEXT,
    notes TEXT,
    FOREIGN KEY (snapshot_id) REFERENCES public_stat_snapshots(snapshot_id)
);

CREATE INDEX IF NOT EXISTS idx_public_champion_stats_snapshot
ON public_champion_stats(snapshot_id);

CREATE INDEX IF NOT EXISTS idx_public_champion_stats_champion
ON public_champion_stats(champion_display_name);

CREATE TABLE IF NOT EXISTS public_combo_notes (
    combo_note_id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id INTEGER NOT NULL,
    rank INTEGER,
    champion_display_name TEXT,
    augment_name TEXT,
    tier TEXT,
    rating_label TEXT,
    note_summary TEXT,
    source_entity_url TEXT,
    FOREIGN KEY (snapshot_id) REFERENCES public_stat_snapshots(snapshot_id)
);

CREATE TABLE IF NOT EXISTS public_site_notes (
    site_note_id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id INTEGER NOT NULL,
    note_type TEXT NOT NULL,
    note_summary TEXT NOT NULL,
    source_entity_url TEXT,
    FOREIGN KEY (snapshot_id) REFERENCES public_stat_snapshots(snapshot_id)
);

CREATE TABLE IF NOT EXISTS public_hero_detail_snapshots (
    detail_snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_url TEXT NOT NULL,
    champion_key TEXT,
    champion_id INTEGER,
    champion_display_name TEXT NOT NULL,
    champion_alias TEXT,
    page_title TEXT,
    patch_label TEXT,
    tier TEXT,
    winrate REAL,
    pickrate REAL,
    build_archetypes_json TEXT,
    related_articles_json TEXT,
    captured_at TEXT NOT NULL,
    capture_method TEXT NOT NULL,
    notes TEXT,
    FOREIGN KEY (source_id) REFERENCES data_sources(source_id)
);

CREATE INDEX IF NOT EXISTS idx_public_hero_detail_source
ON public_hero_detail_snapshots(source_id);

CREATE INDEX IF NOT EXISTS idx_public_hero_detail_champion
ON public_hero_detail_snapshots(champion_key, champion_id, champion_alias);

CREATE TABLE IF NOT EXISTS public_hero_augment_stats (
    hero_augment_stat_id INTEGER PRIMARY KEY AUTOINCREMENT,
    detail_snapshot_id INTEGER NOT NULL,
    rank INTEGER NOT NULL,
    augment_name TEXT NOT NULL,
    augment_url TEXT,
    tier TEXT,
    winrate REAL,
    pickrate REAL,
    FOREIGN KEY (detail_snapshot_id) REFERENCES public_hero_detail_snapshots(detail_snapshot_id)
);

CREATE INDEX IF NOT EXISTS idx_public_hero_augment_detail
ON public_hero_augment_stats(detail_snapshot_id);

CREATE INDEX IF NOT EXISTS idx_public_hero_augment_name
ON public_hero_augment_stats(augment_name);

CREATE TABLE IF NOT EXISTS public_hero_item_stats (
    hero_item_stat_id INTEGER PRIMARY KEY AUTOINCREMENT,
    detail_snapshot_id INTEGER NOT NULL,
    section TEXT NOT NULL,
    rank INTEGER,
    item_name TEXT,
    item_id INTEGER,
    item_names_json TEXT,
    item_ids_json TEXT,
    winrate REAL,
    pickrate REAL,
    FOREIGN KEY (detail_snapshot_id) REFERENCES public_hero_detail_snapshots(detail_snapshot_id)
);

CREATE INDEX IF NOT EXISTS idx_public_hero_item_detail
ON public_hero_item_stats(detail_snapshot_id);

CREATE TABLE IF NOT EXISTS public_hero_skill_stats (
    hero_skill_stat_id INTEGER PRIMARY KEY AUTOINCREMENT,
    detail_snapshot_id INTEGER NOT NULL,
    section TEXT NOT NULL,
    rank INTEGER,
    skill_order TEXT NOT NULL,
    data_date TEXT,
    winrate REAL,
    pickrate REAL,
    FOREIGN KEY (detail_snapshot_id) REFERENCES public_hero_detail_snapshots(detail_snapshot_id)
);

CREATE INDEX IF NOT EXISTS idx_public_hero_skill_detail
ON public_hero_skill_stats(detail_snapshot_id);

CREATE TABLE IF NOT EXISTS public_hero_combo_stats (
    hero_combo_stat_id INTEGER PRIMARY KEY AUTOINCREMENT,
    detail_snapshot_id INTEGER NOT NULL,
    rank INTEGER,
    augment_name TEXT NOT NULL,
    combo_tier TEXT,
    rating_label TEXT,
    summary_excerpt TEXT,
    source_entity_url TEXT,
    FOREIGN KEY (detail_snapshot_id) REFERENCES public_hero_detail_snapshots(detail_snapshot_id)
);

CREATE INDEX IF NOT EXISTS idx_public_hero_combo_detail
ON public_hero_combo_stats(detail_snapshot_id);

CREATE INDEX IF NOT EXISTS idx_public_hero_combo_augment
ON public_hero_combo_stats(augment_name);

CREATE TABLE IF NOT EXISTS public_hero_history_stats (
    hero_history_stat_id INTEGER PRIMARY KEY AUTOINCREMENT,
    detail_snapshot_id INTEGER NOT NULL,
    rank INTEGER,
    snapshot_label TEXT NOT NULL,
    patch_label TEXT,
    tier TEXT,
    champion_rank INTEGER,
    winrate REAL,
    pickrate REAL,
    rank_change REAL,
    winrate_change REAL,
    pickrate_change REAL,
    notes TEXT,
    FOREIGN KEY (detail_snapshot_id) REFERENCES public_hero_detail_snapshots(detail_snapshot_id)
);

CREATE INDEX IF NOT EXISTS idx_public_hero_history_detail
ON public_hero_history_stats(detail_snapshot_id);
