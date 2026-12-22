"""MusicBrainz ISRC lookup for cross-referencing with open metadata.

Looks up tracks by ISRC (from Exportify CSV) to get:
- MusicBrainz Recording ID (links to AcousticBrainz data dumps)
- Community tags (genre, mood, instrument)
- Relationships (samples, covers, remixes)

ISRC normalization: Spotify sometimes returns lowercase ISRCs,
but MusicBrainz expects uppercase. (community.metabrainz.org)

Rate limit: 1 request/second per MusicBrainz API rules.
"""

import time
import json
import logging
import urllib.request
import urllib.error

from .db import get_db

log = logging.getLogger(__name__)

MB_API = "https://musicbrainz.org/ws/2"
USER_AGENT = "SoundWeave/2.0 (local music recommendation engine)"
RATE_LIMIT = 1.1  # seconds between requests


def lookup_isrc(isrc):
    """Look up a recording by ISRC via MusicBrainz API.

    Returns dict with mbid, tags, and artist credits, or None.
    """
    isrc = isrc.strip().upper()
    if not isrc or len(isrc) != 12:
        return None

    url = f"{MB_API}/isrc/{isrc}?fmt=json&inc=tags+artist-credits+releases"

    req = urllib.request.Request(url)
    req.add_header("User-Agent", USER_AGENT)
    req.add_header("Accept", "application/json")

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        log.warning("MusicBrainz API error for ISRC %s: %s", isrc, e)
        return None
    except Exception as e:
        log.warning("MusicBrainz lookup failed for %s: %s", isrc, e)
        return None

    recordings = data.get("recordings", [])
    if not recordings:
        return None

    rec = recordings[0]
    tags = [t["name"] for t in rec.get("tags", []) if t.get("count", 0) > 0]

    return {
        "mbid": rec.get("id"),
        "title": rec.get("title"),
        "tags": tags,
        "artist_credits": [
            ac["artist"]["name"] for ac in rec.get("artist-credit", [])
            if "artist" in ac
        ],
    }


def enrich_library(db_path=None, limit=None, dry_run=False):
    """Look up ISRCs for all tracks without a MusicBrainz ID.

    Respects MusicBrainz rate limit (1 req/sec).
    """
    conn = get_db(db_path)
    query = """SELECT uri, isrc FROM tracks
               WHERE isrc IS NOT NULL AND isrc != ''
               AND (musicbrainz_id IS NULL OR musicbrainz_id = '')"""
    if limit:
        query += f" LIMIT {int(limit)}"

    tracks = conn.execute(query).fetchall()
    total = len(tracks)
    matched = 0
    skipped = 0

    log.info("Looking up %d ISRCs on MusicBrainz (%.0f min estimated)",
             total, total * RATE_LIMIT / 60)

    for i, row in enumerate(tracks):
        isrc = row["isrc"]
        if not isrc or len(isrc.strip()) < 12:
            skipped += 1
            continue

        result = lookup_isrc(isrc)

        if result and result.get("mbid"):
            if not dry_run:
                # store tags as genre_tags if we don't have them yet
                existing = conn.execute(
                    "SELECT genre_tags FROM tracks WHERE uri = ?",
                    (row["uri"],)
                ).fetchone()

                updates = {"musicbrainz_id": result["mbid"]}
                if not existing["genre_tags"] and result["tags"]:
                    updates["genre_tags"] = json.dumps(
                        {"musicbrainz": result["tags"]}
                    )

                set_clause = ", ".join(f"{k} = ?" for k in updates)
                conn.execute(
                    f"UPDATE tracks SET {set_clause} WHERE uri = ?",
                    list(updates.values()) + [row["uri"]],
                )
                conn.commit()
            matched += 1
            log.info("[%d/%d] %s -> MBID %s (%d tags)",
                     i + 1, total, isrc, result["mbid"], len(result.get("tags", [])))
        else:
            skipped += 1

        if i < total - 1:
            time.sleep(RATE_LIMIT)

    conn.close()
    return {"total": total, "matched": matched, "skipped": skipped}
