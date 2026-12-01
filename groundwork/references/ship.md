# Shipping: prove it, merge it, check it landed

## A test is proven when you have seen it fail

For every test you add, break the code it claims to guard and watch it go red.
Then restore. This is a deliberate break (a hand-run mutation test).

- **A mutation that does not apply passes.** Assert the text you are replacing
  appears exactly once before replacing it. A string replace that matched
  nothing once produced a green "mutant" run indistinguishable from a useless
  test suite.
- **Restore from a byte copy, not `git checkout`.** Checking a file out from git
  wipes any uncommitted work in it.
- **A mutant that survives means one of two things**: the test cannot see the
  behaviour, or the mutated line never runs. Read which before "fixing" either.
- Typical blind tests found this way: a check whose fixture already satisfied
  the rule for another reason; an assertion derived from the constant under test
  (mutating the constant moved the assertion with it); a substring check
  (`"200 characters" in prompt` passes against "1200 characters").

## A check that cannot see

Pair every "nothing bad happened" assertion with a positive control that proves
the check can see the bad thing.

- An exact match on a 32-character secret that the page had clipped to 18 read
  as "no leak".
- A text locator resolved to a wrapper element and read an empty style.
- A test of "nothing injected on an unknown site" ran against a 404 page.

## Source pins

A test that scans source text is for what a behavioural test cannot reach (a
deleted mechanism, a wiring line in a component too big to mount). Strip
comments before scanning: the comment explaining a fix usually quotes the
defect. Prefer rendering the real component whenever it can be mounted.

## CI tests the merged tree

GitHub runs a PR's checks on the PR merged with main. A repo-wide budget (a lint
ratchet, a cap on a copy pattern) can pass on your branch and fail merged,
because main moved. Merge main into the branch and run the checks before
trusting a local green.

Vercel can run the full test suite before every production deploy. A racy test
then blocks production deploys of unrelated code, not just previews. Fix the
race (count a mount in a `useState` initializer, which runs in the same render,
not in a `useEffect`).

A red status from hours ago ("Account is blocked", from when the host paused the
project) is not a code failure. Rebuild before diagnosing.

## Merge order across repos

- Frontend depends on a new backend field: backend first. The frontend should
  treat a missing field or a 404 as "not available yet", so either order is
  safe and the order only decides when the feature appears.
- Removing a backend route: frontend first, so no version of the frontend ever
  calls a missing route. Remember old clients: a tab opened before the deploy
  still runs the old code.
- A frontend that asks for a riskier answer (`numbers: "estimate"`) should be
  the only thing that gets it; the backend's default stays the safe one, so an
  old client never receives data it cannot show properly.

## Merging

- Squash with an explicit title and message. The default message concatenates
  every commit body on the branch, including anything you did not want in
  main's history.
- Pass the expected head SHA, so a push that lands while you merge is not merged
  unseen.
- **If someone pushed to the PR after it was approved, do not merge it.** The
  approval covered what was there. Tell the owner what arrived.
- After a merge, restart the branch from main without rewriting history:

      git checkout -B work origin/main
      git merge -s ours --no-edit origin/<branch>
      git push origin HEAD:<branch>

## Merging main into a long-lived branch

- Main will ship a competing version of something your branch carries. Keep
  main's when it is the same thing done differently, drop yours, delete tests
  that assert the tree you dropped, then carry your findings across one by one;
  a rewrite inherits none of what the version before it learned.
- **A three-way merge treats "ours changed it, theirs did not" as ours.** A line
  main deleted that your branch did not touch comes back without a conflict.
  After a merge, diff every file you touched against main and read it.
- Changelog files conflict constantly. Keep both sides, then check for an entry
  that now appears twice in two versions, and keep the newer.

## Done means deployed and observed

- Read the host's deployment status (Vercel READY, Railway SUCCESS) for the
  merged commit. A `curl` from a sandbox can fail for reasons that have nothing
  to do with production.
- Within the first hour, read the HTTP log for what you changed: rate, status
  codes, bytes. A removed endpoint should show zero requests after the deploy.
- In the changelog, write what was verified and what was not. "Not verified: a
  signed-in session on the live site" is more useful than silence.

## Auditing old PRs

Old PRs pile up. Sort them with evidence, not by title:

1. **Unshallow first.** In a shallow clone `git merge-base` fails, and 15 of 21
   old PRs read as "no shared history".
2. For each PR: what share of the lines it adds is already on main, which of its
   files main has changed since the branch split, and whether GitHub reports a
   conflict. `scripts/pr_audit.py` does this.
3. Then read each one against main:
   - **Already on main** (most of its lines present, or the same fix landed under
     another name): close.
   - **Replaced** (main rebuilt the same thing differently): close, saying what
     replaced it.
   - **Changelog-only, months old**: close.
   - **Still relevant** (main never touched its files): finish or decide.
4. Close each with a one-line comment naming what replaced it. Ask before
   closing PRs someone else opened.

## Keep a memory file

The repo's `CLAUDE.md` gets an entry after every commit: the decision and why,
what was verified and what was not, and any new invariant with the test that
holds it. It is how the next session starts from where this one stopped.
