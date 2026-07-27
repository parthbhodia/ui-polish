# Implementation patterns

One section per upgrade. Each gives the reasoning first, then a working
implementation to adapt. The code is React/TypeScript because that is where
these problems cluster, but every pattern here is about behaviour, not about a
framework — port the idea, not the syntax.

## Contents

1. [Skeletons instead of spinners](#1-skeletons-instead-of-spinners)
2. [Caching that kills reload lag](#2-caching-that-kills-reload-lag)
3. [Optimistic rendering](#3-optimistic-rendering)
4. [Icon button tooltips](#4-icon-button-tooltips)
5. [Polished finish](#5-polished-finish)
6. [Eliminating re-renders](#6-eliminating-re-renders)
7. [Removing performance-killing animations](#7-removing-performance-killing-animations)
8. [Mobile horizontal scroll](#8-mobile-horizontal-scroll)
9. [Prefetch on user intent](#9-prefetch-on-user-intent)
10. [Standardized typography](#10-standardized-typography)
11. [Scroll position survives a navigation](#11-scroll-position-survives-a-navigation)
12. [Copy that reads machine-written](#12-copy-that-reads-machine-written)
13. [The primary action leaves the viewport](#13-the-primary-action-leaves-the-viewport)
14. [A preview that scales but still clips](#14-a-preview-that-scales-but-still-clips)
15. [One breakpoint for "not desktop"](#15-one-breakpoint-for-not-desktop)
16. [Emoji standing in for an icon set](#16-emoji-standing-in-for-an-icon-set)
17. [Hit areas you can actually tap](#17-hit-areas-you-can-actually-tap)
18. [Every button is the same button](#18-every-button-is-the-same-button)

Sections 13–18 are the phone-width set. They share one root cause worth naming
up front: a layout authored at whatever width the developer happened to be
working at, then given a single escape hatch — `flex-wrap`, one breakpoint, a
`min` scale — that stops it visibly crashing at other widths without making it
usable there. Each section below is one shape of that.

---

## 1. Skeletons instead of spinners

A spinner says "something is happening". A skeleton says "here is what is about
to appear, and where" — so the layout arrives before the data and nothing jumps
when it lands. That difference is most of the perceived-quality gap.

**Where skeletons belong:** any load that owns a region of the page — a view,
a panel, a list, a card grid. The highest-value one is almost always the app's
own boot state, because every single session sees it.

**Where spinners are still correct:** inside a button during a submit (the
shape is already on screen), and next to an explanatory line during a genuinely
long operation ("Scoring this job against your résumé…" beside a skeleton is
better than either alone). Do not replace those.

Trace the real layout. A generic grey box is barely better than a spinner; a
skeleton with the sidebar rail, the heading, the KPI row, and three content
blocks in the right proportions is what stops the reflow.

```tsx
export default function AppShellSkeleton() {
  const block = (style: React.CSSProperties): React.CSSProperties => ({
    // One contrast step above the page background is usually too subtle to
    // register — it reads as an empty screen. Go two.
    background: "var(--surface3)",
    borderRadius: 8,
    // A slow pulse is what separates "loading" from "broken".
    animation: "pulse-bg 1.6s ease-in-out infinite",
    ...style,
  });
  return (
    <div role="status" aria-busy="true" aria-label="Loading" style={{ minHeight: "100vh", display: "flex" }}>
      {/* Hide the rail below the breakpoint where the real sidebar is
          off-canvas — tracing a column that never arrives is worse than
          tracing nothing. */}
      <div className="skel-rail" style={{ width: 232, flexShrink: 0, padding: "18px 14px", display: "flex", flexDirection: "column", gap: 10 }}>
        <div style={block({ height: 26, width: 128, marginBottom: 12 })} />
        {Array.from({ length: 6 }).map((_, i) => <div key={i} style={block({ height: 32, opacity: 0.7 })} />)}
      </div>
      <div style={{ flex: 1, padding: "22px 24px", display: "flex", flexDirection: "column", gap: 18 }}>
        <div style={block({ height: 30, width: 220 })} />
        <div style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))" }}>
          {Array.from({ length: 4 }).map((_, i) => <div key={i} style={block({ height: 84 })} />)}
        </div>
        {Array.from({ length: 3 }).map((_, i) => <div key={i} style={block({ height: 92, opacity: 0.85 })} />)}
      </div>
      <span className="sr-only">Loading</span>
    </div>
  );
}
```

Wrap skeleton regions in `role="status"` with one `sr-only` label, so a screen
reader announces the load once rather than reading a wall of empty boxes.

---

## 2. Caching that kills reload lag

### Find the unmount seam first

The bug is almost never "the fetch is slow". It is that the component holding
the data gets **unmounted** on navigation, so returning to a view means a blank
pane and a cold refetch. Look for a router that swaps whole views on a param
change. Once you have found that seam, the fix is to hold data *above* it.

You may find the codebase has already grown two or three ad-hoc module-level
caches for individual surfaces. That is the same instinct, unshared — replacing
them with one primitive is part of the work.

### The primitive

```ts
type Entry<T> = { data: T; at: number };
const store = new Map<string, Entry<unknown>>();

export const DEFAULT_TTL_MS = 60_000;

export function readCache<T>(key: string, ttlMs = DEFAULT_TTL_MS) {
  const hit = store.get(key) as Entry<T> | undefined;
  if (!hit) return null;
  // Past the TTL the entry is still returned — it paints instantly while a
  // refresh runs behind it. That is the whole point of stale-while-revalidate.
  return { data: hit.data, stale: Date.now() - hit.at > ttlMs };
}

export function writeCache<T>(key: string, data: T) {
  store.set(key, { data, at: Date.now() });
}

export function invalidateCache(keyOrPrefix?: string, { prefix = false } = {}) {
  if (keyOrPrefix == null) return store.clear();
  if (!prefix) return void store.delete(keyOrPrefix);
  for (const k of Array.from(store.keys())) if (k.startsWith(keyOrPrefix)) store.delete(k);
}

/** Patch a cached value in place — for optimistic updates. No-op if absent. */
export function updateCache<T>(key: string, updater: (prev: T) => T) {
  const hit = store.get(key) as Entry<T> | undefined;
  if (!hit) return;
  // Deliberately keeps the original timestamp: an optimistic patch is not
  // evidence of freshness, so the next mount still revalidates.
  store.set(key, { data: updater(hit.data), at: hit.at });
}
```

### Consuming it

The rule that matters most: **a failed background refresh must keep the painted
data.** Only a cold failure — nothing on screen — is allowed to show an error.
Swapping good data for an error card because a refresh blipped is worse than
the staleness it was avoiding.

```ts
const [state, setState] = useState(() => {
  const hit = readCache<Payload>(KEY, TTL);
  return hit ? { status: "ready", ...hit.data } : { status: "loading" };
});

const load = useCallback(async (quiet = false) => {
  if (!quiet) setState((p) => (p.status === "ready" ? p : { status: "loading" }));
  try {
    const data = await fetchIt();
    writeCache(KEY, data);
    setState({ status: "ready", ...data });
  } catch (e) {
    setState((prev) => prev.status === "ready" ? prev : { status: "error", message: String(e) });
  }
}, []);

useEffect(() => { void load(readCache(KEY, TTL) != null); }, [load]);
```

### Per-account safety

A cache above the tree outlives the fetch that filled it, which means it can
outlive the session. Two rules:

```ts
// Stamp the owner wherever a user switch is possible, and drop a mismatch.
type Cached = { userId: string; rows: Row[] };
const cached = readCache<Cached>(KEY, TTL);
if (cached && cached.data.userId !== session.user.id) invalidateCache(KEY);

// And clear everything on the way out, before the session disappears.
export async function signOut() {
  invalidateCache();
  await auth.signOut();
  window.location.assign("/");
}
```

### Cache the request, not just the view

If three code paths need the same payload — a detail pane, an action button, a
secondary flow — cache at the fetch function so they share one request, and
expose a `prefetch` and an `invalidate` beside it. Pick a TTL from what the
payload contains: something carrying a score a user can change deserves a short
one plus an explicit invalidation at the point of change.

```ts
export async function fetchDetail(id: string, { force = false } = {}) {
  if (!force) {
    const hit = readCache<Detail>(KEY(id), TTL);
    if (hit && !hit.stale) return hit.data;
  }
  const detail = await request(id);
  writeCache(KEY(id), detail);
  return detail;
}

/** Warm it without rendering. Best-effort — a failed prefetch is a no-op. */
export function prefetchDetail(id: string) {
  const hit = readCache<Detail>(KEY(id), TTL);
  if (hit && !hit.stale) return;
  void fetchDetail(id).catch(() => {});
}

/** Read without fetching — for seeding initial state so a warmed view opens
 *  straight into content instead of flashing a skeleton over data we hold. */
export function peekDetail(id: string) {
  const hit = readCache<Detail>(KEY(id), TTL);
  return hit && !hit.stale ? hit.data : null;
}
```

### Also: look for sequential awaits

While you are in the loading code, check whether independent fetches are being
awaited one after another. Four sequential round-trips before first paint is a
common accident and `Promise.allSettled` fixes it outright.

---

## 3. Optimistic rendering

Apply the change locally, fire the request, roll back if it fails. The part
teams get wrong is scope: if a cache holds the pre-mutation value and the
optimistic update only touches component state, then leaving the view and
coming back **resurrects the row the user just changed**. Every optimistic path
must write through to the cache.

```ts
const commit = useCallback((rows: Row[]) => {
  setState({ status: "ready", rows });
  updateCache<Cached>(KEY, (prev) => ({ ...prev, rows }));
}, []);

const setStatus = useCallback(async (id: string, status: Status) => {
  const prev = state.rows;
  commit(prev.map((r) => (r.id === id ? { ...r, status } : r)));
  try {
    const resp = await patch(id, { status });
    if (!resp.ok) throw new Error(String(resp.status));
  } catch {
    commit(prev); // rollback, cache included
  }
}, [state, commit]);
```

Optimism is for changes you can predict. Do not fake a value the server
computes — a score, a generated id, a derived total. Show the change you know
about and let the computed part arrive.

---

## 4. Icon button tooltips

The native `title` attribute waits about a second, renders in the OS style,
never appears on keyboard focus, and is invisible on touch. An icon-only
control relying on it is effectively unlabelled for a lot of people.

Two components cover every case. A wrapper that adds a tooltip to an existing
element without restyling it — important, because most icon buttons in a real
codebase have bespoke styles you do not want to rewrite:

```tsx
export function Tip({ label, children, side = "top" }: {
  label: string;
  children: React.ReactElement<React.HTMLAttributes<HTMLElement>>;
  side?: "top" | "bottom" | "left" | "right";
}) {
  const child = React.cloneElement(children, {
    "aria-label": children.props["aria-label"] ?? label,
    title: undefined, // the tooltip replaces the native popup; both would show
  } as React.HTMLAttributes<HTMLElement>);
  return (
    <Tooltip>
      <TooltipTrigger render={child} />
      <TooltipContent side={side}>{label}</TooltipContent>
    </Tooltip>
  );
}
```

…and an `IconButton` for new code, where `label` is required so an unlabelled
icon button cannot be written in the first place.

Two things to check: the tooltip library usually needs a **provider** mounted
above the tree, so anything rendered outside it must keep `title`; and the
label should say what the button *does* ("Remove analysis"), not what it is.

---

## 5. Polished finish

The catch-all. What actually shows up in practice:

- **Contrast on tinted text.** Green-on-green-tint chips that pass in dark mode
  often fail in light. Give tinted text its own ink token per theme.
- **Empty states that explain.** "No results" versus "No openings in this
  window — try a wider posting-age filter."
- **Honest labels.** If a number is an estimate, mark it estimated. If a chart
  shows ingestion volume rather than demand, say so on the chart.
- **Consistent affordance.** The same action should look the same everywhere.
- **No layout jump.** Reserve space for anything that arrives late.

This is the pass where you look at the screen rather than the code.

---

## 6. Eliminating re-renders

Find the hot list: a parent that re-renders often (a search box, filter
toggles, a polling timer) rendering many children, especially children that
mount something expensive like a remote image.

The usual shape of the bug is an inline `renderRow` closure inside the parent —
a new function identity every render, so every row re-renders on every
keystroke. Lift it to a memoized component with primitive props:

```tsx
const JobCard = memo(function JobCard({ job, selected, onOpen, onIntent }: Props) {
  /* … */
});
```

**Memoization only holds if the props are stable.** Check before you claim a
win: every callback must be `useCallback`-wrapped with stable dependencies, and
prefer passing `selected: boolean` over an object the parent rebuilds each time.
A memo fed a fresh object literal does nothing but add overhead.

Skip this where the list is short or the parent rarely re-renders. Memo has a
cost and most components do not need it.

---

## 7. Removing performance-killing animations

Three specific things, all cheap to fix:

**`transition: all`.** It animates every animatable property, including layout
ones. Name the properties you actually change:

```css
/* was: transition: all 0.15s */
transition: background-color 0.15s, border-color 0.15s, color 0.15s,
            box-shadow 0.15s, transform 0.15s, opacity 0.15s;
```

**A reduced-motion guard that does not actually stop animations.** The common
snippet sets durations to `0.01ms` but leaves `animation-iteration-count`
alone — so an `infinite` animation restarts every 0.01ms and pins a core. It
looks stopped and costs more than before:

```css
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    transition-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;  /* the line that ends it */
    scroll-behavior: auto !important;
  }
}
```

**Animating layout properties.** `width`, `height`, `top`, `margin` all trigger
layout on every frame. Use `transform` and `opacity`, which the compositor can
handle on its own.

---

## 8. Mobile horizontal scroll

A row of filter chips that `flex-wrap`s becomes three or four stacked rows on a
phone and pushes the content below the fold. Every mobile app solves this the
same way — one swipeable line — and it is a few lines of CSS:

```css
@media (max-width: 768px) {
  .scroll-rail {
    flex-wrap: nowrap !important;
    overflow-x: auto;
    scrollbar-width: none;
    -webkit-overflow-scrolling: touch;
    overscroll-behavior-x: contain;
    scroll-snap-type: x proximity;
    /* Bleed to the viewport edge so the last chip is visibly cut off — that
       is the affordance telling the user there is more to swipe. */
    margin-inline: -16px;
    padding-inline: 16px;
  }
  .scroll-rail > * { flex: 0 0 auto; scroll-snap-align: start; }
  /* `margin-left: auto` on a trailing group collapses a nowrap scroller. */
  .scroll-rail > .rail-end { margin-left: 0 !important; }
}
.scroll-rail::-webkit-scrollbar { height: 0; }
```

**Precondition:** any menu the row opens must be portalled to `<body>`. An
in-flow dropdown gets clipped by `overflow-x`, which turns one bug into another.

While you are here, check the header. A common companion bug is a centre nav
positioned `absolute; left: 0; right: 0` — out of the flex row entirely, so it
centres on the viewport while the logo and buttons lay out underneath it and
the two groups overlap at middling widths. No breakpoint fixes that; the nav
has to come back into flow (`flex: 1 1 auto`). Check breakpoint boundaries too:
`min-width: 768px` and `max-width: 768px` both match at exactly 768px, which
renders the desktop nav *and* the hamburger. Use `max-width: 767.98px`.

---

## 9. Prefetch on user intent

Pointer-over, focus, and touch-start all precede a click by a few hundred
milliseconds. That is enough to have the payload in memory by the time the
click lands. Be conservative — a hover scrub down a list of fifty cards must
not fan out fifty requests:

```ts
export function usePrefetchOnIntent({ delayMs = 90 } = {}) {
  const fired = useRef(new Set<string>());
  const timers = useRef(new Map<string, ReturnType<typeof setTimeout>>());

  useEffect(() => {
    const pending = timers.current;
    return () => { pending.forEach(clearTimeout); pending.clear(); };
  }, []);

  const arm = useCallback((key: string, run: () => void | Promise<unknown>) => {
    if (fired.current.has(key) || timers.current.has(key)) return;
    const t = setTimeout(() => {
      timers.current.delete(key);
      fired.current.add(key);
      void Promise.resolve(run()).catch(() => {});  // best-effort, always
    }, delayMs);
    timers.current.set(key, t);
  }, [delayMs]);

  return useCallback((key: string, run: () => void | Promise<unknown>) => ({
    onPointerEnter: () => arm(key, run),
    onPointerLeave: () => cancel(key),
    onFocus: () => arm(key, run),
    onTouchStart: () => arm(key, run),
  }), [arm, cancel]);
}
```

Prefetching only pays off if the result is **cached** — otherwise the click
refetches and you have doubled the requests for nothing. Pair this with §2, and
seed initial render state from the cache (`peek`) so the warmed view opens
straight into content instead of flashing a skeleton over data you hold.

For route navigation, check the router first. Some (Next.js App Router) already
prefetch on hover; adding your own would duplicate it.

---

## 10. Standardized typography

Fast-built apps accumulate an enormous font-size vocabulary — thirty distinct
values including half-pixel steps like 12.5 and 13.5 that no design intends.
The inconsistency is what reads as unfinished.

**Define one ladder, in both languages.** Apps that style with inline objects
need it in code; stylesheets need custom properties. Two definitions of the
same numbers drift, so pin them together with a test.

```ts
export const FS = {
  micro: 10, caption: 11, small: 12, body: 13, bodyLg: 14,
  subhead: 16, title: 18, h3: 20, h2: 24, h1: 30,
  display: 36, displayLg: 48,
} as const;
```

**Then snap the strays.** Use `scripts/snap_font_sizes.py`. Rounding ties
upward keeps text from shrinking, and a half-pixel move is imperceptible — this
is a large diff with essentially no visual delta, which is exactly why it is
safe to do mechanically.

**The exemption that matters.** Any surface whose CSS drives a generated
document — a résumé preview, an invoice, anything exported through headless
Chromium — owns its sizes as *print metrics*. A 0.5px change there repaginates
the output. Pass those files to `--exclude`, and pin the list:

```ts
it("keeps the type-scale cleanup from regressing", () => {
  const offenders = walkSourceFiles().filter(hasFractionalFontSize);
  expect(offenders).toEqual(PRINT_METRIC_FILES); // exact — not a subset
});
```

An exact-match assertion is deliberate: it fails both when a new stray appears
*and* when someone adds a file to the exemption list without thinking, which is
how these lists quietly grow until they mean nothing.

Leave legacy tokens in place rather than remapping them in the same pass. Mark
them legacy, point new code at the ladder, and migrate separately — otherwise
the typography change stops being visually neutral and becomes unreviewable.

---

## 11. Scroll position survives a navigation

The symptom is unmistakable once you know it: a wizard with **Back** and
**Next** pinned to the bottom, so by the time you click Next you are already
scrolled to the end — and step 6 opens at *its* end, past everything it wanted
to tell you. Same bug for tab switches, route changes, and modals that reuse a
scroller.

It happens because the scroll offset belongs to the DOM container, not to the
view rendered inside it. Swapping children leaves the offset untouched.

Reset it where the view changes:

```tsx
const scrollRef = useRef<HTMLDivElement | null>(null);

// A step change swaps the whole panel body. Without this the reader lands in
// the middle of the new step at whatever offset the previous one was left at.
useEffect(() => {
  scrollRef.current?.scrollTo({ top: 0 });
}, [activeStep]);
```

**Instant, not smooth.** This is an arrival at a new view, not a move to a
target within the current one. Smooth-scrolling a long distance reads as lag,
and on a slow device the user starts reading mid-flight.

**Find the right container.** Apps with their own scroll pane must reset *that*
element; `window.scrollTo` does nothing when the document itself never scrolls.
Look for the nearest ancestor with `overflow-y: auto`.

**Where else it bites:** opening a modal whose body was previously scrolled;
returning to a list via browser Back (there you usually want the *opposite* —
restore, not reset); switching tabs inside a settings page.

Testable in jsdom, unlike most layout work, because you are asserting a call
rather than a rendered position:

```tsx
const scroller = container.querySelector('[style*="overflow-y: auto"]');
scroller.scrollTo = vi.fn();
rerender(<Panel activeStep={2} />);
expect(scroller.scrollTo).toHaveBeenCalledWith({ top: 0 });
```

jsdom implements neither `scrollTo` nor `scrollIntoView` on `Element`, so stub
both in test setup first. Components typically call them inside a `setTimeout`,
which means a missing method throws *after* the test body resolved — an
unattributable failure that looks like flake.

---

## 12. Copy that reads machine-written

Users cannot articulate it, but they clock it: the spaced em dash. One or two
is a writing style. Thirty across the product is a fingerprint, and on a page
selling AI-assisted work it costs exactly the credibility you are charging for.

The tells, in rough order of how loudly they signal:

| Tell | Example |
|---|---|
| Spaced em dash as an all-purpose connector | `Upload your résumé — we do the rest` |
| "seamlessly", "effortlessly", "unlock the power of" | `seamlessly integrates with` |
| Rule-of-three everywhere | `fast, simple, and reliable` |
| Hedging preamble | `It's worth noting that…` |

**Scope it to what the user reads.** Comments carry the same dashes and are
invisible to users; sweeping them turns a reviewable diff into noise. Strip
comments, then look at strings and JSX text.

**Two uses are legitimate and must survive:** a bare `—` standing in for an
empty value (`company || "—"`), and en dashes inside ranges (`2022 – 2024`,
`p25–p75`).

**Rewrite, do not substitute.** ` — ` → ` - ` swaps one tell for a worse one.
Each dash resolves to a different mark depending on the sentence:

```
Upload your résumé — we do the rest      →  Upload your résumé. We do the rest.
Only add skills — you can back them up   →  Only add skills you can back up.
Saved to My Résumés — 3 versions         →  Saved to My Résumés (3 versions)
Fix applied — re-check to confirm        →  Fix applied. Re-check to confirm.
```

**Then pin it**, or it returns one string at a time as new features land. Same
exact-match shape as the type-scale guard in #10:

```ts
it("keeps em dashes out of user-facing copy", () => {
  const offenders = walkSourceFiles()
    .map((f) => [f, countProseDashes(stripComments(read(f)))])
    .filter(([, n]) => n > 0);
  expect(offenders).toEqual([]); // or an explicit, justified exemption list
});
```

Write the rule into the repo's agent instructions too. The test catches it; the
written rule stops the next contributor — human or model — from generating it
in the first place.

---

## 13. The primary action leaves the viewport

A toolbar gets authored at the width you are developing at, and it fits, so
nothing looks wrong. At 390px six controls do not fit. `flex-wrap: wrap` is
usually already on the row, so instead of failing loudly the row silently wraps
into a second and third line that a fixed-height bar cannot show — and an
`overflow: hidden` somewhere up the tree crops the rest without a scrollbar or
an error. The control that goes is whichever is last in DOM order, which by
convention is the primary. The screen still renders. The user simply cannot
export.

**Find it before you fix it.** Two greps:

```bash
# Bars that lock a height while allowing wrap — the combination is the bug
rg -n 'height:\s*\d+' --glob '*.tsx' | rg -i 'bar|header|toolbar'
# Does the responsive flag reach the whole file, or one region of it?
rg -c 'isMobile|isNarrow|\bnarrow\b' src/components/BigComponent.tsx
```

A count of `1` on the second grep in a large component is the tell: one region
was made responsive and everything above it is still desktop-only.

**The fix.** Decide what the screen is *for*, keep exactly that visible, and
put the rest behind an overflow control.

```tsx
const { isPhone } = useBreakpoints();          // see #15 — named, shared

<header
  style={{
    display: "flex",
    alignItems: "center",
    gap: 8,
    // minHeight, never height: a bar that is allowed to wrap must be
    // allowed to grow, or wrapping just hides the overflow.
    minHeight: 52,
    padding: isPhone ? "8px 12px" : "0 20px",
  }}
>
  {/* Let the title shrink instead of pushing the actions off the edge. */}
  <h1 style={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis",
               whiteSpace: "nowrap", flex: 1 }}>
    {title}
  </h1>

  {isPhone ? (
    <>
      <Button variant="primary" onClick={onExport}>Download</Button>
      <OverflowMenu label="More actions">
        <MenuItem onSelect={onLoadExample}>Load example</MenuItem>
        <MenuItem onSelect={onImport}>Import</MenuItem>
        <MenuItem onSelect={onSave}>Save</MenuItem>
      </OverflowMenu>
    </>
  ) : (
    <>
      <Button variant="ghost" onClick={onLoadExample}>Load example</Button>
      <Button variant="ghost" onClick={onImport}>Import</Button>
      <Button variant="secondary" onClick={onSave}>Save</Button>
      <Button variant="primary" onClick={onExport}>Download</Button>
    </>
  )}
</header>
```

Three rules that keep it fixed:

- **`minHeight`, never `height`,** on any row that can wrap.
- **The primary action never goes in the overflow menu.** If only one control
  can survive the width, it is that one.
- **A flexible title needs `minWidth: 0`.** Flex items refuse to shrink below
  their content by default, so a long title pushes siblings out of the box
  rather than truncating — this is why headers "wrap for no reason" at medium
  widths.

Then pin it. The sweep in `scripts/overlap_sweep.mjs` asserts that no
interactive control's box escapes the viewport at any width it walks, which is
this bug stated as a check.

---

## 14. A preview that scales but still clips

Anything that renders a fixed-size artifact — a document page, a canvas, a
chart with a minimum width, an embedded 8.5in résumé — needs to be scaled down
to fit a narrow pane. The obvious implementation clips anyway, and the reason
is a property of `transform` that is easy to have never needed to know.

**`transform: scale()` changes what is painted, not the layout box.** The
element still occupies its natural width in layout. So this:

```tsx
// The bug, in full
<div style={{ overflowX: "auto", display: "flex", justifyContent: "center" }}>
  <div style={{ minWidth: 816, transform: `scale(${scale})`, transformOrigin: "top center" }}>
    <Document />
  </div>
</div>
```

…puts an 816px-wide box inside a 334px scroll container. Flexbox centring
overflows it equally in both directions, and **overflow past the leading edge
cannot be scrolled to** — so the left of the document is not merely off-screen,
it is unreachable. Meanwhile the paint is scaled, so nothing looks obviously
broken; it just looks cropped.

Compounding it, the scale factor usually carries a hardcoded floor that was
tuned on whatever device the author had open:

```ts
setScale(Math.max(0.55, Math.min(1, (paneWidth - GUTTER) / NATURAL_WIDTH)));
//               ^^^^ fine on a tablet, guarantees clipping on a phone
```

At 390px the computed fit is around 0.40 and the floor overrides it back up to
0.55 — the code measures correctly and then discards the measurement.

**Fix A — `zoom`, when the preview is static.** `zoom` reflows real layout, so
the box genuinely shrinks and every containment problem disappears with it.

```tsx
<div style={{ zoom: scale }}>
  <Document />
</div>
```

Now standard across the major engines (Firefox shipped it in 126). Two caveats:
it compounds through nesting, and coordinates read back from
`getBoundingClientRect()` are in zoomed pixels — so avoid it where you are
doing hit-testing or measuring, and prefer it where you are only displaying.

**Fix B — scale, but size the wrapper.** Portable, works anywhere:

```tsx
<div style={{ width: NATURAL_W * scale, height: NATURAL_H * scale, overflow: "hidden" }}>
  <div style={{
    width: NATURAL_W,
    transform: `scale(${scale})`,
    // top LEFT, not top center: with a centred origin the scaled content is
    // offset by (W - W*scale)/2 and the wrapper has to compensate for it.
    transformOrigin: "top left",
  }}>
    <Document />
  </div>
</div>
```

**And derive the floor instead of pinning it.** If you want one at all:

```ts
const MIN_SCALE = (NARROWEST_SUPPORTED_VIEWPORT - GUTTER) / NATURAL_W;
```

Usually you want no floor. A small but complete preview is more useful than a
large clipped one, and if the user needs to read it, give them a zoom control
or a full-screen view rather than deciding for them that 0.55 is legible.

---

## 15. One breakpoint for "not desktop"

One threshold — `width < 880` — collapses tablet and phone into a single
layout, and the layout that gets written is the tablet one, because that is
the case the author was thinking about when the desktop version stopped
fitting.

The two are not the same problem. A 56px vertical icon rail is 6.8% of an 820px
tablet and **14% of a 390px phone**, spent permanently on three buttons. A
drawer sliding over the content is a good tablet affordance and a bad phone
one, because on a phone the drawer *is* the screen — so you have built a modal,
and made the default state the read-only view sitting behind it. That is how an
editor ends up opening on a preview the user cannot type into.

**Name both thresholds, in one place:**

```ts
// breakpoints.ts — the numbers live here, not inline in a component
export const BP = { phone: 640, tablet: 1024 } as const;

export function useBreakpoints() {
  const [w, setW] = useState(() =>
    typeof window === "undefined" ? BP.tablet + 1 : window.innerWidth);
  useEffect(() => {
    const on = () => setW(window.innerWidth);
    window.addEventListener("resize", on, { passive: true });
    return () => window.removeEventListener("resize", on);
  }, []);
  return { isPhone: w < BP.phone, isTablet: w >= BP.phone && w < BP.tablet, width: w };
}
```

Measuring the container rather than the window (a `ResizeObserver` on the
component root) is better still when a collapsible app sidebar can change the
space available without the viewport changing. The point stands either way:
**two names, one definition.**

Then give each its own layout:

| | phone | tablet | desktop |
|---|---|---|---|
| mode switcher | horizontal segmented control under the app bar | vertical icon rail | vertical rail or full sidebar |
| editor | the default surface, full width | drawer over the preview | side-by-side, always visible |
| preview | a toggle, or a full-screen sheet | the background surface | the other half |

The general rule worth carrying: **on a phone the default view is the one where
the user does work, not the one where they admire it.** If the first paint is
read-only, the phone layout is wrong regardless of how it was reached.

---

## 16. Emoji standing in for an icon set

`📝 🎨 🔍` in a tab bar is the single most reliable tell that an interface was
scaffolded rather than designed, and it is the cheapest of all of these to fix.

It is not a taste argument. Emoji are a separate color font, so they:

- **cannot inherit `currentColor`** — an active tab cannot tint its icon, so
  the icon stays the same in every state while the label changes,
- **cannot match a stroke weight**, so they sit next to 1.5px stroked icons at
  a visual weight nothing else in the UI has,
- **render differently per platform** — your Apple-emoji screenshot is not what
  a Windows or Android user sees,
- **do not share a text baseline or optical size**, which is why they always
  need a one-off `fontSize` nudge to look centred.

Emoji in *content* are fine and often right: a reaction, a message body, text a
user typed. The rule is about chrome — nav, tabs, section headers, buttons.

**Fix: one icon module, one stroke weight, `currentColor`.**

```tsx
// icons.tsx — every glyph the chrome uses, defined once
const base = {
  width: 20, height: 20, viewBox: "0 0 24 24", fill: "none",
  stroke: "currentColor", strokeWidth: 1.5,
  strokeLinecap: "round", strokeLinejoin: "round",
  "aria-hidden": true,                 // the label belongs on the button (#4)
} as const;

export const IconContent = (p: SVGProps<SVGSVGElement>) => (
  <svg {...base} {...p}><path d="M4 4h10l6 6v10H4z" /><path d="M14 4v6h6" /></svg>
);
export const IconDesign = (p: SVGProps<SVGSVGElement>) => (
  <svg {...base} {...p}><circle cx="12" cy="12" r="8" /><circle cx="12" cy="8" r="1.5" /></svg>
);
```

Consistency matters more than artistry here. One viewBox, one stroke width, one
corner radius across the set will read as designed even if each individual
glyph is plain. A mixed set of beautiful icons will not.

If you are pulling from an icon library rather than drawing them, still
re-export through a module like this — it is where you enforce the single size
and weight, and it is what makes swapping the library later a one-file change.

**Detecting it:** match extended-pictographic characters in JSX attributes and
element text, and exclude anything that is obviously user content or test
fixture data. `scripts/ui_audit.py` does this as dimension 16 and reports the
distinct glyphs it found, because seeing the actual list is what makes the
problem land.

---

## 17. Hit areas you can actually tap

`padding: "5px 11px"` at `fontSize: 12` produces a control about 26px tall. It
is comfortable with a mouse and unreliable with a thumb, and that difference
never shows up in development because development happens with a mouse.

The numbers are not stylistic preference — they come from the size of a
fingertip:

- **44 × 44 CSS px** minimum for anything tappable (Apple HIG). Material
  Design says 48; either is defensible, neither is 26.
- **8px of separation** between adjacent targets. Two 44px targets sharing an
  edge still produce mis-taps.
- **10px absolute floor for chrome text**, and only for dense meta. An 8px
  label is not small type, it is unreadable type — if the space genuinely will
  not fit a readable label, the answer is fewer items, not smaller text.

**Fix without changing the design.** When the visual really must stay compact,
expand the hit area rather than the box:

```css
.icon-btn {
  position: relative;
  /* the visual stays whatever it was */
}
.icon-btn::after {
  content: "";
  position: absolute;
  top: 50%; left: 50%;
  width: 44px; height: 44px;
  transform: translate(-50%, -50%);
  /* invisible, but it is what the finger hits */
}
```

Most of the time you should just pad it. A phone has the vertical room; the
compactness was inherited from a desktop toolbar where it made sense.

**This cannot be unit-tested** — jsdom has no layout engine, so every box comes
back 0×0. It belongs in the browser sweep, which measures real boxes at real
widths; `scripts/overlap_sweep.mjs` reports every control under the minimum
along with its measured size.

---

## 18. Every button is the same button

Six controls in a row, all the same neutral outline pill, all the same weight.
Nothing is emphasised, so the user reads all six labels every time to find the
one they want — and if one of them *is* the accent, it is often the one that
got pushed off the edge in #13.

This one is worth understanding as a class, because it is the clearest case of
what generated UI actually gets wrong. "Make a button" has an obvious answer.
"Which of these six matters most on this screen?" does not — it depends on what
the screen is for, which is context the generator did not have. So every
control comes out neutral, and the missing thing is a *decision*, not a
component.

**Fix: rank them, once, and let variants carry it.**

```tsx
<Button variant="primary">Download PDF</Button>  {/* the reason this screen exists */}
<Button variant="secondary">Save</Button>        {/* frequent, not the point */}
<Button variant="ghost">Load example</Button>    {/* occasional */}
<button className="link-btn">Reset</button>      {/* escape hatch, rarely wanted */}
```

The rules that make it hold:

- **One primary per screen** — per region at most. Two primaries is the same as
  none.
- **Destructive is its own variant, and never the primary.** Delete should be
  reachable and never the loudest thing on the screen.
- **Put the variants in the component, not at the call site.** If the hierarchy
  is expressed as inline styles, the next control added copies whichever
  neighbour was nearest and the ranking decays back to flat within a few
  commits. This is the same "build the primitive once" argument as everywhere
  else in this skill, and it is the reason a design system helps here even
  though nothing about the fix requires one.

**The blur test.** Screenshot the screen and blur it until the labels are
illegible. If you cannot tell where to click, there is no hierarchy. If two
regions are equally loud, one of them is overstating itself. This takes ten
seconds and is more reliable than arguing about it.
