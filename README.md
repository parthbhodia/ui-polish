# ui-polish

A Claude Code skill for the eighteen things that separate a working app from
one that actually looks finished.

![before/after](assets/hero.png)

Saw a reel breaking down the difference — skeletons instead of spinners,
caching, tooltips, prefetch on hover, all that. Had Claude build all ten into
a production app in one session, and it made a real difference. Figured the
actual value wasn't the one-off fix, it was the process — so I turned it into
a skill instead of a memory I'd lose next project.

## the eighteen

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
| 11 | Next at the bottom of step 5 opens step 6 at the bottom | reset the scroll container on every view change |
| 12 | copy sprinkled with ` — ` and "seamlessly" | rewrite the tells, pin it with a test |
| 13 | the Download button is off the edge of your phone | one primary stays visible, the rest go in an overflow menu |
| 14 | a "fit to width" preview that still clips, and won't scroll left | scale layout, not just paint — `transform` doesn't move the box |
| 15 | your phone gets the tablet layout | two breakpoints, not one |
| 16 | 📝 🎨 🔍 doing the job of an icon set | one stroked SVG set, `currentColor` |
| 17 | 26px buttons and 8px labels | 44×44 minimum, because it's a fingertip |
| 18 | six identical grey buttons, nothing looks primary | rank them — one primary per screen |

**13–18 only exist below ~700px.** They came out of a phone screenshot of a
resume editor where the top bar had wrapped into itself, the preview was cut
off mid-word, and the one button the whole page existed for had scrolled off
the right edge. None of it was visible on a desktop. If you only audit at the
width you develop at, you will not find any of these — which is why the audit
now tells you to open the thing at 390px before reading any code.

## a real one, not a mockup

![the same header, same width, two real commits — before overlapping, after fixed](assets/nav-before-after.png)

This one's from the app I built the skill on. The centre nav was
`position: absolute`, so it wasn't in the header's flex row at all — it just
centred itself on the viewport while the logo and buttons laid out
underneath it. "Blog" ended up drawn right on top of the theme toggle at
1100px, and the nav collided with "Log In" lower down too. Both screenshots
above are the actual build output at the actual same width, nothing staged.

The audit → fix → prove loop is what caught it: the fix script sweeps eleven
widths and diffs every visible header control against every other one.
`main` failed at 1024 / 900 / 820 / 768px — 768 was the fun one, since it
rendered the full desktop nav *and* the mobile hamburger at the same time,
because `min-width: 768px` and `max-width: 768px` both match at exactly
768px. The fix branch came back clean at all eleven.

## install it

```bash
git clone https://github.com/parthbhodia/ui-polish.git ~/.claude/skills/ui-polish
ln -s ~/.claude/skills/ui-polish/groundwork ~/.claude/skills/groundwork   # optional, see below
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

## and groundwork, for the stuff nobody sees

ui-polish is about how an app looks. The `groundwork/` folder in this repo is
the other half: what it costs, who can reach it, and whether what it tells
people is true. Day 0 setup for a new project, four questions to ask on every
change, and the traps that cost real money on the same app, with the numbers.

It started with a $48 hosting bill. $41 of it was one side card on a public job
page that downloaded a 5 MB list on every render, while crawlers rendered those
pages about twice a second. Every test passed.

Claude Code only finds skills one folder deep, so link it next to ui-polish
(the second line of the install above). Details are in
[`groundwork/README.md`](groundwork/README.md).

## license

MIT. Take it, use it, change it.
