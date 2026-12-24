#!/usr/bin/env bash
# Write EBU R128 / ReplayGain tags to the entire music library.
# Tags only — no re-encoding. Players use these to level-match.
#
# Uses r128gain with recursive album-aware scanning.
# Usage: normalize-library.sh [--dry-run] [directory]

set -euo pipefail

LIBRARY="/mnt/secondary/music-pull/library"
LOG="/mnt/secondary/music-pull/normalize.log"
LOCKFILE="/tmp/soundweave-normalize.lock"
DRY_RUN=false

for arg in "$@"; do
    case "$arg" in
        --dry-run) DRY_RUN=true ;;
        *) LIBRARY="$arg" ;;
    esac
done

if [[ -f "$LOCKFILE" ]]; then
    pid=$(cat "$LOCKFILE")
    if kill -0 "$pid" 2>/dev/null; then
        echo "Already running (pid $pid)" >&2
        exit 0
    fi
    rm -f "$LOCKFILE"
fi
echo $$ > "$LOCKFILE"
trap 'rm -f "$LOCKFILE"' EXIT

if $DRY_RUN; then
    total=$(find "$LIBRARY" -type f \( -iname '*.flac' -o -iname '*.mp3' -o -iname '*.ogg' -o -iname '*.opus' -o -iname '*.m4a' \) | wc -l)
    echo "[dry-run] $total audio files in $LIBRARY"
    exit 0
fi

echo "$(date -Iseconds) Starting r128gain on $LIBRARY" >> "$LOG"

# Single recursive pass: -r walks all subdirs, -a groups by directory for
# album gain, -s skips files that already have valid tags.
r128gain -r -a -s "$LIBRARY" >> "$LOG" 2>&1
rc=$?

echo "$(date -Iseconds) r128gain exited with code $rc" >> "$LOG"
exit $rc
