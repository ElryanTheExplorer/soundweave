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
    assert cfg.default_user == DEFAULT_USER
