# SoundWeave v3 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Transform SoundWeave from a single-user, local-files-only player into a source-agnostic, multi-user music recommendation engine with a modular frontend.

**Architecture:** Adapter ABC decouples music sources from the Flow Engine. Shared track catalog with per-user taste models (Thompson sampling). ES module frontend with no build step replaces monolithic index.html. Spotify Web Playback SDK for desktop, Connect fallback for mobile.

**Tech Stack:** Python 3 / FastAPI / SQLite (WAL mode) / vanilla ES modules / Spotify Web API + Playback SDK

**Spec:** `docs/superpowers/specs/2026-12-23-soundweave-v3-adapters-design.md`

## Global Constraints

- No file over 300 lines
- ES modules with explicit imports — no globals, no monkey-patching
- Port 8400 (registered in `docs/port-registry.md`)
- Large files on `/mnt/secondary`, not `/home`
- No Docker restarts without user OK
- Existing database and trained model must survive migration intact
- CSS custom properties for all visual values (`tokens.css` is source of truth)
- Docstrings on public interfaces only
- Spotify TOS: personal/non-commercial, show attribution, Premium required for SDK
- No build step or Node toolchain for the frontend

## Review Focus

1. **Migration on populated DB** — the v2→v3 migration (adding `user_id` columns, creating `users`/`user_tracks`) must not lose or corrupt existing events, sessions, streaming_history, or model_state; test with a copy of the production `soundweave.db`
2. **Featureless tracks in scoring** — tracks synced via API without CSV features (all features null/0) must be excluded from `pick_next()` scoring, not distorted with zero-fills; a silently included zero-feature track would bias the model toward zero
3. **Concurrent adapter auth** — if two browser tabs start Spotify OAuth simultaneously, the callback must not overwrite a different user's tokens; `state` param must bind to the requesting user
4. **Mobile playback delegation** — when `playback_info()` returns `spotify_connect` or `open_external`, the frontend must not attempt to create an `<audio>` element or call the Spotify SDK; it must open the Spotify app or show a "playing on Spotify" indicator
5. **User isolation in events** — a request without `?user=` must default to the primary user, not write events with `user_id=NULL`; every event row must have a valid `user_id` after migration

---

### Task 1: Config Module + Test Infrastructure

**Files:**
- Create: `soundweave/config.py`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`
- Create: `tests/test_config.py`
- Modify: `requirements.txt` (add `pytest`, `httpx` for test client)

**Interfaces:**
- Consumes: nothing
- Produces: `Config` class with attrs: `db_path: Path`, `music_dir: Path`, `port: int`, `host: str`, `spotify_client_id: str | None`, `spotify_client_secret: str | None`, `spotify_redirect_uri: str`, `default_user: str`. Factory: `Config.load(path: Path | None = None) -> Config` reads from `config.json` if present, else uses defaults. `DEFAULT_USER = "primary"`.

- [ ] **Step 1: Write failing test for Config.load() defaults**

```python
# tests/test_config.py
from soundweave.config import Config, DEFAULT_USER

def test_config_defaults():
    cfg = Config.load(None)
    assert cfg.port == 8400
    assert cfg.default_user == DEFAULT_USER
    assert cfg.spotify_client_id is None
    assert cfg.db_path.name == "soundweave.db"

def test_config_from_json(tmp_path):
    import json
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"spotify_client_id": "abc123", "port": 9999}))
    cfg = Config.load(p)
    assert cfg.spotify_client_id == "abc123"
    assert cfg.port == 9999
    assert cfg.default_user == DEFAULT_USER  # still default
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd Projects/soundweave && python -m pytest tests/test_config.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'soundweave.config'`

- [ ] **Step 3: Create `tests/conftest.py` with shared fixtures**

```python
# tests/conftest.py
import pytest
from pathlib import Path
from soundweave.db import init_db

@pytest.fixture
def test_db(tmp_path):
    db_path = tmp_path / "test.db"
    conn = init_db(db_path)
    conn.close()
    return db_path
```

- [ ] **Step 4: Implement `Config` dataclass in `soundweave/config.py`**

Use `@dataclass` with `json.load()` for the optional config file. Default `db_path` to `Path(__file__).parent.parent / "soundweave.db"`. Default `spotify_redirect_uri` to `http://localhost:8400/callback`.

- [ ] **Step 5: Add `pytest` and `httpx` to `requirements.txt`**

Append `pytest>=7.0.0` and `httpx>=0.25.0` (httpx needed for FastAPI TestClient in later tasks).

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd Projects/soundweave && python -m pytest tests/test_config.py -v`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add soundweave/config.py tests/ requirements.txt
git commit -m "feat(soundweave): add config module and test infrastructure"
```

---

### Task 2: Database Migration — Multi-User Schema

**Files:**
- Modify: `soundweave/db.py`
- Create: `tests/test_db_migration.py`

**Interfaces:**
- Consumes: `Config.DEFAULT_USER` from Task 1
- Produces: `users` table (id TEXT PK, name TEXT, display_name TEXT, adapter_config TEXT). `user_tracks` table (user_id TEXT, track_uri TEXT, source TEXT, added_at TEXT, PK user_id+track_uri). `events.user_id`, `sessions.user_id`, `streaming_history.user_id` columns. `create_user(conn, user_id, name, display_name) -> dict`. `get_user(conn, user_id) -> dict | None`. `get_or_create_default_user(conn) -> dict`.

- [ ] **Step 1: Write failing test for migration on empty DB**

```python
# tests/test_db_migration.py
from soundweave.db import init_db, get_db

def test_new_db_has_users_table(test_db):
    conn = get_db(test_db)
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()]
    assert "users" in tables
    assert "user_tracks" in tables
    conn.close()

def test_new_db_has_user_id_columns(test_db):
    conn = get_db(test_db)
    event_cols = [r[1] for r in conn.execute("PRAGMA table_info(events)").fetchall()]
    assert "user_id" in event_cols
    session_cols = [r[1] for r in conn.execute("PRAGMA table_info(sessions)").fetchall()]
    assert "user_id" in session_cols
    conn.close()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd Projects/soundweave && python -m pytest tests/test_db_migration.py -v`
Expected: FAIL — `users` table not found

- [ ] **Step 3: Write failing test for migration on populated v2 DB**

```python
def test_migration_preserves_existing_events(test_db):
    conn = get_db(test_db)
    conn.execute("INSERT INTO tracks (uri, title, source) VALUES ('spotify:track:abc', 'Test', 'liked')")
    conn.execute("INSERT INTO events (timestamp, track_uri, event_type) VALUES ('2026-01-01', 'spotify:track:abc', 'like')")
    conn.commit()
    conn.close()
    # Re-init triggers migration
    conn = init_db(test_db)
    row = conn.execute("SELECT user_id FROM events WHERE track_uri = 'spotify:track:abc'").fetchone()
    assert row["user_id"] == "primary"
    conn.close()

def test_migration_creates_default_user(test_db):
    from soundweave.db import get_user
    conn = init_db(test_db)
    user = get_user(conn, "primary")
    assert user is not None
    assert user["name"] == "primary"
    conn.close()
```

- [ ] **Step 4: Add `users` and `user_tracks` table creation to SCHEMA in `db.py`**

```sql
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    display_name TEXT,
    adapter_config TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS user_tracks (
    user_id TEXT NOT NULL,
    track_uri TEXT NOT NULL,
    source TEXT NOT NULL,
    added_at TEXT,
    PRIMARY KEY (user_id, track_uri),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (track_uri) REFERENCES tracks(uri)
);
```

- [ ] **Step 5: Add v3 migrations to MIGRATIONS list in `db.py`**

Add `user_id TEXT` column migrations for `events`, `sessions`, `streaming_history`. In `_run_migrations`, after adding columns: backfill NULL `user_id` to `"primary"`, create default user if not exists, populate `user_tracks` from existing `tracks` table. Add `create_user()`, `get_user()`, `get_or_create_default_user()` functions.

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd Projects/soundweave && python -m pytest tests/test_db_migration.py -v`
Expected: PASS

- [ ] **Step 7: Run existing app to verify v2 still works**

Run: `cd Projects/soundweave && python -c "from soundweave.db import init_db; c = init_db(); print('tables:', [r[0] for r in c.execute(\"SELECT name FROM sqlite_master WHERE type='table'\").fetchall()]); c.close()"`
Expected: prints table list including `users`, `user_tracks`, no errors

- [ ] **Step 8: Commit**

```bash
git add soundweave/db.py tests/test_db_migration.py
git commit -m "feat(soundweave): multi-user database schema and migration"
```

---

### Task 3: Adapter ABC + Local Adapter

**Files:**
- Create: `soundweave/adapters/__init__.py`
- Create: `soundweave/adapters/local.py`
- Create: `tests/test_adapters.py`

**Interfaces:**
- Consumes: `get_db(db_path)` from `db.py`
- Produces: `MusicAdapter` ABC with methods: `search(query: str, limit: int = 20) -> list[dict]`, `get_features(track_id: str) -> dict | None`, `sync_library(user_id: str) -> dict`, `playback_info(track_id: str, client_type: str = "desktop") -> dict`, `can_play() -> bool`. `LocalAdapter(db_path)` implementing all methods. `AdapterRegistry` class with `register(name: str, adapter: MusicAdapter)`, `get(name: str) -> MusicAdapter`, `list() -> list[str]`.

- [ ] **Step 1: Write failing test for MusicAdapter ABC**

```python
# tests/test_adapters.py
from soundweave.adapters import MusicAdapter, AdapterRegistry

def test_cannot_instantiate_abc():
    import pytest
    with pytest.raises(TypeError):
        MusicAdapter()

def test_registry_register_and_get():
    reg = AdapterRegistry()
    class FakeAdapter(MusicAdapter):
        name = "fake"
        async def search(self, query, limit=20): return []
        async def get_features(self, track_id): return None
        async def sync_library(self, user_id): return {}
        def playback_info(self, track_id, client_type="desktop"): return {}
    adapter = FakeAdapter()
    reg.register("fake", adapter)
    assert reg.get("fake") is adapter
    assert "fake" in reg.list()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd Projects/soundweave && python -m pytest tests/test_adapters.py::test_cannot_instantiate_abc -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Write failing test for LocalAdapter**

```python
import pytest
from soundweave.adapters.local import LocalAdapter

@pytest.mark.asyncio
async def test_local_search(test_db):
    from soundweave.db import get_db
    conn = get_db(test_db)
    conn.execute("INSERT INTO tracks (uri, title, artists, source, local_path) VALUES ('spotify:track:1', 'Test Song', 'Artist', 'liked', '/tmp/test.mp3')")
    conn.commit()
    conn.close()
    adapter = LocalAdapter(test_db)
    results = await adapter.search("Test")
    assert len(results) == 1
    assert results[0]["title"] == "Test Song"

def test_local_playback_info(test_db):
    adapter = LocalAdapter(test_db)
    info = adapter.playback_info("spotify:track:1")
    assert info["method"] == "audio_element"
    assert "/api/audio/" in info["url"]
```

- [ ] **Step 4: Implement `MusicAdapter` ABC and `AdapterRegistry` in `soundweave/adapters/__init__.py`**

Match the exact interface from the design doc. `AdapterRegistry` stores adapters in a dict by name.

- [ ] **Step 5: Implement `LocalAdapter` in `soundweave/adapters/local.py`**

Extract local file search/playback logic from current `server.py` endpoints. `search()` queries the tracks table. `playback_info()` returns `{"method": "audio_element", "url": f"/api/audio/{track_id}"}`. `sync_library()` is a no-op (local files are ingested via CSV). `get_features()` queries track features from DB.

- [ ] **Step 6: Add `pytest-asyncio` to `requirements.txt`**

- [ ] **Step 7: Run tests to verify they pass**

Run: `cd Projects/soundweave && python -m pytest tests/test_adapters.py -v`
Expected: PASS

- [ ] **Step 8: Commit**

```bash
git add soundweave/adapters/ tests/test_adapters.py requirements.txt
git commit -m "feat(soundweave): adapter ABC, registry, and local adapter"
```

---

### Task 4: Auth Module + Multi-User Engine Refactor

**Files:**
- Create: `soundweave/auth.py`
- Modify: `soundweave/engine.py`
- Modify: `soundweave/preference.py`
- Create: `tests/test_auth.py`
- Create: `tests/test_engine_multiuser.py`

**Interfaces:**
- Consumes: `get_db()`, `create_user()`, `get_user()`, `get_or_create_default_user()` from `db.py`. `Config.default_user` from Task 1.
- Produces: `auth.get_current_user(user_id: str | None, db_path) -> dict` — returns user dict, defaulting to primary if None. `auth.create_new_user(name: str, display_name: str, db_path) -> dict`. `FlowEngine.__init__(db_path, user_id: str)` — engine is now per-user. `PreferenceModel.__init__(db_path, user_id: str)` — model state keyed by `{user_id}:preference_model`.

- [ ] **Step 1: Write failing test for auth functions**

```python
# tests/test_auth.py
from soundweave.auth import get_current_user, create_new_user

def test_get_current_user_default(test_db):
    user = get_current_user(None, test_db)
    assert user["id"] == "primary"

def test_create_and_get_user(test_db):
    user = create_new_user("kenya", "Kenya", test_db)
    assert user["id"] == "kenya"
    fetched = get_current_user("kenya", test_db)
    assert fetched["display_name"] == "Kenya"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd Projects/soundweave && python -m pytest tests/test_auth.py -v`
Expected: FAIL

- [ ] **Step 3: Implement `auth.py`**

Simple module: `get_current_user()` calls `get_user()`; if None and id is None, calls `get_or_create_default_user()`. `create_new_user()` calls `create_user()`.

- [ ] **Step 4: Write failing test for per-user engine**

```python
# tests/test_engine_multiuser.py
from soundweave.engine import FlowEngine
from soundweave.db import init_db, get_db

def test_engine_per_user_model(test_db):
    conn = get_db(test_db)
    conn.execute("INSERT INTO tracks (uri, title, source, energy, valence, danceability, tempo, loudness, speechiness, acousticness, instrumentalness, liveness, popularity) VALUES ('spotify:track:1', 'Song', 'liked', 0.8, 0.7, 0.6, 120, -5, 0.1, 0.2, 0.0, 0.1, 50)")
    conn.commit()
    conn.close()
    e1 = FlowEngine(test_db, user_id="primary")
    e2 = FlowEngine(test_db, user_id="kenya")
    assert e1.user_id != e2.user_id

def test_engine_records_user_id_on_event(test_db):
    conn = get_db(test_db)
    conn.execute("INSERT INTO tracks (uri, title, source, energy, valence, danceability, tempo, loudness, speechiness, acousticness, instrumentalness, liveness, popularity) VALUES ('spotify:track:1', 'Song', 'liked', 0.8, 0.7, 0.6, 120, -5, 0.1, 0.2, 0.0, 0.1, 50)")
    conn.commit()
    conn.close()
    e = FlowEngine(test_db, user_id="primary")
    e.record_event("spotify:track:1", "like")
    conn = get_db(test_db)
    row = conn.execute("SELECT user_id FROM events ORDER BY id DESC LIMIT 1").fetchone()
    assert row["user_id"] == "primary"
    conn.close()
```

- [ ] **Step 5: Refactor `FlowEngine.__init__` to accept `user_id` parameter**

Add `self.user_id = user_id`. Pass `user_id` to `PreferenceModel()`. In `record_event()`, include `user_id` in the INSERT. In `_start_session()`, include `user_id` in the INSERT. In `pick_next()`, query `user_tracks` for the active user's core pool; tracks not in `user_tracks` get the discovery bonus.

- [ ] **Step 6: Refactor `PreferenceModel.__init__` to accept `user_id`**

Change model state key from `'preference_model'` to `f'{user_id}:preference_model'`. Change `compute_stats()` to query tracks joined through `user_tracks` for the given user.

- [ ] **Step 7: Write failing test for featureless track exclusion (Review Focus #2)**

```python
def test_featureless_tracks_excluded_from_scoring(test_db):
    conn = get_db(test_db)
    # Track with features
    conn.execute("INSERT INTO tracks (uri, title, source, energy, valence, danceability, tempo, loudness, speechiness, acousticness, instrumentalness, liveness, popularity) VALUES ('spotify:track:1', 'Featured', 'liked', 0.8, 0.7, 0.6, 120, -5, 0.1, 0.2, 0.0, 0.1, 50)")
    # Track without features (all nulls — synced via API without CSV)
    conn.execute("INSERT INTO tracks (uri, title, source) VALUES ('spotify:track:2', 'Featureless', 'liked')")
    conn.execute("INSERT INTO user_tracks (user_id, track_uri, source) VALUES ('primary', 'spotify:track:1', 'liked')")
    conn.execute("INSERT INTO user_tracks (user_id, track_uri, source) VALUES ('primary', 'spotify:track:2', 'liked')")
    conn.commit()
    conn.close()
    e = FlowEngine(test_db, user_id="primary")
    pick, explanation = e.pick_next()
    assert pick["uri"] == "spotify:track:1"  # featureless track excluded
```

- [ ] **Step 8: Implement featureless track filter in `pick_next()`**

In `pick_next()`, after loading candidates, filter out tracks where all feature columns (`energy`, `valence`, `danceability`, etc.) are None or 0. These tracks were synced via API without CSV features and would bias the model.

- [ ] **Step 9: Run all tests**

Run: `cd Projects/soundweave && python -m pytest tests/ -v`
Expected: PASS

- [ ] **Step 10: Commit**

```bash
git add soundweave/auth.py soundweave/engine.py soundweave/preference.py tests/test_auth.py tests/test_engine_multiuser.py
git commit -m "feat(soundweave): multi-user auth, per-user engine and preference model"
```

---

### Task 5: Server Refactor — Multi-User + Adapter-Aware Routes

**Files:**
- Modify: `soundweave/server.py`
- Create: `tests/test_server.py`

**Interfaces:**
- Consumes: `Config` from Task 1, `auth.get_current_user()` from Task 4, `FlowEngine(db_path, user_id)` from Task 4, `AdapterRegistry` + `LocalAdapter` from Task 3
- Produces: All existing endpoints preserved with optional `?user=` query param (defaults to primary). New endpoints: `GET /api/users` → list users, `POST /api/users` → create user, `GET /api/user/{user_id}` → get user. Engine cache: `dict[str, FlowEngine]` keyed by user_id. Static files served via `StaticFiles` mount instead of single `index()` route.

- [ ] **Step 1: Write failing test for user endpoints**

```python
# tests/test_server.py
import pytest
from httpx import AsyncClient, ASGITransport
from soundweave.server import app

@pytest.fixture
def client():
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")

@pytest.mark.asyncio
async def test_list_users(client):
    resp = await client.get("/api/users")
    assert resp.status_code == 200
    users = resp.json()
    assert any(u["id"] == "primary" for u in users)

@pytest.mark.asyncio
async def test_create_user(client):
    resp = await client.post("/api/users", json={"name": "kenya", "display_name": "Kenya"})
    assert resp.status_code == 200
    assert resp.json()["id"] == "kenya"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd Projects/soundweave && python -m pytest tests/test_server.py -v`
Expected: FAIL

- [ ] **Step 3: Write failing test for user-scoped next track**

```python
@pytest.mark.asyncio
async def test_next_track_with_user_param(client):
    resp = await client.get("/api/next?user=primary")
    assert resp.status_code == 200
    data = resp.json()
    assert "track" in data

@pytest.mark.asyncio
async def test_next_track_default_user(client):
    resp = await client.get("/api/next")
    assert resp.status_code == 200
```

- [ ] **Step 4: Refactor `server.py`**

Replace global `engine` with `engines: dict[str, FlowEngine]` cache. Add `_get_engine(user_id: str | None) -> FlowEngine` helper that creates engine on first access. Add `user: str | None = None` query param to `/api/next`, `/api/event`, `/api/queue`, `/api/energy`, `/api/model`, `/api/exploration`, `/api/history`. Add user CRUD endpoints. Mount `StaticFiles` for `/static` and serve `index.html` from the root route. Load `Config` on startup. Register `LocalAdapter` in the adapter registry.

- [ ] **Step 5: Run all tests**

Run: `cd Projects/soundweave && python -m pytest tests/ -v`
Expected: PASS

- [ ] **Step 6: Verify app starts and existing functionality works**

Run: `cd Projects/soundweave && timeout 5 python -m uvicorn soundweave.server:app --port 8400 2>&1 || true`
Expected: "SoundWeave" startup log, no import errors

- [ ] **Step 7: Commit**

```bash
git add soundweave/server.py tests/test_server.py
git commit -m "feat(soundweave): multi-user server routes and adapter registry"
```

---

### Task 6: Frontend Modularization — Split index.html into ES Modules + CSS

**Files:**
- Rewrite: `soundweave/static/index.html` (layout skeleton only)
- Create: `soundweave/static/css/tokens.css`
- Create: `soundweave/static/css/layout.css`
- Create: `soundweave/static/css/components.css`
- Create: `soundweave/static/css/player.css`
- Create: `soundweave/static/js/api.js`
- Create: `soundweave/static/js/app.js`
- Create: `soundweave/static/js/player.js`
- Create: `soundweave/static/js/search.js`
- Create: `soundweave/static/js/ui.js`

**Interfaces:**
- Consumes: All existing `/api/*` endpoints from Task 5
- Produces: Same user-visible behavior as v2. `api.js` exports `api(path, opts)`. `player.js` exports `Player` class. `ui.js` exports render functions. `search.js` exports search overlay logic. `app.js` imports all modules and initializes.

- [ ] **Step 1: Create `tokens.css` — extract all CSS custom properties from index.html**

Move the `:root` block (lines 9-27 of current index.html) and `*` reset. All color, font, and spacing values as custom properties.

- [ ] **Step 2: Create `layout.css` — extract grid/flex layout rules**

Move `body`, `header`, `main`, `.panel`, `.player-bar`, `@media` breakpoint rules.

- [ ] **Step 3: Create `components.css` — extract component styles**

Move `.track-display`, `.controls`, `.queue-*`, `.explanation-card`, `.score-*`, `.weight-bar-*`, `.event-*`, `.meta-chip`, `.exploration-badge`, `.session-info`, `.search-*`, `.no-audio-badge`, `.has-audio-dot`, animations.

- [ ] **Step 4: Create `player.css` — extract player bar styles**

Move `.player-bar`, `.player-*`, `.progress-*`, `.volume-*` rules.

- [ ] **Step 5: Create `api.js` — extract fetch wrapper**

```javascript
export async function api(path, opts) {
  const res = await fetch('/api' + path, opts);
  if (!res.ok) throw new Error(`API ${res.status}: ${path}`);
  return res.json();
}
```

- [ ] **Step 6: Create `ui.js` — extract render functions**

Export: `renderTrack(track)`, `renderExplanation(explanation)`, `renderContributions(explanation)`, `renderWeights()`, `renderQueue(queue)`, `renderHistory(events)`, `renderStats(data)`. Each function takes data and updates DOM. No global state — receives what it needs as parameters.

- [ ] **Step 7: Create `player.js` — extract Player class**

Export `Player` class wrapping `<audio>` element. Methods: `loadTrack(track)`, `play()`, `pause()`, `toggle()`, `seek(pct)`, `setVolume(v)`, `mute()`. Emits events via callbacks: `onPlay`, `onPause`, `onEnded`, `onTimeUpdate`, `onError`. MediaSession integration inside the class.

- [ ] **Step 8: Create `search.js` — extract search overlay**

Export: `initSearch(onSelect)`. Handles debounce, keyboard navigation, result rendering. Calls `onSelect(uri)` when a track is picked.

- [ ] **Step 9: Create `app.js` — main entry point**

Import all modules. Initialize state (`currentTrack`, `currentExplanation`, `trackHistory`, `currentUser`). Wire callbacks. Add user picker to header (reads from `/api/users`, stores selected user in `localStorage`). Call `loadNext()` on init.

- [ ] **Step 10: Rewrite `index.html` as a minimal shell**

HTML structure only: `<link>` tags for CSS files, `<script type="module" src="/static/js/app.js">`, layout skeleton with IDs. No inline CSS, no inline JS. Keep the same ID names so the transition is mechanical.

- [ ] **Step 11: Verify no file exceeds 300 lines**

Run: `wc -l Projects/soundweave/soundweave/static/css/*.css Projects/soundweave/soundweave/static/js/*.js Projects/soundweave/soundweave/static/index.html`
Expected: all files under 300 lines

- [ ] **Step 12: Verify app works in browser**

Start server on port 8400, open in browser, verify: track loads, controls work, queue renders, search works, audio plays, weights display. This is a no-feature-change refactor — visual output must be identical.

- [ ] **Step 13: Commit**

```bash
git add soundweave/static/
git commit -m "refactor(soundweave): split monolithic index.html into ES modules and CSS files"
```

---

### Task 7: UI Refresh — Three-Column Spotifast-Inspired Layout

**Files:**
- Modify: `soundweave/static/index.html`
- Modify: `soundweave/static/css/layout.css`
- Modify: `soundweave/static/css/components.css`
- Modify: `soundweave/static/js/app.js`
- Modify: `soundweave/static/js/ui.js`

**Interfaces:**
- Consumes: All modules from Task 6, `/api/users` from Task 5
- Produces: Three-column layout: sidebar (user picker, navigation, queue, source), main panel (now playing, controls), intel panel (why this track, weights, contributions, event log). Collapses to stacked on mobile. User picker dropdown in sidebar header.

- [ ] **Step 1: Update `layout.css` for three-column grid**

```css
main {
  display: grid;
  grid-template-columns: 240px 1fr 300px;
  gap: 1px;
  flex: 1;
  min-height: 0;
  background: var(--void-border);
}

@media (max-width: 1024px) {
  main { grid-template-columns: 200px 1fr; }
  .intel-panel { display: none; }
}

@media (max-width: 768px) {
  main { grid-template-columns: 1fr; }
  .sidebar { display: none; }
}
```

- [ ] **Step 2: Update `index.html` with three-column structure**

Add sidebar panel with: user avatar/picker, nav links (Library, Discovery, History), queue list, source indicator. Move queue from main panel to sidebar. Main panel keeps now-playing, controls, energy arc. Intel panel keeps scoring, weights, contributions, event log.

- [ ] **Step 3: Add user picker component to `ui.js`**

Export `renderUserPicker(users, currentUser, onChange)`. Renders dropdown of users. Stores selection in localStorage. Calls `onChange(userId)` which triggers engine reload.

- [ ] **Step 4: Wire user picker in `app.js`**

On init, fetch `/api/users`, render picker, load saved user from localStorage. On change, update all API calls to include `?user=` param.

- [ ] **Step 5: Add sidebar nav state management to `app.js`**

Sidebar sections: "Liked" shows user's liked tracks, "Discovery" shows tracks from other users' libraries, "History" shows recent events. Active section highlighted.

- [ ] **Step 6: Verify layout in desktop and mobile viewport sizes**

Open browser at 1440px, 1024px, 768px widths. Verify three-column → two-column → single-column transitions.

- [ ] **Step 7: Commit**

```bash
git add soundweave/static/
git commit -m "feat(soundweave): three-column Spotifast-inspired UI layout with user picker"
```

---

### Task 8: Spotify Adapter — OAuth + Library Sync

**Files:**
- Create: `soundweave/adapters/spotify.py`
- Modify: `soundweave/server.py` (add OAuth routes)
- Create: `tests/test_spotify_adapter.py`

**Interfaces:**
- Consumes: `MusicAdapter` ABC from Task 3, `Config.spotify_*` from Task 1, `get_db()`, `get_user()` from `db.py`
- Produces: `SpotifyAdapter(config: Config, db_path)` implementing `MusicAdapter`. OAuth routes: `GET /auth/spotify` (redirect to Spotify), `GET /callback` (handle code exchange). `sync_library()` pulls user's liked songs + saved albums via Web API, writes to `tracks` + `user_tracks`. Token storage in `users.adapter_config` JSON. Auto-refresh via `_ensure_token(user_id) -> str`.

- [ ] **Step 1: Write test for SpotifyAdapter instantiation and playback_info**

```python
# tests/test_spotify_adapter.py
from soundweave.adapters.spotify import SpotifyAdapter
from soundweave.config import Config

def test_spotify_playback_info_desktop():
    cfg = Config.load(None)
    adapter = SpotifyAdapter(cfg, None)
    info = adapter.playback_info("spotify:track:abc123", "desktop")
    assert info["method"] == "spotify_sdk"
    assert info["uri"] == "spotify:track:abc123"

def test_spotify_playback_info_mobile():
    cfg = Config.load(None)
    adapter = SpotifyAdapter(cfg, None)
    info = adapter.playback_info("spotify:track:abc123", "mobile")
    assert info["method"] in ("spotify_connect", "open_external")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd Projects/soundweave && python -m pytest tests/test_spotify_adapter.py -v`
Expected: FAIL

- [ ] **Step 3: Implement `SpotifyAdapter` in `soundweave/adapters/spotify.py`**

`__init__` stores config and db_path. `playback_info()` returns `spotify_sdk` for desktop, `spotify_connect` for mobile. `search()` calls Spotify Web API `/v1/search`. `sync_library()` pages through `/v1/me/tracks` and `/v1/me/albums`, inserts into `tracks` (skip if URI exists) and `user_tracks`. `_ensure_token(user_id)` reads from `users.adapter_config`, refreshes if expired, writes back. OAuth helpers: `get_auth_url(state)`, `exchange_code(code, user_id)`.

- [ ] **Step 4: Add OAuth routes to `server.py`**

`GET /auth/spotify?user=` — generates state token (UUID bound to user_id, stored in memory dict), redirects to Spotify authorization URL with scopes `streaming user-read-playback-state user-library-read`. `GET /callback?code=&state=` — validates state, exchanges code, stores tokens in user's `adapter_config`, redirects to `/`.

- [ ] **Step 5: Write test for OAuth state binding (Review Focus #3)**

```python
def test_oauth_state_binds_to_user():
    from soundweave.adapters.spotify import SpotifyAdapter
    from soundweave.config import Config
    cfg = Config.load(None)
    adapter = SpotifyAdapter(cfg, None)
    state1 = adapter.generate_auth_state("primary")
    state2 = adapter.generate_auth_state("kenya")
    assert state1 != state2
    assert adapter.validate_state(state1) == "primary"
    assert adapter.validate_state(state2) == "kenya"
    assert adapter.validate_state("bogus") is None
```

- [ ] **Step 6: Run tests**

Run: `cd Projects/soundweave && python -m pytest tests/test_spotify_adapter.py -v`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add soundweave/adapters/spotify.py soundweave/server.py tests/test_spotify_adapter.py
git commit -m "feat(soundweave): Spotify adapter with OAuth, library sync, and playback delegation"
```

---

### Task 9: Frontend — Spotify Playback SDK + Connect Fallback + Adapter Negotiation

**Files:**
- Create: `soundweave/static/js/adapters.js`
- Modify: `soundweave/static/js/player.js`
- Modify: `soundweave/static/js/app.js`
- Modify: `soundweave/static/index.html` (add Spotify SDK script tag)
- Modify: `soundweave/static/css/components.css` (Spotify connect indicator)

**Interfaces:**
- Consumes: `Player` class from Task 6, `/api/next` response (now includes `playback_info` from adapter), Spotify Web Playback SDK (loaded from CDN)
- Produces: `adapters.js` exports `negotiatePlayback(playbackInfo, player)` — routes to correct playback method. `Player` class gains `initSpotify(token)` and `playSpotify(uri)` methods. Connect fallback shows "Playing on Spotify" indicator instead of local player controls.

- [ ] **Step 1: Create `adapters.js` — playback method negotiation**

```javascript
export function negotiatePlayback(playbackInfo, player) {
  switch (playbackInfo.method) {
    case 'audio_element':
      player.loadUrl(playbackInfo.url);
      break;
    case 'spotify_sdk':
      player.playSpotify(playbackInfo.uri);
      break;
    case 'spotify_connect':
    case 'open_external':
      showExternalPlayback(playbackInfo);
      break;
  }
}
```

- [ ] **Step 2: Extend `Player` class with Spotify SDK integration**

Add `initSpotify(token)` — creates `Spotify.Player` instance, connects, registers event handlers. Add `playSpotify(uri)` — calls Spotify Connect API to start playback on the SDK device. Add `activeMethod` property tracking which backend is active.

- [ ] **Step 3: Add Spotify SDK script to `index.html`**

Add `<script src="https://sdk.scdn.co/spotify-player.js"></script>` before the module script. SDK initializes via `window.onSpotifyWebPlaybackSDKReady` callback.

- [ ] **Step 4: Update `app.js` to pass `playback_info` through negotiation**

After `/api/next` returns, extract `playback_info` from response, call `negotiatePlayback()`. Add endpoint `GET /api/playback/{track_uri}?user=&client_type=` to server that calls `adapter.playback_info()`.

- [ ] **Step 5: Add "Connect Spotify" button to sidebar source section**

When no Spotify token exists for the current user, show "Connect Spotify" button linking to `/auth/spotify?user=`. When connected, show Spotify indicator with user's Spotify display name.

- [ ] **Step 6: Add mobile detection to `app.js`**

Simple UA check: `const isMobile = /Mobi|Android/i.test(navigator.userAgent)`. Pass `"mobile"` or `"desktop"` as `client_type` to playback info endpoint.

- [ ] **Step 7: Verify Spotify SDK loads without error (desktop browser)**

Open app in desktop browser, check console for SDK ready message. If no Spotify credentials configured, verify graceful fallback to local-only mode.

- [ ] **Step 8: Commit**

```bash
git add soundweave/static/ soundweave/server.py
git commit -m "feat(soundweave): Spotify Web Playback SDK, connect fallback, and adapter negotiation"
```

---

### Task 10: Adapter README + Project README Update + Cleanup

**Files:**
- Create: `soundweave/adapters/README.md`
- Modify: `README.md`
- Modify: `soundweave/server.py` (Spotify attribution in footer)

**Interfaces:**
- Consumes: `MusicAdapter` ABC from Task 3
- Produces: Adapter contribution guide documenting the ABC interface, required methods, return types, and registration pattern. Updated project README reflecting v3 architecture.

- [ ] **Step 1: Write `soundweave/adapters/README.md`**

Document: the `MusicAdapter` ABC, each method's signature and expected return format, how to register an adapter, the `playback_info` return types, and a minimal example adapter skeleton.

- [ ] **Step 2: Update project `README.md`**

Update architecture section to reflect v3: adapter-based, multi-user, ES module frontend. Update running instructions if any changed. Add Spotify setup section (register app, set env vars or config.json). Keep existing sections about the recommendation engine, Thompson sampling, and the artist ledger.

- [ ] **Step 3: Add Spotify attribution to footer**

Per Spotify TOS, add "Powered by Spotify" text in the player bar when Spotify adapter is active. Add to `components.css`.

- [ ] **Step 4: Verify no file exceeds 300 lines**

Run: `find Projects/soundweave/soundweave -name '*.py' -o -name '*.js' -o -name '*.css' | xargs wc -l | sort -rn | head -20`
Expected: all under 300

- [ ] **Step 5: Run full test suite**

Run: `cd Projects/soundweave && python -m pytest tests/ -v`
Expected: all PASS

- [ ] **Step 6: Commit**

```bash
git add soundweave/adapters/README.md README.md soundweave/server.py soundweave/static/
git commit -m "docs(soundweave): adapter README, updated project README, Spotify attribution"
```

---

### Task 11: Kenya Onboarding End-to-End Test

**Files:**
- Create: `tests/test_onboarding.py`

**Interfaces:**
- Consumes: All prior tasks
- Produces: Integration test proving: create user "kenya", Spotify OAuth flow (mocked), library sync (mocked), independent engine picks, independent model state, user switching in UI

- [ ] **Step 1: Write integration test for full onboarding flow**

```python
# tests/test_onboarding.py
import pytest
from httpx import AsyncClient, ASGITransport
from soundweave.server import app

@pytest.mark.asyncio
async def test_full_onboarding_flow():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Create Kenya's user
        resp = await client.post("/api/users", json={"name": "kenya", "display_name": "Kenya"})
        assert resp.status_code == 200
        assert resp.json()["id"] == "kenya"

        # Both users can get next track independently
        resp1 = await client.get("/api/next?user=primary")
        assert resp1.status_code == 200
        resp2 = await client.get("/api/next?user=kenya")
        assert resp2.status_code == 200

        # Events are scoped to user
        track_uri = resp2.json()["track"]["uri"]
        resp = await client.post("/api/event", json={
            "track_uri": track_uri,
            "event_type": "like",
        }, params={"user": "kenya"})
        assert resp.status_code == 200

        # Model states are independent
        m1 = await client.get("/api/model?user=primary")
        m2 = await client.get("/api/model?user=kenya")
        assert m1.json()["interaction_count"] != m2.json()["interaction_count"] or \
               m2.json()["interaction_count"] == 1
```

- [ ] **Step 2: Run integration test**

Run: `cd Projects/soundweave && python -m pytest tests/test_onboarding.py -v`
Expected: PASS

- [ ] **Step 3: Manual browser test with two users**

Start server, open browser. Verify: user picker shows "primary", can create "Kenya" user, switch between users, each sees their own queue and model state.

- [ ] **Step 4: Commit**

```bash
git add tests/test_onboarding.py
git commit -m "test(soundweave): end-to-end multi-user onboarding integration test"
```
