---
name: ui-polish
description: Make a web app stop looking like a hackathon project. Audits and fixes the eighteen things that make an otherwise-working app feel unfinished — spinners where skeletons belong, refetch-on-every-mount reload lag, mutations that wait on the server, unlabelled icon buttons, wasteful re-renders, layout-thrashing animations, filter rows that stack four deep on a phone, no prefetch on hover, a font-size vocabulary of thirty arbitrary values, a Next button that drops you at the bottom of the next step, copy stamped with em dashes, a toolbar whose Download button falls off the edge of a phone, a preview that clips however you scale it, a tablet layout served to a 390px screen, emoji doing the job of an icon set, controls too small to tap, and six identical grey buttons with nothing marked primary. Use this skill whenever someone wants their UI to feel more polished, professional, "less AI-generated", or faster — and also for narrower asks that are really one of these eighteen (a page that flashes blank on every visit, a list that re-renders on every keystroke, a nav that overlaps at some widths, "why does this feel slow", "this looks terrible on my phone", a button you cannot reach on mobile, inconsistent text sizes, tooltips, skeleton loaders, optimistic updates, prefetching, a wizard that opens scrolled to the wrong place, copy that reads AI-written). Reach for it on vibe-coded and AI-scaffolded apps in particular, where the logic usually works and only the finish is missing.
---

# UI polish pass

An app can be functionally complete and still read as unfinished. What separates
the two is rarely a missing feature — it is a set of recurring details that every
fast-built app gets wrong in the same way.

This skill is a **measure → fix → prove** loop over those eighteen. The measuring
matters as much as the fixing: on a real codebase you will usually find that
three or four are already handled and two are much worse than anyone thought.
Guessing wastes the effort on the wrong ones.

What the app costs, who can reach it, and whether what it says is true is a
different job: that is the `groundwork` skill, in this repo's `groundwork/`
folder.

Six of the eighteen (#13–#18) only show up below about 700px. If you audit on a
desktop viewport you will not see any of them, and they are usually the ones a
user hits first — a phone is most people's first visit.

## Before you touch anything: audit

Run the audit script against the repo root. It is read-only.

```bash
python3 scripts/ui_audit.py --root .
```

It reports counts and file lists for each of the eighteen dimensions and flags
which look worth doing. Read the output as evidence, not as a to-do list — a high
count is a hypothesis you still have to confirm in the code.

Then confirm the three things the script cannot see:

1. **Where does component state die?** Find the routing seam. In many SPAs a
   view is unmounted whenever the route or a `?view=` param changes, so
   component state cannot survive a page switch. This single fact decides
   whether the caching work below is worth anything.
2. **What is print- or PDF-bound?** Any surface whose CSS drives a generated
   document (a résumé preview, an invoice, a report exported through headless
   Chromium) owns its own sizes. Those are print metrics, not design tokens.
   Changing them shifts pagination. Find these files first and treat them as
   off-limits for the typography work.
3. **What does it look like at 390px?** Open the app at phone width before
   reading any more code. #13–#18 are invisible at desktop width, and a
   screenshot at 390 usually reorders the whole list — a primary action that
   scrolled off the edge outranks anything else in this document.

Report what you found before editing. If the user asked for "polish" generally,
tell them which of the eighteen actually apply here and roughly in what order.

## The eighteen

Full implementation patterns are in `references/patterns.md` — read it before
writing code for any of these. The short version:

| # | Symptom | Fix |
|---|---|---|
| 1 | Spinner on a full-page or panel load | Content-shaped skeleton tracing the layout that follows |
| 2 | Blank pane + refetch on every visit | Module-level cache above the unmount seam, stale-while-revalidate |
| 3 | UI waits for the server on every click | Optimistic update, rollback on failure, **write through to the cache** |
| 4 | Icon-only buttons with `title` or nothing | Real tooltip component + `aria-label` |
| 5 | Rough edges: contrast, empty states, jumpy layout | Case-by-case; the "finish" pass |
| 6 | Every list item re-renders on every keystroke | Memoize the row; verify callbacks are stable |
| 7 | `transition: all`, animations that never stop | Scope transitions; clamp iteration count under reduced motion |
| 8 | Filter chips wrap to four rows on a phone | Single swipeable rail under the breakpoint |
| 9 | Click, then wait for a fetch that could have started on hover | Prefetch on pointer/focus intent |
| 10 | Thirty font sizes including 12.5px and 10.8px | One ladder; snap the strays; exempt print surfaces |
| 11 | Next at the bottom of step 5 opens step 6 at the bottom | Reset the scroll container on every view change |
| 12 | Copy sprinkled with ` — ` and "seamlessly" | Rewrite the tells; pin it with a test |
| 13 | The one button the screen exists for is off-screen on a phone | Keep one primary visible; overflow the rest into a menu |
| 14 | A "fit to width" preview that still clips, and won't scroll left | Scale layout, not just paint; derive the floor, don't pin it |
| 15 | A phone served the tablet layout | Two thresholds, not one; phones open on the editing surface |
| 16 | 📝 🎨 🔍 standing in for an icon set | One stroked SVG set, single weight, `currentColor` |
| 17 | 26px buttons and 8px labels | 44×44 minimum hit area; nothing under 10px in chrome |
| 18 | Six controls, one variant, nothing reads as primary | One primary per screen; the rest secondary/ghost |

Five of these carry a trap that is easy to miss and expensive to ship:

- **#3 without #2 is a bug.** If an optimistic update only touches component
  state while a cache holds the old value, navigating away and back resurrects
  the row the user just changed. The mutation has to write through.
- **#10 without the print exemption breaks documents.** Snapping a résumé
  preview's 10.5px to 11px repaginates the PDF. Exclude those files explicitly
  and pin the exclusion list with a test so the next codemod cannot widen it.
  **But scope the exemption to the surface, not the file.** An editor component
  usually holds both the document *and* the toolbar around it. An allowlist
  keyed on the filename exempts the toolbar too, so the ladder silently stops
  applying to the chrome the user actually reads — you get 8px labels and
  12.5px buttons that no test complains about, in the one file nobody is
  checking. Split the file, or key the exemption on the style objects that
  feed the document.
- **#13's diagnostic is the orphan breakpoint.** When a file does respond to
  width, grep the flag and count the call sites. A `narrow`/`isMobile` used
  once in a 2,000-line component means one region was made responsive and the
  rest of the file is still desktop-only — which is exactly how a header ends
  up clipping its own buttons while the body below it adapts fine.
- **#14 is a `transform` misunderstanding, not a maths error.** `scale()`
  changes what is painted, never the layout box. The element still occupies its
  natural width, so a centred overflow container overflows *both* ways and the
  leading edge cannot be scrolled to. Fixing the scale number alone will not
  fix it.
- **#12 done with `sed` reads worse than not doing it.** A blanket ` — ` → ` - `
  swap replaces one tell with another. Each one wants a period, colon, comma or
  parenthetical chosen for that sentence. Keep the two legitimate uses: a bare
  `—` standing in for an empty value, and en dashes inside ranges.

## Order of work

Do them in the order that makes the app feel different soonest:

1. **Anything that makes a screen unusable at some width first** (#13, #14,
   #15). These are not polish, they are breakage wearing polish's clothes: a
   user who cannot reach Download does not care that the list re-renders on
   every keystroke. If the phone audit turned any of these up, they outrank
   everything below.
2. **Caching + skeletons** (#2, #1). Reload lag is the most-felt problem after
   that, and the cache is what the rest builds on.
3. **Then the per-interaction wins** (#3, #9, #6). Optimistic writes, hover
   prefetch, memoized rows — these need the cache to exist.
4. **Then the sweep-style fixes** (#7, #8, #10, #12, #4, #16, #17). Mechanical,
   wide-reaching, low-risk once you have the exclusion lists right. Icons (#16)
   and hit areas (#17) belong here: both are find-and-replace across many call
   sites once you have decided the icon set and the minimum.
5. **Then the navigation details** (#11). Cheap, and immediately felt by anyone
   who uses a multi-step flow.
6. **Polish last** (#5, #18), because by then you can see what still looks off.
   Hierarchy (#18) genuinely wants to come last: which control deserves to be
   the primary is easier to answer once the layout has stopped moving.

Commit in reviewable chunks along the way, not one giant diff. A polish pass
touches a lot of files; a reviewer needs to be able to follow it.

## Build the primitive once

The instinct is to fix each site individually. Resist it — you will be fixing
the same thing again in a month. Each of these should exist once, in a shared
place, so new code inherits the behaviour:

- a cache module with a stale-while-revalidate hook
- a tooltip wrapper that takes any element and an icon-button variant
- a small set of content-shaped skeleton components
- a prefetch-on-intent hook
- a type scale exported in both code and CSS, from one definition
- an icon module — every glyph the chrome uses, one stroke weight, `currentColor`
- named breakpoints in one place, phone and tablet separately (#15 happens
  because there was one number, inline, and it meant "not desktop")
- a button component whose variants encode the hierarchy, so choosing "primary"
  is a prop and not a decision re-litigated in inline styles at each call site

Then convert surfaces to them. `references/patterns.md` has a working
implementation of each; adapt rather than copy blindly — match the app's
existing idiom for state, styling, and data fetching.

## Prove it, don't assert it

A polish pass is easy to *claim* and easy to get wrong invisibly. Before saying
it works:

- Run the app's own gates — typecheck, tests, build, lint. Compare lint counts
  against the base branch rather than reporting an absolute number.
- **Drive a real browser.** Most of these are layout and timing problems that
  no unit test can see. `references/verify.md` covers how to do this against a
  static export or dev server, including the width sweep — which catches
  overlapping controls, controls pushed outside the viewport (#13) and hit
  areas under the minimum (#17) in the same pass, at every width it walks.
- **For #13–#18, a desktop screenshot is not evidence.** Capture the width you
  are claiming to have fixed. These bugs are defined by the viewport, so a
  1440px screenshot of a fixed 390px bug proves nothing about either.
- **Reproduce before you fix.** For any bug you are claiming to fix, run the
  check against the base branch first and show it failing there. A check that
  passes on both branches proved nothing.
- Pin what you can in tests — the type-scale exemption list, breakpoint
  boundaries, cache invariants. Layout itself usually cannot be unit-tested
  (jsdom has no layout engine), so test the source conditions that produce it.

Be explicit in your summary about what you verified in a browser and what you
could not — anything needing a real session, live backend, or device is
honestly "not verified", and saying so is more useful than implying coverage
you do not have.

## Cache safety

Any cache you add holds user data above the component tree, which outlives the
thing that fetched it. Two rules keep that from becoming a leak:

- **Stamp entries with the owner** wherever a user switch is possible, and drop
  a mismatched entry rather than painting it.
- **Clear the whole cache on sign-out**, before the session goes away.

Say these out loud in the code comments. The next person to add a cached
endpoint will not infer them.

## Reference files

- `references/patterns.md` — implementation for each of the eighteen, with the
  reasoning behind the non-obvious choices. Read before coding.
- `references/verify.md` — browser verification: serving a build, sweeping
  widths for overlap, catching loading states that are hard to photograph.
- `scripts/ui_audit.py` — read-only audit across all eighteen dimensions.
- `scripts/snap_font_sizes.py` — the typography codemod, with exclusions.
- `scripts/overlap_sweep.mjs` — Playwright width sweep: overlapping controls,
  off-viewport controls, undersized hit areas, horizontal document overflow.
