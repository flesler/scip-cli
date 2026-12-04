---
name: new-command
description: Read when adding or changing a scip-cli CLI subcommand.
---

# New or changed CLI command

Argparse in [`scip_cli/__main__.py`](../../scip_cli/__main__.py) is the flag source. Judgment docs: [`scip_cli/SKILL.md`](../../scip_cli/SKILL.md) + [`README.md`](../../README.md) (purpose, gotchas — not a flag mirror). Run `scip-cli skill` to verify dump.

## Checklist

1. **`scip_cli/commands/<name>.py`** — `main(args)`; thin handler. Use `session.setup()` for index DB unless the command is `reindex` / `skill`.
2. **`scip_cli/__main__.py`** — import; `add_parser`; wire `dispatch["<name>"] = <module>.main`.
3. **Shared flags** — reuse [`scip_cli/cli_args.py`](../../scip_cli/cli_args.py) when siblings use them.
4. **SQL** — keep queries in `scip_cli/queries.py` or `scip_cli/analyze/`, not fat command modules.
5. **Docs** — quick-guide row + `### <name>` in SKILL (behavior only); README § Commands bullet; users run `scip-cli <name> --help` for flags.
6. **Tests** — `tests/test_e2e.py` (or `test_e2e_analyze_patterns.py`); add `scip_cli.commands.<name>.setup` to [`tests/e2e_harness.py`](../../tests/e2e_harness.py) `COMMAND_SETUP_PATHS`.
7. **Verify** — follow [skill `test`](test/SKILL.md); run narrowed pytest then e2e loop.

## Patterns

- **Read-only DB:** `db, project_root = setup()` in `try` / `finally: db.close()`. Connection already has `configure_read_connection` via `get_db`.
- **Errors:** raise `RuntimeError` or let `sqlite3.Error` bubble — `__main__.main` maps them to stderr + exit code.
- **Output:** stdout = records; stderr = warnings (match existing commands).

## Map

|Concern|Path|
|---|---|
|Entry / argparse|`scip_cli/__main__.py`|
|Handlers|`scip_cli/commands/`|
|Index open|`scip_cli/session.py`, `scip_cli/indexing/core.py`|
|User skill install|`scip-cli skill <path>` copies `scip_cli/SKILL.md`|

## Cursor repo conventions

- **Skills** ([`.cursor/skills/<name>/`](../)): agent reads when the task matches.
- **Commands** ([`.cursor/commands/`](../../.cursor/commands/)): slash workflows you invoke — e.g. `dogfood`. Never duplicate the same workflow as a skill and a command.