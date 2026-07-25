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
