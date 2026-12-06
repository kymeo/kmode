#!/usr/bin/env python3
"""zengbh-mode 本仓库自检门禁：字节预算、必备文件、脚本上限、私有硬编码/绝对路径、死链、Skill 元数据与配置键一致性。"""

from __future__ import annotations

import argparse
import json
import re
import sys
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

MAX_SCRIPTS = 4
EXPECTED_SKILLS = {
    "zengbh-mode", "plan", "build", "test", "release",
    "review", "debug", "data", "meta", "govern",
}

BYTE_BUDGETS: dict[str, int] = {
    "templates/global-style.example.md": 1200,
    "templates/project-profile.example.md": 2400,
    "templates/glossary.example.md": 1200,
    "templates/report-viewer.template.html": 2048,
    "templates/gates/java-archunit-checkstyle.md": 2500,
    "templates/gates/ts-py-lint-gates.md": 2500,
    "references/alignment-protocol.md": 1600,
    "references/backend-hazards.md": 3500,
    "references/deep-module.md": 1400,
    "references/tdd-loop.md": 1400,
    "skills/zengbh-mode/SKILL.md": 1500,
    "skills/plan/SKILL.md": 2400,
    "skills/plan/spec-template.md": 1200,
    "skills/build/SKILL.md": 2200,
    "skills/test/SKILL.md": 1800,
    "skills/release/SKILL.md": 1700,
    "skills/release/checklist-template.md": 800,
    "skills/review/SKILL.md": 2400,
    "skills/debug/SKILL.md": 2600,
    "skills/data/SKILL.md": 2000,
    "skills/meta/SKILL.md": 1800,
    "skills/govern/SKILL.md": 2200,
    "docs/authoring-guide.md": 2500,
}

# 开源污染与私有硬编码黑名单（字符串 -> 允许例外的文件相对路径集合）
FORBIDDEN_PATTERNS: dict[str, set[str]] = {
    "mcode-worker": set(),
    "agy-ask": set(),
    "~/.agents/": set(),
    "~/.claude/bin": set(),
    "~/.claude/logs/dbx-queries": set(),
    "python ../../scripts/": set(),
    "python ../": set(),
    "writing-for-agents": {"NOTICE"},
    "GLOSSARY.md": set(),
    "zengbh-profile.md": {
        "scripts/zkit.py",
        "scripts/audit_workspace.py",
        "scripts/review_preflight.py",
        "README.md",
        "README.en.md",
    },
}

# 本机用户目录绝对路径泄漏检查
FORBIDDEN_PATH_RES: list[tuple[str, re.Pattern[str]]] = [
    ("Windows 用户目录绝对路径", re.compile(r"[A-Za-z]:[/\\]Users[/\\]", re.IGNORECASE)),
    ("macOS 用户目录绝对路径", re.compile(r"(?<![A-Za-z0-9_])/Users/[A-Za-z0-9._-]+")),
    ("Linux 用户目录绝对路径", re.compile(r"(?<![A-Za-z0-9_])/home/[A-Za-z0-9._-]+")),
]

MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)")
PROFILE_KEY_DEF_RE = re.compile(r"^\s*[-*]\s+`([a-z][a-z0-9_]*)`\s*[:：]")
# 识别 skills/ 中引用的 profile 键：1) `profile.<key>` 显式写法；2) 配置语义后缀反引号键
EXPLICIT_PROFILE_REF_RE = re.compile(r"`profile\.([a-z][a-z0-9_]*)`")
SUFFIX_PROFILE_REF_RE = re.compile(
    r"`([a-z][a-z0-9_]*_(?:cmd|dir|paths|strategy|prefix|rule|env|note|handoff|source|owner|branches))`"
)
FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)


def collect_scripts(root: Path) -> list[str]:
    found: list[str] = []
    for base in (root / "scripts", root / "skills"):
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if not p.is_file():
                continue
            if p.suffix.lower() in (".py", ".sh", ".ps1"):
                found.append(p.relative_to(root).as_posix())
    return found


def lf_byte_size(path: Path) -> int:
    """按 LF 归一化后的 UTF-8 字节数计费，避免不同环境 core.autocrlf 引起波动。"""
    return len(path.read_bytes().replace(b"\r\n", b"\n"))


def check_budgets(root: Path, phase1: bool) -> tuple[list[str], list[dict[str, Any]]]:
    errors: list[str] = []
    stats: list[dict[str, Any]] = []
    for rel, limit in sorted(BYTE_BUDGETS.items()):
        p = root / rel
        if not p.is_file():
            if not phase1:
                errors.append(f"缺少必备文件：{rel}")
            continue
        size = lf_byte_size(p)
        ok = size <= limit
        stats.append({"path": rel, "bytes": size, "limit": limit, "ok": ok})
        if not ok:
            errors.append(f"字节超预算：{rel} 实际 {size} B > 上限 {limit} B（超 {size - limit} B）")
    return errors, stats


def check_forbidden(root: Path) -> list[str]:
    errors: list[str] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if rel.startswith((".git/", "assets/", "tests/", "LICENSES/")) or rel == "scripts/lint_kit.py":
            continue
        if p.suffix.lower() not in (".md", ".py", ".json", ".html", ".txt", ".yml", ".yaml"):
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        for idx, line in enumerate(text.splitlines(), 1):
            for pat, allowlist in FORBIDDEN_PATTERNS.items():
                if pat in line and rel not in allowlist:
                    errors.append(f"命中禁词 `{pat}`：{rel}:{idx}")
            for label, regex in FORBIDDEN_PATH_RES:
                if regex.search(line):
                    errors.append(f"命中{label}泄漏：{rel}:{idx}")
    return errors


def check_md_links(root: Path, phase1: bool) -> list[str]:
    errors: list[str] = []
    for p in sorted(root.rglob("*.md")):
        rel = p.relative_to(root).as_posix()
        if rel.startswith((".git/", "tests/")):
            continue
        in_fence = False
        for idx, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if line.lstrip().startswith(("```", "~~~")):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for raw in MD_LINK_RE.findall(line):
                target = raw.strip().strip("<>")
                if not target or target.startswith(("#", "http://", "https://", "mailto:", "file://")):
                    continue
                clean = unquote(target.split("#", 1)[0])
                if not clean:
                    continue
                resolved = (p.parent / clean).resolve()
                alt = (root / clean.lstrip("/")).resolve()
                if not resolved.exists() and not alt.exists():
                    if phase1 and (clean.startswith("../skills/") or "skills/" in clean):
                        continue
                    errors.append(f"Markdown 死链：{rel}:{idx} -> `{target}`")
    return errors


def has_codex_explicit_only(path: Path) -> bool:
    """校验 Codex agents/openai.yaml 是否声明 policy.allow_implicit_invocation: false。"""
    if not path.is_file():
        return False
    in_policy = False
    child_indent: int | None = None
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        leading = line[: len(line) - len(line.lstrip())]
        if "\t" in leading:
            return False
        indent = len(leading)
        stripped = line.strip()
        if indent == 0:
            in_policy = stripped == "policy:"
            child_indent = None
            continue
        if in_policy:
            if child_indent is None:
                child_indent = indent
            if indent == child_indent and re.match(r"^allow_implicit_invocation:\s*false$", stripped):
                return True
    return False


def check_skills_and_profile_keys(root: Path, phase1: bool) -> list[str]:
    errors: list[str] = []
    tpl = root / "templates" / "project-profile.example.md"
    defined_keys: set[str] = set()
    if tpl.is_file():
        for line in tpl.read_text(encoding="utf-8", errors="replace").splitlines():
            m = PROFILE_KEY_DEF_RE.match(line)
            if m:
                defined_keys.add(m.group(1))
    else:
        errors.append("缺少模板文件：templates/project-profile.example.md")

    skills_dir = root / "skills"
    found_skills: set[str] = set()
    if skills_dir.is_dir():
        for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
            sname = skill_md.parent.name
            found_skills.add(sname)
            text = skill_md.read_text(encoding="utf-8", errors="replace")
            fm = FRONTMATTER_RE.match(text)
            if not fm:
                errors.append(f"缺少 YAML frontmatter：{skill_md.relative_to(root).as_posix()}")
                continue
            body = fm.group(1)
            if not re.search(rf"^name:\s*{re.escape(sname)}\s*$", body, re.MULTILINE):
                errors.append(f"frontmatter name 与目录名不匹配：{sname}")
            if not re.search(r"^description:\s*.+$", body, re.MULTILINE):
                errors.append(f"frontmatter 缺少 description：{sname}")
            if not re.search(r"^disable-model-invocation:\s*true\s*$", body, re.MULTILINE):
                errors.append(f"frontmatter 缺少 disable-model-invocation: true：{sname}")
            openai_yaml = skill_md.parent / "agents" / "openai.yaml"
            if not openai_yaml.is_file():
                errors.append(
                    f"缺少 Codex 显式触发配置：skills/{sname}/agents/openai.yaml"
                    "（请写入 policy.allow_implicit_invocation: false）"
                )
            elif not has_codex_explicit_only(openai_yaml):
                errors.append(
                    f"Codex 显式触发配置无效：skills/{sname}/agents/openai.yaml"
                    "（须包含 policy.allow_implicit_invocation: false）"
                )

        # 扫描 skills/**/*.md 引用的所有 profile 配置键，校验 100% 在模板中有定义
        if defined_keys:
            for md in sorted(skills_dir.rglob("*.md")):
                rel = md.relative_to(root).as_posix()
                in_fence = False
                for idx, line in enumerate(md.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if line.lstrip().startswith(("```", "~~~")):
                        in_fence = not in_fence
                        continue
                    if in_fence:
                        continue
                    refs = set(EXPLICIT_PROFILE_REF_RE.findall(line)) | set(SUFFIX_PROFILE_REF_RE.findall(line))
                    for key in sorted(refs):
                        if key not in defined_keys:
                            errors.append(
                                f"未定义的 profile 配置键 `{key}`：{rel}:{idx}（未在 templates/project-profile.example.md 登记）"
                            )

    if not phase1:
        missing = sorted(EXPECTED_SKILLS - found_skills)
        extra = sorted(found_skills - EXPECTED_SKILLS)
        if missing:
            errors.append(f"缺少预期 Skill（共应 10 个）：{', '.join(missing)}")
        if extra:
            errors.append(f"存在未登记 Skill：{', '.join(extra)}")

    required_profile_keys = {
        "base_branches", "branch_strategy", "personal_prefix", "test_cmd",
        "quality_gate_cmd", "mandatory_tdd_paths", "api_doc_handoff", "advisor_cmd", "worker_cmd",
    }
    missing_keys = sorted(required_profile_keys - defined_keys)
    if missing_keys:
        errors.append(f"project-profile.example.md 缺少必选配置键：{', '.join(missing_keys)}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="zengbh-mode 本仓库自检门禁脚本")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent.parent), help="仓库根目录")
    parser.add_argument("--phase1", action="store_true", help="第一批底座校验模式（跳过尚未落盘的必备文件与 10 个 Skill 完整性检查）")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    errors: list[str] = []
    warnings: list[str] = []

    scripts = collect_scripts(root)
    if len(scripts) > MAX_SCRIPTS:
        errors.append(f"脚本数超限：当前 {len(scripts)} 个 > 上限 {MAX_SCRIPTS} 个（{', '.join(scripts)}）")
    for s in scripts:
        if s.endswith(".sh"):
            warnings.append(f"检测到 shell 脚本 `{s}`，请确认 Windows PowerShell 7 兼容性。")

    budget_errs, budget_stats = check_budgets(root, args.phase1)
    errors.extend(budget_errs)
    errors.extend(check_forbidden(root))
    errors.extend(check_md_links(root, args.phase1))
    errors.extend(check_skills_and_profile_keys(root, args.phase1))

    report = {
        "root": str(root),
        "phase1": args.phase1,
        "ok": not errors,
        "script_count": len(scripts),
        "scripts": scripts,
        "budgets": budget_stats,
        "errors": errors,
        "warnings": warnings,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        status = "✅ 自检通过" if report["ok"] else f"❌ 自检失败（{len(errors)} 项）"
        print(f"## zengbh-mode 仓内门禁自检：{status}")
        print(f"- 脚本计数：{len(scripts)} / {MAX_SCRIPTS}（{', '.join(scripts) or '无'}）")
        print("- 字节预算检查：")
        for b in budget_stats:
            mark = "✅" if b["ok"] else "❌"
            print(f"  - {mark} `{b['path']}`: {b['bytes']} B / {b['limit']} B")
        for w in warnings:
            print(f"- ⚠️ {w}")
        for e in errors:
            print(f"- ❌ {e}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
