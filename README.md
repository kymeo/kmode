# zengbh-mode

A manual-only, project-decoupled engineering workflow plugin for Claude Code (and Antigravity via file-based skill routing).

## Design Principles

1. **Strict 3-layer separation**:
   - **Global rules (`CLAUDE.md` / `GEMINI.md`)**: persona, communication style, general safety redlines.
   - **Project profile (`.agent/zengbh-profile.md`)**: repo-specific branches, CI/CD, databases, and environment facts (kept private inside each repo).
   - **Portable skill kit (`zengbh-mode`)**: 100% generic workflow stages and quality standards — safe to open-source and reuse across projects.
2. **Manual-only invocation (`disable-model-invocation: true`)**: zero surprise auto-triggers and zero context bloat.
3. **Dual entry modes**:
   - Single router: `/zengbh-mode <spec-or-task>` loads only the matching stage file on demand.
   - Direct stage commands: `/zengbh-mode:plan`, `/zengbh-mode:build`, `/zengbh-mode:test`, `/zengbh-mode:release`, `/zengbh-mode:review`, `/zengbh-mode:debug`, `/zengbh-mode:data`, `/zengbh-mode:retro`, `/zengbh-mode:tdd`, `/zengbh-mode:grill`, `/zengbh-mode:design`, `/zengbh-mode:agent-docs`.

## Installation

### Option 1: Local live-editing (Skills-directory plugin, recommended for personal maintenance)

Create a directory junction / symlink from this repo into `~/.claude/skills/zengbh-mode`:

```powershell
New-Item -ItemType Junction -Path "$env:USERPROFILE\.claude\skills\zengbh-mode" -Target "path\to\zengbh-mode"
```

Changes to any `SKILL.md` take effect immediately with hot reload.

### Option 2: Marketplace install

```bash
/plugin marketplace add zeng-bohan/zengbh-mode
/plugin install zengbh-mode@zengbh-mode
```

## Project Setup

Copy `docs/project-profile.example.md` to `<your-repo>/.agent/zengbh-profile.md` and fill in your project's branches, test commands, and environments.

## License

MIT. See [LICENSE](LICENSE) and [NOTICE](NOTICE) for third-party attributions.
