# Rebimboca

For IFC exploration, visualization or rendering, load the `rebimboca`
skill in `.agents/skills/rebimboca/SKILL.md`. Read it directly if your
client has no skill tool.

For development, keep the public API small. Read ARCHITECTURE.md and
CONTEXT.md. Keep shared declaration logic in _definition.py. View has two replaceable tuple channels: style and camera.
Style composes styles and restrictions positionally; local Settings follow
all sources. Camera composes cameras only. Calling either object derives a
new instance with the original as its first shared source. Style holds
content and scene declarations directly. Restrictions apply only to content;
scene Settings always apply globally. Within each domain, the last applicable
value wins per property. Each @ must match the element, surface or IFC alias
(including the exact IfcSurfaceStyle name).
Resolve content per element and optional surface without selection feedback.
Style resolves scene and applicable content together. Without a target,
Style skips restricted content and View resolves scene conditions. Keep explain consistent with these queries.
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
