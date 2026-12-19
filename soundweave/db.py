import sqlite3
import csv
import json
import os
from pathlib import Path
from datetime import datetime, timezone

DB_PATH = Path(__file__).parent.parent / "soundweave.db"

CAMELOT_MAP = {
    (0, 1): "8B", (0, 0): "5A",   # C major / C minor
    (1, 1): "3B", (1, 0): "12A",  # C# major / C# minor
    (2, 1): "10B", (2, 0): "7A",  # D major / D minor
    (3, 1): "5B", (3, 0): "2A",   # D# major / D# minor
    (4, 1): "12B", (4, 0): "9A",  # E major / E minor
    (5, 1): "7B", (5, 0): "4A",   # F major / F minor
    (6, 1): "2B", (6, 0): "11A",  # F# major / F# minor
    (7, 1): "9B", (7, 0): "6A",   # G major / G minor
    (8, 1): "4B", (8, 0): "1A",   # G# major / G# minor
    (9, 1): "11B", (9, 0): "8A",  # A major / A minor
    (10, 1): "6B", (10, 0): "3A", # A# major / A# minor
    (11, 1): "1B", (11, 0): "10A", # B major / B minor
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracks (
    uri TEXT PRIMARY KEY,
    isrc TEXT,
    title TEXT NOT NULL,
    album TEXT,
    artists TEXT,
    release_date TEXT,
    duration_ms INTEGER,
    popularity INTEGER,
    explicit INTEGER,
    added_at TEXT,
    genres TEXT,
    record_label TEXT,
    source TEXT NOT NULL,  -- 'liked' or 'saved_album'

    -- audio features
    danceability REAL,
    energy REAL,
    key INTEGER,
    loudness REAL,
    mode INTEGER,
    speechiness REAL,
    acousticness REAL,
    instrumentalness REAL,
    liveness REAL,
    valence REAL,
    tempo REAL,
    time_signature INTEGER,

    -- derived
    camelot TEXT,
    effective_bpm REAL,  -- normalized to 70-140 range (halving/doubling)

    -- local file path (null if not matched)
    local_path TEXT,

    -- preference model
    weight REAL DEFAULT 0.0
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    track_uri TEXT NOT NULL,
    event_type TEXT NOT NULL,  -- 'skip_early', 'skip_late', 'full_play', 'like', 'replay'
    position_ms INTEGER,      -- where in the track the event happened
    duration_ms INTEGER,
    context TEXT,              -- json blob for extensibility (hr, chat_mood, etc.)
    FOREIGN KEY (track_uri) REFERENCES tracks(uri)
);

CREATE TABLE IF NOT EXISTS model_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_track ON events(track_uri);
CREATE INDEX IF NOT EXISTS idx_events_time ON events(timestamp);
CREATE INDEX IF NOT EXISTS idx_tracks_source ON tracks(source);
"""


def normalize_bpm(tempo):
    if tempo is None or tempo <= 0:
        return tempo
    bpm = tempo
    while bpm > 140:
        bpm /= 2
    while bpm < 70:
        bpm *= 2
    return round(bpm, 2)


def get_camelot(key, mode):
    try:
        return CAMELOT_MAP.get((int(key), int(mode)), "?")
    except (ValueError, TypeError):
        return "?"


def get_db(db_path=None):
    path = db_path or DB_PATH
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(db_path=None):
    conn = get_db(db_path)
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def ingest_csv(conn, csv_path, source):
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        inserted = 0
        skipped = 0
        for row in reader:
            uri = row.get("Track URI", "").strip()
            if not uri:
                skipped += 1
                continue

            try:
                key = int(row.get("Key", -1) or -1)
            except (ValueError, TypeError):
                key = -1
            try:
                mode = int(row.get("Mode", 0) or 0)
            except (ValueError, TypeError):
                mode = 0
            try:
                tempo = float(row.get("Tempo", 0) or 0)
            except (ValueError, TypeError):
                tempo = 0.0

            existing = conn.execute(
                "SELECT source FROM tracks WHERE uri = ?", (uri,)
            ).fetchone()
            if existing:
                if existing["source"] == "saved_album" and source == "liked":
                    conn.execute(
                        "UPDATE tracks SET source = 'liked' WHERE uri = ?", (uri,)
                    )
                skipped += 1
                continue

            def safe_float(val, default=0.0):
                try:
                    return float(val) if val not in (None, "") else default
                except (ValueError, TypeError):
                    return default

            def safe_int(val, default=0):
                try:
                    return int(val) if val not in (None, "") else default
                except (ValueError, TypeError):
                    return default

            conn.execute(
                """INSERT INTO tracks (
                    uri, isrc, title, album, artists, release_date,
                    duration_ms, popularity, explicit, added_at, genres,
                    record_label, source, danceability, energy, key, loudness,
                    mode, speechiness, acousticness, instrumentalness,
                    liveness, valence, tempo, time_signature,
                    camelot, effective_bpm
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    uri,
                    row.get("ISRC", ""),
                    row.get("Track Name", "Unknown"),
                    row.get("Album Name", ""),
                    row.get("Artist Name(s)", ""),
                    row.get("Release Date", ""),
                    safe_int(row.get("Duration (ms)")),
                    safe_int(row.get("Popularity")),
                    1 if row.get("Explicit", "").lower() == "true" else 0,
                    row.get("Added At", ""),
                    row.get("Genres", ""),
                    row.get("Record Label", ""),
                    source,
                    safe_float(row.get("Danceability")),
                    safe_float(row.get("Energy")),
                    key,
                    safe_float(row.get("Loudness")),
                    mode,
                    safe_float(row.get("Speechiness")),
                    safe_float(row.get("Acousticness")),
                    safe_float(row.get("Instrumentalness")),
                    safe_float(row.get("Liveness")),
                    safe_float(row.get("Valence")),
                    tempo,
                    safe_int(row.get("Time Signature"), 4),
                    get_camelot(key, mode),
                    normalize_bpm(tempo),
                ),
            )
            inserted += 1

        conn.commit()
    return inserted, skipped


def ingest_skip_history(conn, json_path):
    with open(json_path, "r") as f:
        events = json.load(f)

    imported = 0
    for ev in events:
        cmd = ev.get("message_command", "")
        if cmd not in ("skip_to_next_track", "skip_to_prev_track", "play"):
            continue

        track_uri = ev.get("message_current_context_track_uri", "")
        if not track_uri or not track_uri.startswith("spotify:track:"):
            continue

        position_ms = ev.get("message_current_context_position_as_of_timestamp")
        duration_ms = ev.get("message_current_context_duration")
        timestamp_ms = ev.get("context_time") or ev.get("timestamp_utc")

        if isinstance(timestamp_ms, (int, float)):
            ts = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc).isoformat()
        else:
            ts = str(timestamp_ms)

        exists = conn.execute(
            "SELECT 1 FROM tracks WHERE uri = ?", (track_uri,)
        ).fetchone()
        if not exists:
            continue

        if cmd.startswith("skip_to"):
            if position_ms and duration_ms and duration_ms > 0:
                ratio = position_ms / duration_ms
                event_type = "skip_early" if ratio < 0.25 else "skip_late"
            else:
                event_type = "skip_early"
        else:
            event_type = "full_play"

        conn.execute(
            "INSERT INTO events (timestamp, track_uri, event_type, position_ms, duration_ms) VALUES (?, ?, ?, ?, ?)",
            (ts, track_uri, event_type, position_ms, duration_ms),
        )
        imported += 1

    conn.commit()
    return imported
