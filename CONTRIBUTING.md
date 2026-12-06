# Contributing to scip-cli

Thank you for your interest in contributing to scip-cli! This document provides guidelines and information for contributors.

## Code of Conduct

This project adheres to the [Contributor Covenant Code of Conduct](CODE_OF_CONDUCT.md). By participating, you are expected to uphold this code.

## How to Contribute

### Reporting Bugs

Before creating bug reports, please check existing issues. When creating a bug report, include:

- Clear, descriptive title
- Steps to reproduce the issue
- Expected vs actual behavior
- Environment details (OS, Python version, scip-cli version)
- Minimal reproducible example if possible

### Suggesting Enhancements

Enhancement suggestions are welcome! Please:

- Use a clear, descriptive title
- Provide a detailed description of the proposed enhancement
- Explain why this enhancement would be useful
- Include examples of how it would be used

### Pull Requests

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes
4. Run `./scripts/test.sh`
5. Commit your changes (`git commit -m 'Add amazing feature'`)
6. Push to the branch (`git push origin feature/amazing-feature`)
7. Open a Pull Request

## Development Setup

```bash
# Clone your fork
git clone https://github.com/your-username/scip-cli.git
cd scip-cli

# Install with dev dependencies
pip install -e ".[dev]"

# Pre-commit hook runs the same gate as CI
pre-commit install

./scripts/test.sh
```

## Testing

- Full gate: `./scripts/test.sh` (pre-commit and CI — always ruff, basedpyright, and pytest)
- Optional: `./scripts/lint.sh` for a manual static pass only; never a substitute for `test.sh`
- E2E tests require Node.js and `npx` (for `scip-typescript`)
- E2e conventions are enforced by [`tests/test_repo_guards.py`](tests/test_repo_guards.py); details in [skill `test`](.cursor/skills/test/SKILL.md)

## Code Style

- Python 3.10+ (see `requires-python` in `pyproject.toml`)
- Use type hints where practical
- Follow existing code patterns
- Formatting and lint rules are enforced by ruff via `./scripts/test.sh`

## Commit Messages

- Use clear, descriptive commit messages
- Start with a verb in imperative mood: "Add", "Fix", "Update", "Remove"
- Keep the first line under 72 characters
- Reference issues when applicable

## Documentation

- Update README.md for user-facing changes
- Add flags in `scip_cli/__main__.py`; update `scip_cli/SKILL.md` / README only for behavior users need beyond `scip-cli <command> --help`
- Add docstrings to new functions
- Keep comments minimal but meaningful

## Questions?

Open an issue or contact the maintainer.

Thank you for contributing!