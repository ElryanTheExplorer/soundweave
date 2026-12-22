"""Artist payment ledger — track what you owe, what you've bought, and interest.

Philosophy: every listen is a debt to the artist. Streaming pays ~$0.003/play.
Market rate for a FLAC track is ~$1.29, album ~$9.99. The delta is what you owe.

This module tracks:
- Estimated debt per artist (plays × fair rate)
- Purchases made (reduces debt)
- Interest accrual (optional: debt grows over time to incentivize paying)
- Priority ranking (most-listened unpaid artists first)
"""

import json
import math
from datetime import datetime, timezone
from .db import get_db


FLAC_TRACK_PRICE = 1.29
FLAC_ALBUM_PRICE_AVG = 9.99
STREAMING_RATE_PER_PLAY = 0.003
ANNUAL_INTEREST_RATE = 0.05  # 5% annual "conscience interest"

LEDGER_SCHEMA = """
CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    artist TEXT NOT NULL,
    album TEXT,
    track_title TEXT,
    purchase_type TEXT NOT NULL,  -- 'album', 'track', 'merch', 'tip', 'concert'
    platform TEXT,                -- 'bandcamp', 'qobuz', '7digital', 'direct', etc.
    amount REAL NOT NULL,
    currency TEXT DEFAULT 'USD',
    format TEXT,                  -- 'flac', 'wav', 'mp3', 'vinyl', 'cd'
    file_path TEXT,               -- local path to purchased file
    purchased_at TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS artist_ledger (
    artist TEXT PRIMARY KEY,
    total_tracks INTEGER DEFAULT 0,
    total_albums INTEGER DEFAULT 0,
    total_plays INTEGER DEFAULT 0,
    estimated_debt REAL DEFAULT 0.0,  -- what market rate would cost
    amount_paid REAL DEFAULT 0.0,
    interest_accrued REAL DEFAULT 0.0,
    priority TEXT DEFAULT 'normal',  -- 'high', 'normal', 'low', 'paid'
    last_updated TEXT,
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_purchases_artist ON purchases(artist);
CREATE INDEX IF NOT EXISTS idx_ledger_debt ON artist_ledger(estimated_debt);
"""


def init_ledger(db_path=None):
    conn = get_db(db_path)
    conn.executescript(LEDGER_SCHEMA)
    conn.commit()
    return conn


def compute_artist_debts(db_path=None):
    """Calculate what each artist is owed based on library + play history."""
    conn = get_db(db_path)

    # init tables
    conn.executescript(LEDGER_SCHEMA)

    # get library stats per artist
    artists = conn.execute("""
        SELECT artists,
               COUNT(*) as total_tracks,
               COUNT(DISTINCT album) as total_albums
        FROM tracks
        GROUP BY artists
        ORDER BY total_tracks DESC
    """).fetchall()

    # get play counts from streaming history if available
    play_counts = {}
    try:
        rows = conn.execute("""
            SELECT t.artists, COUNT(*) as plays
            FROM streaming_history sh
            JOIN tracks t ON sh.matched_uri = t.uri
            WHERE sh.matched_uri IS NOT NULL
            GROUP BY t.artists
        """).fetchall()
        play_counts = {r["artists"]: r["plays"] for r in rows}
    except Exception:
        pass

    # also count from events table
    event_counts = {}
    try:
        rows = conn.execute("""
            SELECT t.artists, COUNT(*) as plays
            FROM events e
            JOIN tracks t ON e.track_uri = t.uri
            WHERE e.event_type IN ('full_play', 'like', 'replay')
            GROUP BY t.artists
        """).fetchall()
        event_counts = {r["artists"]: r["plays"] for r in rows}
    except Exception:
        pass

    # get existing payments
    payments = {}
    try:
        rows = conn.execute("""
            SELECT artist, SUM(amount) as total_paid
            FROM purchases
            GROUP BY artist
        """).fetchall()
        payments = {r["artist"]: r["total_paid"] for r in rows}
    except Exception:
        pass

    now = datetime.now(timezone.utc).isoformat()
    updated = 0

    for a in artists:
        artist = a["artists"]
        tracks = a["total_tracks"]
        albums = a["total_albums"]
        plays = play_counts.get(artist, 0) + event_counts.get(artist, 0)
        paid = payments.get(artist, 0.0)

        # estimate debt: cost to buy their catalog at market rate
        # if we have many tracks from an album, count album price
        # otherwise per-track
        if tracks >= albums * 5:  # ~5+ tracks per album = buy albums
            debt = albums * FLAC_ALBUM_PRICE_AVG
        elif tracks > albums:
            album_tracks = tracks - albums  # tracks beyond 1 per album
            debt = albums * FLAC_ALBUM_PRICE_AVG * 0.5 + album_tracks * FLAC_TRACK_PRICE
        else:
            debt = tracks * FLAC_TRACK_PRICE

        priority = "paid" if paid >= debt else "high" if tracks > 20 else "normal"

        conn.execute("""
            INSERT OR REPLACE INTO artist_ledger
            (artist, total_tracks, total_albums, total_plays,
             estimated_debt, amount_paid, priority, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (artist, tracks, albums, plays, round(debt, 2),
              round(paid, 2), priority, now))
        updated += 1

    conn.commit()
    conn.close()
    return updated


def get_unpaid_artists(db_path=None, limit=50):
    """Get artists sorted by what you owe them, most first."""
    conn = get_db(db_path)
    try:
        conn.executescript(LEDGER_SCHEMA)
    except Exception:
        pass

    rows = conn.execute("""
        SELECT *, (estimated_debt - amount_paid) as balance
        FROM artist_ledger
        WHERE estimated_debt > amount_paid
        ORDER BY (estimated_debt - amount_paid) DESC
        LIMIT ?
    """, (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_ledger_summary(db_path=None):
    """Total library cost, amount paid, and outstanding balance."""
    conn = get_db(db_path)
    try:
        conn.executescript(LEDGER_SCHEMA)
    except Exception:
        pass

    row = conn.execute("""
        SELECT
            COUNT(*) as total_artists,
            SUM(total_tracks) as total_tracks,
            SUM(estimated_debt) as total_debt,
            SUM(amount_paid) as total_paid,
            SUM(CASE WHEN amount_paid >= estimated_debt THEN 1 ELSE 0 END) as artists_paid,
            SUM(interest_accrued) as total_interest
        FROM artist_ledger
    """).fetchone()
    conn.close()

    if not row or not row["total_artists"]:
        return {"total_artists": 0, "total_debt": 0, "total_paid": 0, "balance": 0}

    return {
        "total_artists": row["total_artists"],
        "total_tracks": row["total_tracks"],
        "total_debt": round(row["total_debt"] or 0, 2),
        "total_paid": round(row["total_paid"] or 0, 2),
        "balance": round((row["total_debt"] or 0) - (row["total_paid"] or 0), 2),
        "artists_paid": row["artists_paid"],
        "total_interest": round(row["total_interest"] or 0, 2),
    }


def record_purchase(db_path=None, artist="", album="", track_title="",
                    purchase_type="album", platform="", amount=0.0,
                    format="flac", file_path="", notes=""):
    """Record a purchase and update the artist ledger."""
    conn = get_db(db_path)
    try:
        conn.executescript(LEDGER_SCHEMA)
    except Exception:
        pass

    now = datetime.now(timezone.utc).isoformat()

    conn.execute("""
        INSERT INTO purchases (artist, album, track_title, purchase_type,
                              platform, amount, format, file_path,
                              purchased_at, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (artist, album, track_title, purchase_type, platform,
          amount, format, file_path, now, notes))

    # update ledger
    conn.execute("""
        UPDATE artist_ledger
        SET amount_paid = amount_paid + ?,
            last_updated = ?
        WHERE artist = ?
    """, (amount, now, artist))

    # check if fully paid
    conn.execute("""
        UPDATE artist_ledger
        SET priority = 'paid'
        WHERE artist = ? AND amount_paid >= estimated_debt
    """, (artist,))

    conn.commit()
    conn.close()


def accrue_interest(db_path=None):
    """Apply conscience interest to unpaid balances.

    5% annual, applied monthly = ~0.407% per month.
    Call this monthly to track growing obligation.
    """
    conn = get_db(db_path)
    monthly_rate = ANNUAL_INTEREST_RATE / 12

    conn.execute("""
        UPDATE artist_ledger
        SET interest_accrued = interest_accrued +
            (estimated_debt - amount_paid) * ?
        WHERE estimated_debt > amount_paid
    """, (monthly_rate,))

    conn.commit()
    conn.close()
