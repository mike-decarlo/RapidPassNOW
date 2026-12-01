# 001: Use RapidPassNOW on an iPhone, without a browser

Status: Stopped (superseded by 002)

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
   which are replaced.
9. On the real iPhone, **on cellular**: tapping the icon shows a station, continuing
   starts directions in Apple Maps, and no browser opens. Only the user can confirm this.
10. With the PC's app stopped, tapping the icon shows an error and opens nothing else.
    Only the user can confirm this.

## Approval (frozen on approval)

2026-12-01: "I approve plan 001."

Other details the user gave were removed before publishing.

## Approach (may change during rehearsal)

| Step | Who | What |
|---|---|---|
| 1 | Claude | `config.py`: `HOST` (default `127.0.0.1`) and `ADMIN_TOKEN` (default none) |
| 2 | Claude | `main.py`: share station selection between `/nearest` and `/shortcut`; require `X-Admin-Token` on `/sync`, compared in constant time. `manager.py` and `main.py` use `HOST`. |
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

**Cycle 1** (2026-12-01, scratch copy, real Redis on an empty database number)
- Live: criteria 1, 4, 5, 6 and 7 passed, and 2 and 3 in tests.
- Criterion 8 **can't pass as written**: `test_running_main_starts_server_on_port_9000`
  checks for `0.0.0.0`, which criterion 4 requires changing. It isn't among the tests 8
  allows to be replaced.
- Link removal added stray spaces to two real descriptions, such as `(Loudoun St. )`.

Approach changed: the message lives in a new module, `shortcut.py`. Coordinates are one
`latitude,longitude` value, left out when nothing is found, so the Shortcut needs fewer
steps. Every refusal of `/sync` is a 403.

**Cycle 2**
- Spaces fixed. 19 deliberate faults: 17 caught, and 2 link-removal faults missed. Tests
  were added, and both are now caught (a first recheck was invalid because of a syntax error in a
  new test). With the conflicting test updated, all 378 tests pass.
- Criterion 8 still conflicts with 4. Nothing has been implemented.

## Outcome

Stopped after 2 cycles without implementing: criteria 4 and 8 conflict. See plan 002.
