# 004: Start the server when the PC boots, before anyone signs in
Status: Implemented (criterion 2 and task registration awaiting You)
Supersedes: 003 (only its "at logon" task; the script and `--no-watch` stay)

## Intent (frozen on approval)

**Goal:** After the PC starts, RapidPassNOW (Redis, API, worker, beat) comes up and is
reachable from the iPhone through Tailscale, without anyone signing in to Windows.

**In scope**
- A Task Scheduler task with an "at startup" trigger that runs `start-server.ps1` as
  the user `mike`, whether or not anyone is signed in.
- Changes to `start-server.ps1` needed to run that way (for example, a single-instance
  check that also works across Windows sessions).
- README: replace the "at logon" instructions with these, including how to stop and
  remove the task.
- Registering the task and rebooting (**You**: it needs an elevated PowerShell, and
  possibly your Windows password).

**Out of scope:** running as a Windows service (NSSM etc.), Memurai, changing Tailscale
(already set to run unattended: `ForceDaemon: true`, service starts automatically),
running as SYSTEM or another account, any change to the app itself.

**Constraints**
- Run as `mike`, not SYSTEM, so it uses this account's WSL distro and `.venv`.
- If storing the Windows password is required, say so before it is done; prefer a
  logon type that doesn't store it ("S4U") if WSL works with it.
- No secrets in the repository, task arguments or logs.
- No new Python dependencies.

**Acceptance criteria**
1. After a reboot with nobody signed in, within 3 minutes: Redis answers PING, the API
   answers `/nearest` on `127.0.0.1:9000`, and the worker and beat are running.
2. Same state, from the iPhone over cellular, the Shortcut shows a station (**You**).
3. A sync queued in that state completes.
4. Signing in afterwards doesn't start a second copy or break the running one.
5. If `start-server.ps1` is also started by hand from a signed-in session while the boot
   copy runs, it refuses and starts nothing.
6. WSL stays up 10+ minutes after boot with nobody signed in.
7. The README's stop and remove steps work on the boot-started copy.
8. All existing tests pass.

## Approval (frozen on approval)

2026-12-03: "Approved. Simply write this into the main branch."

## Approach (may change during rehearsal)

- Task: `New-ScheduledTaskTrigger -AtStartup` with a 30 s delay; principal `mike`, logon
  type S4U ("Do not store password"), highest privileges not needed; no time limit;
  restart on failure 3 times, 1 min apart. Fallback if WSL fails under S4U: logon type
  Password (stores the password in Windows' credential store).
- Single instance: replace the `Local\` mutex (per session, so a signed-in session
  wouldn't see the boot copy) with an exclusively opened lock file,
  `logs\start-server.lock`, held while running.
- Rehearsal limits: this session isn't elevated and can't reboot, so cycles go:
  I prepare and test the script in a scratch copy; you register a test task named
  `RapidPassNOW-test` pointing at the scratch copy (port 9100, own database) and reboot;
  I check criteria from the logs and processes after you sign in. For criteria 1 and 6
  you wait 10+ minutes after boot before signing in, and I compare Redis's and the
  processes' start times with the boot time. The real task is registered only after the test passes.

## Rehearsal log

**Cycle 1** (rehearsal copy in `C:\Users\decar\RapidPassNOW-rehearsal`, port 9100, own database, Redis db 5; lock file replaces the mutex; launcher logs its user and session). You registered `RapidPassNOW-test` (S4U, at startup +30 s) and rebooted.
- Boot 08:46:24. Task ran 08:47:16 as Komodo\Mike in session 0; Redis answered 6 s later; API, worker and beat up by 08:47:58; the startup sync and a queued one succeeded; `/nearest` 200 at 10:29. Redis started 08:47:30, so it stayed up 1.5 h.
- Not shown: you signed in at 08:46:47 (explorer start), before the task ran, and WSL booted at 08:47:00, before the task. So 1, 3 and 6 pass only with someone signed in; nobody-signed-in is untested.
- 5 pass: a copy started from session 1 refused (exit 1).
- Found: a non-elevated shell can't read the command lines of the session-0 processes, so the README stop steps need an administrator PowerShell.
- Approach change: next cycle, stop the test copy with the stop steps from an admin PowerShell (criterion 7), then reboot and stay at the sign-in screen 10+ minutes.

**Cycle 2.** You ran the stop steps in an admin PowerShell (log: `manager.py exited with code -1` at 10:32:44, so 7 passes as far as the log shows) and rebooted.
- Boot 10:34:12. Task ran in session 0 at 10:35:10; Redis answered in 1 s; API, worker and beat up by 10:35:32; `/nearest` 200.
- Again explorer started 23 s after boot (10:34:35) and WSL at 10:34:52, before the task. `UserARSO` isn't opted out: Windows 11's "Use my sign-in info to automatically finish setting up after an update" signs the account in and locks it after a restart. So a restart can't test "nobody signed in" while that is on. A power cut or a cold boot after an update doesn't use it, and that is when starting at boot matters.
- Approach change: last cycle with that setting off, or with a full shutdown and power on, so the boot runs with nobody signed in.

**Cycle 3.** You turned off "Use my sign-in info..." (UserARSO OptOut = 1) and rebooted.
- Boot 10:42:38; nobody signed in until 11:25:29 (explorer start).
- Task ran 10:43:29 in session 0. It booted WSL itself (WSL up 10:43:32), Redis
  started 10:43:34 and answered 4 s later; API, worker and beat up by 10:43:42.
  1 pass (64 s after boot).
- 6 pass: Redis and WSL still up at 11:26, 43 min after boot, with nobody signed in
  until 11:25.
- 3 pass: a sync queued at 11:27 was run by the boot-started worker and succeeded
  (queued after you signed in; the worker is the one started before).
- 4 pass: signing in started no second copy (one start in the log since boot) and
  `/nearest` still returned 200.
- 5 pass (cycle 1). 7 pass as far as the log shows (cycle 2).

## Outcome

Applied to the project on `main`: `start-server.ps1` (lock file, logs its user and
session) and the README section, now "Starting automatically when the PC boots". Verified
there with a temporary database and Redis db 6: the API answered and the startup sync
succeeded; a second copy was refused; 383 tests pass (8 pass).

Not verified: 2 (iPhone over cellular with nobody signed in, **You**); the real
`RapidPassNOW` task, which isn't registered yet (**You**); whether user environment
variables such as `ADMIN_TOKEN` reach an S4U task (none is set).