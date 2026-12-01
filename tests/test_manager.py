"""Tests for ``manager.py``. No real processes or file watchers are started."""

import subprocess
from unittest.mock import MagicMock, patch

import pytest
from watchdog.events import (
    DirModifiedEvent, FileCreatedEvent, FileModifiedEvent, FileOpenedEvent,
)

import manager


@pytest.fixture
def popen():
    """Replace process creation and sleeping; each process is a new mock."""
    with patch('manager.subprocess.Popen') as mock_popen, patch('manager.time.sleep'):
        mock_popen.side_effect = lambda *args, **kwargs: MagicMock()
        yield mock_popen


@pytest.fixture
def handler():
    """A handler whose restart is mocked, for testing event filtering."""
    handler = manager.RestartHandler([])
    handler.restart_processes = MagicMock()
    return handler


@pytest.mark.parametrize('path', ['main.py', 'index.html', 'app.css', 'app.js'])
@pytest.mark.parametrize('event', [FileModifiedEvent, FileCreatedEvent])
def test_source_changes_restart(handler, event, path):
    """Creating or modifying a source file restarts the processes."""
    handler.on_any_event(event(path))
    handler.restart_processes.assert_called_once_with()


@pytest.mark.parametrize('event', [
    FileModifiedEvent('rapidpass.db'),
    FileModifiedEvent('celerybeat-schedule'),
    FileModifiedEvent('main.pyc'),
    DirModifiedEvent('package.py'),
])
def test_other_changes_are_ignored(handler, event):
    """Data files, bytecode and directories don't cause a restart."""
    handler.on_any_event(event)
    handler.restart_processes.assert_not_called()


def test_start_launches_api_worker_and_beat(popen):
    """Starting launches the three processes with this Python interpreter."""
    handler = manager.RestartHandler([])
    handler.start_processes()

    commands = [call.args[0] for call in popen.call_args_list]
    assert all(command[:2] == [manager.sys.executable, '-m'] for command in commands)
    api, worker, beat = (command[2:] for command in commands)
    assert api[:2] == ['uvicorn', 'main:app'] and api[-2:] == ['--port', '9000']
    assert worker[:4] == ['celery', '-A', 'celery_app', 'worker']
    assert worker[-2:] == ['-P', 'solo']
    assert beat[:4] == ['celery', '-A', 'celery_app', 'beat']
    assert len(handler.processes) == 3


def test_restart_replaces_processes(popen):
    """Restarting stops the old processes and starts new ones."""
    handler = manager.RestartHandler([])
    handler.start_processes()
    old = handler.processes

    handler.restart_processes()

    for process in old:
        process.terminate.assert_called_once_with()
        process.wait.assert_called_once_with(timeout=5)
        process.kill.assert_not_called()
    assert len(handler.processes) == 3
    assert not set(map(id, old)) & set(map(id, handler.processes))


def test_restart_kills_unresponsive_process(popen):
    """A process that doesn't exit in time is killed."""
    stuck = MagicMock()
    stuck.wait.side_effect = subprocess.TimeoutExpired('cmd', 5)
    manager.RestartHandler([stuck]).restart_processes()
    stuck.kill.assert_called_once_with()


@pytest.fixture
def run_main(popen):
    """Run ``main`` until Ctrl+C; return the observer and started processes."""
    started = []

    def start(*args, **kwargs):
        """Create a mock process and remember it."""
        started.append(MagicMock())
        return started[-1]

    popen.side_effect = start
    with patch('manager.Observer') as observer_class, \
            patch('manager.time.sleep', side_effect=[None, KeyboardInterrupt]):
        manager.main()
    return observer_class.return_value, started


def test_main_watches_project_and_stops_cleanly(run_main):
    """The watcher covers the project folder and is shut down on Ctrl+C."""
    observer, started = run_main
    assert len(started) == 3
    assert observer.schedule.call_args.kwargs['path'] == '.'
    observer.start.assert_called_once_with()
    observer.stop.assert_called_once_with()
    observer.join.assert_called_once_with()


@pytest.mark.xfail(strict=True, reason='main() terminates its own list, which stays empty')
def test_ctrl_c_terminates_processes(run_main):
    """Ctrl+C terminates every started process."""
    _, started = run_main
    for process in started:
        process.terminate.assert_called_once_with()


@pytest.mark.xfail(strict=True, reason='watcher is not recursive, so static/ is missed')
def test_main_watches_subfolders(run_main):
    """Changes inside ``static/`` are noticed."""
    observer, _ = run_main
    assert observer.schedule.call_args.kwargs['recursive'] is True


@pytest.mark.xfail(strict=True, reason='any event restarts, including opens reported on Linux')
def test_opening_a_file_does_not_restart(handler):
    """Merely reading a source file doesn't cause a restart."""
    handler.on_any_event(FileOpenedEvent('main.py'))
    handler.restart_processes.assert_not_called()
