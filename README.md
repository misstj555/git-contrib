# git-contrib

**Understand the history behind your codebase.**

## Author

Created by **Tyra Araba Buadoo**.

GitHub: https://github.com/misstj555

`git-contrib` is a lightweight command-line tool that explores who has worked on which files and directories in a Git repository. It uses Git's native history, works offline, and has no third-party runtime dependencies.

The goal is visibility into development history—not a leaderboard or a measure of developer productivity.

## What it does

- Identifies commit authors from Git history.
- Maps contributors to the files they have changed.
- Summarizes activity by file, including commits and added/removed line counts.
- Filters by date, author, path, and excluded file patterns.
- Optionally excludes common bot accounts and dependency lockfiles.
- Exports reports as terminal text, JSON, CSV, or HTML.
- Optionally uses `git blame` to show authorship of lines in the current version of a single file.

## Attribution philosophy

This tool reports activity recorded in Git metadata. It does not rank developers and cannot establish the full extent, effort, quality, ownership, or impact of someone's work. Commit authorship may also differ from reviewers, co-authors, pair-programming partners, or people who contributed outside the recorded commits.

Two views are deliberately kept separate:

- **Historical contributions:** commits that changed a file over the selected history.
- **Current line attribution:** line authorship reported by `git blame` for the file's current snapshot.

Neither view should be treated as definitive code ownership.

## Setup (VS Code)
1. File > Open Folder... and choose this folder.

2. Open Terminal : Terminal > New Terminal

3. Create Virtual Env.
python -m venv .venv

4. Activate the virtual environment
Windows (PowerShell): 
.\.venv\Scripts\Activate.ps1

Windows (Command Prompt): 
.venv\Scripts\activate.bat

macOS / Linux:
source .venv/bin/activate

5. Install git-contrib
python -m pip install -e .

Verify the installation:
python -m pip show git-contrib

5. Run git-contrib

Once installed and while the virtual environment is activated:
git contrib --help

Analyze a repository:
git contrib --repo "PATH_TO_REPOSITORY"

For example, on Windows: git contrib --repo "C:\Users\YourName\Documents\Projects\my-app"

** Alternative: Run as a Python module **
If Git cannot locate the installed git-contrib executable, you can bypass Git subcommand discovery:
python -m git_contrib --repo "PATH_TO_REPOSITORY"

6. Deactivate the virtual environment
When finished: deactivate

## Try it on a public repo
   git clone --shallow-since="2025-12-15" https://github.com/freeCodeCamp/freeCodeCamp.git
   git contrib --repo click --exclude-bots
   git contrib --repo click --since "1 year ago" --format html -o report.html

## Options
--since / --until   date filters
--author            filter by name or email
--path              limit to a directory, e.g. src/
--exclude-bots      hide bot accounts (Copilot, Dependabot, Renovate, ...)
--merge-names       merge people who commit under different emails
--exclude GLOB      skip files, e.g. --exclude "curriculum/**" (repeatable)
--top N             show top N contributors (default 25, 0 = all)
--format            terminal | json | csv | html
-o FILE             write output to a file
