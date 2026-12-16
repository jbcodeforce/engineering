---
name: implement
description: "Implement a spec or set of tickets on one integration branch with parallel subagents."
disable-model-invocation: true
---

Implement the spec or tickets the user names. For a ticket reference, fetch it (and its spec) from the issue tracker and state its title first; ask when the reference is ambiguous.

The goal is the whole spec on a single **integration branch**, each ticket resolved the way the issue tracker closes work.

You orchestrate; subagents do the hands-on work, debugging included, each with a fresh context window. Brief them with **context pointers** (spec, tickets, research notes, commits) so nothing already reachable is copied. Run implementers in the background for concurrency.

`implement.py` sits next to this file (standard library only): `python3 <skill-dir>/implement.py`.

## Steps

1. **Frontier.** Run `implement.py frontier <spec>` (issue number, or the local feature directory). It sorts tickets into READY, BLOCKED and DONE, and reports a dependency cycle as STUCK. Add `--exclude <ids>` for tickets in flight and `--done <ids>` for tickets already merged into the integration branch (the tracker closes tickets only at the end). Keep both lists as you go.

2. **Explore** (optional). An **exploration subagent** reads the code and .agents the tickets touch and saves markdown notes outside the repo, where every later subagent can read them. Implementers then spend their context on implementation.

3. **Integration branch.** Create it. When the tracker closes work through PRs, or the user asks for one, open a draft PR after the first merge in step 5 (a branch with no commits ahead of main opens no PR), marked as closing the spec and tickets.

4. **Implement.** Start a fresh **implementer subagent** per READY ticket, each in its own worktree and branch. Each implementer:
   - runs `implement.py base <integration-branch>` first and resets onto the tip if it reports stale;
   - calls the Skill tool with `tdd` to build the ticket, at the seams the spec or ticket names;
   - runs the typechecker and single test files as it goes, and the full suite once at the end;
   - commits on its own branch, merges the integration branch tip in, and reports done when `implement.py base` exits 0.

5. **Merge.** A **merger subagent** merges each finished implementer branch into the integration branch. The ticket then moves from in flight to done.

6. **Advance.** After each merge, re-run `frontier` and start implementers for newly READY tickets. Done when it reports ALL DONE; a STUCK report goes to the user with its cycle or blocker.

7. **Review.** Call the Skill tool with `code-review` on the integration branch, and fix everything it raises in one fresh implementer subagent.

8. **Close out.** With a draft PR: rewrite its body (keeping the closing references), comment the review reports on it and mark it ready. Without one: resolve each ticket the way the tracker closes work and report the integration branch.

9. **Clean up.** Run `implement.py cleanup <integration-branch>`. Done when it prints `clean`; investigate each worktree it keeps.
