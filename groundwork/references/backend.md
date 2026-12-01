# Backend: the API process, the database, and the numbers you report

## The API process

### Keep it lean: it is billed every minute it is alive

An API process lives for weeks, and hosts like Railway bill memory per GB-minute
around the clock. Something that one request loads is paid for until restart.

- A résumé parser imported a named-entity library at module scope for a
  phone-number fallback. Its first parse loaded a 425 MB language model, on
  every process, whether or not the fallback was needed: memory went from 211 to
  600 MB on the first upload. Memory was 99.6% of that month's bill. Replacing
  it with two regexes took idle memory from 151 to 94 MB.
- **A lazy import on a request path is still permanent.** "Only imported when
  needed" means imported on the first request and kept.
- **Delete dependencies nothing imports.** One API still carried a whole agent
  framework (147 MB of packages, zero importers) from the project it started
  as. Check removals in a clean virtualenv built from the requirements file:
  one package was only installed because a deleted one depended on it, so the
  removal broke an import that every developer machine still had.
- Pin it with a test that imports the app in a **fresh interpreter**, runs a
  request, and fails if a banned package appears in `sys.modules`; add a source
  scan for the lazy import that `sys.modules` cannot see until it runs.

### Never block the event loop

With one async worker, a synchronous database or HTTP call inside an `async def`
handler stops every other request until it returns.

- Two search-suggestion queries, each cut off at an 8 s statement timeout, held
  the whole API: the health check took 44 s and every route was slow at once.
  Typing in a search box fired both on every pause.
- Run blocking calls in a worker thread. Cap how many slow queries can run at
  once and answer "no suggestions" beyond the cap, so fast typing cannot fill the
  thread pool the important routes need. Remember a failed search for a minute.
- If the database client is per thread, create it inside the thread.

## The database

### Queries

- **An RPC argument is a parameter, not a constant.** Through PostgREST,
  `title ilike '%' || p_q || '%'` cannot use the index, so every call read
  424k rows (1 to 15 s). Build the statement with the value as a literal:
  `execute format('... ilike %L', '%' || p_q || '%')`. 2 to 600 ms after.
- **Escape `%`, `_` and `\` in anything you put into a LIKE pattern**, and set a
  minimum length counting letters and digits only. A search for `___` matched
  every row.
- A trigram index cannot help a search under three characters. Do not send one.
- **Supabase's API returns at most 1,000 rows per request by default** (the
  PostgREST `max-rows` setting), with no error. A sitemap built from one request
  stopped at about 1,000 URLs. Page with ranges.
- **An index's sort order must match the query's.** `ORDER BY posted_at DESC
  NULLS LAST` cannot use an index built `NULLS FIRST`; the query sorted the
  whole table and hit its timeout.
- A list of ids in a filter goes into the URL. Chunk it (50 at a time).
- **Filtered nearest-neighbour search loses rows.** An HNSW index returns its
  nearest 40 candidates by default and filters those, so a selective filter
  ("remote, over $200k") returned nothing. Raise `hnsw.ef_search` per call for
  broad filters; for selective ones, filter first and rank exactly, and stop
  the planner using the index: `order by (embedding <=> $1) + 0`.

### Counters and constraints

- **Increment atomically, in one statement.** `insert ... on conflict do update
  set count = count + 1 returning count`, in a function. Read-modify-write lets
  ten concurrent requests each pass a quota of nine. (Testing trap: ten calls
  inside one SQL statement share a snapshot and all return 1.)
- **Never count usage from a table the user can delete from.** A daily quota
  counted today's rows in a history table that users could delete, so deleting
  history reset the quota.
- **Scope unique constraints to the owner.** A global `unique (folder)` on
  folder names the app built from the job title meant the second user to save
  a résumé for the same job got "Save failed" forever. `unique (user_id, folder)`.

### Schema changes

- Keep a committed copy of every function, trigger and view applied directly to
  production (outside the migrations folder), or nobody can diff what runs
  against what the code expects. One quota counter existed in no repo at all.
- Two branches will pick the same migration number. Renumber the files; never
  rename what production already recorded.
- Before applying, run the migration on production inside a transaction you
  roll back, and check the result (rows, privileges, a forbidden insert being
  refused). After applying, check privileges with `has_function_privilege` and
  `has_table_privilege`.
- When one rule exists in SQL and in code (a classifier used by a trigger and by
  the API), keep both copies side by side in the docs and test both.

## Numbers you report

### Check values, not counts

The code wrote `user_id or "anonymous"`, so `count(distinct user_id)` counted
every anonymous request as one user. A report of "31 calls, all signed in, 1
user" was 31 anonymous calls, and it sent a week of debugging after a bug that
did not exist: nobody was signed in. Before trusting a count, look at the
values.

### "Zero rows" may be "zero traffic"

"No scan saved since July" looked like a broken write. It was 58% anonymous
traffic (which is never saved, by design) and almost no signed-in use. Check the
traffic before building instrumentation.

### A join can drop most of your audience

A digest's recipient query joined the profiles table; 78 of 92 users had no
profile row, so it silently mailed 14 people. Use a left join and decide what a
missing row means (for an opt-in, "not opted in"; for a service notice, perhaps
"send").

### Analytics that mean something

- Exclude staff and test accounts, and show how many were excluded. Two of the
  three accounts that had ever reached checkout were the founder and a test
  account; counting them tripled "payment intent".
- Suppress a rate when its own denominator is under a floor (30 is a sane
  start); never suppress a count. A healthy top of funnel does not make a rate
  over 17 accounts quotable.
- One event, one emitter. Two merged branches each added a `scan_started`
  call; nothing failed, every funnel number doubled. Grep event names after a
  merge that touches analytics.
- Auth libraries re-emit "signed in" on tab focus and token refresh. Dedupe, or
  "logins" counts tab switches.

## External sources you ingest

- **A paginated API may report its total only on page 1.** Re-reading `total` on
  later pages (where it was 0) capped every board at 40 items. Trust only a
  positive total; stop on an empty page.
- Honour `Retry-After` on 429 and 503. Lower concurrency for big backfills.
- **An empty answer from a source is an error, not "everything was removed".**
  Treating it as empty would mark every posting from that source closed. Raise.
- **An empty extraction is a failure, not a completion.** Storing `[]` as done
  meant those rows were never retried.
- Hash the content and skip unchanged rows instead of rewriting everything on
  every run. Reset derived data only when the stored hash was non-empty, or the
  first run after adding the hash wipes it all.
- Do not mix outputs from two models in one ranked list. Two extractors on the
  same posting gave match scores of 29 and 67.
