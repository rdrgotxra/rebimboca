# Rebimboca

For IFC exploration, visualization or rendering, load the `rebimboca`
skill in `.agents/skills/rebimboca/SKILL.md`. Read it directly if your
client has no skill tool.

For development, keep the public API small. Read ARCHITECTURE.md and
CONTEXT.md. Keep shared declaration logic in _definition.py. View.style
is the single entry point for ordered styles, materials and restrictions.
Style accepts the same sources. Both families keep fixed composition
references. Material inherits only unrestricted materials; use shading=.
Use Material for appearance and Style for visibility, picking and composition.
Setting(rule) targets content. Use scope="view" on Style for globals.
For each property the last applicable declaration wins across families,
with local values after sources. Each @ must match the element, surface
or exact IfcSurfaceStyle name. Restricted styles skip globals.
Resolve content per element and optional surface without selection feedback.
Keep explain decisions together with full paths and definition references.
Keep native material construction in _material.py. View composes the
study and Presentation and Viewport display it.
Preserve explicit selections and reevaluate linked queries on update.

Use Python 3.15 and Poetry. Write identifiers and docstrings in English,
and follow `.agents/skills/code-comments/SKILL.md` for code prose. Add
focused tests for behavior changes. Run `poetry run pytest`,
`poetry run ruff check .` and `poetry run ruff format --check .`.
Report desktop and offscreen verification separately.

## Review roles

When the user requests a named reviewer, read the corresponding guide.
If separate agents are unavailable, apply the guide directly and say
which perspective you used.

- [Euclides](.agents/roles/euclides.md) reviews architecture and API design.
- [Faraday](.agents/roles/faraday.md) investigates correctness and performance.
