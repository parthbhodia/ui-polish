# Access: who can reach what

## A route registry, checked at startup

Every route declares a gate (public, optional auth, signed in, admin, internal)
and, if it costs something, the metered action it counts against. The app
raises at import if any route is undeclared, so a new route cannot ship ungated.

What it caught on its first run: 6 routes that scoped data by a `user_id` taken
from the request with no token check (any user's scores for any id in the query
string), 9 unauthenticated LLM endpoints, and 4 separate quota counters that
disagreed with each other.

Resolve the caller once per request and memoize it, so the gate and the handler
cannot disagree about who is calling.

## One frontend API client

Every call goes through one helper that sets the base URL and attaches the
session token when there is one. With no session it sends **no** auth header (an
empty bearer reads as failed auth, not as a guest). It does not set
`Content-Type` (a file upload needs the browser's multipart boundary) and does
not parse the body (streaming endpoints need it raw). A test fails on a raw
`fetch` to the API.

Refusals carry a machine-readable remedy (`sign_in`, `upgrade`); the UI branches
on that, never on the message text.

## Postgres function grants

New functions are executable by `PUBLIC`, and `anon` and `authenticated` inherit
that. So:

```sql
revoke execute on function admin_stats() from anon, authenticated;  -- does nothing
```

```sql
revoke all on function admin_stats() from public, anon, authenticated;
grant execute on function admin_stats() to service_role;
```

Verify, do not assume:

```sql
select has_function_privilege('anon', 'admin_stats()', 'execute');  -- must be false
```

Three "admin-only" functions, one of them `security definer` and reading the
users table, were callable by anyone until this was checked.

## Row-level security

- RLS on every table.
- A table only the backend writes: RLS on, **zero** policies, written with the
  service role. Default table grants to `anon` exist, but with RLS on and no
  policy they read nothing.
- Never add a client-callable function that returns a secret token (a
  confirmation token, a signed link). Write those from the backend.

## Signed URLs are passwords

A storage signed URL is a bearer credential in a query string: whoever holds the
string can read the file, with no login, until it expires. One opened in a new
tab sits in the address bar one copy-paste from leaving the product, and a
résumé link reached a group chat that way. Download through the authenticated
client and hand the browser a `blob:` URL, which means nothing anywhere else.

## Fail open or fail closed: decide by what the check is for

- A cost counter (a daily quota) fails **open**: a counter outage must not lock
  out paying users.
- A requirement ("you need an account for this") fails **closed**. When a rule
  changed from a per-IP quota to "sign in first", the old fail-open path for a
  missing IP address would have handed out free use to anyone who stripped the
  header.
- Re-read every fail-open the day its rule changes meaning.

## Public endpoints that send email

- Answer the same way whether the address is new, pending, confirmed or opted
  out; anything else tells strangers who your subscribers are.
- A cooldown per address, or the endpoint is an email-bombing tool.
- An opt-out is sticky: confirming an old link must not undo it.

## Secrets

Never in chat, in tracked files, in commit messages or in logs. A key pasted in
chat is compromised: rotate it. Hold secrets in the host's variables or a
secret store the session cannot read back.
