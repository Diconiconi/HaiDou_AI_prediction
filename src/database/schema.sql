PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS app_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS data_sources (
    source_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    base_url TEXT,
    enabled INTEGER NOT NULL DEFAULT 0,
    priority INTEGER NOT NULL DEFAULT 100,
    crawl_policy TEXT,
    notes TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS patches (
    patch TEXT PRIMARY KEY,
    locale TEXT NOT NULL,
    mode TEXT NOT NULL,
    is_latest INTEGER NOT NULL DEFAULT 0,
    retrieved_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_records (
    record_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    source_url TEXT NOT NULL,
    local_path TEXT NOT NULL,
    patch TEXT NOT NULL,
    locale TEXT NOT NULL,
    checksum_sha256 TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    notes TEXT,
    FOREIGN KEY (source_id) REFERENCES data_sources(source_id)
);

CREATE TABLE IF NOT EXISTS champions (
    patch TEXT NOT NULL,
    champion_key TEXT NOT NULL,
    champion_id INTEGER,
    name TEXT NOT NULL,
    title TEXT,
    blurb TEXT,
    partype TEXT,
    tags_json TEXT,
    info_json TEXT,
    stats_json TEXT,
    image_full TEXT,
    icon_url TEXT,
    source_id TEXT NOT NULL,
    source_url TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    PRIMARY KEY (patch, champion_key),
    FOREIGN KEY (source_id) REFERENCES data_sources(source_id)
);

CREATE INDEX IF NOT EXISTS idx_champions_name ON champions(name);
CREATE INDEX IF NOT EXISTS idx_champions_id ON champions(champion_id);

CREATE TABLE IF NOT EXISTS champion_passives (
    patch TEXT NOT NULL,
    champion_key TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    image_full TEXT,
    icon_url TEXT,
    source_id TEXT NOT NULL,
    source_url TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    PRIMARY KEY (patch, champion_key),
    FOREIGN KEY (patch, champion_key) REFERENCES champions(patch, champion_key),
    FOREIGN KEY (source_id) REFERENCES data_sources(source_id)
);

CREATE TABLE IF NOT EXISTS champion_spells (
    patch TEXT NOT NULL,
    champion_key TEXT NOT NULL,
    spell_slot TEXT NOT NULL,
    spell_id TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    tooltip TEXT,
    maxrank INTEGER,
    cooldown_json TEXT,
    cost_json TEXT,
    range_json TEXT,
    resource TEXT,
    image_full TEXT,
    icon_url TEXT,
    source_id TEXT NOT NULL,
    source_url TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    PRIMARY KEY (patch, champion_key, spell_slot),
    FOREIGN KEY (patch, champion_key) REFERENCES champions(patch, champion_key),
    FOREIGN KEY (source_id) REFERENCES data_sources(source_id)
);

CREATE TABLE IF NOT EXISTS items (
    patch TEXT NOT NULL,
    item_id TEXT NOT NULL,
    source_id TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    plaintext TEXT,
    colloq TEXT,
    tags_json TEXT,
    maps_json TEXT,
    stats_json TEXT,
    from_json TEXT,
    to_json TEXT,
    gold_base INTEGER,
    gold_total INTEGER,
    gold_sell INTEGER,
    purchasable INTEGER,
    in_store INTEGER,
    active INTEGER,
    icon_path TEXT,
    icon_url TEXT,
    raw_json TEXT,
    source_url TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    PRIMARY KEY (patch, item_id, source_id),
    FOREIGN KEY (source_id) REFERENCES data_sources(source_id)
);

CREATE INDEX IF NOT EXISTS idx_items_name ON items(name);
CREATE INDEX IF NOT EXISTS idx_items_source ON items(source_id);

CREATE TABLE IF NOT EXISTS summoner_spells (
    patch TEXT NOT NULL,
    spell_key TEXT NOT NULL,
    spell_id INTEGER,
    name TEXT NOT NULL,
    description TEXT,
    tooltip TEXT,
    modes_json TEXT,
    cooldown_json TEXT,
    cost_json TEXT,
    range_json TEXT,
    image_full TEXT,
    icon_url TEXT,
    source_id TEXT NOT NULL,
    source_url TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    PRIMARY KEY (patch, spell_key),
    FOREIGN KEY (source_id) REFERENCES data_sources(source_id)
);

CREATE TABLE IF NOT EXISTS augments (
    patch TEXT NOT NULL,
    augment_key TEXT NOT NULL,
    augment_id INTEGER,
    name TEXT NOT NULL,
    simple_name TEXT,
    rarity TEXT,
    mode_hint TEXT,
    icon_path TEXT,
    icon_url TEXT,
    raw_json TEXT,
    source_id TEXT NOT NULL,
    source_url TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    PRIMARY KEY (patch, augment_key, source_id),
    FOREIGN KEY (source_id) REFERENCES data_sources(source_id)
);

CREATE INDEX IF NOT EXISTS idx_augments_name ON augments(name);
CREATE INDEX IF NOT EXISTS idx_augments_rarity ON augments(rarity);
CREATE INDEX IF NOT EXISTS idx_augments_mode_hint ON augments(mode_hint);

CREATE TABLE IF NOT EXISTS matches (
    match_id TEXT PRIMARY KEY,
    patch TEXT NOT NULL,
    mode TEXT NOT NULL,
    source_id TEXT NOT NULL,
    played_at TEXT,
    result TEXT,
    notes TEXT,
    raw_json TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (source_id) REFERENCES data_sources(source_id)
);

CREATE TABLE IF NOT EXISTS player_decisions (
    decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id TEXT,
    patch TEXT NOT NULL,
    mode TEXT NOT NULL,
    champion_key TEXT,
    round_label TEXT,
    decision_type TEXT NOT NULL,
    offered_options_json TEXT,
    chosen_option_key TEXT,
    owned_augments_json TEXT,
    owned_items_json TEXT,
    context_json TEXT,
    outcome_json TEXT,
    source_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (match_id) REFERENCES matches(match_id),
    FOREIGN KEY (source_id) REFERENCES data_sources(source_id)
);

CREATE TABLE IF NOT EXISTS decision_stats (
    stat_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patch TEXT NOT NULL,
    mode TEXT NOT NULL,
    champion_key TEXT,
    context_hash TEXT NOT NULL,
    candidate_type TEXT NOT NULL,
    candidate_key TEXT NOT NULL,
    sample_count INTEGER NOT NULL DEFAULT 0,
    wins INTEGER,
    winrate REAL,
    delta_winrate REAL,
    confidence TEXT NOT NULL DEFAULT 'unknown',
    policy_visibility TEXT NOT NULL DEFAULT 'offline_only',
    source_id TEXT NOT NULL,
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (patch, mode, champion_key, context_hash, candidate_type, candidate_key, source_id),
    FOREIGN KEY (source_id) REFERENCES data_sources(source_id)
);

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

CREATE TABLE IF NOT EXISTS ocr_samples (
    sample_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patch TEXT,
    mode TEXT,
    screenshot_path TEXT NOT NULL,
    ocr_text TEXT,
    parsed_json TEXT,
    anonymized INTEGER NOT NULL DEFAULT 0,
    source_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (source_id) REFERENCES data_sources(source_id)
);

CREATE TABLE IF NOT EXISTS recommendation_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patch TEXT NOT NULL,
    mode TEXT NOT NULL,
    champion_key TEXT,
    input_json TEXT NOT NULL,
    policy_json TEXT NOT NULL,
    model_name TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recommendation_options (
    option_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    option_type TEXT NOT NULL,
    option_key TEXT NOT NULL,
    rank INTEGER NOT NULL,
    score REAL,
    confidence TEXT,
    explanation TEXT,
    source_trace_json TEXT,
    FOREIGN KEY (run_id) REFERENCES recommendation_runs(run_id)
);

CREATE TABLE IF NOT EXISTS search_documents (
    doc_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patch TEXT NOT NULL,
    locale TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_key TEXT NOT NULL,
    name TEXT NOT NULL,
    search_text TEXT NOT NULL,
    source_id TEXT NOT NULL,
    source_url TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (patch, locale, entity_type, entity_key, source_id),
    FOREIGN KEY (source_id) REFERENCES data_sources(source_id)
);

CREATE VIRTUAL TABLE IF NOT EXISTS search_documents_fts
USING fts5(patch, locale, entity_type, entity_key, name, search_text);
