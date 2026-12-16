---
name: improve-codebase-architecture
description: "Find deepening opportunities in a codebase, present them as a visual HTML report, then grill the one you pick."
disable-model-invocation: true
---

Surface architectural friction and propose **deepening opportunities**: refactors that turn shallow modules into deep ones, for testability and AI-navigability. `report.py` sits next to this file (standard library only): `python3 <skill-dir>/report.py`.

Call the Skill tool with `codebase-design` first and use its terms exactly (module, interface, depth, seam, adapter, leverage, locality) with its principles (deletion test, the interface is the test surface, two adapters make a real seam). `GLOSSARY.md` names the seams, and ADRs in `.agents/adr/` record decisions to leave alone.

## Process

1. **Scope.** Take the direction the user named (a module, a subsystem, a pain point). With none, let history choose: the survey's hot spots are the modules that keep changing, so a deepening there pays off first. Read `GLOSSARY.md` and the ADRs of the area.

2. **Survey.** Run `python3 <codebase-design-skill-dir>/survey.py` (add `--root PATH` for another project) and read its flags, hot spots, overlap and clusters. Then spawn a sub-agent with a fresh context to walk the flagged modules and report friction: understanding one concept means bouncing between many small modules; a module is shallow; pure functions were extracted for testability while the bugs hide in how they are called (no locality); coupled modules leak across their seams; code is untested or hard to test through its interface. Apply the deletion test to every suspect: deleting it should concentrate complexity, not move it.

3. **Report.** Write the candidates to a JSON file in the format of `report.py`'s docstring, then run `report.py <file> --open`. Done when it exits 0 and prints the HTML path; judge each WARN (vocabulary, long wins). Diagram and style patterns: [HTML-REPORT.md](HTML-REPORT.md). A candidate that contradicts an ADR appears only when the friction justifies reopening it, marked in its `adr` line. Give the user the path, propose no interfaces yet, and ask which candidate to explore.

4. **Grill.** For the chosen candidate, call the Skill tool with `grilling` and `domain-modeling`, and walk the decision tree: constraints, dependencies, the shape of the deepened module, what sits behind the seam, which tests survive. Side effects happen as decisions land:
   - a deepened module named after a concept missing from `GLOSSARY.md` adds the term there, and sharpening a fuzzy term updates it on the spot;
   - a candidate rejected for a load-bearing reason gets an offered ADR ("record this so future reviews skip it?"), skipped for ephemeral or self-evident reasons;
   - exploring alternative interfaces calls the Skill tool with `codebase-design` for its design-it-twice pattern.
