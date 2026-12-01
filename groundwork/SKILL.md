---
name: groundwork
description: The ground steps for a new web project, and the checks that keep it cheap, honest and shippable once it is live. Use it when starting a project or repo, before a first launch, and whenever a change adds or alters an API endpoint, a database query or function, a migration, a page that fetches data, a cache setting, a cron, queue or worker, a webhook, an email send, or an LLM or other paid call. Also use it when a hosting bill jumps (egress, invocations, memory), the API is slow or freezes, crawlers hammer the site, a dashboard number looks wrong, an LLM feature states counts, or when merging PRs across repos, cleaning up old PRs, or checking "is it deployed?". Pairs with ui-polish, which covers how the app looks; this one covers what it costs, who can reach it, and whether what it says is true.
---

# Groundwork

ui-polish makes an app look finished. This skill keeps it from quietly costing
money, telling users things that are not true, or shipping something nobody
checked. Every item here came from a real incident on one production app (a
Next.js site on Vercel, a Python API on Railway, Postgres on Supabase, an LLM
behind several features). The numbers in the traps are real.

It is a **set up → check every change → prove it shipped** loop.

## Day 0: the ground steps

Do these before the first feature, while each one is an hour of work. Retrofitting
any of them later costs days, and the incidents below are what skipping them cost.

1. **A memory file the agent reads first.** `CLAUDE.md` (or `AGENTS.md`) at the
   repo root: what the project is, how to run it, the architecture in one
   diagram, an "invariants" list (rules that must not break, each with the test
   that holds it), and a "recent changes" log appended after every commit. Log
   the decision and the reason, not the diff; `git log` already has the diff.
   This is what lets a new session pick up without re-deriving everything.
2. **One API client.** Every call from the frontend goes through one helper that
   sets the base URL and the auth header. Add a test that fails on a raw `fetch`
   to the API. Twenty endpoints once shipped with no auth header because each
   call site decided for itself.
3. **A route registry with a startup check.** Every backend route declares who
   may call it (public, signed in, admin, internal) and whether it is metered.
   The app refuses to start if a route is not declared. An audit of 92 routes in
   one project found 6 that returned any user's data for any id passed in the
   URL; a registry makes that a startup error instead of a finding.
4. **An endpoint map.** A generated table of every route, its gate and the files
   that call it, plus a hand-written section for the hot paths (called per page
   render or per request): caller, size, cache. A test fails when a route has no
   row. It stops "where is this used?" from being a repo-wide search, and it is
   where the cost estimate for a hot path lives.
5. **Bot policy from the first deploy.** Decide which crawlers you want (search
   engines, AI search that links its sources) and which you do not (SEO tool
   indexes, AI training crawlers). Set robots.txt and turn on bot protection at
   the host. See `references/crawlers.md`. On the app this came from, 96.5% of
   requests in a day were bots.
6. **Know your unit prices and set alerts.** Egress per GB, function invocations,
   memory per GB-minute, LLM tokens. Set a spending alert on every host. A cap
   that pauses the project is better than a surprise, but know that it will
   pause it.
7. **CI that holds the line.** Typecheck, tests, build, and a lint *ratchet*: a
   stored error count that may only go down, so old debt does not block work and
   new debt cannot land. For a site with server-rendered pages, add a request
   budget check (`references/cost.md`).
8. **Database defaults.** Row-level security on every table; a table only the
   backend writes has RLS on and no policies. Functions: revoke execute from
   `public`, then grant to the one role that needs it (`references/security.md`).
   Counters increment in one statement; unique keys include the owner; anything
   applied to production by hand has a committed copy (`references/backend.md`).
9. **A lean API process.** Blocking calls never run on the event loop, heavy
   libraries never load into a process that lives for weeks, and a test imports
   the app in a fresh interpreter to prove it (`references/backend.md`).
10. **Notifications through an outbox.** The event writes a row in the same
    transaction; a drain sends it, retries it and stops. Never send from inside
    the write (`references/background.md`).
11. **Analytics you can trust.** Staff and test accounts excluded and counted,
    no sentinel value in an id column, one emitter per event
    (`references/backend.md`).
12. **Draft PRs, merged on the owner's word.** Squash with an explicit message.
    See `references/ship.md` for merge order across repos and branch restarts.
13. **ui-polish for the UI.** Skeletons, caching, hit areas, the phone pass.

## Every change: four questions

Ask these before writing the code, and put the answers in the PR body.

1. **What does it cost per day?** Callers times rate (crawlers included) times
   bytes per call, plus the query plan on production with the worst-case
   parameters. `references/cost.md`.
2. **Who can reach it?** Which gate, and what does an anonymous caller get?
   `references/security.md`.
3. **If a model wrote it, what checks it?** Anything a model states that can be
   counted is counted in code. `references/llm.md`.
4. **Which test fails if it regresses, and did you see it fail?** Break the code
   on purpose and watch the test go red. A test that passes on the broken code
   proves nothing. `references/ship.md`.

## Done means deployed and observed

A merged PR is not a shipped change. Read the host's deployment status (READY,
SUCCESS), then read the real traffic for the endpoint you touched within the
first hour: request rate, status codes, bytes. If the numbers are far from the
estimate, say so before anything else. `references/ship.md`.

## The traps

Each of these cost real money or shipped a wrong answer to users.

- **Next will not cache a response over 2 MB.** A page that read a 5 MB list of
  postings to fill one side card downloaded it on every render. Crawlers walking
  20,000 job pages made that 823 GB of egress in a week ($41 of a $48 bill), and
  the host paused the project. Every unit test passed.
- **A fallback to a heavy endpoint is as hot as the primary the day the primary
  fails.** "Use the full list if the small endpoint 404s" means one bad deploy
  downloads 5 MB per request again. Fail instead.
- **Middleware runs on every matched request, cached hits included.** To turn
  bots away cheaply, use a config redirect with a `has` user-agent condition; it
  runs in the host's routing layer with no function call.
- **Bot protection exempts verified bots.** The crawlers doing the real volume
  (GPTBot, PerplexityBot, AhrefsBot, ShapBot) are verified. Challenge mode stops
  the unnamed scrapers and none of those; name them in robots.txt and a redirect.
- **A robots.txt group for a named bot replaces the `*` group for that bot.**
  Repeat every disallow in the named group.
- **`revoke execute ... from anon` does nothing in Postgres.** New functions are
  executable by `public`, and the role inherits it. Three "admin-only" functions
  that read the users table were callable by anyone.
- **An example in a prompt is an answer key.** A prompt showing "78 words:
  condense to 25-75" produced "78 words" in 12 of 27 real reports, about
  summaries of other lengths. If it can be counted, count it and tell the model.
- **A shallow clone breaks `git merge-base`.** 15 of 21 old PRs read as "no
  shared history" until the clone was unshallowed. Check
  `git rev-parse --is-shallow-repository` before trusting any history result.
- **A stale CI status is not a code failure.** A red "Account is blocked" from
  the hour the host paused the project stayed on two PRs. Rebuild before
  diagnosing.
- **A check that cannot see looks exactly like a system that works.** An
  assertion on a clipped string, a query on the wrong element, a mutation that
  did not apply: each read as green. Pair every "nothing bad happened" check
  with a positive control that proves the check can see.
- **A graceful fallback hides a total failure.** An LLM chain whose every
  provider failed returned an empty list, which the UI rendered as "nothing to
  fix". Make the failure loud: a distinct status the UI can tell apart.

### Backend traps

- **One synchronous query in an async handler stops every request.** Two
  search-suggestion queries hitting an 8 s timeout held a one-worker API: the
  health check took 44 s while a user typed.
- **An RPC argument is a parameter, so the index is not used.** A search
  function read 424k rows per call (1 to 15 s) until the value was written in
  as a literal with `execute format('%L')`: 2 to 600 ms.
- **A lazy import is still loaded for good.** A 425 MB language model loaded on
  the first résumé parse and stayed; memory was 99.6% of that month's bill.
- **A sentinel value in an id column counts as one user.**
  `user_id or "anonymous"` turned 31 anonymous calls into "31 calls, 1 signed-in
  user", and a week went into a bug that did not exist.
- **An inner join can drop most of the audience.** 78 of 92 users had no profile
  row, so a digest query mailed 14 people and reported success.
- **A paginated API may report its total only on page 1.** Re-reading it capped
  every source at 40 items.
- **A queue drained with no sender configured is lost.** Each attempt fails,
  the counter reaches its maximum, and every run reports success.
- **Scheduled CI jobs run only from the default branch, hours late.** Chain jobs
  on completion, not on clock time, and set timeouts from a measured run.
- **A count that never changes is a bug until proven otherwise.** A daily job
  published the same snapshot for weeks because the API it read cached its
  answer with no expiry.

## Reference files

- `references/cost.md`: the cost checklist for any fetch, query, cache setting,
  cron or paid call, the request budget CI check, and checking traffic after
  deploy.
- `references/crawlers.md`: robots.txt, the zero-cost user-agent redirect, bot
  protection, identifying a crawler, and which bots to keep.
- `references/llm.md`: counting instead of asking, prompt examples, provider
  schema differences, timeouts, judges that fail open, and showing users which
  numbers a model wrote.
- `references/security.md`: route registry, function grants, RLS, signed URLs,
  and fail-open versus fail-closed.
- `references/backend.md`: process memory, the event loop, Postgres and
  PostgREST queries, atomic counters, schema changes, numbers you report, and
  sources you ingest.
- `references/background.md`: the outbox, paid work queues, scheduled jobs,
  hosting traps, payment webhooks and email.
- `references/ship.md`: deploy checks, deliberate breaks, merge order across
  repos, restarting a merged branch, and auditing old PRs.
- `scripts/pr_audit.py`: measures how much of each open PR is already on main
  and whether main has rewritten its files since, to sort old PRs into close,
  redo or merge.
