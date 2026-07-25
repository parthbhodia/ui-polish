#!/usr/bin/env python3
"""Snap stray font sizes onto a type ladder.

Fast-built apps accumulate thirty-odd distinct font sizes, including half-pixel
steps like 12.5 and 13.5 that no design intends. Snapping them is a large diff
with essentially no visual delta — a half-pixel move is imperceptible — which
is exactly what makes it safe to do mechanically.

    # See what would change, grouped by file. Always start here.
    python3 snap_font_sizes.py --root . --dry-run

    # Apply, exempting the surfaces whose sizes are print metrics.
    python3 snap_font_sizes.py --root . \\
        --exclude 'src/print/**' --exclude 'src/components/ResumePreview.tsx'

    # Snap every off-ladder size, not just fractional ones (bigger visual delta —
    # review the dry run carefully before using this).
    python3 snap_font_sizes.py --root . --all-sizes --dry-run

THE EXEMPTION MATTERS MORE THAN THE SNAP. Any surface whose CSS drives a
generated document — a résumé preview, an invoice, a report exported through
headless Chromium — owns its sizes as print metrics. Moving one by 0.5px
repaginates the output. Pass those paths to --exclude, and pin the list with a
test so the next codemod cannot quietly widen it.
"""

from __future__ import annotations

import argparse
import re
import sys
from fnmatch import fnmatch
from pathlib import Path

DEFAULT_LADDER = [10, 11, 12, 13, 14, 16, 18, 20, 24, 30, 36, 48]
DEFAULT_SUFFIXES = [".ts", ".tsx", ".js", ".jsx", ".vue", ".svelte", ".css", ".scss"]
SKIP_DIRS = {"node_modules", ".next", ".nuxt", "dist", "build", "out", ".git", "coverage"}


def snap(px: float, ladder: list[int]) -> int:
    """Nearest step. Ties round UP so a half-pixel size never shrinks."""
    best, best_delta = ladder[0], float("inf")
    for step in ladder:
        delta = abs(step - px)
        if delta < best_delta or (delta == best_delta and step > px):
            best, best_delta = step, delta
    return best


def excluded(rel: str, patterns: list[str]) -> bool:
    return any(fnmatch(rel, pat) or rel.startswith(pat.rstrip("*/")) for pat in patterns)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".")
    ap.add_argument("--dry-run", action="store_true", help="report without writing")
    ap.add_argument("--exclude", action="append", default=[],
                    help="glob or path prefix to leave alone; repeatable. Use for print/PDF surfaces.")
    ap.add_argument("--ladder", help="comma-separated sizes (default: %s)" % ",".join(map(str, DEFAULT_LADDER)))
    ap.add_argument("--all-sizes", action="store_true",
                    help="snap every off-ladder size, not only fractional ones")
    ap.add_argument("--suffix", action="append", default=None, help="file suffixes to scan; repeatable")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    ladder = sorted(int(x) for x in args.ladder.split(",")) if args.ladder else DEFAULT_LADDER
    suffixes = args.suffix or DEFAULT_SUFFIXES

    # Inline style objects, CSS declarations, and Tailwind arbitrary values.
    number = r"\d+\.\d+" if not args.all_sizes else r"\d+(?:\.\d+)?"
    patterns = [
        (re.compile(rf"(fontSize:\s*)({number})\b"), lambda m, v: f"{m.group(1)}{v}"),
        (re.compile(rf"(font-size:\s*)({number})px"), lambda m, v: f"{m.group(1)}{v}px"),
        (re.compile(rf"text-\[({number})px\]"), lambda m, v: f"text-[{v}px]"),
    ]

    changed_files = 0
    changed_sites = 0
    skipped: list[str] = []
    report: list[tuple[int, str, str]] = []

    for path in sorted(root.rglob("*")):
        if path.suffix not in suffixes or not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        rel = path.relative_to(root).as_posix()
        if excluded(rel, args.exclude):
            skipped.append(rel)
            continue

        try:
            src = path.read_text()
        except (OSError, UnicodeDecodeError):
            continue

        moves: list[str] = []
        out = src
        for pattern, render in patterns:
            def repl(m: re.Match, render=render) -> str:
                old = float(m.group(2) if m.lastindex and m.lastindex >= 2 else m.group(1))
                new = snap(old, ladder)
                if new == old:
                    return m.group(0)
                moves.append(f"{old}→{new}")
                return render(m, new)
            out = pattern.sub(repl, out)

        if moves:
            changed_files += 1
            changed_sites += len(moves)
            report.append((len(moves), rel, ", ".join(sorted(set(moves)))))
            if not args.dry_run:
                path.write_text(out)

    for n, rel, moves in sorted(report, reverse=True):
        print(f"{n:4d}  {rel}\n      {moves}")

    verb = "would change" if args.dry_run else "changed"
    print(f"\n{changed_sites} sites {verb} across {changed_files} files")
    if skipped:
        print(f"{len(skipped)} file(s) excluded: " + ", ".join(skipped[:8])
              + (" …" if len(skipped) > 8 else ""))
    else:
        print("No exclusions passed. If this app generates PDFs or printed "
              "documents from its own DOM, stop and exempt those files first.")
    if args.dry_run:
        print("\nDry run — nothing written. Re-run without --dry-run to apply.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
