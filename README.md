# SoundWeave

A local-first, open-source music recommendation engine that learns from how you actually listen.

Skip a track? The model learns. Replay one? It learns harder. Every weight is visible, every decision is auditable. No cloud, no ads, no engagement optimization — just your music, your taste, your data.

## What it does

- **Learns from behavior** — skip, like, replay, and full-play signals update a per-feature preference model in real time
- **DJ-style transitions** — scores next-track candidates using Camelot wheel key compatibility, BPM matching (with half/double normalization), energy slope, and valence continuity
- **Transparent weights** — the UI shows exactly why each track was picked: per-feature contributions, learned weights, and scoring breakdowns
- **Discovery built in** — 10% exploration picks from your saved-but-unplayed catalog so you don't get stuck in a loop
- **Anti-manipulation by design** — optimizes for your stated intent, never engagement metrics; no autoplay traps, no algorithm-forced virality

## How it works

The Flow Engine combines three signals to pick the next track:

| Signal | Weight | What it measures |
|--------|--------|-----------------|
| Preference | 50% | Dot product of learned feature weights × track audio features (sigmoid scored) |
| Transition | 40% | Key compatibility (35%), BPM delta (30%), energy slope (20%), valence continuity (15%) |
| Discovery | 10% | Bonus for tracks from saved albums you haven't played yet |

The preference model updates online with each interaction:

| Event | Signal weight |
|-------|--------------|
| Skip (< 25% played) | -1.0 |
| Skip (> 25% played) | -0.3 |
| Full play | +0.2 |
| Like | +1.0 |
| Replay | +1.5 |

## Setup

```bash
pip install -r requirements.txt
```

### Ingest your library

Export your Spotify library with [Exportify](https://github.com/watsonbox/exportify) (CSV format):

```bash
python ingest.py --liked ~/path/to/Liked_Songs.csv
python ingest.py --saved-albums ~/path/to/Saved_Albums.csv
python ingest.py --skip-history ~/path/to/my_spotify_data/Spotify\ Technical\ Log\ Information/ContextPlayerCommandEvent.json
```

### Run

```bash
./run.sh
# or directly:
uvicorn soundweave.server:app --host 0.0.0.0 --port 8400
```

Open http://localhost:8400

## Stack

- **Backend**: Python, FastAPI, SQLite
- **Frontend**: vanilla HTML/CSS/JS (single page, no build step)
- **Audio features**: currently from Spotify CSV export; local extraction via Essentia/librosa planned
- **Learning**: online SGD with per-feature weights, 0.05 learning rate

## Roadmap

- [ ] StreamingHistory ingestion (full play history from Spotify data export)
- [ ] Local audio feature extraction (Essentia/librosa) — replace dead Spotify API
- [ ] Audio playback with crossfade transitions
- [ ] Physiological signal integration (heart rate, motion from wearables)
- [ ] Chatbot mood correlation (sentiment from conversation context)
- [ ] Time-of-day preference patterns
- [ ] Export/import model state

## Philosophy

Music recommendation should serve the listener, not the platform. SoundWeave exists because:

1. Spotify killed their Audio Features API (Nov 2024, expanded Feb 2026)
2. Pandora's Music Genome Project was the right idea but proprietary and patented
3. Every major platform optimizes for engagement, not enjoyment
4. Your listening data should be yours, your model should be auditable, and "skip" should actually mean something

## License

MIT
