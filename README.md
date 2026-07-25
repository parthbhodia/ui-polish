# ui-polish

A [Claude Code](https://claude.com/claude-code) skill that makes a web app stop
looking like a hackathon project.

An app can be functionally complete and still read as unfinished. What separates
the two is rarely a missing feature — it's ten recurring details that every
fast-built app gets wrong in the same way. This skill audits for all ten, fixes
them in the order that's felt soonest, and verifies the result in a real browser.

## The ten

| # | Symptom | Fix |
|---|---|---|
| 1 | Spinner on a full-page or panel load | Content-shaped skeleton tracing the layout that follows |
| 2 | Blank pane + refetch on every visit | Module-level cache above the unmount seam, stale-while-revalidate |
| 3 | UI waits for the server on every click | Optimistic update, rollback on failure, write through to the cache |
| 4 | Icon-only buttons with `title` or nothing | Real tooltip component + `aria-label` |
| 5 | Rough edges: contrast, empty states, layout jump | The finish pass |
| 6 | Every list item re-renders on every keystroke | Memoize the row; verify callbacks are stable |
| 7 | `transition: all`, animations that never stop | Scope transitions; clamp iteration count under reduced motion |
| 8 | Filter chips wrap to four rows on a phone | Single swipeable rail under the breakpoint |
| 9 | Click, then wait for a fetch that could've started on hover | Prefetch on pointer/focus intent |
| 10 | Thirty font sizes including 12.5px and 10.8px | One ladder; snap the strays; exempt print surfaces |

## Install

```bash
git clone https://github.com/parthbhodia/ui-polish-skill.git ~/.claude/skills/ui-polish
```

(The repo is named `ui-polish-skill`; clone it into a `ui-polish` directory so
the skill loads under that name — Claude Code identifies a skill by its
directory, not the repo it came from.)

Then in Claude Code: `/ui-polish`, or just describe the problem — "this app
feels unfinished", "why does every page flash blank when I navigate back",
"the nav overlaps at some widths" — and it triggers on its own.

For a single project instead of your whole account, clone into
`.claude/skills/ui-polish` inside the repo and commit it.

## What's in the box

```
SKILL.md                        the workflow: audit → fix → prove
references/patterns.md          implementation for each of the ten, with reasoning
references/verify.md            browser verification, width sweeps, loading states
scripts/ui_audit.py             read-only audit across all ten dimensions
scripts/snap_font_sizes.py      the typography codemod, with exclusions
scripts/overlap_sweep.mjs       Playwright width sweep for overlapping controls
scripts/fixtures/               a broken header and its fix, to self-test the sweep
```

### Try the audit on its own

It's read-only and needs nothing but Python:

```bash
python3 scripts/ui_audit.py --root /path/to/your/app
```

```
▸  2. Data caching
     No caching layer found — every mount refetches. Find the routing seam
     where views unmount, then cache above it.

·  7. Performance-killing animations
     4 broad/layout transitions; guard present and clamps iteration count.

▸ 10. Standardized typography
     40 distinct font sizes, 2231 usages. Fractional strays: 9.5, 10.5, 11.5, 12.5…
```

`▸` is worth a pass, `·` already looks handled. Counts are hypotheses — the
skill tells Claude to confirm them in the code before changing anything.

## Two things it's opinionated about

**Print surfaces are exempt from the type scale.** If any part of the app
renders a document that gets exported — a résumé preview, an invoice, a report
through headless Chromium — those font sizes are print metrics, and moving one
by half a pixel repaginates the output. The codemod takes `--exclude` for
exactly this, and the skill tells you to pin the exemption list with a test.

**Reproduce before you fix.** Any check you write should be run against the base
branch first and shown failing there. A check that passes on both branches
proved nothing — and you won't notice unless you look.

## Where it came from

Distilled from a real polish pass over a production Next.js app: shared cache
and prefetch primitives, memoized list rows, a type-scale codemod over 312
sites, mobile scroll rails, and a header-overlap bug found by the width sweep
that ships here. The patterns are what survived that, including the mistakes —
the reduced-motion guard that doesn't actually stop animations, and optimistic
updates that resurrect stale rows because they only touched component state.

## Licence

MIT
