# AGENTS.md — Rebimboca

## Experiment branch

On `experiment/styles`, the first milestone is pure Style composition
and resolution using direct visibility and opacity effects. The API and
architectural guardrails for the complete viewer below describe
`dev`. Follow the maintainer's experimental brief and this branch's
README for the current contract. Keep View, observation, IFC and
presentation outside this milestone.

## Read this first

Rebimboca is a free/open-source Python library and interactive shell for
programmatic exploration and graphical representation of architecture.
Its present focus is a small, expressive, reactive viewer, not a full BIM
editor. The maintainer is an architect learning software architecture and
Python in depth. Read `CONTEXT.md` when starting work on an unfamiliar
subsystem, making architectural decisions, or discussing the roadmap.
The source code, tests and the maintainer's latest explicit decisions
supersede historical details in that document. Report contradictions;
do not silently turn hypotheses into requirements.

## How to work with the maintainer

- Reply in Portuguese unless asked otherwise. Write source identifiers,
  comments and docstrings in English. Explain the reasoning, not merely
  the changes. The maintainer wants to understand and own the code.
- Distinguish discussion, exploration, review and implementation.
  A provocative question or an architectural debate is not authorization
  to implement it. When asked to analyze, do not edit files.
- Be a critical advocate of clean, elegant, readable code. Disagree
  when warranted. Prefer the smallest coherent design, not necessarily
  the fewest lines. Mathematical or idiomatic Python is welcome when
  its data flow, invariants and purpose are clear.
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

- `import rebimboca as bim` is the preferred public idiom. `Scene` is
  the principal abstraction; `Style` holds reusable declarations.
  Keep native `ifcopenshell.file` and `pygfx.Geometry` as model sources.
  Do not introduce public Project/Model/Material wrappers by default.
- Keep `Scene.models` (inherited tuple) and live read-only `bim.models`
  and `bim.scenes`. Registry membership is by Python object identity;
  registries must not own the objects they enumerate.
- Preserve the distinction between declared state, resolved state,
  geometry and rendered representation. A valid declaration need not
  be rolled back just because its presentation failed.
- Preserve resolution order: local scene, its style, then each parent
  and its style, finally the descriptor default. Indexed settings
  resolve per key. Deletion removes a local declaration.
- `Setting`, `DirectSetting`, `IndexedSetting`, `DependencyLink` form
  the generic reactive infrastructure. Keep it independent of IFC and
  graphics. Forward dependency links are strong, reverse links weak;
  reject cycles and refresh each reachable dependent once. Continue
  propagation after individual refresh errors and report the errors.
- Use native pygfx `Geometry`, `Buffer`, `Mesh` and materials rather
  than duplicating their responsibilities. A scene owns its logical
  configuration; an open viewport owns its graphics and presentation.
  Share geometry/buffers; keep meshes and material assignments
  independent. Sharing a mutable material object is intentional.
- Keep model/source resolution (`_models.py`), semantic composition
  (`_scene.py`), mesh reconciliation (`_graphics.py`) and presentation
  (`_viewport.py`) distinct. A future IFC importer must not dictate
  how a scene groups geometry into renderable meshes.
- Native triangular geometries and IFC triangle extraction are
  supported. IFC layouts under comparison return ordered tuples of
  native geometries. The public API uses the aggregate layout by
  default. Treat other source types and features in `CONTEXT.md` as
  experimental directions until implemented.

## Native pygfx structures

pygfx provides both the renderer and Rebimboca's fundamental graphics
data model. Use native classes and resources wherever they meet the
need. Specialized converters should return reusable geometry, initially
`gfx.Geometry`. The representation layer creates its own renderable
objects as needed. Geometry may carry additional attributes. Keep
semantic selection with the source libraries.

Introduce a custom class, subclass or container only when it has a
concrete responsibility the native types cannot meet. Hiding pygfx or
preparing to replace it is insufficient justification. Rebimboca owns
declarative composition, representation, reactivity and programmatic
exploration of architecture.

## Code conventions and checks

- PEP 8; 79 columns for code, 72 for prose in comments/docstrings.
  Follow the repository's actual Ruff and packaging configuration.
- Prefer compact, idiomatic and explicit code, modest private helpers,
  native Python types and well-defined ownership. Avoid redundant
  wrappers, vague helper names and excessive defensive boilerplate.
- Public classes/functions/methods and substantive modules get concise
  English docstrings; comments explain why and non-obvious invariants,
  not what the next line literally does. Do not annotate every private
  helper for completeness alone.
- Preserve lazy imports where useful; do not import heavy dependencies
  for no reason. Verify actual installed API versions before coding.
- Add focused regression tests for changed behavior. Run the relevant
  suite and configured lint/format checks. Typical commands, if the
  repository supports them: `poetry run pytest`, `poetry run ruff check .`,
  `poetry run ruff format --check .`, `poetry run python -m compileall -q`
  with the appropriate source paths. Inspect configuration first.
- Separate pure unit tests, graphical integration tests, offscreen
  rendering, real desktop windows and notebook/browser presentation.
  For visual features provide a small reproducible shell example and
  expected observations; do not conflate these testing levels.

## Documentation hygiene

Keep README for users; keep `CONTEXT.md` for architectural context and
history. Update the latter only when a durable decision or meaningful
milestone changes, not on every patch. Mark proposals as proposals.
If either document conflicts with the actual code, identify the conflict
before using it as a basis for changes.
