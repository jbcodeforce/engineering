# GLOSSARY.md Format

`domain.py lint` checks the structure below (heading, `## Language`, one definition per term, no duplicates, no term that is also an `_Avoid_` synonym, bolded cross-references that resolve, definition length, no code or paths in definitions). The rules under Judgment are yours.

## Structure

```md
# {Context Name}

{One or two sentence description of what this context is and why it exists.}

## Language

**Order**:
{A one or two sentence description of the term}
_Avoid_: Purchase, transaction

**Invoice**:
A request for payment for an **Order**, sent to its **Customer** after delivery.
_Avoid_: Bill, payment request

**Customer**:
A person or organization that places an **Order**.
_Avoid_: Client, buyer, account
```

Optional trailing sections: `## Relationships` (how terms connect, as bullets) and `## Flagged ambiguities` (a term that was overloaded, and how it was resolved).

## Judgment

- **Be opinionated.** When multiple words exist for the same concept, pick the best one and list the others under `_Avoid_`.
- **Define what it IS, not what it does.**
- **Bold other glossary terms inside a definition** (`**Order**`), and let the sentence say how the two relate.
- **Admit only terms specific to this context.** General programming concepts (timeouts, error types, utility patterns) stay out even when the project uses them heavily. Ask of each candidate: unique to this context, or general programming?
- **Group terms under subheadings** when natural clusters emerge; a single cohesive area stays a flat list.

## Multiple contexts

A `DOMAIN_MAP.md` at the repo root lists the contexts and how they relate; `domain.py contexts` reads it and reports broken links. `domain.py context add` creates a context and registers it here.

```md
# Domain Map

## Contexts

- [Ordering](./src/ordering/GLOSSARY.md): receives and tracks customer orders
- [Billing](./src/billing/GLOSSARY.md): generates invoices and processes payments
- [Fulfillment](./src/fulfillment/GLOSSARY.md): manages warehouse picking and shipping

## Relationships

- **Ordering → Fulfillment**: Ordering emits `OrderPlaced` events; Fulfillment consumes them to start picking
- **Fulfillment → Billing**: Fulfillment emits `ShipmentDispatched` events; Billing consumes them to generate invoices
- **Ordering ↔ Billing**: Shared types for `CustomerId` and `Money`
```

Each context keeps its own `.agents/adr/` beside its glossary; system-wide decisions live in the root `.agents/adr/`.
