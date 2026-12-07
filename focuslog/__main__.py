"""Entry point for ``python -m focuslog``."""

from __future__ import annotations

import sys

from focuslog.cli import main

if __name__ == "__main__":
    sys.exit(main())
