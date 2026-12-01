# Crawlers: who to let in, and how to turn the rest away cheaply

## What the traffic actually was

On the app this came from, one day of Vercel Firewall traffic: 106.9k requests,
96.5% bots. 98k came from **verified** bots that name themselves:

| Bot | Requests | What it is |
|---|---|---|
| GPTBot | 47k | OpenAI's training crawler |
| PerplexityBot | 16k | Perplexity's answer-engine index |
| ShapBot | 13k | Parallel Web Systems' index for a search API sold to AI agents |
| AhrefsBot | 12k | SEO tool index |
| Bingbot | 5.2k | search engine |

Plus about 6k from unnamed bots (headless Chrome, scrapers, HTTP libraries). The
one walking 20,000 job pages in id order at about 1.4 pages a second was ShapBot.

## Step 1: find out who it is

Do not guess from your own logs. If the site is on Vercel, Firewall → Traffic
lists the top bots and user agents for the last day. Your API's logs usually
show only your own frontend's servers as the client, because the pages are
rendered server-side.

## Step 2: decide who stays

| Keep | Turn away |
|---|---|
| Search engines: Googlebot, Bingbot, DuckDuckBot, YandexBot, Applebot | SEO tool indexes: AhrefsBot, SemrushBot, MJ12bot, DotBot, DataForSeoBot, BLEXBot |
| AI search that links its sources, if it sends visitors: OAI-SearchBot | AI training crawlers: GPTBot, CCBot, ClaudeBot, Bytespider, Amazonbot, meta-externalagent |
| Fetches a person asked for: ChatGPT-User, Perplexity-User, Claude-User | Search APIs sold to other software: ShapBot |
| Link previews: Slackbot, LinkedInBot, facebookexternalhit, Twitterbot | Anything sending heavy traffic and no visitors (PerplexityBot was blocked for this: 16k requests a day, very few visits) |

Scope the block to the pages that cost money (the per-item pages) unless you
want those bots off the whole site. Blocking AI training crawlers from your
marketing pages also keeps you out of what those models learn.

## Step 3: two layers, one list

Keep the names in one module that both layers read.

**robots.txt** asks honest crawlers to stay out. Every one of the turned-away
bots above reads it. ⚠️ **A crawler named in its own group ignores the `*`
group**, so repeat every `*` disallow in the named group:

```
User-Agent: *
Allow: /
Disallow: /api/

User-Agent: AhrefsBot
User-Agent: GPTBot
User-Agent: ShapBot
Allow: /
Disallow: /api/
Disallow: /jobs/
```

**A config redirect** catches a crawler that ignores robots.txt but still says
who it is. In Next, a `redirects()` rule with a `has` condition on the
`user-agent` header is applied in the host's routing layer before any function
runs, so a turned-away request costs one edge request and a few hundred bytes:

```ts
// next.config.ts
async redirects() {
  return [{
    source: "/jobs/:path*",           // :path* also matches /jobs itself
    has: [{ type: "header", key: "user-agent",
            value: ".*(AhrefsBot|GPTBot|ShapBot).*" }],
    destination: "/robots.txt",
    permanent: false,                 // a permanent redirect is cached by clients
  }];
}
```

⚠️ **Next wraps a `has` value in `^...$`**, so pad the pattern with `.*`.

⚠️ **Do not use middleware (`proxy.ts` in Next 16) for this.** It runs as a
function on every matched request, cached page hits included, on exactly the
path crawlers hit most.

## Step 4: bot protection at the host

Vercel: Firewall → Bot Management → Bot Protection: Challenge. It challenges
non-browser traffic and lets verified bots through.

⚠️ **It does not touch verified bots, which is most of the volume.** It stops
the unnamed scrapers only. The layers in step 3 are still needed for the named
ones.

The "AI Bots" managed rules apply to the whole site, and their grouping of a
given bot (is an answer-engine index a "crawler" or an "assistant"?) is the
host's, not yours. Turn a group on in log mode first and read what it catches.

## Step 5: test it

- Every blocked name, inside an ordinary user agent, is matched.
- None of the keep list's real user agents is matched. Write them out in full:
  "GPTBot" must not match "ChatGPT-User", "ClaudeBot" must not match
  "Claude-SearchBot", "ShapBot" must not match "Shap-User", "PerplexityBot" must
  not match "Perplexity-User".
- Run the redirect's condition through the framework's own matcher (Next:
  `matchHas` from `next/dist/shared/lib/router/utils/prepare-destination`), not
  a regex you wrote in the test.
- Build and serve the site, then request a page as a blocked bot, a search
  engine and a browser. Check the redirect status and that unblocked pages
  outside the covered path still answer to the blocked bot.

## What none of this does

- Stop a crawler that lies about its user agent. That needs verification by
  source address (the host's bot protection does this for verified bots).
- Bring the request count to zero. A turned-away request still reaches the edge;
  what it no longer does is render a page or call your API.
