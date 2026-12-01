#!/usr/bin/env python3
"""Sort a repo's open PRs into "already on main", "replaced" and "still relevant".

For each open PR it reports:
  - on_main:  the share of the lines the PR adds (12+ characters, per file)
              that already appear in main's copy of that file
  - files:    how many files the PR touches, how many main no longer has,
              and how many main has changed since the PR branched off
  - behind:   commits on main since the PR branched off
  - state:    GitHub's mergeable_state (dirty = conflict)

Read it as evidence, not a verdict. A high on_main usually means the work
landed through another PR. A low on_main with files main rewrote since usually
means it was replaced. A low on_main with files main never touched is work
that never landed and may still matter.

Read-only: it fetches the PRs into refs/audit/<n> and changes nothing else.

Usage:
  python3 pr_audit.py --repo owner/name --path /path/to/clone [--skip 12,15]

Needs `gh` (authenticated) and a clone of the repo. The clone must not be
shallow: in a shallow clone `git merge-base` fails and every old PR reads as
"no shared history". The script unshallows main if it has to.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys


def run(cwd: str, *args: str, check: bool = True) -> str:
    r = subprocess.run(args, cwd=cwd, capture_output=True,
                       encoding="utf-8", errors="replace")
    if check and r.returncode:
        raise SystemExit(f"failed: {' '.join(args)}\n{r.stderr[:400]}")
    return r.stdout


def gh(cwd: str, path: str):
    return json.loads(run(cwd, "gh", "api", path))


def open_prs(cwd: str, repo: str) -> list[dict]:
    prs, page = [], 1
    while True:  # page by hand: --paginate can stop after the first page
        batch = gh(cwd, f"repos/{repo}/pulls?state=open&per_page=100&page={page}")
        prs += batch
        if len(batch) < 100:
            return prs
        page += 1


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, help="owner/name")
    ap.add_argument("--path", required=True, help="local clone of the repo")
    ap.add_argument("--base", default="main")
    ap.add_argument("--skip", default="", help="comma-separated PR numbers")
    a = ap.parse_args()
    skip = {s for s in a.skip.split(",") if s}
    cwd = a.path

    if run(cwd, "git", "rev-parse", "--is-shallow-repository").strip() == "true":
        print("clone is shallow; fetching full history of", a.base, file=sys.stderr)
        run(cwd, "git", "fetch", "-q", "--unshallow", "origin", a.base)
    run(cwd, "git", "fetch", "-q", "origin", a.base)
    base = f"origin/{a.base}"

    rows = []
    for p in open_prs(cwd, a.repo):
        n = p["number"]
        if str(n) in skip:
            continue
        head = f"refs/audit/{n}"
        run(cwd, "git", "fetch", "-q", "origin", f"+refs/pull/{n}/head:{head}")
        detail = gh(cwd, f"repos/{a.repo}/pulls/{n}")
        row = dict(n=n, title=p["title"][:72], draft=p["draft"],
                   author=p["user"]["login"], updated=p["updated_at"][:10],
                   state=detail.get("mergeable_state"))
        mb = subprocess.run(["git", "merge-base", base, head], cwd=cwd,
                            capture_output=True, encoding="utf-8")
        if mb.returncode:
            row.update(on_main=None, added=None, files="?", behind="no shared history")
            rows.append(row)
            continue
        split = mb.stdout.strip()
        behind = run(cwd, "git", "rev-list", "--count", f"{split}..{base}").strip()

        added: dict[str, list[str]] = {}
        current = None
        for line in run(cwd, "git", "diff", "--unified=0", split, head).splitlines():
            if line.startswith("+++ "):
                current = line[6:] if line.startswith("+++ b/") else None
                if current:
                    added[current] = []
            elif current and line.startswith("+") and not line.startswith("+++"):
                text = line[1:].strip()
                if len(text) >= 12:
                    added[current].append(text)

        total = hit = gone = changed = 0
        for path, lines in added.items():
            shown = subprocess.run(["git", "show", f"{base}:{path}"], cwd=cwd,
                                   capture_output=True, encoding="utf-8",
                                   errors="replace")
            if shown.returncode:
                gone += 1
                on_base = set()
            else:
                on_base = {l.strip() for l in shown.stdout.splitlines()}
                touched = run(cwd, "git", "rev-list", "--count",
                              f"{split}..{base}", "--", path).strip()
                if touched != "0":
                    changed += 1
            total += len(lines)
            hit += sum(1 for l in lines if l in on_base)

        row.update(on_main=round(100 * hit / total) if total else None,
                   added=total,
                   files=f"{len(added)} (not on main {gone}, changed on main since {changed})",
                   behind=behind)
        rows.append(row)

    for r in rows:
        pct = "n/a" if r["on_main"] is None else f"{r['on_main']}%"
        print(f"#{r['n']}\ton_main {pct}\tadded {r['added']}\tfiles {r['files']}"
              f"\tbehind {r['behind']}\t{r['state']}\t"
              f"{'draft' if r['draft'] else 'ready'}\t{r['author']}\t{r['updated']}\t{r['title']}")


if __name__ == "__main__":
    main()
