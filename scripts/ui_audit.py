#!/usr/bin/env python3
"""Audit a web codebase across the twelve UI-professionalism dimensions.

Read-only. Prints counts, example files, and a verdict per dimension so you can
spend the effort where it will actually be felt — on a real codebase two or
three of the ten are usually already handled.

    python3 ui_audit.py --root .
    python3 ui_audit.py --root . --json          # machine-readable
    python3 ui_audit.py --root . --dimension 12  # one dimension, all matches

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
