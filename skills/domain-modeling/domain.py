#!/usr/bin/env python3
"""Deterministic half of the domain-modeling skill.

Does what code can decide so the model spends judgement only on the language:
discovers contexts, lints glossaries and ADRs, scaffolds the next numbered ADR,
and finds where glossary terms (and their _Avoid_ synonyms) appear in the repo.
Standard library only.

Usage:
    python3 domain.py [--root PROJECT] contexts [--json]
    python3 domain.py [--root PROJECT] lint [--json]
    python3 domain.py [--root PROJECT] usage [TERM ...] [--json]
    python3 domain.py [--root PROJECT] show [TERM ...] [--json]
    python3 domain.py [--root PROJECT] adr new TITLE [--context DIR]
    python3 domain.py [--root PROJECT] context add NAME --description TEXT [--dir DIR]

--root points at the project to inspect, for running from another directory. It
defaults to the git root of the current directory; a relative --context is
resolved against the project root.

Exit code: 0 ok, 1 lint errors, 2 bad invocation.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ADR_DIR = Path(".agents") / "adr"  # the one place the ADR location is defined; change it here
MAX_DEFINITION_SENTENCES = 2
MAX_ADR_SENTENCES = 3
ADR_NAME = re.compile(r"^(\d{4})-[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
TERM = re.compile(r"^\*\*(.+?)\*\*:\s*(.*)$")
AVOID = re.compile(r"^_Avoid_:\s*(.+)$")
BOLD = re.compile(r"\*\*(.+?)\*\*")
MAP_LINK = re.compile(r"\[([^\]]+)\]\(([^)]+GLOSSARY\.md)\)")
CODEISH = re.compile(r"`|\b[\w./-]+\.(?:py|tsx?|jsx?|json|toml|ya?ml|sh)\b|(?<![\w/])(?:src|docs|tests?|scripts)/")
GLOSSARY_SECTIONS = {"Language", "Relationships", "Flagged ambiguities"}
ADR_SECTIONS = {"Considered Options", "Consequences"}
MAP_NAME = "DOMAIN_MAP.md"
DOMAIN_DOC = ADR_DIR.parent / "domain.md"  # the doc setup-skills writes; its name appears in the agent file's Domain docs line
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".scratch", "target", "build", "dist", "site", "fixtures", "testdata", "__snapshots__", ".bob", ".claude", ".agents", ".pytest_cache"}
GENERATED = {"manifest.json", "package-lock.json", "uv.lock", "poetry.lock", "yarn.lock", "pnpm-lock.yaml", "Cargo.lock"}
DEFAULT_MAX_HITS = 15
TEXT_SUFFIXES = {".py", ".md", ".ts", ".tsx", ".js", ".jsx", ".json", ".toml", ".yaml", ".yml", ".sh", ".sql", ".java", ".go", ".rs", ".kt"}


def repo_root(start: Path | None = None) -> Path:
    """The git toplevel of `start` (default: cwd), or `start` itself outside a repo."""
    # Intent: anchor every path lookup to one project root, even when run outside git.
    start = (start or Path.cwd()).resolve()
    try:
        out = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True)
        return Path(out.stdout.strip())
    except (OSError, subprocess.CalledProcessError):
        return start


def forms(word: str) -> str:
    """Regex matching `word` and its plural (`group` -> groups, `query` -> queries)."""
    # Intent: treat a term and its plural as the same term, so matching is not defeated by inflection.
    w = re.escape(word)
    return w[:-1] + "(?:y|ies)" if word.lower().endswith("y") else w + "(?:s|es)?"


def is_known(ref: str, names: set[str]) -> bool:
    """True when a bolded reference names a defined term, singular or plural."""
    # Intent: let lint flag bolded cross-references that point at no defined term.
    return any(re.fullmatch(forms(n), ref, re.IGNORECASE) for n in names)


def discover(root: Path) -> dict:
    """Contexts as {name, glossary, adr_dir}; the system-wide ADR dir is root/.agents/adr."""
    # Intent: decide once whether the project is multi-context (DOMAIN_MAP.md), single (GLOSSARY.md) or
    # has no domain docs, so every command works from the same list of contexts.
    contexts: list[dict] = []
    problems: list[str] = []
    gmap = root / MAP_NAME
    if gmap.is_file():
        for name, link in MAP_LINK.findall(gmap.read_text(encoding="utf-8")):
            glossary = (gmap.parent / link).resolve()
            if not glossary.is_file():
                problems.append(f"{gmap.name} links to missing {link}")
                continue
            contexts.append({"name": name, "glossary": str(glossary), "adr_dir": str(glossary.parent / ADR_DIR)})
        mode = "multi"
    elif (root / "GLOSSARY.md").is_file():
        contexts.append({"name": root.name, "glossary": str(root / "GLOSSARY.md"), "adr_dir": str(root / ADR_DIR)})
        mode = "single"
    else:
        mode = "none"
    return {"mode": mode, "root": str(root), "system_adr_dir": str(root / ADR_DIR), "contexts": contexts, "problems": problems}


def parse_glossary(path: Path) -> dict:
    """{title, intro, sections, terms: [{term, definition, avoid, line}]}."""
    # Intent: turn a glossary's markdown into structured data once, so lint, show and usage
    # do not each re-parse it. Fenced code is skipped so examples are not read as terms.
    title, section, current = None, None, None
    sections: list[str] = []
    terms: list[dict] = []
    intro: list[str] = []
    in_fence = False
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        if in_fence:
            continue
        if line.startswith("# ") and title is None:
            title = line[2:].strip()
        elif line.startswith("## "):
            section = line[3:].strip()
            sections.append(section)
            current = None
        elif section == "Language":
            m, a = TERM.match(line), AVOID.match(line)
            if m:
                current = {"term": m.group(1).strip(), "definition": m.group(2).strip(), "avoid": [], "line": n}
                terms.append(current)
            elif a and current is not None:
                current["avoid"] = [s.strip() for s in a.group(1).split(",") if s.strip()]
            elif current is not None and line.strip() and not line.startswith("#"):
                current["definition"] = (current["definition"] + " " + line.strip()).strip()
        elif section is None and title and line.strip():
            intro.append(line.strip())
    return {"title": title, "intro": " ".join(intro), "sections": sections, "terms": terms}


def sentence_count(text: str) -> int:
    # Intent: give lint a cheap length measure to enforce the "short definition / short ADR" rules.
    return len([s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s])


def lint_glossary(path: Path) -> list[tuple[str, int, str]]:
    # Intent: keep a glossary structurally sound and domain-only: required sections, unique terms,
    # short definitions, no code, no term that is also an _Avoid_ synonym, no dangling bold references.
    out: list[tuple[str, int, str]] = []
    g = parse_glossary(path)
    if not g["title"]:
        out.append(("ERROR", 1, "missing `# Context name` heading"))
    elif not g["intro"]:
        out.append(("WARN", 1, "missing one or two sentence context description"))
    if "Language" not in g["sections"]:
        out.append(("ERROR", 1, "missing `## Language` section"))
    for s in g["sections"]:
        if s not in GLOSSARY_SECTIONS:
            out.append(("WARN", 1, f"unknown section '{s}'"))
    names: dict[str, int] = {}
    avoided: dict[str, str] = {}
    for t in g["terms"]:
        key = t["term"].lower()
        if key in names:
            out.append(("ERROR", t["line"], f"duplicate term '{t['term']}' (first at line {names[key]})"))
        names[key] = t["line"]
        if not t["definition"]:
            out.append(("ERROR", t["line"], f"term '{t['term']}' has no definition"))
        elif sentence_count(t["definition"]) > MAX_DEFINITION_SENTENCES:
            out.append(("WARN", t["line"], f"'{t['term']}' definition exceeds {MAX_DEFINITION_SENTENCES} sentences"))
        if CODEISH.search(t["definition"]):
            out.append(("WARN", t["line"], f"'{t['term']}' definition mentions code or a path; keep implementation out of the glossary"))
        for a in t["avoid"]:
            avoided[a.lower()] = t["term"]
    for t in g["terms"]:
        if t["term"].lower() in avoided:
            out.append(("ERROR", t["line"], f"'{t['term']}' is defined and also listed under _Avoid_ of '{avoided[t['term'].lower()]}'"))
        for ref in BOLD.findall(t["definition"]):
            if not is_known(ref, set(names)):
                out.append(("WARN", t["line"], f"'{t['term']}' bolds '{ref}', which is not a defined term"))
    return out


def lint_adr_dir(adr_dir: Path) -> list[tuple[str, str, str]]:
    # Intent: keep ADRs numbered uniquely, titled, short and free of unfilled scaffold text,
    # with detail confined to the known sections.
    out: list[tuple[str, str, str]] = []
    seen: dict[str, str] = {}
    for p in sorted(adr_dir.glob("*.md")):
        m = ADR_NAME.match(p.name)
        if not m:
            out.append(("ERROR", p.name, "name must be NNNN-kebab-slug.md"))
            continue
        if m.group(1) in seen:
            out.append(("ERROR", p.name, f"number {m.group(1)} also used by {seen[m.group(1)]}"))
        seen[m.group(1)] = p.name
        text = p.read_text(encoding="utf-8")
        lines = text.splitlines()
        if not lines or not lines[0].startswith("# "):
            out.append(("ERROR", p.name, "first line must be `# Decision title`"))
        if "TODO:" in text:
            out.append(("ERROR", p.name, "unfilled TODO placeholder"))
        body = re.split(r"^## ", "\n".join(lines[1:]), maxsplit=1, flags=re.MULTILINE)[0]
        if sentence_count(body) > MAX_ADR_SENTENCES:
            out.append(("WARN", p.name, f"summary exceeds {MAX_ADR_SENTENCES} sentences; move detail to Considered Options or Consequences"))
        for s in re.findall(r"^## (.+)$", text, flags=re.MULTILINE):
            if s.strip() not in ADR_SECTIONS:
                out.append(("WARN", p.name, f"unknown section '{s.strip()}'"))
    return out


def adr_dirs(info: dict) -> list[Path]:
    # Intent: list each existing ADR folder once (system-wide plus per-context), so callers never lint or index one twice.
    dirs = [Path(info["system_adr_dir"])] + [Path(c["adr_dir"]) for c in info["contexts"]]
    seen, out = set(), []
    for d in dirs:
        if d.is_dir() and d not in seen:
            seen.add(d)
            out.append(d)
    return out


def repo_files(root: Path, exclude: set[Path], globs: list[str] | None = None) -> list[Path]:
    """Text files worth searching: tracked or untracked, minus generated files, fixtures, agent notes and `--exclude` globs."""
    # Intent: search only human-written source so usage counts are not inflated by noise.
    # Prefer git's file list (honours .gitignore); fall back to a plain walk outside a repo.
    try:
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=root, capture_output=True, text=True, check=True)
        files = [root / f for f in out.stdout.splitlines()]
    except (OSError, subprocess.CalledProcessError):
        files = [p for p in root.rglob("*") if p.is_file()]
    keep = []
    for p in files:
        rel = p.relative_to(root)
        if SKIP_DIRS & set(rel.parts[:-1]) or p.name in GENERATED or ".min." in p.name or any(rel.match(g) for g in globs or []):
            continue
        if p.suffix in TEXT_SUFFIXES and p.is_file() and p.resolve() not in exclude:
            keep.append(p)
    return keep


def usage(info: dict, only: list[str], globs: list[str] | None = None, max_hits: int = DEFAULT_MAX_HITS) -> dict:
    # Intent: show how far the codebase follows the glossary: how many files use each canonical term,
    # and where a forbidden _Avoid_ synonym still appears. The glossary and ADRs are excluded since they define the words.
    root = Path(info["root"])
    wanted = {w.lower() for w in only}
    entries = []
    exclude = {Path(c["glossary"]).resolve() for c in info["contexts"]} | {(root / MAP_NAME).resolve()}
    for d in adr_dirs(info):
        exclude |= {p.resolve() for p in d.glob("*.md")}
    for c in info["contexts"]:
        for t in parse_glossary(Path(c["glossary"]))["terms"]:
            if wanted and t["term"].lower() not in wanted:
                continue
            entries.append({"context": c["name"], "term": t["term"], "avoid": t["avoid"]})
    files = repo_files(root, exclude, globs)
    for e in entries:
        canon = re.compile(rf"\b{forms(e['term'])}\b", re.IGNORECASE)
        avoid = [re.compile(rf"\b{forms(a)}\b", re.IGNORECASE) for a in e["avoid"]]
        e["canonical_files"], e["avoid_hits"], e["avoid_hits_total"] = 0, [], 0
        for f in files:
            try:
                lines = f.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeDecodeError):
                continue
            if any(canon.search(line) for line in lines):
                e["canonical_files"] += 1
            for n, line in enumerate(lines, start=1):
                for a, rx in zip(e["avoid"], avoid):
                    if rx.search(line):
                        e["avoid_hits_total"] += 1
                    if rx.search(line) and len(e["avoid_hits"]) < max_hits:
                        e["avoid_hits"].append({"synonym": a, "where": f"{f.relative_to(root)}:{n}", "text": line.strip()[:100]})
    return {"terms": entries}


def show(info: dict, only: list[str]) -> dict:
    """Current domain model: per context its description, terms and ADR titles."""
    # Intent: give a reader (or the model) the whole domain language in one call, instead of opening each file.
    root = Path(info["root"])
    wanted = {w.lower() for w in only}
    out = []
    for c in info["contexts"]:
        g = parse_glossary(Path(c["glossary"]))
        terms = [t for t in g["terms"] if not wanted or t["term"].lower() in wanted]
        adrs = []
        adr_dir = Path(c["adr_dir"])
        if adr_dir.is_dir():
            for p in sorted(adr_dir.glob("*.md")):
                first = p.read_text(encoding="utf-8").splitlines()[:1]
                adrs.append({"file": str(p.relative_to(root)), "title": first[0][2:].strip() if first and first[0].startswith("# ") else p.stem})
        out.append({"context": c["name"], "glossary": str(Path(c["glossary"]).relative_to(root)), "description": g["intro"], "terms": terms, "adrs": adrs})
    return {"mode": info["mode"], "contexts": out}


def new_adr(info: dict, title: str, context: str | None) -> Path:
    # Intent: let code own ADR numbering and filename slug so numbers never collide;
    # the body is left as a TODO for the author, which lint rejects until it is filled.
    root = Path(info["root"])
    base = (root / context).resolve() if context else root
    adr_dir = base / ADR_DIR
    adr_dir.mkdir(parents=True, exist_ok=True)
    numbers = [int(m.group(1)) for p in adr_dir.glob("*.md") if (m := ADR_NAME.match(p.name))]
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    if not slug:
        raise SystemExit("title must contain letters or digits")
    path = adr_dir / f"{max(numbers, default=0) + 1:04d}-{slug}.md"
    path.write_text(f"# {title}\n\nTODO: 1-3 sentences: the context, what we decided, and why.\n", encoding="utf-8")
    return path


def add_context(info: dict, name: str, directory: str | None, description: str) -> list[Path]:
    # Intent: let a project grow a new bounded context after setup. Code owns the paths and the
    # DOMAIN_MAP.md link syntax; a single-context repo is promoted without moving its root glossary.
    root = Path(info["root"])
    if info["mode"] == "none":
        raise ValueError("no GLOSSARY.md or DOMAIN_MAP.md: bootstrap the first glossary instead of adding a context")
    if name.lower() in {c["name"].lower() for c in info["contexts"]}:
        raise ValueError(f"context '{name}' already exists")
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    target = (root / (directory or slug)).resolve()
    if target == root or not target.is_relative_to(root):
        raise ValueError("--dir must be a directory inside the project root, not the root itself")
    glossary = target / "GLOSSARY.md"
    if glossary.exists():
        raise ValueError(f"{glossary.relative_to(root)} already exists")
    link = f"- [{name}](./{glossary.relative_to(root).as_posix()}): {description}"
    gmap = root / MAP_NAME
    if info["mode"] == "multi":
        lines = gmap.read_text(encoding="utf-8").splitlines()
        heads = [i for i, line in enumerate(lines) if line.strip() == "## Contexts"]
        if heads:
            end = next((i for i in range(heads[0] + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
            while end > heads[0] + 1 and not lines[end - 1].strip():
                end -= 1
            lines.insert(end, link)
        else:
            lines += ["", "## Contexts", "", link]
        gmap.write_text("\n".join(lines) + "\n", encoding="utf-8")
    else:
        existing = info["contexts"][0]
        intro = parse_glossary(Path(existing["glossary"]))["intro"]
        first = f"- [{existing['name']}](./{Path(existing['glossary']).relative_to(root).as_posix()})" + (f": {intro}" if intro else "")
        gmap.write_text(f"# Domain Map\n\n## Contexts\n\n{first}\n{link}\n", encoding="utf-8")
        for agent_file in ("AGENTS.md", "CLAUDE.md"):  # the Domain docs line setup-skills wrote must stop saying single-context
            p = root / agent_file
            old = f"Single-context. See `{DOMAIN_DOC.as_posix()}`."
            if p.is_file() and old in (text := p.read_text(encoding="utf-8")):
                p.write_text(text.replace(old, f"Multi-context: see `{MAP_NAME}` and `{DOMAIN_DOC.as_posix()}`."), encoding="utf-8")
                break
    target.mkdir(parents=True, exist_ok=True)
    glossary.write_text(f"# {name}\n\n{description}\n\n## Language\n", encoding="utf-8")
    return [glossary, gmap]


def main() -> int:
    # Intent: expose the checks above as one CLI with stable exit codes (0 ok, 1 lint errors, 2 bad invocation)
    # and a --json mode, so both humans and agents can consume the results.
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=None, help="project to inspect (default: git root of the current directory)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("contexts", "lint", "usage", "show"):
        p = sub.add_parser(name)
        p.add_argument("--json", action="store_true")
        if name in ("usage", "show"):
            p.add_argument("terms", nargs="*")
        if name == "usage":
            p.add_argument("--exclude", action="append", default=[], metavar="GLOB", help="skip files matching this glob (repeatable)")
            p.add_argument("--max-hits", type=int, default=DEFAULT_MAX_HITS, help=f"_Avoid_ hits listed per term (default {DEFAULT_MAX_HITS}); the total is always counted")
    adr = sub.add_parser("adr").add_subparsers(dest="adr_cmd", required=True).add_parser("new")
    adr.add_argument("title")
    adr.add_argument("--context", help="context directory (default: repo root)")
    ctx = sub.add_parser("context").add_subparsers(dest="context_cmd", required=True).add_parser("add")
    ctx.add_argument("name")
    ctx.add_argument("--description", required=True, help="one or two sentences: what the context is and why it exists")
    ctx.add_argument("--dir", help="context directory relative to the project root (default: slug of NAME)")
    args = parser.parse_args()

    if args.root is not None and not args.root.is_dir():
        print(f"--root {args.root} is not a directory", file=sys.stderr)
        return 2
    info = discover(repo_root(args.root))

    if args.cmd == "contexts":
        if args.json:
            print(json.dumps(info, indent=2))
        else:
            print(f"mode: {info['mode']}")
            for c in info["contexts"]:
                ctx = Path(c["glossary"]).parent.relative_to(info["root"])
                print(f"{c['name']}: {Path(c['glossary']).relative_to(info['root'])}  adr: {Path(c['adr_dir']).relative_to(info['root'])}  (adr new --context {ctx})")
            print(f"system adr: {Path(info['system_adr_dir']).relative_to(info['root'])}  (adr new, no --context)")
            for p in info["problems"]:
                print(f"ERROR {p}")
        return 1 if info["problems"] else 0

    if args.cmd == "lint":
        results: list[dict] = [{"level": "ERROR", "file": MAP_NAME, "line": 0, "message": p} for p in info["problems"]]
        if info["mode"] == "none":
            results.append({"level": "WARN", "file": ".", "line": 0, "message": "no GLOSSARY.md or DOMAIN_MAP.md"})
        for c in info["contexts"]:
            for level, line, msg in lint_glossary(Path(c["glossary"])):
                results.append({"level": level, "file": str(Path(c["glossary"]).relative_to(info["root"])), "line": line, "message": msg})
        for d in adr_dirs(info):
            for level, name, msg in lint_adr_dir(d):
                results.append({"level": level, "file": str((d / name).relative_to(info["root"])), "line": 0, "message": msg})
        if args.json:
            print(json.dumps(results, indent=2))
        else:
            for r in results:
                print(f"{r['level']:5} {r['file']}:{r['line']} {r['message']}")
            errors = sum(r["level"] == "ERROR" for r in results)
            checked = f"{len(info['contexts'])} glossary file(s), {len(adr_dirs(info))} ADR folder(s)"
            print(f"ok: {checked} checked" if not results else f"{errors} error(s), {len(results) - errors} warning(s) in {checked}")
        return 1 if any(r["level"] == "ERROR" for r in results) else 0

    if args.cmd == "show":
        result = show(info, args.terms)
        if args.json:
            print(json.dumps(result, indent=2))
        elif not result["contexts"]:
            print("no GLOSSARY.md or DOMAIN_MAP.md found")
        else:
            for c in result["contexts"]:
                print(f"# {c['context']} ({c['glossary']})")
                if c["description"]:
                    print(c["description"])
                for t in c["terms"]:
                    print(f"\n{t['term']}: {t['definition']}")
                    if t["avoid"]:
                        print(f"  avoid: {', '.join(t['avoid'])}")
                if c["adrs"]:
                    print("\nDecisions:")
                    for a in c["adrs"]:
                        print(f"  {a['file']}: {a['title']}")
                print()
        return 0

    if args.cmd == "usage":
        result = usage(info, args.terms, args.exclude, args.max_hits)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            for e in result["terms"]:
                print(f"{e['term']} [{e['context']}]: in {e['canonical_files']} files; {e['avoid_hits_total']} _Avoid_ hits")
                for h in e["avoid_hits"]:
                    print(f"  avoid '{h['synonym']}' {h['where']}: {h['text']}")
                if e["avoid_hits_total"] > len(e["avoid_hits"]):
                    print(f"  ... {e['avoid_hits_total'] - len(e['avoid_hits'])} more (--max-hits, or --exclude GLOB to drop noisy paths)")
        return 0

    if args.cmd == "context":
        try:
            created = add_context(info, args.name, args.dir, args.description)
        except ValueError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        for p in created:
            print(p.relative_to(info["root"]))
        return 0

    path = new_adr(info, args.title, args.context)
    print(path.relative_to(info["root"]) if path.is_relative_to(info["root"]) else path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
