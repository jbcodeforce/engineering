# Out-of-scope knowledge base

`.out-of-scope/` holds one file per rejected **concept** (never per issue), so the reasoning survives the closed issue and a new request that matches a prior rejection surfaces the earlier decision instead of reopening the debate. `triage.py oos list` shows the concepts; `triage.py oos add CONCEPT --issue N --title T [--reason-file F]` creates the file, or appends to the existing one's "Prior requests".

## File format

A short design document in plain paragraphs, with code where it clarifies:

```markdown
# Dark Mode

This project does not support dark mode or user-facing theming.

## Why this is out of scope

The rendering pipeline assumes one palette resolved at build time. Supporting themes would need a theme context around the whole tree, per-component style resolution and a persistence layer for preferences: an architectural change away from the project's focus on content authoring.

## Prior requests

- #42: "Add dark mode support"
- #87: "Night theme for accessibility"
```

The file name is a recognisable kebab-case concept (`dark-mode.md`). The reason is substantive and durable: project scope, a technical constraint, a strategic choice. A temporary circumstance ("too busy now") is a deferral and has no file.

## When to check

Gathering context reads every file here. Matching is by concept ("night theme" matches `dark-mode.md`). On a match, tell the maintainer: "This resembles `.out-of-scope/dark-mode.md`; we rejected it because [reason]. Still the same view?" They may:

- **confirm**: `oos add` appends the issue to Prior requests, then close it;
- **reconsider**: delete or update the file, and triage the issue normally;
- **distinguish**: the requests are related but distinct, so triage normally.

## When to write

Only when an **enhancement** (never a bug) is rejected as `wontfix`, PRs included. A `wontfix` for "already implemented" is a built feature, not a rejection; the closing comment points to where it lives, and nothing goes here.
