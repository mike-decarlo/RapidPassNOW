# Working on RapidPassNOW

`DEVELOPMENT_MANIFESTO.md` sets the engineering standards. This file sets the process.

## Plan-Act-Verify (PAV)

Applies to any change in code, configuration, dependencies or deployment. Questions,
read-only checks, committing finished work and typo fixes don't need a plan.

1. **Plan.** Write `docs/plans/NNN-name.md` from the template below. Read-only checks to
   inform it are fine. Present it and wait.
2. **Approve.** The user approves in chat. Record the date. From then on **Intent** (goal,
   scope, acceptance criteria, constraints) and **Approval** are frozen: never edit them.
   Silence, approval of another plan, or general agreement is not approval.
3. **Rehearse: act, then verify, at most 3 cycles.** Carry the plan out in a scratch copy
   outside the project, with its own database and ports. Check every acceptance criterion
   by running the app as well as the tests. After each cycle, log what was learned and
   improve **Approach**, which may change. Stop early when every criterion passes.
4. **Implement.** Apply the proven version to the project, then repeat the verification
   there. A failure here goes back to step 3 and uses one of the remaining cycles.
5. **Report.** Give each criterion's result and evidence, and what could not be verified.
   Commit and push only when the user asks.

**Stop and ask** if:
- a criterion still fails after 3 cycles (don't implement; report the best result);
- meeting the intent needs something outside scope, or the intent turns out to be wrong.
  That takes a new plan (`Supersedes: NNN`), not an edit to the approved one.

**Rules**
- Verify means trying to make it fail. Include at least one check that the new tests fail
  without the change. Never weaken a test or criterion to pass.
- Saving a `.py`, `.html`, `.css` or `.js` file in the project restarts a running
  `manager.py`, so rehearse elsewhere. Never test against the real `rapidpass.db`.
- Approval of a plan doesn't cover actions on other services or accounts, or system
  settings, unless the plan names them. Mark steps only the user can do as **You**.

## Plan template

```markdown
# NNN: Title
Status: Proposed | Approved | Rehearsing (n/3) | Implemented | Stopped
## Intent (frozen on approval)
Goal, In scope, Out of scope, Constraints, numbered Acceptance criteria
## Approval (frozen on approval)
Date and the user's words
## Approach (may change during rehearsal)
## Rehearsal log
Per cycle: what was done, result for each criterion, what changed in Approach
## Outcome
```
