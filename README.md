# SoundWeave

A local-first, open-source music recommendation engine that learns from how you actually listen.

Skip a track? The model learns. Replay one? It learns harder. Every weight is visible, every decision is auditable. No cloud, no ads, no engagement optimization — just your music, your taste, your data.

## What it does

- **Learns from behavior** — skip, like, replay, and full-play signals update a per-feature preference model in real time
- **DJ-style transitions** — scores next-track candidates using Camelot wheel key compatibility, BPM matching (with half/double normalization), energy slope, and valence continuity
- **Transparent weights** — the UI shows exactly why each track was picked: per-feature contributions, learned weights, and scoring breakdowns
- **Discovery built in** — Thompson sampling explores where the model is uncertain; no forced randomness, no paid placement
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

Export your Spotify library with [Exportify](https://github.com/watsonbox/exportify) (CSV format), and request your [extended streaming history](https://www.spotify.com/account/privacy/) from Spotify:

```bash
# Library
python ingest.py --liked ~/path/to/Liked_Songs.csv
python ingest.py --saved-albums ~/path/to/Saved_Albums.csv
python ingest.py --skip-history ~/path/to/my_spotify_data/Spotify\ Technical\ Log\ Information/ContextPlayerCommandEvent.json

# Full play history (Spotify extended data export)
python ingest.py --streaming-history-dir ~/path/to/my_spotify_data/Spotify\ Extended\ Streaming\ History/

# Enrich with open metadata
python ingest.py --musicbrainz

# Local audio analysis (requires essentia, transformers)
python ingest.py --analyze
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
- **Learning**: Thompson sampling with per-feature Bayesian updates — uncertainty shrinks with observations, floors at 0.3
- **Audio features**: Spotify CSV import, with local extraction via Essentia (~127 descriptors) and MERT-v1-95M embeddings
- **Metadata**: MusicBrainz ISRC lookup for open community tags and artist credits
- **Research**: corpus-backed design — [docs/RESEARCH.md](docs/RESEARCH.md)

## Roadmap

- [x] StreamingHistory ingestion (Spotify extended data export)
- [x] Thompson sampling (replaced ε-greedy)
- [x] Session-aware sequencing
- [x] Time-of-day preference patterns
- [x] Local audio feature extraction pipeline (Essentia + MERT)
- [x] MusicBrainz metadata enrichment
- [x] Artist payment ledger
- [ ] Audio playback with crossfade transitions
- [ ] Physiological signal integration (heart rate, motion from wearables)
- [ ] Mood correlation (sentiment from conversation / wearable context)
- [ ] AcousticBrainz bulk feature import
- [ ] Export/import model state
- [ ] Discogs collection sync
- [ ] Crowdfunded artist payment cooperative

## Why this exists

Every streaming platform runs the same play: optimize for engagement, capture your taste graph, pay artists fractions of a cent, and lock your listening history behind their wall. The algorithm doesn't want you to find music you love — it wants you to keep streaming. Labels pay for playlist placement. Your skip data trains a model you'll never see. If you leave, your cultivated taste stays behind.

This is the siren song. SoundWeave is the wax in your ears.

- **Auditable by default** — every weight, every scoring decision, every exploration choice is visible. No black box.
- **Local-first** — your taste model lives on your machine. No cloud, no data harvesting, no walled garden. Leave and take everything with you.
- **Honest exploration** — Thompson sampling explores because the model is genuinely uncertain, not because someone bought the impression.
- **Transition craft** — DJ-style sequencing that respects the art of track ordering, not click-through rates.
- **Artist ledger** — tracks what you actually owe artists at market rate. A $10.99/month subscription hides thousands in debt across thousands of artists. SoundWeave makes you look at it.

Spotify killed their Audio Features API. Pandora's Music Genome Project was the right idea but locked behind patents. Every major platform optimizes for *their* retention over *your* taste. So we built the thing that should have existed all along: a recommendation engine that serves the listener, shows its work, and tells the truth about what the music costs.

## License

MIT
