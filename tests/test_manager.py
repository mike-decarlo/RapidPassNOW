"""Tests for ``manager.py``. No real processes or file watchers are started."""

import subprocess
from unittest.mock import MagicMock, patch

import pytest
from watchdog.events import (
    DirModifiedEvent, FileClosedNoWriteEvent, FileCreatedEvent, FileDeletedEvent,
    FileModifiedEvent, FileMovedEvent, FileOpenedEvent,
)

import manager


@pytest.fixture
def popen():
    """Replace process creation and sleeping; each process is a new mock."""
    with patch('manager.subprocess.Popen') as mock_popen, patch('manager.time.sleep'):
        mock_popen.side_effect = lambda *args, **kwargs: MagicMock()
        yield mock_popen


@pytest.fixture
def handler(popen):
    """A handler whose processes are mocks."""
    return manager.RestartHandler()


@pytest.mark.parametrize('path', ['main.py', 'static/index.html', 'app.css', 'app.js'])
@pytest.mark.parametrize('event', [FileModifiedEvent, FileCreatedEvent, FileDeletedEvent])
def test_source_changes_are_noticed(handler, event, path):
    """Creating, modifying or deleting a source file requests a restart."""
    handler.on_any_event(event(path))
    assert handler.changed.is_set()


@pytest.mark.parametrize('event', [
    FileMovedEvent('main.py.tmp', 'main.py'), FileMovedEvent('main.py', 'old.txt'),
])
def test_renames_are_noticed(handler, event):
    """Renaming to or from a source file requests a restart."""
    handler.on_any_event(event)
    assert handler.changed.is_set()


@pytest.mark.parametrize('event', [
    FileModifiedEvent('rapidpass.db'),
    FileModifiedEvent('celerybeat-schedule'),
    FileModifiedEvent('main.pyc'),
    DirModifiedEvent('package.py'),
    FileOpenedEvent('main.py'),
    FileClosedNoWriteEvent('main.py'),
])
def test_other_events_are_ignored(handler, event):
    """Data files, bytecode, directories and reading a file don't cause a restart."""
    handler.on_any_event(event)
    assert not handler.changed.is_set()


def test_several_changes_cause_one_restart(handler, popen):
    """A burst of events restarts once, and not again until the next change."""
    for _ in range(3):
        handler.on_any_event(FileModifiedEvent('main.py'))
    handler.restart_if_changed()
    handler.restart_if_changed()
    assert popen.call_count == 3


def test_change_during_restart_is_not_lost(handler):
    """A file saved while restarting causes another restart."""
    handler.changed.set()
    event = FileModifiedEvent('main.py')
    with patch.object(handler, 'start_processes', side_effect=lambda: handler.on_any_event(event)):
        handler.restart_if_changed()
    assert handler.changed.is_set()


def test_start_launches_api_worker_and_beat(handler, popen):
    """Starting launches the three processes with this Python interpreter."""
    handler.start_processes()

    commands = [call.args[0] for call in popen.call_args_list]
    assert all(command[:2] == [manager.sys.executable, '-m'] for command in commands)
    api, worker, beat = (command[2:] for command in commands)
    assert api == ['uvicorn', 'main:app', '--host', '127.0.0.1', '--port', '9000']
    assert worker[:4] == ['celery', '-A', 'celery_app', 'worker']
    assert worker[-2:] == ['-P', 'solo']
    assert beat[:4] == ['celery', '-A', 'celery_app', 'beat']
    assert len(handler.processes) == 3


def test_restart_replaces_processes(handler):
    """Restarting stops the old processes and starts new ones."""
    handler.start_processes()
    old = handler.processes

    handler.restart_processes()

    for process in old:
        process.terminate.assert_called_once_with()
        process.wait.assert_called_once_with(timeout=5)
        process.kill.assert_not_called()
    assert len(handler.processes) == 3
    assert not set(map(id, old)) & set(map(id, handler.processes))


def test_stop_kills_unresponsive_process(handler):
    """A process that doesn't exit in time is killed; the others aren't."""
    stuck, normal = MagicMock(), MagicMock()
    stuck.wait.side_effect = [subprocess.TimeoutExpired('cmd', 5), 0]
    handler.processes = [stuck, normal]
    handler.stop_processes()
    stuck.kill.assert_called_once_with()
    normal.kill.assert_not_called()
    assert handler.processes == []


@pytest.fixture
def run_main(popen):
    """Return a function that runs ``main``; it returns the observer and processes."""
    def run(sleep_effects, save_file=False):
        """Run until a sleep effect raises, optionally reporting one saved file."""
        started = []

        def start(*args, **kwargs):
            """Create a mock process and remember it."""
            started.append(MagicMock())
            return started[-1]

        popen.side_effect = start
        with patch('manager.Observer') as observer_class, \
                patch('manager.time.sleep', side_effect=sleep_effects):
            observer = observer_class.return_value
            if save_file:
                observer.start.side_effect = lambda: observer.schedule.call_args.args[0] \
                    .on_any_event(FileModifiedEvent('static/index.html'))
            manager.main()
        return observer, started
    return run


def test_ctrl_c_stops_everything(run_main):
    """Ctrl+C stops the watcher and every process."""
    observer, started = run_main([None, KeyboardInterrupt])
    assert len(started) == 3
    for process in started:
        process.terminate.assert_called_once_with()
    observer.start.assert_called_once_with()
    observer.stop.assert_called_once_with()
    observer.join.assert_called_once_with()


def test_ctrl_c_after_restart_stops_new_processes(run_main):
    """After a change, the old and the new processes have all been stopped."""
    # The loop sleeps, then the restart does, then the loop again
    _, started = run_main([None, None, KeyboardInterrupt], save_file=True)
    assert len(started) == 6
    for process in started:
        process.terminate.assert_called_once_with()


def test_processes_are_stopped_if_starting_fails(popen):
    """If one process can't start, the ones already running are stopped."""
    first = MagicMock()
    popen.side_effect = [first, OSError('cannot start')]
    with patch('manager.Observer') as observer_class, pytest.raises(OSError):
        manager.main()
    first.terminate.assert_called_once_with()
    observer_class.return_value.stop.assert_called_once_with()


def test_watched_folders(run_main):
    """The project folder is watched without subfolders; ``static/`` with them."""
    observer, _ = run_main([KeyboardInterrupt])
    watched = {
        call.kwargs['path']: call.kwargs['recursive']
        for call in observer.schedule.call_args_list
    }
    assert watched == {'.': False, 'static': True}


def test_api_host_is_configurable(handler, popen):
    """The API listens on the configured address."""
    with patch('manager.settings.HOST', '0.0.0.0'):
        handler.start_processes()
    assert '0.0.0.0' in popen.call_args_list[0].args[0]


@pytest.fixture
def clock():
    """Replace the monotonic clock with one the test sets."""
    now = [100.0]
    with patch('manager.time.monotonic', side_effect=lambda: now[0]):
        yield now


def test_exited_process_is_restarted_after_delay(handler, popen, clock):
    """A process that exits is restarted once ``RESTART_DELAY`` has passed, not before."""
    handler.start_processes()
    api, worker, beat = handler.processes
    api.poll.return_value = 1
    worker.poll.return_value = beat.poll.return_value = None

    handler.restart_exited()
    clock[0] += manager.RESTART_DELAY - 1
    handler.restart_exited()
    assert popen.call_count == 3

    clock[0] += 1
    handler.restart_exited()
    assert popen.call_count == 4
    assert popen.call_args.args[0][2:4] == ['uvicorn', 'main:app']
    assert handler.processes[0] is not api
    assert handler.processes[1:] == [worker, beat]


def test_running_processes_are_left_alone(handler, popen, clock):
    """Nothing is restarted while every process is running."""
    handler.start_processes()
    for process in handler.processes:
        process.poll.return_value = None
    for _ in range(3):
        clock[0] += manager.RESTART_DELAY
        handler.restart_exited()
    assert popen.call_count == 3


def test_no_watch_does_not_watch_files(popen):
    """``--no-watch`` starts the processes without a file watcher and stops them on Ctrl+C."""
    started = []
    popen.side_effect = lambda *a, **k: started.append(MagicMock(**{'poll.return_value': None})) \
        or started[-1]
    with patch('manager.Observer') as observer_class, \
            patch('manager.time.sleep', side_effect=[None, KeyboardInterrupt]):
        manager.main(['--no-watch'])
    observer_class.assert_not_called()
    assert len(started) == 3
    for process in started:
        process.terminate.assert_called_once_with()


def test_no_watch_restarts_crashed_process(popen, clock):
    """In ``--no-watch`` mode the main loop restarts a process that exits."""
    started = []

    def start(*args, **kwargs):
        """Create a running mock process; the first one (the API) crashes."""
        started.append(MagicMock(**{'poll.return_value': 1 if not started else None}))
        return started[-1]

    def sleep(seconds):
        """Advance the clock; stop after enough time for one restart."""
        clock[0] += manager.RESTART_DELAY
        if clock[0] > 100 + 3 * manager.RESTART_DELAY:
            raise KeyboardInterrupt

    popen.side_effect = start
    with patch('manager.time.sleep', side_effect=sleep):
        manager.main(['--no-watch'])
    assert len(started) == 4


def test_file_changes_ignored_with_no_watch(popen):
    """``--no-watch`` never restarts because of a saved file."""
    with patch('manager.time.sleep', side_effect=[None, KeyboardInterrupt]), \
            patch.object(manager.RestartHandler, 'restart_if_changed') as restart:
        manager.main(['--no-watch'])
    restart.assert_not_called()
