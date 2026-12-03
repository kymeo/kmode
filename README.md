<p align="center">
  <img src="assets/readme/en/hero.gif" alt="zengbh-mode — Manual-only, project-decoupled engineering workflow plugin for Claude Code and Antigravity" width="100%" />
</p>

<p align="center">
  <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a>
  &nbsp;&nbsp;|&nbsp;&nbsp;
  <a href="#architecture">Architecture</a> · <a href="#workflow-map">Workflow</a> · <a href="#quick-start">Quick Start</a> · <a href="#skill-catalog">Skills</a>
</p>

---

**zengbh-mode** is a manual-only, project-decoupled engineering workflow kit for **Claude Code** (and **Antigravity** via file-based skill routing). It replaces bloated always-on prompts with **13 focused stage skills** loaded strictly on demand—keeping personal rules, private repository facts, and reusable workflow standards cleanly separated.

- **Zero surprise triggers** — Every skill sets `disable-model-invocation: true`, eliminating unsolicited auto-triggers and context bloat.
- **Status-driven routing** — Call `/zengbh-mode <spec-or-task>` once; the router reads your spec's status line and loads only the matching stage file.
- **Safe to open-source** — Repo-specific branches, CI/CD, and databases live in `.agent/zengbh-profile.md` inside each project, never inside this plugin.

## Architecture

<p align="center">
  <img src="assets/readme/en/architecture.svg" alt="Strict 3-layer separation: Global Rules, Project Profile, and Portable Skill Kit" width="100%" />
</p>

| Layer | Location | Responsibility | Scope |
| --- | --- | --- | --- |
| **01 · Global Rules** | `CLAUDE.md` / `GEMINI.md` | Persona, communication style, universal safety redlines | Personal (cross-repo) |
| **02 · Project Profile** | `<repo>/.agent/zengbh-profile.md` | Branches, CI/CD, databases, environment facts (git worktree-aware) | Private per repo |
| **03 · Portable Skill Kit** | `zengbh-mode` (this repo) | 100% generic engineering stages and quality bars | Open-source & reusable |

## Workflow Map

<p align="center">
  <img src="assets/readme/en/workflow.svg" alt="13 stage skills organized into Core Delivery Pipeline, Specialist Modules, and Methodology Foundations" width="100%" />
</p>

### Dual Entry Modes

1. **Single router (recommended)** — `/zengbh-mode <spec-or-task>`
   Reads the spec's first-line status (`方案已定稿` → `开发中` → `待提测` → `已提测` → `待上线` → `已上线`) or task intent, then loads only the single matching `SKILL.md`.
2. **Direct stage command** — `/zengbh-mode:<stage>`
   Jump straight into any stage without routing overhead.

## Quick Start

### 1. Install the plugin

**Option A — Marketplace install (recommended for most users)**

```bash
/plugin marketplace add zeng-bohan/zengbh-mode
/plugin install zengbh-mode@zengbh-mode
```

**Option B — Local live-editing (recommended for personal maintenance)**

Link this repository into `~/.claude/skills/zengbh-mode` so edits to any `SKILL.md` hot-reload immediately:

```powershell
# Windows (PowerShell)
New-Item -ItemType Junction -Path "$env:USERPROFILE\.claude\skills\zengbh-mode" -Target "path\to\zengbh-mode"
```

```bash
# macOS / Linux
ln -s /path/to/zengbh-mode ~/.claude/skills/zengbh-mode
```

### 2. Add a project profile to your repo

Copy [`docs/project-profile.example.md`](docs/project-profile.example.md) into your target repository:

```bash
mkdir -p .agent
cp path/to/zengbh-mode/docs/project-profile.example.md .agent/zengbh-profile.md
```

Fill in your repo's branch conventions, test commands, and environments. In git worktrees, `zengbh-mode` automatically resolves `.agent/zengbh-profile.md` from the main repository root.

## Skill Catalog

### Core Delivery Pipeline

| Command | Stage | What it does |
| --- | --- | --- |
| `/zengbh-mode:plan` | Planning | Read PRD/context, stress-test boundaries, produce an executable 9-part spec with second-opinion review |
| `/zengbh-mode:build` | Implementation | Branch from spec, vertical-slice TDD, run tests, multi-angle self-review + second-opinion audit, push |
| `/zengbh-mode:test` | QA & Staging | Merge to test branch, verify deployment, execute checklist, optional API doc handoff (`api_doc_handoff`), and smoke tests |
| `/zengbh-mode:release` | Production | Triage commit diffs, generate release & rollback checklists, run read-only post-release verification |

### Specialist Modules

| Command | Focus | What it does |
| --- | --- | --- |
| `/zengbh-mode:review` | Code Review | Zero-config preflight (`review_preflight.py`) + evidence-backed code review & pre-release gating |
| `/zengbh-mode:debug` | Troubleshooting | Systematic root-cause loop: reproduce, hypothesize, verify—no surface patches |
| `/zengbh-mode:data` | Data Integrity | 8 iron rules for ratios, retention, conversion, revenue estimates, and formal reporting |
| `/zengbh-mode:retro` | Retrospective | Distill root causes from complex releases or incidents into concise project rules |
| `/zengbh-mode:govern` | Workspace Governance | Audit workspace hygiene, 4-layer doc lifecycle, and agent rule drift |

### Methodology Foundations

| Command | Focus | What it does |
| --- | --- | --- |
| `/zengbh-mode:grill` | Spec Stress-Test | Walk the decision tree round by round until zero hidden assumptions remain |
| `/zengbh-mode:design` | Boundary Design | Deep modules, seams, and testability vocabulary (`DEEPENING.md`, `DESIGN-IT-TWICE.md`) |
| `/zengbh-mode:tdd` | Test-Driven Dev | Vertical-slice red-green cycles testing public seams instead of implementation details |
| `/zengbh-mode:agent-docs` | Skill Authoring | Write and trim concise `SKILL.md`, rules, and context docs for AI agents |

## License

MIT. See [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE) for third-party attributions.
<sub>Static SVG source for the hero is preserved at <a href="assets/readme/en/hero.svg">assets/readme/en/hero.svg</a>.</sub>
