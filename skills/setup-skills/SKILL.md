---
name: setup-skills
description: "Configure this repo for the engineering skills: set up its issue tracker, triage label vocabulary, and domain doc layout. Run once before first use of the other engineering skills."
disable-model-invocation: true
---

# Setup Skills

Scaffolds the per-repo config the engineering skills assume: issue tracker, triage labels, domain doc layout. Two scripts do the work; you only confirm choices with the user.

Run both from the repo being configured. Standard library only.

## Process

### 1. Dry run

```bash
python3 <skill-dir>/apply.py --dry-run
```

This explores the current repo ([explore.py](./explore.py), also runnable alone with `--json`) and prints the recommended setup: tracker, labels on/off, layout, files to write, and the `## Agent skills` block. Don't read the repo yourself or reproduce the report; show the user the output.

### 2. Confirm

Ask one combined question: "Apply this setup?" Raise a point only where the output shows it branches:

- **Tracker**: the recommendation follows the git remote (GitHub, else local markdown). If no remote fits, offer GitHub / GitLab / local / other. GitLab and other need a one-paragraph workflow description from the user (`--tracker-description`). GitHub/GitLab need a reachable repo: if the user picks one with no matching remote, get the URL and run `git remote add origin <url>` first.
- **Labels**: always written to `docs/agents/triage-labels.md`. Default is the five canonical names; ask only if the user's tracker already uses other names (`--label needs-triage=bug:triage`).
- **Layout**: single-context unless several bounded contexts were detected (heuristic, so verify the `contexts:` line of the output). The detected layout applies without a flag; pass `--layout single|multi` only to override it.
- **Legacy files**: if `CONTEXT*.md` files are reported, offer `--rename-legacy`.
- **Agent file**: `AGENTS.md` is preferred when it exists (else `CLAUDE.md`); `CLAUDE.md` should reference it. If both exist and the output shows a WARNING that `CLAUDE.md` doesn't reference `AGENTS.md`, point it out and offer to add an `@AGENTS.md` line. If neither exists, ask which to create (`--agent-file`).

### 3. Apply

```bash
python3 <skill-dir>/apply.py [flags from step 2] [--create-labels] [--rename-legacy]
```

On GitHub/GitLab the output says which labels already exist on the tracker; add `--create-labels` only when it lists missing ones (it creates just those). Existing `docs/agents/*.md` are skipped unless `--force`; edits to `CLAUDE.md` / `AGENTS.md` replace only the `## Agent skills` section.

### 4. Done

Tell the user it's done and that `docs/agents/*.md` can be edited directly. Re-run only to switch trackers or start over (`--force`).
