"""Development process manager.

``python manager.py`` starts the API, Celery worker and Celery beat, and restarts
all three when a source file changes. Redis is not started and must already be
running. Stop with Ctrl+C.

``python manager.py --no-watch`` runs the same processes without watching files, and
restarts any process that exits. ``start-server.ps1`` uses it to run the app unattended.

Files in the top-level project folder and everything in ``static/`` are watched.
Other folders, such as ``tests/`` and ``.venv/``, are not.
"""

import argparse
import os
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from config import settings
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

SOURCE_EXTENSIONS = ('.py', '.html', '.css', '.js')
# Events that change a file. Others, such as opening it, are ignored.
CHANGE_EVENTS = ('created', 'modified', 'deleted', 'moved')
STOP_TIMEOUT = 5  # seconds
API_PORT = 9000
RESTART_DELAY = 5  # seconds an exited process waits before it is restarted
PROCESS_NAMES = ("API", "Celery worker", "Celery beat")  # in the order of commands()

class RestartHandler(FileSystemEventHandler):
    """Runs the app's processes and restarts them when source files change.

    Watchdog reports changes on its own thread, often several per save. They only set
    a flag; ``restart_if_changed``, called from the main thread, does the restart.

    Attributes:
        processes: The currently running ``subprocess.Popen`` objects, in the order
            of ``commands()``.
        changed: Set when a source file has changed since the last restart.
        exited_at: When each process that has exited was first seen to have exited,
            by index into ``processes``.
    """

    def __init__(self) -> None:
        """Create a handler with nothing running."""
        self.processes: list[subprocess.Popen] = []
        self.changed = threading.Event()
        self.exited_at: dict[int, float] = {}

    def on_any_event(self, event: FileSystemEvent) -> None:
        """Note that a source file changed.

        Both ends of a move count, because many editors save by writing a temporary
        file and renaming it.

        Args:
            event: The watchdog event.
        """
        if event.is_directory or event.event_type not in CHANGE_EVENTS:
            return
        for path in (event.src_path, event.dest_path):
            path = os.fsdecode(path)
            if path.endswith(SOURCE_EXTENSIONS):
                print(f"Change detected in {path}.")
                self.changed.set()

    def restart_if_changed(self) -> None:
        """Restart everything if a source file has changed since the last restart."""
        if self.changed.is_set():
            self.changed.clear()
            print("Restarting all processes...")
            self.restart_processes()

    def restart_processes(self) -> None:
        """Stop all processes, wait for ports to free up, then start them again."""
        self.stop_processes()
        time.sleep(2)  # Wait for ports to be released
        self.start_processes()

    def start_processes(self) -> None:
        """Start the API (port 9000), Celery worker and Celery beat.

        The worker uses the ``solo`` pool because Celery's default pool doesn't work
        reliably on Windows.
        """
        print("Starting processes...")
        for command in self.commands():
            self.processes.append(self.launch(command))
        print("All processes started.")

    @staticmethod
    def commands() -> list[list[str]]:
        """Return the module and arguments of each process, run with ``python -m``."""
        return [
            ["uvicorn", "main:app", "--host", settings.HOST, "--port", str(API_PORT)],
            ["celery", "-A", "celery_app", "worker", "--loglevel=info", "-P", "solo"],
            ["celery", "-A", "celery_app", "beat", "--loglevel=info"],
        ]

    @staticmethod
    def launch(command: list[str]) -> subprocess.Popen:
        """Start one process with this Python interpreter.

        Args:
            command: The module and its arguments.

        Returns:
            The started process.
        """
        return subprocess.Popen([sys.executable, "-m", *command])

    def restart_exited(self) -> None:
        """Restart any process that has been gone for ``RESTART_DELAY`` seconds.

        The delay stops a process that fails straight away from being restarted in a
        tight loop.
        """
        now = time.monotonic()
        for index, (process, command) in enumerate(zip(self.processes, self.commands())):
            code = process.poll()
            if code is None:
                continue
            if index not in self.exited_at:
                print(f"{PROCESS_NAMES[index]} exited with code {code};"
                      f" restarting in {RESTART_DELAY} s.")
                self.exited_at[index] = now
            elif now - self.exited_at[index] >= RESTART_DELAY:
                self.processes[index] = self.launch(command)
                del self.exited_at[index]

    def stop_processes(self) -> None:
        """Stop all processes, killing any that don't exit in time."""
        for process in self.processes:
            process.terminate()
        for process in self.processes:
            try:
                process.wait(timeout=STOP_TIMEOUT)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        self.processes = []
        self.exited_at = {}

def run_unwatched(handler: RestartHandler) -> None:
    """Run the processes without watching files, restarting any that exit, until Ctrl+C.

    Args:
        handler: The handler that owns the processes.
    """
    try:
        handler.start_processes()
        while True:
            time.sleep(1)
            handler.restart_exited()
    except KeyboardInterrupt:
        print("Stopping manager...")
    finally:
        handler.stop_processes()

def main(argv: Sequence[str] = ()) -> None:
    """Run the processes, restarting them on changes, until Ctrl+C.

    The processes are stopped however this ends, including on an error.

    Args:
        argv: Command-line arguments, without the program name.
    """
    parser = argparse.ArgumentParser(description="Run the RapidPassNOW processes.")
    parser.add_argument(
        "--no-watch", action="store_true",
        help="don't restart on file changes; restart processes that exit instead",
    )
    args = parser.parse_args(argv)
    handler = RestartHandler()
    if args.no_watch:
        run_unwatched(handler)
        return
    observer = Observer()
    observer.schedule(handler, path='.', recursive=False)
    observer.schedule(handler, path='static', recursive=True)
    observer.start()
    try:
        handler.start_processes()
        while True:
            time.sleep(1)
            handler.restart_if_changed()
    except KeyboardInterrupt:
        print("Stopping manager...")
    finally:
        observer.stop()
        handler.stop_processes()
        observer.join()

if __name__ == "__main__":
    main(sys.argv[1:])
