# Engineering

The goal of this repository is to define software development practices to be used by Agents as skills and tools.

It is my own representations of the work done by [Matt Pocock's works](https://github.com/mattpocock/skills), the Geoffrey Huntley's [Ralph Loop](https://ghuntley.com/ralph), [DeepSeek and Agno superagent](https://www.agno.com/blog/building-a-super-agent-part-1).

This should help non-software engineers to use agent to code some tools and applications for their own needs, and me to structure my work.

## Principles

* Humans should set goals and manage outcomes while the system manages agents.
* Using some core principles of Frederick P. Brooks Jr.’s "The Mythical Man-Month", human is the architect developing what the system should do and how. Share the definition of the how with agents and agents do the code implementation, testing, deployment, configuration and simple documentation.
* Build around MVP principle, knowing first version will have flaws. Avoid building complex system as soon as iteration 2. 
* Formalize specification as markdow files, formalize architecture and design decisions
* Leverage git to track changes and feature, and CI/CD to do deploy
* Always apply clear separation of concern for any components and services
* Apply test driven development 
* Apply domain driven design
* There is no such thing as a perfect prompt.
* Do not use an execessive number of MCPs and tools

### [Ralph loop core principles]()

The Ralph Loop is an autonomous AI software engineering methodology created by Australian engineer Geoffrey Huntley in mid-2025. Its approach is to implement a loop that repeatedly feeds a prompt into a coding agent until a project is complete.

* do one thing per loop. Use context window for only one activity. It should stay small.
* one git commmit per task
* State never lives in chat history: The agent reads PROMPT.md, AGENTS.md, specs/*.md, and IMPLEMENTATION_PLAN.md from disk, checks the current codebase/git state, executes the highest-priority task, updates the plan, and exits
* Three Phases, Two Prompts, One Loop:
    * **Define Requirements**: Human + LLM collaborate to write specification files (specs/*.md) broken down by Jobs to Be Done (JTBD).
    * **Planning Mode**: The loop runs with a PLANNING prompt that performs gap analysis between specs/ and existing code, outputting a prioritized IMPLEMENTATION_PLAN.md with zero code changes.
    * **Building Mode**: The loop switches to a BUILDING prompt—picking one task, implementing it, running verification, committing, and exiting.
* Ensure quality with tools, and tests
* Add guardrails to prompt once necessary. Limit prompt size

### From Matt Pocock's work

Matt's work is excellent, and I want to build from there, with a light difference, that **anything that can be done with code, tools, should be, to limit the context size of any skills and to be less impacted by halucinations**. This is basically applying hybrid AI, so coding business rules when those can be enforced via code.

I did not use all his skills, and I complement the `skills/` with Ralph loop skills.

## How to use this repository

Skills live in [`skills/`](skills), one directory per skill, each with a `SKILL.md` that follows the [Agent Skills specification](https://agentskills.io/specification). Pi, IBM Bob and Claude Code all load that format, so the same skills work in all three. Only the folder each tool scans differs.

Clone the repository once, then either work inside it or link its skills into your tools.

```sh
git clone https://github.com/jbcodeforce/engineering.git
cd engineering
./scripts/list-skills.sh        # list the available skills
```

### Link the skills to your agent

[`scripts/link-skills.sh`](scripts/link-skills.sh) symlinks each skill directory into a target skills folder. Re-running it refreshes existing links, so `git pull` is enough to update your skills. It skips and reports any real directory that has the same name as a skill.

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

To scope the skills to one project, pass that project's folder instead, for example `./scripts/link-skills.sh /path/to/my-app/.bob/skills`. If a global and a project skill share a name, Bob uses the project one. Pi keeps the first one it finds and warns.

### Use the skills

The skills defined in this repository can be used in the following AI Harness:

* **Pi**: skills are advertised by name and description and loaded when a task matches. Force one with `/skill:<name>`, and run `/reload` after changing a skill.
* **IBM Bob**: type `$` or `/skills` in Bob Shell to insert a skill reference. Bob IDE reads the same folders.
* **Claude Code**: Claude loads a skill when the task matches its description. Invoke one directly with `/<name>`.

See []()

A ralph loop agno implementation will be done that is also leveraging those skills.

### Configure a repository for the skills

Open the target git repository in your agent and run the `/setup-skills` skill:

* `/skill:setup-skills` in Pi
* `$setup-skills` or `/skills` in Bob
* `/setup-skills` in Claude Code. 

Skill is marked `disable-model-invocation`, so the agent never runs it on its own. It inspects the repo, then writes an `## Agent skills` block to `CLAUDE.md` or `AGENTS.md` and detail files under `docs/agents/`, covering the issue tracker, triage labels and domain docs. The other skills read those files. See [`GLOSSARY.md`](GLOSSARY.md) for the terms.

### Common human commands

* Review existing code base
    * prompt:

* Brainstorm and then create a specification:
    * Prompt: I want to implement a ... let brainstorm on what could be some requirements
    * Prompt: using /to-spec create a spec for future implementation

* Define the domain of an application
    * Prompt: using /domain-modeling defines the domains of this code base

* Get the current domain definitions of a repository
    * Prompt: using /domain-modeling, summarize the current domain language of this repo
    * Or without an agent, from the root of the target repository (the script resolves the repo from the current directory, so point it at the linked skill):

```sh
python3 ~/.claude/skills/domain-modeling/domain.py show          # print the current terms, definitions and ADR titles
python3 ~/.claude/skills/domain-modeling/domain.py contexts      # where the glossaries and ADR folders are
python3 ~/.claude/skills/domain-modeling/domain.py lint          # check glossary and ADR structure
python3 ~/.claude/skills/domain-modeling/domain.py usage Order   # where a term and its _Avoid_ synonyms appear in the code
```

The definitions themselves are plain markdown: `GLOSSARY.md` at the repo root (or one per context listed in `DOMAIN_MAP.md`), and the decisions in `docs/adr/NNNN-*.md`. `show` prints them (pass term names to filter), `contexts` prints their paths, and `usage` with no term checks every defined term. Use `--json` on any command for machine-readable output. Replace `~/.claude/skills` with the folder you linked the skills into.

### Python tooling

Python code in this repository is managed by [uv](https://docs.astral.sh/uv/), with a single `.venv` at the repository root.

```sh
uv sync                                             # create or update .venv from uv.lock
uv add <package>                                    # add a dependency
uv run skills/setup-skills/explore.py       # run a script in the environment
```

Do not use `pip` or create other virtual environments.

# Reference

Some skills will be automatically invoked by agents when doing a task, while some skills are more to be called by human.

## Engineering

* [to-spec](skills/to-spec/SKILL.md): Turn the current conversation into a spec and publish it to the project issue tracker.
* [domain-modeling](skills/domain-modeling/SKILL.md): Build and sharpen a project's domain model: glossary (`GLOSSARY.md`) and ADRs, with `domain.py` to list contexts, lint and find term usage.
* [reverse-engineer-adr](skills/reverse-engineer-adr/SKILL.md): Recover ADRs from an existing codebase: `scan.py` gathers the static evidence (layout, lock-in dependencies, infrastructure, rationale comments, existing ADRs), the model applies the ADR bar, and `domain.py` creates and lints the files.

## Production

* [writing-for-agents](skills/writing-for-agents/SKILL.md): Writing documents for agents: skills, AGENTS.md/CLAUDE.md, and any doc an agent reaches by a pointer