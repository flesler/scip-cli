"""CLI entry point for scip-cli."""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import sqlite3
import sys
from collections.abc import Callable

from . import __version__
from .analyze.check_catalog import SLOP_CHECK_BUNDLE
from .cli_args import (
    add_limit_argument,
    add_names_only_argument,
    add_path_argument,
    add_paths_only_argument,
    positive_int,
)
from .commands import analyze, code, deps, members, query, rdeps, refs, reindex, search, skill, symbols
from .symbols import SymbolKind

# Set up debug logging based on SCIP_CLI_DEBUG env var
if os.environ.get("SCIP_CLI_DEBUG"):
    logging.basicConfig(level=logging.DEBUG, format="%(name)s: %(message)s", stream=sys.stderr)
else:
    logging.disable(logging.DEBUG)


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser (shared with doc-parity tests)."""
    parser = argparse.ArgumentParser(
        prog="scip-cli",
        description="Fast code intelligence via SCIP indexes",
        epilog="AI agents: run 'scip-cli skill' for quick reference",
    )
    parser.add_argument("--version", action="store_true", help="Show version and install path")
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # refs
    refs_parser = subparsers.add_parser("refs", help="Find references to a symbol")
    refs_parser.add_argument("symbol", nargs="+", help="Symbol name(s)")
    add_limit_argument(refs_parser, default=10, help_suffix="reference lines")
    add_path_argument(refs_parser)
    add_paths_only_argument(refs_parser)

    # code
    code_parser = subparsers.add_parser("code", help="Find symbol definition")
    code_parser.add_argument("--kind", choices=SymbolKind.filterable_values(), help="Filter by kind")
    add_limit_argument(code_parser, default=10, help_suffix="matching symbols")
    add_path_argument(code_parser)
    code_parser.add_argument(
        "--max-lines",
        type=int,
        default=None,
        metavar="N",
        help="Max source lines per definition body (default: 80, env SCIP_CLI_MAX_DEF_LINES). Use 0 for unlimited.",
    )
    code_parser.add_argument(
        "--full",
        action="store_true",
        help="Show full definition (equivalent to --max-lines 0)",
    )
    code_parser.add_argument(
        "--offset",
        type=int,
        default=0,
        metavar="N",
        help="Skip first N lines of definition (use with --max-lines for pagination)",
    )
    code_parser.add_argument(
        "--snippet",
        action="store_true",
        help="Show only file, line range, and first line (not full body)",
    )
    code_parser.add_argument(
        "--line-numbers",
        "-n",
        action="store_true",
        help="Prefix each line with its line number",
    )
    code_parser.add_argument("symbol", nargs="+", help="Symbol name(s)")

    # search
    search_parser = subparsers.add_parser("search", help="Search symbols by pattern")
    search_parser.add_argument("--kind", choices=SymbolKind.filterable_values(), help="Filter by kind")
    add_limit_argument(search_parser, default=10)
    add_path_argument(search_parser)
    add_names_only_argument(search_parser)
    add_paths_only_argument(search_parser)
    search_parser.add_argument("pattern", nargs="+", help="Search pattern(s), matched with OR logic")

    # symbols
    symbols_parser = subparsers.add_parser("symbols", help="List symbols in a file")
    add_limit_argument(symbols_parser, default=10, help_suffix="symbols")
    add_path_argument(symbols_parser)
    symbols_parser.add_argument("file", help="File path or pattern")
    symbols_parser.add_argument(
        "--freq",
        action="store_true",
        help="Sort symbols by frequency (most common first)",
    )

    # rdeps
    rdeps_parser = subparsers.add_parser("rdeps", help="Find reverse dependencies of a file")
    add_limit_argument(rdeps_parser, default=10, help_suffix="importer files")
    add_path_argument(rdeps_parser)
    rdeps_parser.add_argument("file", help="File path or pattern")

    # deps
    deps_parser = subparsers.add_parser("deps", help="Find outbound dependencies (what a symbol/file calls)")
    add_limit_argument(deps_parser, default=10, help_suffix="dependencies")
    add_path_argument(deps_parser)
    add_paths_only_argument(deps_parser)
    deps_parser.add_argument("target", help="Symbol name or file path")

    # members
    members_parser = subparsers.add_parser("members", help="List members of a class/interface")
    add_limit_argument(members_parser, default=10, help_suffix="members")
    add_path_argument(members_parser)
    add_names_only_argument(members_parser)
    members_parser.add_argument("symbol", help="Symbol name")

    # skill
    query_parser = subparsers.add_parser("query", help="Run SQL against the project index database")
    query_parser.add_argument("sql", nargs="+", help="SQL to execute")
    query_parser.add_argument(
        "--format",
        choices=("tsv", "csv", "json"),
        default="tsv",
        help="Output format (default: tsv)",
    )
    query_parser.add_argument(
        "--write",
        action="store_true",
        help="Allow INSERT/UPDATE/DELETE (default: read-only)",
    )

    skill_parser = subparsers.add_parser("skill", help="Install or dump the scip-cli SKILL.md")
    skill_parser.add_argument("path", nargs="?", help="Optional file path to write to (creates dirs)")

    # analyze
    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Run SQL-based analysis (project, file, or symbol)",
        epilog=(
            f"All --check names: scip-cli analyze --list-checks. "
            f"Example glue/slop pass: --check {SLOP_CHECK_BUNDLE} --priority high,low"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    analyze_parser.add_argument(
        "target",
        nargs="?",
        help="Omit for project-wide; directory for scoped project + per-file; file or symbol for focused checks",
    )
    add_path_argument(analyze_parser)
    add_limit_argument(analyze_parser, default=20, help_suffix="result rows total")
    analyze_parser.add_argument(
        "--per-check-limit",
        type=positive_int(),
        default=None,
        metavar="N",
        help="Max rows per check (default: unlimited). --limit remains the global row budget",
    )
    analyze_parser.add_argument(
        "--include-tests",
        action="store_true",
        help="Include tests/, *.test.*, *.spec.* paths in project-wide analyze (default: skip)",
    )
    analyze_parser.add_argument(
        "--priority",
        metavar="LEVEL",
        help="Comma-separated check tiers: high, medium, low (or 1/2/3). Default: all. E.g. high or high,medium",
    )
    analyze_parser.add_argument(
        "--check",
        action="append",
        metavar="NAME",
        help="Run only these checks (repeatable or comma-separated). ANDs with --priority",
    )
    analyze_parser.add_argument(
        "--list-checks",
        action="store_true",
        help="Print valid --check names (scope + summary) and example recipes, then exit",
    )

    # reindex
    reindex_parser = subparsers.add_parser("reindex", help="Force re-indexing of the current project")
    reindex_parser.add_argument(
        "--path",
        action="append",
        metavar="PATH",
        help="Index only tsconfig projects under PATH (repeatable; persisted in metadata.json)",
    )
    reindex_parser.add_argument(
        "--tsconfig",
        action="append",
        metavar="GLOB",
        help=(
            "Index these tsconfig*.json files instead of auto-discovery "
            "(repeatable, globs ok; persisted in metadata.json). "
            "Cannot be combined with --path."
        ),
    )
    reindex_parser.add_argument(
        "--exclude",
        action="append",
        nargs="*",
        metavar="GLOB",
        help=(
            "Omit indexed files matching GLOB from the SQLite index "
            "(repeatable; merged with excludeGlobs in .scip-cli.json; persisted in metadata.json). "
            "Bare --exclude clears persisted excludes."
        ),
    )
    reindex_parser.add_argument(
        "--fresh",
        action="store_true",
        help="Ignore persisted metadata.json; clear it unless scope/exclude flags are set on this run",
    )
    reindex_parser.add_argument(
        "--no-incremental",
        action="store_true",
        help=(
            "Full reindex every shard and clear the shard manifest "
            "(default: incremental in git TypeScript repos; --fresh also forces full)"
        ),
    )
    reindex_parser.add_argument(
        "--unversioned",
        action="store_true",
        help=(
            "Discover sources via on-disk glob instead of git (persisted in metadata.json; "
            "for tarballs or when gitignored files must be indexed). Cleared by reindex --fresh"
        ),
    )
    reindex_parser.add_argument(
        "--with-external",
        action="store_true",
        default=False,
        help="Keep external library symbols without definitions (increases index size ~5x)",
    )

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.version:
        exe = shutil.which("scip-cli") or sys.argv[0]
        print(f"scip-cli {__version__} ({exe})")
        return

    # Dispatch to command handlers
    dispatch: dict[str, Callable[..., None]] = {
        "refs": refs.main,
        "code": code.main,
        "search": search.main,
        "symbols": symbols.main,
        "rdeps": rdeps.main,
        "deps": deps.main,
        "members": members.main,
        "query": query.main,
        "skill": skill.main,
        "analyze": analyze.main,
        "reindex": reindex.main,
    }

    handler = dispatch.get(args.command)
    if not handler:
        parser.print_help()
        sys.exit(1)

    try:
        handler(args)
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
    except sqlite3.Error as e:
        print(f"Database error: {e}", file=sys.stderr)
        sys.exit(1)
    except OSError as e:
        print(f"System error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
