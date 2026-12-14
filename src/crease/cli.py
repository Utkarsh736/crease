"""Command line entry point."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from crease import __version__
from crease.net.policy import (
    PolicyDisabled,
    PolicyError,
    load_policy,
    policy_paths,
)

DEFAULT_POLICY_DIR = "policies"
DOCTOR_HEADER = ("source", "kind", "policy", "status")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="crease",
        description="Fetch, extract, validate and repair cricket data sources.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    commands = parser.add_subparsers(dest="command", metavar="command")

    doctor = commands.add_parser(
        "doctor",
        help="check every source policy and report what would run",
    )
    doctor.add_argument(
        "--policy-dir",
        default=DEFAULT_POLICY_DIR,
        help=f"directory of policy files (default: {DEFAULT_POLICY_DIR})",
    )
    doctor.add_argument(
        "--today",
        default=None,
        help="treat this ISO date as today, for testing expiry rules",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "doctor":
        return _doctor(Path(args.policy_dir), args.today)

    parser.print_help()
    return 0


def _doctor(directory: Path, today: str | None) -> int:
    if not directory.is_dir():
        print(f"no policy directory at {directory}")
        return 1

    paths = policy_paths(directory)
    if not paths:
        print(f"no policies in {directory}")
        return 1

    checked_on = date.fromisoformat(today) if today is not None else None
    rows: list[tuple[str, str, str, str]] = [DOCTOR_HEADER]
    refused = 0

    for path in paths:
        try:
            policy = load_policy(path, today=checked_on)
        except PolicyDisabled:
            rows.append((path.stem, "-", "-", "skipped, disabled in policy"))
        except PolicyError as exc:
            rows.append((path.stem, "-", "-", f"refused: {exc}"))
            refused += 1
        else:
            rows.append((policy.source_id, policy.kind.value, policy.version(), "ready"))

    print(_render_table(rows))
    return 1 if refused else 0


def _render_table(rows: list[tuple[str, str, str, str]]) -> str:
    widths = [max(len(row[index]) for row in rows) for index in range(len(rows[0]))]
    lines: list[str] = []
    for position, row in enumerate(rows):
        lines.append("  ".join(cell.ljust(widths[index]) for index, cell in enumerate(row)))
        if position == 0:
            lines.append("  ".join("-" * width for width in widths))
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
