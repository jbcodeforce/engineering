---
name: domain-modeling
description: Build and sharpen a project's domain model. Use when discussing codebase terminology, writing or editing a GLOSSARY.md, or recording or editing an ADR.
---

# Domain Modeling

Actively build and sharpen the project's domain model as you design: challenging terms, inventing edge-case scenarios, and writing the glossary and decisions down the moment they crystallise. Merely _reading_ `GLOSSARY.md` for vocabulary is a one-line habit any skill can do; this skill is for changing the model.

`domain.py` (next to this file) carries every rule code can decide, so the prose below covers judgment only. Run it as `python3 domain.py <command>`. It inspects the git root of the current directory; add `--root <project>` before the command to inspect another project:

| Command | Use |
| --- | --- |
| `contexts` | which glossaries and ADR folders exist (single repo-root context, or the contexts listed in `DOMAIN_MAP.md`) |
| `show [TERM ...]` | the current model: per context, description, terms with definitions and `_Avoid_` synonyms, and ADR titles |
| `usage [TERM ...]` | where each term and its `_Avoid_` synonyms appear in the repo |
| `lint` | glossary and ADR structure; fix every ERROR |
| `adr new TITLE [--context DIR]` | next-numbered ADR file, folder created on demand; `--context` is the context directory `contexts` prints, and repo-wide decisions omit it |
| `context add NAME --description TEXT [--dir DIR]` | new context: empty `GLOSSARY.md` plus its `DOMAIN_MAP.md` entry; a single-context repo is promoted to multi-context, its root glossary left in place |

Create `GLOSSARY.md` when the first term resolves. When several contexts exist, infer the one the topic belongs to; ask if unclear.

## Starting point

Run `contexts` first, then take the branch that fits:

- **No glossary yet** ("define the domains of this code base"): bootstrap from the code. Read `AGENTS.md` or `README.md` and the top-level layout, and treat each package, tool or service that owns its own vocabulary as a context. Several contexts get one `GLOSSARY.md` each plus a `DOMAIN_MAP.md`; one context gets a single root `GLOSSARY.md`. Draft the terms, then take them through the session steps below with the user. When no user is present, write the draft and report every inferred term as unconfirmed.
- **Glossary exists**: audit, and leave valid entries alone. Run `show`, `lint` and `usage`; report terms the code uses that have no entry, `_Avoid_` hits that are real contradictions, and lint findings; edit only what is wrong.
- **New context in an existing project** ("add a context for X"): a context owns vocabulary no existing glossary should hold, so first confirm the terms are absent from every existing glossary. Confirm the name, directory and a one-sentence description with the user, run `context add`, then draft its terms through the session steps below and run `lint`. Say when this promoted the repo to multi-context.

## During the session

### Challenge against the glossary

When the user's term conflicts with `GLOSSARY.md`, call it out at once: "Your glossary defines 'cancellation' as X, but you seem to mean Y. Which is it?"

### Sharpen fuzzy language

For a vague or overloaded term, propose a precise canonical term: "You're saying 'account': do you mean the Customer or the User?"

### Discuss concrete scenarios

Stress-test domain relationships with invented scenarios that probe edge cases and force precise boundaries between concepts.

### Cross-reference with code

Run `usage` for the terms in play; every `_Avoid_` hit is a candidate contradiction. When the user states how something works, check the code agrees and surface a mismatch: "Your code cancels entire Orders, but you just said partial cancellation is possible. Which is right?"

### Update GLOSSARY.md inline

Capture each term the moment it resolves, in the [GLOSSARY-FORMAT.md](GLOSSARY-FORMAT.md) shape. `GLOSSARY.md` is a glossary only: terms and meanings, free of implementation detail, spec, or scratch notes. Run `lint` after each edit.

### Offer ADRs sparingly

Offer an ADR when the decision is **hard to reverse**, **surprising without context**, and a **real trade-off**, all three; otherwise skip. [ADR-FORMAT.md](ADR-FORMAT.md) holds the criteria and the template. Create the file with `adr new`, fill its placeholder, then run `lint`.
