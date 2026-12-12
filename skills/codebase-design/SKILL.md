---
name: codebase-design
description: "Deep-module vocabulary (module, interface, seam, adapter, depth) for designing interfaces, finding deepening candidates, placing seams and making code testable."
---

Design **deep modules**: a lot of behaviour behind a small interface, placed at a clean seam, testable through that interface. The payoff is leverage for callers, locality for maintainers, and testability for everyone. Use the terms below exactly; swapping in "component", "service", "API" or "boundary" defeats the shared language.

## Glossary

**Module**: anything with an interface and an implementation, at any scale: a function, class, package or tier-spanning slice. _Avoid_: unit, component, service.

**Interface**: everything a caller must know to use the module correctly: the signature, plus invariants, ordering, error modes, required configuration and performance. _Avoid_: API, signature (type-level only).

**Implementation**: the code inside a module. Distinct from **Adapter**: a small adapter can have a large implementation (a Postgres repo), and a large adapter a small one (an in-memory fake). Say "adapter" when the seam is the topic, "implementation" otherwise.

**Depth**: leverage at the interface, the behaviour a caller or test exercises per unit of interface learned. **Deep**: much behaviour behind a small interface. **Shallow**: an interface nearly as complex as its implementation.

**Seam** _(Michael Feathers)_: a place where behaviour can change without editing in that place; the location where a module's interface lives. Where the seam goes is a design decision apart from what sits behind it. _Avoid_: boundary (overloaded with DDD's bounded context).

**Adapter**: a concrete thing that satisfies an interface at a seam; names a role, not a substance.

**Leverage**: what callers get from depth: one implementation pays back across N call sites and M tests.

**Locality**: what maintainers get from depth: change, bugs and verification concentrate in one place.

## Principles

- **Depth belongs to the interface.** A deep module may be built from small swappable parts, as long as they stay out of its interface. It can keep **internal seams** (private, used by its own tests) beside its **external seam**.
- **Deletion test.** Imagine deleting the module. Complexity that vanishes means a pass-through; complexity that reappears across N callers means the module earned its keep.
- **The interface is the test surface.** Callers and tests cross the same seam; a test that must reach past it signals a module of the wrong shape.
- **One adapter is a hypothetical seam; two adapters make a real one.** Introduce a seam when something varies across it, typically production and test.
- **Narrow the interface.** Ask of every interface: fewer methods? simpler parameters? more complexity hidden inside?

## Designing for testability

1. **Accept dependencies.** `def process_order(order, payment_gateway)`, not a body that builds `StripeGateway()` itself.
2. **Return results.** `def calculate_discount(cart) -> Discount`, not a function that mutates `cart.total`.
3. **Keep the surface small.** Fewer methods mean fewer tests; fewer parameters mean simpler setup.

## Finding candidates

Run `python3 <skill-dir>/survey.py [--root PATH]` (Python sources; needs no install). Per module it reports interface surface, statements behind it, pass-through functions, fan-in and the I/O touched (the hint for the dependency category in [DEEPENING.md](DEEPENING.md)), plus three flags and two lists:

- **SHALLOW**: little behaviour per unit of interface. **WIDE**: a very large surface, often several concerns in one module. **CLI**: an argparse or Typer entry point, never SHALLOW, since its options inflate the interface by design.
- A function with many parameters is listed under its module as a wide function.
- **Clusters** of shallow modules that import each other, and **public names defined in several modules**, which show overlap to merge.

The flags are triage. Confirm each candidate with the deletion test by reading the code, then report the top three at most, each as modules, problem, dependency category, and proposed interface, and ask which to explore.

For Java, ask the survey's questions by hand: how many public methods and parameters against how much logic behind them; which methods only delegate to one other call; which have eight or more parameters; which public names several classes define; who calls the module; and which I/O it touches (JDBC, HTTP clients, Kafka, files), which gives its dependency category.

## Going deeper

- [DEEPENING.md](DEEPENING.md): deepen a cluster given its dependency category, and replace its tests.
- [DESIGN-IT-TWICE.md](DESIGN-IT-TWICE.md): design the interface several radically different ways with parallel sub-agents, then compare on depth, locality and seam placement.
