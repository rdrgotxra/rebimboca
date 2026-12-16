# AGENTS.md — Rebimboca

## Current branch

`experiment/overlays` is the consolidated milestone. It keeps the
interaction simple: `Style` holds reusable declarations; `View` composes
content (`source`, `exclude`) and representation (`style`, ordered
`overlay`s); and `Viewport` presents the resolved background. Geometry,
IFC import and mesh reconciliation stay out of this branch. The
project's instructions and review profiles should work across editors
and agent runtimes.

## Review roles

When a task warrants independent review, consult the relevant profiles
in `agents/`.

- [Euclides](agents/euclides.md) reviews architecture, API
  semantics and readability.
- [Faraday](agents/faraday.md) checks behavior, regressions
  and performance with reproducible experiments.

When delegation is available, assign each investigation to a separate
agent and point it to its profile. Otherwise, apply each perspective
in a separate pass and disclose that one agent performed the review.

## Read this first

Rebimboca is a free/open-source Python library and interactive shell for
programmatic exploration and graphical representation of architecture.
Its present focus is a small, expressive, reactive viewer, not a full
BIM editor. The maintainer is an architect learning software
architecture and Python in depth. Read `CONTEXT.md` when starting work
on an unfamiliar subsystem, making architectural decisions, or
discussing the roadmap. The source code, tests and the maintainer's
latest explicit decisions supersede historical details. Report
contradictions; do not silently turn hypotheses into requirements.

## How to work with the maintainer

- Reply in Portuguese unless asked otherwise. Write source identifiers,
  comments and docstrings in English. Explain the reasoning, not merely
  the changes. The maintainer wants to understand and own the code.
- Distinguish discussion, exploration, review and implementation.
  A provocative question or an architectural debate is not authorization
  to implement it. When asked to analyze, do not edit files.
- Be a critical advocate of clean, elegant, readable code. Disagree when
  warranted. Prefer the smallest coherent design, not necessarily the
  fewest lines. Mathematical or idiomatic Python is welcome when its
  data flow, invariants and purpose are clear.
- Show alternatives and tradeoffs for consequential changes. Do not
  introduce speculative frameworks, abstractions, dependencies, API
  changes or unrelated refactors merely because they might be useful.
- Inspect the actual repository and relevant tests before changing
  anything. Preserve unrelated and uncommitted user work. Do not
  commit, push or change dependencies unless requested or necessary
  within an explicitly authorized task; disclose the reason.
- After work, summarize the files changed, reasons, contract changes,
  tests actually run, results, limitations and remaining decisions.
  Never imply a visual test passed if only mocked/offscreen tests ran.

## Architectural guardrails

- `import rebimboca as bim` is the preferred public idiom. `Style` holds
  reusable declarations; `View` composes them. Keep native pygfx
  geometry and renderers as the graphics model; do not introduce public
  Project/Model/Material wrappers by default.
- Preserve the distinction between declared state, resolved state and
  rendered representation. A valid declaration need not be rolled back
  just because its presentation failed.
- `Setting` distinguishes view-wide and per-element settings. `background`
  is view-wide; `visible` and `opacity` are per-element. Reads walk the
  lineage (the Style then its successive sources) and return the first
  declaration. Deletion removes only a local declaration.
- `a()` specializes one live source; `a @ selection` restricts scope to
  a frozen element selection, with successive restrictions intersecting.
  View-wide settings do not cross a restriction.
- `View` separates content (`source`, `exclude`) from representation
  (`style`, `overlay`). Content is a gate processed before
  representation: without `source` nothing is represented, and `exclude`
  is absolute. Inside content, `style` then `overlay` resolve in order;
  the last applicable declaration wins per property. Content normalizes
  to frozensets of elements, representation to tuples of Styles.
- Reuse `selection_set` for element normalization instead of adding
  per-feature normalizers. `View.source` is the element universe;
  `Style.source` is the specialization parent.
- Keep declarations and resolution (`_style.py`), composition and
  observation (`_view.py`) and presentation (`_viewport.py`) distinct.
  A future IFC importer must not dictate how a View groups effects.
- Presets `ghost`, `hidden` and `visible` are shared, editable Styles.

## Code conventions and checks

- PEP 8; 79 columns for code, 72 for prose in comments/docstrings.
  Follow the repository's actual Ruff and packaging configuration.
- Prefer compact, idiomatic and explicit code, modest private helpers,
  native Python types and well-defined ownership. Avoid redundant
  wrappers, vague helper names and excessive defensive boilerplate.
- Public classes/functions/methods and substantive modules get concise
  English docstrings; comments explain why and non-obvious invariants,
  not what the next line literally does.
- Preserve lazy imports where useful; do not import heavy dependencies
  for no reason. Verify actual installed API versions before coding.
- Add focused regression tests for changed behavior. Run the relevant
  suite and configured lint/format checks: `poetry run pytest`,
  `poetry run ruff check .`, `poetry run ruff format --check .`.
  Separate pure unit tests from graphical/offscreen rendering and real
  desktop windows. For visual features provide a small reproducible
  shell example and expected observations.

## Documentation hygiene

Keep README for users; keep `CONTEXT.md` for architectural context and
history of this branch. Update the latter only when a durable decision or
meaningful milestone changes, not on every patch. Mark proposals as
proposals. If either document conflicts with the actual code, identify
the conflict before using it as a basis for changes.
