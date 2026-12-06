<p align="center">
  <img src="./assets/readme/en/hero.svg" width="100%" alt="zengbh-mode v2.0.0 — Lean, deterministic AI engineering workflow kit with 10 manual skills, 4 stdlib Python gates, and 60.4% smaller runtime context" />
</p>

<p align="center">
  <a href="README.md">简体中文</a> · <strong>English</strong>
  &nbsp;&nbsp;|&nbsp;&nbsp;
  <a href="#measured-impact">Impact</a> · <a href="#architecture">Architecture</a> · <a href="#workflow--skills">Workflow</a> · <a href="#quick-start">Quick Start</a> · <a href="#verify-locally">Verify</a>
</p>

---

**zengbh-mode** is a **lean, deterministic-first, manual-only** AI engineering workflow kit for **Claude Code, Codex, and Gemini CLI** (native Windows PowerShell 7 & Unix). Core rule: **anything enforceable by code, types, lint, tests, or scripts never stays as prose.**

- **Zero surprise triggers** — All 10 skills set `disable-model-invocation: true` plus `agents/openai.yaml` (`allow_implicit_invocation: false` for Codex), loading only one requested stage at a time.
- **Exit-code enforcement** — 4 zero-dependency Python 3.10+ stdlib scripts handle init, context resolution, section-aware validation, preflight scanning, and global/workspace governance.
- **Zero repo pollution** — `zkit.py init` idempotently registers `.agent/` in the main repository's `.git/info/exclude`, working across every `git worktree` without editing `.gitignore`.

## Measured Impact

<p align="center">
  <img src="./assets/readme/en/proof.svg" width="100%" alt="Active runtime payload comparison between v1.0.0 (73,783 B) and v2.0.0 (29,216 B), a 60.4% reduction with 2,001 B average per stage" />
</p>

Measured in LF-normalized UTF-8 bytes and enforced in CI across Ubuntu and Windows by `scripts/lint_kit.py`:

- **60.4% smaller total payload** — Active `skills/ + references/` dropped from `73,783 B` (v1, 13 skills) to `29,216 B` (`20,009 B` across 10 `SKILL.md` + `1,744 B` across 2 templates + `7,463 B` across 4 on-demand references).
- **`2,001 B` average per stage** — Calling one stage loads only its matching skill (`2.7%` of v1's total); heavy checklists (locks, idempotency, transactions, TDD) live under `references/` and load strictly on trigger.
- **`0 B` runtime tax for gates** — All 4 Python scripts run out-of-band in the shell and ship with 30 stdlib unit tests.

## Architecture

<p align="center">
  <img src="./assets/readme/en/architecture.svg" width="100%" alt="Three-layer decoupled architecture (Global Style, Repo Local, Portable Kit) paired with the dual-exit learning loop via inbox.md and /zengbh-mode:meta" />
</p>

| Layer | Location | Responsibility | Templates |
| :--- | :--- | :--- | :--- |
| **01 · Global Style** | User `CLAUDE.md` / `GEMINI.md` / `AGENTS.md` | Tone & layout only (`≤ 1.6 KB`); zero workflow steps or scripts | [global-style.example.md](templates/global-style.example.md) |
| **02 · Repo Local** | `<repo>/.agent/{profile,glossary,inbox}.md` | Env settings, glossary (`≤ 8 KB`, auto-inlined by `context`), and correction queue via `info/exclude` | [project-profile.example.md](templates/project-profile.example.md), [glossary.example.md](templates/glossary.example.md) |
| **03 · Portable Kit** | `zengbh-mode` (this repo) | 10 on-demand skills + 4 `references/` + 4 stdlib Python scripts | [java-archunit-checkstyle.md](templates/gates/java-archunit-checkstyle.md), [ts-py-lint-gates.md](templates/gates/ts-py-lint-gates.md) |

> **Dual human / AI output**: AI handoff specs use dense KV headers, file anchors, and append-only `## Deltas`. High-risk plans or complex retros optionally emit offline single-file HTML reviews via [report-viewer.template.html](templates/report-viewer.template.html) (`≤ 2 KB`, inline SVG only, zero JS).

## Workflow & Skills

<p align="center">
  <img src="./assets/readme/en/workflow.svg" width="100%" alt="Status-driven pipeline: /zengbh-mode reads spec line 1 via zkit.py context and loads plan, build, review, test, release, or standalone debug, data, meta, govern" />
</p>

### 10 Manual Stage Skills

| Command | Role | Core Responsibility |
| :--- | :--- | :--- |
| `/zengbh-mode` | Router | Runs `zkit.py context`, checks spec line 1 or arguments, loads only 1 matching skill |
| `/zengbh-mode:plan` | Planning | Fact-check first, block/non-block question triage, validated spec + optional offline SVG HTML |
| `/zengbh-mode:build` | Coding | Branch per `branch_strategy`, vertical-slice TDD on `mandatory_tdd_paths`, tests & gates |
| `/zengbh-mode:review` | Review | Mandatory `review_preflight.py --strict` tiering; loads `backend-hazards.md` on `HIGH` |
| `/zengbh-mode:test` | QA | Isolated test-branch merge, build/startup check, optional `api_doc_handoff`, smoke logs in `## Deltas` |
| `/zengbh-mode:release` | Release | Feature-branch merge, commit triage, prod read-only check & validated checklist, post-release check |
| `/zengbh-mode:debug` | Debugging | Redact secrets first, require reproducible red loop before editing, 3–5 falsifiable hypotheses |
| `/zengbh-mode:data` | Optional | 8 evidence & metric-definition rules for analytics, retention, and revenue estimates |
| `/zengbh-mode:meta` | Dual-Exit | Drains `.agent/inbox.md`: promote to tests/lint first (`0 B` tax), else trim-then-add `glossary.md` |
| `/zengbh-mode:govern` | Governance | Read-only audit (`--scope all\|global\|docs\|board`): global style/mounts (backup before edit), `.agent/` isolation, L0–L3 docs, branch board |

### 4 Zero-Dependency Scripts

| Script | Responsibility |
| :--- | :--- |
| `scripts/zkit.py` | `init` (`.agent/` + `.git/info/exclude`), `context` (worktree-aware summary + inlined non-template `glossary.md`), `validate` (nested-fence-aware; blocks TBD/pending in core sections while allowing `## 非阻塞待确认` and inline code `` `TODO` ``), `parity` (`git patch-id --stable` cross-branch cherry-pick verification & mine-vs-others commit triage) |
| `scripts/review_preflight.py` | True `git merge-base` diff, scope-creep check across `## 改动清单` + `## Deltas` (warns on missing/empty `--spec`), `mandatory_tdd_paths` tiering + zero-test warning, and 6 incremental static scans (`[DEBUG-`, MyBatis `${}` skipping SQL `--` comments, hardcoded secrets & private-key/token prefixes, bare/blanket lint suppressions `LINT_SUPPRESS`, multiline empty `catch`/`except: pass`, token-aware float money) |
| `scripts/audit_workspace.py` | `--scope global` (usable outside Git repos: style files `≤ 1.6 KB`, workflow-bleed, duplicate/v1/bad-link mounts) + private-layer health + L0–L3 doc lifecycle + branch/worktree board (distinguishes 0-commit empty branches from merged branches; splits tracked `wip` edits from untracked `scratch` files) |
| `scripts/lint_kit.py` | Self-check gate: `≤ 4` scripts, LF-normalized byte budgets, required files, forbidden patterns & local path leaks, dead links, 10-skill frontmatter + Codex `agents/openai.yaml` & profile key consistency |

## Quick Start

### 1. Install

- **Claude Code (Marketplace)**:
  ```bash
  /plugin marketplace add zeng-bohan/zengbh-mode
  /plugin install zengbh-mode@zengbh-mode
  ```
- **Claude Code (local full-directory debugging)**:
  ```powershell
  git clone https://github.com/zeng-bohan/zengbh-mode.git "<KIT>"
  claude --plugin-dir "<KIT>"
  ```
- **Codex / Gemini CLI (full clone, invoke by absolute path)**:
  Clone the full `<KIT>` repository and reference `<KIT>/skills/zengbh-mode/SKILL.md` (or `<KIT>/skills/<stage>/SKILL.md`) by absolute path in your prompt.

> Do not symlink `skills/zengbh-mode` alone into a skills folder—doing so breaks `../plan`, `../../references`, and `<KIT>` resolution. Resolve `<KIT>` to the kit's absolute root path (or `${CLAUDE_PLUGIN_ROOT}`) when running scripts.

### 2. Initialize a Target Repository

```powershell
# 1) Create .agent/ in the main repo and register it in .git/info/exclude
python "<KIT>/scripts/zkit.py" init --workspace "<repo-path>"

# 2) Optional: inspect global style files and kit mounts (no Git repo required)
python "<KIT>/scripts/audit_workspace.py" --scope global
```

Fill in `.agent/profile.md` as needed (optional slots: `advisor_cmd`, `worker_cmd`, `quality_gate_cmd`, `api_doc_handoff`, `branch_strategy`), then invoke `/zengbh-mode <spec-or-task>`.

> **v1 compatibility**: Legacy `.agent/zengbh-profile.md` is still detected and read automatically by `zkit.py`, `review_preflight.py`, and `audit_workspace.py` with a non-destructive migration warning.

## Verify Locally

```powershell
python -B scripts/lint_kit.py
python -B -m unittest discover -s tests -v
```

<details>
<summary>Expand: MVP Ablation Protocol (preventing rule placebos)</summary>

Run blinded, isolated worktree trials from the same clean commit (3 runs × 4 backend tasks, median score):

- **Group A**: Global style + full `zengbh-mode` (10 skills + 4 refs + 4 scripts)
- **Group B**: Global style + [alignment-protocol.md](references/alignment-protocol.md) only
- **Group C**: Global style only (0 skills, 0 protocols, 0 scripts)

**Pre-registered prune rules**: ① Require `Median(A) - Median(C) ≥ +12` and `Median(A) - Median(B) ≥ +6` (100-pt rubric: 60 objective diff/hidden tests + 40 alignment); ② delete any file unread across 3 consecutive target tasks; ③ recurring failures (`≥ 2×`) must become scripts/lint/tests—never extra prose.

**Blinding & contamination controls**: ① Exclude `eval/test/judge/experiment/rubric/score/compare/benchmark` from candidate-visible dirs, branch names, and prompts; ② audit raw transcripts to confirm actual file reads and flag cross-arm reads of `git log` or sibling branches; ③ cross-vendor judge grades stripped diffs only (no branch names, SHAs, or agent notes), swapping A/B order across two passes (flips count as ties) and checking verbosity bias; ④ include 1 simple negative-control task to detect over-engineering.

</details>

---

See [docs/authoring-guide.md](docs/authoring-guide.md) for contributor guidelines · [LICENSE](LICENSE) and [NOTICE](NOTICE) for licensing.
