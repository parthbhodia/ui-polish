#!/usr/bin/env python3
"""Audit a web codebase across the eighteen UI-professionalism dimensions.

Read-only. Prints counts, example files, and a verdict per dimension so you can
spend the effort where it will actually be felt — on a real codebase two or
three of them are usually already handled.

    python3 ui_audit.py --root .
    python3 ui_audit.py --root . --json          # machine-readable
    python3 ui_audit.py --root . --dimension 13  # one dimension, all matches

Dimensions 13-18 are the phone-width set. Static analysis only gets you to the
suspects there — layout bugs are defined by a viewport, so confirm them by
opening the app at 390px and by running scripts/overlap_sweep.mjs, which
measures the real boxes.

Every count is a hypothesis, not a verdict. Confirm in the code before acting:
a `title` attribute on a text button is fine, and a spinner inside a submit
button is correct.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

SOURCE_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".vue", ".svelte", ".css", ".scss"}
SKIP_DIRS = {
    "node_modules", ".next", ".nuxt", "dist", "build", "out", ".git",
    "coverage", ".turbo", ".svelte-kit", "vendor", "__snapshots__",
}


@dataclass
class Finding:
    number: int
    title: str
    what_it_means: str
    count: int = 0
    files: dict[str, int] = field(default_factory=dict)
    note: str = ""
    # Below this many hits the dimension is probably not worth a pass. Set
    # explicitly per dimension where a raw count is the wrong signal.
    threshold: int = 1
    # Overrides the count comparison when the verdict needs real logic (e.g.
    # dimension 1, where the spinner:skeleton RATIO is what matters).
    verdict: bool | None = None

    @property
    def worth_doing(self) -> bool:
        if self.verdict is not None:
            return self.verdict
        return self.count >= self.threshold

    def top_files(self, n: int = 6) -> list[tuple[str, int]]:
        return sorted(self.files.items(), key=lambda kv: -kv[1])[:n]


def iter_sources(root: Path):
    for path in root.rglob("*"):
        if path.suffix not in SOURCE_SUFFIXES or not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        yield path


def audit(root: Path) -> list[Finding]:
    # Patterns are intentionally loose. Precision comes from you reading the
    # hits; the script's job is to point at where to look.
    spinner = re.compile(r"animate-spin|animation:\s*[\"']?spin\b|rotate\(360deg\)")
    skeleton = re.compile(r"[Ss]keleton|shimmer|placeholder-glow")
    module_cache = re.compile(r"^(?:let|const)\s+\w*[Cc]ache\w*\s*[:=]", re.M)
    swr_lib = re.compile(r"from\s+[\"'](swr|@tanstack/react-query|react-query)[\"']")
    title_attr = re.compile(r"\stitle=[\"{]")
    tooltip_cmp = re.compile(r"<Tooltip|TooltipContent|<Tip\b|data-tooltip")
    memo_use = re.compile(r"\bmemo\(|React\.memo\(")
    inline_render = re.compile(r"const\s+render[A-Z]\w*\s*=\s*\(")
    transition_all = re.compile(r"transition:\s*[\"']?all\b")
    reduced_motion = re.compile(r"prefers-reduced-motion")
    iter_clamp = re.compile(r"animation-iteration-count:\s*1\s*!important")
    layout_anim = re.compile(r"transition:[^;\"']*\b(width|height|top|left|margin|padding)\b")
    flex_wrap = re.compile(r"flex-?[Ww]rap:\s*[\"']?wrap")
    overflow_rail = re.compile(r"overflow-x:\s*auto|overflowX:\s*[\"']auto")
    abs_nav = re.compile(r"position:\s*[\"']?absolute[\"']?[^}]{0,120}(left:\s*0[^}]{0,60}right:\s*0)")
    prefetch = re.compile(r"onPointerEnter|onMouseEnter[^}]{0,80}prefetch|prefetch[A-Z]\w*\(")
    optimistic = re.compile(r"optimistic|rollback|revert", re.I)
    fractional_fs = re.compile(r"fontSize:\s*\d+\.\d|font-size:\s*\d+\.\d+px|text-\[\d+\.\d+px\]")
    any_fs = re.compile(r"fontSize:\s*(\d+(?:\.\d+)?)|font-size:\s*(\d+(?:\.\d+)?)px|text-\[(\d+(?:\.\d+)?)px\]")
    # Real print/PDF machinery only — the word "pdf" in prose is not a signal.
    scroll_container = re.compile(
        r"overflowY:\s*[\"']?auto|overflow-y:\s*auto|overflow-y-auto|overflow-auto"
        r"|overflowY:\s*[\"']?scroll|overflow-y:\s*scroll")
    scroll_reset = re.compile(
        r"scrollTo\(\s*\{?\s*(?:top:\s*)?0|scrollTop\s*=\s*0|scrollIntoView"
        r"|window\.scrollTo\(0|scrollRestoration")
    nav_change = re.compile(
        r"setStep\(|setActiveTab\(|setActiveCategory\(|router\.(?:push|replace)\("
        r"|onSwitchView\(|setPage\(|setCurrentStep\(")
    # Spaced em/en dash inside copy. Comments are stripped first, so this is
    # prose the user actually reads. Decorative ── rules are excluded.
    prose_dash = re.compile(r"[^\s\u2500-\u257f][ \u00a0](?:\u2014|\u2013)[ \u00a0][^\s\u2500-\u257f]")
    line_comment = re.compile(r"^\s*(?://|\*|/\*)")
    block_comment = re.compile(r"/\*.*?\*/", re.S)
    jsx_comment = re.compile(r"\{\s*/\*.*?\*/\s*\}", re.S)
    llm_tell = re.compile(
        r"\bseamlessly\b|\beffortlessly\b|\bdelve\b|\bunlock the (?:power|potential)\b"
        r"|\bleverage the power\b|\bin today's fast-paced\b|\brobust and scalable\b"
        r"|\bgame[- ]changer\b|\belevate your\b|\bsupercharge your\b|\bharness the power\b",
        re.I)

    print_surface = re.compile(
        r"@media\s+print|@page\b|page-break|break-inside|pageStyle|printWindow"
        r"|window\.print\(|jsPDF|html2canvas|puppeteer|playwright[^\n]{0,40}pdf"
        r"|\.pdf\(\)|printToPDF", re.I)

    # --- 13: bars that lock a height while allowing their contents to wrap ---
    # The two properties are usually NOT on the same element: the height is on
    # the bar and the wrap is on a child group inside it, a few dozen lines
    # apart. So this deliberately crosses brace boundaries, and gets its
    # precision instead from the height being bar-sized (32-96px) and from a
    # bounded lookahead.
    bar_height = re.compile(r"[^-\w]height:\s*(\d{2})\s*[,;\n]")
    wrap_nearby = re.compile(r"flex-?[Ww]rap:\s*[\"']?wrap")
    # A responsive flag that exists. Counting its USES is what matters (below).
    bp_flag_decl = re.compile(
        r"(?:const|let)\s*\[?\s*(is[MN]obile|isNarrow|isPhone|narrow|isSmall|isCompact)\b")
    # --- 14: a fit-to-width scale that cannot work -------------------------
    scale_transform = re.compile(r"transform:\s*[\"'`]?\s*scale\(")
    scale_floor = re.compile(r"Math\.max\(\s*0?\.\d+\s*,[^)]{0,80}(?:scale|Width|width)")
    origin_center = re.compile(r"transformOrigin:\s*[\"'](?:top\s+center|center)")
    # --- 15: layout thresholds. Are phone and tablet told apart at all? ----
    js_breakpoint = re.compile(
        r"(?:innerWidth|contentRect\.width|\bwidth|\bw)\s*[<>]=?\s*(\d{3,4})\b")
    css_breakpoint = re.compile(r"(?:max|min)-width:\s*(\d{3,4})px")
    # --- 16: emoji doing an icon's job -------------------------------------
    # Only the unambiguous planes drive the verdict: nothing in U+1F000-1FAFF
    # has a legitimate text use, whereas U+2600-27BF holds glyphs (arrows,
    # check marks, ✦) that codebases deliberately use as typography.
    # Escapes rather than literal glyphs on purpose: a range written as [☀-➿]
    # is unreviewable in a diff, and a stray variation selector pasted into one
    # silently changes what it matches.
    EMOJI_PLANE = "\U0001F000-\U0001FAFF"        # no legitimate text use
    EMOJI_BMP = "☀-➿⬀-⯿"     # mixed: also holds ✓ ✦ → ★
    emoji_strong = re.compile(f"[{EMOJI_PLANE}]|\\S️")
    emoji_bmp = re.compile(f"[{EMOJI_BMP}]")
    # The damning case: an emoji assigned to something literally called an icon.
    emoji_as_icon = re.compile(
        f"icon\\s*[:=]\\s*[\"'{{]?\\s*[{EMOJI_PLANE}{EMOJI_BMP}]")
    # --- 17: hit areas below the thumb minimum ------------------------------
    padding_px = re.compile(r"padding:\s*[\"'](\d+)px\s+(\d+)px[\"']")
    font_px = re.compile(r"fontSize:\s*(\d+(?:\.\d+)?)")
    tiny_font = re.compile(r"fontSize:\s*([0-9](?:\.\d+)?)\b|font-size:\s*([0-9](?:\.\d+)?)px")
    # --- 18: a row of controls with no hierarchy ---------------------------
    styled_button = re.compile(r"<button\b[^>]{0,400}?style=\{")
    variant_prop = re.compile(r"variant\s*=\s*[\"'{]")

    f = {
        1: Finding(1, "Skeletons instead of spinners",
                   "spinner sites vs skeleton sites", threshold=3),
        2: Finding(2, "Data caching",
                   "module-level caches or a cache library", threshold=1),
        3: Finding(3, "Optimistic rendering",
                   "mutation sites that mention optimism/rollback", threshold=1),
        4: Finding(4, "Icon button tooltips",
                   "native `title` attributes vs real tooltips", threshold=5),
        6: Finding(6, "Unnecessary re-renders",
                   "inline render closures with no memo in sight", threshold=1),
        7: Finding(7, "Performance-killing animations",
                   "`transition: all`, layout transitions, motion guard", threshold=1),
        8: Finding(8, "Mobile horizontal scroll",
                   "wrapping rows without an overflow rail", threshold=3),
        9: Finding(9, "Prefetch on intent",
                   "hover/focus prefetch sites", threshold=1),
        10: Finding(10, "Standardized typography",
                    "distinct font sizes; fractional strays", threshold=1),
        11: Finding(11, "Scroll position survives navigation",
                    "views that change without resetting their scroller", threshold=1),
        12: Finding(12, "Copy that reads machine-written",
                    "spaced em dashes and vocabulary tells in user-facing text", threshold=3),
        13: Finding(13, "Primary action survives a phone",
                    "fixed-height rows that wrap; responsive flags used once", threshold=1),
        14: Finding(14, "Scaled preview that still clips",
                    "transform-scaled artifacts and hardcoded scale floors", threshold=1),
        15: Finding(15, "Phone and tablet told apart",
                    "distinct layout breakpoints below and above phone width", threshold=1),
        16: Finding(16, "Emoji standing in for icons",
                    "pictographic characters in chrome", threshold=1),
        17: Finding(17, "Tappable hit areas",
                    "estimated control heights under 44px; sub-10px chrome text", threshold=1),
        18: Finding(18, "Visual hierarchy in control rows",
                    "styled buttons with no variant vocabulary", threshold=1),
    }

    spinner_files: dict[str, int] = {}
    skeleton_files: dict[str, int] = {}
    tooltip_files: dict[str, int] = {}
    memo_files: dict[str, int] = {}
    rail_files: set[str] = set()
    sizes: dict[float, int] = {}
    print_files: set[str] = set()
    swr_present = False
    has_motion_guard = False
    has_iter_clamp = False
    abs_nav_files: set[str] = set()
    scroller_files: set[str] = set()
    reset_files: set[str] = set()
    nav_files: set[str] = set()
    dash_files: dict[str, int] = {}
    tell_files: dict[str, int] = {}
    orphan_bp: dict[str, int] = {}          # 13: flag declared, barely used
    scale_files: set[str] = set()           # 14
    js_bps: dict[int, int] = {}             # 15
    css_bps: dict[int, int] = {}            # 15
    tablet_only: dict[str, list[int]] = {}  # 15: big files with no phone case
    emoji_glyphs: dict[str, int] = {}       # 16
    emoji_icon_files: dict[str, int] = {}   # 16
    small_targets: dict[str, int] = {}      # 17
    tiny_text: dict[str, int] = {}          # 17
    button_files: dict[str, int] = {}       # 18
    variant_files: set[str] = set()         # 18

    for path in iter_sources(root):
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            continue
        rel = str(path.relative_to(root))

        def bump(finding: Finding, n: int) -> None:
            if n:
                finding.count += n
                finding.files[rel] = finding.files.get(rel, 0) + n

        if n := len(spinner.findall(text)):
            spinner_files[rel] = n
        if n := len(skeleton.findall(text)):
            skeleton_files[rel] = n
        if swr_lib.search(text):
            swr_present = True
        bump(f[2], len(module_cache.findall(text)) + len(swr_lib.findall(text)))
        bump(f[3], len(optimistic.findall(text)))
        if n := len(title_attr.findall(text)):
            f[4].files[rel] = n
            f[4].count += n
        if n := len(tooltip_cmp.findall(text)):
            tooltip_files[rel] = n
        if n := len(memo_use.findall(text)):
            memo_files[rel] = n
        if inline_render.search(text) and not memo_use.search(text):
            bump(f[6], len(inline_render.findall(text)))
        bump(f[7], len(transition_all.findall(text)) + len(layout_anim.findall(text)))
        if reduced_motion.search(text):
            has_motion_guard = True
        if iter_clamp.search(text):
            has_iter_clamp = True
        if flex_wrap.search(text) and not overflow_rail.search(text):
            bump(f[8], len(flex_wrap.findall(text)))
        if overflow_rail.search(text):
            rail_files.add(rel)
        if abs_nav.search(text):
            abs_nav_files.add(rel)
        bump(f[9], len(prefetch.findall(text)))
        if n := len(fractional_fs.findall(text)):
            f[10].files[rel] = n
            f[10].count += n
        for m in any_fs.finditer(text):
            raw = next(g for g in m.groups() if g)
            sizes[float(raw)] = sizes.get(float(raw), 0) + 1
        if print_surface.search(text):
            print_files.add(rel)

        if scroll_container.search(text):
            scroller_files.add(rel)
        if scroll_reset.search(text):
            reset_files.add(rel)
        if nav_change.search(text):
            nav_files.add(rel)

        # --- 13 (part 1: fixed-height bars whose children wrap) -------------
        for m in bar_height.finditer(text):
            if not 32 <= int(m.group(1)) <= 96:
                continue
            if wrap_nearby.search(text, m.end(), m.end() + 1500):
                bump(f[13], 1)

        # --- 14 ------------------------------------------------------------
        if scale_transform.search(text):
            scale_files.add(rel)
            # A centred origin is only wrong when the wrapper is not sized to
            # the scaled box, but it reliably co-occurs with that mistake.
            n14 = len(scale_floor.findall(text)) + len(origin_center.findall(text))
            bump(f[14], n14 or 1)
        elif n := len(scale_floor.findall(text)):
            bump(f[14], n)

        # --- 15 ------------------------------------------------------------
        for m in js_breakpoint.finditer(text):
            v = int(m.group(1))
            if 320 <= v <= 1600:
                js_bps[v] = js_bps.get(v, 0) + 1
        for m in css_breakpoint.finditer(text):
            v = int(m.group(1))
            if 320 <= v <= 1600:
                css_bps[v] = css_bps.get(v, 0) + 1

        # --- 17 ------------------------------------------------------------
        for m in padding_px.finditer(text):
            pad_y = int(m.group(1))
            # Nearest declared font size in the same style object, else assume
            # a 14px default. Estimated box = text line + both paddings.
            window = text[max(0, m.start() - 220): m.end() + 220]
            fs = font_px.search(window)
            size = float(fs.group(1)) if fs else 14.0
            if size * 1.4 + pad_y * 2 < 44:
                small_targets[rel] = small_targets.get(rel, 0) + 1
                bump(f[17], 1)
        for m in tiny_font.finditer(text):
            raw = next((g for g in m.groups() if g), None)
            if raw and float(raw) < 10:
                tiny_text[rel] = tiny_text.get(rel, 0) + 1
                bump(f[17], 1)

        # --- 18 ------------------------------------------------------------
        if n := len(styled_button.findall(text)):
            button_files[rel] = n
        if variant_prop.search(text):
            variant_files.add(rel)

        # Strip comments before looking at copy: an em dash in a code comment is
        # invisible to users, and counting it would drown the real signal.
        prose = jsx_comment.sub(" ", block_comment.sub(" ", text))
        prose = "\n".join(ln for ln in prose.split("\n") if not line_comment.match(ln))
        if n := len(prose_dash.findall(prose)):
            dash_files[rel] = n
            f[12].count += n
            f[12].files[rel] = n
        if n := len(llm_tell.findall(prose)):
            tell_files[rel] = tell_files.get(rel, 0) + n

        # --- 13 (part 2: the orphan breakpoint) -----------------------------
        # Counted against comment-stripped source on purpose. The prose ABOVE a
        # responsive flag almost always names it two or three times explaining
        # itself, which is exactly enough to hide a flag that is only really
        # used once. Counting raw text made this check miss a live example.
        lines = text.count("\n") + 1
        for m in bp_flag_decl.finditer(prose):
            flag = m.group(1)
            uses = len(re.findall(rf"\b{re.escape(flag)}\b", prose))
            # Declaration + one real use == 2. A large component whose own
            # breakpoint flag is used once made ONE region responsive and left
            # the rest of the file at desktop width.
            if lines >= 400 and uses <= 3:
                orphan_bp[rel] = uses
                bump(f[13], 1)

        # --- 15 (per file) --------------------------------------------------
        # The codebase-wide breakpoint list hides this: an app can have plenty
        # of phone breakpoints overall and still contain one big layout
        # component that only ever asks "narrower than a desktop?".
        mine = {int(m.group(1)) for m in js_breakpoint.finditer(prose)
                if 320 <= int(m.group(1)) <= 1600}
        if mine and lines >= 400 and min(mine) >= 700:
            tablet_only[rel] = sorted(mine)

        # --- 16 --- against comment-stripped source: a 🎉 in a code comment
        # is not shipped UI, and counting it would bury the real hits.
        for ch in emoji_strong.findall(prose):
            emoji_glyphs[ch] = emoji_glyphs.get(ch, 0) + 1
            bump(f[16], 1)
        for ch in emoji_bmp.findall(prose):
            emoji_glyphs[ch] = emoji_glyphs.get(ch, 0) + 1
        if n := len(emoji_as_icon.findall(prose)):
            emoji_icon_files[rel] = n

    # --- dimension 1: the ratio is the signal, not the raw spinner count -----
    f[1].count = sum(spinner_files.values())
    f[1].files = spinner_files
    n_skel = sum(skeleton_files.values())
    f[1].note = (
        f"{f[1].count} spinner sites vs {n_skel} skeleton sites. "
        + ("Skeletons already common — check that VIEW-level loads use them; "
           "in-button spinners are correct and should stay."
           if n_skel >= f[1].count else
           "Spinners dominate. Start with the app's own boot state — every "
           "session sees it.")
    )
    # Plenty of skeletons already? Then this is a spot-check, not a pass.
    f[1].verdict = n_skel < f[1].count

    # --- dimension 2 --------------------------------------------------------
    f[2].note = (
        "No caching layer found — every mount refetches. Find the routing seam "
        "where views unmount, then cache above it."
        if f[2].count == 0 else
        f"{f[2].count} cache sites. If these are several ad-hoc module caches "
        "rather than one shared primitive, consolidating them IS the work."
    )
    # Scattered ad-hoc caches still warrant a pass; one shared layer does not.
    f[2].verdict = f[2].count == 0 or (f[2].count >= 3 and not swr_present)

    # --- dimension 3 --------------------------------------------------------
    f[3].note = (
        "No optimistic mutations found — the UI likely waits on the server for "
        "every click."
        if f[3].count == 0 else
        f"{f[3].count} references. Verify each one writes THROUGH to the cache; "
        "state-only optimism resurrects stale rows after a view switch."
    )

    # --- dimension 4 --------------------------------------------------------
    n_tip = sum(tooltip_files.values())
    f[4].note = (
        f"{f[4].count} native `title` attributes vs {n_tip} real tooltip sites. "
        "`title` waits ~1s, never shows on keyboard focus, and is invisible on "
        "touch. Only icon-ONLY controls need converting."
    )
    f[4].verdict = f[4].count > max(10, n_tip * 2)

    # --- dimension 6 --------------------------------------------------------
    n_memo = sum(memo_files.values())
    f[6].note = (
        f"{n_memo} memoized components across the codebase"
        + ("; none at all, so any long list re-renders wholesale on every "
           "parent update." if n_memo == 0 else ".")
        + f" {f[6].count} inline render-closure(s) in files with no memo."
    )
    f[6].verdict = n_memo == 0 or f[6].count >= 3

    # --- dimension 7 --------------------------------------------------------
    guard = ("no prefers-reduced-motion guard at all" if not has_motion_guard
             else "guard present but missing the animation-iteration-count clamp, "
                  "so `infinite` animations restart every 0.01ms instead of stopping"
                  if not has_iter_clamp else
                  "guard present and clamps iteration count")
    f[7].note = f"{f[7].count} broad/layout transitions; {guard}."
    # A broken motion guard is worth fixing on its own, at any transition count.
    f[7].verdict = (not has_motion_guard) or (not has_iter_clamp) or f[7].count >= 10

    # --- dimension 8 --------------------------------------------------------
    f[8].note = (
        f"{f[8].count} wrapping rows in files with no overflow rail "
        f"({len(rail_files)} file(s) already have one). Chip/filter/tab rows are "
        "the ones that matter — they stack 3-4 deep on a phone."
    )
    # Wrapping is normal in page bodies. The signal is having none of the app
    # converted to rails at all, or the absolutely-positioned header trap.
    f[8].verdict = len(rail_files) == 0 or bool(abs_nav_files)
    if abs_nav_files:
        f[8].note += (
            "  ⚠ absolutely-positioned full-bleed element(s) found in "
            + ", ".join(sorted(abs_nav_files)[:3])
            + " — a header nav like this leaves the flex row and overlaps its "
              "siblings at middling widths."
        )
        f[8].count = max(f[8].count, 1)

    # --- dimension 9 --------------------------------------------------------
    f[9].note = (
        "No intent prefetching. Hover/focus precedes a click by a few hundred ms "
        "— enough to have the payload ready, IF responses are cached."
        if f[9].count == 0 else
        f"{f[9].count} prefetch site(s). Confirm the result is cached, or the "
        "click refetches and you have doubled the requests."
    )
    f[9].verdict = f[9].count == 0

    # --- dimension 10 -------------------------------------------------------
    distinct = sorted(sizes)
    fractional = [s for s in distinct if s != int(s)]
    # Strays inside print surfaces are exempt by design, so they must not
    # count towards the verdict — otherwise the audit nags forever after a
    # correctly-completed pass.
    stray_files = {p for p in f[10].files if p not in print_files}
    f[10].count = len(fractional) or (1 if len(distinct) > 14 else 0)
    f[10].verdict = bool(stray_files) or len(distinct) > 20
    f[10].note = (
        f"{len(distinct)} distinct font sizes, {sum(sizes.values())} usages. "
        + (f"Fractional strays: {', '.join(str(s) for s in fractional)}. "
           if fractional else "No fractional sizes. ")
        + ("Vocabulary is large — a ladder would tighten it. " if len(distinct) > 14 else "")
        + ("⚠ Detected print/PDF machinery in: "
           + ", ".join(sorted(print_files)[:5])
           + ". Those sizes are print metrics — EXEMPT them. Detection is "
             "necessarily incomplete: a preview component that only renders "
             "the document (and is exported by something else) will not match, "
             "so trace the export path yourself before running the codemod."
           if print_files else
           "No print/PDF machinery detected — but confirm before snapping; a "
           "missed print surface repaginates a generated document.")
    )

    # --- dimension 11 -------------------------------------------------------
    # A view that swaps content inside its own scroller, with no reset anywhere
    # in the file, opens at the offset the previous view was left at. The
    # classic tell is a Next button at the bottom: every step opens at its end.
    suspects = sorted((nav_files & scroller_files) - reset_files)
    f[11].count = len(suspects)
    f[11].files = {p: 1 for p in suspects}
    f[11].verdict = bool(suspects)
    f[11].note = (
        "Every file that changes view state also resets its scroller, or has no "
        "scroller of its own. Still worth a click-through: window-level scroll "
        "and modal bodies are not visible to this check."
        if not suspects else
        f"{len(suspects)} file(s) change view state inside a scroll container "
        "with no scroll reset in sight. Check the ones with a Back/Next pair "
        "first — a footer button means the user is already at the bottom when "
        "the next view opens."
    )

    # --- dimension 12 -------------------------------------------------------
    n_tells = sum(tell_files.values())
    f[12].verdict = f[12].count >= 3 or n_tells > 0
    f[12].note = (
        f"{f[12].count} spaced em/en dash(es) in user-facing copy"
        + (f", {n_tells} vocabulary tell(s) ({', '.join(sorted(tell_files)[:3])})"
           if n_tells else ", no vocabulary tells")
        + ". Comments are excluded — these are strings and JSX text the reader "
          "sees. Rewrite each as a period, colon, comma or parenthetical; a "
          "blanket swap to ' - ' reads worse than leaving them. Keep a bare "
          "\u2014 used as an empty-value placeholder, and en dashes inside ranges."
        if (f[12].count or n_tells) else
        "No em dashes or vocabulary tells in copy. Worth keeping that way with a "
        "test — this is the kind of thing that creeps back one string at a time."
    )

    # --- dimension 13 -------------------------------------------------------
    f[13].note = (
        f"{f[13].count} suspect(s): rows that fix a height while letting their "
        "contents wrap, plus components that declare a breakpoint flag and "
        "barely use it."
        + ("  ⚠ orphan breakpoint flag in "
           + ", ".join(f"{p} ({n} use(s))" for p, n in sorted(orphan_bp.items())[:3])
           + " — one region was made responsive and the rest of the file is "
             "still desktop-only. Check the header/toolbar first: that is where "
             "the primary action goes missing."
           if orphan_bp else "")
        + "  Confirm in a browser at 390px — this one is only ever proved by "
          "measuring, so run overlap_sweep.mjs."
    )

    # --- dimension 14 -------------------------------------------------------
    f[14].note = (
        "No transform-scaled preview surfaces found."
        if not scale_files and not f[14].count else
        f"{len(scale_files)} file(s) scale a fixed-size artifact to fit. "
        "`transform: scale()` shrinks paint but NOT the layout box, so a "
        "centred overflow container clips and the leading edge cannot be "
        "scrolled to. Check that the wrapper is sized to naturalWidth × scale "
        "(or use `zoom`), and that any Math.max() floor is derived from the "
        "narrowest supported viewport rather than pinned to a tablet."
    )
    f[14].verdict = f[14].count > 0

    # --- dimension 15 -------------------------------------------------------
    all_bps = sorted(set(js_bps) | set(css_bps))
    phone_bps = [b for b in all_bps if b <= 700]
    f[15].count = len(all_bps)
    f[15].note = (
        ("No layout breakpoints found at all — the app is one layout at every "
         "width." if not all_bps else
         f"Breakpoints in use: {', '.join(str(b) for b in all_bps)}. ")
        + ("⚠ None below 700px, so 'not desktop' is a single case and a phone "
           "gets the tablet layout — a vertical rail that costs 7% of a tablet "
           "costs 14% of a 390px screen, and a drawer over the content becomes "
           "a modal the user has to dismiss to do anything."
           if all_bps and not phone_bps else
           f"{len(phone_bps)} phone-width breakpoint(s) — the two cases are "
           "distinguished somewhere; confirm the layouts actually differ."
           if phone_bps else "")
        + ("  ⚠ but these large component(s) switch layout on a single "
           "non-phone threshold: "
           + ", ".join(f"{p} ({'/'.join(str(b) for b in bps)})"
                       for p, bps in sorted(tablet_only.items())[:4])
           + " — a codebase-wide phone breakpoint does not help a component "
             "that never asks the question."
           if tablet_only else "")
    )
    f[15].files = {p: 1 for p in tablet_only}
    f[15].verdict = (bool(all_bps) and not phone_bps) or bool(tablet_only)

    # --- dimension 16 -------------------------------------------------------
    strong = {g: n for g, n in emoji_glyphs.items() if emoji_strong.fullmatch(g)}
    f[16].count = sum(strong.values())
    shown = ", ".join(g for g, _ in sorted(strong.items(), key=lambda kv: -kv[1])[:12])
    f[16].note = (
        (f"{f[16].count} emoji in non-comment source: {shown}. " if strong else
         "No unambiguous emoji in source. ")
        + (f"⚠ {sum(emoji_icon_files.values())} assigned directly to an `icon` "
           f"field/prop ({', '.join(sorted(emoji_icon_files)[:3])}) — that is "
           "the chrome, not content. "
           if emoji_icon_files else "")
        + "Emoji are a colour font: they cannot take currentColor, cannot match "
          "a stroke weight, and render differently per OS. In user CONTENT they "
          "are fine — only chrome needs converting."
    )
    f[16].verdict = bool(emoji_icon_files) or f[16].count >= 3

    # --- dimension 17 -------------------------------------------------------
    n_small = sum(small_targets.values())
    n_tiny = sum(tiny_text.values())
    f[17].note = (
        f"{n_small} control(s) with an estimated box under 44px, "
        f"{n_tiny} font size(s) below 10px. "
        + ("The 44×44 minimum is about a fingertip, not taste — a 26px button "
           "is comfortable with a mouse and unreliable with a thumb, which is "
           "why it survives development. Estimates here are padding+font only; "
           "overlap_sweep.mjs measures the real boxes."
           if n_small or n_tiny else "Nothing obviously undersized.")
    )
    f[17].verdict = n_small >= 5 or n_tiny > 0

    # --- dimension 18 -------------------------------------------------------
    flat = {p: n for p, n in button_files.items() if n >= 4 and p not in variant_files}
    f[18].count = len(flat)
    f[18].files = flat
    f[18].note = (
        f"{len(flat)} file(s) render 4+ inline-styled buttons with no variant "
        "prop anywhere — so every control carries equal weight and nothing "
        "reads as primary. Rank them: one primary per screen, the rest "
        "secondary/ghost, destructive its own variant and never the primary."
        if flat else
        f"{len(variant_files)} file(s) use a variant vocabulary. Spot-check the "
        "densest control row anyway: blur the screenshot, and if you cannot "
        "tell where to click, the hierarchy is not doing its job."
    )
    f[18].verdict = bool(flat)

    # 5 is judgement, not grep — named so it is not silently forgotten.
    f[5] = Finding(5, "Polished finish", "requires looking at the screen", count=1,
                   note="Not detectable by grep. Check tinted-text contrast in BOTH "
                        "themes, empty states that explain rather than state, honest "
                        "labels on estimates, and anything that shifts layout on load.")

    return [f[k] for k in sorted(f)]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="repo root to audit")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--dimension", type=int, help="show every matching file for one dimension")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    findings = audit(root)

    if args.json:
        print(json.dumps([{
            "number": f.number, "title": f.title, "count": f.count,
            "worth_doing": f.worth_doing, "note": f.note,
            "files": f.files,
        } for f in findings], indent=2))
        return 0

    if args.dimension:
        f = next((x for x in findings if x.number == args.dimension), None)
        if not f:
            print(f"no dimension {args.dimension}", file=sys.stderr)
            return 2
        print(f"{f.number}. {f.title}\n{f.note}\n")
        for path, n in sorted(f.files.items(), key=lambda kv: -kv[1]):
            print(f"  {n:4d}  {path}")
        return 0

    print(f"\nUI polish audit — {root}\n" + "=" * 64)
    todo = [f for f in findings if f.worth_doing]
    for f in findings:
        mark = "▸" if f.worth_doing else "·"
        print(f"\n{mark} {f.number:>2}. {f.title}")
        print(f"     {f.note}")
        for path, n in f.top_files(4):
            print(f"       {n:4d}  {path}")
    print("\n" + "=" * 64)
    print(f"{len(todo)} of {len(findings)} dimensions look worth a pass: "
          + ", ".join(str(f.number) for f in todo))
    print("Counts are hypotheses — confirm in the code before changing anything.")
    print("Re-run with --dimension N to see every file for one of them.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
