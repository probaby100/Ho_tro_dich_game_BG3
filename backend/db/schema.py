import sqlite3
import urllib.parse
from pathlib import Path
from backend.config import DB_PATH, ensure_dirs

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS project_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS strings (
    handle TEXT PRIMARY KEY,
    version INTEGER NOT NULL DEFAULT 1,
    string_type TEXT NOT NULL DEFAULT 'TranslatedString',
    fs_args_json TEXT NOT NULL DEFAULT '[]',
    source_en TEXT NOT NULL,
    target_vi100 TEXT NOT NULL DEFAULT '',
    target_vi50 TEXT NOT NULL DEFAULT '',
    gender_variants_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'untranslated',
    category_bucket TEXT NOT NULL DEFAULT 'general',
    loca_group TEXT NOT NULL DEFAULT '',
    primary_dialog_uuid TEXT,
    primary_node_uuid TEXT,
    primary_speaker_uuid TEXT,
    speaker_name TEXT NOT NULL DEFAULT '',
    act TEXT NOT NULL DEFAULT '',
    map_key TEXT NOT NULL DEFAULT '',
    area_name TEXT NOT NULL DEFAULT '',
    has_approval INTEGER NOT NULL DEFAULT 0,
    max_approval_abs INTEGER NOT NULL DEFAULT 0,
    has_roll INTEGER NOT NULL DEFAULT 0,
    translator_note TEXT NOT NULL DEFAULT '',
    updated_by TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT '',
    ai_suggest_vi100 TEXT NOT NULL DEFAULT '',
    ai_suggest_vi50 TEXT NOT NULL DEFAULT '',
    ai_suggest_model TEXT NOT NULL DEFAULT '',
    ai_suggest_at TEXT NOT NULL DEFAULT '',
    review_state TEXT NOT NULL DEFAULT 'none'
);

CREATE INDEX IF NOT EXISTS idx_strings_filter ON strings(act, map_key, status);
CREATE INDEX IF NOT EXISTS idx_strings_speaker ON strings(primary_speaker_uuid, status);
CREATE INDEX IF NOT EXISTS idx_strings_dialog ON strings(primary_dialog_uuid);
CREATE INDEX IF NOT EXISTS idx_strings_approval ON strings(has_approval, max_approval_abs DESC);
CREATE INDEX IF NOT EXISTS idx_strings_cat ON strings(category_bucket, status);
CREATE INDEX IF NOT EXISTS idx_strings_status ON strings(status);

CREATE VIRTUAL TABLE IF NOT EXISTS strings_fts USING fts5(
    handle,
    source_en,
    target_vi100,
    target_vi50,
    speaker_name,
    translator_note,
    content='strings',
    content_rowid='rowid',
    tokenize='unicode61 remove_diacritics 0'
);

CREATE TRIGGER IF NOT EXISTS strings_ai AFTER INSERT ON strings BEGIN
    INSERT INTO strings_fts(rowid, handle, source_en, target_vi100, target_vi50, speaker_name, translator_note)
    VALUES (new.rowid, new.handle, new.source_en, new.target_vi100, new.target_vi50, new.speaker_name, new.translator_note);
END;

CREATE TRIGGER IF NOT EXISTS strings_ad AFTER DELETE ON strings BEGIN
    INSERT INTO strings_fts(strings_fts, rowid, handle, source_en, target_vi100, target_vi50, speaker_name, translator_note)
    VALUES ('delete', old.rowid, old.handle, old.source_en, old.target_vi100, old.target_vi50, old.speaker_name, old.translator_note);
END;

CREATE TRIGGER IF NOT EXISTS strings_au AFTER UPDATE OF source_en, target_vi100, target_vi50, speaker_name, translator_note ON strings BEGIN
    INSERT INTO strings_fts(strings_fts, rowid, handle, source_en, target_vi100, target_vi50, speaker_name, translator_note)
    VALUES ('delete', old.rowid, old.handle, old.source_en, old.target_vi100, old.target_vi50, old.speaker_name, old.translator_note);
    INSERT INTO strings_fts(rowid, handle, source_en, target_vi100, target_vi50, speaker_name, translator_note)
    VALUES (new.rowid, new.handle, new.source_en, new.target_vi100, new.target_vi50, new.speaker_name, new.translator_note);
END;

CREATE TABLE IF NOT EXISTS string_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    handle TEXT NOT NULL,
    edition TEXT NOT NULL,
    old_text TEXT,
    new_text TEXT,
    author TEXT NOT NULL DEFAULT 'Người dịch',
    action_type TEXT NOT NULL DEFAULT 'edit',
    batch_id TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_history_handle ON string_history(handle, id DESC);
CREATE INDEX IF NOT EXISTS idx_history_batch ON string_history(batch_id);

CREATE TABLE IF NOT EXISTS characters (
    character_uuid TEXT PRIMARY KEY,
    internal_name TEXT NOT NULL DEFAULT '',
    display_name_handle TEXT NOT NULL DEFAULT '',
    display_name_en TEXT NOT NULL DEFAULT '',
    display_name_vi TEXT NOT NULL DEFAULT '',
    race_uuid TEXT NOT NULL DEFAULT '',
    race_name_en TEXT NOT NULL DEFAULT '',
    race_name_vi TEXT NOT NULL DEFAULT '',
    gender TEXT NOT NULL DEFAULT 'Neutral',
    portrait_key TEXT NOT NULL DEFAULT '',
    portrait_url TEXT NOT NULL DEFAULT '',
    level_name TEXT NOT NULL DEFAULT '',
    pos_x REAL,
    pos_y REAL,
    pos_z REAL,
    faction_uuid TEXT NOT NULL DEFAULT '',
    anubis_config TEXT NOT NULL DEFAULT '',
    is_origin INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_characters_level ON characters(level_name);
CREATE INDEX IF NOT EXISTS idx_characters_name ON characters(internal_name);

CREATE TABLE IF NOT EXISTS dialogs (
    dialog_uuid TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    internal_path TEXT NOT NULL DEFAULT '',
    act TEXT NOT NULL DEFAULT 'System/Global',
    map_key TEXT NOT NULL DEFAULT '',
    subregion_key TEXT NOT NULL DEFAULT '',
    area_name_vi TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    automated INTEGER NOT NULL DEFAULT 0,
    synopsis TEXT NOT NULL DEFAULT '',
    how_to_trigger TEXT NOT NULL DEFAULT '',
    synopsis_vi TEXT NOT NULL DEFAULT '',
    how_to_trigger_vi TEXT NOT NULL DEFAULT '',
    context_ai_model TEXT NOT NULL DEFAULT '',
    context_ai_at TEXT NOT NULL DEFAULT '',
    timeline_id TEXT NOT NULL DEFAULT '',
    speakers_json TEXT NOT NULL DEFAULT '[]',
    root_nodes_json TEXT NOT NULL DEFAULT '[]',
    node_count INTEGER NOT NULL DEFAULT 0,
    line_count INTEGER NOT NULL DEFAULT 0,
    translated_count INTEGER NOT NULL DEFAULT 0,
    has_approval INTEGER NOT NULL DEFAULT 0,
    approval_summary_json TEXT NOT NULL DEFAULT '[]',
    has_roll INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_dialogs_map ON dialogs(act, map_key);
CREATE INDEX IF NOT EXISTS idx_dialogs_approval ON dialogs(has_approval);
CREATE INDEX IF NOT EXISTS idx_dialogs_name ON dialogs(name);
CREATE INDEX IF NOT EXISTS idx_dialogs_roll ON dialogs(has_roll);

CREATE TABLE IF NOT EXISTS dialog_nodes (
    dialog_uuid TEXT NOT NULL,
    node_uuid TEXT NOT NULL,
    ord_index INTEGER NOT NULL DEFAULT 0,
    constructor TEXT NOT NULL,
    speaker_slot INTEGER NOT NULL DEFAULT -1,
    speaker_uuid TEXT,
    listener_uuid TEXT,
    is_root INTEGER NOT NULL DEFAULT 0,
    is_end INTEGER NOT NULL DEFAULT 0,
    show_once INTEGER NOT NULL DEFAULT 0,
    logical_name TEXT NOT NULL DEFAULT '',
    emotion TEXT NOT NULL DEFAULT '',
    attitude TEXT NOT NULL DEFAULT '',
    visual_state TEXT NOT NULL DEFAULT '',
    node_context TEXT NOT NULL DEFAULT '',
    node_context_vi TEXT NOT NULL DEFAULT '',
    editor_pos TEXT NOT NULL DEFAULT '',
    jump_target_uuid TEXT,
    jump_target_point INTEGER,
    source_node_uuid TEXT,
    pop_level INTEGER,
    roll_type TEXT,
    roll_ability TEXT,
    roll_skill TEXT,
    roll_dc_uuid TEXT,
    roll_dc_value INTEGER,
    roll_advantage INTEGER NOT NULL DEFAULT 0,
    roll_success INTEGER,
    approval_rating_uuid TEXT,
    approval_deltas_json TEXT NOT NULL DEFAULT '[]',
    check_flags_json TEXT NOT NULL DEFAULT '[]',
    set_flags_json TEXT NOT NULL DEFAULT '[]',
    consequences_json TEXT NOT NULL DEFAULT '[]',
    tagged_texts_json TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (dialog_uuid, node_uuid)
);

CREATE TABLE IF NOT EXISTS dialog_edges (
    dialog_uuid TEXT NOT NULL,
    parent_uuid TEXT NOT NULL,
    child_uuid TEXT NOT NULL,
    ord INTEGER NOT NULL,
    PRIMARY KEY (dialog_uuid, parent_uuid, ord)
);

CREATE INDEX IF NOT EXISTS idx_dialog_edges_child ON dialog_edges(dialog_uuid, child_uuid);

CREATE TABLE IF NOT EXISTS flags_catalog (
    flag_uuid TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    flag_scope TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS difficulty_classes (
    dc_uuid TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    dc_value INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS approval_reactions (
    reaction_uuid TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    deltas_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS glossary_terms (
    id TEXT PRIMARY KEY,
    term_en TEXT NOT NULL,
    aliases_en_json TEXT NOT NULL DEFAULT '[]',
    translation_vi TEXT NOT NULL,
    translation_vi50 TEXT NOT NULL DEFAULT '',
    friendly_vi TEXT NOT NULL DEFAULT '',
    hostile_vi TEXT NOT NULL DEFAULT '',
    indifferent_vi TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    pronoun_rule TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    deprecated_vi_json TEXT NOT NULL DEFAULT '[]',
    priority TEXT NOT NULL DEFAULT 'standard',
    ui_fixed INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_glossary_term_en ON glossary_terms(term_en COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_glossary_cat ON glossary_terms(category);

CREATE TABLE IF NOT EXISTS import_batches (
    batch_id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    file_format TEXT NOT NULL,
    edition TEXT NOT NULL,
    total_rows INTEGER NOT NULL DEFAULT 0,
    new_count INTEGER NOT NULL DEFAULT 0,
    modified_count INTEGER NOT NULL DEFAULT 0,
    identical_count INTEGER NOT NULL DEFAULT 0,
    warning_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS import_diff_items (
    batch_id TEXT NOT NULL,
    handle TEXT NOT NULL,
    old_vi TEXT NOT NULL DEFAULT '',
    new_vi TEXT NOT NULL DEFAULT '',
    diff_status TEXT NOT NULL,
    tag_ok INTEGER NOT NULL DEFAULT 1,
    tag_issues_json TEXT NOT NULL DEFAULT '[]',
    merged INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (batch_id, handle)
);

CREATE INDEX IF NOT EXISTS idx_import_diff_status ON import_diff_items(batch_id, diff_status, merged);

CREATE TABLE IF NOT EXISTS maps_2d (
    map_key TEXT PRIMARY KEY,
    act TEXT NOT NULL,
    display_name_vi TEXT NOT NULL,
    display_name_en TEXT NOT NULL,
    image_url TEXT NOT NULL DEFAULT '',
    world_min_x REAL NOT NULL,
    world_max_x REAL NOT NULL,
    world_min_z REAL NOT NULL,
    world_max_z REAL NOT NULL,
    img_width INTEGER NOT NULL DEFAULT 2048,
    img_height INTEGER NOT NULL DEFAULT 2048,
    waypoints_json TEXT NOT NULL DEFAULT '[]',
    routes_json TEXT NOT NULL DEFAULT '[]',
    subregions_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS map_encounters (
    encounter_id TEXT PRIMARY KEY,
    map_key TEXT NOT NULL,
    title_vi TEXT NOT NULL,
    title_en TEXT NOT NULL DEFAULT '',
    encounter_type TEXT NOT NULL DEFAULT 'npc',
    world_x REAL NOT NULL,
    world_z REAL NOT NULL,
    radius REAL NOT NULL DEFAULT 18.0,
    summary_vi TEXT NOT NULL DEFAULT '',
    summary_en TEXT NOT NULL DEFAULT '',
    portrait_url TEXT NOT NULL DEFAULT '',
    speaker_uuid TEXT DEFAULT '',
    primary_dialog_uuid TEXT DEFAULT '',
    is_curated INTEGER NOT NULL DEFAULT 0,
    approaches_json TEXT NOT NULL DEFAULT '[]'
);

CREATE INDEX IF NOT EXISTS idx_encounters_map ON map_encounters(map_key, is_curated DESC);

CREATE TABLE IF NOT EXISTS map_books (
    book_id TEXT PRIMARY KEY,
    map_key TEXT NOT NULL,
    book_kind TEXT NOT NULL DEFAULT 'book',
    title_handle TEXT NOT NULL DEFAULT '',
    title_fallback_en TEXT NOT NULL DEFAULT '',
    title_fallback_vi TEXT NOT NULL DEFAULT '',
    content_handle TEXT NOT NULL,
    world_x REAL NOT NULL,
    world_y REAL NOT NULL DEFAULT 0.0,
    world_z REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_map_books_map ON map_books(map_key);

CREATE TABLE IF NOT EXISTS ai_batch_jobs (
    job_id TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'idle',
    edition TEXT NOT NULL DEFAULT 'vi100',
    profile_id TEXT NOT NULL DEFAULT '',
    profile_name TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    concurrency INTEGER NOT NULL DEFAULT 4,
    apply_to_empty INTEGER NOT NULL DEFAULT 0,
    filters_json TEXT NOT NULL DEFAULT '{}',
    total_items INTEGER NOT NULL DEFAULT 0,
    completed_items INTEGER NOT NULL DEFAULT 0,
    succeeded_items INTEGER NOT NULL DEFAULT 0,
    tag_warning_items INTEGER NOT NULL DEFAULT 0,
    failed_items INTEGER NOT NULL DEFAULT 0,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    last_error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_batch_items (
    job_id TEXT NOT NULL,
    ord INTEGER NOT NULL,
    handle TEXT NOT NULL,
    item_status TEXT NOT NULL DEFAULT 'pending',
    suggested_text TEXT NOT NULL DEFAULT '',
    applied_to_empty INTEGER NOT NULL DEFAULT 0,
    tag_ok INTEGER NOT NULL DEFAULT 1,
    tag_issues_json TEXT NOT NULL DEFAULT '[]',
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    error_msg TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (job_id, handle)
);

CREATE INDEX IF NOT EXISTS idx_ai_batch_items_pending ON ai_batch_items(job_id, item_status, ord);
"""

DROP_FTS_TRIGGERS_SQL = """
DROP TRIGGER IF EXISTS strings_ai;
DROP TRIGGER IF EXISTS strings_ad;
DROP TRIGGER IF EXISTS strings_au;
"""

CREATE_FTS_TRIGGERS_SQL = """
CREATE TRIGGER IF NOT EXISTS strings_ai AFTER INSERT ON strings BEGIN
    INSERT INTO strings_fts(rowid, handle, source_en, target_vi100, target_vi50, speaker_name, translator_note)
    VALUES (new.rowid, new.handle, new.source_en, new.target_vi100, new.target_vi50, new.speaker_name, new.translator_note);
END;
CREATE TRIGGER IF NOT EXISTS strings_ad AFTER DELETE ON strings BEGIN
    INSERT INTO strings_fts(strings_fts, rowid, handle, source_en, target_vi100, target_vi50, speaker_name, translator_note)
    VALUES ('delete', old.rowid, old.handle, old.source_en, old.target_vi100, old.target_vi50, old.speaker_name, old.translator_note);
END;
CREATE TRIGGER IF NOT EXISTS strings_au AFTER UPDATE OF source_en, target_vi100, target_vi50, speaker_name, translator_note ON strings BEGIN
    INSERT INTO strings_fts(strings_fts, rowid, handle, source_en, target_vi100, target_vi50, speaker_name, translator_note)
    VALUES ('delete', old.rowid, old.handle, old.source_en, old.target_vi100, old.target_vi50, old.speaker_name, old.translator_note);
    INSERT INTO strings_fts(rowid, handle, source_en, target_vi100, target_vi50, speaker_name, translator_note)
    VALUES (new.rowid, new.handle, new.source_en, new.target_vi100, new.target_vi50, new.speaker_name, new.translator_note);
END;
"""


def get_connection(db_path: Path | str | None = None, read_only: bool = False) -> sqlite3.Connection:
    ensure_dirs()
    target = Path(db_path) if db_path is not None else DB_PATH
    if read_only:
        uri_path = urllib.parse.quote(target.resolve().as_posix(), safe="/:")
        conn = sqlite3.connect(f"file:{uri_path}?mode=ro", uri=True, timeout=30.0, check_same_thread=False)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(target), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    if not read_only:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA busy_timeout = 30000;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    conn.execute("PRAGMA cache_size = -131072;")
    conn.execute("PRAGMA mmap_size = 268435456;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _migrate_columns(conn: sqlite3.Connection) -> None:
    """Idempotently add AI suggestion, review_state, and translated context columns to existing databases."""
    table_additions = {
        "strings": [
            ("ai_suggest_vi100", "TEXT NOT NULL DEFAULT ''"),
            ("ai_suggest_vi50", "TEXT NOT NULL DEFAULT ''"),
            ("ai_suggest_model", "TEXT NOT NULL DEFAULT ''"),
            ("ai_suggest_at", "TEXT NOT NULL DEFAULT ''"),
            ("review_state", "TEXT NOT NULL DEFAULT 'none'"),
        ],
        "dialogs": [
            ("synopsis_vi", "TEXT NOT NULL DEFAULT ''"),
            ("how_to_trigger_vi", "TEXT NOT NULL DEFAULT ''"),
            ("context_ai_model", "TEXT NOT NULL DEFAULT ''"),
            ("context_ai_at", "TEXT NOT NULL DEFAULT ''"),
        ],
        "dialog_nodes": [
            ("node_context_vi", "TEXT NOT NULL DEFAULT ''"),
        ],
        "map_encounters": [
            ("summary_en", "TEXT NOT NULL DEFAULT ''"),
        ],
    }
    for tbl, additions in table_additions.items():
        cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
        if not cols:
            continue
        for col_name, col_def in additions:
            if col_name not in cols:
                conn.execute(f"ALTER TABLE {tbl} ADD COLUMN {col_name} {col_def}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_strings_review_state ON strings(review_state)")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS map_books (
            book_id TEXT PRIMARY KEY,
            map_key TEXT NOT NULL,
            book_kind TEXT NOT NULL DEFAULT 'book',
            title_handle TEXT NOT NULL DEFAULT '',
            title_fallback_en TEXT NOT NULL DEFAULT '',
            title_fallback_vi TEXT NOT NULL DEFAULT '',
            content_handle TEXT NOT NULL,
            world_x REAL NOT NULL,
            world_y REAL NOT NULL DEFAULT 0.0,
            world_z REAL NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_map_books_map ON map_books(map_key)")


def _heal_stale_machine_paths(conn: sqlite3.Connection) -> None:
    """Clear machine-specific directory paths stored in project_meta when moved to another PC."""
    rows = conn.execute(
        "SELECT key, value FROM project_meta WHERE key IN ('release_dir', 'game_data_dir')"
    ).fetchall()
    for r in rows:
        val = (r["value"] or "").strip()
        if val and not Path(val).is_dir():
            conn.execute("UPDATE project_meta SET value = '' WHERE key = ?", (r["key"],))


def init_db(db_path: Path | str | None = None) -> None:
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        _migrate_columns(conn)
        _heal_stale_machine_paths(conn)
        conn.commit()
    finally:
        conn.close()


def rebuild_fts(conn: sqlite3.Connection) -> None:
    conn.execute("INSERT INTO strings_fts(strings_fts) VALUES('rebuild');")
    conn.commit()
