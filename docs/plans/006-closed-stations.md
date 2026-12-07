# 006: Treat stations the site marks closed as closed
Status: Implemented (going live awaiting You)
Branch: `feature/closed-stations`

## Intent (frozen on approval)

**Goal:** A station the RapidPass site marks as closed (for example "Closed For
Maintenance") is never shown by the app, the Shortcut or the web page. Its route text
no longer has the note glued onto it.

**What the site does** (checked 2026-12-07): the closed row stays in the table. Every
cell is struck through (`style="text-decoration:line-through; color: red;"`), and the
description cell gets a note after the route: `<div ...>route</div><strong>Closed For
Maintenance</strong>`. The scraper reads the whole cell's text, so the description
becomes `...NorthClosed For Maintenance`, and the row is stored as an open station.
The real database has Brentwood for Dec 7 stored from before it closed, with the plain
route. Because a visit is matched by date, start time and description, the next sync
would add the closed row as a second Brentwood and keep the first. Both would show as
open.

**In scope**
- `scraper.py`: recognise closed rows and store the route text without the note.
- When syncing, delete the stored visit that matches a closed row, including today's
  visit and any copy saved with the note glued on. Don't add the closed row.
- Tests, and a saved copy of the real closed row as test data.

**Out of scope:** showing closed stations with a "Closed" label; a database column or
migration; changes to `main.py`, `shortcut.py` or the web page (they read the database,
so the fix reaches them all); scraping the site more often.

**Constraints**
- No new dependencies. No change to the database schema.
- A row is closed only if the site marks it (struck-through cells or a bolded note in
  the description cell). A plain row is unaffected.
- If the site removes the closure, the next sync adds the visit back.
- Never test against the real `rapidpass.db`.

**Acceptance criteria**
1. A row marked closed in the same way as Brentwood on Dec 7 is not stored, and a
   stored visit with the same date, start time and route is deleted, including today's.
2. A stored copy of that visit with the note glued onto the description is also deleted.
3. The description of every stored station is the route text only. No "Closed For
   Maintenance" text is stored.
4. A closed row doesn't count as an unreadable row, so it doesn't stop cancelled future
   visits from being removed.
5. Unmarked rows are stored exactly as today. All existing scraper tests pass unchanged.
6. If a later sync shows the row unmarked again, the visit is stored again.
7. Against the live site while Brentwood is marked closed, a scrape into a scratch
   database that already holds the plain Dec 7 Brentwood visit ends with no Brentwood
   for that day. `/shortcut/choices`, `/shortcut` and `/nearest` don't return it.
8. New tests fail without the change; all tests pass.

## Approval (frozen on approval)

2026-12-07: "approved"

## Approach (may change during rehearsal)

- `parse_row`: `closed` is true if any of the first six cells, or an element inside
  them, has `line-through` in its style, or if the description cell has a `<strong>`.
  The description is the cell's `<div>` text when there is one, otherwise the cell's
  text without the `<strong>` text. Return `closed` with the other fields.
- `save_stations`:
  - Closed rows go into `seen` but aren't added.
  - A stored visit with the same key is deleted, as is one with the same date and start
    time whose description starts with the route and ends with the note.
  - A log line names each one.
- Test data: the Brentwood `<tr>` from the live page, saved in the tests.
- Rehearse in a scratch copy with its own database:
  - Seed it with the plain Dec 7 Brentwood visit and run `scraper.py` against the live
    site.
  - Check that the visit is gone, and check the three endpoints on a spare port.
  - Brentwood may be listed only until the end of Dec 7. If the site stops listing it
    first, check against the saved page instead and note this in the log.
- Going live: the running server needs a restart (**You**, admin PowerShell) to pick up
  the scraper change, as in plan 005. Until the next sync, the data stays as it is.
  A sync on request (README, "Syncing on request") applies it right away.

## Rehearsal log

**Cycle 1** (scratch copy, own database, ports 9102/9103).
- Implemented as in Approach. `read_description` splits the cell into the route and the
  bold note. `is_marked_closed` checks the style and the `<strong>`.
- 1, 2, 3, 4, 6 pass (tests built from the live row). 5 pass: the existing scraper tests
  are unchanged and pass.
- 7 pass, live site. The database was seeded with the plain Dec 7 Brentwood and a copy
  with the note joined on. The scrape logged "Removing closed visit" for both and left
  no Brentwood on Dec 7 and no "Maintenance" text. Brentwood on Dec 10, Jan 11 and
  Jan 14 (not marked) stayed. At Brentwood's own coordinates, `/nearest`, `/shortcut`
  and `/shortcut/choices` (plan 005's code, same database) return Fairview Park first
  and no Brentwood.
- 8 pass: all tests pass; 8 of the new tests fail against the old scraper (the other 2
  check behaviour the old scraper already had).
- No change to Approach.

## Outcome

Applied to the project on `feature/closed-stations` (`scraper.py`,
`tests/test_scraper.py`). 393 tests pass. The 8 new tests fail with the old `scraper.py`.
Re-checked against the live site with a temporary database seeded with today's
Brentwood: it was removed, 164 stations stored, none with the note. `rapidpass.db`
untouched.

Not yet live: the running server needs a restart (**You**, admin PowerShell), then
the next sync, or one on request, removes today's Brentwood. After PR #3 (plan 005) was merged, `main`
was brought into this branch: 481 tests pass.
