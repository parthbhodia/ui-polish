# ui-polish

A Claude Code skill for the ten things that separate a working app from one
that actually looks finished.

![before/after](assets/hero.png)

Saw a reel breaking down the difference — skeletons instead of spinners,
caching, tooltips, prefetch on hover, all that. Had Claude build all ten into
a production app in one session, and it made a real difference. Figured the
actual value wasn't the one-off fix, it was the process — so I turned it into
a skill instead of a memory I'd lose next project.

## the ten

| # | what's wrong | what fixes it |
|---|---|---|
| 1 | spinner on every load | skeleton that traces the layout underneath |
| 2 | blank page + refetch every time you navigate back | cache above the router, stale-while-revalidate |
| 3 | UI waits on the server for every click | optimistic update, rollback on fail, write through to the cache |
| 4 | icon buttons with no label or a `title` nobody sees | a real tooltip + `aria-label` |
| 5 | rough edges — contrast, empty states, layout jump | the finish pass, by eye |
| 6 | list re-renders on every keystroke | memoize the row, keep the callbacks stable |
| 7 | `transition: all`, animations that never actually stop | scope the transition, fix the reduced-motion guard |
| 8 | filter chips stack four deep on a phone | one swipeable rail |
| 9 | click, then wait for a fetch that could've started on hover | prefetch on intent |
| 10 | thirty font sizes, some of them 12.5px | one ladder, everything snapped to it |

## install it

```bash
git clone https://github.com/parthbhodia/ui-polish.git ~/.claude/skills/ui-polish
```

Then just describe the problem — "this feels unfinished," "why does the page
flash blank every time I come back to it," "the nav overlaps at some widths" —
and it picks itself up. Or call it directly with `/ui-polish`.

Want it scoped to one project instead of your whole account? Clone into
`.claude/skills/ui-polish` inside that repo and commit it.

## how it actually works

Three steps, always in this order:

1. **audit** — read-only script, checks all ten, tells you which ones are
   actually worth doing. Usually two or three are already fine and guessing
   just wastes the pass on those.
2. **fix** — build the primitive once (the cache, the tooltip, the skeleton
   kit), then convert surfaces over to it. Don't patch each site by hand,
   you'll be back here in a month.
3. **prove** — real browser, not a vibe. Compare against the base branch —
   if your check passes on both, it didn't prove anything.

## the audit, on its own

No install needed beyond Python:

```bash
python3 scripts/ui_audit.py --root /path/to/your/app
```

![terminal output of ui_audit.py running against a demo app](assets/audit-terminal.png)

`▸` = worth doing, `·` = looks handled already. This is a real run against a
tiny demo app — not staged numbers. Treat the counts as a starting point, not
a verdict — go read the actual code before changing anything.

## two things I'm stubborn about

**Print surfaces don't get touched.** If any part of the app renders
something that gets exported through headless Chromium — an invoice, a
résumé, a report — those font sizes are print metrics, not design tokens.
Snap one from 10.5px to 11px and you've quietly repaginated someone's PDF.
The codemod takes `--exclude` for exactly this reason. Use it.

**Prove the bug existed before you say you fixed it.** Run whatever check
you wrote against the base branch first. If it passes there too, you didn't
test the fix — you wrote a test that was always going to pass.

## where this came from

A real polish pass on a production Next.js app: a shared cache + prefetch
layer, memoized list rows, 312 font sizes snapped onto one ladder, mobile
scroll rails, and a header-overlap bug the width-sweep script caught that I
never would have found just clicking around. The patterns in here are what
survived that, mistakes included — like the reduced-motion CSS that looked
right but never actually stopped the animation, or the optimistic update
that skipped the cache and kept resurrecting a row after a page switch.

## license

MIT. Take it, use it, change it.
