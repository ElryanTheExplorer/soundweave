# SoundWeave v3 — Source-Agnostic Adapters, Multi-User, UI Refresh

**Date:** 2026-12-23
**Status:** Draft — awaiting user approval before any code is written
**Builder check:** Complete — 4 questions raised, all resolved (see Decisions below)
**Handoff:** Session ended due to VSCode instability. Next agent picks up here.

## Intent

SoundWeave becomes a source-agnostic music recommendation engine. The Flow Engine
(preference + transition + discovery scoring) stays the core. Users bring their own
music source — Spotify, YouTube, local files, whatever — through a clean adapter
interface. Multi-user support lets household members (starting with Kenya) each run
their own taste model on the same instance. The analysis pipeline and integration
methods are published openly; the algo is the product, the source is the user's choice.

### Why now

- User has Spotify Family (Premium for all members) — playback integration is
  unblocked for the household
- Spotifast (Rust/egui Spotify client, MIT) surfaced as UI reference — clean
  sidebar + tracklist + playback bar layout maps well to SoundWeave's panels
- Current v2 is single-user, local-files-only playback, with a 1,400-line
  monolithic index.html — adding features to this will compound debt fast
- Kenya wants to use it, which means multi-user is needed now, not later

### Why this exists (unchanged)

Transparent, local-first recommendation that serves the listener. Anti-manipulation
by design. No black box, no engagement optimization, no walled garden. See README.md.

## Goals

1. **Adapter-based playback** — swap music sources without touching the engine
2. **Multi-user** — independent taste models per person, shared track catalog
3. **Maintainable codebase** — modular Python backend, separated frontend files,
   clear interfaces, no monoliths
4. **UI refresh** — Spotifast-inspired layout with SoundWeave's unique panels
5. **Published methods** — integration docs that let others add adapters

## Non-goals

- Mobile app (web UI on phone is fine for now)
- Cloud deployment (stays local-first on Pensieve)
- Social/ActivityPub features (deferred)
- Replacing Spotify — SoundWeave uses it, doesn't compete with it

## Anti-goals (would make this a failure even if it works)

- Lock-in to any single music source
- Requiring a build step or Node toolchain for the frontend
- Monolithic files that make changes scary
- Breaking the existing v2 database or trained model

## Constraints

- **Spotify TOS**: personal/non-commercial use; must show attribution; Premium
  required for Web Playback SDK
- **Audio features API deprecated** (Nov 2024): new Spotify apps can't get audio
  features via API — but we already have them from CSV export (7,524 tracks), and
  Essentia handles new tracks locally
- **Disk discipline**: large files go on /mnt/secondary, not /home
- **Port**: stays on 8400 (registered)
- **No Docker restarts** without user OK

## Approaches Considered

### Adapter architecture

| Approach | Tradeoff | Verdict |
|----------|----------|---------|
| Python ABC + per-module adapters | Clean, extensible, Pythonic, discoverable | **Chosen** |
| Dict-of-functions | Lighter but no type hints, no enforcement | Too loose |
| Microservices per adapter | Scalable but massive overhead for a local app | Overkill |

### Multi-user model

| Approach | Tradeoff | Verdict |
|----------|----------|---------|
| Per-user SQLite databases | Full isolation, simple, duplicates track catalog | Wasteful |
| Single DB, user_id everywhere | Shared catalog, complex queries, migration pain | Messy |
| Shared tracks, per-user rest | Features stored once, taste models independent | **Chosen** |

### Frontend architecture

| Approach | Tradeoff | Verdict |
|----------|----------|---------|
| Stay monolithic index.html | No change, keeps rotting | No |
| Move to React/Svelte/etc. | Modern but adds build step, Node dep | Against ethos |
| Split into ES modules + CSS files | Clean separation, no build step, native | **Chosen** |

## Decisions (from builder check)

### 1. Recommendation pool per user — DECIDED: own library + shared discovery

Each user's liked tracks are their core pool. The full shared catalog
(all tracks from all users) serves as the discovery pool. Kenya could
discover tracks from your library she hasn't heard yet.

**Implementation:** `pick_next()` queries `user_tracks` for the active
user to build the core pool. Tracks not in `user_tracks` but present in
`tracks` get the discovery bonus. `compute_stats()` normalizes per-user
(based on their own liked tracks). `ingest_csv` writes to both `tracks`
(shared features, skip if URI exists) and `user_tracks` (per-user
ownership, always insert).

### 2. Features for Spotify-synced tracks — DECIDED: CSV export + ISRC matching

Each new user exports their library via Exportify (same CSV flow). Tracks
synced via API without CSV features get matched by ISRC to existing catalog
entries — if the same recording exists with features, those features are
shared (they're the same audio). Unmatched featureless tracks are excluded
from scoring (not distorted with zero-fills) until Essentia analysis or a
later CSV import fills them in. No collaborative filtering system needed.

### 3. Phone + desktop use — DECIDED: both, with Spotify Connect fallback

Spotify Web Playback SDK is desktop browsers only (Widevine DRM). On
mobile browsers, the adapter returns `{"method": "spotify_connect"}` or
`{"method": "open_external", "url": "spotify:track:xxx"}` to delegate
playback to the Spotify app on the phone. Recommendations, queue, and the
"why this track" panel all work on mobile — only the audio stream is
delegated. The `playback_info()` return type gains these two additional
methods.

**Redirect URI:** configurable via `config.py` to support Tailscale
access (e.g. `http://pensieve:8400/callback`). HTTPS via Tailscale certs
if needed.

### 4. Artist payment ledger — DECIDED: household-level (builder's call)

The ledger stays household-level. The subscription is shared, the debt
to artists is shared. Ledger reads all events across all users. No
per-user filter needed.

## Architecture

### Backend module structure

```
soundweave/
  __init__.py
  config.py              # app config, adapter registry, user settings
  db.py                  # schema, migrations, connection management (exists)
  engine.py              # FlowEngine — scoring, queue, session (exists, refactored)
  preference.py          # PreferenceModel — Thompson sampling (exists, unchanged)
  transitions.py         # transition scoring — Camelot, BPM, energy (exists, unchanged)
  ledger.py              # artist payment ledger (exists, unchanged)
  musicbrainz.py         # MusicBrainz enrichment (exists, unchanged)
  analyze.py             # Essentia/MERT feature extraction (exists, unchanged)
  server.py              # FastAPI routes (exists, refactored for multi-user + adapters)
  auth.py                # local user accounts (new)
  adapters/
    __init__.py           # ABC definition, adapter registry, discovery
    local.py              # local file playback (extracted from existing code)
    spotify.py            # Spotify Web API + Playback SDK integration (new)
    youtube.py            # YouTube adapter stub — documented interface (future)
    README.md             # how to write an adapter (published)
  static/
    index.html            # shell only — layout skeleton, no inline CSS/JS
    css/
      tokens.css          # design tokens (colors, fonts, spacing)
      layout.css          # grid, sidebar, panels
      components.css      # buttons, chips, cards, bars
      player.css          # playback bar styles
    js/
      app.js              # init, routing, state management
      api.js              # fetch wrapper, error handling
      player.js           # playback abstraction (audio element + Spotify SDK)
      search.js           # search overlay
      ui.js               # render functions (track display, queue, weights)
      adapters.js          # frontend adapter negotiation (which playback method)
```

### Adapter interface (Python)

```python
from abc import ABC, abstractmethod
from typing import Optional

class MusicAdapter(ABC):
    """Base class for music source adapters."""

    name: str  # e.g. "spotify", "local", "youtube"

    @abstractmethod
    async def search(self, query: str, limit: int = 20) -> list[dict]:
        """Search the source's catalog. Returns track dicts."""

    @abstractmethod
    async def get_features(self, track_id: str) -> Optional[dict]:
        """Get audio features for a track (if available from source)."""

    @abstractmethod
    async def sync_library(self, user_id: str) -> dict:
        """Import/sync user's library from this source. Returns stats."""

    @abstractmethod
    def playback_info(self, track_id: str, client_type: str = "desktop") -> dict:
        """Return playback instructions for the frontend.

        client_type: "desktop" or "mobile" (detected by frontend UA)

        Returns one of:
            {"method": "audio_element", "url": "/api/audio/..."}
            {"method": "spotify_sdk", "uri": "spotify:track:..."}       # desktop only
            {"method": "spotify_connect", "uri": "spotify:track:..."}   # mobile fallback
            {"method": "open_external", "url": "spotify:track:..."}     # open in native app
        """

    def can_play(self) -> bool:
        """Whether this adapter supports playback (vs. features-only)."""
        return True
```

### Multi-user data model

**Shared (source of truth for audio features):**
- `tracks` table — unchanged, holds feature data

**Per-user (taste is personal):**
- `users` table (new) — id, name, display_name, adapter_config (JSON)
- `events` table — add `user_id` column (migration)
- `sessions` table — add `user_id` column (migration)
- `model_state` table — key becomes `{user_id}:preference_model`
- `streaming_history` table — add `user_id` column (migration)
- `user_tracks` table (new) — user_id + track_uri + source + added_at
  (which tracks are in which user's library — decoupled from the features)

**Auth model:**
- Local-only accounts, no passwords for household use (or optional PIN)
- User picker on the UI (dropdown/avatar in header)
- Session cookie or localStorage for persistence
- No cloud auth, no OAuth for user accounts (Spotify OAuth is per-adapter, not per-user-account)

### Frontend playback abstraction

The player module wraps two backends behind one interface:

```javascript
// js/player.js
class Player {
  constructor() {
    this.audioElement = document.getElementById('audio-element');
    this.spotifyPlayer = null;  // initialized if Spotify adapter active
    this.activeMethod = null;
  }

  async play(playbackInfo) {
    // playbackInfo comes from adapter.playback_info()
    if (playbackInfo.method === 'audio_element') {
      this.audioElement.src = playbackInfo.url;
      this.audioElement.play();
      this.activeMethod = 'audio_element';
    } else if (playbackInfo.method === 'spotify_sdk') {
      await this.spotifyPlayer.play(playbackInfo.uri);
      this.activeMethod = 'spotify_sdk';
    }
  }

  // pause(), skip(), seek(), volume() — delegate to active method
}
```

### UI layout (Spotifast-inspired)

```
+--sidebar--+--------main-panel--------+-intel-panel-+
|            |                          |             |
| [user pic] |  Now Playing             | Why This    |
| user pick  |  Track / Artist / Album  | Track       |
|            |  [meta chips]            |             |
| Library    |                          | Scoring     |
|  Liked     |  Controls                | Breakdown   |
|  Discovery |  [skip] [play] [like]    |             |
|  History   |  [replay] [energy arc]   | Learned     |
|            |                          | Weights     |
| Queue      |  Tracklist / Queue       |             |
|  1. ...    |  (scrollable)            | Feature     |
|  2. ...    |                          | Contribs    |
|  3. ...    |                          |             |
| Source     |                          | Event Log   |
|  [spotify] |                          |             |
+------------+--------------------------+-------------+
|              Player Bar (bottom-fixed)              |
|  track info | << [play] >> | ---progress--- | vol   |
+----------------------------------------------------|
```

Three-column on desktop, collapses to stacked on mobile. Sidebar holds
navigation + user + source picker + queue. Main panel holds the current
track and controls. Intel panel holds the transparency/explainability
features that make SoundWeave unique.

### Spotify adapter flow

1. **Register app** in Spotify Developer Dashboard (one-time)
   - Redirect URI: `http://localhost:8400/callback`
   - Scopes: `streaming`, `user-read-playback-state`, `user-library-read`
2. **OAuth flow** — user clicks "Connect Spotify" in sidebar
   - Backend redirects to Spotify auth
   - Callback stores tokens per-user in `users.adapter_config`
   - Refresh token auto-rotates
3. **Library sync** — `sync_library()` pulls user's liked songs + saved
   albums via Web API, inserts into `tracks` + `user_tracks`
4. **Playback** — Web Playback SDK loaded in browser
   - `playback_info()` returns `{"method": "spotify_sdk", "uri": "spotify:track:xxx"}`
   - Frontend `Player` class delegates to SDK
   - Playback events (play, pause, skip, seek) captured and fed to Flow Engine
5. **Features** — each user exports via Exportify CSV for full features.
   Tracks synced via API without CSV get matched by ISRC to existing
   catalog entries. Unmatched featureless tracks excluded from scoring
   until Essentia analysis fills them in. No CF system needed.
6. **Mobile** — on mobile browsers (detected via UA), `playback_info()`
   returns `spotify_connect` or `open_external` method instead of
   `spotify_sdk`. Recs/queue/intel panels work on mobile; audio delegates
   to the Spotify app.

### Migration path (v2 → v3)

1. Schema migration adds `user_id` to events, sessions, streaming_history
2. Existing data assigned to a default "primary" user (you)
3. `user_tracks` populated from existing `tracks.source` column
4. Existing model_state re-keyed to `primary:preference_model`
5. index.html replaced with modular static files
6. All existing API endpoints preserved with optional `?user=` param
   (defaults to primary user for backwards compat)

## What's left to the builder

- Exact Spotify OAuth error handling and token refresh timing
- CSS breakpoints for mobile layout
- Whether queue preview in sidebar shows transition scores
- Loading states and skeleton UI during adapter sync
- Rate limiting strategy for Spotify API calls during library sync
- How to handle tracks that exist in multiple adapters (same ISRC)

## File organization priorities (maintainability)

1. **No file over 300 lines** — if it grows past that, split it
2. **One responsibility per module** — db.py doesn't render, server.py
   doesn't score
3. **Interfaces over implementations** — the adapter ABC is the contract;
   implementations are swappable
4. **CSS custom properties for all visual values** — tokens.css is the
   single source of truth for the design system
5. **ES modules with explicit imports** — no globals, no monkey-patching
   (the current index.html patches functions by reassignment — this goes)
6. **Docstrings on public interfaces only** — no noise, no "this function
   does what its name says" comments

## Deliverables

1. Design doc (this document) — approved before any code
2. Backend: adapter ABC, Spotify adapter, local adapter, auth, migrations
3. Frontend: modular static files, player abstraction, Spotify SDK integration
4. Adapter README: how to write a new adapter (published contribution guide)
5. Updated project README reflecting v3 architecture
6. Kenya's onboarding tested end-to-end

## Handoff: Next Steps for Pickup Agent

This design doc is complete and builder-checked but **not yet user-approved**.
The brainstorming skill gate requires approval before any code is written.

### Pickup sequence

1. **Get user approval of this design doc.** Show them the doc, ask for
   sign-off. They've seen the approaches and answered the builder check
   questions, so this should be quick.

2. **Invoke `superpowers:writing-plans` to create the implementation plan.**
   The plan should break the work into these phases:
   - Phase 1: Backend restructure (adapter ABC, auth, db migrations,
     multi-user engine refactor)
   - Phase 2: Spotify adapter (OAuth, library sync, playback_info)
   - Phase 3: Frontend modularization (split index.html into ES modules +
     CSS files, no feature changes yet)
   - Phase 4: UI refresh (Spotifast-inspired layout, three-column,
     mobile responsive)
   - Phase 5: Spotify Web Playback SDK + Connect fallback integration
   - Phase 6: Kenya onboarding + end-to-end test
   - Phase 7: Adapter README + updated project README

3. **Execute the plan phase by phase.** Each phase should be testable
   independently. The app should remain functional after each phase.

### Key constraints to remember

- **Maintainability is a first-class priority** — no file over 300 lines,
  ES modules with explicit imports, no monkey-patching
- **Don't break v2** — existing database and trained model must survive
  migration intact
- **Port 8400** is registered in docs/port-registry.md
- **Disk discipline** — large files on /mnt/secondary, not /home
- **No Docker restarts** without user OK
- **Spotify Developer Dashboard app** must be registered by the user
  (involves their Spotify account credentials) — prompt them for this
  before Phase 2

### Context from conversation

- UI inspiration: Spotifast (crmne/spotifast on GitHub, MIT, Rust/egui)
  — sidebar + tracklist + playback bar layout
- User has Spotify Family Premium — all household members have Premium
- Kenya = user's partner, will be the first additional user
- User explicitly said "not about that spaghetti shit" — maintainability
  is non-negotiable
- User said "document document document (then execute well)"
- Phone + desktop use confirmed for both users
