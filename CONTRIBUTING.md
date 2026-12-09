# Contributing to RepoFerry

- Core logic lives in `repoferry/core` and must never import Qt. The GUI (`repoferry/gui`) only drives the core.
- All GUI strings go through `tr()` in `repoferry/gui/strings.py`. To add a language, add a catalog there.
- Run `python -m pytest tests` before opening a pull request (GUI tests run headless via `QT_QPA_PLATFORM=offscreen`).
- Android code is in `android/` (Kotlin, Jetpack Compose). Keep behaviour in sync with the Python engine.
- Keep GUI code compatible with both PySide6 and PySide2 (import Qt via `repoferry.qtcompat.*`, never `PySide6` directly; avoid QObject member names like `event`/`emit`) and with Python 3.8 syntax (no `X | Y` types, no `list[str]` annotations).
