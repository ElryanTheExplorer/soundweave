# SoundWeave Android v0.3 — Feature Spec

Requested 2026-12-25. Four features for the next build session.

---

## 1. Songs Tab Sorting (top played, all-time stats)

**Current state:** `SongsScreen` renders `allPlayable()` which is `ORDER BY title` — alphabetical only, no sort options. `TrackFeatures` already has `playCount` and `lastPlayedAt` per track. `TrackDao` has no feature-joined queries.

**What to build:**
- Sort-mode chip row or dropdown at top of `SongsScreen`: Title (A-Z), Most Played, Recently Played, Energy, Valence
- Each sort needs a new `TrackDao` query that LEFT JOINs `track_features` on `tracks.uri = track_features.trackUri`:
  - `allByPlayCount()` — `ORDER BY COALESCE(tf.playCount, 0) DESC, t.title`
  - `allByLastPlayed()` — `ORDER BY tf.lastPlayedAt DESC NULLS LAST, t.title`
  - `allByEnergy()` — `ORDER BY tf.energy DESC NULLS LAST`
  - `allByValence()` — `ORDER BY tf.valence DESC NULLS LAST`
- `PlayerViewModel` exposes a `songSortMode` StateFlow; `SongsScreen` switches which Flow it collects
- Show play count / relevant stat as secondary text in `TrackRow` when sorted by that field

**Data coverage:** 8,940 of ~9,594 tracks have features seeded. Tracks without features sort to bottom via `NULLS LAST`.

---

## 2. Fix Engine Not Engaging + Reduce Latency

**Current state:** `playTrack()` in `PlayerViewModel` calls `c.setMediaItems(items, ...)` → `c.prepare()` → `c.play()`. When `queue` is the full songs list (~9,594 items), it builds 9,594 `MediaItem` objects synchronously and passes them all to ExoPlayer. This causes two problems:

1. **Engine never engages:** `topUpQueue()` only fires when `remaining < 5`, but with 9,594 tracks already loaded, remaining is always thousands. ExoPlayer plays them in list order and FlowEngine never picks a single track. **This is why the engine appears broken** — it's initialized and ready but never gets called.
2. **Latency:** Building 9,594 MediaItems blocks the main thread for ~1-2 seconds.

**Not a taste profile issue.** The preference model has seeded data (8,940 tracks with features, play counts from streaming history). The engine works — it just never gets called.

**What to build:**
- **Single-track start:** When user taps a track, set *only that track* as the playlist. `onMediaItemTransition` fires → `topUpQueue()` fires → FlowEngine picks the next 5 tracks. From there, the engine runs the session.
- Move `MediaItem` construction off the main thread (`withContext(Dispatchers.Default)`)
- Optional "Shuffle from here" mode: set the tapped track, then immediately call `topUpQueue()` to pre-fill 5 ahead so there's no gap after track 1.

**Expected improvement:** Near-instant playback + FlowEngine actually driving the session.

---

## 3. Easier Queue Management (swipe-to-queue, additive)

**Current state:** No manual queue control. Tapping a track replaces the entire queue (`setMediaItems`). The auto-queue via `FlowEngine.getQueue()` appends to ExoPlayer's playlist on track transitions. No swipe gestures anywhere.

**User requirement:** Swipe-to-queue like Spotify but *without* Spotify's bug where queuing a song sometimes starts it immediately and wipes the existing queue.

**What to build:**
- **Swipe-right on any TrackRow** → `addToQueue(track)` which calls `player.addMediaItem(index)` at `currentIndex + 1` (play next) or at `mediaItemCount` (add to end). Use a snackbar to let user choose "Play Next" vs "Add to End".
- **Long-press menu** as fallback: "Play Next", "Add to Queue", "Play" (replaces queue)
- **Queue screen** (accessible from NowPlayingScreen): show current ExoPlayer playlist with drag-to-reorder (`LazyColumn` + `DragAndDrop`) and swipe-to-remove
- **Key invariant:** `addMediaItem` never calls `prepare()` or `play()` — it's purely additive. Only explicit play actions (`playTrack`) start new playback.
- **Auto-queue interaction:** When user manually queues tracks, disable auto-queue until the manual items have played, then re-enable. Track this with a `manualQueueCount` in `PlaybackService`.

**Compose implementation notes:**
- `SwipeToDismiss` or `AnchoredDraggable` on `TrackRow` for the swipe gesture
- `Modifier.pointerInput` for the drag-to-reorder in queue view
- Haptic feedback on queue add (`HapticFeedbackType.LongPress`)

---

## 4. More Feature Controls (beyond energy arc)

**Current state:** Only one control: the Energy Arc slider (-0.3 to 0.3), which sets `sessionEnergyTarget` and feeds into `energyScore()` in the transition scorer. The engine scores on 10 preference features + 4 transition features but only energy is user-controllable.

**Available features in `TrackFeatures` / `PreferenceModel`:**

| Feature | Range | What it means | Control type |
|---|---|---|---|
| energy | 0-1 | Intensity/power | Slider (exists) |
| valence | 0-1 | Musical positivity/happiness | Slider |
| danceability | 0-1 | How danceable | Slider |
| acousticness | 0-1 | Acoustic vs electronic | Slider |
| instrumentalness | 0-1 | Vocal vs instrumental | Slider |
| tempo | 60-200+ | BPM | Range slider |
| speechiness | 0-1 | Spoken word content | Toggle (filter out high) |
| liveness | 0-1 | Live recording likelihood | Toggle (filter out high) |
| popularity | 0-100 | Spotify popularity score | Slider (deep cuts ↔ hits) |
| loudness | -60 to 0 dB | Perceived loudness | Probably skip (r128gain normalizes) |

**What to build:**
- **Session controls panel** on NowPlayingScreen, expandable section below the energy arc:
  - **Mood:** Valence slider (Melancholy ↔ Upbeat)
  - **Vibe:** Danceability slider (Chill ↔ Dance)
  - **Sound:** Acousticness slider (Electronic ↔ Acoustic)
  - **Vocals:** Instrumentalness slider (Vocal ↔ Instrumental)
  - **Tempo:** BPM range selector (Slow / Mid / Fast / Any)
  - **Discovery:** Popularity slider (Deep Cuts ↔ Hits)
- Each control sets a target that the transition scorer uses (same pattern as `energyScore` — penalize deviation from target)
- Extend `TransitionScorer.transitionScore()` to include the new target dimensions with configurable weights
- Extend `FlowEngine` to hold `sessionValenceTarget`, `sessionDanceabilityTarget`, etc.
- **"Mood preset" chips** as quick combos: "Focus" (high instrumentalness, mid energy, low speechiness), "Workout" (high energy, high danceability, fast tempo), "Wind Down" (low energy, high acousticness, positive valence), "Discover" (low popularity, high exploration sigma)
- Controls should feel optional — collapsed by default, the engine works fine without them

**Architecture note:** The current `transitionScore()` only uses key/bpm/energy/valence with fixed weights. Adding more dimensions means either expanding the weights map or switching to a user-weight-adjusted scoring function. Recommend the weights map approach — it's already there, just add entries.

---

## 5. Tappable Artist/Album + Discography View

**Current state:** `NowPlayingScreen` shows artist and album as plain `Text` composables — not clickable. `TrackRow` shows title and artist but neither is tappable. `ArtistDetailScreen` shows album names as plain text section headers above a flat track list — no album art, albums aren't clickable cards, can't navigate to an album view.

**What to build:**
- **NowPlayingScreen:** Make artist name and album title clickable. Tapping artist → `ArtistDetailScreen`. Tapping album → `AlbumDetailScreen`.
- **TrackRow:** Artist subtitle becomes tappable. Add album subtitle line (currently not shown) also tappable.
- **Navigation:** `onArtistClick: (String) -> Unit` and `onAlbumClick: (String) -> Unit` callbacks threaded through from `MainActivity`'s NavHost.
- **Redesign ArtistDetailScreen as discography view:**
  - Header: artist profile pic (once #11 is built), name, track count
  - Body: album cards in a grid or vertical list — each card shows album art thumbnail, album name, year, track count. Tapping a card opens `AlbumDetailScreen`.
  - "All tracks" section below or as a tab, for singles/loosies not tied to an album
  - "Play all" and "Shuffle" buttons in header
- **New: AlbumDetailScreen** — album art (large), artist name (tappable back to artist), track list ordered by disc/track number (query exists: `tracksByAlbum()`), total duration, play-all button.
- Visual hint that text is tappable: `MaterialTheme.colorScheme.primary` color so it doesn't look like dead text.

---

## 6. Albums Tab

**Current state:** Nav bar has Artists / Songs / Playlists / Search. No dedicated Albums view. Albums are only reachable by drilling into an artist. `TrackDao` already has `tracksByAlbum()` but no `allAlbums()` query.

**What to build:**
- **New nav tab:** Albums, between Artists and Songs (or after Artists — 5 tabs total)
- **AlbumsScreen:** Grid or list of distinct albums with art thumbnails. Query: `SELECT DISTINCT album, artists, MIN(uri) as sampleUri FROM tracks WHERE localPath IS NOT NULL AND album IS NOT NULL AND album != '' GROUP BY album ORDER BY album`
- **AlbumDetailScreen:** Already needed for #5 (tappable album). Album art, track list ordered by disc/track, total duration, artist(s), play-all button.
- **Sort options:** A-Z, Recently Added, Most Played (via JOIN on track_features aggregate play counts)
- Uses the same `AlbumDetailScreen` from feature #5

---

## 7. Alphabetic Fast Scroll

**Current state:** No fast-scroll sidebar on any list. With ~9,594 tracks and hundreds of artists/albums, scrolling to a letter is tedious.

**What to build:**
- **A-Z sidebar** on Songs, Artists, and Albums screens — vertical strip of letter indicators on the right edge
- Tapping or dragging a letter jumps the `LazyColumn` to the first item starting with that letter via `LazyListState.scrollToItem()`
- Build a letter-to-index map when the list loads (or derive from the sorted Flow)
- Highlight the current letter as the user scrolls naturally
- Only show letters that have items (skip X, Z if no artists start with them)
- Standard Android music player UX — similar to Samsung Music / Poweramp sidebar

---

## 8. Dedupe Tracks

**Current state:** MediaStore scanner indexes every audio file on the S10+. Duplicates arise from: same song in multiple playlists' downloaded folders, re-downloads, different quality versions, album vs singles copies. No dedup logic exists in `MediaScanner` or `TrackDao`.

**What to build:**
- **Detection:** After scan, group tracks by normalized `(title, artist)` pair. Within each group, pick the best copy by: highest bitrate → longest duration → most recent file. Mark others as duplicates.
- **Storage:** Add `isDuplicate: Boolean = false` and `canonicalUri: String? = null` to `Track` entity. Duplicates point to their canonical copy. Room migration needed.
- **Filtering:** `allPlayable()` and sort queries add `AND isDuplicate = 0`. Duplicates still exist in DB for playlist resolution but don't show in browsing.
- **UI:** Settings screen toggle "Show duplicates" for debugging. Count shown: "9,594 tracks (312 duplicates hidden)" or similar.
- **Playlist dedup:** When a playlist references a duplicate URI, resolve to the canonical URI at display time.

---

## 10. Fix Case-Sensitive Sorting

**Current state:** All `ORDER BY title`, `ORDER BY artistName`, `ORDER BY album` queries use SQLite's default binary collation, which sorts uppercase before lowercase. Artists like "brakence", "flipturn", "2hollis" sort AFTER "Z" in a separate group at the bottom. Looks broken.

**What to fix:**
- Add `COLLATE NOCASE` to every ORDER BY clause in `TrackDao` and `PlaylistDao`: `ORDER BY title COLLATE NOCASE`, `ORDER BY artistName COLLATE NOCASE`, etc.
- Alternatively, define a custom `UNICODE` collation on the Room database for locale-aware sorting (handles accented characters too)
- Numbers-first handling: tracks/artists starting with digits ("2hollis", "100 gecs") should sort before "A", which NOCASE already does correctly
- **This is a one-line fix per query** — just append `COLLATE NOCASE` to each ORDER BY

---

## 11. Artist Profiles (pics + socials)

**Current state:** `ArtistDetailScreen` shows artist name, track count, and album/track lists. No profile image, no bio, no social links. The `artist_tracks` table is just `(artistName, trackUri)` — no artist entity with metadata.

**What to build:**
- **New `Artist` entity:** `artistName` (PK), `imageUrl`, `spotifyUrl`, `instagramUrl`, `twitterUrl`, `websiteUrl`, `bio`, `lastUpdated`
- **Data source options:**
  - **MusicBrainz** (free, no key): artist lookup by name → get MBID → relationships endpoint has URLs for socials, official site, Wikipedia
  - **Spotify Web API** (needs token, already have client 228TQF): artist search → images, genres, followers, external_urls
  - **Discogs** (free tier): artist profile, images, URLs
  - Recommend MusicBrainz as primary (free, no rate-limit auth), Spotify images as supplement
- **Profile pic display:** Round avatar on `ArtistDetailScreen` header, smaller circle in `ArtistsScreen` list rows
- **Social links row:** Icon buttons (Spotify, Instagram, Twitter/X, website) on artist detail, only shown if URL exists
- **Fetching strategy:** Batch-fetch during nightly `soundweave-analyze.timer`, not on-demand. Store locally. ~3,728 distinct artists × ~1KB metadata = ~4MB. Images cached via Coil (dependency already included but unwired).
- **Phase 2:** Artist bio from Wikipedia/MusicBrainz, genre tags, related artists

---

## 12. Fix Search (searches title only, not artist/album)

**Current state:** `TrackDao.search()` query is `WHERE title LIKE '%' || :q || '%'` — only matches track titles. Searching for an artist name (e.g. "tsubi club") or album name returns zero results. The placeholder text says "Search songs, artists, albums..." but it doesn't actually search artists or albums.

**What to fix:**
- Expand the WHERE clause: `WHERE t.title LIKE '%' || :q || '%' OR t.artists LIKE '%' || :q || '%' OR t.album LIKE '%' || :q || '%'`
- Increase LIMIT from 50 to 100 (or remove it, with LazyColumn it's fine)
- **Search results grouping:** Show results in sections — Artists (distinct matches), Albums (distinct matches), Tracks. Tapping an artist goes to ArtistDetailScreen, tapping an album goes to AlbumDetailScreen.
- Optional: search `artist_tracks.artistName` via JOIN for better artist matching (handles split collaborators)

**Quick fix version (one line):** Just change the WHERE in `TrackDao.search()` to include artists and album columns. Everything else is a nice-to-have.

**Better search (phase 2):**
- **FTS (Full-Text Search):** Room supports FTS4 virtual tables. Create an `fts_tracks` table indexing title, artists, album. Prefix matching ("tsub*" → "tsubi club"), much faster than LIKE on 9,594 rows.
- **Fuzzy matching:** FTS handles prefix but not typos. For true fuzzy ("tsubj" → "tsubi"), post-filter FTS results with Levenshtein distance or use trigram tokenizer. Alternatively, build a simple client-side similarity scorer: normalize query + all indexed strings, rank by longest common subsequence. At 9,594 tracks this runs in <50ms in-memory.
- **Ranked results:** Weight title matches > artist matches > album matches. Show best section first.

**Lyric search (phase 3):**
- Embed lyrics into the DB — source from local .lrc sidecar files, embedded ID3 lyrics tags, or a lyrics API (Genius, LRCLIB which is free/open)
- LRCLIB.net is free, no API key, matches by artist+title+duration — good fit for local-first
- Add `lyrics: String?` column to `Track` or a separate `track_lyrics` table
- Include lyrics in FTS index so "searching for a line you remember" works
- **Storage cost:** ~9,594 tracks × ~2KB avg lyrics = ~19MB. Fine for Room.
- **Rate limiting:** Batch-fetch lyrics during nightly `soundweave-analyze.timer`, not on-demand, to avoid hammering the API
- On-device only, no intensive compute — it's just text search

---

## 11. Time-of-Day Aware Vibes

**Current state:** `TimeCategory.kt` already maps hours to 6 categories (early_morning, morning, afternoon, evening, late_night, night). Sessions store the hour and time_category in their context JSON. The streaming history has timestamps spanning 2016-2026 (156,869 entries). But none of this feeds back into scoring — it's recorded but unused.

**What to build:**

**Phase 1 — Time-conditioned preference profiles:**
- Analyze streaming history to build per-time-category feature averages: "What energy/valence/danceability does this user gravitate to at 11 PM vs 9 AM?"
- Store as `time_profiles` in ModelState: `{ "late_night": { "energy": 0.35, "valence": 0.42, ... }, "morning": { "energy": 0.65, ... } }`
- Seed from Python streaming_history JOIN with track features (one-time export script like the feature seeder)

**Phase 2 — Time-aware scoring:**
- `FlowEngine.pickNext()` checks current `timeCategory(hour)` and applies a time-preference bonus
- Tracks whose features are close to the user's historical pattern for this time of day get a boost (e.g., 0.1-0.2 bonus)
- This naturally winds down energy at night and ramps it in the morning without the user touching any slider

**Phase 3 — Automatic session defaults:**
- When a new session starts, auto-set the energy arc slider and mood controls to match the time profile
- User can still override — the auto-set is just the starting position
- Show "Evening mode" / "Late night mode" label on NowPlayingScreen so user knows it's adapting

**Data source:** The 156,869 streaming history entries have timestamps + matched track URIs. ~115,245 have URIs. Cross-reference with track_features to compute per-time-category averages. This can be done as a one-time Python export (like the feature seeder) or computed on-device from PlaybackEvent data as it accumulates.

**User's schedule context:** Peak activity 9 PM–midnight, sleep 2-3 AM. The "late_night" (21-23) and "night" (0-4) categories align well with wind-down.

---

## 14. In-App Notes / Feedback

**Current state:** No way to jot down thoughts while using the app. User has to context-switch to a notes app or message themselves.

**What to build:**
- **Quick note button** (floating or in overflow menu on any screen): opens a text field, saves a timestamped note to a local `notes` Room table
- **Notes include context:** auto-attach current track URI, artist, album, screen name, timestamp
- **Use cases:** "this song doesn't belong here", "album art is wrong", "this transition was perfect", "need to download the rest of this album"
- **Notes screen** in settings/engine tab: browse/delete notes
- **Export:** `adb pull` the notes or sync to Pensieve via a simple JSON dump during nightly timer
- Could also do long-press on a track → "Add note" for track-specific annotations

---

## Implementation Order (recommended)

1. **Engine fix + latency** (#2) — single-track play so FlowEngine actually drives sessions. Smallest change, biggest UX win.
2. **Fix case-sensitive sort** (#10) — append `COLLATE NOCASE` to ORDER BY clauses. One-line-per-query fix.
3. **Fix search** (#12) — search artists/album, not just title. Currently broken.
4. **Albums tab** (#6) — missing core nav; includes AlbumDetailScreen
5. **Tappable artist/album** (#5) — wire up nav from NowPlaying and TrackRows to artist/album detail
6. **Alphabetic fast scroll** (#7) — essential for 9,594 tracks and hundreds of artists/albums
7. **Dedupe** (#8) — clean data before adding sort/browse on top of it
8. **Songs sorting** (#1) — DAO + UI, no engine changes
9. **Queue management** (#3) — needs the single-track play from step 1, moderate UI work
10. **Feature controls** (#4) — touches engine + scorer + UI; benefits from queue being solid
11. **Artist profiles** (#11) — MusicBrainz/Spotify metadata fetch, pics, social links
12. **Time-of-day vibes** (#13) — largest scope, needs streaming history analysis + engine integration

## Files to touch

| File | Changes |
|---|---|
| `PlayerViewModel.kt` | `playTrack()` single-track fix, sort mode state, queue methods |
| `TrackDao.kt` | Sort queries (JOIN track_features), dedupe filter |
| `Track.kt` | `isDuplicate`, `canonicalUri` fields |
| `MediaScanner.kt` | Dedup detection after scan |
| `SongsScreen.kt` | Sort mode UI, secondary stats text, swipe gesture |
| `PlaybackService.kt` | `addToQueue()`, manual queue tracking, expanded session targets |
| `FlowEngine.kt` | Session target fields, time-category bonus scoring |
| `TransitionScorer.kt` | New target-aware score functions (valence, danceability, etc.) |
| `PreferenceModel.kt` | Time-conditioned profile storage and lookup |
| `NowPlayingScreen.kt` | Feature controls panel, mood presets, time-mode label, queue nav |
| `SoundWeaveDatabase.kt` | Room migration for dedupe fields |
| `MainActivity.kt` | Nav routes for album detail, artist/album click callbacks |
| New: `AlbumDetailScreen.kt` | Album art, track list, play-all |
| New: `QueueScreen.kt` | Drag-reorder queue view |
| New: `TimeProfileSeeder.py` | One-time streaming history → per-time-category feature averages |
