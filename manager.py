"""Development process manager.

``python manager.py`` starts the API, Celery worker and Celery beat, and restarts
all three when a source file changes. Redis is not started and must already be
running. Stop with Ctrl+C.

Only the top-level project folder is watched, so changes inside ``static/`` and
``tests/`` don't trigger a restart.
"""

import os
import subprocess
import time
import sys
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

class RestartHandler(FileSystemEventHandler):
    """Starts the app's processes and restarts them on file changes.

    Attributes:
        processes: The currently running ``subprocess.Popen`` objects.
    """

    def __init__(self, processes):
        """Store the initial process list.

        Args:
            processes: Processes to manage. ``start_processes`` replaces this with a new
                list rather than updating it in place.
        """
        self.processes = processes

    def on_any_event(self, event):
        """Restart everything when a source file changes.

        Called by watchdog for each file system event. Directories and files that aren't
        Python, HTML, CSS or JavaScript are ignored.

        Args:
            event: The watchdog event.
        """
        if event.is_directory:
            return
        # Avoid reacting to our own log files or database if we were writing to them
        if event.src_path.endswith(('.py', '.html', '.css', '.js')):
            print(f"Change detected in {event.src_path}. Restarting all processes...")
            self.restart_processes()

    def restart_processes(self):
        """Stop all processes, wait for ports to free up, then start them again.

        Processes that don't exit within five seconds are killed.
        """
        for p in self.processes:
            try:
                p.terminate()
                p.wait(timeout=5)
            except Exception:
                p.kill()
        
        time.sleep(2) # Wait for ports to be released
        self.start_processes()

    def start_processes(self):
        """Start the API (port 9000), Celery worker and Celery beat.

        The worker uses the ``solo`` pool because Celery's default pool doesn't work
        reliably on Windows.
        """
        print("Starting processes...")
        
        # 1. Start FastAPI
        # Using uvicorn directly
        p_api = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9000"])
        
        # 2. Start Celery Worker
        # On Windows, celery needs the -P eventlet or -P solo pool
        p_worker = subprocess.Popen([sys.executable, "-m", "celery", "-A", "celery_app", "worker", "--loglevel=info", "-P", "solo"])
        
        # 3. Start Celery Beat
        p_beat = subprocess.Popen([sys.executable, "-m", "celery", "-A", "celery_app", "beat", "--loglevel=info"])
        
        self.processes = [p_api, p_worker, p_beat]
        print("All processes started.")

def main():
    """Start the processes and watch for changes until Ctrl+C.

    Known issue: on Ctrl+C this terminates its own ``processes`` list, which stays
    empty because the handler replaces its copy. The child processes only stop if the
    terminal passes Ctrl+C on to them.
    """
    processes = []
    handler = RestartHandler(processes)
    observer = Observer()
    observer.schedule(handler, path='.', recursive=False)
    observer.start()

    # Initial start
    handler.start_processes()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Stopping manager...")
        observer.stop()
        for p in processes:
            p.terminate()
    observer.join()

if __name__ == "__main__":
    main()
