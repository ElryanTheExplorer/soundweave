#!/usr/bin/env python3
"""SoundWeave ingestion CLI.

Usage:
  python ingest.py --liked ~/Downloads/Liked_Songs.csv
  python ingest.py --saved-albums ~/Downloads/Saved_Albums.csv
  python ingest.py --skip-history ~/path/to/ContextPlayerCommandEvent.json
  python ingest.py --streaming-history ~/path/to/StreamingHistory_music_0.json
  python ingest.py --streaming-history-dir ~/Downloads/my_spotify_data/
  python ingest.py --musicbrainz --limit 100
  python ingest.py --analyze --limit 10
"""

import argparse
import sys
import os
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))

from soundweave.db import (
    init_db, ingest_csv, ingest_skip_history, ingest_streaming_history,
    ingest_playlists_gdpr, ingest_followed_artists_gdpr, ingest_extended_streaming_dir,
)
from soundweave.preference import PreferenceModel


def main():
    parser = argparse.ArgumentParser(description="SoundWeave data ingestion")
    parser.add_argument("--liked", help="Path to Liked Songs CSV (Exportify)")
    parser.add_argument("--saved-albums", help="Path to Saved Albums CSV")
    parser.add_argument("--skip-history", help="Path to ContextPlayerCommandEvent.json")
    parser.add_argument("--streaming-history", help="Path to a StreamingHistory_*.json file")
    parser.add_argument("--streaming-history-dir", help="Directory with StreamingHistory_*.json files")
    parser.add_argument("--musicbrainz", action="store_true", help="Run MusicBrainz ISRC lookup")
    parser.add_argument("--analyze", action="store_true", help="Run local audio analysis")
    parser.add_argument("--limit", type=int, default=None, help="Limit items to process")
    parser.add_argument("--gdpr-dir", help="Root dir of extracted Spotify GDPR export")
    parser.add_argument("--auto", action="store_true", help="Auto-detect files in ~/Downloads")
    args = parser.parse_args()

    conn = init_db()

    # auto mode: detect common file locations
    if args.auto or (not any([args.liked, args.saved_albums, args.skip_history,
                               args.streaming_history, args.streaming_history_dir,
                               args.musicbrainz, args.analyze])):
        downloads = Path.home() / "Downloads"
        liked = downloads / "Liked_Songs.csv"
        saved = downloads / "Saved_Albums.csv"
        if liked.exists():
            args.liked = str(liked)
        if saved.exists():
            args.saved_albums = str(saved)

    if args.liked:
        print(f"Ingesting liked songs from {args.liked}...")
        inserted, skipped = ingest_csv(conn, args.liked, "liked")
        print(f"  Inserted: {inserted}, Skipped: {skipped}")

    if args.saved_albums:
        print(f"Ingesting saved albums from {args.saved_albums}...")
        inserted, skipped = ingest_csv(conn, args.saved_albums, "saved_album")
        print(f"  Inserted: {inserted}, Skipped: {skipped}")

    if args.skip_history:
        print(f"Ingesting skip history from {args.skip_history}...")
        imported = ingest_skip_history(conn, args.skip_history)
        print(f"  Imported: {imported} events")

    if args.streaming_history:
        print(f"Ingesting streaming history from {args.streaming_history}...")
        imported, events = ingest_streaming_history(conn, args.streaming_history)
        print(f"  Imported: {imported} entries, Created: {events} events")

    if args.gdpr_dir:
        gdpr = Path(args.gdpr_dir)
        print(f"Ingesting GDPR export from {gdpr}...")

        playlists, ptracks = ingest_playlists_gdpr(conn, gdpr)
        print(f"  Playlists: {playlists} new, {ptracks} track entries")

        artists = ingest_followed_artists_gdpr(conn, gdpr)
        print(f"  Followed artists: {artists}")

        streams, sevents = ingest_extended_streaming_dir(conn, gdpr)
        print(f"  Streaming history: {streams} entries, {sevents} events")

    if args.streaming_history_dir:
        d = Path(args.streaming_history_dir)
        files = sorted(d.glob("**/StreamingHistory_music_*.json"))
        if not files:
            files = sorted(d.glob("**/StreamingHistory*.json"))
        if not files:
            print(f"No StreamingHistory files found in {d}")
        else:
            total_imported = 0
            total_events = 0
            for f in files:
                print(f"  {f.name}...")
                imported, events = ingest_streaming_history(conn, str(f))
                total_imported += imported
                total_events += events
                print(f"    {imported} entries, {events} events")
            print(f"  Total: {total_imported} entries, {total_events} events")

    liked = conn.execute("SELECT COUNT(*) as n FROM tracks WHERE source = 'liked'").fetchone()["n"]
    saved = conn.execute("SELECT COUNT(*) as n FROM tracks WHERE source = 'saved_album'").fetchone()["n"]
    playlist = conn.execute("SELECT COUNT(*) as n FROM tracks WHERE source = 'playlist'").fetchone()["n"]
    events = conn.execute("SELECT COUNT(*) as n FROM events").fetchone()["n"]
    playlists = conn.execute("SELECT COUNT(*) as n FROM playlists").fetchone()["n"]
    streams = conn.execute("SELECT COUNT(*) as n FROM streaming_history").fetchone()["n"]
    print(f"\nDatabase: {liked} liked, {saved} saved_album, {playlist} playlist-only tracks")
    print(f"  {playlists} playlists, {events} events, {streams} streaming history")

    conn.close()

    model = PreferenceModel()
    model.compute_stats()
    model.save_state()
    print("Model stats computed and saved")

    if args.musicbrainz:
        from soundweave.musicbrainz import enrich_library
        print(f"\nRunning MusicBrainz ISRC lookup (limit={args.limit or 'all'})...")
        result = enrich_library(limit=args.limit)
        print(f"  Matched: {result['matched']}/{result['total']}, Skipped: {result['skipped']}")

    if args.analyze:
        from soundweave.analyze import analyze_library
        print(f"\nRunning audio analysis (limit={args.limit or 'all'})...")
        result = analyze_library(limit=args.limit)
        print(f"  Analyzed: {result['analyzed']}/{result['total']}, Failed: {result['failed']}")


if __name__ == "__main__":
    main()
