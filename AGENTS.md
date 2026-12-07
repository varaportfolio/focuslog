# AGENTS.md

## Language

Python 3.10+.

- The core CLI (`focuslog/cli.py`, `focuslog/storage.py`) uses the standard library only.
- The web tier (`focuslog/api.py`) uses FastAPI and uvicorn, declared in `requirements.txt`. No other external dependencies are allowed.

## Architecture

Modular structure:

- `focuslog/__init__.py`
- `focuslog/__main__.py`
- `focuslog/storage.py` — persistence and aggregation
- `focuslog/cli.py` — `add` / `seed` / `stats`
- `focuslog/api.py` — FastAPI REST API, reusing `focuslog.storage`
- `frontend/index.html`, `frontend/style.css`, `frontend/app.js` — dashboard served at `/`

Data is saved to `~/.focuslog.json`, shared by the CLI and the web API.

## Quality

- Type hints on all functions.
- Unit tests in `tests/` (including API tests in `tests/test_api.py`).
- Run the full suite after every change:

  ```
  python -m unittest discover -s tests -t . -v
  ```

## Workflow

- Explain your plan briefly before editing files.
- Run tests automatically after every change.
- Run the web app with `uvicorn focuslog.api:app --reload` and open `http://127.0.0.1:8000`.
