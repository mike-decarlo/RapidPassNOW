# 005: List today's stations, nearest first, in the iPhone Shortcut
Status: Implemented (going live awaiting You)
Branch: `feature/shortcut-choices`

## Intent (frozen on approval)

**Goal:** The Shortcut lists every station active today, nearest first, so the user can
pick one that suits the route, and tapping one starts driving directions in Google Maps.

**In scope**
- A new endpoint, `GET /shortcut/choices?lat=..&lon=..`, that returns the list ready
  for the Shortcut.
- Rewritten Shortcut steps in `docs/iphone-shortcut.md`, built as a new Shortcut next
  to the current one, which then replaces it (**You**).
- Tests, README API table.
- For testing on the phone before release: a temporary Tailscale Serve address on
  port 8443 for the rehearsal copy, removed afterwards (`tailscale serve --https=8443`).

**Out of scope:** changing `/nearest`, `/shortcut` or the web page; horizontal pages
(Shortcuts has no such view); a details screen before directions; road distance or
drive time (still straight-line).

**Constraints**
- Never opens a browser, web page or web view on the phone. No Quick Look or other
  HTML display. Directions only through **Show Directions** with Google Maps.
- Every text the phone shows goes through `plain_text`; responses contain no link.
- The current Shortcut keeps working unchanged until the user replaces it.
- No new dependencies.

**Which stations:** every station dated today (Virginia time) that hasn't closed yet,
whether open now or opening later today. There are usually about 6. Sorted by distance
only, so a closer station that opens later can come first; each row says whether it is
open. Stations on other days are never listed.

**Acceptance criteria**
1. `/shortcut/choices` returns every station dated today in Virginia time that hasn't
   closed, with no limit on the number, sorted by straight-line distance, nearest
   first. Stations that have closed, and stations on other days, are never included.
2. Each choice has a label of at most 2 lines: line 1 distance in miles, city and
   status with hours (for example `2.3 mi · Sterling · Open now until 7:00 PM`), line 2
   the route description. Labels are unique.
3. The response maps each label to its `latitude,longitude`, and has a title naming
   today (for example `Today, Mon, Dec 7 · nearest first`).
4. With no station left today (none scheduled, or all closed), it returns
   `found: false`, a message saying there are no more stations today, and no choices.
5. No response field contains a link, whatever the scraped data says; 422 for invalid
   coordinates.
6. `/nearest`, `/shortcut` and their tests are unchanged and pass.
7. The written steps use only Get Current Location, Get Contents of URL, Get Dictionary
   Value, If, Choose from List, Show Directions (Google Maps) and Show Alert: no action
   that opens a page or URL (extend the existing test).
8. On the real iPhone (**You**), over cellular: the list shows today's stations nearest
   first, both lines readable, scrolls if needed; tapping a row opens Google Maps
   driving to that station; Cancel ends without opening anything; no browser opens.
9. With the server stopped, the new Shortcut shows its "not available" alert instead
   of the "Text to Dictionary" error.
10. New tests fail without the change; all tests pass.

## Approval (frozen on approval)

2026-12-07: "Approved." (after the change to list all of today's active stations)

## Approach (may change during rehearsal)

- `main.py`: `find_choices(db, lat, lon, now)` beside `find_station`: stations dated
  `now.date()` with coordinates that haven't closed (`has_closed`), sorted by
  `haversine`. Response model `ChoicesResponse`:
  `{found, title?, message?, choices: [label], coordinates: {label: "lat,lon"}}`.
- `shortcut.py`: `build_choice_label(station, distance_km, now)` and
  `build_choices_title(date, today)`, using `format_time`, `format_day`, `plain_text`,
  `visit_priority` (status: `Open now until ..`, `Opens ..`).
- Shortcut: Get Current Location → Get Contents of URL → Get Dictionary Value
  `choices` → If has any value → Choose from List (prompt: `title`) → Get Dictionary
  Value `coordinates` → Get Dictionary Value for the chosen item → Show Directions,
  Driving, Google Maps. Otherwise → Show Alert `message`, or "not available" if the
  reply couldn't be read. Choose from List gives a scrolling vertical list where tapping
  a row is the "drive there" button. A list of labels keeps the order (a dictionary may
  not); the label-to-coordinates lookup is why labels must be unique.
- Rehearse in a scratch copy on port 9100 with its own database filled by the scraper,
  served to the phone through the temporary 8443 address; the phone test uses a
  second Shortcut pointed at that address.
- Risks to check in rehearsal: how many lines a Choose from List row shows on the
  user's iOS; whether lookup by the chosen text works when it contains `·` and a
  line break (fallback: one-line labels without the route, or look up by row number).

## Rehearsal log

**Cycle 1** (scratch copy, port 9100, database filled by the scraper, served at
`https://komodo.tailcec047.ts.net:8443`; test Shortcut "RapidPassNOW test" on the iPhone).
- 1-3 pass: 6 Dec 7 stations, nearest first, 2-line labels, coordinates and title
  correct. 4, 5 pass (tests; 422 for `lat=91`). 6, 7 pass (tests). 10 pass: 471 pass; the
  new tests fail to import against the old code.
- 8 pass (you, over cellular): the list worked and directions opened in Google Maps.
- 9 failed at first: the stopped server answers 502 with an empty body, the outer If
  still let it through, and Show Alert of an empty `message` showed a blank pill. Fixed
  in the Shortcut: an If on Message, whose Otherwise shows "not available". Then pass.
- Building it, you hit two snags: keys are typed into Key, and the prompt needs the
  Title variable, not the typed word.
- Approach change: the docs now include the nested If, renaming each Dictionary Value
  (Title, Choices, Coordinates, Message), and an outline of the finished Shortcut.
  Temporary 8443 address removed.

## Outcome

Applied to the project on `feature/shortcut-choices`. 471 tests pass; the new tests
fail without the `main.py`/`shortcut.py` change. The project code, run on port 9101
with a copy of the rehearsal database: `/shortcut/choices` 200 with today's stations
nearest first, 422 for bad coordinates, `/shortcut` 200. `rapidpass.db` untouched.

Not yet live: the running server (`--no-watch`) needs a restart (**You**, admin
PowerShell) before port 9000 serves `/shortcut/choices`. Then point the Shortcut's URL at
the real address (**You**).

Found, out of scope: the scraper joins a "Closed For Maintenance" note onto Brentwood's
route text instead of treating the station as closed. Needs its own plan.
