# 002: Use RapidPassNOW on an iPhone, without a browser

Status: Implemented; in use on the iPhone (criterion 10 not yet reported)
Supersedes: 001

## Intent (frozen on approval)

**Goal:** Tap a Home Screen icon on the iPhone, at home or on cellular, see the best
station and get directions. This week.

**In scope**
- An Apple Shortcut, built by hand from written instructions.
- A small API endpoint made for it.
- Private HTTPS access to this PC through Tailscale Serve.
- Protecting `/sync` and not listening on the local network.

**Out of scope:** public access, cloud hosting, an App Store or TestFlight app, starting
automatically with Windows, the rest of the roadmap.

**Constraints**
- Using it never opens a browser or a web page on the phone. A one-time sign-in pop-up
  while setting up Tailscale is allowed.
- Nothing may turn off or weaken a content filter or VPN on the phone. If Tailscale would,
  stop and make a new plan.
- The PC must be on, with `manager.py` running. Updates also need Redis; lookups don't.
- No new Python dependencies. No change to which station is chosen.

**Acceptance criteria**
1. `GET /shortcut?lat=..&lon=..` picks the same station as `/nearest`, and returns
   whether one was found, a ready-to-show message and the station's coordinates. The
   message gives station, county, date, hours, whether it is open now, and distance in
   miles. If there are none, it says so and gives no coordinates.
2. Its response contains no link, whatever the scraped data says.
3. The written Shortcut steps use no action that opens a web page or URL in an app.
4. The API listens only on `127.0.0.1` under both `manager.py` and `main.py`, unless an
   environment variable says otherwise.
5. `POST /sync` is refused when no admin token is configured, or the token sent is missing
   or wrong, and nothing is queued. The right token queues one scrape.
6. The token is not in the page, the repository or the logs. The web page has no sync
   button.
7. Daily and startup updates still work without a token.
8. All existing tests pass, except those for the removed button and the open `/sync`,
   which are replaced, and `test_running_main_starts_server_on_port_9000`, which is
   updated to expect `127.0.0.1`.
9. On the real iPhone, **on cellular**: tapping the icon shows a station, continuing
   starts directions in Apple Maps, and no browser opens. Only the user can confirm this.
10. With the PC's app stopped, tapping the icon shows an error and opens nothing else.
    Only the user can confirm this.

## Approval (frozen on approval)

2026-12-01: "Approved." (as 001, with criterion 8 changed)

Other details the user gave were removed before publishing.

## Approach (may change during rehearsal)

| Step | Who | What |
|---|---|---|
| 1 | Claude | `config.py`: `HOST` (default `127.0.0.1`) and `ADMIN_TOKEN` (default none) |
| 2 | Claude | `shortcut.py`: the message. `main.py`: share station selection between `/nearest` and `/shortcut`; require `X-Admin-Token` on `/sync`, compared in constant time. `manager.py` and `main.py` use `HOST`. |
| 3 | Claude | Remove the page's sync button |
| 4 | Claude | Tests, README, and Shortcut steps in `docs/iphone-shortcut.md` |
| 5 | **You** | Before installing anything: check Settings > General > VPN & Device Management for a VPN or filter. If there is one, stop. |
| 6 | **You** | In the Tailscale admin console, under DNS, enable HTTPS certificates (currently off) |
| 7 | **You** | Install Tailscale on the iPhone and sign in to the same account |
| 8 | **You** | On the PC: `tailscale serve --bg 9000`, and note the `https://...ts.net` address |
| 9 | **You** | Build the Shortcut, add it to the Home Screen, test on cellular |

Expected Shortcut: get current location; get contents of the `/shortcut` address with its
latitude and longitude; if found, show the message and then directions in Apple Maps to
the coordinates; otherwise show the message. The message is written by the server, so
wording can change later without editing the Shortcut.

**Risks**
- iOS runs one VPN at a time, so Tailscale would replace a VPN-based content filter.
- A Screen Time website allow-list might block the Shortcut's request. Unconfirmed; step
  9 shows it. Don't loosen the restriction; stop instead.
- Maps place pages can link to websites. Directions to coordinates should avoid showing
  one; step 9 checks.
- Enabling HTTPS publishes the PC's and tailnet's names in public certificate logs. The
  app itself stays private to the tailnet.
- Rehearsal can't run iOS, Shortcuts or Tailscale Serve. It can send the same requests.

**To undo:** `tailscale serve --https=443 off`, delete the Shortcut, revert the commit.

## Rehearsal log

Cycles 1 and 2 were run under plan 001 and carry over; see its log. With criterion 8 as
above, criteria 1 to 8 passed at the end of cycle 2. One cycle remains.

## Outcome

Implemented 2026-12-01 as rehearsed, without using cycle 3. Criteria 1 to 8 passed again
on the project's files: 378 tests, and a live run of a copy with its own database and
real Redis. Criterion 7's daily schedule is covered by tests, not by waiting for 04:00
UTC. Criteria 9 and 10 need the user's iPhone.

2026-12-02: The user built the Shortcut, connected Tailscale on the iPhone, and reported
"it works great". Checked on the PC: the API listens on 127.0.0.1:9000 only, and
Tailscale Serve proxies to it, tailnet only. The tailnet has no exit node and no custom
DNS, so only traffic to the PC goes through Tailscale. Criterion 9's details (cellular, no
browser opening) and criterion 10 (error when the app is stopped) haven't been reported
separately.
