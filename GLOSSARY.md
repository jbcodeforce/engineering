# Engineering Skills

A collection of agent skills (slash commands and behaviors) loaded by AI Harness like pi.dev, Codex, Claude Code. Skills are organized into buckets and consumed by per-repo configuration emitted by `/setup-skills

## Language

**Issue tracker**:
The tool that hosts a repo's issues: GitHub Issues, a local `.scratch/` markdown convention, or similar. Skills like `to-tickets`, `to-spec`, and `triage` read from and write to it.

**Issue**:
A single tracked unit of work inside an **Issue tracker**: a bug, task, spec, or slice produced by `to-tickets`.

**Triage role**:
A canonical state-machine label applied to an **Issue** during triage (e.g. `needs-triage`, `ready-for-afk`). Each role maps to a real label string in the **Issue tracker** via `docs/agents/triage-labels.md`.

**Ralph loop**:
A loop that runs an agent against a target repository, one **Task** per **Iteration**, with state on disk, one commit per **Task**, verified by the repository's tests. Selection, bookkeeping, test runs, commits and the end condition are code; the model only implements the **Task**. Implemented in `src/ralph_loop_agno`.

**Iteration**:
One pass of the **Ralph loop** in **Building mode**: pick one **Task**, run a fresh agent with no chat history, run the tests, then commit or reset.

**Plan**:
`IMPLEMENTATION_PLAN.md` in the target repository: a prioritized markdown list of **Tasks**, each with a status (pending, done, blocked) and a failure count.

**Task**:
One line of the **Plan**: a unit of work small enough for one **Iteration**.

**Planning mode**:
**Ralph loop** mode that compares `specs/*.md` with the code and writes the **Plan**. The loop discards any other change.

**Building mode**:
**Ralph loop** mode that repeats **Iterations** on the highest-priority pending **Task** until none is pending and the tests pass, or the iteration cap is reached.

**Stop reason**:
Why a **Ralph loop** run ended, in the report. `planned`: the **Plan** was written. `complete`: no **Task** pending and the tests pass. `tests_failing`: no **Task** pending but the tests fail. `iteration_cap`: the iteration limit was reached. `interrupted`: the owner stopped the run; the worktree was reset. `planning_changed_code`: the model changed code in **Planning mode**; everything was discarded. `no_plan`: **Planning mode** produced no usable **Plan**.

**Worktree**:
The separate git worktree, on its own `ralph/<name>` branch, where the **Ralph loop** works so the owner's branch and working tree are never touched.

## Relationships

- An **Issue tracker** holds many **Issues**
- An **Issue** carries one **Triage role** at a time
- A **Plan** holds many **Tasks**; each **Iteration** works on exactly one **Task**
- A **Ralph loop** runs in one mode (**Planning mode** or **Building mode**) inside one **Worktree**

## Flagged ambiguities

- "backlog" was previously used to mean both the *tool* hosting issues and the *body of work* inside it. Resolved: the tool is the **Issue tracker**; "backlog" is no longer used as a domain term.
- "backlog backend" / "backlog manager". Resolved: collapsed into **Issue tracker**.
