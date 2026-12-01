# Background work: queues, schedules, webhooks and email

## Notifications: an outbox, not a direct call

Split "it happened" from "they were told".

- The event that should notify someone writes a row to an `outbox` table in the
  **same transaction** as the change (a trigger is fine). That part cannot be
  lost.
- A drain, outside the transaction, claims rows with
  `for update skip locked` and a lease (15 minutes), sends, and marks them sent
  or bumps an attempt counter. Stop at a maximum (5). Two drains cannot send
  twice.
- A database-side HTTP ping (`pg_net`) is asynchronous: it cannot fail the
  caller's write, and it cannot retry. That is why the outbox exists.
- **Refuse to drain when the sender is not configured.** Otherwise every
  attempt fails, the counter climbs, and after five runs the queue is
  permanently stranded while every run reports success.
- **"Could not run at all" must look different from "nothing to do".** A cron
  entry that exits 0 on a missing database client looks green forever.

## Parallel paid work: claim, do not scan

When several workers process a queue that costs money per item (LLM
extraction), have each claim a batch with `for update skip locked` in a
function, so no item is paid for twice. Give a long-running scan a single-flight
lock and answer 409 to an overlapping start; dropped responses from a proxy
timeout caused retries to stack three scans on the same rows.

A worker that runs from a schedule should drain and exit: stop after two empty
sweeps, or after three sweeps where everything failed, so a dead provider does
not burn CI minutes.

## Scheduled jobs

- **GitHub scheduled workflows run only from the default branch**, and can start
  hours late (5h52m measured). Do not schedule anything to run "after" another
  workflow by time; trigger it on the other's completion.
- A workflow disabled by hand cannot be re-enabled through the API. Renaming the
  file registers a new, enabled workflow.
- **Set timeouts from a measured run.** A "generous" 120-minute cap killed the
  job at 122 minutes, mid-write, every time. Measure where the time goes.
- **One progress reading proves nothing.** "No rows written yet" looks the same
  for "still fetching" and "hung". Take two readings a minute apart.
- **A job that writes the same output every day is not healthy until you check
  why.** A daily refresh stayed green for weeks while publishing the same
  snapshot, because the API it read cached its answer forever.
- **A job that publishes a set must refuse to shrink it by much.** When the
  upstream stalls, a rolling date window drains the set on a timer; a build
  running then would retire hundreds of indexed pages and report success. Keep
  the last good set, warn, and allow an explicit override.

## Hosting platform traps

- "No deployments" and "failed deployments" look alike in a list. A host whose
  trial had expired accepted pushes and built nothing for three weeks.
- Never apply staged configuration you have not read. One staged change would
  have deleted every environment variable, keys included.
- "Redeploy" reuses the old build; it does not pick up new code.
- A production deploy can be gated on the test suite; a flaky test then blocks
  unrelated deploys.

## Payment webhooks

- Verify the signature on the **raw** body.
- Record every event id; an event already recorded returns 200 and does nothing.
- Keep the newest event time per subscription and skip older events that arrive
  late.
- A handler error returns 500 so the provider retries; an event type you do not
  handle returns 200.
- Ship checkout behind a flag, so the code can merge before the keys exist.
- "Pro" includes `past_due` (the provider is retrying the card); do not lock out
  a paying user over a retry window.

## Email

- **Two providers, with a fallback.** One provider's keys turned out to be
  invalid for weeks, and every send was a silent no-op.
- **Skip a provider for a while after a connection failure.** A mail port that
  timed out (20 s) on every attempt made a 20-person digest take seven minutes.
  A wrong password or a rejected recipient is not a connection failure; do not
  silence those.
- The From address must match the authenticated mailbox, and set SPF, DKIM and
  DMARC before sending at volume.
- **One email per person per day is a unique key**, not an in-memory set:
  `digest:<user>:<date>`, inserted ignore-on-conflict.
- Drop a digest that is already late instead of sending it the next morning.
- Opt-in means the stored value is exactly `true`. Re-check it at send time.
- One-click unsubscribe with a signed token. Unsubscribing from one list leaves
  the others alone unless it is the generic link.
- Tag links with `utm_source=email` and a campaign, or a return visit from an
  email is invisible in analytics.
