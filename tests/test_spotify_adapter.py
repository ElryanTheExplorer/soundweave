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
    assert info["method"] == "spotify_connect"


def test_spotify_can_play():
    cfg = Config.load(None)
    adapter = SpotifyAdapter(cfg, None)
    assert adapter.can_play() is True


def test_oauth_state_binds_to_user():
    cfg = Config.load(None)
    adapter = SpotifyAdapter(cfg, None)
    state1 = adapter.generate_auth_state("primary")
    state2 = adapter.generate_auth_state("kenya")
    assert state1 != state2
    assert adapter.validate_state(state1) == "primary"
    assert adapter.validate_state(state2) == "kenya"
    assert adapter.validate_state("bogus") is None
