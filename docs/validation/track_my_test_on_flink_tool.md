# Validation on  flink-tools-for-agents

Used pi dev and Qwen4-35B-A3B-text on M3

## setup-skill

1. The /setup-skill runs:
```sh
 python3 /Users/jerome/.claude/skills/setup-skills/apply.py --dry-run
```
1. Ask confirmation
1. Created:
    - docs/agents/issue-tracker.md — points agents at GitHub Issues via gh CLI
    - docs/agents/triage-labels.md — five canonical triage labels
    - docs/agents/domain.md — multi-context domain doc layout

 1. Modified:
 - AGENTS.md — appended the ## Agent skills block (tracker, labels, domain docs sections)

## Track A

### domain-modeling

1. Runs
    ```sh
    python3 /Users/jerome/.claude/skills/domain-modeling/domain.py contexts
    python3 /Users/jerome/.claude/skills/domain-modeling/domain.py show 2>&1 | head -120
    ```

    * Output
    ```
    Glossary exists in all 5 contexts. The skill says "if a glossary exists: perform an audit and leave valid entries as they are. Run show, lint, and usage,
    and report terms that are used in the code but have no entry, actual conflicts in Avoid hits, and lint findings. Only edit the erroneous parts."
    ```

    ```sh
    python3 /Users/jerome/.claude/skills/domain-modeling/domain.py show 2>&1 | tail -40; echo ===LINT===; python3 /Users/jerome/.claude/skills/domain-modeling/domain.py lint 2>&1
    ```

    * Output
    ```sh
    Skill: Glossary exists in all 5 contexts, lint passes with 0 errors. Next up is the audit step: report terms used in the code that have no entries, actual contradictions where Avoid hits, and lint detection results.
    ```

1. Ask confirmations on some terms and actions, then rerun: `python3 /Users/jerome/.claude/skills/domain-modeling/domain.py lint`

    * Output

    ```
    All changes applied and lint passes clean. Summary:

    1. tools/flink/GLOSSARY.md — added term:
        **Pipeline**:
        A set of interdependent **Statement**s that together deliver one streaming data workflow.
        
    2. tools/flink/cc_deploy/AGENTS.md:46 — "Run diagnostic continuous queries" → "Run diagnostic streaming queries" (the sole _Avoid_ contradiction for
        Streaming query)

    3. New terms added:
        - tools/kafka/GLOSSARY.md:
            - Connector — "A Confluent Cloud connector that moves records between a Topic and an external system."
            - Tableflow — "A Confluent Cloud feature that materializes a Topic's records into an Iceberg or Delta table in the data lake."
        - tools/dbt/GLOSSARY.md:
            - Shift-left — "The practice of pushing transformation logic from the Flink SQL DML layer into dbt models before deployment, so SQL is authored, tested
            and versioned early."

        Verification: domain.py lint → ok (5 glossary files, 0 errors); usage Pipeline → 37 files, 0 _Avoid_ hits.
        ```

### reverse-engineer-adr

* Outcomes:
```
All four ADRs updated with your confirmations, and domain.py lint exits 0:

 1. Sibling convention — ADR now records the confirmed rationale: one repo serves many projects, so the tool repo stays project-independent while each
    project carries its own docs/IaC/.gitignore/.env.
 2. Deploy ledger — ADR now states --rerun is the accepted recovery path for drift, not cluster-state trust.
 3. CDC envelope — ADR now records the need as source-side: columns for the matching schema.yml come from the after fields.
 4. sqlglot — ADR now marks the generic dialect as provisional, with the in-repo sqlglot extension for Flink flagged as the intent under review; if it
    lands, that ADR gets superseded.
 5. CI workflow rationale — nothing to do.
```

### codebase-design

Run it with Qwen4 on M3.

```
using /codebase-design, survey this repository and propose deepening candidates
```

Was able to identify 6 problems. 

### To spec

Creates 3 specs, with expected templates and user stories.

* Spec 1: Unify the Schema Registry helpers into a single shared module
* Spec 2: Table-driven element rendering (dbt_element_mgr)
* Spec 3: A shared confirm-write flow for Kafka CLIs

Creates issues in github.

## Track 2

### Implement an issue

* pi with  Qwen4 on M3. Prompt is:
```
using the /skill:implements implement the issue #1 in the issue tracker
```