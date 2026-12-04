[Русский](./README.md) | **English**

# antigravity-token-audit

[![Google Antigravity](https://img.shields.io/badge/Google%20Antigravity-On--Demand%20Skill-4285F4?style=flat-square)](https://github.com/Tamat21/antigravity-token-audit)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)](./LICENSE)
[![CI](https://img.shields.io/badge/CI-Python%203.12-2EA043?style=flat-square)](./.github/workflows/ci.yml)
[![Python 3 Stdlib](https://img.shields.io/badge/Python-3%20Stdlib%20Only-3776AB?style=flat-square)](./skills/token-audit/scripts/audit_sessions.py)
[![Zero Overhead](https://img.shields.io/badge/Always--On%20Rules-0%20%7C%20Hooks%200-1A7F37?style=flat-square)](#what-it-audits)

**`antigravity-token-audit` is a zero-rule, zero-hook on-demand session profiler and MCP/rule diet CLI for Google Antigravity.** In ~2 seconds, pure Python 3 stdlib parses local `transcript*.jsonl` logs and `~/.gemini/` configs to pinpoint exact token leaks and generate before/after benchmarks.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/audit-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="./assets/audit-light.svg">
  <img alt="antigravity-token-audit overview for Google Antigravity" src="./assets/audit-dark.svg" width="100%">
</picture>

## What It Audits

1. **Token & quota split**: uncached input (`1x`), cache read (`0.1x`), output (`5x`), Turn-1 median/p90, manual `/compact` vs auto `CHECKPOINT`.
2. **Context-depth tail**: spend across `0–50k` .. `400k+` buckets.
3. **Cache-drop forensics**: Plan Mode model switches, background `[Message]` drops, idle TTL (`>=1m`/`>=5m`), API errors, and `>=150K` image reads.
4. **Waste signals**: duplicate `read_file` calls (including post-compaction), spill re-reads, solo `update_focus`/`update_steps` turns, wholesale `write_file(Overwrite=true)` `>80` lines, and Code Mode errors/overflows.
5. **Turn-1 static & MCP diet**: byte sizes of `GEMINI.md`, plugin `rules/*.md`, skill frontmatter, and idle heavy MCP servers in `mcp_config.json` ready to move to `codemode-mcp.json`.
6. **Before vs After comparison**: `--compare-date YYYY-MM-DD` splits sessions to quantify plugin impact.

## Installation & Usage

```bash
mkdir -p ~/.gemini/config/plugins
git clone https://github.com/Tamat21/antigravity-token-audit.git ~/.gemini/config/plugins/token-audit
cd ~/.gemini/config/plugins/token-audit
python3 -m unittest discover -s test -v
python3 skills/token-audit/scripts/audit_sessions.py --days 14
```

## Token-Saving Suite for Google Antigravity

| Repository | Role | Verified Impact |
| :--- | :--- | :--- |
| [antigravity-codemode](https://github.com/Tamat21/antigravity-codemode) | QuickJS WASM REPL & lazy MCP gateway | `−24.9%` turns, `−12.6%` quota, `~2.7–4.1h` over 10d |
| [antigravity-lean-coding](https://github.com/Tamat21/antigravity-lean-coding) | Minimal complete diffs & no wholesale overwrites | `−18.6%` cost, `−20.5%` time, `−32.7%` code/test volume |
| [antigravity-read-guard-lite](https://github.com/Tamat21/antigravity-read-guard-lite) | Silent `PreToolUse` `read_file` cap (wide spans + spills) | `−5–8%` quota & `~1–1.5h` auto (`−10–15%` w/ `/compact`) |
| [antigravity-cache-shield](https://github.com/Tamat21/antigravity-cache-shield) | Prompt Cache shield (Plan Mode, images `>=150K`, TTL) | `−5.4–7.6%` quota auto (up to `−10.1%` w/ TTL notices) |
| [antigravity-ast-grep](https://github.com/Tamat21/antigravity-ast-grep) | Tree-sitter outline, AST search & codemod (0 MCP) | `−35–60` turns, `~8–15M` cache & `~16–30m` per 7d |
| [antigravity-lean-review](https://github.com/Tamat21/antigravity-lean-review) | On-demand diff review, repo audit & `shortcut:` ledger | `100%` out-of-diff bugs (vs `78%`), `0` always-on rules |
| [antigravity-token-audit](https://github.com/Tamat21/antigravity-token-audit) | On-demand session profiler, MCP diet & before/after CLI | Read-only 2s audit, `0` always-on rules, `0` hooks |

## License

MIT — see [LICENSE](./LICENSE).
