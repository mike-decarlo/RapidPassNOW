"""Development process manager.

``python manager.py`` starts the API, Celery worker and Celery beat, and restarts
all three when a source file changes. Redis is not started and must already be
running. Stop with Ctrl+C.

Files in the top-level project folder and everything in ``static/`` are watched.
Other folders, such as ``tests/`` and ``.venv/``, are not.
"""

import os
import subprocess
import sys
import threading
import time
from config import settings
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

SOURCE_EXTENSIONS = ('.py', '.html', '.css', '.js')
# Events that change a file. Others, such as opening it, are ignored.
CHANGE_EVENTS = ('created', 'modified', 'deleted', 'moved')
STOP_TIMEOUT = 5  # seconds

class RestartHandler(FileSystemEventHandler):
    """Runs the app's processes and restarts them when source files change.

    Watchdog reports changes on its own thread, often several per save. They only set
    a flag; ``restart_if_changed``, called from the main thread, does the restart.

    Attributes:
        processes: The currently running ``subprocess.Popen`` objects.
        changed: Set when a source file has changed since the last restart.
    """

    def __init__(self) -> None:
        """Create a handler with nothing running."""
        self.processes: list[subprocess.Popen] = []
        self.changed = threading.Event()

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
        commands = [
            ["uvicorn", "main:app", "--host", settings.HOST, "--port", "9000"],
            ["celery", "-A", "celery_app", "worker", "--loglevel=info", "-P", "solo"],
            ["celery", "-A", "celery_app", "beat", "--loglevel=info"],
        ]
        for command in commands:
            self.processes.append(subprocess.Popen([sys.executable, "-m", *command]))
        print("All processes started.")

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

def main() -> None:
    """Run the processes, restarting them on changes, until Ctrl+C.

    The processes are stopped however this ends, including on an error.
    """
    handler = RestartHandler()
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
    main()
