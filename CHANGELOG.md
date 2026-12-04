# Changelog

## [1.0.1] - 2026-12-05

### Fixed
- Replaced relative `skills/token-audit/scripts/audit_sessions.py` command in `skills/token-audit/SKILL.md` with explicit global/workspace plugin paths so running the skill from any working project avoids `FileNotFoundError` retry turns.

## [1.0.0] - 2026-12-04

### Added
- Strictly read-only pure-stdlib Python 3 CLI (`skills/token-audit/scripts/audit_sessions.py`) profiling Antigravity `transcript*.jsonl` logs and `~/.gemini/` configs in ~2 seconds.
- Cache-drop forensics (Plan Mode switches, background messages, idle TTL, API errors), context-depth buckets, lifetime-cache tool leaderboard, waste signals, Turn-1 static/MCP diet detector, and `--compare-date` before/after benchmark mode.
- Zero-rule, zero-hook on-demand skill (`skills/token-audit/SKILL.md`), `plugin.json`, stdlib `unittest` suite (`test/test_audit_sessions.py`), CI workflow, dual-theme SVGs, and bilingual docs (`README.md`, `README.en.md`).
