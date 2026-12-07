#!/usr/bin/env python3
"""zengbh-mode v3 唯一确定性门禁脚本（spec / diff / parity / context），零依赖 Python 3.10+。"""

from __future__ import annotations

import argparse
import bisect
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

SPEC_WARN_BYTES = 15 * 1024
GLOSSARY_MAX_BYTES = 8 * 1024
CONTEXT_SUMMARY_MIN_BYTES = 8 * 1024
CONTEXT_WARN_BYTES = 12 * 1024
CONTEXT_SUMMARY_HEAD_LINES = 40
CONTEXT_SUMMARY_RE = re.compile(r"^#{2,3}\s+.*(?:速览|Current\s+picture|导航|目录|TL;DR)", re.IGNORECASE)
CONFLICT_RE = re.compile(r"\bCONFLICT\s*[:：]")
BRACE_MD_RE = re.compile(r"\{([^{}\n]+)\}\.md\b", re.IGNORECASE)
LOCAL_CONTEXT_DIR_RE = re.compile(r"(?<![A-Za-z0-9_:\\/.-])(?:\.[\\/])?\.agent[\\/]context[\\/]")
EXPLICIT_CONTEXT_REF_RE = re.compile(
    r"(?<![A-Za-z0-9_:\\/.-])(?:\.[\\/])?\.agent[\\/]context[\\/]([A-Za-z0-9_./\\-]*(?:\{[^{}\n]+\}|[A-Za-z0-9_.-]+)\.md)\b"
)
MD_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_.-])([A-Za-z0-9_.-]+\.md)\b")
NON_CONTEXT_ROOT_MDS = frozenset({"agents.md", "claude.md", "gemini.md", "readme.md", "glossary.md"})

STATUS_MAP = {
    "方案": "方案",
    "开发": "开发",
    "提测": "提测",
    "上线": "上线",
    "方案已定稿": "方案",
    "开发中": "开发",
    "待提测": "开发",
    "已提测": "提测",
    "待上线": "提测",
    "已上线": "上线",
}
STATUS_LINE_RE = re.compile(
    r"^状态\s*[:：]\s*(方案|开发|提测|上线|方案已定稿|开发中|待提测|已提测|待上线|已上线)\s+(\d{4}-\d{2}-\d{2})\s*$"
)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
RISK_TAG_RE = re.compile(r"[\[【]\s*(高|中|低|HIGH|MEDIUM|MED|LOW)\s*[\]】]", re.IGNORECASE)
PENDING_RE = re.compile(r"(待定|待确认|待补充|视情况|后续确认|\bTBD\b|\bTODO\b)", re.IGNORECASE)
INLINE_CODE_RE = re.compile(r"(`+)(?!`)(.*?)(?<!`)\1")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
LIST_ITEM_RE = re.compile(r"^([-*]|\d+\.)\s+")
TEST_ID_RE = re.compile(r"\b(T\d{2,})\b")
PASS_RE = re.compile(r"(通过|\bPASS\b)", re.IGNORECASE)
FAIL_NEG_RE = re.compile(r"(未通过|不通过|失败|\bFAIL\b)", re.IGNORECASE)
SCOPE_ALLOW_RE = re.compile(r"(?:^\s*(?:[-*]\s+)?|\|\s*)(?:范围变更|允许越界)\s*[:：]\s*([^|\n]+)")
RETEST_RE = re.compile(r"(?:^\s*(?:[-*]\s+)?|\|\s*)重测\s*[:：]\s*([^|\n]+)")
WAIVE_RETEST_RE = re.compile(r"(?:^\s*(?:[-*]\s+)?|\|\s*)豁免重测\s*[:：]\s*([^|\n]+)")
CHANGE_LINE_RE = re.compile(r"^\s*(?:[-*]\s+)?变更(?:\s+\d{4}-\d{2}-\d{2})?\s*[:：]")
EVIDENCE_ANCHOR_RE = re.compile(
    r"\b(?:cmd|traceId|trace_id|http|sql|commit|log|exit|rows|resp)\s*=\s*\S+",
    re.IGNORECASE,
)
COMMIT_ANCHOR_RE = re.compile(r"\bcommit\s*=\s*([0-9a-fA-F]{6,40})\b", re.IGNORECASE)
EVIDENCE_EXAMPLE = "- T01 PASS | commit=<short_sha> | cmd=`<命令>`（或 traceId=... / http=200 / sql=... / log=...）"
QUICK_MAX_SRC_FILES = 3

DOC_OR_DATA_EXTS = {
    ".md", ".mdx", ".txt", ".csv", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".ico",
    ".lock", ".strings", ".stringsdict", ".html",
}
TEST_PATH_HINTS = ("/test/", "/tests/", "/__tests__/", "/spec/")

BACKTICK_RE = re.compile(r"`([^`\n]+)`")
FILE_TOKEN_RE = re.compile(
    r"([A-Za-z0-9_./\\-]+\.(?:java|kt|scala|ts|tsx|js|jsx|py|go|rs|rb|php|cs|swift|xml|sql|yml|yaml|properties|vue|json|toml))"
)
SYMBOL_TOKEN_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9]{3,}(?:Controller|Service|ServiceImpl|Manager|Mapper|Dao|Repository|Handler|Listener|Job|Task|Client|Facade|Interceptor|Filter|Aspect|Config|Converter|Helper|Util|Utils|DTO|VO|BO|DO|PO|Entity|Enum|Worker|Store|Router|Middleware))\b"
)
HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

# 增量新增行 6 类确定性高危静态扫描规则
DEBUG_TAG_RE = re.compile(r"\[DEBUG-[A-Za-z0-9_-]+\]")
MYBATIS_UNSAFE_RE = re.compile(r"\$\{[^}\s]+\}")
HARDCODED_SECRET_RE = re.compile(
    r"\b(?:password|passwd|api_key|apikey|secret_key|access_token|private_key)\s*[:=]\s*['\"]([^'\"\s]{8,})['\"]",
    re.IGNORECASE,
)
SECRET_SAFE_HINTS = ("<redacted>", "example", "placeholder", "dummy", "changeme", "your_", "***", "test", "mock", "xxxx")
TOKEN_SAFE_HINTS = ("<redacted>", "example", "placeholder", "dummy", "changeme", "your_", "***", "mock", "fake", "sample", "xxxx")
HIGH_CONF_SECRET_RE = re.compile(
    r"(?:"
    r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----"
    r"|\bghp_[A-Za-z0-9]{36}\b"
    r"|\bgithub_pat_[A-Za-z0-9_]{22,}\b"
    r"|\bglpat-[A-Za-z0-9_-]{20,}\b"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\bxox[baprs]-[A-Za-z0-9-]{10,}\b"
    r"|\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{20,}\b"
    r")"
)
SUPPRESS_ANNOTATION_RE = re.compile(r"@SuppressWarnings\s*\(([^)]*)\)")
EMPTY_CATCH_RE = re.compile(r"(?<!\.)\bcatch\s*(?:\([^)]*\))?\s*\{\s*\}")
EXCEPT_SINGLE_PASS_RE = re.compile(r"^[ \t]*except\b[^:\n]*:[ \t]*pass\b[ \t]*(?:#[^\n]*)?$")
EXCEPT_HEADER_RE = re.compile(r"^(?P<ind>[ \t]*)except\b[^:\n]*:[ \t]*(?:#[^\n]*)?$")
PASS_ONLY_RE = re.compile(r"^(?P<ind>[ \t]*)pass\b[ \t]*(?:#[^\n]*)?$")
MONEY_WORDS = frozenset({"amount", "price", "money", "balance", "fee", "cost", "salary", "yuan", "cent", "cents"})
IDENT_WORD_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z]|\d|$)|[A-Z]?[a-z]+|\d+")
FLOAT_DECL_RES = (
    re.compile(r"\b(?:float|double|Float|Double|float32|float64)\s+([A-Za-z_][A-Za-z0-9_]*)\b"),
    re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(?:float|double|Float|Double|float32|float64|f32|f64)\b"),
    re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s+\*?(?:float32|float64)\b"),
)

# 精准高危代码信号（仅扫非测试源码的去注释新增行）
HIGH_RISK_SIGNALS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("事务", re.compile(r"(?:@Transactional\b|\bTransactionTemplate\b)")),
    ("并发锁", re.compile(r"(?:\bsetIfAbsent\b|\btryLock\b|\bRLock\b|\bFOR\s+UPDATE\b)", re.IGNORECASE)),
    ("资金", re.compile(r"(?:\bBigDecimal\b|\bdeduct\w*\b|\brefund\w*\b)", re.IGNORECASE)),
    ("鉴权", re.compile(r"(?:\bSecurityConfig\b|\bpermitAll\b|\bJwt\w*\b)")),
    ("DDL/写库", re.compile(r"(?:\bALTER\s+TABLE\b|\bCREATE\s+TABLE\b|\bDROP\s+TABLE\b|@Update\b|<update\b|<delete\b)", re.IGNORECASE)),
)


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


def resolve_git_dirs(workspace: Path) -> tuple[Path, Path]:
    """返回 (当前 worktree/仓库根, 主仓根目录)。"""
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
    return repo_root, main_repo_root


def load_config(repo_root: Path, main_repo_root: Path) -> tuple[dict[str, str], Path | None, bool]:
    """先查 <workspace>/.agent/config.json，缺失回落主仓根；回落主仓时不继承 base。"""
    local_cfg = repo_root / ".agent" / "config.json"
    main_cfg = main_repo_root / ".agent" / "config.json"

    chosen: Path | None = None
    from_main = False
    if local_cfg.is_file():
        chosen = local_cfg
    elif repo_root != main_repo_root and main_cfg.is_file():
        chosen = main_cfg
        from_main = True

    if not chosen:
        return {}, None, False

    try:
        raw = json.loads(chosen.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"读取配置失败 `{chosen}`：{exc}") from exc
    if not isinstance(raw, dict):
        raise RuntimeError(f"配置文件须为 JSON 对象：`{chosen}`")

    cfg: dict[str, str] = {}
    for key in ("base", "test_cmd", "quality_gate_cmd"):
        val = raw.get(key)
        if isinstance(val, str) and val.strip():
            cfg[key] = val.strip()
    if from_main:
        cfg.pop("base", None)
    return cfg, chosen, from_main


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


def strip_inline_code(line: str) -> str:
    """剥离行内反引号代码片段，避免 `TODO` / `TBD` 触发未决词误报。"""
    return INLINE_CODE_RE.sub("", line)


def parse_sections(lines: list[str]) -> list[dict[str, Any]]:
    """按二级标题（##）切分 Markdown 区块，保留原始行号并跳过围栏代码块。"""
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


def spec_log_path(spec_path: Path) -> Path:
    return spec_path.with_suffix(".log.md")


def _evaluate_log_evidence(log_lines: list[str], test_ids: list[str]) -> dict[str, Any]:
    """按行序状态机解析 .log.md 中各 Txx 的末次状态、证据锚点、commit 与审查结论。"""
    state: dict[str, dict[str, Any]] = {
        tid: {"status": "MISSING", "line": None, "has_anchor": False, "commit": None, "waived": False}
        for tid in test_ids
    }
    has_review = False
    fence: tuple[str, int] | None = None

    for ln_no, raw in enumerate(log_lines, start=1):
        is_fl, fence = update_fence_state(raw, fence)
        if is_fl or fence is not None:
            continue
        if "审查结论" in raw:
            has_review = True

        for rm in RETEST_RE.finditer(raw):
            body = rm.group(1)
            if re.search(r"(\bALL\b|全部)", body, re.IGNORECASE):
                targets = test_ids
            else:
                targets = [t for t in TEST_ID_RE.findall(body) if t in state]
            for t in targets:
                state[t] = {"status": "STALE", "line": ln_no, "has_anchor": False, "commit": None, "waived": False}

        has_waive = False
        for wm in WAIVE_RETEST_RE.finditer(raw):
            has_waive = True
            for t in TEST_ID_RE.findall(wm.group(1)):
                if t in state:
                    state[t]["waived"] = True

        if CHANGE_LINE_RE.match(raw):
            continue

        cleaned = strip_inline_code(raw)
        is_fail = bool(FAIL_NEG_RE.search(cleaned))
        is_pass = bool(PASS_RE.search(cleaned)) and not is_fail
        if has_waive and not (is_fail or is_pass):
            continue
        if not (is_fail or is_pass):
            continue

        matched_tids = [t for t in TEST_ID_RE.findall(raw) if t in state]
        if not matched_tids:
            continue

        if is_fail:
            for t in matched_tids:
                state[t] = {"status": "FAIL", "line": ln_no, "has_anchor": False, "commit": None, "waived": False}
        else:
            has_anchor = bool(EVIDENCE_ANCHOR_RE.search(raw))
            cm = COMMIT_ANCHOR_RE.search(raw)
            commit_val = cm.group(1) if cm else None
            for t in matched_tids:
                state[t] = {
                    "status": "PASS",
                    "line": ln_no,
                    "has_anchor": has_anchor,
                    "commit": commit_val,
                    "waived": False,
                }

    return {"tests": state, "has_review": has_review}


def _changed_source_files_since(repo: Path, commit_sha: str) -> tuple[bool, list[str], str | None]:
    """返回 (commit_valid, 变更的非文档非测试源码文件列表, error_msg)。"""
    code, resolved, _ = run_git(repo, ["rev-parse", "--verify", f"{commit_sha}^{{commit}}"])
    if code != 0 or not resolved:
        return False, [], f"无效 commit `{commit_sha}`"

    changed: set[str] = set()
    c_head, head_sha, _ = run_git(repo, ["rev-parse", "--verify", "HEAD"])
    if c_head == 0 and head_sha and head_sha != resolved:
        c_diff, out_diff, _ = run_git(repo, ["diff", "--name-only", resolved, "HEAD"])
        if c_diff == 0 and out_diff:
            changed.update(ln.strip().replace("\\", "/") for ln in out_diff.splitlines() if ln.strip())

    c_wt, out_wt, _ = run_git(repo, ["diff", "--name-only", "HEAD"])
    if c_wt == 0 and out_wt:
        changed.update(ln.strip().replace("\\", "/") for ln in out_wt.splitlines() if ln.strip())

    c_un, out_un, _ = run_git(repo, ["ls-files", "--others", "--exclude-standard"])
    if c_un == 0 and out_un:
        changed.update(ln.strip().replace("\\", "/") for ln in out_un.splitlines() if ln.strip())

    src_changed = sorted(
        p for p in changed if p and not p.startswith(".agent/") and not is_doc_or_data(p) and not is_test_file(p)
    )
    return True, src_changed, None


def validate_spec(
    lines: list[str],
    spec_path: Path | None = None,
    file_bytes: int | None = None,
    workspace: Path | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    infos: list[str] = []

    raw_status: str | None = None
    norm_status: str | None = None
    first_non_empty = next(((i, ln.strip()) for i, ln in enumerate(lines, 1) if ln.strip()), None)
    if not first_non_empty:
        errors.append("第 1 行状态行缺失，应为：`状态：<方案|开发|提测|上线> YYYY-MM-DD`")
    else:
        sm = STATUS_LINE_RE.match(first_non_empty[1])
        if not sm:
            errors.append("第 1 行状态行格式不合法，应为：`状态：<方案|开发|提测|上线> YYYY-MM-DD`")
        else:
            raw_status = sm.group(1)
            norm_status = STATUS_MAP[raw_status]
            if raw_status != norm_status:
                infos.append(f"兼容旧状态值 `{raw_status}` → 映射为 `{norm_status}`。")

    if file_bytes is not None and file_bytes > SPEC_WARN_BYTES:
        warnings.append(f"定稿体积 {file_bytes} B > 15 KB 上限，建议将过程流水拆至 `.log.md`。")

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

    has_high_risk = False
    test_ids: list[str] = []
    seen_tids: set[str] = set()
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
                rm = RISK_TAG_RE.search(s)
                if not rm:
                    errors.append(f"L{ln_no} 改动清单项缺少 `[高]`/`[中]`/`[低]` 风险标签：{s[:60]}")
                elif rm.group(1).lower() in ("高", "high"):
                    has_high_risk = True
            if list_items == 0 and not any(ln.strip() in ("无", "- 无") for _, ln in sec["lines"]):
                errors.append("`改动清单` 区块未检测到具体改动条目（无变更请明写“无”）")

        if "测试清单" in title:
            for _, raw in sec["lines"]:
                for tid in TEST_ID_RE.findall(raw):
                    if tid not in seen_tids:
                        seen_tids.add(tid)
                        test_ids.append(tid)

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
                    f"L{ln_no} 核心区块「{title}」包含禁止的未决词 `{m.group(1)}`：{s[:60]}（非阻塞外部待问项请移至 `## 非阻塞待确认`）"
                )

    if non_blocking_count:
        infos.append(f"`## 非阻塞待确认` 含 {non_blocking_count} 条外部待确认项（已放行）。")

    # 证据门禁：状态为 提测 / 上线 时按行序状态机强校验 .log.md
    evidence: dict[str, Any] | None = None
    if norm_status in ("提测", "上线"):
        if not test_ids:
            errors.append(
                f"状态为 `{norm_status}` 时，`## 测试清单` 至少须包含 1 条 `Txx` 编号测例；示例：`- T01 [单测] <Seam>：<输入 -> 预期>`。"
            )
        log_path = spec_log_path(spec_path) if spec_path else None
        if log_path is None or not log_path.is_file():
            errors.append(
                f"状态为 `{norm_status}` 缺少过程日志文件：`{log_path.name if log_path else '<定稿>.log.md'}`（记录格式示例：`{EVIDENCE_EXAMPLE}`）。"
            )
        else:
            log_lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
            ev = _evaluate_log_evidence(log_lines, test_ids)
            evidence = ev["tests"]

            missing_tids = [t for t in test_ids if evidence[t]["status"] == "MISSING"]
            failed_tids = [f"{t}(L{evidence[t]['line']})" for t in test_ids if evidence[t]["status"] == "FAIL"]
            stale_tids = [f"{t}(L{evidence[t]['line']})" for t in test_ids if evidence[t]["status"] == "STALE"]
            no_anchor_tids = [
                f"{t}(L{evidence[t]['line']})"
                for t in test_ids
                if evidence[t]["status"] == "PASS" and not evidence[t]["has_anchor"]
            ]

            if missing_tids:
                errors.append(
                    f"`{log_path.name}` 缺少通过记录：{', '.join(missing_tids)}（示例：`{EVIDENCE_EXAMPLE}`）。"
                )
            if failed_tids:
                errors.append(
                    f"`{log_path.name}` 以下测例末次记录为失败，须修复重测并追加新的 PASS 行：{', '.join(failed_tids)}。"
                )
            if stale_tids:
                errors.append(
                    f"`{log_path.name}` 以下测例已被 `重测:` 指令作废，须重测并追加新的 PASS 行：{', '.join(stale_tids)}。"
                )
            if no_anchor_tids:
                errors.append(
                    f"`{log_path.name}` 以下测例 PASS 行缺少证据锚点：{', '.join(no_anchor_tids)}（须含 `cmd=`/`traceId=`/`http=`/`sql=`/`commit=`/`log=` 之一；示例：`{EVIDENCE_EXAMPLE}`）。"
                )

            if workspace is not None:
                commit_cache: dict[str, tuple[bool, list[str], str | None]] = {}
                missing_commit: list[str] = []
                waived_tids: list[str] = []
                for t in test_ids:
                    rec = evidence[t]
                    if rec["status"] != "PASS" or not rec["has_anchor"]:
                        continue
                    if rec["waived"]:
                        waived_tids.append(t)
                        continue
                    sha = rec["commit"]
                    if not sha:
                        missing_commit.append(f"{t}(L{rec['line']})")
                        continue
                    if sha not in commit_cache:
                        commit_cache[sha] = _changed_source_files_since(workspace, sha)
                    valid, changed_src, err_msg = commit_cache[sha]
                    if not valid:
                        errors.append(f"`{log_path.name}` 测例 `{t}`(L{rec['line']}) 含{err_msg}。")
                    elif changed_src:
                        sample = ", ".join(changed_src[:5])
                        more = f" 等 {len(changed_src)} 个文件" if len(changed_src) > 5 else ""
                        errors.append(
                            f"`{log_path.name}` 测例 `{t}`(L{rec['line']}) 基于 `commit={sha}`，之后源码已变更（{sample}{more}），须重测或追加 `- 豁免重测: {t}（<原因>）`。"
                        )
                if missing_commit:
                    errors.append(
                        f"已启用 `--workspace` 代码过期校验，以下测例 PASS 行缺少 `commit=<sha>`：{', '.join(missing_commit)}（示例：`{EVIDENCE_EXAMPLE}`）。"
                    )
                if waived_tids:
                    infos.append(f"已显式豁免源码变更重测的测例：{', '.join(waived_tids)}。")

            if has_high_risk and not ev["has_review"]:
                errors.append(
                    f"改动清单含 `[高]` 风险项，`{log_path.name}` 缺少审查记录；示例：`- 审查结论：主控与第二顾问一致通过，无挡上线问题`。"
                )

    return {
        "doc_type": "spec",
        "status": norm_status,
        "raw_status": raw_status,
        "has_high_risk": has_high_risk,
        "test_ids": test_ids,
        "evidence": evidence,
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "infos": infos,
    }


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

    return {"doc_type": "checklist", "ok": not errors, "errors": errors, "warnings": [], "infos": []}


def cmd_spec(args: argparse.Namespace) -> int:
    target = Path(args.file).resolve()
    if not target.is_file():
        sys.stderr.write(f"错误：文件不存在：{target}\n")
        return 2

    raw_bytes = target.read_bytes()
    lines = raw_bytes.decode("utf-8", errors="replace").splitlines()
    doc_type = args.type
    if doc_type == "auto":
        name_low = target.name.lower()
        head_text = "\n".join(lines[:10])
        if "上线清单" in target.name or "checklist" in name_low or "上线清单" in head_text:
            doc_type = "checklist"
        else:
            doc_type = "spec"

    ws_repo: Path | None = None
    if args.workspace:
        ws_path = Path(args.workspace).resolve()
        if not ws_path.is_dir():
            sys.stderr.write(f"错误：工作目录不存在：{ws_path}\n")
            return 2
        try:
            ws_repo, _ = resolve_git_dirs(ws_path)
        except RuntimeError as exc:
            sys.stderr.write(f"错误：{exc}\n")
            return 2

    res = (
        validate_checklist(lines)
        if doc_type == "checklist"
        else validate_spec(lines, target, len(raw_bytes), workspace=ws_repo)
    )
    res["file"] = str(target)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        status_s = "✅ 校验通过" if res["ok"] else f"❌ 校验失败（{len(res['errors'])} 项）"
        print(f"## 文档门禁校验 ({res['doc_type']})：{status_s}")
        print(f"- 文件：`{target}`")
        for err in res["errors"]:
            print(f"- ❌ {err}")
        for warn in res["warnings"]:
            print(f"- ⚠️ {warn}")
        for info in res["infos"]:
            print(f"- ℹ️ {info}")
    return 0 if res["ok"] else 1


def _extract_tokens_from_line(text: str) -> list[str]:
    tokens: set[str] = set()
    for bt in BACKTICK_RE.findall(text):
        bt_clean = bt.strip().replace("\\", "/").split("#", 1)[0]
        if "/" in bt_clean or "." in bt_clean or len(bt_clean) >= 4:
            tokens.add(bt_clean)
    for ft in FILE_TOKEN_RE.findall(text):
        tokens.add(ft.replace("\\", "/"))
    for ct in SYMBOL_TOKEN_RE.findall(text):
        tokens.add(ct)
    return sorted(tokens)


def parse_spec_changes(spec_path: Path) -> list[dict[str, Any]]:
    """从定稿「改动清单」与 log 显式 `范围变更:`/`允许越界:` 行提取改动目标与风险等级。"""
    if not spec_path.is_file():
        return []
    lines = spec_path.read_text(encoding="utf-8", errors="replace").splitlines()
    in_section = False
    section_level = 0
    fence: tuple[str, int] | None = None
    entries: list[dict[str, Any]] = []

    for line in lines:
        is_fence_line, fence = update_fence_state(line, fence)
        if is_fence_line or fence is not None:
            continue
        stripped = line.strip()
        m = HEADING_RE.match(stripped)
        if m:
            level = len(m.group(1))
            title = m.group(2).strip()
            if in_section and level <= section_level:
                in_section = False
            if not in_section and "改动清单" in title:
                in_section = True
                section_level = level
            continue
        if not in_section or not stripped or stripped.startswith(("（", "(", "<!--", ">")):
            continue

        tag_match = RISK_TAG_RE.search(stripped)
        risk = None
        if tag_match:
            raw = tag_match.group(1).lower()
            if raw in ("高", "high"):
                risk = "HIGH"
            elif raw in ("中", "medium", "med"):
                risk = "MEDIUM"
            elif raw in ("低", "low"):
                risk = "LOW"

        tokens = _extract_tokens_from_line(stripped)
        if tokens or risk:
            entries.append({"risk": risk, "tokens": tokens, "raw": stripped})

    log_file = spec_log_path(spec_path)
    if log_file.is_file():
        log_fence: tuple[str, int] | None = None
        for line in log_file.read_text(encoding="utf-8", errors="replace").splitlines():
            is_fl, log_fence = update_fence_state(line, log_fence)
            if is_fl or log_fence is not None:
                continue
            for am in SCOPE_ALLOW_RE.finditer(line):
                tokens = _extract_tokens_from_line(am.group(1))
                if tokens:
                    entries.append({"risk": None, "tokens": tokens, "raw": line.strip()})

    return entries


def match_spec_entry(rel_path: str, spec_entries: list[dict[str, Any]]) -> tuple[bool, str | None]:
    norm = rel_path.replace("\\", "/")
    norm_lower = norm.lower()
    name = Path(norm).name
    stem_lower = Path(norm).stem.lower()

    matched_risks: list[str] = []
    matched = False
    for entry in spec_entries:
        for tok in entry["tokens"]:
            t = tok.replace("\\", "/").strip("/")
            tl = t.lower()
            if not tl:
                continue
            hit = (
                tl == norm_lower
                or norm_lower.endswith("/" + tl)
                or tl == name.lower()
                or tl == stem_lower
                or (len(tl) >= 6 and stem_lower.startswith(tl))
                or ("/" in tl and tl in norm_lower)
            )
            if hit:
                matched = True
                if entry["risk"]:
                    matched_risks.append(entry["risk"])
                break

    if not matched:
        return False, None
    for lvl in ("HIGH", "MEDIUM", "LOW"):
        if lvl in matched_risks:
            return True, lvl
    return True, None


def collect_diff_files(repo: Path, base: str | None, staged: bool = False) -> tuple[str, list[str], dict[str, dict[str, Any]]]:
    """采集改动文件集合、diff 参数、变更状态与增删行数。"""
    files: dict[str, dict[str, Any]] = {}

    def merge_name_status(diff_args: list[str]) -> None:
        code, out, _ = run_git(repo, ["diff", "--name-status", "--find-renames", *diff_args])
        if code != 0:
            return
        for line in out.splitlines():
            if not line.strip():
                continue
            parts = line.split("\t")
            status = parts[0]
            if status.startswith(("R", "C")) and len(parts) >= 3:
                path, st = parts[2], status[0]
            elif len(parts) >= 2:
                path, st = parts[1], status[0]
            else:
                continue
            files.setdefault(path, {"path": path, "status": st, "added": 0, "deleted": 0, "untracked": False})
            files[path]["status"] = st

    def merge_numstat(diff_args: list[str]) -> None:
        code, out, _ = run_git(repo, ["diff", "--numstat", "--find-renames", *diff_args])
        if code != 0:
            return
        for line in out.splitlines():
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            add_s, del_s = parts[0], parts[1]
            path = parts[-1]
            if " => " in path:
                path = re.sub(r"\{[^{}]* => ([^{}]*)\}", r"\1", path)
                if " => " in path:
                    path = path.split(" => ")[-1]
            added = int(add_s) if add_s.isdigit() else 0
            deleted = int(del_s) if del_s.isdigit() else 0
            rec = files.setdefault(path, {"path": path, "status": "M", "added": 0, "deleted": 0, "untracked": False})
            rec["added"] = max(rec["added"], added)
            rec["deleted"] = max(rec["deleted"], deleted)

    def add_untracked() -> None:
        code, out, _ = run_git(repo, ["ls-files", "--others", "--exclude-standard"])
        if code != 0:
            return
        for line in out.splitlines():
            p = line.strip()
            if not p or p.startswith(".agent/"):
                continue
            full = repo / p
            added = 0
            if full.is_file():
                try:
                    added = len(full.read_text(encoding="utf-8", errors="replace").splitlines())
                except OSError:
                    added = 0
            files.setdefault(p, {"path": p, "status": "A", "added": added, "deleted": 0, "untracked": True})

    if staged:
        diff_args = ["--cached"]
        scope_label = "暂存区（提交前检查）"
        merge_name_status(diff_args)
        merge_numstat(diff_args)
    elif base:
        c_mb, mb, _ = run_git(repo, ["merge-base", base, "HEAD"])
        if c_mb == 0 and mb:
            diff_args = [mb]
            scope_label = f"{base}...HEAD ({mb[:8]}) + 工作区"
        else:
            diff_args = [base]
            scope_label = f"{base}..工作区（merge-base 不可用，回退直比）"
        merge_name_status(diff_args)
        merge_numstat(diff_args)
        add_untracked()
    else:
        diff_args = ["HEAD"]
        scope_label = "当前工作区与暂存区"
        merge_name_status(diff_args)
        merge_numstat(diff_args)
        add_untracked()
        if not files:
            code, _, _ = run_git(repo, ["rev-parse", "--verify", "HEAD~1"])
            if code == 0:
                diff_args = ["HEAD~1", "HEAD"]
                scope_label = "工作区干净，自动回退采集最近一次提交 (HEAD~1..HEAD)"
                merge_name_status(diff_args)
                merge_numstat(diff_args)

    return scope_label, diff_args, files


def is_test_file(rel_path: str) -> bool:
    norm = "/" + rel_path.replace("\\", "/").lower()
    name = Path(norm).name
    if any(h in norm for h in TEST_PATH_HINTS):
        return True
    return (
        name.endswith(("test.java", "tests.java", "it.java", ".test.ts", ".spec.ts", ".test.js", ".spec.js", "_test.go", "_test.py"))
        or name.startswith("test_")
    )


def is_doc_or_data(rel_path: str) -> bool:
    return Path(rel_path).suffix.lower() in DOC_OR_DATA_EXTS


def get_added_lines(repo: Path, diff_args: list[str], rec: dict[str, Any]) -> list[tuple[int, str]]:
    """提取本次新增/修改行 (行号, 内容)。"""
    path = rec["path"]
    if rec["status"] == "D":
        return []
    if rec.get("untracked"):
        full = repo / path
        if not full.is_file():
            return []
        try:
            return list(enumerate(full.read_text(encoding="utf-8", errors="replace").splitlines(), 1))
        except OSError:
            return []

    code, out, _ = run_git(repo, ["diff", "-U0", "--no-color", *diff_args, "--", path])
    if code != 0 or not out:
        return []
    added: list[tuple[int, str]] = []
    cur_line = 0
    for raw in out.splitlines():
        hm = HUNK_RE.match(raw)
        if hm:
            cur_line = int(hm.group(1))
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            added.append((cur_line, raw[1:]))
            cur_line += 1
    return added


def _is_comment_line(line: str, is_sql_mapper: bool) -> bool:
    stripped = line.lstrip()
    return stripped.startswith(("//", "#", "/*", "*", "<!--")) or (is_sql_mapper and stripped.startswith("--"))


def has_float_money(line: str) -> bool:
    for regex in FLOAT_DECL_RES:
        for m in regex.finditer(line):
            words = {w.lower() for w in IDENT_WORD_RE.findall(m.group(1))}
            if words & MONEY_WORDS:
                return True
    return False


def find_empty_catches(added_lines: list[tuple[int, str]], is_sql_mapper: bool) -> list[int]:
    """按连续新增行块扫描单行与跨行空 catch / except: pass。"""
    if not added_lines:
        return []
    chunks: list[list[tuple[int, str]]] = []
    for ln_no, text in added_lines:
        if chunks and ln_no == chunks[-1][-1][0] + 1:
            chunks[-1].append((ln_no, text))
        else:
            chunks.append([(ln_no, text)])

    hits: set[int] = set()
    for chunk in chunks:
        sanitized = ["__COMMENT__" if _is_comment_line(t, is_sql_mapper) else t for _, t in chunk]
        starts: list[int] = []
        pos = 0
        for s in sanitized:
            starts.append(pos)
            pos += len(s) + 1
        joined = "\n".join(sanitized)
        for m in EMPTY_CATCH_RE.finditer(joined):
            idx = bisect.bisect_right(starts, m.start()) - 1
            hits.add(chunk[idx][0])

        for i, s in enumerate(sanitized):
            if EXCEPT_SINGLE_PASS_RE.match(s):
                hits.add(chunk[i][0])
                continue
            hm = EXCEPT_HEADER_RE.match(s)
            if not hm:
                continue
            base_ind = len(hm.group("ind").expandtabs(4))
            j = i + 1
            while j < len(sanitized) and not sanitized[j].strip():
                j += 1
            if j >= len(sanitized):
                continue
            pm = PASS_ONLY_RE.match(sanitized[j])
            if not pm:
                continue
            pass_ind = len(pm.group("ind").expandtabs(4))
            if pass_ind <= base_ind:
                continue
            k = j + 1
            while k < len(sanitized) and not sanitized[k].strip():
                k += 1
            if k < len(sanitized) and sanitized[k] != "__COMMENT__":
                raw_k = chunk[k][1].expandtabs(4)
                next_ind = len(raw_k) - len(raw_k.lstrip(" "))
                if next_ind >= pass_ind:
                    continue
            hits.add(chunk[i][0])

    return sorted(hits)


def _extract_comment_body(line: str, is_sql_mapper: bool) -> tuple[int, str]:
    in_dq = False
    in_sq = False
    in_bt = False
    escaped = False
    n = len(line)
    for i, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and (in_dq or in_sq):
            escaped = True
            continue
        if ch == '"' and not in_sq and not in_bt:
            in_dq = not in_dq
        elif ch == "'" and not in_dq and not in_bt:
            in_sq = not in_sq
        elif ch == "`" and not in_dq and not in_bt:
            in_bt = not in_bt
        elif not (in_dq or in_sq or in_bt):
            if ch == "#":
                return i, line[i + 1 :].strip()
            if ch == "/" and i + 1 < n and line[i + 1] == "/":
                return i, line[i + 2 :].strip()
            if ch == "/" and i + 1 < n and line[i + 1] == "*":
                end = line.find("*/", i + 2)
                return i, line[i + 2 : end if end != -1 else n].strip()
            if is_sql_mapper and ch == "-" and i + 1 < n and line[i + 1] == "-":
                return i, line[i + 2 :].strip()
    return n, ""


def _strip_quoted_strings(line: str) -> str:
    return re.sub(r"""(['"`])(?:\\.|(?!\1).)*\1""", '""', line)


def detect_lint_suppression(line: str, is_sql_mapper: bool) -> tuple[bool, str] | None:
    """检测新增静态检查压制；返回 (是否裸/全局压制, 说明) 或 None。"""
    comment_start, comment = _extract_comment_body(line, is_sql_mapper)
    code_part = line[:comment_start]

    if "@SuppressWarnings" in _strip_quoted_strings(code_part):
        m_sw = SUPPRESS_ANNOTATION_RE.search(line)
        if m_sw:
            arg = m_sw.group(1)
            if re.search(r"""['"]all['"]""", arg, re.IGNORECASE):
                return True, "全局 @SuppressWarnings(\"all\") 压制；请移除并修根因，或收敛到具体规则码"
            return False, f"新增 @SuppressWarnings({arg.strip()})"

    if not comment:
        return None

    if re.match(r"^@ts-nocheck\b", comment):
        return True, "全局 @ts-nocheck 压制；请移除并修复类型错误"
    m_ts = re.match(r"^@ts-(ignore|expect-error)\b(.*)$", comment)
    if m_ts:
        kind, tail = m_ts.group(1), m_ts.group(2).strip(" :-\t")
        if kind == "ignore" and len(tail) < 3:
            return True, "裸 @ts-ignore 压制；请修根因或改用 @ts-expect-error 并附行内原因"
        if kind == "expect-error" and len(tail) < 3:
            return False, "新增 @ts-expect-error（建议附行内原因）"
        return False, f"新增 @ts-{kind}"
    m_es = re.match(r"^eslint-disable(?:-next-line|-line)?\b(.*)$", comment)
    if m_es:
        rest = m_es.group(1).split("--", 1)[0].strip()
        if not rest:
            return True, "裸 eslint-disable 全局压制；请收敛到具体规则名并附 `-- 原因`"
        return False, f"新增 eslint-disable ({rest})"

    m_nq = re.match(r"^noqa\b(.*)$", comment, re.IGNORECASE)
    if m_nq:
        rest = m_nq.group(1).strip()
        if not rest.startswith(":") or not rest[1:].strip():
            return True, "裸 # noqa 压制；请收敛到具体规则码（如 # noqa: E402）"
        return False, f"新增 # noqa{rest}"
    m_ti = re.match(r"^type:\s*ignore\b(.*)$", comment)
    if m_ti:
        rest = m_ti.group(1).strip()
        if not rest:
            return True, "裸 # type: ignore 压制；请指定错误码（如 # type: ignore[arg-type]）或附原因"
        return False, f"新增 # type: ignore {rest}"
    m_pl = re.match(r"^pylint:\s*disable\s*=(.*)$", comment)
    if m_pl:
        rules_s = m_pl.group(1).strip()
        if not rules_s or rules_s.lower() == "all":
            return True, "全局 pylint: disable 压制；请收敛到具体规则名"
        return False, f"新增 pylint: disable={rules_s}"

    m_cs = re.match(r"^CHECKSTYLE:OFF\b(.*)$", comment)
    if m_cs:
        rest = m_cs.group(1).strip(" :-\t")
        if not rest:
            return True, "裸 CHECKSTYLE:OFF 压制；请指定规则名或附行内原因"
        return False, f"新增 CHECKSTYLE:OFF ({rest})"
    m_sn = re.match(r"^NOSONAR\b(.*)$", comment)
    if m_sn:
        rest = m_sn.group(1).strip(" :-\t")
        if not rest:
            return True, "裸 NOSONAR 压制；请修根因或附行内原因"
        return False, f"新增 NOSONAR ({rest})"

    m_go = re.match(r"^nolint\b(.*)$", comment)
    if m_go:
        rest = m_go.group(1).strip()
        if not rest.startswith(":") or not rest[1:].split()[0:1]:
            return True, "裸 //nolint 全局压制；请收敛到具体 linter（如 //nolint:errcheck // 原因）"
        return False, f"新增 //nolint{rest}"

    return None


def _detect_secret_in_line(line: str) -> str | None:
    """检测单行疑似明文凭据；命中返回脱敏后的规则说明，不回显原文。"""
    sm = HARDCODED_SECRET_RE.search(line)
    if sm:
        val_low = sm.group(1).lower()
        if not any(h in val_low for h in SECRET_SAFE_HINTS) and not val_low.startswith(("${", "$")):
            return "疑似硬编码密钥/密码"
    hm = HIGH_CONF_SECRET_RE.search(line)
    if hm:
        tok_low = hm.group(0).lower()
        if not any(h in tok_low for h in TOKEN_SAFE_HINTS):
            return "命中高置信私钥/Token 前缀"
    return None


def scan_added_hazards(
    rel_path: str,
    added_lines: list[tuple[int, str]],
    test_file: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """返回 (static_findings, suppressions, high_risk_signals)。"""
    findings: list[dict[str, Any]] = []
    suppressions: list[dict[str, Any]] = []
    signals: set[str] = set()
    lower = rel_path.lower()
    is_sql_mapper = lower.endswith(("mapper.xml", ".sql"))

    for ln_no, line in added_lines:
        if DEBUG_TAG_RE.search(line):
            findings.append({"rule": "DEBUG_TAG", "path": rel_path, "line": ln_no, "detail": "残留 [DEBUG-*] 调试日志"})
        secret_detail = _detect_secret_in_line(line)
        if secret_detail:
            findings.append({"rule": "HARDCODED_SECRET", "path": rel_path, "line": ln_no, "detail": secret_detail})
        if not test_file:
            sup = detect_lint_suppression(line, is_sql_mapper)
            if sup is not None:
                is_bare, detail = sup
                if is_bare:
                    findings.append({"rule": "LINT_SUPPRESS", "path": rel_path, "line": ln_no, "detail": detail})
                else:
                    suppressions.append({"rule": "LINT_SUPPRESS_SCOPED", "path": rel_path, "line": ln_no, "detail": detail})
        if test_file or _is_comment_line(line, is_sql_mapper):
            continue
        if is_sql_mapper and MYBATIS_UNSAFE_RE.search(line):
            findings.append({"rule": "MYBATIS_UNSAFE", "path": rel_path, "line": ln_no, "detail": "动态 SQL `${}` 拼接，须核查注入风险"})
        if has_float_money(line):
            findings.append({"rule": "FLOAT_MONEY", "path": rel_path, "line": ln_no, "detail": "疑似浮点类型定义金额字段"})

        # 高危代码信号（剥离行尾注释）
        comment_start, _ = _extract_comment_body(line, is_sql_mapper)
        code_only = line[:comment_start]
        for label, pat in HIGH_RISK_SIGNALS:
            if pat.search(code_only):
                signals.add(label)

    if not test_file:
        for ln_no in find_empty_catches(added_lines, is_sql_mapper):
            findings.append({"rule": "EMPTY_CATCH", "path": rel_path, "line": ln_no, "detail": "空 catch / except: pass 吞异常"})

    findings.sort(key=lambda x: (x["line"], x["rule"]))
    suppressions.sort(key=lambda x: x["line"])
    return findings, suppressions, sorted(signals)


def resolve_quality_gate_cmd(raw_cmd: str, repo_root: Path, main_repo_root: Path) -> str:
    """将命令中指向脚本的相对路径按 workspace → main_repo_root 顺序解析为绝对路径。"""
    def _repl(m: re.Match[str]) -> str:
        tok = m.group(0)
        p = Path(tok)
        if p.is_absolute():
            return tok
        for base in (repo_root, main_repo_root):
            cand = (base / p).resolve()
            if cand.is_file():
                return f'"{cand}"' if " " in str(cand) else str(cand)
        return tok

    return re.sub(r"(?<!['\"])[A-Za-z0-9_./\\-]+\.(?:py|ps1|sh|bat|cmd)\b", _repl, raw_cmd)


def run_quality_gate(raw_cmd: str, repo_root: Path, main_repo_root: Path) -> dict[str, Any]:
    resolved = resolve_quality_gate_cmd(raw_cmd, repo_root, main_repo_root)
    proc = subprocess.run(
        resolved,
        cwd=str(repo_root),
        shell=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return {
        "cmd": resolved,
        "returncode": proc.returncode,
        "ok": proc.returncode == 0,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
    }


def classify_file(
    repo: Path,
    diff_args: list[str],
    rec: dict[str, Any],
    spec_entries: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    path = rec["path"].replace("\\", "/")
    status, added, deleted = rec["status"], rec["added"], rec["deleted"]
    reasons: list[str] = []
    doc_file = is_doc_or_data(path)
    test_file = is_test_file(path)

    static_findings: list[dict[str, Any]] = []
    suppressions: list[dict[str, Any]] = []
    signals: list[str] = []
    if not doc_file:
        added_lines = get_added_lines(repo, diff_args, rec)
        static_findings, suppressions, signals = scan_added_hazards(path, added_lines, test_file)
        if static_findings:
            rules = sorted({f["rule"] for f in static_findings})
            reasons.append(f"静态告警({','.join(rules)})")
        if signals:
            reasons.append(f"高危信号({','.join(signals)})")

    spec_matched = None
    spec_risk = None
    if spec_entries:
        spec_matched, spec_risk = match_spec_entry(path, spec_entries)
        if not spec_matched and not test_file and not doc_file:
            reasons.insert(0, "越界(未在定稿清单)")

    if reasons or spec_risk == "HIGH":
        risk = "HIGH"
        if spec_risk == "HIGH" and "定稿标[高]" not in reasons:
            reasons.append("定稿标[高]")
    elif spec_risk == "LOW" or test_file or doc_file or (added + deleted <= 15 and status == "M"):
        risk = "LOW"
        if spec_risk == "LOW":
            reasons.append("定稿标[低]")
        elif test_file:
            reasons.append("测试文件")
        elif doc_file:
            reasons.append("文档/静态资源")
        else:
            reasons.append("极小改动(<=15行)")
    else:
        risk = "MEDIUM"
        reasons.append("定稿标[中]" if spec_risk == "MEDIUM" else "常规业务代码")

    item = {
        "path": path,
        "status": status,
        "added": added,
        "deleted": deleted,
        "risk": risk,
        "reasons": reasons,
        "spec_matched": spec_matched,
        "is_test": test_file,
    }
    return item, static_findings, suppressions


def cmd_diff(args: argparse.Namespace) -> int:
    try:
        repo, main_repo = resolve_git_dirs(Path(args.workspace).resolve())
        cfg, cfg_path, cfg_from_main = load_config(repo, main_repo)
    except RuntimeError as exc:
        sys.stderr.write(f"错误：{exc}\n")
        return 2

    warnings: list[str] = []
    effective_base = args.base or cfg.get("base")
    if not effective_base and cfg_from_main:
        warnings.append("配置回落主仓且未传 --base（不继承主仓 base），已回落对比 HEAD。")

    spec_path = Path(args.spec).resolve() if args.spec else None
    spec_entries: list[dict[str, Any]] = []
    if spec_path:
        if not spec_path.is_file():
            warnings.append(f"指定的定稿不存在：{spec_path}（已跳过越界校验）。")
        else:
            spec_entries = parse_spec_changes(spec_path)
            if not spec_entries:
                warnings.append(f"定稿未解析出改动清单条目：{spec_path}（越界校验未生效）。")

    scope_label, diff_args, raw_files = collect_diff_files(repo, effective_base, staged=args.staged)

    classified: list[dict[str, Any]] = []
    all_findings: list[dict[str, Any]] = []
    all_suppressions: list[dict[str, Any]] = []
    for _, rec in sorted(raw_files.items()):
        item, findings, sups = classify_file(repo, diff_args, rec, spec_entries)
        classified.append(item)
        all_findings.extend(findings)
        all_suppressions.extend(sups)

    if args.staged:
        # 提交前检查只拦静态告警：静默通过，命中时列出并退出 1
        for f in all_findings:
            sys.stderr.write(f"[gate] {f['rule']} {f['path']}:{f['line']} — {f['detail']}\n")
        return 1 if all_findings else 0

    qg_result: dict[str, Any] | None = None
    if cfg.get("quality_gate_cmd"):
        qg_result = run_quality_gate(cfg["quality_gate_cmd"], repo, main_repo)

    counts = {
        "total": len(classified),
        "HIGH": sum(1 for x in classified if x["risk"] == "HIGH"),
        "MEDIUM": sum(1 for x in classified if x["risk"] == "MEDIUM"),
        "LOW": sum(1 for x in classified if x["risk"] == "LOW"),
    }

    if counts["total"] == 0:
        tier = "无待审改动"
    elif counts["HIGH"] > 0 or (qg_result and not qg_result["ok"]):
        tier = "深度审查"
    else:
        tier = "标准自审"

    quick_escalation: dict[str, Any] | None = None
    if args.quick:
        if args.quick_max_files <= 0:
            sys.stderr.write("错误：--quick-max-files 必须为正整数。\n")
            return 2
        quick_src = [
            x["path"]
            for x in classified
            if not x["path"].startswith(".agent/") and not is_doc_or_data(x["path"]) and not is_test_file(x["path"])
        ]
        esc_reasons: list[str] = []
        if counts["HIGH"] > 0:
            esc_reasons.append(f"命中 {counts['HIGH']} 个高危文件")
        if len(quick_src) > args.quick_max_files:
            esc_reasons.append(f"改动非测试源码 {len(quick_src)} 个 > {args.quick_max_files} 上限")
        quick_escalation = {
            "escalate": bool(esc_reasons),
            "source_files": len(quick_src),
            "max_files": args.quick_max_files,
            "reasons": esc_reasons,
        }

    ok = (not all_findings) and (qg_result is None or qg_result["ok"]) and (not (quick_escalation and quick_escalation["escalate"]))
    report = {
        "repo": str(repo),
        "config_path": str(cfg_path) if cfg_path else None,
        "scope": scope_label,
        "spec": str(spec_path) if spec_path else None,
        "spec_entry_count": len(spec_entries),
        "summary": counts,
        "recommended_tier": tier,
        "quick_escalation": quick_escalation,
        "ok": ok,
        "warnings": warnings,
        "static_findings": all_findings,
        "suppressions": all_suppressions,
        "quality_gate": qg_result,
        "files": classified,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"## 审查与门禁报告（{scope_label}）")
        print(f"- 仓库：`{repo}`｜配置：`{cfg_path or '无（默认值）'}`")
        if spec_path:
            print(f"- 对照定稿：`{spec_path}`（解析 {len(spec_entries)} 条）")
        for w in warnings:
            print(f"- ⚠️ {w}")
        print(f"- 改动总计：{counts['total']} 个文件（高危/越界 {counts['HIGH']}｜中 {counts['MEDIUM']}｜低 {counts['LOW']}）｜静态告警：{len(all_findings)} 处")
        tier_note = "（须交第二顾问，见 ~/.claude/bin/README.md）" if tier == "深度审查" else ""
        print(f"- **执行档位**：**{tier}**{tier_note}")
        if quick_escalation:
            if quick_escalation["escalate"]:
                print(
                    f"- ❌ **超出 quick 轻量通道准入**（{'；'.join(quick_escalation['reasons'])}），"
                    "请升级为标准定稿流：`/zengbh-mode <需求描述>`"
                )
            else:
                print(
                    f"- ✅ **quick 轻量通道通过**（非测试源码 {quick_escalation['source_files']}/{quick_escalation['max_files']}，无高危信号）"
                )
        if all_findings:
            print("\n### 静态告警（退出码 1）")
            for f in all_findings:
                print(f"- `[{f['rule']}]` `{f['path']}:{f['line']}` — {f['detail']}")
        if all_suppressions:
            print("\n### 新增静态压制（已收敛规则，请顺手核对）")
            for s in all_suppressions:
                print(f"- `{s['path']}:{s['line']}` — {s['detail']}")
        if qg_result is not None:
            mark = "✅ 通过" if qg_result["ok"] else f"❌ 失败 (rc={qg_result['returncode']})"
            print(f"\n### 仓内门禁 (`quality_gate_cmd`)：{mark}")
            if qg_result["stdout"]:
                print(qg_result["stdout"])
            if qg_result["stderr"]:
                print(qg_result["stderr"])
        for lvl, title in (("HIGH", "高危 / 越界"), ("MEDIUM", "常规业务"), ("LOW", "低风险")):
            bucket = [f for f in classified if f["risk"] == lvl]
            if bucket:
                print(f"\n### {title} ({len(bucket)})")
                for item in bucket:
                    print(f"- `[{item['status']}]` `{item['path']}` (+{item['added']}/-{item['deleted']}) — {'、'.join(item['reasons'])}")

    return 0 if ok else 1


def collect_branch_patches(repo: Path, base: str, branch: str) -> list[dict[str, Any]]:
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


def _verify_ref(repo: Path, ref: str) -> str:
    code, sha, err = run_git(repo, ["rev-parse", "--verify", f"{ref}^{{commit}}"])
    if code != 0:
        raise RuntimeError(f"引用不存在或非提交对象：`{ref}`（{err}）")
    return sha


def cmd_parity(args: argparse.Namespace) -> int:
    try:
        repo_root, _ = resolve_git_dirs(Path(args.workspace).resolve())
        _verify_ref(repo_root, args.base)
        _verify_ref(repo_root, args.source)
        tgt_sha = _verify_ref(repo_root, args.target)
        test_ref = args.test
        if test_ref:
            tst_sha = _verify_ref(repo_root, test_ref)
            if tst_sha == tgt_sha:
                test_ref = None
        src_commits = collect_branch_patches(repo_root, args.base, args.source)
        tgt_commits = collect_branch_patches(repo_root, args.base, args.target)
        tst_commits = collect_branch_patches(repo_root, args.base, test_ref) if test_ref else None
    except RuntimeError as exc:
        sys.stderr.write(f"错误：{exc}\n")
        return 2

    warnings: list[str] = []
    if not src_commits:
        warnings.append(f"`{args.base}..{args.source}` 无非合并提交。")
    empty_src = [c for c in src_commits if c["empty"]]
    if empty_src:
        warnings.append("源分支含空提交（已跳过）：" + "、".join(f"`{c['short_sha']}`" for c in empty_src))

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
        "test": test_ref,
        "ok": ok,
        "source_count": len(checked_rows),
        "checked": checked_rows,
        "missing_in_target": [{"sha": c["short_sha"], "author": c["author"], "date": c["date"], "subject": c["subject"]} for c in missing_in_target],
        "missing_in_test": [{"sha": c["short_sha"], "author": c["author"], "date": c["date"], "subject": c["subject"]} for c in missing_in_test],
        "target_mine": [{"sha": c["short_sha"], "author": c["author"], "date": c["date"], "subject": c["subject"]} for c in target_mine],
        "target_others": [{"sha": c["short_sha"], "author": c["author"], "date": c["date"], "subject": c["subject"]} for c in target_others],
        "warnings": warnings,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        status = "✅ 补丁全部一致" if ok else "❌ 存在缺失或冲突改写的补丁"
        print(f"## 跨分支补丁一致性与提交分拣：{status}")
        tst_s = f"｜测试：`{test_ref}`" if test_ref else ""
        print(f"- 基线：`{args.base}`｜源：`{args.source}`｜目标：`{args.target}`{tst_s}")
        for w in warnings:
            print(f"- ⚠️ {w}")
        print(
            f"- 源分支非空提交：{len(checked_rows)}｜目标缺失/变更：{len(missing_in_target)}"
            + (f"｜测试缺失/变更：{len(missing_in_test)}" if test_ref else "")
        )
        if missing_in_target:
            print(f"### 目标分支 `{args.target}` 缺失或改写")
            for c in missing_in_target:
                print(f"- ❌ `{c['short_sha']}` {c['subject']} ({c['author']}, {c['date']})")
        if missing_in_test:
            print(f"### 测试分支 `{test_ref}` 缺失或改写")
            for c in missing_in_test:
                print(f"- ❌ `{c['short_sha']}` {c['subject']} ({c['author']}, {c['date']})")
        print(f"### 目标分支提交分拣：本需求 ({len(target_mine)})")
        for c in target_mine:
            print(f"- `{c['short_sha']}` {c['subject']} ({c['author']}, {c['date']})")
        if not target_mine:
            print("- 无")
        print(f"### 目标分支提交分拣：他人 ({len(target_others)})")
        for c in target_others:
            print(f"- `{c['short_sha']}` {c['subject']} ({c['author']}, {c['date']})")
        if not target_others:
            print("- 无")

    return 0 if ok else 1


def _expand_brace_md(raw_target: str) -> list[str]:
    norm = raw_target.replace("\\", "/").strip().lstrip("./")
    m = re.match(r"^(.*)\{([^{}\n]+)\}\.md$", norm, re.IGNORECASE)
    if not m:
        return [norm] if norm else []
    prefix, inner = m.group(1), m.group(2)
    out: list[str] = []
    for part in inner.split(","):
        name = part.strip()
        if name:
            out.append(f"{prefix}{name}.md" if not name.lower().endswith(".md") else f"{prefix}{name}")
    return out


def _is_bak_file(name: str) -> bool:
    low = name.lower()
    return low.endswith(".bak") or ".bak." in low or ".bak-" in low


def _parse_agents_context_refs(agents_text: str) -> tuple[list[tuple[int, str]], set[str]]:
    """解析 AGENTS.md 中的本仓 .agent/context/ 指针 (行号, 相对路径或文件名) 与全文提及的 .md 文件名集合。"""
    local_refs: list[tuple[int, str]] = []
    seen_refs: set[str] = set()
    mentioned_names: set[str] = set()
    fence: tuple[str, int] | None = None
    ctx_list_min_indent: int | None = None

    for ln_no, raw in enumerate(agents_text.splitlines(), start=1):
        is_fl, fence = update_fence_state(raw, fence)
        if is_fl or fence is not None:
            continue
        stripped = raw.strip()
        if not stripped or HEADING_RE.match(stripped):
            ctx_list_min_indent = None
            if not stripped:
                continue

        for bm in BRACE_MD_RE.finditer(raw):
            for part in bm.group(1).split(","):
                item = part.strip()
                if item:
                    mentioned_names.add(item if item.lower().endswith(".md") else f"{item}.md")
        for mm in MD_TOKEN_RE.finditer(raw):
            mentioned_names.add(mm.group(1))

        for em in EXPLICIT_CONTEXT_REF_RE.finditer(raw):
            for exp in _expand_brace_md(em.group(1)):
                mentioned_names.add(exp)
                mentioned_names.add(Path(exp).name)
                if exp not in seen_refs:
                    seen_refs.add(exp)
                    local_refs.append((ln_no, exp))

        expanded = raw.expandtabs(4)
        indent = len(expanded) - len(expanded.lstrip(" "))
        has_local_ctx = bool(LOCAL_CONTEXT_DIR_RE.search(raw))
        is_list_item = bool(LIST_ITEM_RE.match(stripped))

        in_ctx_scope = has_local_ctx
        if has_local_ctx:
            ctx_list_min_indent = indent + 1 if is_list_item else 0
        elif ctx_list_min_indent is not None:
            if is_list_item and indent >= ctx_list_min_indent:
                in_ctx_scope = True
            else:
                ctx_list_min_indent = None

        if in_ctx_scope:
            for bt in BACKTICK_RE.findall(raw):
                tok = bt.strip()
                if "/" in tok or "\\" in tok or ":" in tok or not tok.lower().endswith(".md"):
                    continue
                for exp in _expand_brace_md(tok):
                    if exp.lower() in NON_CONTEXT_ROOT_MDS:
                        continue
                    mentioned_names.add(exp)
                    if exp not in seen_refs:
                        seen_refs.add(exp)
                        local_refs.append((ln_no, exp))

    return local_refs, mentioned_names


def validate_context(
    workspace_root: Path,
    *,
    max_glossary_bytes: int = GLOSSARY_MAX_BYTES,
    max_context_bytes: int = CONTEXT_WARN_BYTES,
    summary_min_bytes: int = CONTEXT_SUMMARY_MIN_BYTES,
) -> dict[str, Any]:
    """校验项目知识层（AGENTS.md / .agent/glossary.md / .agent/context/）体积、引用对齐、凭据、CONFLICT 与 .bak。"""
    errors: list[str] = []
    warnings: list[str] = []
    infos: list[str] = []
    dead_pointers: list[dict[str, Any]] = []
    orphan_files: list[str] = []
    secrets: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    bak_files: list[str] = []
    oversized_context: list[dict[str, Any]] = []
    missing_summary: list[dict[str, Any]] = []

    agents_path = workspace_root / "AGENTS.md"
    agent_dir = workspace_root / ".agent"
    glossary_path = agent_dir / "glossary.md"
    context_dir = agent_dir / "context"

    if not agents_path.is_file() and not agent_dir.is_dir():
        infos.append("未检测到 AGENTS.md 或 .agent/ 目录，无需体检。")
        return {
            "workspace": str(workspace_root),
            "ok": True,
            "glossary_bytes": None,
            "context_count": 0,
            "dead_pointers": dead_pointers,
            "orphan_files": orphan_files,
            "secrets": secrets,
            "conflicts": conflicts,
            "bak_files": bak_files,
            "oversized_context": oversized_context,
            "missing_summary": missing_summary,
            "errors": errors,
            "warnings": warnings,
            "infos": infos,
        }

    glossary_bytes: int | None = None
    if glossary_path.is_file():
        glossary_bytes = glossary_path.stat().st_size
        if glossary_bytes > max_glossary_bytes:
            errors.append(
                f"`.agent/glossary.md` 体积 {glossary_bytes} B > {max_glossary_bytes} B 上限，请先删旧再增新。"
            )

    context_files: list[Path] = []
    if context_dir.is_dir():
        context_files = sorted(
            p for p in context_dir.rglob("*.md") if p.is_file() and not _is_bak_file(p.name)
        )

    context_rels = [p.relative_to(context_dir).as_posix() for p in context_files]
    context_rel_set = set(context_rels)
    context_name_set = {Path(r).name for r in context_rels}

    # 1) AGENTS.md 与 .agent/context/ 双向引用对齐
    if agents_path.is_file():
        agents_text = agents_path.read_text(encoding="utf-8", errors="replace")
        local_refs, mentioned_names = _parse_agents_context_refs(agents_text)
        for ln_no, ref in local_refs:
            exists = (ref in context_rel_set) if "/" in ref else (ref in context_name_set)
            if not exists:
                dead_pointers.append({"line": ln_no, "target": ref})
                errors.append(f"`AGENTS.md:L{ln_no}` 引用了不存在的上下文文件：`.agent/context/{ref}`")
        for rel in context_rels:
            if rel not in mentioned_names and Path(rel).name not in mentioned_names:
                orphan_files.append(rel)
                warnings.append(f"孤儿上下文文件（未在 `AGENTS.md` 索引）：`.agent/context/{rel}`")
    elif context_files:
        warnings.append(f"存在 {len(context_files)} 份 `.agent/context/*.md`，但缺少 `AGENTS.md` 入口索引。")

    # 2) 单文件体积与顶部速览检查
    for p in context_files:
        rel = p.relative_to(context_dir).as_posix()
        size = p.stat().st_size
        text = p.read_text(encoding="utf-8", errors="replace")
        head_lines = text.splitlines()[:CONTEXT_SUMMARY_HEAD_LINES]
        has_summary = any(CONTEXT_SUMMARY_RE.match(ln.strip()) for ln in head_lines)
        if size > max_context_bytes:
            oversized_context.append({"path": f".agent/context/{rel}", "bytes": size, "has_summary": has_summary})
            tip = "已有顶部速览，可按需拆分" if has_summary else "建议补充顶部速览（## 速览）或拆分"
            warnings.append(f"`.agent/context/{rel}` 体积 {size} B > {max_context_bytes} B（{tip}）。")
        elif size > summary_min_bytes and not has_summary:
            missing_summary.append({"path": f".agent/context/{rel}", "bytes": size})
            warnings.append(
                f"`.agent/context/{rel}` 体积 {size} B > {summary_min_bytes} B 且前 {CONTEXT_SUMMARY_HEAD_LINES} 行缺少 `## 速览` / `## Current picture`。"
            )

    # 3) 明文凭据与未决 CONFLICT: 扫描
    scan_targets: list[Path] = []
    if agents_path.is_file():
        scan_targets.append(agents_path)
    if glossary_path.is_file():
        scan_targets.append(glossary_path)
    scan_targets.extend(context_files)

    for target in scan_targets:
        rel_ws = target.relative_to(workspace_root).as_posix()
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        fence: tuple[str, int] | None = None
        for ln_no, raw in enumerate(lines, start=1):
            secret_detail = _detect_secret_in_line(raw)
            if secret_detail:
                secrets.append({"path": rel_ws, "line": ln_no, "detail": secret_detail})
                errors.append(f"`{rel_ws}:L{ln_no}` {secret_detail}（请脱敏为 `***` 或移入私有凭据表）")
            is_fl, fence = update_fence_state(raw, fence)
            if is_fl or fence is not None:
                continue
            cleaned = strip_inline_code(raw)
            if CONFLICT_RE.search(cleaned):
                snippet = "<已脱敏>" if secret_detail else cleaned.strip()[:60]
                conflicts.append({"path": rel_ws, "line": ln_no, "snippet": snippet})
                warnings.append(f"未决冲突 `{rel_ws}:L{ln_no}`：{snippet}")

    # 4) .agent/ 残留 .bak 文件
    if agent_dir.is_dir():
        for p in sorted(agent_dir.rglob("*")):
            if p.is_file() and _is_bak_file(p.name):
                rel_ws = p.relative_to(workspace_root).as_posix()
                bak_files.append(rel_ws)
                warnings.append(f"残留备份文件：`{rel_ws}`（建议清理）")

    return {
        "workspace": str(workspace_root),
        "ok": not errors,
        "glossary_bytes": glossary_bytes,
        "context_count": len(context_files),
        "dead_pointers": dead_pointers,
        "orphan_files": orphan_files,
        "secrets": secrets,
        "conflicts": conflicts,
        "bak_files": bak_files,
        "oversized_context": oversized_context,
        "missing_summary": missing_summary,
        "errors": errors,
        "warnings": warnings,
        "infos": infos,
    }


def cmd_context(args: argparse.Namespace) -> int:
    ws = Path(args.workspace).resolve()
    if not ws.is_dir():
        sys.stderr.write(f"错误：工作目录不存在：{ws}\n")
        return 2
    if not (ws / ".agent").is_dir() and not (ws / "AGENTS.md").is_file():
        code, top, _ = run_git(ws, ["rev-parse", "--show-toplevel"])
        if code == 0 and top:
            ws = Path(top).resolve()

    if args.max_glossary_kb <= 0 or args.max_context_kb <= 0:
        sys.stderr.write("错误：体积阈值必须为正数。\n")
        return 2

    res = validate_context(
        ws,
        max_glossary_bytes=int(args.max_glossary_kb * 1024),
        max_context_bytes=int(args.max_context_kb * 1024),
    )
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        status_s = "✅ 体检通过" if res["ok"] else f"❌ 体检失败（{len(res['errors'])} 项）"
        print(f"## 项目知识层体检 (context)：{status_s}")
        g_s = f"{res['glossary_bytes']} B" if res["glossary_bytes"] is not None else "无"
        print(f"- 工作区：`{res['workspace']}`｜`glossary.md`：{g_s}｜`.agent/context/`：{res['context_count']} 份")
        for err in res["errors"]:
            print(f"- ❌ {err}")
        for warn in res["warnings"]:
            print(f"- ⚠️ {warn}")
        for info in res["infos"]:
            print(f"- ℹ️ {info}")
    return 0 if res["ok"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="zengbh-mode v3 确定性门禁（spec / diff / parity / context）")
    sub = parser.add_subparsers(dest="command", required=True)

    p_spec = sub.add_parser("spec", help="校验定稿/上线清单结构、未决词与提测/上线证据门禁")
    p_spec.add_argument("file", help="定稿或上线清单 Markdown 路径")
    p_spec.add_argument("--type", choices=("auto", "spec", "checklist"), default="auto", help="文档类型")
    p_spec.add_argument("--workspace", default=None, help="可选：绑定仓库路径，校验提测/上线测例 commit=<sha> 后源码是否变更")
    p_spec.add_argument("--json", action="store_true", help="输出 JSON 格式")
    p_spec.set_defaults(func=cmd_spec)

    p_diff = sub.add_parser("diff", help="扫描新增行坏味道、定稿越界、高危信号并联动 quality_gate_cmd")
    p_diff.add_argument("--workspace", default=".", help="目标仓库路径")
    p_diff.add_argument("--base", default=None, help="基准分支或提交")
    p_diff.add_argument("--spec", default=None, help="定稿路径（用于越界校验与风险继承）")
    p_diff.add_argument("--quick", action="store_true", help="轻量热修通道准入校验：命中高危或源码超上限时退出 1 提示升级")
    p_diff.add_argument("--quick-max-files", type=int, default=QUICK_MAX_SRC_FILES, help="--quick 允许改动的非测试源码文件数上限（默认 3）")
    p_diff.add_argument("--staged", action="store_true", help="只扫暂存区新增行的静态告警（供 git pre-commit 调用，命中退出 1）")
    p_diff.add_argument("--json", action="store_true", help="输出 JSON 格式")
    p_diff.set_defaults(func=cmd_diff)

    p_par = sub.add_parser("parity", help="用 git patch-id 核对跨分支补丁一致性并分拣提交")
    p_par.add_argument("--workspace", default=".", help="目标仓库路径")
    p_par.add_argument("--base", required=True, help="基线分支/提交")
    p_par.add_argument("--source", required=True, help="源分支（个人分支）")
    p_par.add_argument("--target", required=True, help="目标分支（需求/发布分支）")
    p_par.add_argument("--test", default=None, help="可选：测试分支（与 target 相同时自动去重）")
    p_par.add_argument("--json", action="store_true", help="输出 JSON 格式")
    p_par.set_defaults(func=cmd_parity)

    p_ctx = sub.add_parser("context", help="体检 AGENTS.md、.agent/glossary.md 与 .agent/context/ 体积、引用、凭据与冲突")
    p_ctx.add_argument("--workspace", default=".", help="目标仓库或目录路径")
    p_ctx.add_argument("--max-glossary-kb", type=float, default=8.0, help="glossary.md 硬上限（KB，默认 8）")
    p_ctx.add_argument("--max-context-kb", type=float, default=12.0, help="context/*.md 单文件告警阈值（KB，默认 12）")
    p_ctx.add_argument("--json", action="store_true", help="输出 JSON 格式")
    p_ctx.set_defaults(func=cmd_context)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
