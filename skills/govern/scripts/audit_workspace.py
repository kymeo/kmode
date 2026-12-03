#!/usr/bin/env python3
"""zengbh-mode 工作区治理体检脚本：只读采集四层文档状态（含 Git 忽略的本地目录）与个人分支/Worktree 看板（仅依赖 Python 3.10+ 标准库）。"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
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

SKIP_DIRS = {".git", "node_modules", "target", "dist", "build", "out", "__pycache__", ".idea", ".openidea", ".vscode"}
STANDARD_ROOT_DOCS = {"readme.md", "agents.md", "claude.md", "changelog.md", "contributing.md", "license.md", "notice.md"}
SENSITIVE_NAME_HINTS = ("credential", "secret", "password", "token", "apikey", "api_key", "private_key")

MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)")
STATUS_LINE_RE = re.compile(r"^状态\s*[:：]\s*(\S+)(?:\s+(\d{4}-\d{2}-\d{2}))?")
PERSONAL_PREFIX_RE = re.compile(r"`([A-Za-z0-9_-]+)/<")
BASE_BRANCH_RE = re.compile(r"(?:基线|生产)\s*[:：]?\s*`([A-Za-z0-9_./-]+)`")


def run_git(repo: Path, args: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(
        ["git", "-c", "core.quotePath=false", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout, proc.stderr


def resolve_repo_root(workspace: Path) -> Path:
    code, out, err = run_git(workspace, ["rev-parse", "--show-toplevel"])
    if code != 0 or not out.strip():
        raise RuntimeError(f"无法定位 Git 仓库根目录：{err.strip() or workspace}")
    return Path(out.strip())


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
    file_count = 0
    total_bytes = 0
    latest_mtime = 0.0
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
            if not resolved.exists():
                # 也尝试相对仓库根解析
                alt = (repo / target_no_anchor.lstrip("/")).resolve()
                if not alt.exists():
                    dead.append(target)
    return sorted(set(dead))


def load_profile_hints(repo: Path) -> dict[str, Any]:
    hints: dict[str, Any] = {"profile_path": None, "personal_prefix": None, "base_branches": []}
    profile = repo / ".agent" / "zengbh-profile.md"
    if not profile.is_file():
        code, common_dir, _ = run_git(repo, ["rev-parse", "--path-format=absolute", "--git-common-dir"])
        if code == 0 and common_dir.strip():
            candidate = Path(common_dir.strip()).parent / ".agent" / "zengbh-profile.md"
            if candidate.is_file():
                profile = candidate
    if not profile.is_file():
        return hints

    hints["profile_path"] = str(profile)
    text = safe_read_text(profile)
    m = PERSONAL_PREFIX_RE.search(text)
    if m:
        hints["personal_prefix"] = m.group(1) + "/"
    bases = BASE_BRANCH_RE.findall(text)
    hints["base_branches"] = list(dict.fromkeys(bases))
    return hints


def audit_docs(repo: Path) -> dict[str, Any]:
    l0_entries: list[dict[str, Any]] = []
    l1_context: list[dict[str, Any]] = []
    l2_specs: list[dict[str, Any]] = []
    l2_requirements: list[dict[str, Any]] = []
    l2_analysis: list[dict[str, Any]] = []
    root_stray_docs: list[dict[str, Any]] = []
    l3_archive_stats = {"files": 0, "bytes": 0}

    agents_text = ""
    # 1. L0 入口索引 & 根目录野文档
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
                notes.append(f"偏胖({size_kb}KB>8KB，建议下沉细则到 L1)")
            if low == "claude.md":
                non_empty = [ln.strip() for ln in text.splitlines() if ln.strip()]
                has_ref = any("@AGENTS.md" in ln for ln in non_empty)
                if not has_ref or size_kb > 1.5:
                    notes.append("未收敛为 @AGENTS.md 或补充正文偏长（>1.5KB，存在双源维护风险）")
            if dead:
                notes.append(f"死链 {len(dead)} 处")
            l0_entries.append({
                "path": p.name,
                "size_kb": size_kb,
                "mtime": mtime_str(p),
                "age_days": days_since_mtime(p),
                "dead_links": dead,
                "notes": notes,
            })
        elif low not in STANDARD_ROOT_DOCS:
            c_tr, tr_out, _ = run_git(repo, ["ls-files", "--", p.name])
            is_tracked = (c_tr == 0 and bool(tr_out.strip()))
            root_stray_docs.append({
                "path": p.name,
                "size_kb": size_kb,
                "mtime": mtime_str(p),
                "age_days": days_since_mtime(p),
                "tracked": is_tracked,
                "suggestion": "Git追踪的团队文档(请勿随意删除)" if is_tracked else "本地非规范文档，建议确认用途后归入 L1/L2 或归档",
            })

    # 2. L1 常驻知识层（.agent/context/*.md）
    context_dir = repo / ".agent" / "context"
    if context_dir.is_dir():
        for p in sorted(context_dir.rglob("*.md")):
            rel = p.relative_to(repo).as_posix()
            size_kb = round(p.stat().st_size / 1024, 2)
            sensitive = is_sensitive_file(p)
            indexed = (p.name in agents_text) or (rel in agents_text)
            dead = [] if sensitive else find_dead_links(p, repo)
            notes = []
            if sensitive:
                notes.append("敏感凭据文件(仅采元数据，不读正文)")
            if not indexed and agents_text:
                notes.append("未被 AGENTS.md 索引(孤儿常驻文档)")
            if size_kb > 16.0:
                notes.append(f"体积偏大({size_kb}KB)")
            if dead:
                notes.append(f"死链 {len(dead)} 处")
            l1_context.append({
                "path": rel,
                "size_kb": size_kb,
                "mtime": mtime_str(p),
                "age_days": days_since_mtime(p),
                "indexed_in_agents": indexed,
                "dead_links": dead,
                "notes": notes,
            })

    # 3. L2 定稿（.agent/specs/*.md）
    specs_dir = repo / ".agent" / "specs"
    if specs_dir.is_dir():
        for p in sorted(specs_dir.rglob("*.md")):
            rel = p.relative_to(repo).as_posix()
            text = safe_read_text(p, max_bytes=4096)
            first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
            m = STATUS_LINE_RE.match(first_line)
            status = m.group(1) if m else "未知状态"
            status_date = m.group(2) if (m and m.group(2)) else mtime_str(p)
            age = days_since_mtime(p)
            if status == "已上线":
                month = status_date[:7] if len(status_date) >= 7 else datetime.now().strftime("%Y-%m")
                suggestion = f"已上线，建议移入 docs/archive/{month}/ 留底"
            elif age >= 30:
                suggestion = f"停留在「{status}」已 {age} 天，请确认是否已上线可归档或废弃"
            else:
                suggestion = "活期进行中，保留"
            l2_specs.append({
                "path": rel,
                "status": status,
                "status_date": status_date,
                "age_days": age,
                "suggestion": suggestion,
            })

    # 4. L2 需求导出目录（docs/requirements/*）
    req_dir = repo / "docs" / "requirements"
    if req_dir.is_dir():
        for child in sorted(req_dir.iterdir()):
            if child.is_dir():
                cnt, sz, age, d_str = dir_stats(child)
                l2_requirements.append({
                    "path": child.relative_to(repo).as_posix() + "/",
                    "files": cnt,
                    "size_kb": round(sz / 1024, 1),
                    "mtime": d_str,
                    "age_days": age,
                    "suggestion": "导出包占用空间，若对应需求已上线建议清理（留定稿归档即可）" if age >= 14 else "近期需求资料，保留",
                })

    # 5. L2 专题分析与草稿（docs/analysis/** 及 docs/ 下其他非 archive/requirements 的 md）
    docs_dir = repo / "docs"
    if docs_dir.is_dir():
        archive_dir = docs_dir / "archive"
        if archive_dir.is_dir():
            cnt, sz, _, _ = dir_stats(archive_dir)
            l3_archive_stats = {"files": cnt, "bytes": sz}

        for p in sorted(docs_dir.rglob("*.md")):
            rel = p.relative_to(repo).as_posix()
            if rel.startswith(("docs/archive/", "docs/requirements/")):
                continue
            age = days_since_mtime(p)
            size_kb = round(p.stat().st_size / 1024, 2)
            is_draft = "/_drafts/" in ("/" + rel.lower()) or "draft" in p.stem.lower()
            month = mtime_str(p)[:7]
            if is_draft:
                suggestion = "过程草稿，定论已产出则高置信度建议删除"
            elif age >= 14:
                suggestion = f"已静置 {age} 天，若专题已结案建议移入 docs/archive/{month}/ 留底"
            else:
                suggestion = "近期分析文档，确认是否仍在推进"
            l2_analysis.append({
                "path": rel,
                "size_kb": size_kb,
                "mtime": mtime_str(p),
                "age_days": age,
                "is_draft": is_draft,
                "suggestion": suggestion,
            })

    return {
        "L0_entry": l0_entries,
        "L1_context": l1_context,
        "L2_specs": l2_specs,
        "L2_requirements": l2_requirements,
        "L2_analysis": l2_analysis,
        "root_stray_docs": root_stray_docs,
        "L3_archive": l3_archive_stats,
    }


def audit_board(repo: Path, prefix: str | None, base_branches: list[str], do_fetch: bool) -> dict[str, Any]:
    if do_fetch:
        run_git(repo, ["fetch", "--prune", "origin"])

    # 1. 解析全部 worktree
    code, wt_out, _ = run_git(repo, ["worktree", "list", "--porcelain"])
    worktrees: list[dict[str, Any]] = []
    if code == 0:
        cur: dict[str, Any] = {}
        for line in wt_out.splitlines() + [""]:
            if not line.strip():
                if cur.get("path"):
                    wt_path = Path(cur["path"])
                    dirty_cnt = 0
                    if wt_path.is_dir():
                        c2, st_out, _ = run_git(wt_path, ["status", "--porcelain"])
                        if c2 == 0:
                            dirty_cnt = sum(1 for ln in st_out.splitlines() if ln.strip())
                    cur["dirty_files"] = dirty_cnt
                    worktrees.append(cur)
                cur = {}
                continue
            if line.startswith("worktree "):
                cur["path"] = line[len("worktree "):].strip()
            elif line.startswith("branch "):
                ref = line[len("branch "):].strip()
                cur["branch"] = ref.removeprefix("refs/heads/")
            elif line.startswith("HEAD "):
                cur["head"] = line[len("HEAD "):].strip()[:8]
            elif line == "detached":
                cur["branch"] = "(detached)"

    wt_by_branch = {w.get("branch"): w for w in worktrees if w.get("branch") and w.get("branch") != "(detached)"}

    # 2. 筛选个人本地分支（过滤掉远端同事分支）
    fmt = "%(refname:short)\t%(upstream:short)\t%(upstream:track)\t%(committerdate:short)\t%(subject)"
    code, br_out, _ = run_git(repo, ["for-each-ref", "--sort=-committerdate", f"--format={fmt}", "refs/heads"])
    branches: list[dict[str, Any]] = []

    # 解析可用的基线参考（用于判断是否已合入）
    valid_bases: list[str] = []
    for b in base_branches:
        for cand in (f"origin/{b}", b):
            c, _, _ = run_git(repo, ["rev-parse", "--verify", cand])
            if c == 0:
                valid_bases.append(cand)
                break

    if code == 0:
        for line in br_out.splitlines():
            if not line.strip():
                continue
            parts = line.split("\t", 4)
            if len(parts) < 5:
                continue
            name, upstream, track, cdate, subject = parts
            if prefix and not name.startswith(prefix):
                continue

            merged_into: list[str] = []
            for base in valid_bases:
                # 若 cherry 输出全部是 '-' 或为空，说明提交已合入或 cherry-pick 到基线
                c_ch, ch_out, _ = run_git(repo, ["cherry", base, name])
                if c_ch == 0:
                    unmerged = [ln for ln in ch_out.splitlines() if ln.startswith("+")]
                    if not unmerged:
                        merged_into.append(base)

            wt = wt_by_branch.get(name)
            if wt and wt["dirty_files"] > 0:
                suggestion = f"所在 worktree 有 {wt['dirty_files']} 个未提交改动，暂不清理"
            elif merged_into:
                suggestion = f"已合入 {', '.join(merged_into)}，可安全删除分支" + ("并回收 worktree" if wt else "")
            elif not upstream:
                suggestion = "未推送远端，请确认是进行中还是废弃"
            else:
                suggestion = "进行中或待合入，保留"

            branches.append({
                "branch": name,
                "upstream": upstream or "无",
                "track": track or "同步",
                "last_commit_date": cdate,
                "subject": subject,
                "worktree": wt["path"] if wt else None,
                "dirty_files": wt["dirty_files"] if wt else 0,
                "merged_into": merged_into,
                "suggestion": suggestion,
            })

    return {
        "prefix_filter": prefix or "(未配置个人前缀，显示全部本地分支)",
        "base_branches_checked": valid_bases,
        "worktrees": worktrees,
        "personal_branches": branches,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"## 工作区治理体检报告")
    lines.append(f"- 仓库：`{report['repo']}`")
    if report["profile_path"]:
        lines.append(f"- 项目档案：`{report['profile_path']}`")
    lines.append("")

    if "docs" in report:
        d = report["docs"]
        lines.append("### 一、四层文档体检")
        lines.append("#### L0 入口索引")
        for x in d["L0_entry"]:
            note = f" ⚠️ {'；'.join(x['notes'])}" if x["notes"] else " ✅ 正常"
            lines.append(f"- `{x['path']}` ({x['size_kb']}KB, {x['mtime']}){note}")
            for dl in x["dead_links"]:
                lines.append(f"  - 死链：`{dl}`")
        if d["root_stray_docs"]:
            lines.append("#### 根目录非规范文档")
            for x in d["root_stray_docs"]:
                lines.append(f"- `{x['path']}` ({x['size_kb']}KB, {x['mtime']}) — {x['suggestion']}")

        lines.append(f"#### L1 常驻知识层 (.agent/context/) ({len(d['L1_context'])})")
        for x in d["L1_context"]:
            note = f" ⚠️ {'；'.join(x['notes'])}" if x["notes"] else " ✅ 正常"
            lines.append(f"- `{x['path']}` ({x['size_kb']}KB, {x['mtime']}){note}")
            for dl in x["dead_links"]:
                lines.append(f"  - 死链：`{dl}`")

        lines.append(f"#### L2 需求定稿 (.agent/specs/) ({len(d['L2_specs'])})")
        if not d["L2_specs"]:
            lines.append("- 无")
        for x in d["L2_specs"]:
            lines.append(f"- `{x['path']}` [状态：{x['status']} {x['status_date']}] — {x['suggestion']}")

        lines.append(f"#### L2 需求导出目录 (docs/requirements/) ({len(d['L2_requirements'])})")
        if not d["L2_requirements"]:
            lines.append("- 无")
        for x in d["L2_requirements"]:
            lines.append(f"- `{x['path']}` ({x['files']} 文件, {x['size_kb']}KB, 最近 {x['mtime']}) — {x['suggestion']}")

        lines.append(f"#### L2 专题分析与草稿 (docs/analysis/ 等) ({len(d['L2_analysis'])})")
        if not d["L2_analysis"]:
            lines.append("- 无")
        for x in d["L2_analysis"]:
            tag = "[草稿]" if x["is_draft"] else "[分析]"
            lines.append(f"- {tag} `{x['path']}` ({x['size_kb']}KB, {x['mtime']}) — {x['suggestion']}")

        arch = d["L3_archive"]
        lines.append(f"#### L3 历史归档 (docs/archive/)")
        lines.append(f"- 已归档：{arch['files']} 个文件（{round(arch['bytes'] / 1024, 1)}KB）")
        lines.append("")

    if "board" in report:
        b = report["board"]
        lines.append("### 二、本机 Worktree 与个人分支看板")
        lines.append(f"- 分支筛选：`{b['prefix_filter']}`｜校验基线：{', '.join(b['base_branches_checked']) or '未指定'}")
        lines.append(f"#### 本机 Worktree ({len(b['worktrees'])})")
        for w in b["worktrees"]:
            dirty = f"⚠️ {w['dirty_files']} 处未提交" if w["dirty_files"] else "干净"
            lines.append(f"- `{w['path']}` → `{w.get('branch', '?')}` ({dirty})")

        lines.append(f"#### 个人分支 ({len(b['personal_branches'])})")
        if not b["personal_branches"]:
            lines.append("- 无匹配个人分支")
        for br in b["personal_branches"]:
            wt_s = f"｜worktree: `{br['worktree']}`" if br["worktree"] else ""
            lines.append(
                f"- `{br['branch']}` ({br['last_commit_date']}｜远端:{br['upstream']} {br['track']}{wt_s}) — {br['suggestion']}\n"
                f"  - 最近提交：{br['subject']}"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="zengbh-mode 工作区文档闭环与个人分支/Worktree 只读体检脚本")
    parser.add_argument("--workspace", default=".", help="目标仓库路径")
    parser.add_argument("--scope", choices=("all", "docs", "board"), default="all", help="体检范围")
    parser.add_argument("--prefix", default=None, help="个人分支前缀过滤（默认自动从 .agent/zengbh-profile.md 提取）")
    parser.add_argument("--fetch", action="store_true", help="看板前先执行 git fetch --prune origin")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    args = parser.parse_args()

    try:
        repo = resolve_repo_root(Path(args.workspace).resolve())
    except RuntimeError as exc:
        sys.stderr.write(f"错误：{exc}\n")
        return 1

    hints = load_profile_hints(repo)
    prefix = args.prefix if args.prefix is not None else hints["personal_prefix"]

    report: dict[str, Any] = {
        "repo": str(repo),
        "profile_path": hints["profile_path"],
    }
    if args.scope in ("all", "docs"):
        report["docs"] = audit_docs(repo)
    if args.scope in ("all", "board"):
        report["board"] = audit_board(repo, prefix, hints["base_branches"], args.fetch)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
