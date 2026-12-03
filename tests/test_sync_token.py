"""Tests for the admin token that protects ``POST /sync``."""

from unittest.mock import patch

import pytest


@pytest.fixture
def delay():
    """Mock queueing the scrape."""
    with patch('tasks.run_scrape_task.delay') as mock:
        yield mock


def post(client, token=None):
    """Call ``/sync`` with a token, or without the header."""
    headers = {} if token is None else {'X-Admin-Token': token.encode('latin-1')}
    return client.post('/sync', headers=headers)


@pytest.mark.parametrize('token', [None, '', ' ', 'anything'])
def test_refused_when_no_token_is_configured(client, delay, token):
    """An unset token turns syncing off; an empty header doesn't match it."""
    with patch('main.settings.ADMIN_TOKEN', ''):
        assert post(client, token).status_code == 403
    delay.assert_not_called()


@pytest.mark.parametrize('token', [None, '', 'wrong', 'secre', 'secrets', 'SECRET', 'é'])
def test_refused_when_token_is_missing_or_wrong(client, delay, token):
    """Anything but the exact token is refused, without revealing it."""
    with patch('main.settings.ADMIN_TOKEN', 'secret'):
        response = post(client, token)
    assert response.status_code == 403
    assert 'secret' not in response.text
    delay.assert_not_called()


def test_right_token_queues_one_scrape(client, delay):
    """The exact token queues exactly one scrape."""
    with patch('main.settings.ADMIN_TOKEN', 'secret'):
        assert post(client, 'secret').status_code == 200
    delay.assert_called_once_with()


@pytest.mark.parametrize('url', ['/sync?x_admin_token=secret', '/sync?X-Admin-Token=secret'])
def test_token_in_the_url_is_ignored(client, delay, url):
    """The token only works as a header, since URLs end up in logs."""
    with patch('main.settings.ADMIN_TOKEN', 'secret'):
        assert client.post(url).status_code == 403
    delay.assert_not_called()


def test_lookups_need_no_token(client):
    """Only syncing is protected."""
    assert client.get('/nearest?lat=0&lon=0').status_code == 404
    assert client.get('/shortcut?lat=0&lon=0').status_code == 200
