#!/usr/bin/env python3
"""zengbh-mode 工作区治理体检脚本：只读巡检私有隔离层、四层文档状态与个人分支/Worktree 看板（仅标准库）。"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote

if sys.version_info < (3, 10):
    sys.stderr.write("错误：需要 Python 3.10 或更高版本。\n")
    raise SystemExit(2)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import zkit  # noqa: E402

SKIP_DIRS = {".git", "node_modules", "target", "dist", "build", "out", "__pycache__", ".idea", ".openidea", ".vscode"}
STANDARD_ROOT_DOCS = {
    "readme.md", "agents.md", "claude.md", "gemini.md",
    "changelog.md", "contributing.md", "license.md", "notice.md",
}
SENSITIVE_NAME_HINTS = ("credential", "secret", "password", "token", "apikey", "api_key", "private_key")

GLOBAL_STYLE_LIMIT_BYTES = 1600
GLOBAL_STYLE_SLOTS: tuple[tuple[str, ...], ...] = (
    (".claude", "CLAUDE.md"),
    (".gemini", "GEMINI.md"),
    (".codex", "AGENTS.md"),
)
GLOBAL_BLEED_RES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (".ps1", re.compile(r"\.ps1\b", re.IGNORECASE)),
    (".sh", re.compile(r"\.sh\b", re.IGNORECASE)),
    ("worktree", re.compile(r"\bworktree\b", re.IGNORECASE)),
    ("cherry-pick", re.compile(r"\bcherry-pick\b", re.IGNORECASE)),
    ("specs_dir", re.compile(r"\bspecs_dir\b", re.IGNORECASE)),
    ("branch_strategy", re.compile(r"\bbranch_strategy\b", re.IGNORECASE)),
    ("git push", re.compile(r"\bgit\s+push\b", re.IGNORECASE)),
)
MOUNT_SLOTS: tuple[tuple[str, ...], ...] = (
    (".claude", "skills", "zengbh-mode"),
    (".gemini", "config", "skills", "zengbh-mode"),
    (".gemini", "config", "plugins", "zengbh-mode"),
    (".codex", "skills", "zengbh-mode"),
    (".agents", "skills", "zengbh-mode"),
    (".agents", "zengbh-mode"),
)
LEGACY_V1_SKILLS = ("grill", "retro")

MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)")
STATUS_LINE_RE = re.compile(r"^状态\s*[:：]\s*(\S+)(?:\s+(\d{4}-\d{2}-\d{2}))?")


def is_sensitive_file(path: Path) -> bool:
    name = path.name.lower()
    return any(h in name for h in SENSITIVE_NAME_HINTS)


def safe_read_text(path: Path, max_bytes: int = 200_000) -> str:
    if is_sensitive_file(path) or not path.is_file():
        return ""
    try:
        return path.read_bytes()[:max_bytes].decode("utf-8", errors="replace")
    except OSError:
        return ""


def days_since_mtime(path: Path) -> int:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return -1
    return max(0, int((time.time() - mtime) // 86400))


def mtime_str(path: Path) -> str:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d")
    except OSError:
        return "unknown"


def dir_stats(directory: Path) -> tuple[int, int, int, str]:
    file_count, total_bytes, latest_mtime = 0, 0, 0.0
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            p = Path(root) / f
            try:
                st = p.stat()
                file_count += 1
                total_bytes += st.st_size
                if st.st_mtime > latest_mtime:
                    latest_mtime = st.st_mtime
            except OSError:
                continue
    age_days = max(0, int((time.time() - latest_mtime) // 86400)) if latest_mtime else -1
    date_s = datetime.fromtimestamp(latest_mtime).strftime("%Y-%m-%d") if latest_mtime else "unknown"
    return file_count, total_bytes, age_days, date_s


def find_dead_links(md_path: Path, repo: Path) -> list[str]:
    text = safe_read_text(md_path)
    if not text:
        return []
    dead: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for raw_target in MD_LINK_RE.findall(line):
            target = raw_target.strip().strip("<>")
            if not target or target.startswith(("#", "http://", "https://", "mailto:", "file://")):
                continue
            target_no_anchor = unquote(target.split("#", 1)[0])
            if not target_no_anchor:
                continue
            resolved = (md_path.parent / target_no_anchor).resolve()
            alt = (repo / target_no_anchor.lstrip("/")).resolve()
            if not resolved.exists() and not alt.exists():
                dead.append(target)
    return sorted(set(dead))


def normalize_prefix(raw: str) -> str | None:
    val = raw.strip()
    if not val:
        return None
    if "/<" in val:
        val = val.split("/<", 1)[0] + "/"
    if val.startswith("<"):
        return None
    return val if val.endswith("/") else val + "/"


def parse_base_branches(raw: str) -> list[str]:
    if not raw or (raw.startswith("<") and raw.endswith(">")):
        return []
    items = [x.strip().strip("`") for x in re.split(r"[,，\s]+", raw) if x.strip()]
    return [x for x in dict.fromkeys(items) if x and not x.startswith("<")]


def display_rel(path: Path, base: Path) -> str:
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return str(path)


def _strip_win_extended_prefix(raw: str) -> str:
    return raw[4:] if raw.startswith("\\\\?\\") else raw


def inspect_mount_link(path: Path) -> tuple[str, str | None, Path | None, bool]:
    """检测挂载位类型，返回 (kind: symlink|junction|dir|file, raw_target, resolved, broken)。"""
    is_sym = path.is_symlink()
    is_junc = bool(hasattr(os.path, "isjunction") and os.path.isjunction(path))
    if not is_sym and not is_junc:
        try:
            st = os.lstat(path)
            tag = getattr(st, "st_reparse_tag", 0)
            mount_tag = getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003)
            if tag and tag == mount_tag:
                is_junc = True
        except OSError:
            pass

    if is_sym or is_junc:
        kind = "junction" if is_junc else "symlink"
        raw_target: str | None = None
        try:
            raw_target = _strip_win_extended_prefix(os.readlink(path))
        except OSError:
            raw_target = None
        exists = path.exists()
        resolved: Path | None = None
        if exists:
            try:
                resolved = path.resolve()
            except OSError:
                resolved = None
        elif raw_target:
            cand = Path(raw_target)
            resolved = cand if cand.is_absolute() else (path.parent / cand)
        return kind, raw_target, resolved, not exists

    if path.is_dir():
        return "dir", None, path.resolve(), False
    return "file", None, path.resolve(), False


def _norm_root_key(path: Path) -> str:
    return os.path.normcase(str(path.resolve()))


def audit_global(home: Path) -> dict[str, Any]:
    """只读巡检三端全局风格文件（<= 1600 B 与流程越界）及 zengbh-mode 常见挂载位。"""
    home_resolved = home.resolve()
    style_files: list[dict[str, Any]] = []
    mounts: list[dict[str, Any]] = []
    summary_notes: list[str] = []

    for parts in GLOBAL_STYLE_SLOTS:
        slot = "/".join(parts)
        fp = home_resolved.joinpath(*parts)
        if not fp.is_file():
            style_files.append({
                "slot": slot, "path": str(fp), "exists": False,
                "bytes": 0, "over_limit": False, "bleed_hits": [], "notes": [],
            })
            continue
        try:
            raw_bytes = fp.read_bytes()
        except OSError:
            raw_bytes = b""
        size = len(raw_bytes.replace(b"\r\n", b"\n"))
        text = safe_read_text(fp)
        over_limit = size > GLOBAL_STYLE_LIMIT_BYTES
        bleed_hits = [label for label, regex in GLOBAL_BLEED_RES if regex.search(text)]
        notes: list[str] = []
        if over_limit:
            notes.append(f"偏胖({size} B > {GLOBAL_STYLE_LIMIT_BYTES} B，建议仅保留说话与排版)")
        if bleed_hits:
            notes.append(f"疑似混入研发流程/脚本({', '.join(bleed_hits)})")
        style_files.append({
            "slot": slot, "path": str(fp), "exists": True,
            "bytes": size, "over_limit": over_limit, "bleed_hits": bleed_hits, "notes": notes,
        })

    canonical_roots: dict[str, str] = {}
    for parts in MOUNT_SLOTS:
        slot = "/".join(parts)
        mp = home_resolved.joinpath(*parts)
        if not os.path.lexists(mp):
            continue
        kind, raw_target, resolved, broken = inspect_mount_link(mp)
        notes = []
        target_posix = (raw_target or "").replace("\\", "/").rstrip("/").lower()
        resolved_posix = (resolved.as_posix() if resolved else "").rstrip("/").lower()

        single_subdir_link = False
        if kind in ("symlink", "junction"):
            if target_posix.endswith("/skills/zengbh-mode") or resolved_posix.endswith("/skills/zengbh-mode"):
                single_subdir_link = True
            elif not broken and mp.is_dir():
                if (mp / "SKILL.md").is_file() and not (mp / "skills").is_dir() and not (mp / "scripts").is_dir():
                    single_subdir_link = True

        v1_reasons: list[str] = []
        if broken:
            notes.append("失效软链/悬空 Junction（目标不存在）")
        elif single_subdir_link:
            notes.append("单子目录错链（仅指向 skills/zengbh-mode，会破坏相对路径与 <KIT> 解析）")
        elif mp.is_dir():
            if not (mp / "scripts" / "zkit.py").is_file():
                v1_reasons.append("缺 scripts/zkit.py")
            for old_skill in LEGACY_V1_SKILLS:
                if (mp / "skills" / old_skill).exists():
                    v1_reasons.append(f"残留 skills/{old_skill}")
            if v1_reasons:
                notes.append(f"v1 旧结构（{'、'.join(v1_reasons)}）")
        else:
            notes.append("非目录挂载项")

        if not broken and resolved is not None and mp.is_dir():
            if single_subdir_link and resolved_posix.endswith("/skills/zengbh-mode"):
                root_cand = resolved.parent.parent
                if (root_cand / "skills" / "zengbh-mode").is_dir():
                    canonical_roots.setdefault(_norm_root_key(root_cand), str(root_cand.resolve()))
            else:
                canonical_roots.setdefault(_norm_root_key(resolved), str(resolved.resolve()))

        mounts.append({
            "slot": slot,
            "path": str(mp),
            "kind": kind,
            "target": raw_target,
            "resolved": str(resolved) if resolved else None,
            "broken": broken,
            "single_subdir_link": single_subdir_link,
            "is_v1": bool(v1_reasons),
            "v1_reasons": v1_reasons,
            "notes": notes,
        })

    unique_copy_roots = sorted(canonical_roots.values())
    duplicate_copies = len(unique_copy_roots) > 1
    if duplicate_copies:
        summary_notes.append(
            f"检测到 {len(unique_copy_roots)} 份独立物理副本，存在版本分裂风险："
            + "、".join(f"`{r}`" for r in unique_copy_roots)
        )
    if any(m["single_subdir_link"] for m in mounts):
        summary_notes.append("存在单子目录错链，建议改为完整套件目录挂载或按绝对路径调用")
    if any(m["is_v1"] for m in mounts):
        summary_notes.append("存在 v1 旧结构副本，建议同步升级为 v2 完整仓库或清理")

    return {
        "home": str(home_resolved),
        "style_files": style_files,
        "mounts": mounts,
        "unique_copy_roots": unique_copy_roots,
        "duplicate_copies": duplicate_copies,
        "notes": summary_notes,
    }


def audit_private_layer(main_repo: Path, common_git_dir: Path, profile_path: Path | None, is_legacy: bool) -> dict[str, Any]:
    agent_dir = profile_path.parent if profile_path else (main_repo / ".agent")
    glossary_path = agent_dir / "glossary.md"
    inbox_path = agent_dir / "inbox.md"

    excluded = zkit.is_agent_excluded(common_git_dir)
    glossary_bytes = glossary_path.stat().st_size if glossary_path.is_file() else 0
    glossary_dead = find_dead_links(glossary_path, main_repo) if glossary_path.is_file() else []
    inbox_items = zkit.parse_inbox_items(inbox_path)

    notes: list[str] = []
    if not excluded:
        notes.append("`.git/info/exclude` 未屏蔽 `.agent/`，存在误提交污染团队仓风险（运行 `zkit.py init` 修复）")
    if is_legacy:
        notes.append("检测到旧档案 `.agent/zengbh-profile.md`，建议重命名为 `.agent/profile.md`")
    if glossary_bytes > zkit.GLOSSARY_LIMIT_BYTES:
        notes.append(f"`.agent/glossary.md` 偏大 ({glossary_bytes} B > {zkit.GLOSSARY_LIMIT_BYTES} B)")
    if glossary_dead:
        notes.append(f"`.agent/glossary.md` 存在死链 {len(glossary_dead)} 处")
    if len(inbox_items) >= 5:
        notes.append(f"`.agent/inbox.md` 积压 {len(inbox_items)} 条待转正纠偏，建议跑 `/zengbh-mode:meta`")

    return {
        "agent_excluded": excluded,
        "profile_is_legacy": is_legacy,
        "glossary_exists": glossary_path.is_file(),
        "glossary_bytes": glossary_bytes,
        "glossary_dead_links": glossary_dead,
        "inbox_pending": len(inbox_items),
        "notes": notes,
    }


def audit_docs(repo: Path, main_repo: Path, common_git_dir: Path, profile_path: Path | None, is_legacy: bool, profile_kv: dict[str, str]) -> dict[str, Any]:
    l0_entries: list[dict[str, Any]] = []
    l1_context: list[dict[str, Any]] = []
    l2_specs: list[dict[str, Any]] = []
    l2_requirements: list[dict[str, Any]] = []
    l2_analysis: list[dict[str, Any]] = []
    root_stray_docs: list[dict[str, Any]] = []
    l3_archive_stats = {"files": 0, "bytes": 0}

    private_layer = audit_private_layer(main_repo, common_git_dir, profile_path, is_legacy)

    agents_text = ""
    for p in sorted(repo.iterdir()):
        if not p.is_file() or p.suffix.lower() != ".md":
            continue
        low = p.name.lower()
        size_kb = round(p.stat().st_size / 1024, 2)
        if low in ("agents.md", "claude.md"):
            text = safe_read_text(p)
            if low == "agents.md":
                agents_text = text
            dead = find_dead_links(p, repo)
            notes: list[str] = []
            if low == "agents.md" and size_kb > 8.0:
                notes.append(f"偏胖({size_kb}KB>8KB，建议下沉细则)")
            if low == "claude.md":
                non_empty = [ln.strip() for ln in text.splitlines() if ln.strip()]
                if not any("@AGENTS.md" in ln for ln in non_empty) or size_kb > 1.5:
                    notes.append("未收敛为 @AGENTS.md 或补充正文偏长（>1.5KB）")
            if dead:
                notes.append(f"死链 {len(dead)} 处")
            l0_entries.append({
                "path": p.name, "size_kb": size_kb, "mtime": mtime_str(p),
                "age_days": days_since_mtime(p), "dead_links": dead, "notes": notes,
            })
        elif low not in STANDARD_ROOT_DOCS:
            c_tr, tr_out, _ = zkit.run_git(repo, ["ls-files", "--", p.name])
            is_tracked = c_tr == 0 and bool(tr_out)
            root_stray_docs.append({
                "path": p.name, "size_kb": size_kb, "mtime": mtime_str(p),
                "age_days": days_since_mtime(p), "tracked": is_tracked,
                "suggestion": "Git追踪的团队文档(勿随意删)" if is_tracked else "本地非规范文档，建议归入 L1/L2 或归档",
            })

    context_dir = main_repo / ".agent" / "context"
    if context_dir.is_dir():
        for p in sorted(context_dir.rglob("*.md")):
            rel = display_rel(p, main_repo)
            size_kb = round(p.stat().st_size / 1024, 2)
            sensitive = is_sensitive_file(p)
            indexed = (p.name in agents_text) or (rel in agents_text)
            dead = [] if sensitive else find_dead_links(p, main_repo)
            notes = []
            if sensitive:
                notes.append("敏感凭据文件(仅采元数据)")
            if not indexed and agents_text:
                notes.append("未被 AGENTS.md 索引(孤儿文档)")
            if size_kb > 16.0:
                notes.append(f"体积偏大({size_kb}KB)")
            if dead:
                notes.append(f"死链 {len(dead)} 处")
            l1_context.append({
                "path": rel, "size_kb": size_kb, "mtime": mtime_str(p),
                "age_days": days_since_mtime(p), "indexed_in_agents": indexed,
                "dead_links": dead, "notes": notes,
            })

    profile_base = repo if (profile_path and profile_path.parent.parent == repo) else main_repo
    specs_dir = zkit.resolve_profile_dir(profile_base, profile_kv, "specs_dir", ".agent/specs")
    archive_dir = zkit.resolve_profile_dir(profile_base, profile_kv, "archive_dir", "docs/archive")
    req_dir = zkit.resolve_profile_dir(profile_base, profile_kv, "docs_req_dir", "docs/requirements")
    archive_rel = display_rel(archive_dir, profile_base)

    if specs_dir.is_dir():
        for p in sorted(specs_dir.rglob("*.md")):
            if p.name.endswith("-上线清单.md"):
                continue
            rel = display_rel(p, main_repo)
            text = safe_read_text(p, max_bytes=4096)
            first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
            m = STATUS_LINE_RE.match(first_line)
            status = m.group(1) if m else "未知状态"
            status_date = m.group(2) if (m and m.group(2)) else mtime_str(p)
            age = days_since_mtime(p)
            if status == "已上线":
                month = status_date[:7] if len(status_date) >= 7 else datetime.now().strftime("%Y-%m")
                suggestion = f"已上线，建议移入 {archive_rel}/{month}/ 留底"
            elif age >= 30:
                suggestion = f"停留在「{status}」已 {age} 天，确认是否归档或废弃"
            else:
                suggestion = "活期进行中，保留"
            l2_specs.append({"path": rel, "status": status, "status_date": status_date, "age_days": age, "suggestion": suggestion})

    if req_dir.is_dir():
        for child in sorted(req_dir.iterdir()):
            if child.is_dir():
                cnt, sz, age, d_str = dir_stats(child)
                l2_requirements.append({
                    "path": display_rel(child, main_repo) + "/", "files": cnt, "size_kb": round(sz / 1024, 1),
                    "mtime": d_str, "age_days": age,
                    "suggestion": "导出包静置较久，若已上线建议清理" if age >= 14 else "近期需求资料，保留",
                })

    if archive_dir.is_dir():
        cnt, sz, _, _ = dir_stats(archive_dir)
        l3_archive_stats = {"files": cnt, "bytes": sz}

    docs_dir = main_repo / "docs"
    if docs_dir.is_dir():
        for p in sorted(docs_dir.rglob("*.md")):
            if archive_dir in p.parents or req_dir in p.parents or specs_dir in p.parents:
                continue
            rel = display_rel(p, main_repo)
            age = days_since_mtime(p)
            is_draft = "/_drafts/" in ("/" + rel.lower()) or "draft" in p.stem.lower()
            month = mtime_str(p)[:7]
            if is_draft:
                suggestion = "过程草稿，定论已产出则建议删除"
            elif age >= 14:
                suggestion = f"已静置 {age} 天，若已结案建议移入 {archive_rel}/{month}/"
            else:
                suggestion = "近期文档，确认是否仍在推进"
            l2_analysis.append({
                "path": rel, "size_kb": round(p.stat().st_size / 1024, 2),
                "mtime": mtime_str(p), "age_days": age, "is_draft": is_draft, "suggestion": suggestion,
            })

    return {
        "private_layer": private_layer,
        "L0_entry": l0_entries,
        "L1_context": l1_context,
        "L2_specs": l2_specs,
        "L2_requirements": l2_requirements,
        "L2_analysis": l2_analysis,
        "root_stray_docs": root_stray_docs,
        "L3_archive": l3_archive_stats,
        "resolved_dirs": {
            "specs_dir": str(specs_dir),
            "docs_req_dir": str(req_dir),
            "archive_dir": str(archive_dir),
        },
    }


def classify_branch_merge_state(repo: Path, base: str, branch: str, branch_sha: str) -> str:
    """区分真实已合入('merged')、相对基线领先0提交的空分支('empty')与未合入('unmerged')。"""
    c_cnt, cnt_out, _ = zkit.run_git(repo, ["rev-list", "--left-right", "--count", f"{base}...{branch}"])
    if c_cnt != 0:
        return "unmerged"
    parts = cnt_out.split()
    if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        return "unmerged"
    behind, ahead = int(parts[0]), int(parts[1])

    if ahead > 0:
        c_ch, ch_out, _ = zkit.run_git(repo, ["cherry", base, branch])
        ch_lines = [ln for ln in ch_out.splitlines() if ln.strip()]
        if c_ch == 0 and ch_lines and all(ln.startswith("-") for ln in ch_lines):
            return "merged"
        return "unmerged"

    # ahead == 0：与基线同指或位于基线 first-parent 链上的视为空分支（或 fast-forward），不自动判为可安全删除
    if behind == 0:
        return "empty"
    c_fp, fp_out, _ = zkit.run_git(repo, ["rev-list", "--first-parent", f"--max-count={behind + 1}", base])
    if c_fp != 0:
        return "empty"
    if branch_sha in set(fp_out.splitlines()):
        return "empty"
    return "merged"


def audit_board(repo: Path, prefix: str | None, base_branches: list[str], do_fetch: bool) -> dict[str, Any]:
    if do_fetch:
        zkit.run_git(repo, ["fetch", "--prune", "origin"])

    code, wt_out, _ = zkit.run_git(repo, ["worktree", "list", "--porcelain"])
    worktrees: list[dict[str, Any]] = []
    if code == 0:
        cur: dict[str, Any] = {}
        for line in wt_out.splitlines() + [""]:
            if not line.strip():
                if cur.get("path"):
                    wt_path = Path(cur["path"])
                    wip_cnt = 0
                    scratch_cnt = 0
                    if wt_path.is_dir():
                        c2, st_out, _ = zkit.run_git(wt_path, ["status", "--porcelain"])
                        if c2 == 0:
                            for ln in st_out.splitlines():
                                if not ln.strip():
                                    continue
                                if ln.startswith("?? "):
                                    scratch_cnt += 1
                                else:
                                    wip_cnt += 1
                    cur["wip_files"] = wip_cnt
                    cur["scratch_files"] = scratch_cnt
                    cur["dirty_files"] = wip_cnt + scratch_cnt
                    worktrees.append(cur)
                cur = {}
                continue
            if line.startswith("worktree "):
                cur["path"] = line[len("worktree "):].strip()
            elif line.startswith("branch "):
                cur["branch"] = line[len("branch "):].strip().removeprefix("refs/heads/")
            elif line.startswith("HEAD "):
                cur["head"] = line[len("HEAD "):].strip()[:8]
            elif line == "detached":
                cur["branch"] = "(detached)"

    wt_by_branch = {w.get("branch"): w for w in worktrees if w.get("branch") and w.get("branch") != "(detached)"}

    valid_bases: list[str] = []
    for b in base_branches:
        for cand in (f"origin/{b}", b):
            c, _, _ = zkit.run_git(repo, ["rev-parse", "--verify", cand])
            if c == 0:
                valid_bases.append(cand)
                break

    fmt = "%(refname:short)\t%(objectname)\t%(upstream:short)\t%(upstream:track)\t%(committerdate:short)\t%(subject)"
    code, br_out, _ = zkit.run_git(repo, ["for-each-ref", "--sort=-committerdate", f"--format={fmt}", "refs/heads"])
    branches: list[dict[str, Any]] = []
    if code == 0:
        for line in br_out.splitlines():
            parts = line.split("\t", 5)
            if len(parts) < 6:
                continue
            name, branch_sha, upstream, track, cdate, subject = parts
            if prefix and not name.startswith(prefix):
                continue

            merged_into: list[str] = []
            empty_bases: list[str] = []
            for base in valid_bases:
                state = classify_branch_merge_state(repo, base, name, branch_sha)
                if state == "merged":
                    merged_into.append(base)
                elif state == "empty":
                    empty_bases.append(base)

            wt = wt_by_branch.get(name)
            wip_n = wt["wip_files"] if wt else 0
            scratch_n = wt["scratch_files"] if wt else 0
            if wt and wip_n > 0:
                extra = f"（另含 {scratch_n} 个未跟踪草稿）" if scratch_n else ""
                suggestion = f"worktree 有 {wip_n} 处已跟踪未提交改动{extra}，暂不清理"
            elif merged_into:
                if wt and scratch_n > 0:
                    suggestion = f"已合入 {', '.join(merged_into)}，但 worktree 仅含 {scratch_n} 个未跟踪草稿，确认可丢弃后再回收"
                else:
                    suggestion = f"已合入 {', '.join(merged_into)}，可安全删除" + ("并回收 worktree" if wt else "")
            elif wt and scratch_n > 0:
                suggestion = f"worktree 仅含 {scratch_n} 个未跟踪草稿（无已跟踪改动），确认用途后保留或清理"
            elif empty_bases:
                suggestion = f"相对 {', '.join(empty_bases)} 领先 0 个提交（刚切出空分支或已 fast-forward），请确认用途，勿直接删除"
            elif not upstream:
                suggestion = "未推送远端，确认是进行中还是废弃"
            else:
                suggestion = "进行中或待合入，保留"

            branches.append({
                "branch": name, "upstream": upstream or "无", "track": track or "同步",
                "last_commit_date": cdate, "subject": subject,
                "worktree": wt["path"] if wt else None,
                "wip_files": wip_n,
                "scratch_files": scratch_n,
                "dirty_files": wt["dirty_files"] if wt else 0,
                "merged_into": merged_into, "empty_bases": empty_bases, "suggestion": suggestion,
            })

    return {
        "prefix_filter": prefix or "(未配置个人前缀，显示全部本地分支)",
        "base_branches_checked": valid_bases,
        "worktrees": worktrees,
        "personal_branches": branches,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = ["## 工作区治理体检报告"]
    if report.get("repo"):
        lines.append(f"- 仓库：`{report['repo']}`")
    else:
        lines.append("- 模式：仅全局层巡检（已跳过 Git 仓库校验）")
    if report.get("profile_path"):
        lines.append(f"- Profile：`{report['profile_path']}`")
    for w in report["warnings"]:
        lines.append(f"- ⚠️ {w}")
    lines.append("")

    if "global" in report:
        g = report["global"]
        lines.append("### 零、全局层体检（风格文件与套件挂载）")
        lines.append(f"- 主目录：`{g['home']}`")
        for sf in g["style_files"]:
            if not sf["exists"]:
                lines.append(f"- [风格] `{sf['slot']}` — 未配置")
            else:
                note = f" ⚠️ {'；'.join(sf['notes'])}" if sf["notes"] else " ✅ 正常"
                lines.append(f"- [风格] `{sf['slot']}` ({sf['bytes']} B){note}")
        if not g["mounts"]:
            lines.append("- [挂载] 未在常见路径发现 zengbh-mode")
        else:
            for m in g["mounts"]:
                tgt = f" -> `{m['target']}`" if m["target"] else ""
                note = f" ⚠️ {'；'.join(m['notes'])}" if m["notes"] else " ✅ v2 完整"
                lines.append(f"- [挂载:{m['kind']}] `{m['slot']}`{tgt}{note}")
        for n in g["notes"]:
            lines.append(f"  - ⚠️ {n}")
        lines.append("")

    if "docs" in report:
        d = report["docs"]
        pl = d["private_layer"]
        lines.append("### 一、私有隔离层 (.agent/)")
        lines.append(
            f"- `info/exclude` 屏蔽：{'✅ 已屏蔽' if pl['agent_excluded'] else '⚠️ 未屏蔽'}｜"
            f"`glossary.md`：{pl['glossary_bytes']} B｜`inbox.md` 待转正：{pl['inbox_pending']} 条"
        )
        for n in pl["notes"]:
            lines.append(f"  - ⚠️ {n}")
        lines.append("")

        lines.append("### 二、四层文档体检")
        for x in d["L0_entry"]:
            note = f" ⚠️ {'；'.join(x['notes'])}" if x["notes"] else " ✅ 正常"
            lines.append(f"- [L0] `{x['path']}` ({x['size_kb']}KB){note}")
        for x in d["root_stray_docs"]:
            lines.append(f"- [根目录] `{x['path']}` ({x['size_kb']}KB) — {x['suggestion']}")
        for x in d["L1_context"]:
            note = f" ⚠️ {'；'.join(x['notes'])}" if x["notes"] else " ✅ 正常"
            lines.append(f"- [L1] `{x['path']}` ({x['size_kb']}KB){note}")
        for x in d["L2_specs"]:
            lines.append(f"- [L2-定稿] `{x['path']}` [{x['status']} {x['status_date']}] — {x['suggestion']}")
        for x in d["L2_requirements"]:
            lines.append(f"- [L2-导出] `{x['path']}` ({x['files']} 文件, {x['size_kb']}KB) — {x['suggestion']}")
        for x in d["L2_analysis"]:
            tag = "草稿" if x["is_draft"] else "分析"
            lines.append(f"- [L2-{tag}] `{x['path']}` ({x['size_kb']}KB) — {x['suggestion']}")
        arch = d["L3_archive"]
        lines.append(f"- [L3-归档] {arch['files']} 个文件（{round(arch['bytes'] / 1024, 1)}KB）")
        lines.append("")

    if "board" in report:
        b = report["board"]
        lines.append("### 三、Worktree 与个人分支看板")
        lines.append(f"- 前缀过滤：`{b['prefix_filter']}`｜基线：{', '.join(b['base_branches_checked']) or '未指定'}")
        for w in b["worktrees"]:
            wip_n = w.get("wip_files", 0)
            scratch_n = w.get("scratch_files", 0)
            if wip_n and scratch_n:
                dirty = f"⚠️ {wip_n} 已跟踪 / {scratch_n} 未跟踪草稿"
            elif wip_n:
                dirty = f"⚠️ {wip_n} 处已跟踪未提交"
            elif scratch_n:
                dirty = f"⚠️ 仅 {scratch_n} 个未跟踪草稿"
            else:
                dirty = "干净"
            lines.append(f"- [WT] `{w['path']}` -> `{w.get('branch', '?')}` ({dirty})")
        for br in b["personal_branches"]:
            lines.append(f"- [BR] `{br['branch']}` ({br['last_commit_date']}｜远端:{br['upstream']}) — {br['suggestion']}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="zengbh-mode 工作区文档闭环、全局层与分支/Worktree 只读体检脚本")
    parser.add_argument("--workspace", default=".", help="目标仓库路径（--scope global 时可省略）")
    parser.add_argument("--scope", choices=("all", "global", "docs", "board"), default="all", help="体检范围")
    parser.add_argument("--home", default=None, help="用户主目录路径（默认当前用户 home，供单测隔离）")
    parser.add_argument("--prefix", default=None, help="个人分支前缀过滤（默认读 profile）")
    parser.add_argument("--fetch", action="store_true", help="看板前先执行 git fetch --prune origin")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    args = parser.parse_args()

    home_dir = Path(args.home).resolve() if args.home else Path.home().resolve()
    warnings: list[str] = []

    report: dict[str, Any] = {
        "repo": None,
        "main_repo": None,
        "profile_path": None,
        "warnings": warnings,
    }

    if args.scope == "global":
        report["global"] = audit_global(home_dir)
    else:
        try:
            repo, main_repo, common_git_dir = zkit.resolve_git_dirs(Path(args.workspace).resolve())
        except RuntimeError as exc:
            sys.stderr.write(f"错误：{exc}\n")
            return 1

        profile_path, is_legacy, _ = zkit.locate_profile(repo, main_repo)
        profile_kv: dict[str, str] = {}
        if profile_path:
            profile_kv = zkit.parse_profile_kv(safe_read_text(profile_path))
            if is_legacy:
                warnings.append("兼容模式：当前读取旧档案 `zengbh-profile.md`，建议重命名为 `.agent/profile.md`。")

        prefix = args.prefix if args.prefix is not None else normalize_prefix(profile_kv.get("personal_prefix", ""))
        base_branches = parse_base_branches(profile_kv.get("base_branches", ""))

        report["repo"] = str(repo)
        report["main_repo"] = str(main_repo)
        report["profile_path"] = str(profile_path) if profile_path else None

        if args.scope == "all":
            report["global"] = audit_global(home_dir)
        if args.scope in ("all", "docs"):
            report["docs"] = audit_docs(repo, main_repo, common_git_dir, profile_path, is_legacy, profile_kv)
        if args.scope in ("all", "board"):
            report["board"] = audit_board(repo, prefix, base_branches, args.fetch)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
