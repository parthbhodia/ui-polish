# groundwork

A Claude Code skill for the ground steps of a new project, and the checks that
keep it cheap and honest once it's live.

[ui-polish](https://github.com/parthbhodia/ui-polish) is about making an app
*look* finished. This one is about the stuff nobody sees until the bill
arrives, or until a user reads something false about themselves on your
screen.

## why it exists

One week, the hosting bill came in at $48. $41 of it was egress, about 823 GB.
The cause was one side card on a public job page. It read the API's full list
of postings (about 5 MB) to show five "similar roles". Next.js won't cache a
response over 2 MB, so the list was downloaded on every single render, and
crawlers were rendering those 20,000 job pages about twice a second. The
frontend host paused the project. Every test passed.

That fix took an afternoon. The lesson was the bigger part: nobody had asked
"how often does this run, and how big is the answer?" So now that question is
step one of every change, and the answers to the other questions that bit us
are written down here too.

## the ground steps (day 0)

| # | set this up before the first feature | because |
|---|---|---|
| 1 | a `CLAUDE.md` the agent reads first and updates after every commit | the next session starts where this one stopped |
| 2 | one API client helper, and a test that bans raw `fetch` | twenty endpoints once shipped with no auth header |
| 3 | a route registry; the app won't start with an undeclared route | an audit found 6 routes leaking any user's data by id |
| 4 | an endpoint map with callers and sizes, tested | "where is this used?" stops being a repo-wide search |
| 5 | robots.txt + bot protection from the first deploy | 96.5% of one day's requests were bots |
| 6 | your unit prices and a spending alert on every host | you find out from an alert, not an invoice |
| 7 | CI: typecheck, tests, build, a lint ratchet, a request budget | a page that reads 5 MB per render fails the build |
| 8 | RLS everywhere; revoke function grants from `public`; counters in one statement | `revoke ... from anon` does nothing in Postgres |
| 9 | blocking calls off the event loop, no heavy libraries in the API process | one slow query froze every request; one parser loaded 425 MB and kept it |
| 10 | notifications through an outbox table | "it happened" survives; "they were told" can be retried |
| 11 | analytics without staff, without sentinel ids, one emitter per event | "1 signed-in user" was 31 anonymous calls |
| 12 | draft PRs, squash merges with written messages | so `main`'s history says what happened |
| 13 | ui-polish for the UI | skeletons, caching, the phone pass |

## then, for every change, four questions

1. **what does it cost per day?** callers × rate (crawlers too) × bytes, plus
   the query plan on production with the worst-case parameters
2. **who can reach it?**
3. **if a model wrote it, what checks it?** anything that can be counted gets
   counted in code
4. **which test fails if it breaks, and did you see it fail?**

## a few of the traps, with the real numbers

- **an example in a prompt is an answer key.** a prompt that showed "78 words:
  condense to 25-75" as an example produced "78 words" in 12 of 27 real
  reports, about summaries that were 56 words long. count it in code, tell the
  model the count.
- **bot protection lets verified bots through, and the verified ones are the
  big ones.** GPTBot did 47k requests in a day, PerplexityBot 16k, ShapBot 13k,
  AhrefsBot 12k. challenge mode stops none of them. name them in robots.txt and
  a config redirect (which runs before any function, so it costs nothing).
- **a robots.txt group for a named bot replaces the `*` group** for that bot.
  repeat your disallows.
- **a shallow clone makes old PRs look unrelated.** 15 of 21 PRs read as "no
  shared history" until `git fetch --unshallow`.
- **a check that can't see looks exactly like a system that works.** an exact
  match on a secret the page had clipped read as "no leak". pair every
  "nothing happened" check with one that proves it could have seen it.
- **one synchronous query in an async handler stops the whole API.** two search
  suggestions hitting an 8 second timeout made the health check take 44 seconds
  while someone typed.
- **a database function argument is a parameter, so the index sits unused.**
  424k rows read per call, 1 to 15 seconds. written in as a literal: 2 to 600 ms.
- **check the values, not the count.** `user_id or "anonymous"` turned 31
  anonymous calls into "1 signed-in user", and a week went into chasing a bug
  that wasn't there.

The full list is in `SKILL.md`, and the reference files have the details.

## install it

groundwork lives inside the ui-polish repo, in its own `groundwork/` folder.
Claude Code only looks one folder deep for skills, so clone the repo once and
link the folder next to it:

```bash
git clone https://github.com/parthbhodia/ui-polish.git ~/.claude/skills/ui-polish
ln -s ~/.claude/skills/ui-polish/groundwork ~/.claude/skills/groundwork
```

On Windows, copy the folder instead of linking it:
`xcopy /E /I %USERPROFILE%\.claude\skills\ui-polish\groundwork %USERPROFILE%\.claude\skills\groundwork`.

Then start a project, or add an endpoint, or ask why the bill jumped, and it
picks itself up. Or call it directly with `/groundwork`.

Want it for one project only? Copy the `groundwork/` folder into
`.claude/skills/groundwork` inside that repo and commit it.

## what's in here

- `SKILL.md`: the day 0 steps, the four questions, the traps
- `references/cost.md`: the cost checklist, the request budget CI check, and
  reading real traffic after a deploy
- `references/crawlers.md`: who to let in, how to turn the rest away for free,
  and how to test it
- `references/llm.md`: counting instead of asking, provider schema quirks,
  timeouts, judges, and showing users which numbers a model wrote
- `references/security.md`: route registry, Postgres grants, RLS, signed URLs,
  fail-open vs fail-closed
- `references/backend.md`: keeping the API process small, the event loop,
  Postgres and PostgREST query traps, counters, schema changes, numbers you can
  trust, and data you pull from other APIs
- `references/background.md`: the outbox, paid work queues, scheduled jobs,
  hosting traps, payment webhooks and email
- `references/ship.md`: deliberate breaks, merge order across repos, checking
  a deploy really landed, and auditing old PRs
- `scripts/pr_audit.py`: sorts a repo's open PRs into "already on main",
  "replaced" and "still relevant"

## the audit script, on its own

```bash
python3 scripts/pr_audit.py --repo owner/name --path /path/to/clone
```

It reports, for each open PR, how much of what it adds is already on main,
which of its files main has changed since, and whether it conflicts.
Read-only.

## license

MIT. Take it, use it, change it.
