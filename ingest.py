#!/usr/bin/env python3
"""Ingest Spotify CSVs and skip history into SoundWeave database."""
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from soundweave.db import init_db, ingest_csv, ingest_skip_history, get_db
from soundweave.preference import PreferenceModel

LIKED_CSV = os.path.expanduser("~/Downloads/Liked_Songs.csv")
SAVED_CSV = os.path.expanduser("~/Downloads/Saved_Albums.csv")

SKIP_JSON_CANDIDATES = [
    "/tmp/claude-1000/s/990938165159/scratchpad/spotify-check/ContextPlayerCommandEvent.json",
    os.path.expanduser("~/Downloads/ContextPlayerCommandEvent.json"),
]


def main():
    conn = init_db()

    if os.path.exists(LIKED_CSV):
        inserted, skipped = ingest_csv(conn, LIKED_CSV, "liked")
        print(f"Liked Songs: {inserted} inserted, {skipped} skipped")
    else:
        print(f"Liked Songs CSV not found at {LIKED_CSV}")

    if os.path.exists(SAVED_CSV):
        inserted, skipped = ingest_csv(conn, SAVED_CSV, "saved_album")
        print(f"Saved Albums: {inserted} inserted, {skipped} skipped")
    else:
        print(f"Saved Albums CSV not found at {SAVED_CSV}")

    for path in SKIP_JSON_CANDIDATES:
        if os.path.exists(path):
            imported = ingest_skip_history(conn, path)
            print(f"Skip history: {imported} events imported from {path}")
            break
    else:
        print("No skip history JSON found")

    liked = conn.execute("SELECT COUNT(*) as n FROM tracks WHERE source = 'liked'").fetchone()["n"]
    saved = conn.execute("SELECT COUNT(*) as n FROM tracks WHERE source = 'saved_album'").fetchone()["n"]
    events = conn.execute("SELECT COUNT(*) as n FROM events").fetchone()["n"]
    print(f"\nDatabase: {liked} liked, {saved} saved_album, {events} events")

    conn.close()

    model = PreferenceModel()
    model.compute_stats()
    model.save_state()
    print("Model stats computed and saved")


if __name__ == "__main__":
    main()
