---
name: tdd
description: "Test-driven development: red, then green, one slice at a time, at agreed seams. Use when building features or fixing bugs test-first."
---

Build test-first, one vertical slice at a time. `tdd.py` sits next to this file (standard library only); run it as `python3 <skill-dir>/tdd.py`. It runs pytest, Maven or Gradle and reads the result, so the loop's gates are exit codes, not your judgement.

Read `GLOSSARY.md` (if present) so test names use the project's domain language, and respect the ADRs in the area you touch.

## Seams

Tests live at **seams** only: public boundaries where behaviour is observable without reaching inside. _Seam_, _interface_ and _adapter_ are the terms of the `codebase-design` skill.

Agree the seams before the first test: propose each with a line on what it catches and what it misses, and get the user's confirmation. A subagent takes them from the spec or ticket. Effort then lands on critical paths and complex logic, not on every edge case.

When the interface shape is itself in question (where the seam belongs, how deep the module is, how to make it testable), call the Skill tool with `codebase-design` and apply its vocabulary and principles.

## The loop

One slice = one seam, one behaviour. Each test is a **tracer bullet**: it answers what the last cycle taught you.

1. **Red.** Write one test through the seam. Take the expected value from an independent source: a literal, a worked example, the spec. Run `tdd.py run <target> --expect red`. Done when it exits 0, meaning the test fails on its assertion. State `broken` means it stopped before its assertion: stub the missing import, name or signature until it fails on the assertion.
2. **Green.** Write the least code that passes. Done when `tdd.py run <target> --expect green` exits 0, then `tdd.py run --expect green` for the whole suite.
3. **Lint.** Run `tdd.py lint <test files>`. Each WARN is a smell to justify or fix (see anti-patterns).

Refactoring belongs to the review stage (the `code-review` skill), after the loop.

## Anti-patterns

- **Implementation-coupled**: mocks internal collaborators, asserts on call counts, reads private members, or verifies through a side channel such as querying the database. The tell: the test breaks on a refactor that changed no behaviour.
- **Tautological**: the expected value is recomputed the way the code computes it, so the test passes by construction. Use an independent source.
- **Horizontal slicing**: all tests first, then all code. Bulk tests verify imagined behaviour and commit you to a structure before you understand the implementation. Work in **vertical slices**: one test, one implementation, repeat.

Examples and the pytest/JUnit idioms: [tests.md](tests.md). What to mock and how to design for it: [mocking.md](mocking.md).
