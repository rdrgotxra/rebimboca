"""Exercise IFC composition, manual updates and global selection."""

import numpy as np
import pytest
from ifcopenshell.api import geometry
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _viewport
from rebimboca._meshes import Batched, BySurface, Individual

from .test_ifc import _wall


def test_mixed_sources_and_updated_membership():
    a, wall = _wall(0)
    b, column = _wall(3)
    view = bim.View(source=(a, column, "survey"))
    view.source = wall, column, "survey"
    extra = a.create_entity("IfcWall", Representation=wall.Representation)
    bim.update(a)
    assert extra not in view
    view.source = a, b, "survey"
    assert view.source == {wall, column, extra, "survey"}
    extra.Representation = None
    bim.update(a)
    assert view.source == {wall, column, "survey"}
    del view.source
    bim.update(a)
    assert not view.source


def test_explain_tracks_inheritance_and_gate():
    paper = bim.Style(color="blue")
    plan = bim.View(source="w", style=paper, overlay=paper() @ "w")
    assert plan.explain("w")["origins"]["color"] == ("overlay", 0, paper)
    plan.exclude = "w"
    assert plan.explain("w")["content"] == "excluded"
    assert plan.explain("w")["origins"] == {}
    assert plan.explain("d")["content"] == "outside"
    assert bim.styles.alert is bim.styles.alert


@pytest.mark.parametrize("layout", [Batched, Individual, BySurface])
def test_real_offscreen_click_and_shared_geometry(monkeypatch, layout):
    monkeypatch.setattr(_viewport, "BySurface", layout)
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    model, wall = _wall(0)
    left = bim.View(source=model)
    right = bim.View(source=wall)
    try:
        left.show()
        right.show()
        a, b = left._viewport, right._viewport
        old = left._geometry.shapes[wall]
        assert old is right._geometry.shapes[wall]
        a._canvas.draw()
        before = np.asarray(b._canvas.draw()).copy()
        x, y = (v / 2 for v in a._canvas.get_logical_size())

        def click(modifiers=()):
            for kind in ("pointer_down", "pointer_up"):
                a._renderer.convert_event(
                    {
                        "event_type": kind,
                        "x": x,
                        "y": y,
                        "button": 1,
                        "buttons": (),
                        "modifiers": modifiers,
                        "time_stamp": 0,
                    }
                )

        click()
        assert bim.selection() == {wall}
        after = np.asarray(b._canvas.draw()).copy()
        assert not np.array_equal(before, after)
        assert right.resolve(wall) == {}
        click(("Shift",))
        assert not bim.selection()
        right.overlay = bim.styles.ghost
        (mesh,) = b._layout.group.children
        assert mesh.material.opacity == pytest.approx(0.3)
        right.overlay = bim.styles.hidden
        assert not b._layout.group.children
        del right.overlay
        matrix = np.eye(4)
        matrix[0, 3] = 100
        geometry.edit_object_placement(model, product=wall, matrix=matrix)
        bim.update(model)
        new = left._geometry.shapes[wall]
        assert new is right._geometry.shapes[wall]
        assert new is not old
        assert new[0][:, 0].min() == pytest.approx(100)
        # The second controller has no pending pointer events.
        frame = np.asarray(b._canvas.draw())
        assert np.any(frame != frame[0, 0])
    finally:
        left.close()
        right.close()
        bim.select()


def test_render_is_independent_of_open_windows(monkeypatch):
    from rebimboca import _ifc

    model, _ = _wall(0)
    view = bim.View(source=model, style=bim.Style(color="red"))

    def unexpected(elements):
        pytest.fail("The view already owns all geometry")

    monkeypatch.setattr(_ifc, "triangulate", unexpected)
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    for _ in range(2):
        try:
            view.show()
        finally:
            view.close()
    image = view.render((160, 120))
    np.testing.assert_array_equal(image, view.render((160, 120)))
    assert image.shape == (120, 160, 4)
    assert image[60, 80, 0] > image[60, 80, 1]
    assert view._viewport is None
    assert not _viewport._open_viewports
