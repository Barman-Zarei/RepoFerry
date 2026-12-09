# RepoFerry

Migrate GitHub repositories (and their data) between accounts and organizations.
**Desktop** (Python + Qt; Windows 7+, Linux, macOS) and **Android** (Kotlin + Jetpack Compose).

## What gets migrated
| Resource | Support |
|---|---|
| Git history, branches, tags, labels, milestones | Full |
| Issues, issue comments | Partial: author/date recorded in the body, assignees not migrated |
| Pull requests | Partial: recreated as issues (GitHub's API cannot import PRs) |
| Releases | Partial: notes and tags; binary assets are not copied |
| Wiki | Partial: destination wiki must be initialised once in the GitHub UI |
| PR reviews, Discussions (+comments) | Not supported (no public API); listed in the report |

Every migration produces a JSON and HTML report. Interrupted, failed or cancelled jobs can be **resumed**; already
migrated items (including each issue) are skipped, so nothing is duplicated.

## Desktop
Supported: **Windows 7 SP1 and newer**, Linux, macOS. The same GUI code runs on two Qt stacks:

| Target | Python | Qt binding | Requirements file |
|---|---|---|---|
| Windows 10/11, Linux, macOS | 3.10+ | PySide6 (Qt 6) | `requirements.txt` |
| **Windows 7 SP1 / 8 / 8.1** | **3.8** (last version that runs on Win 7) | PySide2 (Qt 5.15) | `requirements-win7.txt` |

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt                        # on Windows 7: pip install -r requirements-win7.txt
pip install -r requirements-dev.txt
python run_gui.py                                      # or: python -m repoferry.gui
python -m pytest tests                                 # headless tests
python scripts/build_desktop.py                        # standalone app in dist/ (run once per OS)
```
Requirements: `git` on PATH (history and wiki migration use it). Linux may need `libxcb-cursor0`.
Tokens are stored in the OS keyring. Create a token (GitHub → Settings → Developer settings) with the `repo` scope
(+ `read:org` for organizations) and add it under **Settings → GitHub authentication**.

**Windows 7 notes:** install Service Pack 1 and the Universal C Runtime update (KB2999226). Recent Git for Windows
releases no longer support Windows 7, so install an older release if the installer refuses to run. The Win 7 build uses
PyInstaller 5.x; do not upgrade it to 6.x for that target.

Optional CLI: `REPOFERRY_SRC_TOKEN=... REPOFERRY_DEST_TOKEN=... python -m repoferry.cli migrate --src-owner A --dest-owner B --repos r1,r2`

## Automated builds (GitHub Actions)
`.github/workflows/build.yml` tests and builds everything on GitHub's servers:

| Artifact | Built on | Stack |
|---|---|---|
| `RepoFerry-windows7-x64.zip` | Windows, Python 3.8 | PySide2 + PyInstaller 5.13 (runs on Win 7+) |
| `RepoFerry-windows-x64.zip` | Windows, Python 3.12 | PySide6 |
| `RepoFerry-linux-x64.tar.gz` | Ubuntu 22.04 | PySide6 |
| `RepoFerry-macos-arm64.zip`, `RepoFerry-macos-x64.zip` | macOS | PySide6 (unsigned `.app`) |
| `RepoFerry-android-debug.apk` | Ubuntu | Gradle (debug-signed) |

- Every push and pull request runs the tests on both stacks (3.12 + PySide6 and 3.8 + PySide2) and builds all artifacts;
  download them from the run page → **Artifacts**.
- To publish a release: `git tag v0.1.0 && git push origin v0.1.0`. The workflow attaches all files to a GitHub Release.
- You can also start a build by hand: **Actions → Build → Run workflow**.
- The macOS Intel job is marked experimental because GitHub renames/retires runner images; update `os:` if it fails.
- The Android job is allowed to fail without blocking the release (the Android code has not been compiled by its
  author); open its log if it fails. macOS builds are unsigned: right-click → Open the first time.

## Android
See `android/README.md`.

## Layout
```
repoferry/core   migration engine, GitHub client, SQLite storage, reports (no UI code)
repoferry/gui    Qt interface (pages, theme, workers, strings)
repoferry/qtcompat  PySide6/PySide2 switch
android/         Kotlin app
tests/           core + GUI tests
.github/workflows  CI: tests + builds for every platform
```
License: MIT.
