#!/bin/bash
cd "$(dirname "$0")"

if [ ! -f soundweave.db ]; then
    echo "No database found. Running ingest..."
    python3 ingest.py
fi

echo "Starting SoundWeave on http://localhost:8400"
python3 -m uvicorn soundweave.server:app --host 0.0.0.0 --port 8400 --reload
