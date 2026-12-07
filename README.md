# FocusLog

A focus tracker with a zero-dependency Python CLI **and** a modern dark-mode web
dashboard. Log deep-work sessions from the terminal or the browser; both read
and write the same local store at `~/.focuslog.json`.

**Repository:** [https://github.com/varaportfolio/focuslog](https://github.com/varaportfolio/focuslog)

```
█████ █████ █████ █   █ █████ █     █████ █████
█     █   █ █     █   █ █     █     █   █ █
████  █   █ █     █   █ █████ █     █   █ █  ██
█     █   █ █     █   █     █ █     █   █ █   █
█     █████ █████ █████ █████ █████ █████ █████

  7-day focus tracker  · daily target 120m
  TODAY    120m / 120m   100%   4 sessions
  ██████████████████████████████  ✔ 0m over target
  LAST 7 DAYS
  ▸ Mon 12-07  █████████████████████▋        120m  coding 45m · demo 30m · writing 25m · +1 more
```

## Project overview (5W1H)

| | |
|---|---|
| **Who** | Developers, students, and makers who want lightweight accountability for focused work without a SaaS account. |
| **What** | A focus log with two front ends: a terminal CLI (`add` / `seed` / `stats`) and a responsive browser dashboard with live progress, a 7-day chart, session logging, and recent history. |
| **When** | Log a session right after each work block; check the dashboard during the day; review the 7-day chart weekly. |
| **Where** | Any machine with Python 3.10+. The CLI runs anywhere; the dashboard runs at `http://127.0.0.1:8000`. Data stays local in `~/.focuslog.json`; source lives at [varaportfolio/focuslog](https://github.com/varaportfolio/focuslog). |
| **Why** | Focus time is invisible until it is measured. FocusLog keeps the feedback loop instant and private, with no accounts, no cloud sync, and no telemetry. |
| **How** | A shared JSON store behind `focuslog/storage.py`, rendered by an ANSI terminal UI (`focuslog/cli.py`) and a FastAPI API (`focuslog/api.py`) serving a vanilla HTML/CSS/JS dashboard. |

## Quick start (CLI only, nothing to install)

```bash
git clone https://github.com/varaportfolio/focuslog.git
cd focuslog
```

```bash
python -m focuslog seed                      # 7 days of demo data
python -m focuslog stats                     # terminal dashboard
python -m focuslog add "Deep work: parser" 45 --tag coding
```

### Instant demo from the bundled dataset (read-only)

```bash
python -m focuslog stats --file examples/sample_focuslog.json
```

`--file` points the CLI at `examples/sample_focuslog.json` (26 realistic sessions
across seven days). This is a read-only preview: your own `~/.focuslog.json` is
never created or modified.

## Web dashboard

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn focuslog.api:app --reload
```

Open **<http://127.0.0.1:8000>** — the dashboard is served directly by FastAPI.

The dashboard includes:

- **Header** with a live API status indicator and a one-click **Seed Demo Data** button.
- **Today's Progress** — minutes logged vs. the 120m target with an animated progress bar.
- **7-Day Focus chart** — a canvas bar chart stacked by tag, with hover breakdowns and a legend.
- **Log Session form** — task, minutes, and tag (with suggestions); submits without a page reload and refreshes every card.
- **Recent Sessions** — newest-first list with tag pills and relative timestamps.

Interactive API docs are available at <http://127.0.0.1:8000/docs>.

### API endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/stats` | Today's minutes, the 120m target, 7-day daily totals with tag breakdowns, and total sessions. |
| `GET` | `/api/sessions?limit=10` | Recent sessions, newest first. |
| `POST` | `/api/sessions` | Validate and save a session: `{"task": "...", "minutes": 45, "tag": "coding"}`. |
| `POST` | `/api/seed` | Replace the store with seven days of realistic demo data. |
| `GET` | `/api/health` | Liveness probe with the app version. |
| `GET` | `/` | The dashboard (`frontend/` static files). |

Errors are JSON: `422` for validation problems, `500` for store read/write
failures. Because the API reuses `focuslog/storage.py`, sessions logged in the
browser appear immediately in `python -m focuslog stats`, and vice versa.

## CLI commands

| Command | Description |
|---|---|
| `python -m focuslog add "<task>" <minutes> [--tag <tag>]` | Log a completed focus session (tag defaults to `general`). |
| `python -m focuslog seed` | Replace the store with seven days of realistic demo data, today included. |
| `python -m focuslog stats` | FOCUSLOG banner, today vs. the 120m target, and a 7-day bar chart with tag breakdowns. |

All CLI commands accept `--file PATH` to target another JSON store and
`--no-color` to disable ANSI styling (the `NO_COLOR` env var also works).

## Data format

```json
{
  "version": 1,
  "entries": [
    {
      "task": "Deep work: ship v0.1",
      "minutes": 45,
      "tag": "coding",
      "timestamp": "2026-12-07T08:10:00"
    }
  ]
}
```

Writes are atomic (temp file + rename), the file is validated on load, and
timestamps are stored as local ISO-8601 strings. The same file powers the CLI
and the web dashboard.

## Project layout

```
focuslog/
├── focuslog/
│   ├── __init__.py
│   ├── __main__.py
│   ├── api.py          # FastAPI app, REST endpoints, static dashboard mount
│   ├── cli.py          # argparse commands, banner, chart, colours
│   └── storage.py      # Entry model, JSON load/save, aggregation, seeding
├── frontend/
│   ├── index.html
│   ├── style.css
│   └── app.js
├── examples/
│   └── sample_focuslog.json
├── tests/
│   ├── test_api.py
│   ├── test_cli.py
│   └── test_storage.py
├── requirements.txt
├── AGENTS.md
└── README.md
```

## Requirements

- **CLI:** Python 3.10+ — standard library only, nothing to install.
- **Web dashboard:** Python 3.10+ plus FastAPI and uvicorn:
  ```bash
  pip install -r requirements.txt
  ```

## Tests

```bash
python -m unittest discover -s tests -t . -v
```

The suite covers storage round-trips, validation, daily aggregation, the sample
seeder, CLI smoke tests (including `--file`), and the REST API (stats, sessions,
seeding, validation, and static asset serving). API tests skip automatically if
the web extras are not installed.
