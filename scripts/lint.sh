#!/bin/bash
# Shared dev venv paths + static checks. Sourced by test.sh; run directly for manual lint only.
set -e

cd "$(dirname "${BASH_SOURCE[0]}")/.."

RUFF=".venv/bin/ruff"
PYRIGHT=".venv/bin/basedpyright"
PYTEST=".venv/bin/pytest"

require_dev_venv() {
    if [ ! -f "$RUFF" ]; then
        echo "Error: dev venv missing ruff. Run: pip install -e '.[dev]'" >&2
        exit 1
    fi
}

run_ruff() {
    echo "Linting..."
    $RUFF check .
    echo "Formatting..."
    $RUFF format --check .
}

run_pyright() {
    echo "Type checking..."
    $PYRIGHT --warnings scip_cli/ scripts/
}

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    require_dev_venv
    run_ruff
    run_pyright
    echo "Lint passed!"
fi