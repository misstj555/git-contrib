"""git-contrib: see who worked on what, straight from Git history.

Install (editable):  pip install -e .
Then run:            git contrib            (Git finds `git-contrib` on PATH)
Or without install:  python -m git_contrib
"""
import argparse
import csv
import html
import io
import json
import subprocess
import sys
import unicodedata
from collections import defaultdict

SEP = "@@COMMIT@@"
BAR_WIDTH = 30
NAME_WIDTH = 24
BOT_HINTS = ("[bot]", "copilot", "dependabot", "renovate", "github-actions")
LOCKFILES = ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "poetry.lock", "Cargo.lock")


def display_width(text):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def fit(text, width):
    """Truncate/pad to a fixed display width (handles CJK and emoji)."""
    out, w = "", 0
    for c in text:
        cw = 2 if unicodedata.east_asian_width(c) in "WF" else 1
        if w + cw > width:
            break
        out, w = out + c, w + cw
    return out + " " * (width - w)


# ---------- Git access ----------
def run_git(repo, args):
    try:
        proc = subprocess.run(
            ["git", "-C", repo, *args],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", check=True,
        )
    except FileNotFoundError:
        sys.exit("Error: git is not installed or not on PATH.")
    except subprocess.CalledProcessError as e:
        sys.exit("Error: " + (e.stderr.strip() or "git command failed"))
    return proc.stdout


def is_shallow(repo):
    return run_git(repo, ["rev-parse", "--is-shallow-repository"]).strip() == "true"


def collect(repo, since=None, until=None, author=None, path=None,
            include_merges=False, exclude_bots=False, merge_names=False,
            exclude=None, include_lockfiles=False):
    """Parse `git log --numstat` into per-author stats."""
    args = ["log", "--use-mailmap", "--no-renames", "--numstat",
            f"--format={SEP}%H|%aE|%aI|%P|%aN"]
    if not include_merges:
        args.append("--no-merges")
    if since:
        args.append(f"--since={since}")
    if until:
        args.append(f"--until={until}")
    if author:
        args.append(f"--author={author}")
    excludes = list(exclude or [])
    if not include_lockfiles:
        excludes += [f"**/{n}" for n in LOCKFILES]
    if path or excludes:
        args += ["--", path or "."]
        args += [f":(exclude,glob){e}" for e in excludes]

    shallow = is_shallow(repo)
    skipped_boundary = 0

    authors = {}
    current = None
    skip_lines = False
    for line in run_git(repo, args).splitlines():
        if line.startswith(SEP):
            _, email, date, parents, name = line[len(SEP):].split("|", 4)
            skip_lines = False
            low = name.lower()
            if exclude_bots and (any(h in low for h in BOT_HINTS) or "bot@" in email.lower()):
                current = None
                continue
            if shallow and not parents.strip():
                # Oldest commit of a shallow clone looks like "the whole repo was added".
                skip_lines = True
                skipped_boundary += 1
            key = low.strip() if merge_names else email.lower()
            a = authors.setdefault(key, {
                "name": name, "email": key, "commits": 0, "added": 0,
                "removed": 0, "files": set(), "dirs": defaultdict(int),
                "first": date, "last": date,
            })
            a["commits"] += 1
            a["first"] = min(a["first"], date)
            a["last"] = max(a["last"], date)
            current = a
        elif line.strip() and current is not None and not skip_lines:
            parts = line.split("\t")
            if len(parts) != 3 or parts[0] == "-":  # binary files show "-"
                continue
            add, rem, fpath = int(parts[0]), int(parts[1]), parts[2]
            current["added"] += add
            current["removed"] += rem
            current["files"].add(fpath)
            top = fpath.split("/")[0] if "/" in fpath else "(root)"
            current["dirs"][top] += add + rem
    if skipped_boundary:
        print(f"Note: shallow clone detected; line counts for {skipped_boundary} "
              "boundary commit(s) were skipped (they would show the whole repo as added).",
              file=sys.stderr)
    return sorted(authors.values(), key=lambda a: a["commits"], reverse=True)


def directory_owners(authors, top_n=3):
    """For each top-level directory, who changed the most lines."""
    table = defaultdict(list)
    for a in authors:
        for d, lines in a["dirs"].items():
            table[d].append((a["name"], lines))
    return {d: sorted(v, key=lambda x: -x[1])[:top_n] for d, v in sorted(table.items())}


# ---------- Renderers ----------
def bar(value, maximum):
    filled = int(BAR_WIDTH * value / maximum) if maximum else 0
    return "█" * filled + "░" * (BAR_WIDTH - filled)


def render_terminal(authors, top_n=25):
    if not authors:
        return "No commits matched your filters."
    out = []
    total = sum(a["commits"] for a in authors)
    top = authors[0]["commits"]
    shown = authors[:top_n] if top_n else authors
    out.append(f"\nCONTRIBUTORS ({len(authors)} people, {total} commits)\n")
    for a in shown:
        pct = 100 * a["commits"] / total
        out.append(f"{fit(a['name'], NAME_WIDTH)} {bar(a['commits'], top)} "
                   f"{a['commits']:>5} ({pct:4.1f}%)  +{a['added']}/-{a['removed']}")
    rest = authors[len(shown):]
    if rest:
        out.append(f"... and {len(rest)} more contributors "
                   f"({sum(a['commits'] for a in rest)} commits). Use --top 0 to show everyone.")
    out.append("\nWHO WORKED ON WHAT (top authors per directory, by lines changed)\n")
    for d, owners in directory_owners(authors).items():
        who = ", ".join(f"{n} ({l})" for n, l in owners)
        out.append(f"{d:<24} {who}")
    return "\n".join(out)


def render_json(authors):
    clean = [{**a, "files": len(a["files"]), "dirs": dict(a["dirs"])} for a in authors]
    return json.dumps(clean, indent=2)


def render_csv(authors):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["name", "email", "commits", "lines_added", "lines_removed",
                "files_touched", "first_commit", "last_commit"])
    for a in authors:
        w.writerow([a["name"], a["email"], a["commits"], a["added"],
                    a["removed"], len(a["files"]), a["first"], a["last"]])
    return buf.getvalue()


def render_html(authors, top_n=25):
    top = authors[0]["commits"] if authors else 1
    all_authors, authors = authors, (authors[:top_n] if top_n else authors)
    rows = "".join(
        f"<tr><td>{html.escape(a['name'])}</td>"
        f"<td><div class='bar' style='width:{100 * a['commits'] / top:.1f}%'></div></td>"
        f"<td>{a['commits']}</td><td>+{a['added']} / -{a['removed']}</td></tr>"
        for a in authors)
    owners = "".join(
        f"<tr><td>{html.escape(d)}</td><td>"
        f"{html.escape(', '.join(f'{n} ({l})' for n, l in o))}</td></tr>"
        for d, o in directory_owners(all_authors).items())
    return f"""<!doctype html><meta charset="utf-8"><title>git-contrib</title>
<style>
:root{{--bg:#fff;--fg:#1a1a1a;--bar:#3b82f6;--line:#ddd}}
@media(prefers-color-scheme:dark){{:root{{--bg:#16181d;--fg:#e8e8e8;--bar:#60a5fa;--line:#333}}}}
body{{font:15px system-ui;background:var(--bg);color:var(--fg);max-width:900px;margin:2rem auto;padding:0 1rem}}
table{{width:100%;border-collapse:collapse;margin-bottom:2rem}}
td{{padding:6px 8px;border-bottom:1px solid var(--line)}}
.bar{{background:var(--bar);height:14px;border-radius:3px}}
</style>
<h1>Contributors</h1><table>{rows}</table>
<h2>Who worked on what</h2><table>{owners}</table>"""


# ---------- CLI ----------
def main(argv=None):
    p = argparse.ArgumentParser(prog="git contrib",
                                description="Show who worked on what in a Git repo.")
    p.add_argument("--repo", default=".", help="path to the repo (default: current dir)")
    p.add_argument("--since", help='e.g. "2 weeks ago" or 2026-01-01')
    p.add_argument("--until")
    p.add_argument("--author", help="filter by author name/email pattern")
    p.add_argument("--path", help="only count changes under this path, e.g. src/")
    p.add_argument("--include-merges", action="store_true")
    p.add_argument("--exclude-bots", action="store_true")
    p.add_argument("--merge-names", action="store_true",
                   help="treat the same name (any case) as one person, even with different emails")
    p.add_argument("--exclude", action="append", metavar="GLOB",
                   help='skip files matching a glob, e.g. --exclude "curriculum/**" (repeatable)')
    p.add_argument("--include-lockfiles", action="store_true",
                   help="count lockfiles (ignored by default)")
    p.add_argument("--top", type=int, default=25,
                   help="show only the top N contributors in terminal/html (0 = all)")
    p.add_argument("--format", choices=["terminal", "json", "csv", "html"], default="terminal")
    p.add_argument("-o", "--output", help="write to a file instead of stdout")
    args = p.parse_args(argv)

    authors = collect(args.repo, args.since, args.until, args.author, args.path,
                      args.include_merges, args.exclude_bots, args.merge_names,
                      args.exclude, args.include_lockfiles)
    if args.format in ("terminal", "html"):
        result = {"terminal": render_terminal, "html": render_html}[args.format](authors, args.top)
    else:
        result = {"json": render_json, "csv": render_csv}[args.format](authors)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(result)
        print(f"Wrote {args.output}")
    else:
        print(result)


if __name__ == "__main__":
    main()
