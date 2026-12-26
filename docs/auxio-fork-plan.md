# SoundWeave: Auxio Fork Plan

**Decision (2026-12-25):** Scrap the from-scratch Android player. Fork Auxio and add SoundWeave's engine on top. The custom player is missing too many basics that Auxio already ships.

## Why

The from-scratch player was missing: album browsing, artist images, fast scroll, working search, proper navigation between albums/artists/tracks, album art, ReplayGain, gapless playback, Android Auto, widgets, SD card support, headset autoplay. Auxio has all of this out of the box. Rebuilding it was a waste.

## Auxio Overview

- **Repo:** github.com/OxygenCobalt/Auxio
- **License:** GPL-3.0 (SoundWeave is personal/private, GPL is fine; if ever published, must be GPL-3+)
- **Default branch:** `dev` (development), `master` (stable)
- **Latest release:** v4.1.5
- **Stack:** Kotlin, XML Views (NOT Compose), Media3 ExoPlayer, Room, native taglib for metadata
- **Min SDK:** API 24 (our S10+ is API 31, fine)
- **Build requirements:** cmake, ninja-build, NDK 28.2.13676358, JDK 21, `--recurse-submodules` clone

## What Auxio Already Has (things we were trying to build)

- Album tab with grid/list views and art
- Artist detail with discography
- Alphabetic fast scroller on all lists
- Search across songs, artists, albums, genres (grouped results)
- Album detail with art, track list, duration
- ReplayGain support (we have r128gain tags already)
- Gapless playback
- Proper sort (case-insensitive, sort tags)
- Multiple artist handling
- Disc number ordering
- Folder browsing
- Playback state persistence
- Headset autoplay
- Widgets
- No network access (local-first, matches our philosophy)

## What We Add (SoundWeave engine layer)

These are the files to port from the current app into the Auxio fork:

### Engine (copy as-is into new package)
- `data/engine/FlowEngine.kt` — smart queue picker with Thompson sampling
- `data/engine/PreferenceModel.kt` — Bayesian preference learning (10 audio features)
- `data/engine/TransitionScorer.kt` — Camelot key, BPM, energy, valence transition scoring
- `data/engine/TimeCategory.kt` — time-of-day categorization

### Database additions (Room migrations on top of Auxio's schema)
- `TrackFeatures` entity — energy, valence, danceability, etc. from Spotify/Essentia analysis
- `PlaybackEvent` entity — skip/play-through/like/replay logging
- `ModelState` entity — preference model weights persistence
- `Session` entity — listening session tracking with time context
- `EngineDao` — data access for all engine tables

### Integration points
- **Playback service:** Hook into Auxio's playback callbacks to:
  - Record events (skip_early, skip_late, full_play, like, replay)
  - Call `FlowEngine.pickNext()` for auto-queue instead of Auxio's shuffle/sequential
  - Feed energy target from UI slider
- **Queue system:** Add FlowEngine as an alternative queue source alongside Auxio's existing shuffle/repeat modes
  - **Album-aware:** When user plays an album (Play All or taps a track within album view), queue the full album in order and let it finish. FlowEngine only picks up AFTER the last album track plays. Same for playlists. Engine auto-queue activates only when the intentional queue is exhausted.
  - Track the queue source: `manual_album`, `manual_playlist`, `manual_single`, `engine`. Engine only tops up when source is `manual_single` or `engine`.
- **Now Playing:** Add energy arc slider, "why this track" explanation, session controls
- **Settings:** Engine toggle (Auxio mode vs SoundWeave smart queue), energy/mood sliders
- **Feature seeding:** Same FeatureImporter from current app, adapted to Auxio's track model

### New features (on top of Auxio, not in current app either)
- Time-of-day aware vibes (spec #9/11)
- In-app notes (spec #14)
- Lyric search (spec phase 3)
- More session controls (valence, danceability, etc.)

## Fork Steps

1. `git clone --recurse-submodules https://github.com/OxygenCobalt/Auxio.git soundweave-android`
2. Change package name from `org.oxygencobalt.auxio` to `com.soundweave.player`
3. Change app name, icon, theming to SoundWeave branding
4. Install cmake, ninja-build if not present; verify NDK 28.2.13676358
5. Verify it builds and runs on S10+ as-is
6. Add engine package, Room migration for engine tables
7. Hook into playback service for event recording + auto-queue
8. Add engine UI controls to Now Playing
9. Run FeatureImporter to seed track features
10. Test smart queue actually driving playback

## What Gets Deleted from Current Repo

The `android/` directory in `Projects/soundweave/` gets replaced entirely by the fork. The engine Kotlin files are the only things worth keeping — everything else (UI, scanner, database, playback service) is superseded by Auxio's implementation.

## Preserving Data

- Phone-side Room DB has 154 playlists and 27,296 playlist links — need to migrate or re-inject
- TrackFeatures data (8,940 tracks with Spotify features) needs to be re-seeded into Auxio's schema
- PlaybackEvent history from current sessions needs export before wipe
- Preference model state (ModelState) needs export and re-import

## GPL-3 Compliance

- Keep Auxio's LICENSE and copyright notices
- Credit OxygenCobalt in about screen
- If ever published, source must be available under GPL-3+
- Our additions (FlowEngine etc.) become GPL-3+ licensed in this repo
