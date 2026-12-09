"""Prepare two scenes for the `poetry run python -m asyncio` console.

At the prompt:
    >>> from examples.show_scene import building, detail
    >>> building.show()
    >>> detail.show()
"""

import rebimboca as bim

building = bim.Scene(background="#dce4e8")
detail = building.derive(background="#f5ead7")
