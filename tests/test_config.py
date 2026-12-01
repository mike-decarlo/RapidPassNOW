"""Tests for ``config.py``.

The file is executed afresh each time, because settings are read on import.
"""

import runpy

import pytest

from tests.helpers import PROJECT_ROOT


def load_settings():
    """Execute ``config.py`` and return its settings."""
    return runpy.run_path(str(PROJECT_ROOT / 'config.py'))['settings']


def test_defaults(monkeypatch):
    """Local defaults apply when the environment sets nothing."""
    monkeypatch.delenv('DATABASE_URL', raising=False)
    monkeypatch.delenv('REDIS_URL', raising=False)
    monkeypatch.delenv('HOST', raising=False)
    monkeypatch.delenv('ADMIN_TOKEN', raising=False)

    settings = load_settings()

    assert settings.DATABASE_URL == 'sqlite:///./rapidpass.db'
    assert settings.REDIS_URL == 'redis://localhost:6379/0'
    assert settings.HOST == '127.0.0.1'
    assert settings.ADMIN_TOKEN == ''


@pytest.mark.parametrize('name', ['DATABASE_URL', 'REDIS_URL', 'HOST', 'ADMIN_TOKEN'])
def test_environment_overrides_default(monkeypatch, name):
    """An environment variable replaces its default."""
    monkeypatch.setenv(name, 'scheme://custom')
    assert getattr(load_settings(), name) == 'scheme://custom'


def test_celery_uses_redis_url(monkeypatch):
    """Celery's broker and result backend both follow ``REDIS_URL``."""
    monkeypatch.setenv('REDIS_URL', 'redis://example:1/2')
    settings = load_settings()
    assert settings.CELERY_BROKER_URL == 'redis://example:1/2'
    assert settings.CELERY_RESULT_BACKEND == 'redis://example:1/2'


def test_blank_admin_token_counts_as_unset(monkeypatch):
    """Spaces alone can't become the token."""
    monkeypatch.setenv('ADMIN_TOKEN', '  ')
    assert load_settings().ADMIN_TOKEN == ''
