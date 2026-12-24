import pytest
from soundweave.adapters import MusicAdapter, AdapterRegistry


def test_cannot_instantiate_abc():
    with pytest.raises(TypeError):
        MusicAdapter()


def test_registry_register_and_get():
    reg = AdapterRegistry()

    class FakeAdapter(MusicAdapter):
        name = "fake"

        async def search(self, query, limit=20):
            return []

        async def get_features(self, track_id):
            return None

        async def sync_library(self, user_id):
            return {}

        def playback_info(self, track_id, client_type="desktop"):
            return {}

        def can_play(self):
            return True

    adapter = FakeAdapter()
    reg.register("fake", adapter)
    assert reg.get("fake") is adapter
    assert "fake" in reg.list()


def test_registry_get_unknown_raises():
    reg = AdapterRegistry()
    with pytest.raises(KeyError):
        reg.get("nonexistent")


@pytest.mark.asyncio
async def test_local_search(test_db):
    from soundweave.adapters.local import LocalAdapter
    from soundweave.db import get_db

    conn = get_db(test_db)
    conn.execute(
        "INSERT INTO tracks (uri, title, artists, source, local_path) "
        "VALUES ('spotify:track:1', 'Test Song', 'Artist', 'liked', '/tmp/test.mp3')"
    )
    conn.commit()
    conn.close()

    adapter = LocalAdapter(test_db)
    results = await adapter.search("Test")
    assert len(results) == 1
    assert results[0]["title"] == "Test Song"


@pytest.mark.asyncio
async def test_local_search_empty(test_db):
    from soundweave.adapters.local import LocalAdapter

    adapter = LocalAdapter(test_db)
    results = await adapter.search("nonexistent")
    assert results == []


def test_local_playback_info(test_db):
    from soundweave.adapters.local import LocalAdapter

    adapter = LocalAdapter(test_db)
    info = adapter.playback_info("spotify:track:1")
    assert info["method"] == "audio_element"
    assert "/api/audio/" in info["url"]


def test_local_can_play(test_db):
    from soundweave.adapters.local import LocalAdapter

    adapter = LocalAdapter(test_db)
    assert adapter.can_play() is True


@pytest.mark.asyncio
async def test_local_get_features(test_db):
    from soundweave.adapters.local import LocalAdapter
    from soundweave.db import get_db

    conn = get_db(test_db)
    conn.execute(
        "INSERT INTO tracks (uri, title, artists, source, energy, valence, tempo, camelot) "
        "VALUES ('spotify:track:feat', 'Feat Song', 'Artist', 'liked', 0.8, 0.6, 120.0, '8B')"
    )
    conn.commit()
    conn.close()

    adapter = LocalAdapter(test_db)
    features = await adapter.get_features("spotify:track:feat")
    assert features is not None
    assert features["energy"] == 0.8
    assert features["valence"] == 0.6


@pytest.mark.asyncio
async def test_local_get_features_missing(test_db):
    from soundweave.adapters.local import LocalAdapter

    adapter = LocalAdapter(test_db)
    features = await adapter.get_features("spotify:track:missing")
    assert features is None
