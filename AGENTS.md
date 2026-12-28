# Rebimboca

For IFC exploration, visualization or rendering, load the `rebimboca`
skill in `.agents/skills/rebimboca/SKILL.md`. Read it directly if your
client has no skill tool.

For development, keep the public API small. Read ARCHITECTURE.md and
CONTEXT.md. Keep shared declaration logic in _definition.py. Style
and View.style accept styles, materials and restrictions in order.
Material composes only unrestricted materials. Style distributes them.
Composition holds fixed references. Setting declares local values
for a view, element or surface.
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
