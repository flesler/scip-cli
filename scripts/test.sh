#!/bin/bash
set -e
# Full publish gate (lint + pytest). Pre-commit, CI, release — same checks, no skip flags.
source "$(dirname "$0")/lint.sh"
require_dev_venv

run_ruff

echo "Running tests..."
pyright_log="$(mktemp)"
trap 'rm -f "$pyright_log"' EXIT
$PYRIGHT --warnings scip_cli/ scripts/ >"$pyright_log" 2>&1 &
pyright_pid=$!
pytest_ec=0
$PYTEST || pytest_ec=$?
pyright_ec=0
if ! wait "$pyright_pid"; then
    pyright_ec=$?
fi
if [ -s "$pyright_log" ]; then
    echo "Type checking..."
    cat "$pyright_log"
fi
if [ "$pyright_ec" -ne 0 ]; then
    exit "$pyright_ec"
fi
if [ "$pytest_ec" -ne 0 ]; then
    exit "$pytest_ec"
fi

echo "All checks passed!"