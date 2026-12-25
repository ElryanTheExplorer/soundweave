# SoundWeave Android: Smart Queue Port

## Intent

Port the FlowEngine v3 (Thompson sampling recommendation, transition scoring, event-driven learning) from the Python server to the Android player on the S10+. The user currently picks tracks manually — the app has no auto-queue, no learning, and no energy control. The web UI exposes queue preview, energy arc, why-this-track explanation, skip/like events, and learned weight visualization. All of that should work offline on the phone.

## Why

The user built the entire preference model and transition engine for a reason — to stop manually DJing their own library. The Android player is their daily driver (wired headphones on the S10+), and right now it's a dumb file browser. The Python server runs on Pensieve, not the phone.

## Goals

1. Auto-queue: when a track finishes, pick the next one using Thompson sampling + transition scoring
2. Event recording: skip-early, skip-late, full-play, like, replay — classified by playback position thresholds
3. Energy arc: slider to bias the queue toward building energy or calming down
4. Queue preview: show the next N tracks and why they were chosen
5. Why-this-track: tap to see scoring breakdown (preference, transition, fatigue)
6. Learned weights: viewable in settings or a panel — which features matter most
7. Persist model state across app restarts
8. Seed Spotify audio features from the Python DB for matched tracks

## Non-goals

- Streaming/Spotify playback (local files only)
- Essentia feature extraction on-device (future, when audio analysis is feasible on mobile)
- Multi-user support (single user on the S10+)
- Server sync (the phone is standalone; model state lives on-device)

## Anti-goals

- Building a Spotify clone UI. Keep the current dark, minimal aesthetic.
- Over-engineering the preference model. The Python version is ~200 lines; the Kotlin port should be similar.

## Constraints

- **Room schema v3 migration must not be destructive.** `fallbackToDestructiveMigration()` wipes playlists. Write a real `Migration(2,3)` that adds the new tables.
- **No numpy on Android.** Replace with `kotlin.math` and `DoubleArray`. The model uses dot products, sigmoid, and normal sampling — all trivial without numpy.
- **Feature coverage is partial.** 8,940/11,600 Python tracks have Spotify features. ~77% of local tracks will have seeded features; featureless tracks need a fallback scorer (play count + recency from streaming history).
- **API 31 (S10+).** No Android 13+ APIs.

## Approaches considered

### A. Full Kotlin port of FlowEngine (chosen)

Port `engine.py`, `preference.py`, and `transitions.py` to Kotlin. Store model state and audio features in Room. Run scoring on-device.

**Tradeoffs:** More code on-device, but fully offline, no network dependency, instant picks. The Python code is small (~400 lines total across 3 files) so the port is proportional.

### B. Run Python server on Pensieve, Android calls API over Tailscale

The phone queries `GET /api/next` over the tailnet.

**Why not:** Requires Tailscale on the S10+ (not installed yet), Pensieve running the server, and network connectivity. Defeats the purpose of an offline player. Latency on track transitions. Single point of failure.

### C. Export a static queue from Python, play it on Android

Pre-generate a long playlist using FlowEngine, push it as a playlist to the phone.

**Why not:** No learning from actual listening behavior. No energy control. Stale after one session. Defeats the adaptive premise of the engine.

## Design

### New Room entities (schema v3)

```
TrackFeatures(
    trackUri: String (PK, FK → tracks.uri),
    energy: Double?, valence: Double?, danceability: Double?,
    speechiness: Double?, acousticness: Double?, instrumentalness: Double?,
    liveness: Double?, tempo: Double?, loudness: Double?, popularity: Int?,
    camelot: String?, effectiveBpm: Double?
)

PlaybackEvent(
    id: Long (auto PK),
    trackUri: String,
    eventType: String,  // skip_early, skip_late, full_play, like, replay
    positionMs: Long?,
    durationMs: Long?,
    sessionId: Long?,
    timestamp: String
)

ModelState(
    key: String (PK),  // "primary:preference_model"
    value: String       // JSON blob: weights, sigma, means, stds
)

Session(
    id: Long (auto PK),
    startedAt: String,
    context: String?,   // JSON: hour, day, time_category
    trackCount: Int = 0,
    energyTarget: Double = 0.0
)
```

### Migration(2, 3)

```kotlin
val MIGRATION_2_3 = object : Migration(2, 3) {
    override fun migrate(db: SupportSQLiteDatabase) {
        db.execSQL("CREATE TABLE IF NOT EXISTS track_features (...)")
        db.execSQL("CREATE TABLE IF NOT EXISTS playback_events (...)")
        db.execSQL("CREATE TABLE IF NOT EXISTS model_state (...)")
        db.execSQL("CREATE TABLE IF NOT EXISTS sessions (...)")
    }
}
```

Replace `fallbackToDestructiveMigration()` with `.addMigrations(MIGRATION_2_3)`.

### Feature seeding

Script (run once from Pensieve): export features from Python DB as JSON keyed by normalized title+artist. Push to `/sdcard/Music/.soundweave/features.json`. The app imports on first launch if `track_features` is empty, matching against scanned tracks by title+artist (using Unicode-aware `casefold()` normalization — fix the broken ASCII-only `normalize()` from the playlist matcher).

Also seed `model_state` from the Python DB's `model_state` table so the user's learned preferences carry over.

### FlowEngine port (Kotlin)

```
data/engine/
├── FlowEngine.kt        // pick_next(), get_queue(), record_event()
├── PreferenceModel.kt    // Thompson sampling, Bayesian update, score/sample
├── TransitionScorer.kt   // key_score, bpm_score, energy_score, valence_score
└── TimeCategory.kt       // time-of-day classification
```

Key differences from Python:
- `DoubleArray` instead of numpy arrays
- `kotlin.random.Random.nextGaussian()` for Thompson sampling
- Room DAOs instead of raw sqlite3
- Coroutines instead of sync DB calls

### Event classification (from Media3 Player.Listener)

| Signal | Condition | Python equivalent |
|--------|-----------|-------------------|
| `skip_early` | Track advances before 30% played | `skip_early` (-1.0) |
| `skip_late` | Track advances between 30-90% | `skip_late` (-0.3) |
| `full_play` | Track reaches ≥90% or ends naturally | `full_play` (+0.2) |
| `like` | User taps heart/like button | `like` (+1.0) |
| `replay` | User taps replay or plays same track twice in session | `replay` (+1.5) |

### UI changes

**Now Playing screen** (new, replaces the TODO in MiniPlayer onClick):
- Full-screen track display with album art (from MediaStore)
- Skip / Like / Replay buttons (events feed the model)
- Energy Arc slider (calm ↔ build)
- Queue preview below (next 5 tracks with brief "why")
- Tap a queued track → "Why This Track" breakdown

**MiniPlayer** (existing, minor changes):
- Add heart/like icon
- Show queue position indicator

**Settings/Debug screen** (new):
- Learned weights visualization (bar chart of feature weights + uncertainty)
- Interaction count
- Exploration level indicator
- Reset model button

### Auto-queue integration

In `PlayerViewModel`:
- When `onMediaItemTransition` fires, classify the previous track's event and call `engine.record_event()`
- Call `engine.pick_next(currentTrack)` to get the next track
- Pre-populate Media3's queue with `engine.get_queue(n=5)`
- On energy slider change, call `engine.set_energy_slope()`

### Fallback for featureless tracks

Tracks without Spotify features (~23%) get scored by:
- Play count from `streaming_history` (seeded from Python DB)
- Recency (last played timestamp)
- Artist affinity (count of plays for same artist)
- Random exploration bonus

This runs as a parallel scorer; `pick_next()` uses whichever scorer has data for a given track.

## What's left to the builder

- Exact Compose layout for the Now Playing screen
- Animation/transition for queue preview
- Whether the energy slider is continuous or has named presets (calm/neutral/build)
- Icon/visual treatment for the "Why This Track" panel
- Whether to show the event log on mobile (probably not — it's a debug feature)

## Task estimate

Medium project. ~6-8 files of new Kotlin, 2-3 modified. One feature-seed script. One schema migration. The core algorithm is a direct port of ~400 lines of Python.
