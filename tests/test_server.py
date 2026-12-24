import pytest
from httpx import AsyncClient, ASGITransport
from soundweave.db import init_db, get_db


@pytest.fixture
def seeded_db(test_db):
    conn = get_db(test_db)
    conn.execute(
        "INSERT INTO tracks (uri, title, artists, source, energy, valence, "
        "danceability, tempo, loudness, speechiness, acousticness, "
        "instrumentalness, liveness, popularity, local_path) "
        "VALUES ('spotify:track:1', 'Test Song', 'Artist', 'liked', "
        "0.8, 0.7, 0.6, 120, -5, 0.1, 0.2, 0.0, 0.1, 50, '/tmp/test.mp3')"
    )
    conn.execute(
        "INSERT INTO user_tracks (user_id, track_uri, source) "
        "VALUES ('primary', 'spotify:track:1', 'liked')"
    )
    conn.commit()
    conn.close()
    return test_db


@pytest.fixture
def client(seeded_db):
    import soundweave.server as srv
    from soundweave.adapters.local import LocalAdapter
    srv._config_db_path = seeded_db
    srv.engines.clear()
    srv.registry.register("local", LocalAdapter(seeded_db))
    transport = ASGITransport(app=srv.app)
    yield AsyncClient(transport=transport, base_url="http://test")
    srv.engines.clear()


@pytest.mark.asyncio
async def test_list_users(client):
    resp = await client.get("/api/users")
    assert resp.status_code == 200
    users = resp.json()
    assert any(u["id"] == "primary" for u in users)


@pytest.mark.asyncio
async def test_create_user(client):
    resp = await client.post(
        "/api/users", json={"name": "kenya", "display_name": "Kenya"}
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == "kenya"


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
    data = resp.json()
    assert "track" in data


@pytest.mark.asyncio
async def test_playback_info_local(client):
    resp = await client.get("/api/playback/spotify:track:1?client_type=desktop")
    assert resp.status_code == 200
    data = resp.json()
    assert data["method"] == "audio_element"
    assert "/api/audio/" in data["url"]


@pytest.mark.asyncio
async def test_auth_spotify_no_adapter(client):
    import soundweave.server as srv
    srv._spotify_adapter = None
    resp = await client.get("/auth/spotify?user=primary")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_auth_spotify_redirects(client):
    import soundweave.server as srv
    from soundweave.adapters.spotify import SpotifyAdapter
    from soundweave.config import Config
    cfg = Config(spotify_client_id="fake_id", spotify_client_secret="fake_secret",
                 spotify_redirect_uri="http://localhost:8400/callback")
    srv._spotify_adapter = SpotifyAdapter(cfg, None)
    resp = await client.get("/auth/spotify?user=primary", follow_redirects=False)
    assert resp.status_code == 307
    location = resp.headers["location"]
    assert "accounts.spotify.com/authorize" in location
    assert "fake_id" in location


@pytest.mark.asyncio
async def test_callback_invalid_state(client):
    import soundweave.server as srv
    from soundweave.adapters.spotify import SpotifyAdapter
    from soundweave.config import Config
    cfg = Config(spotify_client_id="fake_id", spotify_client_secret="fake_secret")
    srv._spotify_adapter = SpotifyAdapter(cfg, None)
    resp = await client.get("/callback?code=abc&state=bogus")
    assert resp.status_code == 400
