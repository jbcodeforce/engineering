---
name: triage
description: "Move issues and external PRs through the triage roles: categorise, verify, grill, and write agent-ready briefs."
disable-model-invocation: true
---

Move issues on the project issue tracker through a small state machine of triage roles. When the repo treats external pull requests as a request surface (see `docs/agents/issue-tracker.md`), **a PR is an issue with attached code**: same roles, states and machine, with the deltas marked "for a PR".

`triage.py` sits next to this file (standard library only): `python3 <skill-dir>/triage.py`. It covers the GitHub tracker; for another tracker, follow `docs/agents/issue-tracker.md` by hand and keep the same rules. Label strings come from `docs/agents/triage-labels.md`; if it is missing, tell the user to run `/setup-skills`.

## Roles

- **Category** (one per issue): `bug`, `enhancement`.
- **State** (one per issue): `needs-triage` (maintainer evaluates), `needs-info` (waiting on the reporter), `ready-for-agent` (fully specified for an AFK agent), `ready-for-human` (needs human implementation), `wontfix`. For a PR, `ready-for-agent` means a brief is attached and an agent takes the next step on the diff, and `ready-for-human` means ready for a human to merge.

An unlabeled issue goes to `needs-triage` first, then to `needs-info`, `ready-for-agent`, `ready-for-human` or `wontfix`; `needs-info` returns to `needs-triage` once the reporter replies. `triage.py set` applies the roles, removes the old state label, refuses an unusual transition until you pass `--confirmed` after asking the maintainer, and starts every comment with the AI disclaimer. Conflicting roles on an issue are flagged to the maintainer before anything else.

## Requests

The maintainer types `/triage` plus a request ("what needs my attention", "look at #42", "move #42 to ready-for-agent").

### Attention

Run `triage.py queue`: unlabeled, `needs-triage`, and `needs-info` with reporter activity since the last triage notes, oldest first, each tagged `[PR]` or `[issue]`. Discovery lists only external PRs; a PR the maintainer names is always triaged. Show counts and one line per item, and let the maintainer pick.

### One issue or PR

1. **Gather.** Run `triage.py show N` for roles, conflicts, prior notes and the out-of-scope concepts. Read the full body and comments (and the diff, for a PR), and skip questions the prior notes already resolved. Use the glossary and ADRs, then check **redundancy** (search for an existing implementation by domain concept, and report where you looked; found means an already-implemented `wontfix`) and **prior rejection** (read `.out-of-scope/*.md`; surface a match, [OUT-OF-SCOPE.md](OUT-OF-SCOPE.md)).
2. **Recommend** a category and state with reasoning and a short codebase summary, and wait for direction.
3. **Verify** before grilling. Reproduce a bug from the reporter's steps; for a PR, check it out and run the relevant tests. Report confirmed (with code path), failed, or insufficient detail (a strong `needs-info` signal). Confirmation makes a stronger brief.
4. **Grill** when the request needs fleshing out: call the Skill tool with `grilling` and `domain-modeling`, a round at a time, updating `GLOSSARY.md` and ADRs as decisions land.
5. **Apply** with `triage.py set N --state ... --category ... --comment-file F [--close]`:
   - `ready-for-agent`: the comment is an agent brief ([AGENT-BRIEF.md](AGENT-BRIEF.md)); run `triage.py brief-lint F` first.
   - `ready-for-human`: the same structure, plus why it cannot be delegated (judgment calls, external access, design decisions, manual testing).
   - `needs-info`: the template below.
   - `wontfix`, closing with a comment that depends on why: **already implemented** points to where it lives and writes nothing to `.out-of-scope/`; **rejected bug** gets a polite explanation; **rejected enhancement** goes through `triage.py oos add`, then a comment linking the file.
   - `needs-triage`: apply the role, with an optional comment on partial progress.

### Quick override

"Move #42 to ready-for-agent": trust the maintainer, confirm what will happen (roles, comment, close), then act and skip grilling. Moving to `ready-for-agent` without grilling, ask whether to write a brief.

## Needs-info template

```markdown
## Triage Notes

**What we've established so far:**

- point 1

**What we still need from you (@reporter):**

- question 1
```

Everything resolved while grilling goes under "established so far". Each question is specific and actionable.

## Resuming

Read the prior triage notes, check whether the reporter answered, and present the updated picture before continuing.
