# 003: One script to start the server, runnable from Task Scheduler
Status: Implemented (criterion 9 awaiting You)

## Intent (frozen on approval)

**Goal:** One command starts everything RapidPassNOW needs (Redis, API, Celery worker,
Celery beat), so a Windows Task Scheduler task can start it at logon without manual steps.

**In scope**
- A PowerShell launcher, `start-server.ps1`, in the project root.
- A `--no-watch` option for `manager.py`: run the three processes without restarting on
  file changes, and restart any process that exits unexpectedly.
- Starting Redis in the existing WSL Ubuntu distro and keeping WSL alive while it runs.
- Log files under `logs/` (git-ignored).
- README section on the script and on registering the task.
- Registering the task in Windows Task Scheduler (**You**, from written steps or one
  command the plan provides).

**Out of scope:** running as a Windows service or before logon, Memurai, changing
Tailscale Serve (it already persists across reboots), setting `ADMIN_TOKEN`, production
servers (gunicorn etc.), any change to app behaviour.

**Constraints**
- No new Python dependencies. Uses the project's `.venv`.
- `python manager.py` with no option behaves exactly as today.
- No secrets in the script, task or logs.
- Running the script twice doesn't start a second copy.

**Acceptance criteria**
1. With Redis and WSL stopped, running `start-server.ps1` once results in: Redis
   answering PING, `GET /nearest` answering on `127.0.0.1:9000`, and a Celery worker and
   beat running, within 60 seconds.
2. A sync queued through Celery completes while started this way (worker connected).
3. Under `--no-watch`, saving a `.py` file does not restart anything.
4. Under `--no-watch`, killing the API (or worker) process gets it restarted within 15 s.
5. Plain `python manager.py` still restarts on file change (existing behaviour).
6. A second run while the first is running exits with a message and starts nothing.
7. WSL stays running (Redis still answers) 10+ minutes after start with no WSL window open.
8. Output from all processes goes to `logs/`; `logs/` is git-ignored.
9. Started by a Task Scheduler task "at logon", hidden window, the app comes up as in 1.
10. New tests for `--no-watch` pass and fail without the change; all existing tests pass.

## Approval (frozen on approval)

2026-12-03: "I accept this plan. Make a new feature branch for it and implement this plan within the new feature branch."

## Approach (may change during rehearsal)

- `manager.py`: parse `--no-watch`. When set, skip the watchdog observer; in the main
  loop, poll each process and restart one that has exited (with a short back-off).
- `start-server.ps1`:
  1. Named mutex per project folder for criterion 6.
  2. WSL Ubuntu has systemd on and `redis-server` enabled, so Redis starts with the
     distro. The script starts a hidden `wsl.exe -d Ubuntu -e sleep infinity` to boot
     WSL and keep it alive, then waits up to 45 s for PING (raw TCP, host/port from
     `REDIS_URL`). Fallback: `service redis-server start`, 15 s more; if Redis still
     doesn't answer, the app starts anyway.
  3. Run `.venv\Scripts\python.exe manager.py --no-watch` through `cmd /c` so all child
     output appends to `logs/server-YYYYMMDD.log`; the script's own messages go to
     `logs/start-server.log` (the app keeps the main log open).
  4. On normal exit, stop the keep-alive.
- Task: `Register-ScheduledTask` at logon of the current user, action
  `powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File
  ...\start-server.ps1`, no time limit, restart on failure. Given as a command for **You**.
- Rehearse in a scratch copy (API on 9100, own SQLite database, Redis database 5 on the
  real Redis server via `REDIS_URL`), so the real app, `rapidpass.db` and the real
  Celery queue are untouched.

## Rehearsal log

**Cycle 1** (scratch copy in the session scratchpad, `.venv` junctioned, `API_PORT` set
to 9100 in the copy only).
- Approach changes found: systemd already runs Redis, so no separate redis-server;
  Redis isolation via database 5 instead of port 6380. A second run failed writing to
  the log the app held open, so launcher messages moved to `logs/start-server.log`.
  Ending the launcher (as ending the task does) leaves the python processes running;
  the README stop snippet kills them by command line, limited to python.exe/wsl.exe so
  it can't match the shell running it.
- 1 pass: WSL stopped, hidden launch, API answering after 6 s, Redis PONG after 2 s,
  worker and beat running. 2 pass: startup catch-up scrape received and succeeded.
  3 pass: same PIDs after saving a `.py`. 4 pass: killed uvicorn back in 7.1 s; killed
  worker restarted and "ready". 5 pass: plain `manager.py` logged "Change detected...
  Restarting". 6 pass (after fix): "already running", exit 1. 7 pass: at 11 min WSL
  Running, Redis +PONG, API 200, no WSL window. 8 pass. 10 pass: 383 passed; the 5 new
  tests fail against the old `manager.py`.

## Outcome

Applied to the project and re-verified there (temporary SQLite database, Redis db 5,
port 9000, real app not running): 1 pass (6 s), 2 pass (scrape succeeded, `/nearest`
200), 3 pass, 4 pass (6.6 s), 6 pass, 8 pass (`logs/` ignored), 10 pass (383 passed).
`rapidpass.db` not modified. 5 and 7 verified in rehearsal only. 9 not verified:
registering the task is a **You** step (README, "Starting automatically at logon");
the launch was tested with the task's exact command line, hidden.
