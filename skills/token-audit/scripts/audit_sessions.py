#!/usr/bin/env python3
"""Read-only Google Antigravity session & Turn-1 static overhead token auditor.

Pure Python 3 stdlib — zero dependencies, strictly read-only.
Analyzes ~/.gemini/antigravity/brain/*/.system_generated/logs/transcript*.jsonl
and ~/.gemini/{GEMINI.md,config/,antigravity/mcp_config.json}.
"""

import argparse
import datetime
import json
import os
import pathlib
import re
import sys
from collections import Counter, defaultdict

IMG_RE = re.compile(r"\.(png|jpg|jpeg|webp|gif|bmp)$", re.I)


def parse_ts(val):
    if not isinstance(val, str) or not val:
        return None
    try:
        return datetime.datetime.fromisoformat(val.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def parse_date_utc(val):
    dt = datetime.datetime.strptime(val, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc)
    return dt.timestamp()


def to_int(val):
    if val is None or isinstance(val, bool):
        return None
    try:
        return int(val)
    except Exception:
        return None


def ctx_bucket(total_ctx):
    if total_ctx < 50_000:
        return "0-50k"
    if total_ctx < 100_000:
        return "50-100k"
    if total_ctx < 150_000:
        return "100-150k"
    if total_ctx < 250_000:
        return "150-250k"
    if total_ctx < 400_000:
        return "250-400k"
    return "400k+"


def make_agg():
    return {
        "sessions": 0,
        "turns": 0,
        "in_tok": 0,
        "cache_tok": 0,
        "out_tok": 0,
        "checkpoints": 0,
        "manual_compacts": 0,
        "api_errors": 0,
        "turn1_inputs": [],
        "models": Counter(),
        "ctx_turns": defaultdict(int),
        "ctx_in": defaultdict(int),
        "ctx_cache": defaultdict(int),
        "ctx_out": defaultdict(int),
        "cache_drops": defaultdict(lambda: {"cnt": 0, "wasted_in": 0}),
        "tool_calls": Counter(),
        "tool_chars": defaultdict(int),
        "tool_life_cache": defaultdict(int),
        "tool_errs": Counter(),
        "mcp_calls": Counter(),
        "skill_reads": Counter(),
        "read_dups": 0,
        "read_dups_after_cp": 0,
        "read_spills": 0,
        "img_reads_ge150k": 0,
        "solo_meta_turns": 0,
        "solo_meta_cache": 0,
        "solo_meta_in": 0,
        "wf_overwrite_gt80": 0,
        "wf_overwrite_gt80_out": 0,
        "codemode_errs": 0,
        "codemode_overflows": 0,
        "session_rows": [],
    }


def analyze_session(agg, sid, src_path, mtime):
    steps = []
    try:
        for ln in src_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.strip():
                try:
                    steps.append(json.loads(ln))
                except Exception:
                    pass
    except Exception:
        return None
    if not steps:
        return None

    first_ts = next((parse_ts(st.get("created_at")) for st in steps if parse_ts(st.get("created_at"))), mtime)
    planner_pos = [i for i, st in enumerate(steps) if st.get("type") == "PLANNER_RESPONSE"]
    if not planner_pos:
        return None
    cp_pos = [i for i, st in enumerate(steps) if st.get("type") == "CHECKPOINT"]
    p_rank = {pos: r for r, pos in enumerate(planner_pos)}
    cp_ranks = [sum(1 for p in planner_pos if p < cp) for cp in cp_pos]

    def rem_turns(pos):
        r = p_rank.get(pos, 0)
        for cr in cp_ranks:
            if cr > r:
                return max(0, cr - r - 1)
        return max(0, len(planner_pos) - r - 1)

    agg["sessions"] += 1
    s_in = s_cache = s_out = s_turns = s_cp = s_max = 0
    prev_tot = 0
    prev_model = None
    prev_ts = None
    prev_was_cp = False
    prev_was_err = False
    prev_sys_msg = ""
    seen_cp = False
    read_seen = defaultdict(list)
    pending_tools = []
    first_user = ""

    for i, st in enumerate(steps):
        stype = st.get("type")
        if stype == "USER_INPUT":
            txt = st.get("content") or ""
            if not first_user:
                first_user = txt[:80].replace("\n", " ")
            if "/compact" in txt.lower():
                agg["manual_compacts"] += 1
            continue
        if stype == "CHECKPOINT":
            s_cp += 1
            seen_cp = True
            agg["checkpoints"] += 1
            prev_was_cp = True
            pending_tools = []
            continue
        if stype == "ERROR_MESSAGE":
            agg["api_errors"] += 1
            prev_was_err = True
            continue
        if stype == "SYSTEM_MESSAGE":
            prev_sys_msg = st.get("content") or ""
            continue
        if stype != "PLANNER_RESPONSE":
            continue

        inp = int(st.get("input_tokens") or 0)
        cch = int(st.get("cache_read_tokens") or 0)
        out = int(st.get("output_tokens") or 0)
        tot = inp + cch
        model = st.get("model") or "unknown"
        ts = parse_ts(st.get("created_at"))
        tcalls = st.get("tool_calls") or []
        rem = rem_turns(i)

        s_turns += 1
        s_in += inp
        s_cache += cch
        s_out += out
        s_max = max(s_max, tot)

        agg["turns"] += 1
        agg["in_tok"] += inp
        agg["cache_tok"] += cch
        agg["out_tok"] += out
        agg["models"][model] += 1
        if s_turns == 1 and inp > 0:
            agg["turn1_inputs"].append(inp)

        cb = ctx_bucket(tot)
        agg["ctx_turns"][cb] += 1
        agg["ctx_in"][cb] += inp
        agg["ctx_cache"][cb] += cch
        agg["ctx_out"][cb] += out

        if prev_tot > 0 and not prev_was_cp and tot > prev_tot and pending_tools:
            delta = tot - prev_tot
            tot_oc = sum(max(1, pt[1]) for pt in pending_tools)
            for tname, oc, pt_rem in pending_tools:
                share = int(delta * (max(1, oc) / tot_oc))
                agg["tool_life_cache"][tname] += share * pt_rem

        if s_turns > 1 and prev_tot > 10_000 and not prev_was_cp and cch < prev_tot * 0.65 and inp > 10_000:
            gap = (ts - prev_ts) if (ts and prev_ts) else 0
            if prev_model and model != prev_model:
                reason = "model_switch_plan_mode"
            elif prev_was_err:
                reason = "after_api_error"
            elif "[Message]" in prev_sys_msg and gap < 120:
                reason = "background_message"
            elif gap >= 300:
                reason = "idle_ttl_>=5m"
            elif gap >= 60:
                reason = "idle_ttl_1m_5m"
            else:
                reason = "other_mid_turn_drop"
            wasted = max(0, inp - max(0, tot - prev_tot))
            agg["cache_drops"][reason]["cnt"] += 1
            agg["cache_drops"][reason]["wasted_in"] += wasted

        prev_tot = tot
        prev_model = model
        prev_ts = ts
        prev_was_cp = False
        prev_was_err = False
        prev_sys_msg = ""

        tnames = [tc.get("name") or "unknown" for tc in tcalls]
        if tnames and all(t in ("update_focus", "update_steps") for t in tnames):
            agg["solo_meta_turns"] += 1
            agg["solo_meta_in"] += inp
            agg["solo_meta_cache"] += cch

        gen_outputs = []
        j = i + 1
        while j < len(steps) and len(gen_outputs) < len(tcalls):
            if steps[j].get("type") == "GENERIC":
                gen_outputs.append(steps[j])
            elif steps[j].get("type") in ("PLANNER_RESPONSE", "CHECKPOINT", "USER_INPUT"):
                break
            j += 1

        pending_tools = []
        for k, tc_i in enumerate(tcalls):
            tn = tc_i.get("name") or "unknown"
            args = tc_i.get("args") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    args = {}
            gc = (gen_outputs[k].get("content") or "") if k < len(gen_outputs) else ""
            clen = len(gc)
            is_err = ("Encountered error" in gc) or ("Script failed" in gc)

            agg["tool_calls"][tn] += 1
            agg["tool_chars"][tn] += clen
            if is_err:
                agg["tool_errs"][tn] += 1

            if tn == "call_mcp_tool":
                srv = str(args.get("ServerName") or "?")
                agg["mcp_calls"][srv] += 1
            elif tn == "mcp_codemode_repl_execute":
                code_str = str(args.get("code") or "")
                for srv in re.findall(r'mcp\.call\(\s*["\']([^"\']+)["\']', code_str):
                    agg["mcp_calls"][f"codemode:{srv}"] += 1
                if is_err:
                    agg["codemode_errs"] += 1
                if "truncated" in gc and "full output saved" in gc.lower():
                    agg["codemode_overflows"] += 1
            elif tn == "read_file":
                fp = str(args.get("Path") or "")
                norm = fp.lower().replace("/", "\\")
                if IMG_RE.search(fp) and tot >= 150_000:
                    agg["img_reads_ge150k"] += 1
                if "\\agy-codemode\\out-" in norm or "\\.system_generated\\steps\\" in norm:
                    agg["read_spills"] += 1
                if norm.endswith("skill.md"):
                    agg["skill_reads"][pathlib.Path(fp).parent.name] += 1
                if norm:
                    st_l, en_l = to_int(args.get("StartLine")), to_int(args.get("EndLine"))
                    dup = any(
                        (ps == st_l and pe == en_l)
                        or (ps is None and pe is None)
                        or (st_l is None and en_l is None)
                        or (ps is not None and pe is not None and st_l is not None and en_l is not None and not (en_l < ps or st_l > pe))
                        for ps, pe in read_seen[norm]
                    )
                    if dup:
                        agg["read_dups"] += 1
                        if seen_cp:
                            agg["read_dups_after_cp"] += 1
                    read_seen[norm].append((st_l, en_l))
            elif tn == "write_file":
                content = str(args.get("Content") or "")
                if bool(args.get("Overwrite")) and content.count("\n") >= 80:
                    agg["wf_overwrite_gt80"] += 1
                    agg["wf_overwrite_gt80_out"] += len(content) // 4

            pending_tools.append((tn, clen, rem))

    w_cost = int(s_in + 0.1 * s_cache + 5.0 * s_out)
    agg["session_rows"].append({
        "id": sid[:8],
        "date": datetime.datetime.fromtimestamp(first_ts, tz=datetime.timezone.utc).strftime("%Y-%m-%d"),
        "turns": s_turns,
        "in_tok": s_in,
        "cache_tok": s_cache,
        "out_tok": s_out,
        "max_ctx": s_max,
        "cp": s_cp,
        "w_cost": w_cost,
        "prompt": first_user,
    })
    return first_ts


def audit_static_config(gemini_root, agg):
    cfg = gemini_root / "config"
    ag = gemini_root / "antigravity"
    gemini_md = gemini_root / "GEMINI.md"

    rules = {}
    if gemini_md.is_file():
        rules["GEMINI.md"] = gemini_md.stat().st_size
    if cfg.is_dir():
        for p in sorted(cfg.rglob("*.md")):
            if "rules" in p.parts:
                rules[str(p.relative_to(cfg)).replace("\\", "/")] = p.stat().st_size

    skills = []
    for root in (cfg / "skills", cfg / "plugins"):
        if not root.is_dir():
            continue
        for sk in sorted(root.rglob("SKILL.md")):
            txt = sk.read_text(encoding="utf-8", errors="ignore")
            fm = txt.split("---")[1] if txt.startswith("---") and txt.count("---") >= 2 else ""
            name = sk.parent.name
            skills.append({
                "name": name,
                "fm_chars": len(fm),
                "full_chars": len(txt),
                "reads": agg["skill_reads"].get(name, 0),
            })
    skills.sort(key=lambda x: -x["fm_chars"])

    mcp_active = set()
    mcp_cm = set()
    for p, target in ((ag / "mcp_config.json", mcp_active), (cfg / "codemode-mcp.json", mcp_cm)):
        if p.is_file():
            try:
                j = json.loads(p.read_text(encoding="utf-8", errors="ignore"))
                srvs = j.get("mcpServers") if isinstance(j, dict) and isinstance(j.get("mcpServers"), dict) else j
                if isinstance(srvs, dict):
                    target.update(srvs.keys())
            except Exception:
                pass

    mcp_servers = []
    mcp_dir = ag / "mcp"
    if mcp_dir.is_dir():
        for srv in sorted(mcp_dir.iterdir()):
            if not srv.is_dir():
                continue
            tools = list(srv.glob("*.json"))
            direct = agg["mcp_calls"].get(srv.name, 0)
            via_cm = agg["mcp_calls"].get(f"codemode:{srv.name}", 0)
            in_main = srv.name in mcp_active
            move_candidate = in_main and len(tools) >= 12 and direct <= 20
            mcp_servers.append({
                "name": srv.name,
                "tools": len(tools),
                "in_mcp_config": in_main,
                "in_codemode_mcp": srv.name in mcp_cm,
                "direct_calls": direct,
                "codemode_calls": via_cm,
                "move_candidate": move_candidate,
            })
    mcp_servers.sort(key=lambda x: -x["tools"])

    return {
        "rules_total_bytes": sum(rules.values()),
        "rules": rules,
        "skills_fm_total_bytes": sum(s["fm_chars"] for s in skills),
        "top_skills": skills[:8],
        "mcp_servers": mcp_servers,
    }


def summarize_agg(agg, top_n):
    t1 = sorted(agg["turn1_inputs"])
    med_t1 = t1[len(t1) // 2] if t1 else 0
    p90_t1 = t1[int(len(t1) * 0.9)] if t1 else 0
    tot_w = agg["in_tok"] + 0.1 * agg["cache_tok"] + 5.0 * agg["out_tok"]
    return {
        "sessions": agg["sessions"],
        "turns": agg["turns"],
        "in_tok": agg["in_tok"],
        "cache_tok": agg["cache_tok"],
        "out_tok": agg["out_tok"],
        "weighted_cost": int(tot_w),
        "quota_share_pct": {
            "uncached_in": round(100.0 * agg["in_tok"] / max(1, tot_w), 1),
            "cache_read": round(100.0 * 0.1 * agg["cache_tok"] / max(1, tot_w), 1),
            "output": round(100.0 * 5.0 * agg["out_tok"] / max(1, tot_w), 1),
        },
        "turn1_median": med_t1,
        "turn1_p90": p90_t1,
        "checkpoints": agg["checkpoints"],
        "manual_compacts": agg["manual_compacts"],
        "api_errors": agg["api_errors"],
        "models_top": agg["models"].most_common(5),
        "ctx_buckets": {
            b: {
                "turns": agg["ctx_turns"][b],
                "in_tok": agg["ctx_in"][b],
                "cache_tok": agg["ctx_cache"][b],
                "out_tok": agg["ctx_out"][b],
            }
            for b in ("0-50k", "50-100k", "100-150k", "150-250k", "250-400k", "400k+")
        },
        "cache_drops": dict(agg["cache_drops"]),
        "waste": {
            "read_dups": agg["read_dups"],
            "read_dups_after_cp": agg["read_dups_after_cp"],
            "read_spills": agg["read_spills"],
            "img_reads_ge150k": agg["img_reads_ge150k"],
            "solo_meta_turns": agg["solo_meta_turns"],
            "solo_meta_in": agg["solo_meta_in"],
            "solo_meta_cache": agg["solo_meta_cache"],
            "wf_overwrite_gt80": agg["wf_overwrite_gt80"],
            "wf_overwrite_gt80_out": agg["wf_overwrite_gt80_out"],
            "codemode_errs": agg["codemode_errs"],
            "codemode_overflows": agg["codemode_overflows"],
        },
        "top_tools": [
            {
                "tool": k,
                "calls": agg["tool_calls"][k],
                "chars_kb": round(agg["tool_chars"][k] / 1024.0, 1),
                "life_cache": v,
                "errs": agg["tool_errs"][k],
            }
            for k, v in sorted(agg["tool_life_cache"].items(), key=lambda x: -x[1])[:top_n]
        ],
        "top_sessions": sorted(agg["session_rows"], key=lambda x: -x["w_cost"])[:top_n],
    }


def fmt_m(n):
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def render_markdown(report):
    s = report["summary"]
    lines = [
        "# Antigravity Token Audit",
        "",
        f"- **Sessions / Turns**: `{s['sessions']}` sessions · `{s['turns']}` turns",
        f"- **Tokens**: uncached in `{fmt_m(s['in_tok'])}` ({s['quota_share_pct']['uncached_in']}%) · cache `{fmt_m(s['cache_tok'])}` ({s['quota_share_pct']['cache_read']}%) · out `{fmt_m(s['out_tok'])}` ({s['quota_share_pct']['output']}%)",
        f"- **Turn-1 baseline**: median `{fmt_m(s['turn1_median'])}` · p90 `{fmt_m(s['turn1_p90'])}`",
        f"- **Compactions**: auto `CHECKPOINT` = `{s['checkpoints']}` · manual `/compact` = `{s['manual_compacts']}`",
        "",
        "## Context Depth",
        "| Bucket | Turns | Uncached In | Cache Read | Output |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]
    for b, row in s["ctx_buckets"].items():
        lines.append(f"| `{b}` | {row['turns']} | {fmt_m(row['in_tok'])} | {fmt_m(row['cache_tok'])} | {fmt_m(row['out_tok'])} |")

    lines += ["", "## Cache-Drop Forensics"]
    if s["cache_drops"]:
        lines += ["| Cause | Drops | Wasted Uncached In |", "| :--- | ---: | ---: |"]
        for k, v in sorted(s["cache_drops"].items(), key=lambda x: -x[1]["wasted_in"]):
            lines.append(f"| `{k}` | {v['cnt']} | {fmt_m(v['wasted_in'])} |")
    else:
        lines.append("- No major cache drops detected.")

    w = s["waste"]
    lines += [
        "",
        "## Waste Signals",
        f"- Duplicate `read_file`: `{w['read_dups']}` (`{w['read_dups_after_cp']}` after compaction) · spill re-reads: `{w['read_spills']}`",
        f"- Images read at `>=150K`: `{w['img_reads_ge150k']}` · solo `update_focus`/`update_steps` turns: `{w['solo_meta_turns']}` (`{fmt_m(w['solo_meta_in'])}` in, `{fmt_m(w['solo_meta_cache'])}` cache)",
        f"- Wholesale `write_file(Overwrite=true)` `>80` lines: `{w['wf_overwrite_gt80']}` (~`{fmt_m(w['wf_overwrite_gt80_out'])}` output)",
        f"- Code Mode errors: `{w['codemode_errs']}` · overflows to disk: `{w['codemode_overflows']}`",
    ]

    if s["top_tools"]:
        lines += ["", "## Top Tools by Lifetime Cache", "| Tool | Calls | Output KB | Lifetime Cache | Errors |", "| :--- | ---: | ---: | ---: | ---: |"]
        for t in s["top_tools"]:
            lines.append(f"| `{t['tool']}` | {t['calls']} | {t['chars_kb']} | {fmt_m(t['life_cache'])} | {t['errs']} |")

    st = report["static"]
    lines += [
        "",
        "## Turn-1 Static & MCP Diet",
        f"- Always-on rules: `{st['rules_total_bytes']}` bytes · skill frontmatter: `{st['skills_fm_total_bytes']}` bytes",
    ]
    cands = [m for m in st["mcp_servers"] if m["move_candidate"]]
    if cands:
        lines.append("- Idle heavy MCP servers in `mcp_config.json` (candidates for `codemode-mcp.json`): " + ", ".join(f"`{c['name']}` ({c['tools']} tools, {c['direct_calls']} direct calls)" for c in cands))
    else:
        lines.append("- No idle heavy MCP servers flagged.")

    if report.get("compare"):
        cmp = report["compare"]
        b, a = cmp["before"], cmp["after"]
        b_pt = b["weighted_cost"] / max(1, b["turns"])
        a_pt = a["weighted_cost"] / max(1, a["turns"])
        delta_pct = round(100.0 * (a_pt - b_pt) / max(1.0, b_pt), 1)
        lines += [
            "",
            f"## Before vs After ({cmp['split_date']})",
            "| Period | Sessions | Turns | Weighted Cost/Turn | Uncached In | Cache Read | Output |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
            f"| Before | {b['sessions']} | {b['turns']} | {fmt_m(int(b_pt))} | {fmt_m(b['in_tok'])} | {fmt_m(b['cache_tok'])} | {fmt_m(b['out_tok'])} |",
            f"| After | {a['sessions']} | {a['turns']} | {fmt_m(int(a_pt))} ({delta_pct:+.1f}%) | {fmt_m(a['in_tok'])} | {fmt_m(a['cache_tok'])} | {fmt_m(a['out_tok'])} |",
        ]

    if s["top_sessions"]:
        lines += ["", "## Top Expensive Sessions", "| Session | Date | Turns | In | Cache | Out | Max Ctx | CP |", "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for r in s["top_sessions"]:
            lines.append(f"| `{r['id']}` | {r['date']} | {r['turns']} | {fmt_m(r['in_tok'])} | {fmt_m(r['cache_tok'])} | {fmt_m(r['out_tok'])} | {fmt_m(r['max_ctx'])} | {r['cp']} |")

    return "\n".join(lines) + "\n"


def run_audit(brain_dir, gemini_root, days=14, since=None, compare_date=None, top_n=8, exclude_session=None):
    cutoff = 0.0
    if since:
        cutoff = parse_date_utc(since)
    elif days and days > 0:
        cutoff = datetime.datetime.now(tz=datetime.timezone.utc).timestamp() - days * 86400.0

    cmp_ts = parse_date_utc(compare_date) if compare_date else None
    agg = make_agg()
    agg_before = make_agg() if cmp_ts is not None else None
    agg_after = make_agg() if cmp_ts is not None else None

    if brain_dir.is_dir():
        for d in sorted(brain_dir.iterdir()):
            if not d.is_dir():
                continue
            if exclude_session and d.name.startswith(exclude_session):
                continue
            tc = d / ".system_generated" / "logs" / "transcript.jsonl"
            tf = d / ".system_generated" / "logs" / "transcript_full.jsonl"
            if not tc.exists() and not tf.exists():
                continue
            ref = tc if tc.exists() else tf
            mtime = ref.stat().st_mtime
            if cutoff > 0 and mtime < cutoff:
                continue
            src = tf if (tf.exists() and tf.stat().st_size < 12_000_000) else ref
            first_ts = analyze_session(agg, d.name, src, mtime)
            if cmp_ts is not None and first_ts is not None:
                target = agg_after if first_ts >= cmp_ts else agg_before
                analyze_session(target, d.name, src, mtime)

    report = {
        "summary": summarize_agg(agg, top_n),
        "static": audit_static_config(gemini_root, agg),
    }
    if cmp_ts is not None:
        report["compare"] = {
            "split_date": compare_date,
            "before": summarize_agg(agg_before, top_n),
            "after": summarize_agg(agg_after, top_n),
        }
    return report


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Read-only Google Antigravity token and MCP diet auditor.")
    parser.add_argument("--days", type=int, default=14, help="Lookback window in days (0 = all sessions).")
    parser.add_argument("--since", type=str, default=None, help="UTC start date YYYY-MM-DD (overrides --days).")
    parser.add_argument("--compare-date", type=str, default=None, help="Split date YYYY-MM-DD for Before/After comparison.")
    parser.add_argument("--top", type=int, default=8, help="Top N tools and sessions.")
    parser.add_argument("--brain-dir", type=str, default=None, help="Override Antigravity brain directory.")
    parser.add_argument("--config-dir", type=str, default=None, help="Override ~/.gemini directory.")
    parser.add_argument("--exclude-session", type=str, default=None, help="Session ID prefix to exclude.")
    parser.add_argument("--json", action="store_true", help="Output raw JSON report.")
    args = parser.parse_args()

    gemini_root = pathlib.Path(args.config_dir) if args.config_dir else (pathlib.Path.home() / ".gemini")
    brain_dir = pathlib.Path(args.brain_dir) if args.brain_dir else (gemini_root / "antigravity" / "brain")

    report = run_audit(
        brain_dir=brain_dir,
        gemini_root=gemini_root,
        days=args.days,
        since=args.since,
        compare_date=args.compare_date,
        top_n=max(1, args.top),
        exclude_session=args.exclude_session,
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
