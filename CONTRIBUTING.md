# Contributing to antigravity-read-guard-lite

Thanks for helping improve **antigravity-read-guard-lite**!

## Workflow

1. Fork the repository and create a topic branch from `main`.
2. Keep changes focused and preserve existing behavior and security guards.
3. Verify your changes locally:
   ```bash
   python -m unittest discover -s test -v
   ```
4. Open a pull request describing what changed and why.

## Privacy & Portability Rules

- Never commit personal home-directory paths, API tokens, credentials, or machine-specific tool names.
- Keep documentation, examples, and tests portable across Windows, macOS, and Linux.
