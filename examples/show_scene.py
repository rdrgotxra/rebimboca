"""Prepare two scenes for a console with a running event loop.

Run `poetry run rebimboca`, then enter:
    >>> from examples.show_scene import building, detail
    >>> building.show()
    >>> detail.show()
"""

import rebimboca as bim

building = bim.Scene(background="#dce4e8")
detail = building.derive(background="#f5ead7")
