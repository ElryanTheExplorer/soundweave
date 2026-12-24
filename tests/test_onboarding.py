import pytest
from httpx import AsyncClient, ASGITransport
from soundweave.db import init_db, get_db


@pytest.fixture
def onboarding_db(test_db):
    conn = get_db(test_db)
    conn.execute(
        "INSERT INTO tracks (uri, title, artists, source, energy, valence, "
        "danceability, tempo, loudness, speechiness, acousticness, "
        "instrumentalness, liveness, popularity, local_path) "
        "VALUES ('spotify:track:1', 'Test Song', 'Artist A', 'liked', "
        "0.8, 0.7, 0.6, 120, -5, 0.1, 0.2, 0.0, 0.1, 50, '/tmp/test.mp3')"
    )
    conn.execute(
        "INSERT INTO tracks (uri, title, artists, source, energy, valence, "
        "danceability, tempo, loudness, speechiness, acousticness, "
        "instrumentalness, liveness, popularity, local_path) "
        "VALUES ('spotify:track:2', 'Another Song', 'Artist B', 'liked', "
        "0.5, 0.4, 0.7, 100, -8, 0.05, 0.6, 0.0, 0.2, 40, '/tmp/test2.mp3')"
    )
    conn.execute(
        "INSERT INTO user_tracks (user_id, track_uri, source) "
        "VALUES ('primary', 'spotify:track:1', 'liked')"
    )
    conn.execute(
        "INSERT INTO user_tracks (user_id, track_uri, source) "
        "VALUES ('primary', 'spotify:track:2', 'liked')"
    )
    conn.commit()
    conn.close()
    return test_db


@pytest.fixture
def onboarding_client(onboarding_db):
    import soundweave.server as srv
    from soundweave.adapters.local import LocalAdapter
    srv._config_db_path = onboarding_db
    srv.engines.clear()
    srv.registry.register("local", LocalAdapter(onboarding_db))
    transport = ASGITransport(app=srv.app)
    yield AsyncClient(transport=transport, base_url="http://test")
    srv.engines.clear()


@pytest.mark.asyncio
async def test_full_onboarding_flow(onboarding_client):
    client = onboarding_client

    resp = await client.post("/api/users", json={"name": "kenya", "display_name": "Kenya"})
    assert resp.status_code == 200
    assert resp.json()["id"] == "kenya"

    resp = await client.get("/api/users")
    ids = [u["id"] for u in resp.json()]
    assert "primary" in ids
    assert "kenya" in ids

    resp1 = await client.get("/api/next?user=primary")
    assert resp1.status_code == 200
    assert resp1.json()["track"] is not None

    # Give Kenya the same tracks
    import soundweave.server as srv
    conn = get_db(srv._config_db_path)
    conn.execute(
        "INSERT INTO user_tracks (user_id, track_uri, source) "
        "VALUES ('kenya', 'spotify:track:1', 'liked')"
    )
    conn.execute(
        "INSERT INTO user_tracks (user_id, track_uri, source) "
        "VALUES ('kenya', 'spotify:track:2', 'liked')"
    )
    conn.commit()
    conn.close()

    resp2 = await client.get("/api/next?user=kenya")
    assert resp2.status_code == 200
    assert resp2.json()["track"] is not None

    track_uri = resp2.json()["track"]["uri"]
    resp = await client.post("/api/event", json={
        "track_uri": track_uri,
        "event_type": "like",
    }, params={"user": "kenya"})
    assert resp.status_code == 200

    m1 = await client.get("/api/model?user=primary")
    m2 = await client.get("/api/model?user=kenya")
    assert m2.json()["interaction_count"] == 1
    assert m1.json()["interaction_count"] == 0
