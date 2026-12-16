"""Verify the View source/exclude content contract."""

import subprocess
import sys
from textwrap import dedent

import pytest

import rebimboca as bim


def test_content_starts_empty_and_deletes_to_empty():
    view = bim.View()
    assert view.source == frozenset()
    assert view.exclude == frozenset()
    view.source = {"w1"}
    view.exclude = {"w2"}
    del view.source
    del view.exclude
    assert view.source == frozenset()
    assert view.exclude == frozenset()


def test_content_normalizes_like_the_scope_operator():
    view = bim.View()
    view.source = "w1"
    assert view.source == frozenset({"w1"})
    view.source = ["w1", "w2"]
    assert view.source == frozenset({"w1", "w2"})
    view.source = None
    assert view.source == frozenset()
    view.exclude = 7
    assert view.exclude == frozenset({7})


def test_content_snapshots_the_selection():
    view = bim.View()
    source = ["w1"]
    view.source = source
    source.append("w2")
    assert view.source == frozenset({"w1"})
    view.exclude = (key for key in ["w1", "w2"])
    assert view.exclude == frozenset({"w1", "w2"})


@pytest.mark.parametrize("attribute", ["source", "exclude"])
def test_content_rejects_styles_and_keeps_previous_value(attribute):
    view = bim.View(source={"w1", "w2"}, exclude="w2")
    previous = getattr(view, attribute)
    mixed = ["w3", bim.ghost]
    generated = (item for item in mixed)
    for value in (bim.Style(), bim.ghost, bim.hidden, mixed, generated):
        with pytest.raises(TypeError, match="not Styles"):
            setattr(view, attribute, value)
        assert getattr(view, attribute) == previous


def test_python_selections_do_not_import_ifcopenshell():
    script = dedent("""\
        import sys
        import rebimboca as bim

        view = bim.View()
        assert "ifcopenshell" not in sys.modules
        view.source = ["w1", "w2"]
        view.exclude = {"w2"}
        view.style = bim.ghost @ (key for key in view.source)
        assert view.resolve("w1") == {"opacity": 0.3}
        assert "ifcopenshell" not in sys.modules
    """)
    subprocess.run([sys.executable, "-c", script], check=True, timeout=10)


def test_empty_source_represents_nothing():
    view = bim.View(style=bim.visible)
    assert view.resolve("w1") == {"visible": False}


def test_source_limits_the_universe():
    view = bim.View(source={"w1"}, style=bim.ghost)
    assert view.resolve("w1") == {"opacity": 0.3}
    assert view.resolve("w2") == {"visible": False}
    assert bim.View(source={"w1"}).resolve("w1") == {}


def test_exclude_is_absolute_over_styles():
    view = bim.View(
        source={"w1", "w2"},
        exclude={"w1"},
        style=bim.visible,
        overlay=bim.ghost,
    )
    assert view.resolve("w1") == {"visible": False}
    assert view.resolve("w2") == {"visible": True, "opacity": 0.3}


def test_content_does_not_affect_view_wide_resolution():
    view = bim.View(
        source={"w1"},
        style=bim.Style(background="ivory"),
    )
    assert view.resolve() == {"background": "ivory"}


def test_ifc_entity_is_a_single_source_element():
    import ifcopenshell as ifc

    model = ifc.file(schema="IFC4")
    wall = model.create_entity("IfcWall", Name="Z")
    view = bim.View(source=wall, exclude=None)
    assert view.source == frozenset({wall})
    assert view.exclude == frozenset()
