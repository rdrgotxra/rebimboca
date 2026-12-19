# Rebimboca

For IFC exploration, visualization or rendering, load the `rebimboca`
skill in `.agents/skills/rebimboca/SKILL.md`. Read it directly if your
client has no skill tool.

For development, keep the public API small. Separate declarations
(`Style`), composition (`View`) and presentation (`Viewport`). Preserve
explicit selections and reevaluate linked queries on update.

Use Python 3.15 and Poetry. Write identifiers and docstrings in English.
Add focused tests for behavior changes. Run `poetry run pytest`,
`poetry run ruff check .` and `poetry run ruff format --check .`.
Report desktop and offscreen verification separately.
