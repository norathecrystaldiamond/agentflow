import pytest

from app.config import get_secret, load_config


def test_load_config_reads_crawl_schedule():
    cfg = load_config()
    assert cfg["crawl"]["cron_hour"] == 8
    assert cfg["crawl"]["cron_minute"] == 0


def test_get_secret_missing_env_raises(monkeypatch, tmp_path):
    monkeypatch.delenv("PODCAST_STUDIO_SECRET", raising=False)
    # .env 回退也不能提供密钥时，才允许报「缺失」
    monkeypatch.setattr("app.config.ENV_FILE_PATH", tmp_path / "nope.env")
    cfg = {"server": {"session_secret_env": "PODCAST_STUDIO_SECRET"}}
    with pytest.raises(RuntimeError, match="PODCAST_STUDIO_SECRET"):
        get_secret(cfg)


def test_get_secret_reads_env(monkeypatch):
    monkeypatch.setenv("PODCAST_STUDIO_SECRET", "s3cret")
    cfg = {"server": {"session_secret_env": "PODCAST_STUDIO_SECRET"}}
    assert get_secret(cfg) == "s3cret"
