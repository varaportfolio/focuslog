"""Command-line interface for the focuslog focus tracker."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path
from typing import Sequence

from focuslog.storage import (
    DEFAULT_TAG,
    DayTotal,
    StorageError,
    add_entry,
    daily_totals,
    load_entries,
    seed_demo_data,
)

DAILY_TARGET_MINUTES = 120
CHART_WIDTH = 28
PROGRESS_WIDTH = 30
DAYS = 7
RULE_WIDTH = 62
PARTIAL_BLOCKS = " ▏▎▍▌▋▊▉█"

RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"


def _fg(code: int) -> str:
    """Return a 256-colour foreground escape code."""
    return f"\x1b[38;5;{code}m"


GREEN = _fg(41)
AMBER = _fg(214)
RED = _fg(203)
ACCENT = _fg(81)
TAG_PALETTE: tuple[int, ...] = (39, 208, 141, 203, 81, 220, 171, 117)
BANNER_GRADIENT: tuple[int, ...] = (51, 45, 39, 33, 27)

GLYPHS: dict[str, tuple[str, ...]] = {
    "F": ("█████", "█    ", "████ ", "█    ", "█    "),
    "O": ("█████", "█   █", "█   █", "█   █", "█████"),
    "C": ("█████", "█    ", "█    ", "█    ", "█████"),
    "U": ("█   █", "█   █", "█   █", "█   █", "█████"),
    "S": ("█████", "█    ", "█████", "    █", "█████"),
    "L": ("█    ", "█    ", "█    ", "█    ", "█████"),
    "G": ("█████", "█    ", "█  ██", "█   █", "█████"),
}


class Style:
    """ANSI styling helper that degrades to plain text when disabled."""

    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def paint(self, codes: str, text: str) -> str:
        """Wrap ``text`` in ANSI ``codes`` when styling is enabled."""
        if not self.enabled or not text:
            return text
        return f"{codes}{text}{RESET}"

    def bold(self, text: str) -> str:
        """Render ``text`` in bold."""
        return self.paint(BOLD, text)

    def dim(self, text: str) -> str:
        """Render ``text`` in dim/dark style."""
        return self.paint(DIM, text)


def _configure_console() -> None:
    """Make stdout/stderr UTF-8 safe and enable ANSI on Windows consoles."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass
    if os.name == "nt":
        _enable_windows_ansi()


def _enable_windows_ansi() -> None:
    """Best-effort enabling of virtual terminal processing on Windows."""
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        if handle in (0, -1):
            return
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except Exception:  # pragma: no cover - best effort only
        pass


def _supports_color() -> bool:
    """Decide whether ANSI colour should be emitted."""
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return bool(getattr(sys.stdout, "isatty", lambda: False)())


def _banner_lines(style: Style) -> list[str]:
    """Render the block-letter FOCUSLOG banner."""
    letters = "FOCUSLOG"
    lines: list[str] = []
    for row in range(5):
        text = " ".join(GLYPHS[letter][row] for letter in letters).rstrip()
        lines.append(style.paint(BOLD + _fg(BANNER_GRADIENT[row]), text))
    return lines


def _tag_colors(totals: Sequence[DayTotal]) -> dict[str, str]:
    """Assign a stable colour to every tag present in the window."""
    tags = sorted({tag for total in totals for tag in total.tags})
    return {tag: _fg(TAG_PALETTE[index % len(TAG_PALETTE)]) for index, tag in enumerate(tags)}


def _tag_summary(
    tags: dict[str, int],
    colors: dict[str, str],
    style: Style,
    limit: int = 3,
) -> str:
    """Render ``coding 45m · review 20m`` style tag summaries."""
    if not tags:
        return ""
    ordered = sorted(tags.items(), key=lambda item: (-item[1], item[0]))
    parts = [
        f"{style.paint(colors[tag], tag)} {minutes}m" for tag, minutes in ordered[:limit]
    ]
    hidden = len(ordered) - limit
    if hidden > 0:
        parts.append(style.dim(f"+{hidden} more"))
    return " · ".join(parts)


def _bar(minutes: int, scale: int, width: int, color: str, style: Style) -> str:
    """Render a horizontal bar of exactly ``width`` visible characters."""
    if minutes <= 0:
        return " " * width
    units = min(minutes / max(scale, 1), 1.0) * width
    full = min(int(units), width)
    partial = 0
    if full < width:
        partial = int(round((units - full) * 8))
        if partial >= 8:
            full += 1
            partial = 0
    if full == 0 and partial == 0:
        partial = 1
    body = "█" * full + (PARTIAL_BLOCKS[partial] if partial else "")
    padding = max(width - len(body), 0)
    return style.paint(color, body) + " " * padding


def _progress(minutes: int, target: int, color: str, style: Style) -> str:
    """Render a fixed-width progress bar against the daily target."""
    ratio = min(minutes / target, 1.0) if target else 0.0
    filled = max(0, min(PROGRESS_WIDTH, int(round(ratio * PROGRESS_WIDTH))))
    return style.paint(color, "█" * filled) + style.paint(DIM, "░" * (PROGRESS_WIDTH - filled))


def _today_lines(total: DayTotal, sessions: int, style: Style) -> list[str]:
    """Render today's summary and progress toward the daily target."""
    minutes = total.minutes
    target = DAILY_TARGET_MINUTES
    percent = round(minutes / target * 100)
    if minutes >= target:
        color = GREEN
        status = style.paint(GREEN, f"✔ {minutes - target}m over target")
    else:
        color = AMBER if minutes >= target / 2 else RED
        status = style.paint(color, f"{target - minutes}m to go")
    session_word = "session" if sessions == 1 else "sessions"
    headline = (
        f"  {style.paint(BOLD, 'TODAY')}    "
        f"{style.paint(BOLD, f'{minutes}m')} / {target}m   "
        f"{style.paint(color, f'{percent}%')}   "
        f"{style.dim(f'{sessions} {session_word}')}"
    )
    return [headline, f"  {_progress(minutes, target, color, style)}  {status}"]


def _chart_lines(totals: Sequence[DayTotal], style: Style) -> list[str]:
    """Render the seven-day horizontal bar chart."""
    scale = max([DAILY_TARGET_MINUTES] + [total.minutes for total in totals])
    colors = _tag_colors(totals)
    today = date.today()
    lines: list[str] = []
    for total in totals:
        is_today = total.day == today
        label = total.day.strftime("%a %m-%d")
        label_text = style.paint(BOLD + ACCENT, label) if is_today else label
        marker = style.paint(ACCENT, "▸") if is_today else " "
        if total.tags:
            dominant = max(total.tags.items(), key=lambda item: (item[1], item[0]))[0]
            color = colors[dominant]
        else:
            color = DIM
        bar = _bar(total.minutes, scale, CHART_WIDTH, color, style)
        summary = _tag_summary(total.tags, colors, style)
        lines.append(
            f"  {marker} {label_text}  {bar}  "
            f"{style.paint(BOLD, f'{total.minutes:>3}m')}  {summary}".rstrip()
        )
    return lines


def _footer_line(totals: Sequence[DayTotal], style: Style) -> str:
    """Render the seven-day totals footer."""
    total = sum(item.minutes for item in totals)
    average = round(total / len(totals)) if totals else 0
    on_target = sum(1 for item in totals if item.minutes >= DAILY_TARGET_MINUTES)
    return (
        f"  7-day total {style.bold(f'{total}m')}  ·  "
        f"avg {average}m/day  ·  "
        f"{on_target}/{len(totals)} days on target"
    )


def _stats_lines(totals: Sequence[DayTotal], today_sessions: int, style: Style) -> list[str]:
    """Assemble the full ``stats`` report as a list of lines."""
    rule = "  " + style.dim("═" * RULE_WIDTH)
    lines = _banner_lines(style)
    lines.append("")
    lines.append(
        f"  {style.bold('7-day focus tracker')}  "
        f"{style.dim(f'· daily target {DAILY_TARGET_MINUTES}m')}"
    )
    lines.append(rule)
    lines.extend(_today_lines(totals[-1], today_sessions, style))
    lines.append(rule)
    lines.append(f"  {style.bold('LAST 7 DAYS')}")
    lines.extend(_chart_lines(totals, style))
    lines.append(rule)
    lines.append(_footer_line(totals, style))
    if not any(item.minutes for item in totals):
        lines.append("")
        lines.append(
            f"  {style.dim('No sessions yet — run:')} python -m focuslog seed"
        )
    return lines


def _cmd_add(args: argparse.Namespace, style: Style) -> int:
    """Handle ``focuslog add``."""
    try:
        entry = add_entry(args.task, args.minutes, args.tag, path=args.file)
    except ValueError as exc:
        print(f"  error: {exc}", file=sys.stderr)
        return 2
    totals = daily_totals(load_entries(args.file), days=DAYS, today=date.today())
    today_total = totals[-1].minutes
    percent = round(today_total / DAILY_TARGET_MINUTES * 100)
    task_label = style.bold('"' + entry.task + '"')
    print(
        f"  {style.paint(GREEN, '✔')} Logged {task_label} · "
        f"{entry.minutes}m · tag {style.paint(_fg(208), entry.tag)}"
    )
    print(f"  Today {today_total}m / {DAILY_TARGET_MINUTES}m ({percent}%)")
    return 0


def _cmd_seed(args: argparse.Namespace, style: Style) -> int:
    """Handle ``focuslog seed``."""
    entries = seed_demo_data(args.file)
    totals = daily_totals(entries, days=DAYS, today=date.today())
    total_minutes = sum(item.minutes for item in totals)
    print(
        f"  {style.paint(GREEN, '✔')} Seeded {style.bold(str(len(entries)))} demo sessions "
        f"across the last {DAYS} days"
    )
    print(
        f"  {total_minutes}m total · today {totals[-1].minutes}m / "
        f"{DAILY_TARGET_MINUTES}m"
    )
    if args.file is not None:
        print(f"  Store: {args.file}")
        print(
            f"  Next: {style.paint(ACCENT, f'python -m focuslog stats --file {args.file}')}"
        )
    else:
        print(f"  Next: {style.paint(ACCENT, 'python -m focuslog stats')}")
    return 0


def _cmd_stats(args: argparse.Namespace, style: Style) -> int:
    """Handle ``focuslog stats``."""
    entries = load_entries(args.file)
    today = date.today()
    totals = daily_totals(entries, days=DAYS, today=today)
    today_sessions = sum(1 for entry in entries if entry.day == today)
    print("\n".join(_stats_lines(totals, today_sessions, style)))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the argparse command tree."""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--no-color",
        action="store_true",
        help="disable ANSI colours (also honours the NO_COLOR env var)",
    )
    common.add_argument(
        "--file",
        type=Path,
        default=None,
        metavar="PATH",
        help="use a custom JSON store instead of ~/.focuslog.json",
    )

    parser = argparse.ArgumentParser(
        prog="focuslog",
        description="A zero-dependency terminal focus tracker.",
        epilog=(
            "examples:\n"
            '  python -m focuslog add "Deep work: parser" 45 --tag coding\n'
            "  python -m focuslog seed\n"
            "  python -m focuslog stats\n"
            "  python -m focuslog stats --file examples/sample_focuslog.json"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    add_parser = subparsers.add_parser(
        "add", parents=[common], help="log a completed focus session"
    )
    add_parser.add_argument("task", help='what you worked on, e.g. "Write tests"')
    add_parser.add_argument("minutes", type=int, help="session length in minutes")
    add_parser.add_argument(
        "--tag", default=DEFAULT_TAG, help=f"category tag (default: {DEFAULT_TAG})"
    )

    subparsers.add_parser(
        "seed", parents=[common], help="populate seven days of realistic demo data"
    )

    subparsers.add_parser(
        "stats", parents=[common], help="show today's progress and a 7-day chart"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    _configure_console()
    parser = build_parser()
    args = parser.parse_args(argv)
    style = Style(enabled=_supports_color() and not args.no_color)
    try:
        if args.command == "add":
            return _cmd_add(args, style)
        if args.command == "seed":
            return _cmd_seed(args, style)
        if args.command == "stats":
            return _cmd_stats(args, style)
    except StorageError as exc:
        print(f"  error: {exc}", file=sys.stderr)
        return 1
    parser.print_help()
    return 2
