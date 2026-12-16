---
name: reverse-engineer-adr
description: "Reverse-engineer ADRs from the static evidence in an existing code folder."
disable-model-invocation: true
---

Recover the decisions behind an existing codebase as ADRs, from static evidence only: nothing is executed and git history is not used. Scripts sit next to this file (standard library only). Run them with `python3 <skill-dir>/<script>`.

The ADR bar, the template and `domain.py` live in the sibling domain-modeling folder. Read [ADR-FORMAT.md](../domain-modeling/ADR-FORMAT.md) and run `python3 <skill-dir>/../domain-modeling/domain.py` (written `domain.py` below). Use the file and the script only: the domain-modeling skill itself is an interactive session with a human step, so it stays out of this run. Pass `--root <folder>` to both scripts when the code is not in the current directory.

## Process

1. **Scan.** Run `scan.py`. It reports layout and workspace markers, dependencies grouped by lock-in category, infrastructure files, architecture-shaped directories, comments carrying a rationale, and the ADRs that already exist. When it fails, scan by hand for the same evidence: manifests, entry points, infrastructure files, and comments saying "because", "instead of" or "deliberately".

2. **Shortlist.** For each signal in the scan, read the code behind it (entry points, boundaries, adapters, config) and keep it only when it passes all three tests of the bar. Existing ADRs are decided: a signal one already covers is dropped, and a signal that supersedes one follows the supersede rule. Done when every signal is a candidate or dropped for a stated reason. Typical keepers: architectural shape, integration pattern between contexts, a lock-in technology, an ownership boundary, a deliberate deviation from the conventional default (raw SQL beside an ORM, a custom scheduler), a rejected alternative visible in a comment or adapter.

3. **Write.** For each candidate, run `domain.py adr new "<title>"`, then replace the TODO with 1-3 sentences: context, decision, why. Ground every _why_ in a trade-off you can point to in the code, as a `file:line` citation (citations do not count toward the sentence limit). In a multi-context repo, a decision owned by one context goes to that context (`adr new --context <dir>`, the value `domain.py contexts` prints), and a repo-wide decision goes to the root `.agents/adr` (no `--context`). Add Considered Options or Consequences only when they carry value.

4. **Lint.** Run `domain.py lint` and fix every ERROR. Done when it exits 0.

5. **Summarise** in a table: ADR, evidence (`file:line`), confidence. Then list the open questions: each rationale you inferred, and each external driver the code leaves invisible (compliance, partner SLAs, team history), phrased as a question for the author to confirm.

## Gotchas

- Routine choices ("Express for routing", "pytest for tests") fail the bar; skip them unless a deviation makes them surprising.
- A bare paragraph is the whole ADR: no Status, Date or Authors.
- Static code shows what was built. State technical trade-offs as findings and external drivers as questions, so the files stay free of guesses.
