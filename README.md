# Engineering Skills and Tools

The goal of this repository is to define software development practices that agents can use as skills and tools.

It is my own interpretation of [Matt Pocock's work](https://github.com/mattpocock/skills), Geoffrey Huntley's [Ralph Loop](https://ghuntley.com/ralph), and the [DeepSeek and Agno super agent](https://www.agno.com/blog/building-a-super-agent-part-1).

It should help non-software engineers use agents to code tools and applications for their own needs. It helps me to structure my own work using AI harnesses.

## Principles

* Humans set goals and manage outcomes, while the system manages agents.
* Following core principles from Frederick P. Brooks Jr.'s "The Mythical Man-Month", the human is the architect who decides what the system should do and how. The human shares the definition of the "how" with agents, and the agents do the code implementation, testing, deployment, configuration and simple documentation.
* Build around the MVP principle, knowing the first version will have flaws. Avoid building a complex system before iteration 2.
* Formalize specifications as markdown files, and formalize architecture and design decisions.
* Use git to track changes and features, and CI/CD to deploy.
* Always apply a clear separation of concerns to every module, interface and implementation.
* Apply test-driven development.
* Apply domain-driven design.
* There is no such thing as a perfect prompt.
* Do not use an excessive number of MCP servers and tools.

### From Matt Pocock's work

Matt's work is excellent, and I want to build on it, with one important difference: **anything that can be done with code or tools should be, to limit the context size of skills and reduce the impact of hallucinations**. This is hybrid AI: business rules are coded whenever they can be enforced by code.

I did not use all his skills. I ported some, shortened them, and added tools to automate whatever can be automated. The LLM does not have to figure out with basic tools what a script can do: the script does it and gives the result back to the LLM. Skills and tools are under `skills/`.

### [Ralph Loop core principles](https://ghuntley.com/ralph/)

The Ralph Loop is an autonomous AI software engineering methodology created by Australian engineer Geoffrey Huntley in mid-2025. The approach is to run a loop that repeatedly feeds a prompt to a coding agent until a project is complete. Last version of Claude Code, Bob are doing this loop. But this is interesting to study such implementation and adopt some of the principles:

* Do one thing per loop. Use the context window for a single activity, and keep it small.
* One git commit per task.
* State never lives in the chat history. The agent reads `PROMPT.md`, `AGENTS.md`, `specs/*.md` and `IMPLEMENTATION_PLAN.md` from disk, checks the current codebase and git state, executes the highest-priority task, updates the plan, and exits.
* Three phases, two prompts, one loop:
    * **Define requirements**: the human and the LLM collaborate to write specification files (`docs/specs/*.md`), broken down by Jobs to Be Done (JTBD).
    * **Planning mode**: the loop runs with a PLANNING prompt that performs a gap analysis between `docs/specs/` and the existing code, and outputs a prioritized `IMPLEMENTATION_PLAN.md` with zero code changes.
    * **Building mode**: the loop switches to a BUILDING prompt. It picks one task, implements it, runs verification, commits, and exits.
* Ensure quality with tools and tests.
* Add guardrails to the prompt only when necessary, and keep the prompt small.

#### Loop inside an AI harness

> study specs/00_spec.md

* Claude Code [delivers a plugin](https://github.com/anthropics/claude-plugins-official/blob/main/plugins/ralph-loop/README.md) to run the loop inside a session.
```
/ralph-loop "<prompt>" --max-iterations <n> --completion-promise "<text>"
```

With a generic feature prompt:
```sh
Implement feature X following TDD:
1. Write failing tests
2. Implement feature
3. Run tests
4. If any fail, debug and fix
5. Refactor if needed
6. Repeat until all green
7. Output: <promise>COMPLETE</promise>
```
#### Example of a loop

* A prompt to port one application from one technology to another:
```
Your job is to ... and maintain the repository.
You have access to the current <> repository and this folder: <old_repo>
Make a commit and push your changes after every single file edit.

Use the <new_repo>/.agent/plans directory as a scratchpad for your work. Store long term plans and todo lists there.

The original project was mostly tested by manually running the code. When porting, you will need to write end to end and unit tests for the project. But make sure to spend most of your time on the actual porting, not on the testing. A good heuristic is to spend 80% of your time on the actual porting, and 20% on the testing.
```

* The loop:
```sh
while :; do cat prompt.md | claude -p --dangerously-skip-permissions; done
```

#### My own loop tool

A Ralph loop with the Agno sdk and a local OpenAI-compatible LLM lives in [`src/ralph_loop_agno`](src/ralph_loop_agno). Configure `LLM_BASE_URL`, `LLM_MODEL` and `WORKSPACE_DIR` (environment or a dotenv file, `ML_ENV_FILE` to pick it), then:

```sh
uv run ralph planning --repo /path/to/target --branch demo   # writes IMPLEMENTATION_PLAN.md
uv run ralph building --repo /path/to/target --branch demo   # one commit per task, on ralph/demo
```

Options: `--max-iterations N` (default 20), `--max-failures N` (failures before a task is blocked, default 3) and `--skills-dir DIR` (skills offered to the model; default is this repository's `skills/`, which exists only in a source checkout or editable install).

* Work happens in a separate worktree on `ralph/<name>`; nothing is pushed or merged. A failed task leaves a clean worktree and no commit. Its failure count is kept in the worktree's git dir, so a rerun on the same branch resumes it.
* A task whose tests pass without any file change is already satisfied: it is marked done in a plan-only commit.
* Library use: `run_loop(...)` logs per-iteration progress on the `ralph_loop_agno` logger. The CLI configures it; a library caller runs `logging.basicConfig(level=logging.INFO)`.
* Confinement: the file tools are scoped to the worktree. The shell tool refuses `..`, `~`, `$`/backtick expansion, `git` and absolute paths outside the worktree. This is a guard, not a sandbox: a program the model runs (`python -c ...`) can still build a path at run time and reach anything your OS user can. Use an OS-level sandbox if you need more.

---

# How to use this repository

Skills live in [`skills/`](skills), one directory per skill, each with a `SKILL.md` that follows the [Agent Skills specification](https://agentskills.io/specification). Pi, IBM Bob and Claude Code all load that format, so the same skills work in all three. Only the folder each tool scans differs.

Clone the repository once, then either work inside it or link its skills into your tools.

```sh
git clone https://github.com/jbcodeforce/engineering.git
cd engineering
./scripts/list-skills.sh        # list the available skills
```

## Link the skills to your agent

The [`scripts/link-skills.sh`](scripts/link-skills.sh) bash script symlinks each skill directory into a target skills folder. Re-running it refreshes existing links, so `git pull` is enough to update your skills. It skips and reports any real directory that has the same name as a skill.

| Agent | Global (all projects) | Project only |
|---|---|---|
| [Pi](https://pi.dev) | `~/.agents/skills` | `.agents/skills` |
| IBM Bob | `~/.bob/skills` | `.bob/skills` |
| [Claude Code](https://claude.com/claude-code) | `~/.claude/skills` | `.claude/skills` |

```sh
./scripts/link-skills.sh ~/.agents/skills   # Pi
./scripts/link-skills.sh ~/.bob/skills      # IBM Bob
./scripts/link-skills.sh ~/.claude/skills   # Claude Code
```

To scope the skills to one project, pass that project's folder instead, for example `./scripts/link-skills.sh /path/to/my-app/.bob/skills`. If a global skill and a project skill share a name, Bob uses the project one. Pi keeps the first one it finds and warns.

## Invoke the skills

The skills in this repository can be used in the following AI harnesses:

* **Pi**: skills are advertised by name and description, and loaded when a task matches. Force one with `/skill:<name>`, and run `/reload` after changing a skill.
* **IBM Bob**: type `$` or `/skills` in Bob Shell to insert a skill reference. Bob IDE reads the same folders.
* **Claude Code**: Claude loads a skill when the task matches its description. Invoke one directly with `/<name>`.

Skills marked `disable-model-invocation` (`setup-skills`, `to-spec`, `to-tickets`, `implement`, `reverse-engineer-adr`, `triage`, `grill-with-docs`, `improve-codebase-architecture`) never run on their own: you must type the command yourself (`/to-spec ...`). An agent cannot start them, so the process below is human-driven: a prompt such as "run /setup-skills" sent to an agent fails, and the same text typed as the command works. The same holds for scripted or headless (`claude -p`) runs: begin the prompt with the command.

A Ralph Loop implementation with Agno, also leveraging these skills, will be added later.

## Configure a repository for the skills

Open the target git repository in your agent and run the `setup-skills` skill:

* `/skill:setup-skills` in Pi
* `$setup-skills` or `/skills` in Bob
* `/setup-skills` in Claude Code

It inspects the repository, then writes an `## Agent skills` block to `CLAUDE.md` or `AGENTS.md`, and detail files under `docs/agents/`, covering the issue tracker, triage labels and domain docs. The other skills read those files. See this repository [`GLOSSARY.md`](GLOSSARY.md) for the terms used.

### Recommended process

The process has two tracks that share the some steps. Use track A to understand an existing repository, and track B to build something new, whether it is a new feature in that repository or a new repository. Tracks A and B chain naturally: what you learn in A feeds the spec in B.

The human decides at every gate. Each step writes its result to disk (glossary, ADRs, spec, tickets), so no step depends on the chat history of the previous one. Start a fresh session for each step.

![](./docs/diagrams/process_flow.drawio.png)

#### Step 0: configure the repository (once)

Run `setup-skills` in the target repository, as described above. For a brand new repository, run `git init` and create the remote first, so the issue tracker can be detected.

**Gate**: `AGENTS.md` (or `CLAUDE.md`) has an `## Agent skills` block, and `docs/agents/` exists.

#### Track A: analyze an existing repository

The aim is to turn what the code does into written artifacts: a glossary, ADRs and a list of design problems. After this track, an agent working in the repository knows its vocabulary and constraints.

| Step | Skill | Prompt | Result |
|---|---|---|---|
| 1. Name the domain | `domain-modeling` | `using /domain-modeling, define the domains of this code base` | `GLOSSARY.md`, or one per context listed in `DOMAIN_MAP.md` |
| 2. Recover the decisions | `reverse-engineer-adr` | `Apply /reverse-engineer-adr on this repository` | ADRs in `docs/adr/NNNN-*.md` |
| 3. Find design problems | `codebase-design` | `using /codebase-design, survey this repository and propose deepening candidates` | A ranked list of shallow modules and candidate seams |

How each step works:

1. **Name the domain.** The agent reads the code, proposes terms, and challenges them with you. Fix wrong or ambiguous terms before moving on, because every later skill uses this vocabulary. Check the result without an agent using `domain.py show` and `domain.py lint` (see [Common human commands](#common-human-commands)). `domain-modeling` owns `GLOSSARY.md`, `DOMAIN_MAP.md` and per-context ADR folders.
2. **Recover the decisions.** `scan.py` gathers static evidence only (layout, lock-in dependencies, infrastructure, rationale comments, existing ADRs). The agent applies the ADR bar and writes only the decisions that are hard to reverse, surprising, and the result of a real trade-off. Review each ADR: the agent infers the *why*, and only you can confirm it.
3. **Find design problems.** `survey.py` ranks modules by statements per unit of interface, and lists pass-through functions, fan-in and I/O. The agent confirms each candidate by reading the code and proposes deeper modules. Keep the output as notes or as input for a spec. Do not refactor yet.

**Gate**: you can explain the repository using only the glossary and the ADRs, and you have a short list of changes worth making.

#### Track B: develop new code

Use this track for a new feature in an analyzed repository, or for a new repository. Always go through a spec: it is what the agents implement and what the review checks against.

| Step | Skill | Prompt | Result |
|---|---|---|---|
| 1. Brainstorm | `domain-modeling` `grill-with-docs` | `I want to implement a ... let's brainstorm on what could be some requirements` | Agreed requirements, new terms in `GLOSSARY.md`, and ADRs for decisions made |
| 2. Specify | `to-spec` | `using /to-spec create a spec for future implementation` | A spec published as an issue labeled `ready-for-agent` (or `needs-info` if questions remain) |
| 3. Break down | `to-tickets` | `/to-tickets <spec issue number>` | Tracer-bullet tickets with blocking edges, validated and published `ready-for-agent` |
| 4. Implement | `implement` | `/implement <spec issue number>` | One integration branch containing all tickets, built test-first `/tdd` and reviewed |
| 5. Review and merge | `code-review` | `/code-review since main` | Standards and spec findings, then a merged PR |

How each step works:

1. **Brainstorm.** You act as the architect: discuss the "what" and the "how" with the agent until the requirements and the main design choices are clear. On a new repository, this is where the first glossary and the first ADRs are written. Keep the first version small, as the MVP principle requires.
2. **Specify.** `to-spec` turns the conversation into a spec without interviewing you again. It lints the spec, files it in the issue tracker, and reports the assumptions to re-check. Read the spec and fix it before step 3: this is your main lever on the outcome.
3. **Break down.** `to-tickets` drafts vertical slices with their blocking edges, validates the graph (cycles, unknown blockers), shows you the breakdown to approve, then publishes one ticket per slice. `implement` reads those edges to decide what can run in parallel.
4. **Implement.** `implement` orchestrates subagents, each with a fresh context. It lists the tickets that are ready, starts one implementer per ticket in its own worktree, and each implementer uses `tdd` to build one vertical slice at a time, red then green, at the seams the spec names. Finished branches merge into one integration branch, and `code-review` runs on it before close-out. A draft PR is opened when the tracker closes work through PRs.
5. **Review and merge.** Read the PR and the two review reports (standards and spec). Run the application yourself. Merge, or open a new spec for what is missing.

**Gate**: the tests pass, the review reports are clean or accepted, and the glossary and ADRs match the code that was merged.

For a large project, repeat steps 1 to 5 per iteration. Do not start the next spec before the previous one is merged.

#### Rules of thumb

* Run one skill per session, and let the files carry the state.
* If a step goes wrong, fix the artifact (glossary, ADR, spec) and re-run the step. Do not argue with the agent in the chat.
* To make the agent follow a new rule on every run, add it to `AGENTS.md` or to the relevant skill. Use [`writing-for-agents`](skills/writing-for-agents/SKILL.md) to write it.
* Use the `tdd` and `codebase-design` skills directly for small changes and bug fixes, without going through a spec.

### Common human commands

* Review the existing code to build architecture decisions:
    * Prompt: `/reverse-engineer-adr on this repository`

* Brainstorm, then create a specification:
    * Prompt: `I want to implement a ... let's brainstorm on what could be some requirements, use /grill-with-docs to get better scope`
    * Prompt: `using /to-spec create a spec for future implementation`

* Define the domain of an application:
    * Prompt: `using /domain-modeling, define the domains of this code base`

* Get the current domain definitions of a repository:
    * Prompt: `using /domain-modeling, summarize the current domain language of this repo`
    * Or without an agent, from the root of the target repository. The script resolves the repository from the current directory, so point it at the linked skill:

```sh
python3 ~/.claude/skills/domain-modeling/domain.py show          # print the current terms, definitions and ADR titles
python3 ~/.claude/skills/domain-modeling/domain.py contexts      # where the glossaries and ADR folders are
python3 ~/.claude/skills/domain-modeling/domain.py lint          # check glossary and ADR structure
python3 ~/.claude/skills/domain-modeling/domain.py usage Order   # where a term and its _Avoid_ synonyms appear in the code
# Add a new domain in an existing repo
python3  ~/.claude/skills/domain-modeling/domain.py context add ralph-loop --dir ./src/ralph_loop_agno --description "The implementation of the Ralph Loop with Agno as a prototype, so it can use skills in this repo"
```

The definitions themselves are plain markdown: `GLOSSARY.md` at the repository root (or one per context listed in `DOMAIN_MAP.md`), and the decisions in `docs/adr/NNNN-*.md`. `show` prints them (pass term names to filter), `contexts` prints their paths, and `usage` with no term checks every defined term. Use `--json` on any command for machine-readable output. Replace `~/.claude/skills` with the folder you linked the skills into.

### Python tooling

Python code in this repository is managed by [uv](https://docs.astral.sh/uv/), with a single `.venv` at the repository root.

```sh
uv sync                                     # create or update .venv from uv.lock
uv add <package>                            # add a dependency
uv run skills/setup-skills/explore.py       # run a script in the environment
```

Do not use `pip` or create other virtual environments.

### Testing the skills

Tests live in [`tests/skills/`](tests/skills) and run with `uv run pytest` (about 25 seconds, no network, no model calls).

* **One file per skill** (`test_domain_modeling.py`, `test_tdd.py`, ...) tests that skill's scripts in isolation, the way an agent runs them: `python3 <skill-dir>/<script>` in a subprocess against a throwaway git repository. `test_structure.py` checks every skill: valid frontmatter, no `lint_skill.py` errors, scripts that still run on Python 3.9.
* **`tests/skills/paths/`** chains the scripts along the two recommended processes (marker `paths`): `test_track_a.py` (setup, domain, ADRs, survey) and `test_track_b.py` (spec, tickets, implement frontier, tdd loop, worktrees). Each step's output must be accepted by the next, for example the tickets `to-tickets` publishes must be what `implement.py frontier` reads.
* **What is not covered**: the model's judgement (which terms, which ADRs, how to slice tickets). The path tests play the agent by writing the files an agent would write. To re-check judgement after changing a skill, rerun the process on a real repository and log findings as in [`docs/validation/`](docs/validation).

When a skill misbehaves, add the failing case as a test first (the log entry's ID goes in the test's docstring), then fix the skill. Known gaps that are not fixed yet are written as `xfail(strict=True)` tests, so they turn red the moment they are fixed and the marker can be removed.

# Reference

Some skills are invoked automatically by agents when doing a task, while others are meant to be called by a human.

## Engineering

* [setup-skills](skills/setup-skills/SKILL.md): Configure a repository for the skills: issue tracker, triage labels and domain doc layout. Run once, by a human.
* [to-spec](skills/to-spec/SKILL.md): Turn the current conversation into a spec and publish it to the project issue tracker.
* [domain-modeling](skills/domain-modeling/SKILL.md): Build and sharpen a project's domain model: glossary (`GLOSSARY.md`) and ADRs, with `domain.py` to list contexts, lint and find term usage.
* [reverse-engineer-adr](skills/reverse-engineer-adr/SKILL.md): Recover ADRs from an existing codebase: `scan.py` gathers the static evidence (layout, lock-in dependencies, infrastructure, rationale comments, existing ADRs), the model applies the ADR bar, and `domain.py` creates and lints the files.
* [codebase-design](skills/codebase-design/SKILL.md): Deep-module vocabulary for designing interfaces, finding deepening candidates and placing seams, with `survey.py` to rank candidates.
* [tdd](skills/tdd/SKILL.md): Test-driven development, red then green, one slice at a time, with `tdd.py` running pytest, Maven or Gradle.
* [implement](skills/implement/SKILL.md): Implement a spec or a set of tickets on one integration branch with parallel subagents.
* [code-review](skills/code-review/SKILL.md): Review changes along two axes, coding standards and spec conformance, using parallel subagents.
* [triage](skills/triage/SKILL.md): Move issues and external PRs through the triage roles; `triage.py` builds the attention queue, applies roles and the AI disclaimer, keeps the `.out-of-scope/` base and lints agent briefs.
* [grilling](skills/grilling/SKILL.md): Interview the user in rounds over a design tree until nothing is left assumed.
* [grill-with-docs](skills/grill-with-docs/SKILL.md): `grilling` plus `domain-modeling`: sharpen a plan while the glossary and ADRs are written as decisions land.
* [improve-codebase-architecture](skills/improve-codebase-architecture/SKILL.md): Rank deepening candidates with `survey.py` (flags, hot spots, overlap), render them as an HTML report with `report.py`, then grill the chosen one.
* [Retro](skills/retro/SKILL.md): Conduct a retrospective on a coding session.
* [Research](skills/research/SKILL.md): Investigate a question against high-trust primary sources and capture the findings as a Markdown file in the repo

## Production

* [writing-for-agents](skills/writing-for-agents/SKILL.md): Write documents for agents: skills, `AGENTS.md`/`CLAUDE.md`, and any doc an agent reaches by a pointer.
