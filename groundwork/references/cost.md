# Cost: what does this fetch cost per day?

Use this for every new or changed endpoint, database query, fetch inside a page
or server component, sitemap, cache or revalidate setting, cron or worker, and
LLM or other paid call. Also when a fallback path calls a different endpoint,
when a list or page size grows, or when a bill jumps.

## Why this exists

A public job page read the API's full list of postings (about 5 MB) to fill a
"similar roles" side card. Next's data cache refuses anything over 2 MB, so the
list was downloaded on every render. Crawlers walked the ~20,000 job URLs in the
sitemap about twice a second. Result: about 823 GB of egress in seven days ($41
of a $48 bill) and the frontend host paused the project. Every test passed,
because no test asked how often the code runs or how big the answer is.

## Start from the endpoint map

Look the endpoint up in the endpoint map first (Day 0, step 4): who calls it,
how often, how big, how cached. Update the map in the same PR that adds,
removes or re-points a caller.

## The checklist, in order

### 1. Who calls it, and how often?

Write down every caller and a realistic rate.

| Caller | Rate to assume |
|---|---|
| A page rendered per item (`/jobs/[id]`, `/blog/[slug]`) | crawlers around the clock, times how often `revalidate` lets the page rebuild. Treat as hot. |
| A page rendered on every request (`force-dynamic`) | every request, crawlers included |
| The sitemap | each search-engine fetch; at most once per revalidate window |
| A signed-in action | per click; check it does not fire on mount, on every keystroke, or in a loop |
| A cron, workflow or worker | runs per day times rows per run |
| A fallback path ("if X 404s, call Y") | as often as the primary, on the day the primary breaks |

A page rendered per item multiplies everything by the number of items.

### 2. How big is one answer?

Measure with production-like rows at the LARGEST parameters a caller sends (the
biggest page size, widest date range, biggest customer). Then:

    bytes per call x calls per day = bytes per day
    times your host's egress price per GB

Put it in the PR body as one line: "~2 KB x ~170k renders/day = ~0.3 GB/day =
~$0.02/day".

Red flags:
- Selecting long text, embeddings, or `*` when the caller shows a title.
- A list endpoint whose cap is in the thousands, read from a page.
- Any response over 2 MB read during a Next server render.

### 3. Is it cached, and does the cache hold?

- Next `fetch(url, { next: { revalidate } })` caches only responses up to 2 MB.
- A page's `revalidate` sets how often crawlers can make it rebuild. A day
  (`86400`) is a sane default for pages per item; the cost is that a removed
  item can stay up for up to a day before it turns into a 404.
- An in-process cache in the API must expire and must be bounded in size. A
  cache keyed only on request parameters, with no expiry, served the same
  "fresh" daily snapshot forever, and the job that published it went green.
- Decide whether an empty or error answer should be cached.

### 4. What does the query cost in the database?

Run it on production, read-only, with the worst-case parameters:

    explain (analyze, buffers) select ...;

- Which index does it use? A sequential scan of a big table is a bug on any
  request path.
- Write down the time for the largest case and the smallest.
- PostgREST returns at most 1,000 rows per request; a bigger limit is silently
  ignored. Page with ranges.
- Never put an unbounded list of ids in a filter that goes in the URL.
- A function called through PostgREST receives its arguments as parameters,
  not constants, so `like p_q || '%'` cannot use an index. Build the statement
  with the value as a literal (`execute format(... %L)`) if the index matters.
  Measured: 1 to 15 s per call before, 2 to 600 ms after.

### 5. Fan-out

Count requests per render or per action. A loop that fetches per item, a
component that fetches on every re-render, or a page that calls three endpoints
that each run two queries all multiply the numbers above.

### 6. Paid calls

An LLM, embedding, email or other paid call: cost per call x calls per day, and
log every call with a tool name and the user id so the bill can be read later.
A call on a public path needs a rate limit or a cache.

Check the volume before routing a high-volume job to a pricier model. One
project's job-extraction volume was 283M tokens in 90 days: about $21 on a small
model, about $2,500 on a large one.

## Guards to add with the change

- **A request budget check in CI.** A script builds the site, starts it against
  a fake API that answers at production size and logs every request, renders
  each server-rendered page, and fails when a render reads more bytes or makes
  more requests than its budget, reads one response over 2 MB, or calls an
  endpoint the fake API does not serve. A new page that calls the API must be
  added to the script, so it cannot ship unmeasured. Delete the framework's
  fetch cache and use a fresh id each run, or a cached answer passes without
  being measured.
- **A page test** that asserts a page never calls a heavy fetcher, by watching
  the real requests a render makes, not a mock that was never wired.
- **An API test** that pins the selected columns, the row limit, and the
  response size for the largest parameters.

## After it deploys

Within the first hour, read the host's HTTP log for the endpoint: requests per
minute, status codes, bytes. Group by path yourself; some log tools filter only
on a literal path, so a `{id}` template matches nothing and reads as zero
traffic. If the real rate or size is far above the estimate, say so first.

## Deleting a route

"No caller in the code" is not proof a route is unused. One route with no caller
in the web code answered 20 requests in a week (another tool called it). Check
the HTTP log before deleting.
