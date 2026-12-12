# Deepening

How to deepen a cluster of shallow modules, given its dependencies. Uses the vocabulary in [SKILL.md](SKILL.md). `survey.py` reports the I/O per module as the first hint of the category:

| I/O hint | Likely category |
| --- | --- |
| none | in-process |
| `file`, `process-or-fs`, `database` with a local stand-in | local-substitutable |
| `network`, `database` served by another team | remote but owned, or true external (is the service yours?) |
| `clock-or-random`, `environment` | inject as a parameter; the module stays in-process |

## Dependency categories

The category decides how the deepened module is tested across its seam.

1. **In-process**: pure computation, in-memory state, no I/O. Merge the modules and test through the new interface. No adapter needed.
2. **Local-substitutable**: dependencies with a local stand-in (SQLite or Testcontainers for a database, `tmp_path` for the file system). The stand-in runs in the test suite, and the seam stays internal: no port at the module's external interface.
3. **Remote but owned**: your own services across a network (microservices, internal APIs, your own Kafka topics). Define a **port** at the seam; the deep module owns the logic and receives the transport as an **adapter**. Production gets the HTTP, gRPC or queue adapter, tests an in-memory one.
   _Recommendation shape_: "Define a port at the seam, with an HTTP adapter for production and an in-memory adapter for testing, so the logic sits in one deep module though it deploys across a network."
4. **True external**: third-party services (Stripe, Twilio, a SaaS API). The module takes the dependency as an injected port, and tests supply a fake adapter (see the `tdd` skill's `mocking.md`).

An internal seam stays internal: tests may use it, and the module's interface leaves it out.

## Replace the tests

- Delete the old unit tests of the shallow modules once tests exist at the deepened interface.
- Write the new tests at that interface and assert on observable outcomes, not internal state.
- A test that must change when the implementation changes is testing past the interface.
