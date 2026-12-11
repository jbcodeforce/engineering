---
name: to-spec
description: "Turn the current conversation into a spec and publish it to the project issue tracker: no interview, just synthesis of what you've already discussed."
disable-model-invocation: true
---

Take the current conversation and codebase understanding and produce a spec. Do NOT interview the user: one check-in message (step 2), then write.

Scripts sit next to this file (standard library only). Run them with `python3 <skill-dir>/<script>`.

## Process

1. **Preflight.** Run `preflight.py --title "<few words on the subject>"`. It reports the issue tracker, the triage label mapping, the glossary terms, the ADRs and possible duplicate issues.
   - If it says the tracker is not configured, tell the user to run `/setup-skills` and stop.
   - If a possible duplicate matches, tell the user and ask whether to update it instead.
   - Explore the code the feature touches, if you haven't already. Use the glossary's terms and respect the ADRs.

2. **One check-in message** with:
   - **Seams**: where tests attach. Prefer existing seams and the highest level; the ideal is one.
   - **Assumptions**: every decision you are about to write that the user did not make, each as "my pick, because ...".
   - **Open questions**: anything that would change what gets built that you cannot settle. Keep it to the ones that matter.

   Wait for the answer, fold it in, and do not ask again.

3. **Write** the spec to a scratch file using the template below.

4. **Lint.** Run `lint_spec.py <file>` and fix every ERROR. Fix the warnings that you agree with.

5. **Publish.** Run `publish.py <file> --title "<title>"`. It re-lints, files the spec in the tracker with `ready-for-agent`, or with `needs-info` when the spec has open questions, and prints the URL. To update an existing GitHub issue instead of creating one, add `--issue <number>`; it replaces the body and title and adds the label, but never removes an old one, so tell the user to drop a stale `needs-info` by hand. Report the URL, the label applied, and any assumptions the user should re-check. Never commit or push.

<spec-template>

## Problem Statement

The problem that the user is facing, from the user's perspective.

## Solution

The solution to the problem, from the user's perspective.

## User Stories

A numbered list, grouped under `###` theme headings when it helps. Each story in the form:

1. As an <actor>, I want a <feature>, so that <benefit>

<user-story-example>
1. As a mobile bank customer, I want to see balance on my accounts, so that I can make better informed decisions about my spending
</user-story-example>

Cover every behavior of the feature, once. Roughly 10 to 25 stories; merge near-duplicates. Every story must be testable, because the Testing Decisions are derived from them.

## Implementation Decisions

A list of the decisions that were made:

- The modules that will be built or modified, and their interfaces
- Technical clarifications from the developer
- Architectural decisions
- Schema changes, API contracts, specific interactions

Contract identifiers (environment variables, command-line flags, schema field names) are fine. Do NOT include file paths or code snippets: they go stale quickly.

Exception: if a prototype produced a snippet that encodes a decision more precisely than prose can (state machine, reducer, schema, type shape), inline it within the relevant decision and note briefly that it came from a prototype. Trim to the decision-rich parts.

### Assumptions

Decisions you filled in that the user did not make, each with a one-line reason. If there are none, write "None".

## Testing Decisions

- What makes a good test here: external behavior only, not implementation details
- The seam(s) tested, as agreed in the check-in
- The behaviors to cover, derived from the user stories
- Prior art for the tests (similar tests in the codebase), or "none yet"

## Out of Scope

The things that are out of scope for this spec.

## Further Notes

Anything else worth knowing, including **glossary gaps**: domain terms the spec uses that the glossary does not define yet, so they can be added.

### Open Questions

Only if something is still unresolved: it gets the spec filed as `needs-info`. Omit this heading otherwise.

</spec-template>
