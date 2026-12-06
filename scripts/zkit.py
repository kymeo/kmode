#!/usr/bin/env python3
"""zengbh-mode 统一零依赖工具入口（init / context / validate），仅依赖 Python 3.10+ 标准库。"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

if sys.version_info < (3, 10):
    sys.stderr.write("错误：需要 Python 3.10 或更高版本。\n")
    raise SystemExit(2)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

KIT_ROOT = Path(__file__).resolve().parent.parent
PROFILE_NEW = "profile.md"
PROFILE_LEGACY = "zengbh-profile.md"
GLOSSARY_LIMIT_BYTES = 8 * 1024

STATUS_LINE_RE = re.compile(
    r"^状态\s*[:：]\s*(方案已定稿|开发中|待提测|已提测|待上线|已上线)\s+(\d{4}-\d{2}-\d{2})\s*$"
)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
KV_LINE_RE = re.compile(r"^\s*[-*]\s+`([a-z][a-z0-9_]*)`\s*[:：]\s*(.*)$")
LEGACY_KV_RE = re.compile(r"^\s*[-*]\s+\*\*([^*]+)\*\*\s*[:：]\s*(.*)$")
RISK_TAG_RE = re.compile(r"[\[【]\s*(高|中|低|HIGH|MEDIUM|LOW)\s*[\]】]", re.IGNORECASE)
PENDING_RE = re.compile(r"(待定|待确认|待补充|视情况|后续确认|\bTBD\b|\bTODO\b)", re.IGNORECASE)
INLINE_CODE_RE = re.compile(r"(`+)(?!`)(.*?)(?<!`)\1")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
LIST_ITEM_RE = re.compile(r"^([-*]|\d+\.)\s+")
TABLE_SEP_RE = re.compile(r"^\|\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*$")
GLOSSARY_PLACEHOLDER_RE = re.compile(
    r"(?:^|\|\s*|\*\*)<(?:示例[^>\n]*|主题|偏好项|明确[^>\n]*|需求/复盘日期)>"
)

LEGACY_KEY_MAP = {
    "业务线": "project_name",
    "定稿目录": "specs_dir",
    "需求导出目录": "docs_req_dir",
    "历史归档目录": "archive_dir",
    "SQL 留痕日志目录": "query_log_dir",
    "隔离合入工作树": "merge_worktree_dir",
    "基线分支": "base_branches",
    "个人分支命名": "personal_prefix",
    "单测命令": "test_cmd",
    "强制 TDD 范围": "mandatory_tdd_paths",
    "增量静态门禁命令（预留插槽）": "quality_gate_cmd",
    "调用命令": "advisor_cmd",
}

DEFAULT_INBOX_CONTENT = """# 中途纠偏暂存箱（.agent/inbox.md）

> 执行中被用户打断纠偏时，由 AI 静默追加至末尾；收尾执行 `/zengbh-mode:meta` 时统一走双出口转正（优先转单测/Lint，其次进 `.agent/glossary.md`）并清空已处理条目。

<!-- 格式：- [YYYY-MM-DD] [阶段] 原误判 -> 新口径（建议出口：测试/Lint 或 glossary） -->
"""

DEFAULT_GLOSSARY_FALLBACK = """# 项目隐性共识库（.agent/glossary.md）

> 只记录代码、测试和 Lint 拦不住的隐性业务口径与团队偏好，遵循“先减后加”，控制在 8 KB 以内。

## 领域术语与表字段映射

## 隐性业务口径

## 团队不可编码偏好
"""

DEFAULT_PROFILE_FALLBACK = """# 项目工作流档案（.agent/profile.md）

## 1. 项目与目录约定
- `project_name`: <项目名称>
- `specs_dir`: `.agent/specs`
- `docs_req_dir`: `docs/requirements`
- `archive_dir`: `docs/archive`
- `query_log_dir`: `.agent/logs/queries`
- `merge_worktree_dir`: ""

## 2. 分支与门禁
- `base_branches`: `main`
- `branch_strategy`: `feature-per-task`
- `personal_prefix`: `feat/`
- `test_cmd`: ""
- `quality_gate_cmd`: ""
- `mandatory_tdd_paths`: `payment,billing,wallet,order,state,auth`
- `api_doc_handoff`: ""
- `advisor_cmd`: ""
- `worker_cmd`: ""
"""


def run_git(cwd: Path, args: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(
        ["git", "-c", "core.quotePath=false", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def resolve_git_dirs(workspace: Path) -> tuple[Path, Path, Path]:
    """返回 (当前 worktree/仓库根, 主仓根目录, 共享 .git 目录)。"""
    code, top, err = run_git(workspace, ["rev-parse", "--show-toplevel"])
    if code != 0 or not top:
        raise RuntimeError(f"无法定位 Git 仓库根目录：{err or workspace}")
    repo_root = Path(top).resolve()

    code, common, _ = run_git(repo_root, ["rev-parse", "--path-format=absolute", "--git-common-dir"])
    if code != 0 or not common:
        code, common, err2 = run_git(repo_root, ["rev-parse", "--git-common-dir"])
        if code != 0 or not common:
            raise RuntimeError(f"无法定位 Git common-dir：{err2 or repo_root}")
        common_git_dir = (repo_root / common).resolve()
    else:
        common_git_dir = Path(common).resolve()

    main_repo_root = common_git_dir.parent if common_git_dir.name == ".git" else repo_root
    return repo_root, main_repo_root, common_git_dir


def strip_inline_comment(raw: str) -> str:
    """安全剥离行尾 `# 注释`；仅当外层存在成对反引号或双引号时才剥离外层定界符，绝不误削命令内嵌引号。"""
    val = raw.strip()
    if not val:
        return ""

    # 1. 外层成对反引号：`value` [# comment]
    if val.startswith("`"):
        end = val.find("`", 1)
        if end != -1:
            tail = val[end + 1 :].strip()
            if not tail or tail.startswith("#"):
                return val[1:end].strip()

    # 2. 外层成对双引号："value" [# comment]（支持内部 \" 转义）
    if val.startswith('"'):
        i = 1
        escaped = False
        while i < len(val):
            ch = val[i]
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                tail = val[i + 1 :].strip()
                if not tail or tail.startswith("#"):
                    return val[1:i].replace('\\"', '"').strip()
                break
            i += 1

    # 3. 裸值：仅截断不在引号/反引号内的 ` # ` 或行尾 ` #` 注释，保留所有内嵌引号
    in_dq = False
    in_sq = False
    in_bt = False
    escaped = False
    for i, ch in enumerate(val):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_dq:
            escaped = True
            continue
        if ch == "`" and not in_dq and not in_sq:
            in_bt = not in_bt
        elif ch == '"' and not in_sq and not in_bt:
            in_dq = not in_dq
        elif ch == "'" and not in_dq and not in_bt:
            in_sq = not in_sq
        elif ch == "#" and not (in_dq or in_sq or in_bt):
            prev_ws = i > 0 and val[i - 1].isspace()
            next_ws_or_end = i + 1 == len(val) or val[i + 1].isspace()
            if prev_ws and next_ws_or_end:
                return val[:i].rstrip()

    return val


def update_fence_state(line: str, fence: tuple[str, int] | None) -> tuple[bool, tuple[str, int] | None]:
    """更新围栏代码块状态，返回 (当前行是否为围栏边界, 新状态)。"""
    m = FENCE_RE.match(line)
    if not m:
        return False, fence
    marker, tail = m.group(1), m.group(2).strip()
    ch, length = marker[0], len(marker)
    if fence is None:
        return True, (ch, length)
    if ch == fence[0] and length >= fence[1] and not tail:
        return True, None
    return False, fence


def parse_profile_kv(text: str) -> dict[str, str]:
    kv: dict[str, str] = {}
    fence: tuple[str, int] | None = None
    for line in text.splitlines():
        is_fence_line, fence = update_fence_state(line, fence)
        if is_fence_line or fence is not None:
            continue
        m = KV_LINE_RE.match(line)
        if m:
            kv[m.group(1)] = strip_inline_comment(m.group(2))
            continue
        m_old = LEGACY_KV_RE.match(line)
        if m_old:
            k_cn = m_old.group(1).strip()
            mapped = LEGACY_KEY_MAP.get(k_cn)
            if mapped and mapped not in kv:
                kv[mapped] = strip_inline_comment(m_old.group(2))
    return kv


def resolve_profile_dir(main_repo_root: Path, profile_kv: dict[str, str], key: str, default_rel: str) -> Path:
    """按 profile 配置解析目录（相对主仓根），空值或占位符时回退默认路径。"""
    raw = profile_kv.get(key, "").strip()
    if not raw or (raw.startswith("<") and raw.endswith(">")):
        return (main_repo_root / default_rel).resolve()
    cleaned = raw.replace("<项目根>/", "").replace("<项目根>\\", "").rstrip("/\\")
    p = Path(cleaned)
    return p.resolve() if p.is_absolute() else (main_repo_root / p).resolve()


def locate_profile(repo_root: Path, main_repo_root: Path) -> tuple[Path | None, bool, bool]:
    """定位 profile 文件，返回 (路径, 是否为旧文件名, 是否从主仓回溯)。"""
    candidates = [
        (repo_root / ".agent" / PROFILE_NEW, False, False),
        (main_repo_root / ".agent" / PROFILE_NEW, False, repo_root != main_repo_root),
        (repo_root / ".agent" / PROFILE_LEGACY, True, False),
        (main_repo_root / ".agent" / PROFILE_LEGACY, True, repo_root != main_repo_root),
    ]
    seen: set[Path] = set()
    for path, is_legacy, from_main in candidates:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if path.is_file():
            return path, is_legacy, from_main
    return None, False, False


def is_agent_excluded(common_git_dir: Path) -> bool:
    exclude_file = common_git_dir / "info" / "exclude"
    if not exclude_file.is_file():
        return False
    for raw in exclude_file.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line in (".agent", ".agent/", "/.agent", "/.agent/"):
            return True
    return False


def ensure_agent_excluded(common_git_dir: Path) -> bool:
    """幂等写入主仓 .git/info/exclude，返回本次是否新增了规则。"""
    if is_agent_excluded(common_git_dir):
        return False
    exclude_file = common_git_dir / "info" / "exclude"
    exclude_file.parent.mkdir(parents=True, exist_ok=True)
    existing = exclude_file.read_text(encoding="utf-8", errors="replace") if exclude_file.is_file() else ""
    prefix = "" if (not existing or existing.endswith("\n")) else "\n"
    block = f"{prefix}\n# zengbh-mode private local workspace (auto-isolated across worktrees)\n.agent/\n"
    exclude_file.write_text(existing + block, encoding="utf-8", newline="\n")
    return True


def read_template_or_fallback(template_name: str, fallback: str) -> str:
    tpl = KIT_ROOT / "templates" / template_name
    if tpl.is_file():
        return tpl.read_text(encoding="utf-8", errors="replace")
    return fallback


def cmd_init(args: argparse.Namespace) -> int:
    try:
        repo_root, main_repo_root, common_git_dir = resolve_git_dirs(Path(args.workspace).resolve())
    except RuntimeError as exc:
        sys.stderr.write(f"错误：{exc}\n")
        return 1

    agent_dir = main_repo_root / ".agent"
    agent_dir.mkdir(parents=True, exist_ok=True)
    (agent_dir / "specs").mkdir(parents=True, exist_ok=True)

    created: list[str] = []
    skipped: list[str] = []
    warnings: list[str] = []

    profile_path = agent_dir / PROFILE_NEW
    legacy_path = agent_dir / PROFILE_LEGACY
    if legacy_path.is_file() and not profile_path.is_file() and not args.force:
        skipped.append(str(profile_path))
        warnings.append(
            f"检测到旧档案 {legacy_path}，已保留未覆盖；建议手动重命名为 {profile_path} 并补齐新字段。"
        )
    elif not profile_path.is_file() or args.force:
        profile_path.write_text(
            read_template_or_fallback("project-profile.example.md", DEFAULT_PROFILE_FALLBACK),
            encoding="utf-8",
            newline="\n",
        )
        created.append(str(profile_path))
    else:
        skipped.append(str(profile_path))

    glossary_path = agent_dir / "glossary.md"
    if not glossary_path.is_file() or args.force:
        glossary_path.write_text(
            read_template_or_fallback("glossary.example.md", DEFAULT_GLOSSARY_FALLBACK),
            encoding="utf-8",
            newline="\n",
        )
        created.append(str(glossary_path))
    else:
        skipped.append(str(glossary_path))

    inbox_path = agent_dir / "inbox.md"
    if not inbox_path.is_file() or args.force:
        inbox_path.write_text(DEFAULT_INBOX_CONTENT, encoding="utf-8", newline="\n")
        created.append(str(inbox_path))
    else:
        skipped.append(str(inbox_path))

    exclude_added = ensure_agent_excluded(common_git_dir)
    result = {
        "repo_root": str(repo_root),
        "main_repo_root": str(main_repo_root),
        "exclude_file": str(common_git_dir / "info" / "exclude"),
        "exclude_added": exclude_added,
        "created": created,
        "skipped": skipped,
        "warnings": warnings,
    }

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("## zengbh-mode 项目私有层初始化结果")
        print(f"- 主仓根目录：`{main_repo_root}`")
        print(f"- Git 隔离 (`info/exclude`)：{'已新增 `.agent/` 规则' if exclude_added else '已存在 `.agent/` 规则'}")
        for p in created:
            print(f"- 已生成：`{p}`")
        for p in skipped:
            print(f"- 已跳过（存在）：`{p}`")
        for w in warnings:
            print(f"- ⚠️ {w}")
    return 0


def _truncate_utf8(text: str, max_bytes: int) -> str:
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text
    suffix = f"\n... (已按 {max_bytes} B 上限截断)"
    suffix_b = suffix.encode("utf-8")
    if max_bytes <= len(suffix_b):
        return raw[:max_bytes].decode("utf-8", errors="ignore")
    cut = raw[: max_bytes - len(suffix_b)].decode("utf-8", errors="ignore").rstrip()
    return cut + suffix


def extract_glossary_excerpt(glossary_path: Path, max_bytes: int = GLOSSARY_LIMIT_BYTES) -> str:
    """提取 .agent/glossary.md 中非模板占位符的精简有效条目，严格受 UTF-8 字节上限约束。"""
    if not glossary_path.is_file():
        return ""
    lines = glossary_path.read_text(encoding="utf-8", errors="replace").splitlines()
    out: list[str] = []
    pending_heading: str | None = None
    pending_table_header: list[str] = []
    table_header_emitted = False
    fence: tuple[str, int] | None = None

    i = 0
    while i < len(lines):
        raw = lines[i]
        is_fence_line, fence = update_fence_state(raw, fence)
        if is_fence_line or fence is not None:
            if pending_heading:
                out.append(pending_heading)
                pending_heading = None
            out.append(raw.rstrip())
            i += 1
            continue

        s = raw.strip()
        if not s or s.startswith(("<!--", ">")):
            if not s:
                pending_table_header = []
                table_header_emitted = False
            i += 1
            continue

        hm = HEADING_RE.match(s)
        if hm:
            if len(hm.group(1)) == 1:
                i += 1
                continue
            pending_heading = s
            pending_table_header = []
            table_header_emitted = False
            i += 1
            continue

        if s.startswith("|") and i + 1 < len(lines) and TABLE_SEP_RE.match(lines[i + 1].strip()):
            pending_table_header = [s, lines[i + 1].strip()]
            table_header_emitted = False
            i += 2
            continue

        if GLOSSARY_PLACEHOLDER_RE.search(s):
            i += 1
            continue

        if pending_heading:
            out.append(pending_heading)
            pending_heading = None
        if s.startswith("|") and pending_table_header and not table_header_emitted:
            out.extend(pending_table_header)
            table_header_emitted = True
        elif not s.startswith("|"):
            pending_table_header = []
            table_header_emitted = False
        out.append(raw.rstrip())
        i += 1

    if not out:
        return ""
    return _truncate_utf8("\n".join(out), max_bytes)


def parse_inbox_items(inbox_path: Path) -> list[str]:
    if not inbox_path.is_file():
        return []
    items: list[str] = []
    for raw in inbox_path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if s.startswith(("- ", "* ")) and not s.startswith("- [YYYY-MM-DD]"):
            items.append(s[2:].strip())
    return items


def collect_active_specs(main_repo_root: Path, profile_kv: dict[str, str]) -> tuple[Path, list[dict[str, str]]]:
    specs_dir = resolve_profile_dir(main_repo_root, profile_kv, "specs_dir", ".agent/specs")
    if not specs_dir.is_dir():
        return specs_dir, []
    active: list[dict[str, str]] = []
    for p in sorted(specs_dir.glob("*.md")):
        if p.name.endswith("-上线清单.md"):
            continue
        first_line = ""
        for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if ln.strip():
                first_line = ln.strip()
                break
        m = STATUS_LINE_RE.match(first_line)
        status = m.group(1) if m else "未知状态"
        date_s = m.group(2) if m else ""
        if status != "已上线":
            active.append({"path": p.name, "status": status, "date": date_s})
    return specs_dir, active


def cmd_context(args: argparse.Namespace) -> int:
    try:
        repo_root, main_repo_root, common_git_dir = resolve_git_dirs(Path(args.workspace).resolve())
    except RuntimeError as exc:
        sys.stderr.write(f"错误：{exc}\n")
        return 1

    warnings: list[str] = []
    profile_path, is_legacy, from_main = locate_profile(repo_root, main_repo_root)
    profile_kv: dict[str, str] = {}
    if profile_path:
        profile_kv = parse_profile_kv(profile_path.read_text(encoding="utf-8", errors="replace"))
        if is_legacy:
            warnings.append(
                f"兼容模式：当前读取旧档案 `{profile_path.name}`，请尽早重命名为 `.agent/{PROFILE_NEW}`。"
            )
    else:
        warnings.append("未找到 `.agent/profile.md`，可运行 `python <KIT>/scripts/zkit.py init` 初始化。")

    agent_dir = profile_path.parent if profile_path else (main_repo_root / ".agent")
    glossary_path = agent_dir / "glossary.md"
    inbox_path = agent_dir / "inbox.md"

    glossary_bytes = glossary_path.stat().st_size if glossary_path.is_file() else 0
    glossary_excerpt = extract_glossary_excerpt(glossary_path, GLOSSARY_LIMIT_BYTES)
    if glossary_bytes > GLOSSARY_LIMIT_BYTES:
        warnings.append(f"`.agent/glossary.md` 当前 {glossary_bytes} B > 8192 B 上限，建议跑 `/zengbh-mode:meta` 精简。")

    inbox_items = parse_inbox_items(inbox_path)
    if len(inbox_items) >= 5:
        warnings.append(f"`.agent/inbox.md` 积压 {len(inbox_items)} 条未转正纠偏，建议跑 `/zengbh-mode:meta` 消化。")

    excluded = is_agent_excluded(common_git_dir)
    if not excluded:
        warnings.append("`.git/info/exclude` 尚未屏蔽 `.agent/`，存在误提交污染团队仓库风险，建议运行 `zkit.py init`。")

    profile_base = repo_root if (profile_path and not from_main) else main_repo_root
    specs_dir, active_specs = collect_active_specs(profile_base, profile_kv)

    data = {
        "repo_root": str(repo_root),
        "main_repo_root": str(main_repo_root),
        "is_worktree": repo_root != main_repo_root,
        "agent_excluded": excluded,
        "specs_dir": str(specs_dir),
        "profile": {
            "path": str(profile_path) if profile_path else None,
            "is_legacy": is_legacy,
            "resolved_from_main": from_main,
            "kv": profile_kv,
        },
        "glossary": {
            "path": str(glossary_path) if glossary_path.is_file() else None,
            "bytes": glossary_bytes,
            "has_entries": bool(glossary_excerpt),
            "content": glossary_excerpt,
        },
        "inbox": {
            "path": str(inbox_path) if inbox_path.is_file() else None,
            "pending_count": len(inbox_items),
            "items": inbox_items,
        },
        "active_specs": active_specs,
        "warnings": warnings,
    }

    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print("## 项目上下文快照（Check Before Ask）")
        wt_note = f"（worktree，主仓 `{main_repo_root}`）" if repo_root != main_repo_root else ""
        print(f"- 仓库：`{repo_root}`{wt_note}")
        print(f"- Profile：`{profile_path or '未初始化'}`｜隔离：{'已屏蔽 .agent/' if excluded else '⚠️ 未屏蔽'}")
        if profile_kv:
            keys_preview = [
                "base_branches", "branch_strategy", "personal_prefix", "test_cmd",
                "quality_gate_cmd", "mandatory_tdd_paths", "api_doc_handoff", "advisor_cmd", "worker_cmd",
            ]
            shown = [f"{k}=`{profile_kv[k]}`" for k in keys_preview if profile_kv.get(k)]
            if shown:
                print("- 关键配置：" + "；".join(shown))
        if glossary_path.is_file():
            gl_note = "已内联有效条目" if glossary_excerpt else "仅模板占位"
            print(f"- 共识库 (`glossary.md`)：存在 ({glossary_bytes} B，{gl_note})")
        else:
            print("- 共识库 (`glossary.md`)：无")
        print(f"- 待转正纠偏 (`inbox.md`)：{len(inbox_items)} 条")
        for item in inbox_items[:10]:
            print(f"  - {item}")
        if active_specs:
            print("- 活期定稿：" + "、".join(f"`{s['path']}`({s['status']})" for s in active_specs))
        for w in warnings:
            print(f"- ⚠️ {w}")
        if glossary_excerpt:
            print("\n### 共识库有效条目 (.agent/glossary.md)")
            print(glossary_excerpt)
    return 0


def strip_inline_code(line: str) -> str:
    """剥离行内反引号代码片段，避免枚举/常量如 `TODO` 或 `TBD` 触发未决词误报。"""
    return INLINE_CODE_RE.sub("", line)


def parse_sections(lines: list[str]) -> list[dict[str, Any]]:
    """按二级标题（##）切分 Markdown 区块，保留原始行号，复用围栏状态机跳过嵌套代码块。"""
    sections: list[dict[str, Any]] = [{"title": "__HEADER__", "start_line": 1, "lines": []}]
    fence: tuple[str, int] | None = None
    for idx, raw in enumerate(lines, start=1):
        is_fence_line, fence = update_fence_state(raw, fence)
        if is_fence_line or fence is not None:
            continue
        stripped = raw.strip()
        m = HEADING_RE.match(stripped)
        if m and len(m.group(1)) == 2:
            sections.append({"title": m.group(2).strip(), "start_line": idx, "lines": []})
            continue
        sections[-1]["lines"].append((idx, raw))
    return sections


def is_non_blocking_section(title: str) -> bool:
    t = title.lower()
    return any(k in t for k in ("非阻塞待确认", "非阻塞待定", "non-blocking", "deltas", "变更记录", "提测记录"))


def validate_spec(lines: list[str]) -> dict[str, Any]:
    errors: list[str] = []
    infos: list[str] = []

    first_non_empty = next(((i, ln.strip()) for i, ln in enumerate(lines, 1) if ln.strip()), None)
    if not first_non_empty or not STATUS_LINE_RE.match(first_non_empty[1]):
        errors.append("第 1 行状态行缺失或格式不合法，应为：`状态：<方案已定稿|开发中|待提测|已提测|待上线|已上线> YYYY-MM-DD`")

    sections = parse_sections(lines)
    titles = [s["title"] for s in sections[1:]]

    required_groups = [
        ("目标", ("目标",)),
        ("业务规则与边界", ("业务规则", "边界")),
        ("改动清单", ("改动清单",)),
        ("测试清单", ("测试清单",)),
        ("发版顺序", ("发版顺序", "发布顺序")),
    ]
    for label, keywords in required_groups:
        if not any(any(k in t for k in keywords) for t in titles):
            errors.append(f"缺少必填二级区块：`## {label}`")

    non_blocking_count = 0
    for sec in sections:
        title = sec["title"]
        is_allowed_pending = is_non_blocking_section(title)

        if "改动清单" in title:
            list_candidates: list[tuple[int, int, str]] = []
            for ln_no, raw in sec["lines"]:
                s = raw.strip()
                if not s or s.startswith(("（", "(", ">", "<!--")):
                    continue
                if LIST_ITEM_RE.match(s):
                    expanded = raw.expandtabs(4)
                    indent = len(expanded) - len(expanded.lstrip(" "))
                    list_candidates.append((ln_no, indent, s))
            top_indent = min((ind for _, ind, _ in list_candidates), default=0)
            list_items = 0
            for ln_no, indent, s in list_candidates:
                if indent > top_indent:
                    continue
                list_items += 1
                if not RISK_TAG_RE.search(s):
                    errors.append(f"L{ln_no} 改动清单项缺少 `[高]`/`[中]`/`[低]` 风险标签：{s[:60]}")
            if list_items == 0 and not any(ln.strip() in ("无", "- 无") for _, ln in sec["lines"]):
                errors.append("`改动清单` 区块未检测到具体改动条目（无变更请明写“无”）")

        for ln_no, raw in sec["lines"]:
            s = raw.strip()
            if not s or s.startswith(("<!--", ">")):
                continue
            if is_allowed_pending:
                if "非阻塞" in title and re.match(r"^([-*]|\d+\.)\s+", s):
                    non_blocking_count += 1
                continue
            m = PENDING_RE.search(strip_inline_code(s))
            if m:
                errors.append(
                    f"L{ln_no} 核心区块「{title}」包含禁止的未决词 `{m.group(1)}`：{s[:60]}（若属非阻塞外部待问项，请移至 `## 非阻塞待确认` 区块）"
                )

    if non_blocking_count:
        infos.append(f"`## 非阻塞待确认` 区块含 {non_blocking_count} 条外部待确认项（已放行，交付前向用户汇总）。")

    return {"doc_type": "spec", "ok": not errors, "errors": errors, "infos": infos}


def validate_checklist(lines: list[str]) -> dict[str, Any]:
    errors: list[str] = []
    sections = parse_sections(lines)
    titles = [s["title"] for s in sections[1:]]

    for req in ("发版范围", "上线步骤", "上线后核对", "回滚方案"):
        if not any(req in t for t in titles):
            errors.append(f"上线清单缺少必填二级区块：`## {req}`")

    for sec in sections:
        title = sec["title"]
        for ln_no, raw in sec["lines"]:
            s = raw.strip()
            if not s or s.startswith(("<!--", ">")):
                continue
            m = PENDING_RE.search(strip_inline_code(s))
            if m:
                errors.append(f"L{ln_no} 上线清单区块「{title}」禁止保留未决词 `{m.group(1)}`：{s[:60]}")

    return {"doc_type": "checklist", "ok": not errors, "errors": errors, "infos": []}


def cmd_validate(args: argparse.Namespace) -> int:
    target = Path(args.file).resolve()
    if not target.is_file():
        sys.stderr.write(f"错误：文件不存在：{target}\n")
        return 2

    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    doc_type = args.type
    if doc_type == "auto":
        name_low = target.name.lower()
        head_text = "\n".join(lines[:10])
        if "上线清单" in target.name or "checklist" in name_low or "上线清单" in head_text:
            doc_type = "checklist"
        else:
            doc_type = "spec"

    res = validate_checklist(lines) if doc_type == "checklist" else validate_spec(lines)
    res["file"] = str(target)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        status_s = "✅ 校验通过" if res["ok"] else f"❌ 校验失败（{len(res['errors'])} 项）"
        print(f"## 文档门禁校验 ({res['doc_type']})：{status_s}")
        print(f"- 文件：`{target}`")
        for err in res["errors"]:
            print(f"- ❌ {err}")
        for info in res["infos"]:
            print(f"- ℹ️ {info}")
    return 0 if res["ok"] else 1


def collect_branch_patches(repo: Path, base: str, branch: str) -> list[dict[str, Any]]:
    """采集 base..branch 的非合并提交及其 git patch-id --stable（二进制管道防编码异常）。"""
    rng = f"{base}..{branch}"
    code, out, err = run_git(
        repo,
        ["log", "--no-merges", "--reverse", "--date=short", "--format=%H%x09%an%x09%ad%x09%s", rng],
    )
    if code != 0:
        raise RuntimeError(f"读取提交范围 `{rng}` 失败：{err}")

    commits: list[dict[str, Any]] = []
    for line in out.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t", 3)
        if len(parts) < 4:
            continue
        sha, author, cdate, subject = parts
        commits.append({
            "sha": sha, "short_sha": sha[:8], "author": author,
            "date": cdate, "subject": subject, "patch_id": "", "empty": True,
        })
    if not commits:
        return commits

    log_proc = subprocess.run(
        ["git", "-c", "core.quotePath=false", "log", "-p", "--no-merges", "--reverse", "--binary", rng],
        cwd=str(repo),
        capture_output=True,
    )
    if log_proc.returncode != 0:
        raise RuntimeError(f"生成 `{rng}` 补丁失败：{log_proc.stderr.decode('utf-8', 'replace').strip()}")

    pid_proc = subprocess.run(
        ["git", "patch-id", "--stable"],
        cwd=str(repo),
        input=log_proc.stdout,
        capture_output=True,
    )
    if pid_proc.returncode != 0:
        raise RuntimeError(f"计算 `{rng}` patch-id 失败：{pid_proc.stderr.decode('utf-8', 'replace').strip()}")

    pid_by_sha: dict[str, str] = {}
    for raw in pid_proc.stdout.decode("ascii", "replace").splitlines():
        cols = raw.split()
        if len(cols) >= 2:
            pid_by_sha[cols[1]] = cols[0]

    for c in commits:
        pid = pid_by_sha.get(c["sha"], "")
        if pid:
            c["patch_id"] = pid
            c["empty"] = False
    return commits


def _verify_ref(repo: Path, ref: str) -> None:
    code, _, err = run_git(repo, ["rev-parse", "--verify", f"{ref}^{{commit}}"])
    if code != 0:
        raise RuntimeError(f"引用不存在或非提交对象：`{ref}`（{err}）")


def cmd_parity(args: argparse.Namespace) -> int:
    """基于 git patch-id --stable 核对 cherry-pick 跨分支补丁一致性，并分拣目标分支提交。"""
    try:
        repo_root, _, _ = resolve_git_dirs(Path(args.workspace).resolve())
        _verify_ref(repo_root, args.base)
        _verify_ref(repo_root, args.source)
        _verify_ref(repo_root, args.target)
        if args.test:
            _verify_ref(repo_root, args.test)
        src_commits = collect_branch_patches(repo_root, args.base, args.source)
        tgt_commits = collect_branch_patches(repo_root, args.base, args.target)
        tst_commits = collect_branch_patches(repo_root, args.base, args.test) if args.test else None
    except RuntimeError as exc:
        sys.stderr.write(f"错误：{exc}\n")
        return 2

    warnings: list[str] = []
    if not src_commits:
        warnings.append(f"`{args.base}..{args.source}` 无非合并提交。")
    empty_src = [c for c in src_commits if c["empty"]]
    if empty_src:
        warnings.append(
            "源分支含空提交（无 patch-id，已跳过等价比对）："
            + "、".join(f"`{c['short_sha']}`" for c in empty_src)
        )

    tgt_pool: dict[str, list[dict[str, Any]]] = {}
    for c in tgt_commits:
        if c["patch_id"]:
            tgt_pool.setdefault(c["patch_id"], []).append(c)

    tst_pool: dict[str, list[dict[str, Any]]] = {}
    if tst_commits is not None:
        for c in tst_commits:
            if c["patch_id"]:
                tst_pool.setdefault(c["patch_id"], []).append(c)

    matched_tgt_shas: set[str] = set()
    missing_in_target: list[dict[str, Any]] = []
    missing_in_test: list[dict[str, Any]] = []
    checked_rows: list[dict[str, Any]] = []

    for c in src_commits:
        if c["empty"]:
            continue
        pid = c["patch_id"]
        tgt_hits = tgt_pool.get(pid, [])
        tgt_match = next((x for x in tgt_hits if x["sha"] not in matched_tgt_shas), tgt_hits[0] if tgt_hits else None)
        if tgt_match:
            matched_tgt_shas.add(tgt_match["sha"])
        else:
            missing_in_target.append(c)

        tst_match = None
        if tst_commits is not None:
            tst_hits = tst_pool.get(pid, [])
            tst_match = tst_hits[0] if tst_hits else None
            if not tst_match:
                missing_in_test.append(c)

        checked_rows.append({
            "source_sha": c["short_sha"],
            "author": c["author"],
            "date": c["date"],
            "subject": c["subject"],
            "patch_id": pid[:12],
            "target_sha": tgt_match["short_sha"] if tgt_match else None,
            "test_sha": tst_match["short_sha"] if tst_match else None,
        })

    target_mine = [c for c in tgt_commits if c["sha"] in matched_tgt_shas]
    target_others = [c for c in tgt_commits if c["sha"] not in matched_tgt_shas]
    ok = (not missing_in_target) and (not missing_in_test)

    report = {
        "repo": str(repo_root),
        "base": args.base,
        "source": args.source,
        "target": args.target,
        "test": args.test,
        "ok": ok,
        "source_count": len(checked_rows),
        "checked": checked_rows,
        "missing_in_target": [
            {"sha": c["short_sha"], "author": c["author"], "date": c["date"], "subject": c["subject"]}
            for c in missing_in_target
        ],
        "missing_in_test": [
            {"sha": c["short_sha"], "author": c["author"], "date": c["date"], "subject": c["subject"]}
            for c in missing_in_test
        ],
        "target_mine": [
            {"sha": c["short_sha"], "author": c["author"], "date": c["date"], "subject": c["subject"]}
            for c in target_mine
        ],
        "target_others": [
            {"sha": c["short_sha"], "author": c["author"], "date": c["date"], "subject": c["subject"]}
            for c in target_others
        ],
        "warnings": warnings,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        status = "✅ 补丁全部一致" if ok else "❌ 存在缺失或冲突改写的补丁"
        print(f"## 跨分支补丁一致性与提交分拣：{status}")
        tst_s = f"｜测试：`{args.test}`" if args.test else ""
        print(f"- 基线：`{args.base}`｜源：`{args.source}`｜目标：`{args.target}`{tst_s}")
        for w in warnings:
            print(f"- ⚠️ {w}")
        print(f"- 源分支非空提交：{len(checked_rows)}｜目标缺失/变更：{len(missing_in_target)}"
              + (f"｜测试缺失/变更：{len(missing_in_test)}" if args.test else ""))
        if missing_in_target:
            print(f"### 目标分支 `{args.target}` 缺失或 patch-id 变更（请核对是否漏 cherry-pick 或解冲突改写）")
            for c in missing_in_target:
                print(f"- ❌ `{c['short_sha']}` {c['subject']} ({c['author']}, {c['date']})")
        if missing_in_test:
            print(f"### 测试分支 `{args.test}` 缺失或 patch-id 变更（疑似未经测试分支验收）")
            for c in missing_in_test:
                print(f"- ❌ `{c['short_sha']}` {c['subject']} ({c['author']}, {c['date']})")
        print(f"### 目标分支提交分拣：本需求 ({len(target_mine)})")
        for c in target_mine:
            print(f"- `{c['short_sha']}` {c['subject']} ({c['author']}, {c['date']})")
        if not target_mine:
            print("- 无")
        print(f"### 目标分支提交分拣：他人 / 其他提交 ({len(target_others)})")
        for c in target_others:
            print(f"- `{c['short_sha']}` {c['subject']} ({c['author']}, {c['date']})")
        if not target_others:
            print("- 无")

    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="zengbh-mode 统一工具入口（init / context / validate / parity）")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="初始化目标仓 .agent/ 私有层并幂等写入 .git/info/exclude")
    p_init.add_argument("--workspace", default=".", help="目标仓库路径")
    p_init.add_argument("--force", action="store_true", help="强制覆盖已有 .agent/ 模板文件")
    p_init.add_argument("--json", action="store_true", help="输出 JSON 格式")
    p_init.set_defaults(func=cmd_init)

    p_ctx = sub.add_parser("context", help="自动回溯 worktree 主仓并汇总 profile/glossary/inbox 上下文")
    p_ctx.add_argument("--workspace", default=".", help="目标仓库路径")
    p_ctx.add_argument("--json", action="store_true", help="输出 JSON 格式")
    p_ctx.set_defaults(func=cmd_context)

    p_val = sub.add_parser("validate", help="分区校验定稿或上线清单的结构、风险标签与禁用未决词")
    p_val.add_argument("file", help="待校验的 Markdown 文件路径")
    p_val.add_argument("--type", choices=("auto", "spec", "checklist"), default="auto", help="文档类型")
    p_val.add_argument("--json", action="store_true", help="输出 JSON 格式")
    p_val.set_defaults(func=cmd_validate)

    p_par = sub.add_parser("parity", help="用 git patch-id 核对 cherry-pick 补丁一致性并分拣目标分支提交")
    p_par.add_argument("--workspace", default=".", help="目标仓库路径")
    p_par.add_argument("--base", required=True, help="生产基线分支/提交（如 origin/main）")
    p_par.add_argument("--source", required=True, help="源分支（如个人分支）")
    p_par.add_argument("--target", required=True, help="目标分支（如需求发布分支）")
    p_par.add_argument("--test", default=None, help="可选：测试分支（同时核对源补丁是否已在测试分支验收）")
    p_par.add_argument("--json", action="store_true", help="输出 JSON 格式")
    p_par.set_defaults(func=cmd_parity)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
