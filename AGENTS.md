# Repository Guidelines

## Project Structure & Module Organization
This repository is a Specify template workspace, not an application codebase yet.

- `.specify/`: workflow assets
- `.specify/scripts/powershell/`: automation scripts for feature setup and validation
- `.specify/templates/`: templates for `spec.md`, `plan.md`, `tasks.md`, and related docs
- `.specify/memory/constitution.md`: project constitution (currently template content)
- `.codex/prompts/`: prompt files for `/speckit.*` workflows
- `specs/<###-feature-name>/`: generated feature workspaces (created by scripts)

Example feature directory: `specs/001-user-auth/` with `spec.md`, `plan.md`, `tasks.md`, and optional support docs.

## Build, Test, and Development Commands
Use PowerShell from repository root:

- `pwsh .specify/scripts/powershell/create-new-feature.ps1 "Add user authentication"`: creates a numbered feature branch/directory.
- `pwsh .specify/scripts/powershell/setup-plan.ps1`: initializes `plan.md` for the current feature.
- `pwsh .specify/scripts/powershell/check-prerequisites.ps1 -Json`: validates required docs for planning.
- `pwsh .specify/scripts/powershell/check-prerequisites.ps1 -Json -RequireTasks -IncludeTasks`: validates implementation readiness.
- `pwsh .specify/scripts/powershell/update-agent-context.ps1 -AgentType codex`: refreshes agent guidance from `plan.md`.

No project build/test command exists yet; define language-specific commands in each feature plan before implementation.

## Coding Style & Naming Conventions
- Use 4-space indentation in PowerShell and Markdown-friendly line wrapping.
- Prefer kebab-case for feature names (`user-auth`, `api-rate-limit`).
- Feature branches/directories should match `###-short-name` (example: `002-billing-export`).
- Keep templates and scripts ASCII unless file content already requires Unicode.

## Testing Guidelines
- Treat `check-prerequisites.ps1` as the minimum quality gate before implementation.
- When implementation code is introduced, place tests in a dedicated `tests/` folder (or language-standard location) and document the exact test command in `specs/<feature>/plan.md`.
- Keep test names descriptive and behavior-focused (example: `auth_login_rejects_invalid_token`).

## Commit & Pull Request Guidelines
Git history currently contains a single template import commit (`Initial commit from Specify template`), so conventions are lightweight:

- Write short, imperative commit subjects (example: `Add plan template validation`).
- Keep commits focused on one feature or workflow step.
- PRs should include: purpose, changed paths, linked issue/feature ID, and sample command output for script changes.
