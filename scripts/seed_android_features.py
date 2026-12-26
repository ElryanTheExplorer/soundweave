#!/usr/bin/env python3
"""Export Spotify audio features and model state from Python DB, matched to Android track URIs.

Reads the phone's DB (pulled via adb) to get Android content:// URIs,
matches by normalized title+artist against the Python soundweave.db,
and writes features.json + model_state.json + play_counts.json for the app to import.
"""

import json
import re
import sqlite3
import sys
from pathlib import Path

PYTHON_DB = Path(__file__).parent.parent / "soundweave.db"
PHONE_DB = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/mnt/secondary/soundweave-backup-20261225-165433/soundweave.db")
OUT_DIR = Path(__file__).parent.parent / "android-seed"

FEATURE_COLS = [
    "danceability", "energy", "loudness", "speechiness",
    "acousticness", "instrumentalness", "liveness", "valence",
    "tempo",
]


def normalize(s: str) -> str:
    return re.sub(r'[\W_]+', '', s.casefold())


def main():
    OUT_DIR.mkdir(exist_ok=True)

    # Load Android tracks: URI → (normalized_title, normalized_artist)
    phone_conn = sqlite3.connect(str(PHONE_DB))
    phone_conn.row_factory = sqlite3.Row
    phone_tracks = phone_conn.execute(
        "SELECT uri, title, artists FROM tracks WHERE localPath IS NOT NULL"
    ).fetchall()
    phone_conn.close()

    android_lookup: dict[str, str] = {}
    for row in phone_tracks:
        key = normalize(row["title"]) + "|" + normalize(row["artists"] or "")
        android_lookup[key] = row["uri"]

    print(f"Android tracks: {len(phone_tracks)} total, {len(android_lookup)} unique keys")

    # Load Python tracks with features
    py_conn = sqlite3.connect(str(PYTHON_DB))
    py_conn.row_factory = sqlite3.Row
    py_tracks = py_conn.execute(
        f"""SELECT title, artists, {', '.join(FEATURE_COLS)},
                   popularity, camelot, effective_bpm
            FROM tracks
            WHERE energy IS NOT NULL AND energy != 0.0"""
    ).fetchall()

    # Build features dict keyed by Android URI
    features = {}
    matched = 0
    for row in py_tracks:
        key = normalize(row["title"]) + "|" + normalize(row["artists"] or "")
        android_uri = android_lookup.get(key)
        if android_uri:
            features[android_uri] = {
                col: row[col] for col in FEATURE_COLS if row[col] is not None
            }
            if row["popularity"] is not None:
                features[android_uri]["popularity"] = row["popularity"]
            if row["camelot"] and row["camelot"] != "?":
                features[android_uri]["camelot"] = row["camelot"]
            if row["effective_bpm"] and row["effective_bpm"] > 0:
                features[android_uri]["effectiveBpm"] = row["effective_bpm"]
            matched += 1

    print(f"Python tracks with features: {len(py_tracks)}")
    print(f"Matched to Android URIs: {matched}")
    print(f"Match rate: {matched / len(py_tracks) * 100:.1f}%")

    with open(OUT_DIR / "features.json", "w") as f:
        json.dump(features, f)
    print(f"Wrote {len(features)} features to {OUT_DIR / 'features.json'}")

    # Export model state (use unprefixed key with actual learned weights)
    model_row = py_conn.execute(
        "SELECT value FROM model_state WHERE key = 'preference_model'"
    ).fetchone()
    if model_row:
        with open(OUT_DIR / "model_state.json", "w") as f:
            f.write(model_row["value"])
        print(f"Wrote model state to {OUT_DIR / 'model_state.json'}")

    # Aggregate play counts from streaming_history matched to Android URIs
    history_rows = py_conn.execute(
        """SELECT matched_uri, COUNT(*) as plays, MAX(timestamp) as last_played
           FROM streaming_history
           WHERE matched_uri IS NOT NULL
           GROUP BY matched_uri"""
    ).fetchall()

    # Match streaming history URIs to Android URIs via Python tracks
    py_uri_to_key = {}
    all_py_tracks = py_conn.execute(
        "SELECT uri, title, artists FROM tracks"
    ).fetchall()
    for row in all_py_tracks:
        key = normalize(row["title"]) + "|" + normalize(row["artists"] or "")
        py_uri_to_key[row["uri"]] = key

    play_counts = {}
    for row in history_rows:
        key = py_uri_to_key.get(row["matched_uri"])
        if key:
            android_uri = android_lookup.get(key)
            if android_uri:
                existing = play_counts.get(android_uri, {"playCount": 0})
                existing["playCount"] += row["plays"]
                existing["lastPlayedAt"] = row["last_played"]
                play_counts[android_uri] = existing

    with open(OUT_DIR / "play_counts.json", "w") as f:
        json.dump(play_counts, f)
    print(f"Wrote {len(play_counts)} play counts to {OUT_DIR / 'play_counts.json'}")

    py_conn.close()


if __name__ == "__main__":
    main()
