"""Run the README examples in a single console session."""

import re
import subprocess
import sys
from pathlib import Path


def test_readme_examples_in_order():
    root = Path(__file__).resolve().parents[1]
    text = (root / "README.md").read_text(encoding="utf-8")
    blocks = re.findall(
        r"^```python\n(.*?)^```$", text, re.MULTILINE | re.DOTALL
    )
    assert blocks
    # Isolate the shared cursor and editable presets from other tests.
    setup = """
import runpy
from rendercanvas.offscreen import RenderCanvas
from tests.models import _wall
from rebimboca import __main__
globals().update(runpy.run_path(__main__.__file__, run_name="__main__"))
ifc.open = lambda path: _wall(0)[0]
bim.View.show = lambda self, **kwargs: None
canvas = RenderCanvas(size=(64, 64))
"""
    subprocess.run(
        [sys.executable, "-"],
        input=setup + "\n".join(blocks),
        text=True,
        cwd=root,
        check=True,
        timeout=60,
    )
