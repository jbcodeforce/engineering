#!/usr/bin/env python3
"""Report step of the improve-codebase-architecture skill.

Turns a JSON list of deepening candidates into one self-contained HTML report
(Tailwind and Mermaid from CDNs, no other scripts), written to the OS temp
directory so nothing lands in the repo. Code owns the scaffold, the cards, the
badges and the vocabulary check; the model supplies the content and the
before/after diagrams. Standard library only.

Input format:
    {"repo": "name",
     "candidates": [{"id": "intake", "title": "Collapse the Order intake pipeline",
                     "strength": "Strong | Worth exploring | Speculative",
                     "category": "in-process | local-substitutable | ports & adapters | mock",
                     "files": ["..."], "problem": "one sentence", "solution": "one sentence",
                     "wins": ["Tests hit one interface"], "adr": "optional one line",
                     "before": "<html or <pre class=\\"mermaid\\">...</pre>", "after": "<html>"}],
     "top": {"id": "intake", "why": "one sentence"}}

Usage:
    python3 report.py CANDIDATES.json [--out PATH] [--open]

Exit code: 0 written (warnings are advice), 1 errors in the input, 2 unreadable input.
"""

from __future__ import annotations

import argparse
import datetime
import html
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

STRENGTH = {"Strong": "bg-emerald-100 text-emerald-800", "Worth exploring": "bg-amber-100 text-amber-800", "Speculative": "bg-slate-200 text-slate-700"}
CATEGORIES = {"in-process", "local-substitutable", "ports & adapters", "mock"}
REQUIRED = ("id", "title", "strength", "category", "files", "problem", "solution", "wins", "before", "after")
# Words the codebase-design glossary replaces: the report speaks one architecture language.
OFF_VOCABULARY = re.compile(r"\b(components?|services?|boundar(?:y|ies)|APIs?|cleaner|maintainab\w+|easier to \w+)\b", re.IGNORECASE)
MAX_WIN_WORDS = 6

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Architecture review for {repo}</title>
<script src="https://cdn.tailwindcss.com"></script>
<script type="module">
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
mermaid.initialize({{ startOnLoad: true, theme: "neutral", securityLevel: "loose" }});
</script>
<style>.seam {{ stroke-dasharray: 4 4; }} .leak {{ stroke: #dc2626; }} .deep {{ background: linear-gradient(135deg, #0f172a, #1e293b); }}</style>
</head>
<body class="bg-stone-50 text-slate-900 font-sans">
<main class="max-w-5xl mx-auto px-6 py-12 space-y-12">
<header>
<h1 class="font-serif text-3xl">Architecture review: {repo}</h1>
<p class="text-sm text-slate-500">{date} &middot; solid box = module &middot; dashed line = seam &middot; red arrow = leakage &middot; thick dark box = deep module</p>
</header>
<section id="candidates" class="space-y-10">
{cards}
</section>
<section id="top-recommendation" class="rounded-xl border-2 border-emerald-600 bg-white p-6">
<h2 class="font-serif text-2xl">Top recommendation</h2>
{top}
</section>
</main>
</body>
</html>
"""

CARD = """<article id="{id}" class="rounded-xl border border-slate-200 bg-white p-6 space-y-4">
<h2 class="font-serif text-2xl">{title}</h2>
<div class="flex gap-2 text-xs"><span class="rounded px-2 py-1 {badge}">{strength}</span><span class="rounded bg-indigo-100 text-indigo-800 px-2 py-1">{category}</span></div>
<p class="font-mono text-sm text-slate-600">{files}</p>
<div class="grid md:grid-cols-2 gap-4"><div><h3 class="text-xs uppercase tracking-wider text-slate-500">Before</h3>{before}</div><div><h3 class="text-xs uppercase tracking-wider text-slate-500">After</h3>{after}</div></div>
<p><strong>Problem.</strong> {problem}</p>
<p><strong>Solution.</strong> {solution}</p>
<ul class="list-disc pl-6">{wins}</ul>
{adr}
</article>"""


def validate(data: dict) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    candidates = data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return ["no candidates"], []
    ids = [c.get("id") for c in candidates]
    for c in candidates:
        cid = c.get("id", "?")
        for field in REQUIRED:
            if not c.get(field):
                errors.append(f"{cid}: missing {field}")
        if c.get("strength") and c["strength"] not in STRENGTH:
            errors.append(f"{cid}: strength must be one of {', '.join(STRENGTH)}")
        if c.get("category") and c["category"] not in CATEGORIES:
            errors.append(f"{cid}: category must be one of {', '.join(sorted(CATEGORIES))}")
        for side in ("before", "after"):
            if "<script" in str(c.get(side, "")).lower():
                errors.append(f"{cid}: {side} diagram must not contain scripts")
        for field in ("title", "problem", "solution", "adr"):
            for m in OFF_VOCABULARY.finditer(str(c.get(field, ""))):
                warnings.append(f"{cid}: '{m.group(0)}' in {field}; use the codebase-design terms (module, interface, seam, adapter, leverage, locality)")
        for w in c.get("wins", []):
            if len(str(w).split()) > MAX_WIN_WORDS:
                warnings.append(f"{cid}: win over {MAX_WIN_WORDS} words: {w}")
            for m in OFF_VOCABULARY.finditer(str(w)):
                warnings.append(f"{cid}: '{m.group(0)}' in a win; use the codebase-design terms")
    top = data.get("top") or {}
    if top.get("id") not in ids:
        errors.append("top.id must name one of the candidates")
    if not top.get("why"):
        errors.append("top.why is missing")
    return errors, warnings


def render(data: dict) -> str:
    e = html.escape
    cards = []
    for c in data["candidates"]:
        cards.append(CARD.format(
            id=e(c["id"]), title=e(c["title"]), strength=e(c["strength"]), badge=STRENGTH[c["strength"]], category=e(c["category"]),
            files=e(", ".join(c["files"])), before=c["before"], after=c["after"], problem=e(c["problem"]), solution=e(c["solution"]),
            wins="".join(f"<li>{e(w)}</li>" for w in c["wins"]),
            adr=f'<p class="rounded bg-amber-50 border border-amber-300 p-2 text-sm">{e(c["adr"])}</p>' if c.get("adr") else "",
        ))
    top = data["top"]
    title = next(c["title"] for c in data["candidates"] if c["id"] == top["id"])
    top_html = f'<p><a class="underline text-emerald-700" href="#{e(top["id"])}">{e(title)}</a>: {e(top["why"])}</p>'
    return PAGE.format(repo=e(data.get("repo", "repository")), date=datetime.date.today().isoformat(), cards="\n".join(cards), top=top_html)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("candidates", type=Path)
    parser.add_argument("--out", type=Path, help="output file (default: architecture-review-<timestamp>.html in the OS temp directory)")
    parser.add_argument("--open", action="store_true", help="open the report in the default browser")
    args = parser.parse_args()
    try:
        data = json.loads(args.candidates.read_text())
    except (OSError, ValueError) as e:
        print(f"cannot read {args.candidates}: {e}", file=sys.stderr)
        return 2
    errors, warnings = validate(data)
    for w in warnings:
        print(f"WARN  {w}")
    for err in errors:
        print(f"ERROR {err}")
    if errors:
        return 1
    out = args.out or Path(tempfile.gettempdir()) / f"architecture-review-{datetime.datetime.now():%Y%m%d-%H%M%S}.html"
    out.write_text(render(data), encoding="utf-8")
    print(out.resolve())
    if args.open:
        opener = {"darwin": "open", "win32": "start"}.get(sys.platform, "xdg-open")
        subprocess.run([opener, str(out)], check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
