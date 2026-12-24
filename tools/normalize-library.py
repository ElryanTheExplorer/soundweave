#!/usr/bin/env python3
"""Scan music library and write EBU R128 / ReplayGain tags.

Tags only — no re-encoding. Runs r128gain per artist directory so one
corrupt file doesn't kill the whole scan. Skips already-tagged files.
"""

import subprocess
import sys
import os
import fcntl
from pathlib import Path
from datetime import datetime

LIBRARY = Path("/mnt/secondary/music-pull/library")
LOG = Path("/mnt/secondary/music-pull/normalize.log")
LOCKFILE = Path("/tmp/soundweave-normalize.lock")
AUDIO_EXTS = {".flac", ".mp3", ".ogg", ".opus", ".m4a", ".wav"}


def log(msg):
    line = f"{datetime.now().isoformat()} {msg}"
    print(line)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def has_audio(d: Path) -> bool:
    return any(f.suffix.lower() in AUDIO_EXTS for f in d.rglob("*") if f.is_file())


def main():
    library = Path(sys.argv[1]) if len(sys.argv) > 1 else LIBRARY

    if "--dry-run" in sys.argv:
        total = sum(1 for f in library.rglob("*") if f.is_file() and f.suffix.lower() in AUDIO_EXTS)
        print(f"[dry-run] {total} audio files in {library}")
        return

    # Lockfile
    try:
        lock_fd = open(LOCKFILE, "w")
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        lock_fd.write(str(os.getpid()))
        lock_fd.flush()
    except (IOError, OSError):
        print("Already running", file=sys.stderr)
        return

    log(f"Starting r128gain scan on {library}")

    artist_dirs = sorted(d for d in library.iterdir() if d.is_dir())
    total_tagged = 0
    total_skipped = 0
    total_failed = 0
    failed_dirs = []

    for i, artist_dir in enumerate(artist_dirs):
        if not has_audio(artist_dir):
            continue

        try:
            result = subprocess.run(
                ["r128gain", "-r", "-a", "-s", str(artist_dir)],
                capture_output=True, text=True, timeout=600,
            )
            tagged = result.stdout.count("Tagging file") + result.stderr.count("Tagging file")
            skipped = result.stdout.count("SKIPPED") + result.stderr.count("SKIPPED")
            output = result.stdout + result.stderr

            with open(LOG, "a") as f:
                f.write(output)

            if result.returncode != 0:
                total_failed += 1
                failed_dirs.append(str(artist_dir))
                log(f"FAIL [{i+1}/{len(artist_dirs)}] {artist_dir.name} (rc={result.returncode})")
            else:
                total_tagged += tagged
                total_skipped += skipped
                if tagged > 0:
                    log(f"OK [{i+1}/{len(artist_dirs)}] {artist_dir.name}: {tagged} tagged, {skipped} skipped")
        except subprocess.TimeoutExpired:
            total_failed += 1
            failed_dirs.append(str(artist_dir))
            log(f"TIMEOUT [{i+1}/{len(artist_dirs)}] {artist_dir.name}")
        except Exception as e:
            total_failed += 1
            log(f"ERROR [{i+1}/{len(artist_dirs)}] {artist_dir.name}: {e}")

    log(f"Done: {total_tagged} tagged, {total_skipped} skipped, {total_failed} failed")
    if failed_dirs:
        log(f"Failed dirs: {', '.join(failed_dirs)}")

    # Cleanup
    lock_fd.close()
    LOCKFILE.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
