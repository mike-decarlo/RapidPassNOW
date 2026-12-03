"""Tests for the API when Redis is down, against a real closed port.

Nothing is mocked: how Celery behaves without its broker is the thing being tested.
Each test runs the app in its own process and temporary folder, so a hang fails by
timeout and the real database isn't touched.
"""

import os
import socket
import subprocess
import sys
import textwrap

import pytest

from tests.helpers import PROJECT_ROOT


@pytest.fixture
def run_without_redis(tmp_path):
    """Return a function that runs code with Redis pointed at a closed port."""
    (tmp_path / 'static').mkdir()
    with socket.socket() as reserved:
        # Bound but not listening: connections are refused and nothing else can use it.
        reserved.bind(('127.0.0.1', 0))
        port = reserved.getsockname()[1]

        def run(code):
            """Run code in a new process, failing if it errors or takes too long."""
            result = subprocess.run(
                [sys.executable, '-c', textwrap.dedent(code)], cwd=tmp_path,
                capture_output=True, text=True, timeout=45,
                env=os.environ | {
                    'PYTHONPATH': str(PROJECT_ROOT),
                    'DATABASE_URL': 'sqlite:///./rapidpass.db',
                    'ADMIN_TOKEN': 'secret',
                    'REDIS_URL': f'redis://127.0.0.1:{port}/0',
                },
            )
            assert result.returncode == 0, result.stderr
        yield run


def test_sync_fails_quickly(run_without_redis):
    """``/sync`` returns 503 within 15 seconds."""
    run_without_redis('''
        import time
        from fastapi.testclient import TestClient
        from main import app
        client = TestClient(app)  # not entered, so startup doesn't run
        start = time.monotonic()
        assert client.post('/sync', headers={'X-Admin-Token': 'secret'}).status_code == 503
        assert time.monotonic() - start < 15
    ''')


def test_startup_with_stale_data_is_not_blocked(run_without_redis):
    """With no data the app tries a catch-up scrape, but still starts and serves."""
    run_without_redis('''
        import time
        from fastapi.testclient import TestClient
        from main import app
        start = time.monotonic()
        with TestClient(app) as client:
            assert time.monotonic() - start < 15
            response = client.get('/nearest?lat=38.9&lon=-77.0')
        assert response.status_code == 404
    ''')
