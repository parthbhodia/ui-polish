# Verifying a polish pass

Most of these ten are layout and timing problems. A typecheck will not see a
nav overlapping at 900px, and a unit test will not see a skeleton flash. If you
have not driven a browser, you have not checked the work.

## Get the app running

Try in this order — the first one that works is fine.

**A static export** is the most stable target if the app builds to one. It has
no dev server to crash and no HMR to interfere:

```bash
npm run build            # produces out/ or dist/
npx serve out -l 4321
```

**A dev server** otherwise. If it dies at turn boundaries in your environment,
prefer the build-and-serve route.

**Environment variables** the app needs to boot at all (auth SDK keys, API
base) may have to be stubbed locally. Point them at unreachable local
addresses rather than real services — the UI still renders, and the failing
requests are visible in the console rather than hitting production.

> If you set a development auth bypass to reach signed-in surfaces, delete it
> the moment you are done, confirm it is gitignored, and confirm the deploy
> pipeline does not set it. Screenshots taken with a bypass show a signed-out
> user seeing signed-in UI — say so when sharing them, or you will send someone
> chasing a security bug that does not exist.

## Drive it

Playwright against the served build. Two things worth doing on every polish
pass:

**Check for console errors and horizontal overflow** at both a desktop and a
phone width. Filter out failures from the backend you stubbed, or the signal
drowns:

```js
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => {
  if (m.type() !== "error") return;
  if (/localhost:8765|Failed to load resource|net::ERR/.test(m.text())) return;  // stubbed backend
  errors.push(m.text());
});

const doc = await page.evaluate(() => ({ w: document.documentElement.scrollWidth, v: window.innerWidth }));
if (doc.w > doc.v + 1) fail(`horizontal document overflow: ${doc.w} > ${doc.v}`);
```

A scroll rail must scroll **inside itself**; if it widens the document, the CSS
is wrong.

**Sweep widths for overlapping controls.** `scripts/overlap_sweep.mjs` does
this: at each width it takes every visible interactive element in a container
and intersects their bounding boxes. Any intersection is a bug. This is the
check that finds header collisions, and it finds them at widths nobody thought
to open.

```bash
node scripts/overlap_sweep.mjs --url http://localhost:4321/ --selector ".site-header"
```

Include the exact breakpoint values and one pixel either side. Boundary bugs
(`min-width: 768px` and `max-width: 768px` both matching) only appear there.

**Mock the network when the UI needs data.** A feed with no rows tells you
nothing about the feed:

```js
await page.route("**/api/jobs/feed**", (r) =>
  r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(fixture) }));
```

## Prove the bug existed

The most important habit here. Before claiming a fix, run the same check
against the base branch and show it failing:

```bash
git stash -u
npm run build && node scripts/overlap_sweep.mjs --url ... --selector ...   # expect failures
git stash pop
npm run build && node scripts/overlap_sweep.mjs --url ... --selector ...   # expect clean
```

A check that passes on both branches proved nothing, and you will not notice
unless you look. This also gives you the before/after table that makes a pull
request reviewable.

## Photographing a loading state

Loading states are hard to catch because they are short. In order of
reliability:

1. **Hold the request open.** Route the call the state waits on and delay it:
   `await page.route("**/auth/v1/**", async (r) => { await sleep(15000); await r.abort(); })`.
   This is the only approach that reliably works, because it targets the actual
   condition rather than racing it.
2. **Delay the JS chunks** for a Suspense fallback — less reliable, since the
   prerendered HTML may render instead.
3. **Assert presence instead of photographing.** `waitForSelector` on the
   skeleton's `aria-label` proves it rendered even if you cannot get a frame.

Watch for a bypass that makes the state unreachable: an auth-development flag
often short-circuits the very branch you are trying to see. Build without it.

Two things worth checking once you can see it: that the blocks are
distinguishable from the page background (one contrast step usually is not
enough), and that it animates — a static grey rectangle reads as broken.

## Unit-test what layout cannot

jsdom has no layout engine, so box-intersection tests cannot live in the suite.
Test the **source conditions** that produce the layout instead:

```ts
it("keeps the centre nav in flow", () => {
  expect(navElement()).not.toMatch(/position:\s*["']absolute["']/);
});

it("hands off between nav and burger without a gap or an overlap", () => {
  expect(burgerUntil).toBeLessThan(desktopFrom);      // no double-render
  expect(desktopFrom - burgerUntil).toBeLessThan(1.5); // no dead zone
});
```

Then verify the test is worth having: **run it against the base branch and
confirm it fails.** A regression test that passes on the broken code is decoration.

## The gates

Run the project's own checks, and compare rather than assert:

```bash
npx tsc --noEmit
npx vitest run
npm run build
npx eslint <source dirs>     # compare the count against the base branch
```

Lint the source directories, not the repo root — linting build output produces
thousands of meaningless warnings from minified bundles.

## Report honestly

Say what you verified and how, and say plainly what you did not. Anything
needing a real signed-in session, a live backend, or a physical device is "not
verified" — and naming it is more useful than a summary that implies coverage
you do not have. If you could not observe something, say that too, along with
what you checked instead.

## Self-test for the sweep

`scripts/fixtures/` holds two bug classes in isolation, each with a fixed
twin — a header with the absolute-nav overlap (`.bar`), and a toolbar carrying
the dimension 13 + 17 pair: a locked height over wrapping contents, a title
with no `min-width: 0`, and 26px hit areas (`.toolbar`). Use them to confirm
the sweep works before hunting either in a real codebase:

```bash
npx serve scripts/fixtures -l 4325

# the overlap bug — collides at 700px
node scripts/overlap_sweep.mjs --url http://localhost:4325/broken.html \
  --selector ".bar" --widths 1440,1100,900,700     # → exit 1
node scripts/overlap_sweep.mjs --url http://localhost:4325/fixed.html \
  --selector ".bar" --widths 1440,1100,900,700     # → clean, exit 0

# the clipped-primary + tap-target pair — only exists at phone width
node scripts/overlap_sweep.mjs --url http://localhost:4325/broken.html \
  --selector ".toolbar" --widths 1440,768,390      # → exit 1, at 390 only
node scripts/overlap_sweep.mjs --url http://localhost:4325/fixed.html \
  --selector ".toolbar" --widths 1440,768,390      # → clean, exit 0
```

The broken toolbar reports nothing countable at 1440 and this at 390 — which
is the whole point of the phone-width set, and the reason a desktop screenshot
is not evidence for #13–#18:

```
 1440px  controls=  4  small-targets=4 (mouse width, not counted)
  390px  controls=  4  off-viewport=2 small-targets=4
         → Download PDF @ 265..370 [clipped by ancestor], Download PDF 105×26
```

Two behaviours of the sweep worth knowing before reading its output:

- **Small targets are reported at every width and only *counted* at or below
  `--touch-max` (default 640).** A 30px button at 1440 is a mouse target; the
  same button at 390 is a mis-tap. `--min-tap 0` switches the check off.
- **A control past the edge is only flagged when it is unreachable.** Anything
  inside a horizontally scrollable ancestor is fine by design — that is the
  fix for dimension 8, and flagging it would make the sweep useless on an app
  that had already done that work. What does get flagged is a control clipped
  by an ancestor that hides its overflow, because nothing can scroll to that.

If a broken fixture reports clean, the sweep is misconfigured — check the
`--selector` actually matches, and that the page finished loading.
