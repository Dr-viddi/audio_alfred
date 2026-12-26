# audio_alfred

Local tool that collects the user's liked songs from YouTube, Deezer, Telegram and Shazam and saves
them as audio files. Python package in `src/audio_alfred/`, web interface in `frontend/`.

- **Frontend work:** follow `frontend/CLAUDE.md`. It is binding for everything in `frontend/`.
- **Open tasks:** `TODO.md`. Look there first when asked what is next. Tick off finished work in the
  same commit and add tasks that come up along the way.
- **Plan and decisions:** `PLAN.md`. **User guide:** `README.md`. All three in German; keep them current.
- The user writes German and runs the tool on Windows (project on the Desktop, music in `D:\Musik`).
  Commands in replies must work in PowerShell or cmd.

## Commands

| Command | What it does |
|---|---|
| `uv run --group dev pytest` | Python tests. Must pass before every commit |
| `uv run --with ruff ruff check --select E,F,W --line-length 125 src` | Lint |
| `uv run alfred gui --no-browser` | Web interface on http://127.0.0.1:8420 |
| `uv run alfred sync --dry-run` | Command line, stores nothing |

## Rules

- Never decrypt Deezer streams (copy protection). Deezer only provides song information.
- Never download a song twice and never replace files in the music folder.
- Nothing may disappear silently. Change tracks only through the methods in `db.py`, which write the
  history, and store entries that cannot be used as `skipped` with a reason.
- `config.toml`, `data/` and `imports/` are private to the user and never committed.
- Changed the API in `src/audio_alfred/web/`? Run `pnpm gen:api` and `pnpm build` in `frontend/`.
- Network services are not reachable in tests. Fake them (see `tests/conftest.py`).
- Finished work goes to `main`; the user pulls from there.
