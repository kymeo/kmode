#!/usr/bin/env python3
"""zengbh-mode 审查预检脚本：零配置硬扫 Git 改动、读取 profile 强制 TDD 范围与高危静态模式（仅标准库）。"""

from __future__ import annotations

import argparse
import bisect
import json
import re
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

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import zkit  # noqa: E402

DEFAULT_FILE_LIMIT = 800
DEFAULT_NEW_FILE_LIMIT = 500
DEFAULT_GROWTH_LIMIT = 50

DOC_OR_DATA_EXTS = {
    ".md", ".mdx", ".txt", ".csv", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".ico",
    ".lock", ".strings", ".stringsdict", ".html",
}
CONFIG_OR_DEP_NAMES = {
    "pom.xml", "build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts",
    "package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock",
    "pyproject.toml", "requirements.txt", "go.mod", "cargo.toml",
    "dockerfile", "docker-compose.yml", "docker-compose.yaml",
}
SHARED_CORE_SEGMENTS = {"framework", "gateway", "dependencies", "common", "shared", "core-common", "pkg"}
SQL_PATH_HINTS = ("migration", "migrations", "flyway", "liquibase", "ddl", "schema")
TEST_PATH_HINTS = ("/test/", "/tests/", "/__tests__/", "/spec/")

RISK_TAG_RE = re.compile(r"[\[【]\s*(高|中|低|high|medium|med|low)\s*[\]】]", re.IGNORECASE)
BACKTICK_RE = re.compile(r"`([^`\n]+)`")
FILE_TOKEN_RE = re.compile(
    r"([A-Za-z0-9_./\\-]+\.(?:java|kt|scala|ts|tsx|js|jsx|py|go|rs|rb|php|cs|swift|xml|sql|yml|yaml|properties|vue|json|toml))"
)
SYMBOL_TOKEN_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9]{3,}(?:Controller|Service|ServiceImpl|Manager|Mapper|Dao|Repository|Handler|Listener|Job|Task|Client|Facade|Interceptor|Filter|Aspect|Config|Converter|Helper|Util|Utils|DTO|VO|BO|DO|PO|Entity|Enum|Worker|Store|Router|Middleware))\b"
)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

# 增量新增行确定性高危静态扫描规则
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


def parse_tdd_keywords(raw: str) -> list[str]:
    if not raw or (raw.startswith("<") and raw.endswith(">")):
        return []
    parts = re.split(r"[,，;；、\s]+", raw.strip())
    return [p.strip().lower() for p in parts if len(p.strip()) >= 2]


def parse_spec_changes(spec_path: Path) -> list[dict[str, Any]]:
    """从定稿「改动清单」与「Deltas」区块提取改动风险等级与目标文件/符号标识（跳过围栏代码块）。"""
    if not spec_path.is_file():
        return []
    lines = spec_path.read_text(encoding="utf-8", errors="replace").splitlines()
    in_section = False
    section_level = 0
    fence: tuple[str, int] | None = None
    entries: list[dict[str, Any]] = []

    for line in lines:
        is_fence_line, fence = zkit.update_fence_state(line, fence)
        if is_fence_line or fence is not None:
            continue
        stripped = line.strip()
        m = HEADING_RE.match(stripped)
        if m:
            level = len(m.group(1))
            title = m.group(2).strip()
            if in_section and level <= section_level:
                in_section = False
            if not in_section and ("改动清单" in title or "deltas" in title.lower()):
                in_section = True
                section_level = level
            continue
        if not in_section:
            continue
        if not stripped or stripped.startswith(("（", "(", "<!--", ">")):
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

        tokens: set[str] = set()
        for bt in BACKTICK_RE.findall(stripped):
            bt_clean = bt.strip().replace("\\", "/").split("#", 1)[0]
            if "/" in bt_clean or "." in bt_clean or len(bt_clean) >= 4:
                tokens.add(bt_clean)
        for ft in FILE_TOKEN_RE.findall(stripped):
            tokens.add(ft.replace("\\", "/"))
        for ct in SYMBOL_TOKEN_RE.findall(stripped):
            tokens.add(ct)

        if tokens or risk:
            entries.append({"risk": risk, "tokens": sorted(tokens), "raw": stripped})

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


def collect_diff_files(repo: Path, base: str | None) -> tuple[str, list[str], dict[str, dict[str, Any]]]:
    """采集改动文件集合、diff 参数（供增量静态扫描复用）、变更状态与增删行数。"""
    files: dict[str, dict[str, Any]] = {}

    def merge_name_status(diff_args: list[str]) -> None:
        code, out, _ = zkit.run_git(repo, ["diff", "--name-status", "--find-renames", *diff_args])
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
        code, out, _ = zkit.run_git(repo, ["diff", "--numstat", "--find-renames", *diff_args])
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
        code, out, _ = zkit.run_git(repo, ["ls-files", "--others", "--exclude-standard"])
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

    if base:
        c_mb, mb, _ = zkit.run_git(repo, ["merge-base", base, "HEAD"])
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
            code, _, _ = zkit.run_git(repo, ["rev-parse", "--verify", "HEAD~1"])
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
    """提取本次新增/修改行 (行号, 内容)，避免对存量老代码产生噪音。"""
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

    code, out, _ = zkit.run_git(repo, ["diff", "-U0", "--no-color", *diff_args, "--", path])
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
    """按 snake_case / camelCase 拆分变量词元，覆盖 Java/Python/Go 声明且避免 percent 等误报。"""
    for regex in FLOAT_DECL_RES:
        for m in regex.finditer(line):
            words = {w.lower() for w in IDENT_WORD_RE.findall(m.group(1))}
            if words & MONEY_WORDS:
                return True
    return False


def find_empty_catches(added_lines: list[tuple[int, str]], is_sql_mapper: bool) -> list[int]:
    """按连续新增行块扫描单行与跨行空 catch / except: pass，避免把非连续 hunk 拼在一起误报。"""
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
    """提取行内/整行注释起始位置与文本（跳过引号内字符串，避免正则或示例字面量误报）。"""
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
        elif ch == "`" and not in_dq and not in_sq:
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

    # 1. Java @SuppressWarnings(...)
    if "@SuppressWarnings" in _strip_quoted_strings(code_part):
        m_sw = SUPPRESS_ANNOTATION_RE.search(line)
        if m_sw:
            arg = m_sw.group(1)
            if re.search(r"""['"]all['"]""", arg, re.IGNORECASE):
                return True, "全局 @SuppressWarnings(\"all\") 压制；请移除并修根因，或收敛到具体规则码"
            return False, f"新增 @SuppressWarnings({arg.strip()})"

    if not comment:
        return None

    # 2. JS/TS: @ts-nocheck / @ts-ignore / @ts-expect-error / eslint-disable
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

    # 3. Python: # noqa / # type: ignore / # pylint: disable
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

    # 4. Java Checkstyle / Sonar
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

    # 5. Go //nolint
    m_go = re.match(r"^nolint\b(.*)$", comment)
    if m_go:
        rest = m_go.group(1).strip()
        if not rest.startswith(":") or not rest[1:].split()[0:1]:
            return True, "裸 //nolint 全局压制；请收敛到具体 linter（如 //nolint:errcheck // 原因）"
        return False, f"新增 //nolint{rest}"

    return None


def scan_added_hazards(
    rel_path: str,
    added_lines: list[tuple[int, str]],
    test_file: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    findings: list[dict[str, Any]] = []
    suppressions: list[dict[str, Any]] = []
    lower = rel_path.lower()
    is_sql_mapper = lower.endswith(("mapper.xml", ".sql"))

    for ln_no, line in added_lines:
        if DEBUG_TAG_RE.search(line):
            findings.append({"rule": "DEBUG_TAG", "path": rel_path, "line": ln_no, "detail": "残留 [DEBUG-*] 调试日志"})
        secret_hit = False
        sm = HARDCODED_SECRET_RE.search(line)
        if sm:
            val_low = sm.group(1).lower()
            if not any(h in val_low for h in SECRET_SAFE_HINTS) and not val_low.startswith(("${", "$")):
                findings.append({"rule": "HARDCODED_SECRET", "path": rel_path, "line": ln_no, "detail": "疑似硬编码密钥/密码"})
                secret_hit = True
        if not secret_hit:
            hm = HIGH_CONF_SECRET_RE.search(line)
            if hm:
                tok_low = hm.group(0).lower()
                if not any(h in tok_low for h in TOKEN_SAFE_HINTS):
                    findings.append({"rule": "HARDCODED_SECRET", "path": rel_path, "line": ln_no, "detail": "命中高置信私钥/Token 前缀"})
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

    if not test_file:
        for ln_no in find_empty_catches(added_lines, is_sql_mapper):
            findings.append({"rule": "EMPTY_CATCH", "path": rel_path, "line": ln_no, "detail": "空 catch / except: pass 吞异常"})

    findings.sort(key=lambda x: (x["line"], x["rule"]))
    suppressions.sort(key=lambda x: x["line"])
    return findings, suppressions


def classify_file(
    repo: Path,
    diff_args: list[str],
    rec: dict[str, Any],
    spec_entries: list[dict[str, Any]],
    tdd_keywords: list[str],
    file_limit: int,
    new_file_limit: int,
    growth_limit: int,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    path = rec["path"].replace("\\", "/")
    status, added, deleted = rec["status"], rec["added"], rec["deleted"]
    net = added - deleted
    lower = path.lower()
    name = Path(lower).name
    segments = set(lower.split("/"))
    reasons: list[str] = []

    full = repo / path
    total_lines = 0
    doc_file = is_doc_or_data(path)
    test_file = is_test_file(path)

    if status != "D" and full.is_file() and not doc_file:
        try:
            total_lines = len(full.read_text(encoding="utf-8", errors="replace").splitlines())
        except OSError:
            total_lines = 0

    # 1. 客观高危信号
    if name.endswith("mapper.xml") or lower.endswith(".sql") or any(h in lower for h in SQL_PATH_HINTS):
        reasons.append("SQL/Mapper变更")
    if name in CONFIG_OR_DEP_NAMES or (name.startswith("application") and name.endswith((".yml", ".yaml", ".properties"))):
        reasons.append("配置/依赖变更")
    if segments & SHARED_CORE_SEGMENTS:
        reasons.append("公共底座目录")
    if status == "D" and not doc_file:
        reasons.append("已删除文件(查残留引用)")
    if not doc_file and not test_file:
        if status == "A" and total_lines > new_file_limit:
            reasons.append(f"新建大文件({total_lines}行>{new_file_limit})")
        elif status != "A" and total_lines > file_limit and net > growth_limit:
            reasons.append(f"文件膨胀({total_lines}行,净增+{net})")
        hit_kw = next((kw for kw in tdd_keywords if kw in lower), None)
        if hit_kw:
            reasons.append(f"命中强制TDD范围({hit_kw})")

    # 2. 增量静态高危扫描
    static_findings: list[dict[str, Any]] = []
    suppressions: list[dict[str, Any]] = []
    if not doc_file:
        added_lines = get_added_lines(repo, diff_args, rec)
        static_findings, suppressions = scan_added_hazards(path, added_lines, test_file)
        if static_findings:
            rules = sorted({f["rule"] for f in static_findings})
            reasons.append(f"静态告警({','.join(rules)})")

    # 3. 对照定稿改动清单
    spec_matched = None
    spec_risk = None
    if spec_entries:
        spec_matched, spec_risk = match_spec_entry(path, spec_entries)
        if not spec_matched and not test_file and not doc_file:
            reasons.insert(0, "越界(未在定稿清单)")

    # 4. 综合定档（唯一真相）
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
        "total_lines": total_lines,
        "risk": risk,
        "reasons": reasons,
        "spec_matched": spec_matched,
        "is_test": test_file,
    }
    return item, static_findings, suppressions


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"## 审查预检报告（{report['scope']}）",
        f"- 仓库：`{report['repo']}`",
        f"- Profile：`{report['profile_path'] or '未配置'}`｜强制 TDD 关键词：{', '.join(report['tdd_keywords']) or '无'}",
    ]
    if report["spec"]:
        lines.append(f"- 对照定稿：`{report['spec']}`（解析到 {report['spec_entry_count']} 条清单项）")
    else:
        lines.append("- 对照定稿：未提供（按 profile 与客观高危特征分级）")

    for w in report["warnings"]:
        lines.append(f"- ⚠️ {w}")

    c = report["summary"]
    lines.append(f"- 改动总计：{c['total']} 个文件（高风险/越界 {c['HIGH']}｜中风险 {c['MEDIUM']}｜低风险 {c['LOW']}）｜静态告警：{len(report['static_findings'])} 处")
    lines.append(f"- **唯一执行档位**：**{report['recommended_tier']}**")
    lines.append("")

    if report["static_findings"]:
        lines.append("### 静态高危告警（需优先清零）")
        for f in report["static_findings"]:
            lines.append(f"- `[{f['rule']}]` `{f['path']}:{f['line']}` — {f['detail']}")
        lines.append("")

    if report.get("suppressions"):
        lines.append("### 新增静态检查压制（已收敛规则，不阻断 --strict，请顺手核对理由）")
        for s in report["suppressions"]:
            lines.append(f"- `{s['path']}:{s['line']}` — {s['detail']}")
        lines.append("")

    for lvl, title in (
        ("HIGH", "高风险 / 越界（必精读 + 必读 backend-hazards.md + 按需交第二顾问）"),
        ("MEDIUM", "中风险（主控按 6 类挡上线标准快查）"),
        ("LOW", "低风险（扫 diff 摘要即可）"),
    ):
        bucket = [f for f in report["files"] if f["risk"] == lvl]
        lines.append(f"### {title} ({len(bucket)})")
        if not bucket:
            lines.append("- 无")
        else:
            for item in bucket:
                tags = "、".join(item["reasons"])
                lines.append(f"- `[{item['status']}]` `{item['path']}` (+{item['added']}/-{item['deleted']}) — {tags}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="zengbh-mode 零配置代码审查预检脚本")
    parser.add_argument("--workspace", default=".", help="目标仓库路径")
    parser.add_argument("--base", default=None, help="基准分支或提交（如 origin/main）")
    parser.add_argument("--spec", default=None, help="定稿 Markdown 路径（用于越界校验与风险继承）")
    parser.add_argument("--profile", default=None, help="显式指定 profile 路径（默认自动回溯 worktree 主仓并兼容旧文件名）")
    parser.add_argument("--file-limit", type=int, default=DEFAULT_FILE_LIMIT, help="既有代码文件行数告警阈值")
    parser.add_argument("--new-file-limit", type=int, default=DEFAULT_NEW_FILE_LIMIT, help="新建代码文件行数告警阈值")
    parser.add_argument("--growth-limit", type=int, default=DEFAULT_GROWTH_LIMIT, help="既有大文件单次净增告警阈值")
    parser.add_argument("--strict", action="store_true", help="命中静态高危告警时返回退出码 1")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    args = parser.parse_args()

    try:
        repo, main_repo, _ = zkit.resolve_git_dirs(Path(args.workspace).resolve())
    except RuntimeError as exc:
        sys.stderr.write(f"错误：{exc}\n")
        return 1

    warnings: list[str] = []
    if args.profile:
        profile_path = Path(args.profile).resolve()
        is_legacy = profile_path.name == zkit.PROFILE_LEGACY
        if not profile_path.is_file():
            profile_path = None
            warnings.append(f"指定的 profile 不存在：{args.profile}")
    else:
        profile_path, is_legacy, _ = zkit.locate_profile(repo, main_repo)

    tdd_keywords: list[str] = []
    if profile_path:
        kv = zkit.parse_profile_kv(profile_path.read_text(encoding="utf-8", errors="replace"))
        tdd_keywords = parse_tdd_keywords(kv.get("mandatory_tdd_paths", ""))
        if is_legacy:
            warnings.append("兼容模式：当前读取旧档案 `zengbh-profile.md`，建议重命名为 `.agent/profile.md`。")

    spec_path = Path(args.spec).resolve() if args.spec else None
    spec_entries: list[dict[str, Any]] = []
    if spec_path:
        if not spec_path.is_file():
            warnings.append(f"指定的定稿不存在：{spec_path}（已跳过越界校验）。")
        else:
            spec_entries = parse_spec_changes(spec_path)
            if not spec_entries:
                warnings.append(f"定稿未解析出改动清单条目：{spec_path}（越界校验未生效）。")
    scope_label, diff_args, raw_files = collect_diff_files(repo, args.base)

    classified: list[dict[str, Any]] = []
    all_findings: list[dict[str, Any]] = []
    all_suppressions: list[dict[str, Any]] = []
    for _, rec in sorted(raw_files.items()):
        item, findings, sups = classify_file(
            repo, diff_args, rec, spec_entries, tdd_keywords,
            args.file_limit, args.new_file_limit, args.growth_limit,
        )
        classified.append(item)
        all_findings.extend(findings)
        all_suppressions.extend(sups)

    tdd_hit_files = [
        x["path"] for x in classified
        if any(r.startswith("命中强制TDD范围(") for r in x["reasons"])
    ]
    if tdd_hit_files and not any(x["is_test"] for x in classified):
        preview = "、".join(f"`{p}`" for p in tdd_hit_files[:5])
        extra = f" 等 {len(tdd_hit_files)} 个文件" if len(tdd_hit_files) > 5 else ""
        warnings.append(
            f"命中强制 TDD 范围（{preview}{extra}），但本次改动未包含任何测试文件；请补齐测试或在交付中说明缺 Seam 原因。"
        )

    counts = {
        "total": len(classified),
        "HIGH": sum(1 for x in classified if x["risk"] == "HIGH"),
        "MEDIUM": sum(1 for x in classified if x["risk"] == "MEDIUM"),
        "LOW": sum(1 for x in classified if x["risk"] == "LOW"),
    }

    if counts["total"] == 0:
        tier = "无待审改动"
    elif counts["HIGH"] > 0:
        tier = "深度审查"
    elif counts["MEDIUM"] > 0:
        tier = "标准快审"
    else:
        tier = "轻量快审"

    report = {
        "repo": str(repo),
        "profile_path": str(profile_path) if profile_path else None,
        "tdd_keywords": tdd_keywords,
        "scope": scope_label,
        "spec": str(spec_path) if spec_path else None,
        "spec_entry_count": len(spec_entries),
        "summary": counts,
        "recommended_tier": tier,
        "static_findings": all_findings,
        "suppressions": all_suppressions,
        "files": classified,
        "warnings": warnings,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(report))

    if args.strict and all_findings:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
