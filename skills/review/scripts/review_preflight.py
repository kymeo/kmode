#!/usr/bin/env python3
"""zengbh-mode 审查预检脚本：零配置硬扫 Git 改动，结合定稿与客观高危特征自动划分高/中/低风险（仅依赖 Python 3.10+ 标准库）。"""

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

DEFAULT_FILE_LIMIT = 800
DEFAULT_NEW_FILE_LIMIT = 500
DEFAULT_GROWTH_LIMIT = 50

DOC_OR_DATA_EXTS = {
    ".md", ".mdx", ".txt", ".csv", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".ico",
    ".lock", ".strings", ".stringsdict",
}
CONFIG_OR_DEP_NAMES = {
    "pom.xml", "build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts",
    "package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock",
    "dockerfile", "docker-compose.yml", "docker-compose.yaml",
}
SHARED_CORE_SEGMENTS = {"framework", "gateway", "dependencies", "common", "shared", "core-common"}
SQL_PATH_HINTS = ("migration", "migrations", "flyway", "liquibase", "ddl", "schema")
TEST_PATH_HINTS = ("/test/", "/tests/", "/__tests__/", "/spec/")

RISK_TAG_RE = re.compile(r"[\[【]\s*(高|中|低|high|medium|med|low)\s*[\]】]", re.IGNORECASE)
BACKTICK_RE = re.compile(r"`([^`\n]+)`")
FILE_TOKEN_RE = re.compile(r"([A-Za-z0-9_./\\-]+\.(?:java|kt|ts|tsx|js|jsx|py|go|xml|sql|yml|yaml|properties|vue|json))")
CLASS_TOKEN_RE = re.compile(r"\b([A-Z][A-Za-z0-9]{3,}(?:Controller|Service|ServiceImpl|Manager|Mapper|Dao|Repository|Handler|Listener|Job|Task|Client|Facade|Interceptor|Filter|Aspect|Config|Converter|Helper|Util|Utils|DTO|VO|BO|DO|PO|Entity|Enum))\b")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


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


def parse_spec_changes(spec_path: Path) -> list[dict[str, Any]]:
    """从定稿第 4 块（改动清单）提取每条改动的风险等级与目标文件/类标识。"""
    if not spec_path.is_file():
        return []
    lines = spec_path.read_text(encoding="utf-8", errors="replace").splitlines()
    in_section = False
    section_level = 0
    entries: list[dict[str, Any]] = []

    for line in lines:
        m = HEADING_RE.match(line.strip())
        if m:
            level = len(m.group(1))
            title = m.group(2).strip()
            if in_section and level <= section_level:
                break
            if not in_section and ("改动清单" in title or title.startswith("4.")):
                in_section = True
                section_level = level
            continue
        if not in_section:
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("（") or stripped.startswith("("):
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
            bt_clean = bt.strip().replace("\\", "/")
            if "/" in bt_clean or "." in bt_clean or len(bt_clean) >= 4:
                tokens.add(bt_clean)
        for ft in FILE_TOKEN_RE.findall(stripped):
            tokens.add(ft.replace("\\", "/"))
        for ct in CLASS_TOKEN_RE.findall(stripped):
            tokens.add(ct)

        if tokens or risk:
            entries.append({"risk": risk, "tokens": sorted(tokens), "raw": stripped})

    return entries


def match_spec_entry(rel_path: str, spec_entries: list[dict[str, Any]]) -> tuple[bool, str | None]:
    norm = rel_path.replace("\\", "/")
    norm_lower = norm.lower()
    name = Path(norm).name
    stem = Path(norm).stem
    stem_lower = stem.lower()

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


def collect_diff_files(repo: Path, base: str | None) -> tuple[str, dict[str, dict[str, Any]]]:
    """采集改动文件集合、变更状态与增删行数。"""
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
                path = parts[2]
                st = status[0]
            elif len(parts) >= 2:
                path = parts[1]
                st = status[0]
            else:
                continue
            files.setdefault(path, {"path": path, "status": st, "added": 0, "deleted": 0})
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
            rec = files.setdefault(path, {"path": path, "status": "M", "added": 0, "deleted": 0})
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
            files.setdefault(p, {"path": p, "status": "A", "added": added, "deleted": 0})

    if base:
        scope_label = f"{base}...HEAD + 工作区"
        merge_name_status([base])
        merge_numstat([base])
        add_untracked()
    else:
        scope_label = "当前工作区与暂存区"
        merge_name_status(["HEAD"])
        merge_numstat(["HEAD"])
        add_untracked()
        if not files:
            code, _, _ = run_git(repo, ["rev-parse", "--verify", "HEAD~1"])
            if code == 0:
                scope_label = "工作区干净，自动回退采集最近一次提交 (HEAD~1..HEAD)"
                merge_name_status(["HEAD~1", "HEAD"])
                merge_numstat(["HEAD~1", "HEAD"])

    return scope_label, files


def is_test_file(rel_path: str) -> bool:
    norm = "/" + rel_path.replace("\\", "/").lower()
    name = Path(norm).name
    if any(h in norm for h in TEST_PATH_HINTS):
        return True
    if name.endswith(("test.java", "tests.java", "it.java", ".test.ts", ".spec.ts", ".test.js", ".spec.js")) or name.startswith("test_"):
        return True
    return False


def is_doc_or_data(rel_path: str) -> bool:
    return Path(rel_path).suffix.lower() in DOC_OR_DATA_EXTS


def classify_file(
    repo: Path,
    rec: dict[str, Any],
    spec_entries: list[dict[str, Any]],
    file_limit: int,
    new_file_limit: int,
    growth_limit: int,
) -> dict[str, Any]:
    path = rec["path"].replace("\\", "/")
    status = rec["status"]
    added = rec["added"]
    deleted = rec["deleted"]
    net = added - deleted
    lower = path.lower()
    name = Path(lower).name
    segments = set(lower.split("/"))
    reasons: list[str] = []
    risk = "MEDIUM"

    full = repo / path
    total_lines = 0
    if status != "D" and full.is_file() and not is_doc_or_data(path):
        try:
            total_lines = len(full.read_text(encoding="utf-8", errors="replace").splitlines())
        except OSError:
            total_lines = 0

    test_file = is_test_file(path)
    doc_file = is_doc_or_data(path)

    # 1. 客观高危信号（零配置自动生效）
    if name.endswith("mapper.xml") or lower.endswith(".sql") or any(h in lower for h in SQL_PATH_HINTS):
        reasons.append("SQL/Mapper变更")
    if name in CONFIG_OR_DEP_NAMES or (name.startswith("application") and name.endswith((".yml", ".yaml", ".properties"))):
        reasons.append("配置/依赖变更")
    if segments & SHARED_CORE_SEGMENTS:
        reasons.append("公共底座目录")
    if status == "D":
        reasons.append("已删除文件(查残留引用)")
    if not doc_file and not test_file:
        if status == "A" and total_lines > new_file_limit:
            reasons.append(f"新建大文件({total_lines}行>{new_file_limit})")
        elif status != "A" and total_lines > file_limit and net > growth_limit:
            reasons.append(f"文件膨胀({total_lines}行,净增+{net})")

    # 2. 对照定稿改动清单
    spec_matched = None
    spec_risk = None
    if spec_entries:
        spec_matched, spec_risk = match_spec_entry(path, spec_entries)
        if not spec_matched and not test_file and not doc_file:
            reasons.insert(0, "越界(未在定稿清单)")

    # 3. 综合定档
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
        if spec_risk == "MEDIUM":
            reasons.append("定稿标[中]")
        else:
            reasons.append("常规业务代码")

    return {
        "path": path,
        "status": status,
        "added": added,
        "deleted": deleted,
        "total_lines": total_lines,
        "risk": risk,
        "reasons": reasons,
        "spec_matched": spec_matched,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"## 审查预检报告（{report['scope']}）")
    lines.append(f"- 仓库：`{report['repo']}`")
    if report["spec"]:
        lines.append(f"- 对照定稿：`{report['spec']}`（解析到 {report['spec_entry_count']} 条清单项）")
    else:
        lines.append("- 对照定稿：未提供（按客观高危特征自动分级）")

    counts = report["summary"]
    lines.append(
        f"- 改动总计：{counts['total']} 个文件（高风险/越界 {counts['HIGH']}｜中风险 {counts['MEDIUM']}｜低风险 {counts['LOW']}）"
    )
    lines.append(f"- **建议审查档位**：**{report['recommended_tier']}**")
    lines.append("")

    for lvl, title, advice in (
        ("HIGH", "高风险 / 越界（必精读 + 喂第二顾问交叉审查）", "无"),
        ("MEDIUM", "中风险（主控按 6 类挡上线标准快查）", "无"),
        ("LOW", "低风险（扫 diff 摘要即可，不喂第二顾问）", "无"),
    ):
        bucket = [f for f in report["files"] if f["risk"] == lvl]
        lines.append(f"### {title} ({len(bucket)})")
        if not bucket:
            lines.append(f"- {advice}")
        else:
            for item in bucket:
                tags = "、".join(item["reasons"])
                delta = f"+{item['added']}/-{item['deleted']}"
                lines.append(f"- `[{item['status']}]` `{item['path']}` ({delta}) — {tags}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="zengbh-mode 零配置代码审查预检脚本")
    parser.add_argument("--workspace", default=".", help="目标仓库路径")
    parser.add_argument("--base", default=None, help="基准分支或提交（如 origin/main）")
    parser.add_argument("--spec", default=None, help="定稿 Markdown 路径（用于越界校验与风险继承）")
    parser.add_argument("--file-limit", type=int, default=DEFAULT_FILE_LIMIT, help="既有代码文件行数告警阈值")
    parser.add_argument("--new-file-limit", type=int, default=DEFAULT_NEW_FILE_LIMIT, help="新建代码文件行数告警阈值")
    parser.add_argument("--growth-limit", type=int, default=DEFAULT_GROWTH_LIMIT, help="既有大文件单次净增告警阈值")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    args = parser.parse_args()

    try:
        repo = resolve_repo_root(Path(args.workspace).resolve())
    except RuntimeError as exc:
        sys.stderr.write(f"错误：{exc}\n")
        return 1

    spec_path = Path(args.spec).resolve() if args.spec else None
    spec_entries = parse_spec_changes(spec_path) if spec_path else []
    scope_label, raw_files = collect_diff_files(repo, args.base)

    classified = [
        classify_file(repo, rec, spec_entries, args.file_limit, args.new_file_limit, args.growth_limit)
        for _, rec in sorted(raw_files.items())
    ]

    counts = {
        "total": len(classified),
        "HIGH": sum(1 for x in classified if x["risk"] == "HIGH"),
        "MEDIUM": sum(1 for x in classified if x["risk"] == "MEDIUM"),
        "LOW": sum(1 for x in classified if x["risk"] == "LOW"),
    }

    if counts["total"] == 0:
        tier = "无待审改动"
    elif counts["HIGH"] > 0:
        tier = "深度审查（主控精读 + 全套审查积木 + 第二顾问仅审高风险/越界文件）"
    elif counts["MEDIUM"] > 0:
        tier = "标准快审（主控按 6 类挡上线标准审查，免调第二顾问）"
    else:
        tier = "轻量快审（核对 diff 摘要即可，免调第二顾问）"

    report = {
        "repo": str(repo),
        "scope": scope_label,
        "spec": str(spec_path) if spec_path else None,
        "spec_entry_count": len(spec_entries),
        "summary": counts,
        "recommended_tier": tier,
        "files": classified,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
