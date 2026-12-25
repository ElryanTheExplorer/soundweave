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

    -- spotify audio features (from CSV export, now irreplaceable)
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
    weight REAL DEFAULT 0.0,

    -- v2: essentia features (JSON blob, ~127 descriptors)
    essentia_features TEXT,
    -- v2: mood/genre tags from classifiers (JSON blob)
    mood_tags TEXT,
    genre_tags TEXT,
    -- v2: MERT embedding (stored as base64-encoded float32 array)
    mert_embedding BLOB,
    -- v2: MusicBrainz recording ID
    musicbrainz_id TEXT,
    -- v2: analysis status
    analysis_status TEXT DEFAULT 'pending',  -- 'pending', 'analyzed', 'no_audio', 'failed'
    analyzed_at TEXT
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    track_uri TEXT NOT NULL,
    event_type TEXT NOT NULL,  -- 'skip_early', 'skip_late', 'full_play', 'like', 'replay'
    position_ms INTEGER,      -- where in the track the event happened
    duration_ms INTEGER,
    context TEXT,              -- json blob for extensibility (hr, chat_mood, etc.)
    session_id INTEGER,        -- v2: link to listening session
    FOREIGN KEY (track_uri) REFERENCES tracks(uri),
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);

-- v2: listening sessions for session-aware sequencing (Brost WWW'19)
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    track_count INTEGER DEFAULT 0,
    energy_target REAL DEFAULT 0.0,
    context TEXT  -- json blob: time_of_day, day_of_week, etc.
);

-- v2: streaming history from Spotify extended export
CREATE TABLE IF NOT EXISTS streaming_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    track_name TEXT,
    artist_name TEXT,
    album_name TEXT,
    ms_played INTEGER,
    track_uri TEXT,
    reason_start TEXT,
    reason_end TEXT,
    shuffle INTEGER,
    skipped INTEGER,
    platform TEXT,
    -- derived
    play_ratio REAL,  -- ms_played / track_duration
    matched_uri TEXT,  -- matched to tracks table uri
    FOREIGN KEY (matched_uri) REFERENCES tracks(uri)
);

CREATE TABLE IF NOT EXISTS playlists (
    id TEXT PRIMARY KEY,       -- spotify URI or generated slug
    name TEXT NOT NULL,
    description TEXT,
    track_count INTEGER DEFAULT 0,
    last_modified TEXT,
    is_collaborative INTEGER DEFAULT 0,
    followers INTEGER DEFAULT 0,
    snapshot TEXT,              -- for change detection
    user_id TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS playlist_tracks (
    playlist_id TEXT NOT NULL,
    track_uri TEXT NOT NULL,
    position INTEGER NOT NULL,
    added_at TEXT,
    added_by TEXT,
    PRIMARY KEY (playlist_id, track_uri),
    FOREIGN KEY (playlist_id) REFERENCES playlists(id),
    FOREIGN KEY (track_uri) REFERENCES tracks(uri)
);

CREATE INDEX IF NOT EXISTS idx_playlist_tracks_uri ON playlist_tracks(track_uri);
CREATE INDEX IF NOT EXISTS idx_playlists_user ON playlists(user_id);

CREATE TABLE IF NOT EXISTS followed_artists (
    artist_uri TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    user_id TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS artist_tracks (
    artist_name TEXT NOT NULL,
    track_uri TEXT NOT NULL,
    PRIMARY KEY (artist_name, track_uri),
    FOREIGN KEY (track_uri) REFERENCES tracks(uri)
);

CREATE INDEX IF NOT EXISTS idx_artist_tracks_name ON artist_tracks(artist_name);
CREATE INDEX IF NOT EXISTS idx_artist_tracks_uri ON artist_tracks(track_uri);

CREATE TABLE IF NOT EXISTS model_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    display_name TEXT,
    adapter_config TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS user_tracks (
    user_id TEXT NOT NULL,
    track_uri TEXT NOT NULL,
    source TEXT NOT NULL,
    added_at TEXT,
    PRIMARY KEY (user_id, track_uri),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (track_uri) REFERENCES tracks(uri)
);

CREATE INDEX IF NOT EXISTS idx_events_track ON events(track_uri);
CREATE INDEX IF NOT EXISTS idx_events_time ON events(timestamp);
CREATE INDEX IF NOT EXISTS idx_tracks_source ON tracks(source);
CREATE INDEX IF NOT EXISTS idx_tracks_isrc ON tracks(isrc);
CREATE INDEX IF NOT EXISTS idx_user_tracks_user ON user_tracks(user_id);
"""

MIGRATIONS = [
    # v2 schema additions
    ("tracks", "essentia_features", "ALTER TABLE tracks ADD COLUMN essentia_features TEXT"),
    ("tracks", "mood_tags", "ALTER TABLE tracks ADD COLUMN mood_tags TEXT"),
    ("tracks", "genre_tags", "ALTER TABLE tracks ADD COLUMN genre_tags TEXT"),
    ("tracks", "mert_embedding", "ALTER TABLE tracks ADD COLUMN mert_embedding BLOB"),
    ("tracks", "musicbrainz_id", "ALTER TABLE tracks ADD COLUMN musicbrainz_id TEXT"),
    ("tracks", "analysis_status", "ALTER TABLE tracks ADD COLUMN analysis_status TEXT DEFAULT 'pending'"),
    ("tracks", "analyzed_at", "ALTER TABLE tracks ADD COLUMN analyzed_at TEXT"),
    ("events", "session_id", "ALTER TABLE events ADD COLUMN session_id INTEGER"),
    # v3 multi-user
    ("events", "user_id", "ALTER TABLE events ADD COLUMN user_id TEXT"),
    ("sessions", "user_id", "ALTER TABLE sessions ADD COLUMN user_id TEXT"),
    ("streaming_history", "user_id", "ALTER TABLE streaming_history ADD COLUMN user_id TEXT"),
]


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
    _run_migrations(conn)
    conn.commit()
    return conn


def _run_migrations(conn):
    for table, column, sql in MIGRATIONS:
        try:
            cols = [row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]
            if column not in cols:
                conn.execute(sql)
        except sqlite3.OperationalError:
            pass

    # post-migration indexes (depend on columns added above)
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_events_session ON events(session_id)",
        "CREATE INDEX IF NOT EXISTS idx_tracks_analysis ON tracks(analysis_status)",
        "CREATE INDEX IF NOT EXISTS idx_streaming_ts ON streaming_history(timestamp)",
        "CREATE INDEX IF NOT EXISTS idx_streaming_uri ON streaming_history(matched_uri)",
    ]:
        try:
            conn.execute(idx_sql)
        except sqlite3.OperationalError:
            pass

    # v3: backfill NULL user_id to "primary" and populate user_tracks
    _backfill_multiuser(conn)

    # v3: populate artist_tracks junction if empty
    try:
        n = conn.execute("SELECT COUNT(*) FROM artist_tracks").fetchone()[0]
        if n == 0:
            rebuild_artist_tracks(conn)
    except sqlite3.OperationalError:
        pass

    # create sessions table if missing
    conn.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            track_count INTEGER DEFAULT 0,
            energy_target REAL DEFAULT 0.0,
            context TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS streaming_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            track_name TEXT,
            artist_name TEXT,
            album_name TEXT,
            ms_played INTEGER,
            track_uri TEXT,
            reason_start TEXT,
            reason_end TEXT,
            shuffle INTEGER,
            skipped INTEGER,
            platform TEXT,
            play_ratio REAL,
            matched_uri TEXT,
            FOREIGN KEY (matched_uri) REFERENCES tracks(uri)
        )
    """)


DEFAULT_USER = "primary"


def _backfill_multiuser(conn):
    user = conn.execute("SELECT id FROM users WHERE id = ?", (DEFAULT_USER,)).fetchone()
    if not user:
        conn.execute(
            "INSERT OR IGNORE INTO users (id, name, display_name) VALUES (?, ?, ?)",
            (DEFAULT_USER, DEFAULT_USER, "Primary"),
        )

    for table in ("events", "sessions", "streaming_history"):
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        if "user_id" in cols:
            conn.execute(f"UPDATE {table} SET user_id = ? WHERE user_id IS NULL", (DEFAULT_USER,))

    existing = conn.execute(
        "SELECT COUNT(*) as n FROM user_tracks"
    ).fetchone()
    if existing["n"] == 0:
        conn.execute("""
            INSERT OR IGNORE INTO user_tracks (user_id, track_uri, source, added_at)
            SELECT ?, uri, source, added_at FROM tracks
        """, (DEFAULT_USER,))


def create_user(conn, user_id, name, display_name=None):
    conn.execute(
        "INSERT INTO users (id, name, display_name) VALUES (?, ?, ?)",
        (user_id, name, display_name or name),
    )
    conn.commit()
    return get_user(conn, user_id)


def get_user(conn, user_id):
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def get_or_create_default_user(conn):
    user = get_user(conn, DEFAULT_USER)
    if not user:
        return create_user(conn, DEFAULT_USER, DEFAULT_USER, "Primary")
    return user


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

            artists_str = row.get("Artist Name(s)", "")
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
                    artists_str,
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
            for artist in artists_str.split(";"):
                artist = artist.strip()
                if artist:
                    conn.execute(
                        "INSERT OR IGNORE INTO artist_tracks (artist_name, track_uri) VALUES (?, ?)",
                        (artist, uri),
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


def ingest_streaming_history(conn, json_path):
    """Ingest Spotify extended streaming history (StreamingHistory_*.json).

    Format per entry:
      ts, master_metadata_track_name, master_metadata_album_artist_name,
      master_metadata_album_album_name, ms_played, spotify_track_uri,
      reason_start, reason_end, shuffle, skipped, platform
    """
    with open(json_path, "r", encoding="utf-8") as f:
        entries = json.load(f)

    imported = 0
    events_created = 0

    for entry in entries:
        ts = entry.get("ts", "")
        track_name = entry.get("master_metadata_track_name", "")
        artist_name = entry.get("master_metadata_album_artist_name", "")
        album_name = entry.get("master_metadata_album_album_name", "")
        ms_played = entry.get("ms_played", 0)
        track_uri = entry.get("spotify_track_uri", "")
        reason_start = entry.get("reason_start", "")
        reason_end = entry.get("reason_end", "")
        shuffle = 1 if entry.get("shuffle") else 0
        skipped = 1 if entry.get("skipped") else 0
        platform = entry.get("platform", "")

        if not track_name and not track_uri:
            continue

        # match to tracks table
        matched_uri = None
        play_ratio = None
        if track_uri:
            match = conn.execute(
                "SELECT uri, duration_ms FROM tracks WHERE uri = ?", (track_uri,)
            ).fetchone()
            if match:
                matched_uri = match["uri"]
                if match["duration_ms"] and match["duration_ms"] > 0:
                    play_ratio = ms_played / match["duration_ms"]

        conn.execute(
            """INSERT INTO streaming_history (
                timestamp, track_name, artist_name, album_name,
                ms_played, track_uri, reason_start, reason_end,
                shuffle, skipped, platform, play_ratio, matched_uri
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (ts, track_name, artist_name, album_name, ms_played,
             track_uri, reason_start, reason_end, shuffle, skipped,
             platform, play_ratio, matched_uri),
        )
        imported += 1

        # also create events for matched tracks
        if matched_uri and ms_played > 5000:  # ignore < 5s plays
            if skipped or reason_end == "fwdbtn":
                if play_ratio is not None and play_ratio < 0.25:
                    event_type = "skip_early"
                else:
                    event_type = "skip_late"
            elif play_ratio is not None and play_ratio > 0.8:
                event_type = "full_play"
            else:
                continue  # partial play, don't create event

            conn.execute(
                """INSERT INTO events (timestamp, track_uri, event_type,
                   position_ms, duration_ms) VALUES (?, ?, ?, ?, ?)""",
                (ts, matched_uri, event_type, ms_played, None),
            )
            events_created += 1

    conn.commit()
    return imported, events_created


def rebuild_artist_tracks(conn):
    """Populate artist_tracks junction table from tracks.artists field."""
    conn.execute("DELETE FROM artist_tracks")
    rows = conn.execute(
        "SELECT uri, artists FROM tracks WHERE artists IS NOT NULL AND artists != ''"
    ).fetchall()
    batch = []
    for row in rows:
        uri = row["uri"]
        for artist in row["artists"].split(";"):
            artist = artist.strip()
            if artist:
                batch.append((artist, uri))
    if batch:
        conn.executemany(
            "INSERT OR IGNORE INTO artist_tracks (artist_name, track_uri) VALUES (?, ?)",
            batch,
        )
    conn.commit()
    return len(batch)


def ingest_playlists_gdpr(conn, gdpr_dir, user_id=None):
    """Ingest playlists from Spotify GDPR export (Playlist1-N.json)."""
    gdpr_dir = Path(gdpr_dir)
    user_id = user_id or DEFAULT_USER

    playlist_files = sorted(gdpr_dir.glob("**/Playlist*.json"))
    if not playlist_files:
        return 0, 0

    total_playlists = 0
    total_tracks = 0

    for pf in playlist_files:
        with open(pf, "r", encoding="utf-8") as f:
            data = json.load(f)

        for pl in data.get("playlists", []):
            name = pl.get("name", "Untitled")
            items = pl.get("items", [])
            if not items:
                continue

            last_modified = pl.get("lastModifiedDate", "")
            followers = pl.get("numberOfFollowers", 0)
            is_collab = 1 if pl.get("collaborators") else 0

            playlist_id = f"gdpr:{name}:{last_modified}"

            existing = conn.execute(
                "SELECT id FROM playlists WHERE id = ?", (playlist_id,)
            ).fetchone()
            if existing:
                continue

            conn.execute(
                """INSERT INTO playlists (id, name, track_count, last_modified,
                   is_collaborative, followers, user_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (playlist_id, name, len(items), last_modified,
                 is_collab, followers, user_id),
            )
            total_playlists += 1

            for pos, item in enumerate(items):
                track = item.get("track", {})
                track_uri = track.get("trackUri", "")
                if not track_uri:
                    continue

                track_name = track.get("trackName", "")
                artist_name = track.get("artistName", "")
                album_name = track.get("albumName", "")
                added_date = item.get("addedDate", "")

                if not conn.execute(
                    "SELECT 1 FROM tracks WHERE uri = ?", (track_uri,)
                ).fetchone():
                    conn.execute(
                        """INSERT OR IGNORE INTO tracks
                           (uri, title, album, artists, source)
                        VALUES (?, ?, ?, ?, 'playlist')""",
                        (track_uri, track_name, album_name, artist_name),
                    )

                conn.execute(
                    """INSERT OR IGNORE INTO playlist_tracks
                       (playlist_id, track_uri, position, added_at)
                    VALUES (?, ?, ?, ?)""",
                    (playlist_id, track_uri, pos, added_date),
                )
                total_tracks += 1

    conn.commit()
    return total_playlists, total_tracks


def ingest_followed_artists_gdpr(conn, gdpr_dir, user_id=None):
    """Ingest followed artists from YourLibrary.json."""
    gdpr_dir = Path(gdpr_dir)
    user_id = user_id or DEFAULT_USER

    lib_files = list(gdpr_dir.glob("**/YourLibrary.json"))
    if not lib_files:
        return 0

    imported = 0
    with open(lib_files[0], "r", encoding="utf-8") as f:
        data = json.load(f)

    for artist in data.get("artists", []):
        uri = artist.get("uri", "")
        name = artist.get("name", "")
        if not uri:
            continue
        conn.execute(
            "INSERT OR IGNORE INTO followed_artists (artist_uri, name, user_id) VALUES (?, ?, ?)",
            (uri, name, user_id),
        )
        imported += 1

    conn.commit()
    return imported


def ingest_extended_streaming_dir(conn, gdpr_dir, user_id=None):
    """Ingest all Streaming_History_Audio_*.json from GDPR extended export."""
    gdpr_dir = Path(gdpr_dir)
    user_id = user_id or DEFAULT_USER

    files = sorted(gdpr_dir.glob("**/Streaming_History_Audio_*.json"))
    if not files:
        return 0, 0

    total_imported = 0
    total_events = 0

    existing_ts = set()
    rows = conn.execute(
        "SELECT timestamp, track_uri FROM streaming_history LIMIT 1"
    ).fetchall()
    if rows:
        all_existing = conn.execute(
            "SELECT timestamp || '|' || COALESCE(track_uri,'') FROM streaming_history"
        ).fetchall()
        existing_ts = {r[0] for r in all_existing}

    for f in files:
        with open(f, "r", encoding="utf-8") as fh:
            entries = json.load(fh)

        batch = []
        for entry in entries:
            ts = entry.get("ts", "")
            track_uri = entry.get("spotify_track_uri", "")
            dedup_key = f"{ts}|{track_uri or ''}"
            if dedup_key in existing_ts:
                continue
            existing_ts.add(dedup_key)

            track_name = entry.get("master_metadata_track_name", "")
            artist_name = entry.get("master_metadata_album_artist_name", "")
            album_name = entry.get("master_metadata_album_album_name", "")
            ms_played = entry.get("ms_played", 0)
            reason_start = entry.get("reason_start", "")
            reason_end = entry.get("reason_end", "")
            shuffle = 1 if entry.get("shuffle") else 0
            skipped = 1 if entry.get("skipped") else 0
            platform = entry.get("platform", "")

            if not track_name and not track_uri:
                continue

            matched_uri = None
            play_ratio = None
            if track_uri:
                match = conn.execute(
                    "SELECT uri, duration_ms FROM tracks WHERE uri = ?", (track_uri,)
                ).fetchone()
                if match:
                    matched_uri = match["uri"]
                    if match["duration_ms"] and match["duration_ms"] > 0:
                        play_ratio = ms_played / match["duration_ms"]

            batch.append((
                ts, track_name, artist_name, album_name, ms_played,
                track_uri, reason_start, reason_end, shuffle, skipped,
                platform, play_ratio, matched_uri, user_id,
            ))

            if matched_uri and ms_played > 5000:
                if skipped or reason_end == "fwdbtn":
                    event_type = "skip_early" if (play_ratio and play_ratio < 0.25) else "skip_late"
                elif play_ratio and play_ratio > 0.8:
                    event_type = "full_play"
                else:
                    event_type = None

                if event_type:
                    conn.execute(
                        """INSERT INTO events (timestamp, track_uri, event_type,
                           position_ms, duration_ms, user_id)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                        (ts, matched_uri, event_type, ms_played, None, user_id),
                    )
                    total_events += 1

        conn.executemany(
            """INSERT INTO streaming_history (
                timestamp, track_name, artist_name, album_name,
                ms_played, track_uri, reason_start, reason_end,
                shuffle, skipped, platform, play_ratio, matched_uri, user_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            batch,
        )
        total_imported += len(batch)

    conn.commit()
    return total_imported, total_events


def get_play_counts(conn):
    """Get play count per track from streaming history."""
    rows = conn.execute("""
        SELECT matched_uri, COUNT(*) as plays,
               SUM(CASE WHEN play_ratio > 0.8 THEN 1 ELSE 0 END) as full_plays,
               SUM(CASE WHEN skipped = 1 THEN 1 ELSE 0 END) as skips,
               AVG(ms_played) as avg_ms_played
        FROM streaming_history
        WHERE matched_uri IS NOT NULL
        GROUP BY matched_uri
        ORDER BY plays DESC
    """).fetchall()
    return [dict(r) for r in rows]


def get_time_patterns(conn):
    """Get listening patterns by hour of day."""
    rows = conn.execute("""
        SELECT
            CAST(strftime('%H', timestamp) AS INTEGER) as hour,
            COUNT(*) as plays,
            AVG(CASE WHEN e.event_type = 'skip_early' THEN 1.0
                     WHEN e.event_type = 'skip_late' THEN 0.5
                     ELSE 0.0 END) as skip_rate,
            AVG(t.energy) as avg_energy,
            AVG(t.valence) as avg_valence,
            AVG(t.tempo) as avg_tempo
        FROM events e
        JOIN tracks t ON e.track_uri = t.uri
        GROUP BY hour
        ORDER BY hour
    """).fetchall()
    return [dict(r) for r in rows]
