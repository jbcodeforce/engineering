"""Track A (analyze an existing repository), scripted end to end.

Chains the deterministic parts of: setup-skills -> domain-modeling ->
reverse-engineer-adr -> codebase-design. The model's judgement steps (naming
terms, choosing ADRs) are played by the test writing the files an agent would
write; what is checked is that each step's output is accepted by the next.
"""

from __future__ import annotations

import json

import pytest

from conftest import git, run

pytestmark = pytest.mark.paths

PROJECT = {
    "AGENTS.md": "# Agents\n",
    "pyproject.toml": '[project]\nname = "flink-ish"\ndependencies = ["sqlalchemy", "confluent-kafka"]\n',
    "tools/flink/__init__.py": "",
    "tools/flink/deploy.py": "# Raw SQL on purpose instead of an ORM: statements are generated.\ndef deploy(a, b, c, d):\n    return a\n\ndef undeploy(a):\n    return a\n",
    "tools/flink/state.py": "from tools.flink import deploy\n\ndef save(a):\n    return deploy.deploy(a, 1, 2, 3)\n\ndef load(a):\n    return deploy.undeploy(a)\n\ndef drop(a, b):\n    return deploy.deploy(a, b, 1, 2)\n",
    "tools/kafka/__init__.py": "",
    "tools/kafka/schemas.py": "def register(a):\n    total = 0\n    for i in a:\n        total += i\n    return total\n",
    "docker-compose.yml": "services:\n  k:\n    image: confluentinc/cp-kafka:7.8.0\n",
}

FLINK_GLOSSARY = "# Flink\n\nDeploys statements.\n\n## Language\n\n**Statement**:\nA unit of Flink SQL.\n\n**Statement group**:\nA set of **Statements** deployed together.\n_Avoid_: Pipeline\n"
KAFKA_GLOSSARY = "# Kafka\n\nTopics and schemas.\n\n## Language\n\n**Topic**:\nA named stream.\n"
DOMAIN_MAP = "# Domain Map\n\n## Contexts\n\n- [Flink](./tools/flink/GLOSSARY.md): deploys statements\n- [Kafka](./tools/kafka/GLOSSARY.md): topics and schemas\n"


def test_track_a_chain(make_repo):
    repo = make_repo(PROJECT, commit=True)
    git(repo, "remote", "add", "origin", "https://github.com/o/r.git")

    # Step 0: setup-skills
    assert run("setup-skills", "apply.py", cwd=repo).rc == 0
    assert (repo / "docs/agents/triage-labels.md").is_file(), "later skills read the label mapping"
    assert "## Agent skills" in (repo / "AGENTS.md").read_text()

    # Step 1: domain-modeling (the agent writes the glossaries and the map)
    (repo / "tools/flink/GLOSSARY.md").write_text(FLINK_GLOSSARY)
    (repo / "tools/kafka/GLOSSARY.md").write_text(KAFKA_GLOSSARY)
    (repo / "DOMAIN_MAP.md").write_text(DOMAIN_MAP)
    contexts = run("domain-modeling", "domain.py", "contexts", cwd=repo)
    assert contexts.rc == 0 and "mode: multi" in contexts.out
    assert run("domain-modeling", "domain.py", "lint", cwd=repo).rc == 0
    # setup-skills now sees the same contexts the domain skill reports
    explored = json.loads(run("setup-skills", "explore.py", "--json", "--root", str(repo)).out)
    assert len(explored["bounded_contexts"]) == 2

    # Step 2: reverse-engineer-adr: scan feeds the shortlist, domain.py writes the files
    scan = json.loads(run("reverse-engineer-adr", "scan.py", "--root", str(repo), "--json").out)
    assert scan["dependencies"]["orm"] and any("instead of an ORM" in c["text"] for c in scan["rationale_comments"])
    created = run("domain-modeling", "domain.py", "adr", "new", "Generate SQL by hand", "--context", "tools/flink", cwd=repo).out.strip()
    assert created == "tools/flink/docs/adr/0001-generate-sql-by-hand.md"
    assert run("domain-modeling", "domain.py", "lint", cwd=repo).rc == 1, "the unfilled placeholder must block"
    (repo / created).write_text("# Generate SQL by hand\n\nStatements are generated, so an ORM adds nothing (tools/flink/deploy.py:1).\n")
    assert run("domain-modeling", "domain.py", "lint", cwd=repo).rc == 0
    rescan = json.loads(run("reverse-engineer-adr", "scan.py", "--root", str(repo), "--json").out)
    assert [a["title"] for a in rescan["existing_adrs"]] == ["Generate SQL by hand"], "a second scan sees the ADR and will not duplicate it"

    # Step 3: codebase-design survey names the thin module and the overlap
    survey = json.loads(run("codebase-design", "survey.py", "--root", str(repo), "--json").out)
    assert "tools.flink.state" in {m["module"] for m in survey["ranked"] if m["shallow"]}

    # Gate: the vocabulary is usable by the next skills
    usage = json.loads(run("domain-modeling", "domain.py", "usage", "--json", cwd=repo).out)
    assert {t["term"] for t in usage["terms"]} == {"Statement", "Statement group", "Topic"}
