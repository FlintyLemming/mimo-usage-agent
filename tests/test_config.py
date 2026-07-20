import os
import pytest
from mimo_agent.config import Config


def test_config_defaults():
    """Config should have sensible defaults when no env vars are set."""
    cfg = Config()
    assert cfg.mimo_platform_url == "https://platform.xiaomimimo.com"
    assert cfg.push_target_url == "http://ai-plan-insight:8000"
    assert cfg.push_instance_id == "mimo"
    assert cfg.push_auth_secret == ""
    assert cfg.fetch_interval == 30
    assert cfg.session_refresh_interval == 10800
    assert cfg.log_level == "INFO"


def test_config_from_env(monkeypatch):
    """Config should read from environment variables."""
    monkeypatch.setenv("MIMO_PLATFORM_URL", "https://custom.example.com")
    monkeypatch.setenv("PUSH_TARGET_URL", "http://custom:9000")
    monkeypatch.setenv("PUSH_INSTANCE_ID", "mimo-work")
    monkeypatch.setenv("PUSH_AUTH_SECRET", "s3cret-token")
    monkeypatch.setenv("FETCH_INTERVAL", "60")
    monkeypatch.setenv("SESSION_REFRESH_INTERVAL", "7200")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    cfg = Config()
    assert cfg.mimo_platform_url == "https://custom.example.com"
    assert cfg.push_target_url == "http://custom:9000"
    assert cfg.push_instance_id == "mimo-work"
    assert cfg.push_auth_secret == "s3cret-token"
    assert cfg.fetch_interval == 60
    assert cfg.session_refresh_interval == 7200
    assert cfg.log_level == "DEBUG"


def test_config_api_urls():
    """Config should expose computed API endpoint URLs."""
    cfg = Config()
    assert cfg.token_usage_url.endswith("/api/v1/tokenPlan/usage")
    assert cfg.token_detail_url.endswith("/api/v1/tokenPlan/detail")


def test_config_push_url_v2():
    """push_url should target the v2 push endpoint with the instance id."""
    cfg = Config()
    assert cfg.push_url == "http://ai-plan-insight:8000/api/push/v2/mimo"


def test_config_push_url_custom_instance(monkeypatch):
    """push_url should embed a custom instance id and strip trailing slashes."""
    monkeypatch.setenv("PUSH_TARGET_URL", "http://custom:9000/")
    monkeypatch.setenv("PUSH_INSTANCE_ID", "mimo-work")
    cfg = Config()
    assert cfg.push_url == "http://custom:9000/api/push/v2/mimo-work"
