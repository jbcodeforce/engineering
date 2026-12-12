# Validation of Track A on flink-tools-for-agents

Goal: run Track A of the README process (step 0 setup, then domain-modeling, reverse-engineer-adr, codebase-design survey) on `flink-tools-for-agents`, and log every problem found in the skills and their scripts.

## Method

- Target: an isolated copy of `../flink-tools-for-agents` (uncommitted work and `.venv` excluded from the copy, `.git` kept), so the real repository is untouched. Artifacts produced in the copy can be reviewed and copied back.
- One fresh headless Claude Code session per step (`claude -p`), with this repository's skills made available through a scratch `.claude/skills` directory. Permissions: edits accepted, Bash limited to `python3`, `uv run` and `git`.
- Each session follows the skill as written and reports the problems it hits. Findings are consolidated below.

## Findings

Severity: **blocker** (cannot proceed as documented), **major** (wrong or misleading result), **minor** (friction, wording), **idea**.

| # | Step | Skill / file | Severity | Finding | Suggested fix |
|---|---|---|---|---|---|
| F1 | 0 | `setup-skills` (README Track A) | major | Headless run: the prompt "run /setup-skills" made the agent call the Skill tool, which refuses `disable-model-invocation` skills. It works only when `/setup-skills ...` is typed as the first characters of the user prompt. README prompts for user-invoked skills (`/setup-skills`, `/reverse-engineer-adr`) must be typed by a human, so Track A cannot be driven by an agent or a script as written. | State in the README that user-invoked skills must be typed, and that Track A is human-driven. |
| F2 | 0 | `setup-skills/explore.py:280` | major | Triage labels are skipped when a `triage` skill is not installed, and this repo ships no `triage` skill. So `docs/agents/triage-labels.md` is never written, yet `to-spec` (`preflight.py`), `to-tickets` (`tickets.py`) and `code-review` depend on the label mapping. They fall back to defaults silently. | Decide: port a `triage` skill, or make `explore.py` always seed `triage-labels.md` and drop the "triage installed" condition. |
| F3 | 0 | `setup-skills/domain.md` (template, also `docs/agents/domain.md`) | minor | Line 11 refers to `/grill-with-docs` and `/improve-codebase-architecture`, which are Matt Pocock skills not in this repo. The multi-context diagram uses `src/<context>/` while repositories list contexts in `DOMAIN_MAP.md`. | Replace with `/domain-modeling` and `/codebase-design`; generate the diagram from the detected contexts or say paths vary. |
| F4 | 0 | `setup-skills/apply.py` | minor | The `## Agent skills` block writes "multi-context. See `docs/agents/domain.md`.", lowercase, and names neither `DOMAIN_MAP.md` nor the contexts. | Write "Multi-context: see `DOMAIN_MAP.md` and `docs/agents/domain.md`." |
| F5 | 0 | `setup-skills/explore.py`, `SKILL.md` | minor | The dry-run report does not list the detected contexts or say whether `CLAUDE.md` is absent or already references `AGENTS.md`; `--layout multi` is a no-op when the layout was already detected, and the skill does not say so. | Print detected contexts, a `CLAUDE.md:` status line, and say the flag is only an override. |
| F6 | harness | scratch setup | idea | `~/.claude/skills` already links these skills globally, so the scratch `--add-dir` copy was redundant and sessions used the global links. | None; note for repeat runs. |
| F7 | 1 | `domain-modeling/domain.py:146` (lint) | major | Verified: `lint` warns "bolds 'Topics', which is not a defined term" for a plural reference to a defined term (`**Topics**` for `Topic`). The agent had to rewrite every plural as `**Topic**s`, and no document says so. Lint rules should match how people write. | Resolve a bolded term by also trying its singular (strip a trailing `s`/`es`), or document the `**Term**s` convention in `GLOSSARY-FORMAT.md`. |
| F8 | 1 | `domain-modeling/SKILL.md` | major | No path for the first-time case "define the domains of this code base" with no glossary: it is unclear whether to bootstrap from the code and docs or interview. The agent bootstrapped from `AGENTS.md` and code, and could not run the challenge and scenario steps non-interactively. When glossaries already exist and lint is clean (first attempt), the skill gives no audit-only flow either. | Add a short "bootstrap from an existing codebase" flow and an "existing model: audit" flow with exit criteria. |
| F9 | 1 | `domain-modeling/SKILL.md`, `GLOSSARY-FORMAT.md` | minor | The skill never says when to create `DOMAIN_MAP.md` or to choose multi-context over a single glossary; only the format file implies it. | Add the decision rule and a `DOMAIN_MAP.md` format to `SKILL.md` or the format file. |
| F10 | 1 | `domain-modeling/domain.py` (`usage`) | minor | Noisy: generic `_Avoid_` words ("query", "batch", "pipeline", "stage") hit hundreds of lines, including generated `manifest.json`, test fixtures, `.bob/plans`, and the term's own definition. | Skip generated and fixture paths, ignore the glossary's own definition, cap hits per term, add `--exclude`. |
| F11 | 1 | `domain-modeling/domain.py` (`lint`) | minor | `lint` prints nothing when clean, so a pass cannot be told from a silent failure. | Print `ok` (or a count) and keep exit 0. |
| F12 | 1 | harness | idea | Reads of the skill folder (`GLOSSARY-FORMAT.md`) were denied in headless mode: the skill path is a symlink to a directory outside the session's allowed directories, and compound shell commands (`cd && ...`, `sed -i`, variable assignment then use) needed approval. In an interactive session these are prompts, not failures. | Tell agents to run each `domain.py` call as one simple command; keep format references reachable from the skill base directory. |
| F13 | 1 | `domain-modeling/domain.py` (`usage`) | minor | One session claimed `usage` misses plural forms. First judged not reproduced, because my test text also contained the singular. Text with only the plural ("statement groups", "pipelines") is indeed missed. | Match plural forms of terms and `_Avoid_` words. |
| F14 | 2 | `reverse-engineer-adr/scan.py:22` | blocker | Verified: `scan.py` imports `tomllib` (Python 3.11+) and crashes with `ModuleNotFoundError` under the machine's default `python3` (3.9.6). The skill says "standard library only" and runs scripts as `python3 <skill-dir>/scan.py`, so step 1 could not run; the agent scanned by hand with `git ls-files` and grep. The other scripts import fine on 3.9. | Fall back to a regex parse when `tomllib` is missing, or state the minimum Python version in each `SKILL.md` and run scripts with `uv run`. |
| F15 | 2 | `reverse-engineer-adr/SKILL.md` | minor | It says to follow domain-modeling's `ADR-FORMAT.md` by bare filename; the agent had to hunt for the file (read denied in the skills dir, found it in the engineering repo). | Name the path relative to the skills folder, or say "load the domain-modeling skill, then read its `ADR-FORMAT.md`". |
| F16 | 2 | `domain.py` (`contexts`, `adr new --context`) | minor | `contexts` prints glossary and ADR paths, but `adr new --context` wants the context directory; the agent was unsure whether to pass `tools/flink` or `tools/flink/docs/adr`. `SKILL.md` gives no rule for choosing the context in a multi-context repo (the agent used the owning tool's context for domain ADRs and `docs/adr` for repo-wide ones, which looks right). | Print the exact `--context` value in `contexts`; state the choice rule in both skills. |
| F17 | 2 | `reverse-engineer-adr/SKILL.md` | minor | No fallback when `scan.py` is unavailable (a hand-scan checklist), and unclear whether `file:line` citations count toward the "1-3 sentences" limit: two ADRs run long with citations. | Add a short fallback checklist; say citations are free, or give an example ADR. |
| F18 | 2 | scan noise | idea | `.bob/plans`, fixtures and generated files show up as "rationale comments" candidates; `scan.py` skips `fixtures` and `target` but not agent plan folders. | Add `.bob`, `.claude`, `.agents`, `plans` to the skipped folders. |
| F19 | 3 | `codebase-design/survey.py` | major | Low precision on this repo: all 3 modules flagged SHALLOW were false positives. `deploy_state` is small and cohesive (the agent judged it should stay), and `run_snapshot_query` and `run_streaming_query` are Typer CLI shells whose option lists inflate the interface. The real candidates came from reading the code: the 313-statement `flink_deploy` overlapping `statement_lifecycle`, and the 14-parameter `migrate_dml_to_dbt`. The survey ranked `flink_deploy` and the dbt cluster as ordinary rows. | Detect entry points (`typer`/`argparse`/`click` apps) and exclude them from SHALLOW; also rank large modules with a wide surface, not only a low statements-per-surface ratio; require a minimum statement count for SHALLOW. |
| F20 | 3 | `codebase-design/survey.py` | minor | A cluster is reported only when one exists; with none, the section is silently absent, which the agent read as possibly broken output. | Print `clusters: none`. |
| F21 | 3 | `codebase-design/survey.py` | idea | The agent saw by reading that `flink_deploy` and `statement_lifecycle` duplicate functions (`submit_statement`, `run_create`/`create_statement`), which code can find: same-name or same-body public functions across modules. | Add a duplicate-function-name column or section: cheap, deterministic, and a strong deepening signal. |
| F22 | 3 | `codebase-design/SKILL.md` | minor | No output format after the survey (how many candidates, what to ask), and the dependency category is only hinted by the I/O column with the mapping left to the reader. | Add a short "report" section: each candidate with modules, problem, deletion test, dependency category, proposal; a mapping table from I/O hints to the four categories. |
| F23 | 3 | `codebase-design/SKILL.md` | minor | The Java instruction is only "apply the same questions by hand". | List the survey's questions as bullets, or add a Java survey. |
| F24 | 3 | harness / all skills | minor | Same permission friction as F12: reading `DEEPENING.md` from the skills folder was denied, so the agent read the repo copy; `cd` in examples changed the working directory mid-run. | Keep sibling files reachable by relative path from the skill base directory; use absolute paths and single commands in examples. |

## Step log

### Step 0: setup-skills (done)

Attempt 1 failed on F1. Attempt 2 (typed `/setup-skills`) ran `apply.py --dry-run` then `apply.py --layout multi`: 3 turns, about $0.11. Created `docs/agents/issue-tracker.md` and `docs/agents/domain.md`, added the `## Agent skills` block to `AGENTS.md`. No `triage-labels.md` (F2). Gate met: the block and `docs/agents/` exist.

### Step 1: domain-modeling (done, 2 runs)

Run 1 only audited: the copy already contained glossaries from earlier tests, so nothing was defined. I removed them (backup in the scratchpad) and reran. Run 2: 17 turns, about $0.25. It created `DOMAIN_MAP.md` and four glossaries (Project Setup, Kafka and Schema Registry, dbt Streaming Migration, Flink Deployment) from `AGENTS.md` and the code, offered no ADR, and `lint` ends with no errors or warnings. The earlier hand-made model had a fifth context (`skills/`); the agent did not propose it, and nothing in the skill says whether skills count as a domain. Not able to run the challenge and scenario steps without a human.

### Step 2: reverse-engineer-adr (done)

29 turns, about $0.30. `scan.py` crashed (F14), so the agent scanned by hand. It wrote 3 ADRs: `tools/flink/docs/adr/0001` (dbt owns deployment; the manifest only drives teardown), `0002` (deploy ledger is a local cache), and `docs/adr/0001` (tools ship as shell CLIs wrapped by skills). Each cites `file:line`; two are 2 sentences, all pass `lint`. It dropped four signals (Debezium column derivation, Typer/Pydantic/uv, a cycle guard, the tracking store) with reasons, and listed four open questions for the author (why the manifest/dbt split, why a local ledger, whether MCP was considered, why `>=3.12`). The shortlist and the open-questions behaviour match the skill's design; quality of the ADR text is good.

### Step 3: codebase-design survey (done)

12 turns, about $0.20, read-only. `survey.py` ran (59 modules). The agent proposed three candidates after confirming each by reading code: (1) the Flink deployment cluster, one deep `Deployer` with a `StatementGateway` port and the ledger as an internal seam; (2) the dbt migration cluster, one `migrate(request) -> result` replacing a 14-parameter interface; (3) Kafka and Schema Registry tooling, lower priority. It kept `deploy_state` and the setup helpers, which contradicts the survey's ranking (F19). It did not run DESIGN-IT-TWICE, correctly, since the skill only offers it on request. The proposals are specific and use the skill's vocabulary and dependency categories.

## Summary

Cost: about $0.93 across five sessions (two repeats). Gate of Track A ("explain the repository with the glossary and ADRs, and have a short list of changes"): met, after the fixes below.

What worked: `setup-skills` applied cleanly; `domain-modeling` produced a coherent four-context model from scratch; `reverse-engineer-adr` produced three well-grounded ADRs with open questions for the author even without its scan; `codebase-design` produced proposals that use the vocabulary and the dependency categories.

Fix first (blockers and majors):

1. F14: `scan.py` crashes on Python 3.9 (`tomllib`). Add a fallback or state the version.
2. F7: `domain.py lint` flags plural references to defined terms.
3. F19: `survey.py` flags the wrong modules (CLI shells, small cohesive modules) and misses the real candidates.
4. F2: no `triage-labels.md` is written, which breaks the label mapping for `to-spec`, `to-tickets` and `code-review`.
5. F1: the README does not say user-invoked skills (`/setup-skills`, `/reverse-engineer-adr`) must be typed by a human.
6. F8: `domain-modeling` has no bootstrap or audit flow for the first run.

Everything else is minor. Not exercised in this run: `to-spec`, `to-tickets`, `implement`, `tdd` (Track B).

## Fixes

The six "fix first" items were fixed, each with regression tests in `tests/skills/` (run `uv run pytest`).

| Finding | Fix | Regression test |
|---|---|---|
| F1 | README says user-invoked skills must be typed by a human and that Track A is human-driven. | none (documentation) |
| F2 | `setup-skills` always writes `triage-labels.md`; the "triage skill installed" check is removed from `explore.py`. | `test_setup_skills.py::test_explore_recommends_github_from_the_remote`, `paths/test_track_a.py` |
| F7 | `domain.py lint` accepts plural references to defined terms. | `test_domain_modeling.py::test_lint_accepts_plural_reference_to_a_defined_term` |
| F8 (and F9) | `domain-modeling/SKILL.md` has a "Starting point" section: bootstrap from code when no glossary exists, audit when one does, plus the multi-context rule. | none (prose) |
| F13 | `usage` matches plurals of terms and `_Avoid_` words. | `test_domain_modeling.py::test_usage_*` |
| F14 | `scan.py` falls back to a line-based TOML reader when `tomllib` is missing; the minimum Python is 3.9. | `test_reverse_engineer_adr.py::test_scan_runs_without_tomllib`, `test_structure.py::test_script_syntax_is_python39` |
| F19, F20, F21 | `survey.py` flags CLI entry points (never SHALLOW), WIDE modules and wide functions, lists public names defined in several modules, and prints `none` for empty sections. | `test_codebase_design.py` |

New finding while writing the tests:

- **F25** (major, `to-spec/preflight.py`, fixed: `preflight` now reads the contexts listed in `DOMAIN_MAP.md` and their `docs/adr`; regression test `test_to_spec.py::test_preflight_reads_glossaries_and_adrs_of_every_context_in_the_map`): `preflight` reads only `GLOSSARY.md` and `src/*/GLOSSARY.md`, and ADRs only under `docs/adr` and `src/*/docs/adr`. In a multi-context repository whose map lists other paths (`tools/*/GLOSSARY.md`, as in flink-tools-for-agents), the spec step sees no glossary terms and no ADRs. 

## Second round of fixes

The remaining findings were fixed, each with a regression test in `tests/skills/`.

| Finding | Fix | Regression test |
|---|---|---|
| F3 | `setup-skills/domain.md` no longer assumes `src/<context>/`: contexts sit wherever `DOMAIN_MAP.md` links them. (The two skills it names, `/grill-with-docs` and `/improve-codebase-architecture`, exist now.) | `test_setup_skills.py::test_domain_template_does_not_assume_src_contexts` |
| F4 | The `## Agent skills` block reads "Multi-context: see `DOMAIN_MAP.md` and `docs/agents/domain.md`." or "Single-context. See ...". | `test_single_context_block_is_a_sentence`, `test_multi_context_layout_...` |
| F5 | The dry run prints the detected contexts (multi layout) and the `CLAUDE.md` status; `SKILL.md` says `--layout` is only an override. | `test_dry_run_names_the_contexts_and_the_claude_md_status` |
| F10 | `usage` skips generated files, fixtures, build output and agent plan folders (the git file list was not filtered before), caps listed hits (`--max-hits`, total always counted) and takes `--exclude GLOB`. | `test_usage_ignores_generated_fixture_and_agent_note_files`, `test_usage_caps_...`, `test_usage_exclude_glob` |
| F11 | `lint` prints `ok: N glossary file(s), M ADR folder(s) checked`, or an error and warning count. | `test_lint_says_ok_when_clean_and_counts_findings_otherwise` |
| F15 | `reverse-engineer-adr` says to call the Skill tool with `domain-modeling`, read its `ADR-FORMAT.md` and run `domain.py` from its folder. | prose |
| F16 | `contexts` prints the exact `adr new --context` value per context; both skills state the rule (owning context, or root for repo-wide decisions). | `test_contexts_prints_the_adr_context_value` |
| F17 | Hand-scan fallback in the skill; citations do not count toward the sentence limit (they never did, now documented and tested). | `test_file_line_citations_do_not_count_as_sentences` |
| F18 | `scan.py` skips `.bob`, `.claude`, `.agents`, `.scratch` and `plans`. | `test_scan_skips_agent_plan_folders` |
| F22 | `DEEPENING.md` maps the survey's I/O hints to the four dependency categories; `codebase-design/SKILL.md` says to report the top three at most, with modules, problem, category and proposed interface. | prose |
| F23 | The Java instruction lists the survey's questions as a checklist. | prose |
| F24 | `writing-for-agents` says script calls are single commands with a `<skill-dir>` path (no `cd`, no chained shell). No skill example used `cd`. | prose |

Nothing is open except the harness items F6 and F12, which are limits of the headless setup and need no skill change. Track B has not been run with live sessions.
