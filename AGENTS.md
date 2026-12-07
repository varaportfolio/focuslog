# AGENTS.md

## Language

Python 3.10+ (standard library only, zero external dependencies).

## Architecture

Modular structure:

- `focuslog/__init__.py`
- `focuslog/__main__.py`
- `focuslog/storage.py`
- `focuslog/cli.py`

Data is saved to `~/.focuslog.json`.

## Quality

- Type hints on all functions.
- Unit tests in `tests/`.

## Workflow

- Explain your plan briefly before editing files.
- Run tests automatically after every change.
