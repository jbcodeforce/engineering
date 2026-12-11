# Writing agent briefs

An agent brief is the comment posted when an issue or PR moves to `ready-for-agent`. It is the contract an AFK agent works from; the original body is context. For an issue it says what to build; for a PR it says what is left to do on the existing diff. `triage.py brief-lint FILE` checks the structure and flags paths and line numbers.

## Principles

- **Durable.** The issue may wait for weeks while the code changes. Describe interfaces, types, behavioural contracts and config shapes; leave out file paths, line numbers and the current implementation structure.
- **Behavioural.** State what the system does, not how to build it. Good: "`SkillConfig` accepts an optional `schedule` of type `CronExpression`". Poor: "open the types file and add a field on line 42".
- **Testable.** Every acceptance criterion is independently verifiable ("`gh issue list --label needs-triage` returns issues that went through classification", never "triage works").
- **Bounded.** An out-of-scope list stops gold-plating and assumptions about adjacent features.

## Template

```markdown
## Agent Brief

**Category:** bug / enhancement
**Summary:** one-line description of what needs to happen

**Current behavior:**
What happens now. For a bug, the broken behaviour; for an enhancement, the status quo the feature builds on; for a PR, the state of the diff and its gaps.

**Desired behavior:**
What should happen when the work is done, including edge cases and error conditions.

**Key interfaces:**
- `TypeName`: what changes and why
- `functionName()` return type: current versus desired

**Acceptance criteria:**
- [ ] Specific, testable criterion

**Out of scope:**
- Adjacent thing that stays untouched
```

## Example (bug)

```markdown
## Agent Brief

**Category:** bug
**Summary:** Skill description truncation drops mid-word

**Current behavior:**
A description over 1024 characters is cut at exactly 1024, so it can end mid-word ("Use when the user wants to confi").

**Desired behavior:**
Truncation breaks at the last word boundary before the limit and appends "...", keeping the total within 1024.

**Key interfaces:**
- The `SkillMetadata` `description` field: no type change, but the logic that fills it respects word boundaries

**Acceptance criteria:**
- [ ] Descriptions up to 1024 characters are unchanged
- [ ] Longer ones end at a word boundary with "..." and total at most 1024 characters

**Out of scope:**
- Changing the limit; multi-line descriptions
```

For a PR, "Current behavior" lists what the diff already does and the gaps (missing error handling, missing tests), and "Key interfaces" says to reuse what the PR added rather than introduce a second.
