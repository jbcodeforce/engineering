# Diagrams and style for the report

`report.py` writes the page: scaffold, header legend, candidate cards, badges, top recommendation. The `before` and `after` fields of each candidate hold the diagrams, as HTML fragments, and carry the weight of the card. Pick the pattern that fits each candidate and vary them. Fragments hold no scripts; Mermaid renders `<pre class="mermaid">` blocks.

## Patterns

- **Mermaid graph**, for graph-shaped structure (call flow, dependencies, sequences such as "6 round-trips, now 1"). Wrap it in a bordered card, colour leakage edges red with `classDef`, and the deep module dark.

  ```html
  <div class="rounded-lg border border-slate-200 bg-white p-4"><pre class="mermaid">
    flowchart LR
      A[OrderHandler] --> B[OrderValidator]
      B --> C[OrderRepo]
      C -.leak.-> D[PricingClient]
      classDef leak stroke:#dc2626,stroke-width:2px;
      class C,D leak
  </pre></div>
  ```

- **Boxes and arrows**, where Mermaid's layout fights you: modules as bordered `<div>`s, arrows as inline SVG over a relative container. The "after" is one thick-bordered deep module with greyed-out internals.
- **Cross-section**, for layered shallowness: horizontal bands (`h-12 border-l-4`), one per layer a call crosses. Before: six thin layers; after: one thick band.
- **Mass diagram**, for an interface as wide as its implementation: two rectangles per module, interface and implementation. Shallow: similar heights; deep: short interface over tall implementation.
- **Call-graph collapse**: a tree of nested boxes before, one box after with the now-internal calls faded inside.

## Style

- Editorial: generous whitespace, one accent colour (emerald or indigo), red for leakage, amber for warnings.
- About 320px tall per diagram, so before and after sit side by side without scrolling.
- `text-xs uppercase tracking-wider` for module labels, so they read as schematic.
- Prose is sparse: one sentence for the problem, one for the solution, wins of at most six words that name the gain in glossary terms ("locality: bugs concentrate in one module", "leverage: one interface, N call sites"). A diagram that needs a paragraph is a diagram to redraw.
