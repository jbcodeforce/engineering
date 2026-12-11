---
name: to-tickets
description: "Break a plan, spec or conversation into tracer-bullet tickets with blocking edges, published to the issue tracker."
disable-model-invocation: true
---

Break a plan, spec or conversation into **tickets**: tracer-bullet vertical slices, each declaring the tickets that **block** it. The issue tracker and triage labels come from `/setup-skills`; if they are missing, tell the user to run it.

`tickets.py` sits next to this file (standard library only): `python3 <skill-dir>/tickets.py`. It validates the breakdown and publishes it in the format `implement` reads.

## Process

1. **Gather.** Work from the conversation. For a referenced spec, issue number or URL, fetch its full body and comments.

2. **Explore** (optional). Read the code the work touches. Name tickets in the glossary's vocabulary, respect the ADRs, and look for prefactoring: make the change easy, then make the easy change.

3. **Draft slices.** Each **tracer bullet** ticket:
   - cuts a narrow but COMPLETE path through every layer (schema, API, UI, tests), never a horizontal slice of one layer;
   - is demoable or verifiable on its own, and fits one fresh context window;
   - comes after any prefactoring it needs, and lists the tickets that must finish before it (`blocked_by`; empty means startable now).

   **Wide refactors** (one mechanical change whose **blast radius** spans the codebase, such as a rename or a retyped shared symbol) land green only as a sequence. Sequence them as **expand-contract**: an expand ticket adds the new form beside the old; migrate tickets move call sites in batches sized by blast radius, each blocked by the expand; a contract ticket deletes the old form, blocked by every migrate batch. When no batch stays green alone, let them share an integration branch that all block a final integrate-and-verify ticket.

4. **Check.** Write the draft to a scratch file, then run `tickets.py check <draft>`. Done when it exits 0; judge each WARN (horizontal-slice title, file path). Draft format:

   ```json
   {"feature": "csv-export", "parent": 42,
    "tickets": [{"id": "one-row", "title": "Export one row end to end",
                 "build": "End-to-end behaviour this ticket makes work, from the user's perspective.",
                 "blocked_by": [], "criteria": ["Criterion 1", "Criterion 2"]}]}
   ```

   `feature` names the local directory under `.scratch/`; `parent` is the spec's GitHub issue number, when there is one. Keep file paths and code out of `build` and `criteria`, as they go stale; the exception is a snippet from a prototype that encodes a decision more precisely than prose (a state machine, a schema, a type shape), trimmed to the decision-rich part and marked as from a prototype.

5. **Quiz.** Show the numbered breakdown `check` prints (title, blocked by, what it delivers). Ask whether the granularity is right (too coarse or too fine), whether each ticket depends only on tickets that genuinely gate it, and whether any should merge or split. Edit the draft, re-run `check`, and iterate until the user approves.

6. **Publish.** Run `tickets.py publish <draft>` (add `--dry-run` first when unsure). It numbers the tickets in dependency order, applies the `ready-for-agent` label, and writes:
   - local tracker: `.scratch/<feature>/issues/NN-slug.md`, one file per ticket, with `Status:` and `Blocked by:` lines;
   - GitHub: one issue per ticket, blockers first, with native sub-issue and blocked-by links (text `Part of` and `Blocked by:` lines on older `gh`).

   Report the tickets and the first frontier (the tickets startable now); `implement.py frontier` gives it from here. The parent issue stays untouched. Other trackers: file the tickets by hand from the `check` output, in order.
