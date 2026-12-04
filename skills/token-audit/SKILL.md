---
name: token-audit
description: Read-only on-demand token profiler and MCP/rule diet auditor for Google Antigravity sessions (0 always-on rules, 0 hooks). Use when auditing quota burn, cache invalidations, Turn-1 static overhead, idle MCP servers, or generating before/after plugin benchmarks.
---

# Token Audit

Run the bundled pure-stdlib read-only profiler instead of writing ad-hoc transcript parsers from scratch.

## Quick Commands

Run against the last 14 days of local Antigravity transcripts and config:

```bash
python skills/token-audit/scripts/audit_sessions.py --days 14
```

Common options:

- `--days N` — lookback window in days (`14` default; `0` = all sessions)
- `--since YYYY-MM-DD` — exact UTC start date
- `--compare-date YYYY-MM-DD` — split sessions into Before vs After for A/B plugin benchmarks
- `--top N` — number of top tools and sessions to show (`8` default)
- `--json` — emit structured JSON for charts or custom filtering
- `--exclude-session <id>` — skip the current live conversation ID

## What It Audits (Strictly Read-Only)

1. **Token & quota split**: uncached input, cache read, output tokens, weighted API-equivalent share (`1x / 0.1x / 5x`), and model mix.
2. **Context-depth tail**: spend across `0–50k` .. `400k+` buckets plus manual `/compact` vs auto `CHECKPOINT` counts.
3. **Cache-drop forensics**: Plan Mode / model switches, background `[Message]` wakeups, idle TTL gaps (`>=1m` / `>=5m`), API errors, and `>=150K` image reads.
4. **Tool & waste signals**: top tools by lifetime cache amplification, duplicate reads (including post-compaction), spill-file re-reads, wholesale `write_file(Overwrite=true)` (`>80` lines), solo `update_focus`/`update_steps` turns, and Code Mode errors/overflows.
5. **Turn-1 static & MCP diet**: byte sizes of `GEMINI.md`, plugin `rules/*.md`, skill frontmatter vs actual reads, and `mcp_config.json` servers with high tool counts and low direct usage (candidates for `codemode-mcp.json`).

## Actionable Follow-Up

After presenting the report, prioritize fixes in order of measured quota impact:
1. Eliminate mid-session cache resets (Plan Mode switches, idle cold reloads).
2. Move idle high-tool-count MCP servers out of `mcp_config.json` into `codemode-mcp.json` (and update routing rules).
3. Trim duplicate `AGENTS.md` / `GEMINI.md` rules and verbose skill frontmatter.
4. Cap long-session tails (`150K+`) with handoffs or `/compact`.
