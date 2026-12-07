# focuslog

A zero-dependency terminal focus tracker that makes deep-work time visible.

**Repository:** [https://github.com/varaportfolio/focuslog](https://github.com/varaportfolio/focuslog)

```
█████ █████ █████ █   █ █████ █     █████ █████
█     █   █ █     █   █ █     █     █   █ █
████  █   █ █     █   █ █████ █     █   █ █  ██
█     █   █ █     █   █     █ █     █   █ █   █
█     █████ █████ █████ █████ █████ █████ █████

  7-day focus tracker  · daily target 120m
  ══════════════════════════════════════════
  TODAY    120m / 120m   100%   4 sessions
  ██████████████████████████████  ✔ 0m over target
  ══════════════════════════════════════════
  LAST 7 DAYS
  ▸ Mon 12-07  █████████████████████▋        120m  coding 45m · demo 30m · writing 25m · +1 more
  ...
```

## Project overview (5W1H)

| | |
|---|---|
| **Who** | Developers, students, and makers who want lightweight accountability for focused work without yet another SaaS dashboard. |
| **What** | A Python CLI that logs focus sessions (`task`, `minutes`, `tag`, `timestamp`) and renders today's progress against a 120-minute target plus a colourised 7-day bar chart. |
| **When** | Log a session right after each work block; review `stats` daily for a nudge and weekly to spot trends. |
| **Where** | Any terminal with Python 3.10+ (Linux, macOS, Windows). Data lives locally in `~/.focuslog.json`; the source lives on GitHub at [varaportfolio/focuslog](https://github.com/varaportfolio/focuslog). |
| **Why** | Focus time is invisible until it is measured. focuslog keeps the feedback loop instant and private, with no accounts, no sync, and **zero external dependencies**. |
| **How** | Three commands (`add`, `seed`, `stats`) over a single JSON store, rendered with ANSI colours and Unicode block characters, with automatic UTF-8 handling on Windows consoles. |

## Quick start

```bash
git clone https://github.com/varaportfolio/focuslog.git
cd focuslog
```

### Option A — instant demo from the bundled dataset (read-only)

```bash
python -m focuslog stats --file examples/sample_focuslog.json
```

`--file` points the CLI at `examples/sample_focuslog.json` (26 realistic sessions
across seven days). This is a **read-only preview**: your own
`~/.focuslog.json` is never created or modified.

### Option B — seed your own live demo

```bash
python -m focuslog seed
python -m focuslog stats
```

`seed` replaces `~/.focuslog.json` with a fresh seven-day sample history
(including today, sitting just under the 120m target so the dashboard has
something to show). Run it again any time to reset the demo.

### Track real sessions

```bash
python -m focuslog add "Deep work: parser" 45 --tag coding
python -m focuslog add "Code review" 20          # tag defaults to "general"
python -m focuslog stats
```

## Commands

| Command | Description |
|---|---|
| `python -m focuslog add "<task>" <minutes> [--tag <tag>]` | Log a completed focus session (tag defaults to `general`). |
| `python -m focuslog seed` | Replace the store with seven days of realistic demo data, today included. |
| `python -m focuslog stats` | Show the FOCUSLOG banner, today vs. the 120m target, and a 7-day bar chart with per-day tag breakdowns. |

All commands accept `--file PATH` to target a different JSON store and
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
timestamps are stored as local ISO-8601 strings.

## Project layout

```
focuslog/
├── focuslog/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py          # argparse commands, banner, chart, colours
│   └── storage.py      # Entry model, JSON load/save, aggregation, seeding
├── examples/
│   └── sample_focuslog.json   # bundled 7-day demo dataset
├── tests/
│   ├── test_storage.py
│   └── test_cli.py
├── AGENTS.md
└── README.md
```

## Requirements

- Python 3.10+
- Standard library only — nothing to install

## Tests

```bash
python -m unittest discover -s tests -t . -v
```

The suite covers storage round-trips, validation, daily aggregation, the
sample-data seeder, and CLI smoke tests (including `--file`).
