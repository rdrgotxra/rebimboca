"""Exercise IFC composition, manual updates and global selection."""

import numpy as np
import pygfx as gfx
import pytest
from ifcopenshell.api import geometry
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _viewport
from rebimboca._meshes import by_material, by_surface

from .helpers import click
from .models import _wall


@pytest.mark.parametrize("mode", ["style", "hide_all"])
def test_distant_sites_keep_thickness_when_zoomed_and_isolated(
    monkeypatch, mode
):
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    near, wall = _wall(0)
    far, other = _wall(0)
    matrix = np.eye(4)
    matrix[:3, 3] = (282270.275, 9114184.123, 8.62)
    geometry.edit_object_placement(far, product=other, matrix=matrix)
    view = bim.View(source=(near, far))
    try:
        view.show()
        port = _viewport._windows[view]
        layout = port._layout
        assert len(layout.group.children) == 2
        for mesh in layout.group.children:
            points = mesh.geometry.positions.data
            assert np.ptp(points[:, 1]) == pytest.approx(0.2, abs=0.0001)
            if layout.pick(mesh, 0)[0] == other:
                remote = mesh
        camera = port._camera
        camera.show_object(remote, view_dir=(0, 1, 0), up=(0, 0, 1))
        camera.zoom = 1.25
        camera.local.position = camera.local.position + [0.15, 0, 0.1]
        position = camera.local.position.copy()
        rotation = camera.local.rotation.copy()
        world = position + layout.origin
        zoom = np.asarray(port._canvas.draw()).copy()
        np.testing.assert_array_equal(position, port._camera.local.position)
        w, h = port._canvas.get_logical_size()
        info = port._renderer.get_pick_info((w / 2, h / 2))
        assert info["world_object"] is remote
        if mode == "hide_all":
            view.style = bim.Style(behavior=bim.presets.hidden.behavior[0])
            port._canvas.draw()
        view.style = bim.Style(behavior=bim.presets.hidden.behavior[0] @ wall)
        isolated = np.asarray(port._canvas.draw())
        np.testing.assert_allclose(camera.local.rotation, rotation)
        assert camera.zoom == 1.25
        np.testing.assert_allclose(
            camera.local.position + layout.origin, world, atol=1e-7, rtol=0
        )
        info = port._renderer.get_pick_info((w / 2, h / 2))
        assert layout.pick(info["world_object"], info["face_index"]) == (
            other,
            None,
        )
        (remaining,) = layout.group.children
        assert np.ptp(
            remaining.geometry.positions.data[:, 1]
        ) == pytest.approx(0.2, abs=0.0001)
        assert np.mean(np.abs(zoom.astype(float) - isolated)) < 1
    finally:
        view.close()


def test_rotated_instances_pick_independently_at_large_coordinates(
    monkeypatch,
):
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    model, wall = _wall(0)
    other = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    matrix = np.eye(4)
    matrix[:3, 3] = (282270.275, 9114184.123, 8.62)
    geometry.edit_object_placement(model, product=wall, matrix=matrix)
    matrix[0, 3] += 6
    matrix[:2, :2] = [[0, -1], [1, 0]]
    geometry.edit_object_placement(model, product=other, matrix=matrix)
    first = bim.View(source=wall)
    local = first._geometry.shapes()[wall][None].geometry
    view = bim.View(source=model)
    try:
        view.show()
        port = _viewport._windows[view]
        port._canvas.draw()
        layout = port._layout
        (mesh,) = layout.group.children
        assert isinstance(mesh, gfx.InstancedMesh)
        assert mesh.instance_buffer.nitems == 2
        shapes = view._geometry.shapes()
        np.testing.assert_allclose(
            np.ptp(shapes[other][None].positions(), axis=0), [0.2, 2, 3]
        )
        w, h = port._canvas.get_logical_size()
        for product in (wall, other):
            item = shapes[product][None]
            assert item.geometry is local
            center = item.transform[:3, 3] - layout.origin
            x, y, _, scale = port._camera.camera_matrix @ np.r_[center, 1]
            xy = (w * (1 + x / scale) / 2, h * (1 - y / scale) / 2)
            info = port._renderer.get_pick_info(xy)
            assert info["world_object"] is mesh
            assert layout.pick(
                mesh, info["face_index"], info["instance_index"]
            ) == (product, None)
        bim.selection.set(wall)
        port.canvas.draw()
        assert len(layout.group.children) == 2
        assert all(m.geometry is mesh.geometry for m in layout.group.children)
        bim.selection.set()
        port.canvas.draw()
        assert len(layout.group.children) == 1
        near, _ = _wall(0)
        view.source = near
        port._canvas.draw()
        np.testing.assert_allclose(layout.origin, [1, -1.9, 2.5])
    finally:
        view.close()
        bim.selection.set()


def test_mixed_sources_and_updated_membership():
    a, wall = _wall(0)
    b, column = _wall(3)
    view = bim.View(source=(a, column, "survey"))
    view.source = wall, column, "survey"
    extra = a.create_entity("IfcWall", Representation=wall.Representation)
    bim.update(a)
    assert extra not in view
    view.source = a, b, "survey"
    assert view.source() == {wall, column, extra, "survey"}
    extra.Representation = None
    bim.update(a)
    assert view.source() == {wall, column, "survey"}
    del view.source
    bim.update(a)
    assert not view.source


def test_membership_is_independent_of_visual_properties():
    paper = bim.Material(color="blue")
    plan = bim.View(source="w", style=bim.Style(material=paper) @ "w")
    assert "w" in plan
    assert plan.resolve("w") == {"color": "blue"}
    plan.style = bim.Style(behavior=bim.presets.hidden.behavior[0])
    assert "w" in plan
    assert "d" not in plan.source
    assert plan.resolve("w") == plan.resolve("d") == {"visible": False}
    assert bim.presets.alert.material[0] is bim.presets.alert.material[0]


@pytest.mark.parametrize("layout", [by_material, by_surface])
def test_real_offscreen_click_and_shared_geometry(monkeypatch, layout):
    monkeypatch.setattr(_viewport, "by_surface", layout)
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    model, wall = _wall(0)
    left = bim.View(source=model)
    right = bim.View(source=wall)
    try:
        left.show()
        right.show()
        a, b = _viewport._windows[left], _viewport._windows[right]
        old = left._geometry.shapes()[wall]
        assert old is right._geometry.shapes()[wall]
        a._canvas.draw()
        before = np.asarray(b._canvas.draw()).copy()
        x, y = (v / 2 for v in a._canvas.get_logical_size())

        def click_at(modifiers=()):
            click(a._renderer, x, y, modifiers=modifiers)

        click_at()
        assert bim.selection() == {wall}
        after = np.asarray(b._canvas.draw()).copy()
        assert not np.array_equal(before, after)
        assert right.resolve(wall) == {}
        original = bim.presets.selected.material[0].color
        try:
            bim.presets.selected.material[0].color = "cyan"
            for viewport in (a, b):
                viewport.canvas.draw()
                (mesh,) = viewport._layout.group.children
                assert tuple(mesh.material.color) == (0, 1, 1, 1)
            right.style = bim.Style(
                material=bim.Material(color="red", opacity=0.4)
            )
            assert right.resolve(wall) == {"color": "red", "opacity": 0.4}
            (mesh,) = b._layout.group.children
            b.canvas.draw()
            assert tuple(mesh.material.color) == (0, 1, 1, 1)
            assert mesh.material.opacity == 1
            left.style = bim.Style(
                material=bim.Material(color="red") @ bim.selection
            )
            assert left.resolve(wall) == {"color": "red"}
            (mesh,) = a._layout.group.children
            a.canvas.draw()
            assert tuple(mesh.material.color) == (1, 0, 0, 1)
            assert left.explain(wall)["presented"] == {
                "color": "red",
                "opacity": 1,
            }
        finally:
            bim.presets.selected.material[0].color = original
        click_at(("Shift",))
        assert not bim.selection()
        b.canvas.draw()
        (mesh,) = b._layout.group.children
        assert tuple(mesh.material.color) == (1, 0, 0, 1)
        assert mesh.material.opacity == pytest.approx(0.4)
        assert left.resolve(wall) == {}
        del right.style
        right.style = bim.presets.ghost
        b.canvas.draw()
        (mesh,) = b._layout.group.children
        assert mesh.material.opacity == pytest.approx(0.25)
        right.style = bim.Style(behavior=bim.presets.hidden.behavior[0])
        b.canvas.draw()
        assert not b._layout.group.children
        del right.style
        del right.style
        matrix = np.eye(4)
        matrix[0, 3] = 100
        geometry.edit_object_placement(model, product=wall, matrix=matrix)
        bim.update(model)
        new = left._geometry.shapes()[wall]
        assert new is right._geometry.shapes()[wall]
        assert new is not old
        assert new[None].positions()[:, 0].min() == pytest.approx(100)
        # The second controller has no pending pointer events.
        frame = np.asarray(b._canvas.draw())
        assert np.any(frame != frame[0, 0])
    finally:
        left.close()
        right.close()
        bim.selection.set()


def test_render_is_independent_of_open_windows(monkeypatch):
    from rebimboca import _ifc

    model, wall = _wall(0)
    calls = []
    triangulate = _ifc.triangulate

    def record(model, elements, **kwargs):
        calls.append(set(elements))
        return triangulate(model, elements, **kwargs)

    monkeypatch.setattr(_ifc, "triangulate", record)
    view = bim.View(
        source=model, style=bim.Style(material=bim.Material(color="red"))
    )
    assert not calls
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    for _ in range(2):
        try:
            view.show()
        finally:
            view.close()
    image = view.render((160, 120))
    base = view.style[-1].material
    view.style += (bim.Style(material=(bim.Material(color="blue") @ wall,)),)
    study = view.render((160, 120))
    assert study[60, 80, 2] > study[60, 80, 0]
    view.style = bim.Style(material=base)
    np.testing.assert_array_equal(image, view.render((160, 120)))
    assert image.shape == (120, 160, 4)
    assert image[60, 80, 0] > image[60, 80, 1]
    assert not view._presentations
    assert not _viewport._windows
    assert calls == [{wall}]


def test_model_update_preserves_camera_framing(monkeypatch):
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    model, _ = _wall(0)
    view = bim.View(source=model)
    try:
        view.show()
        port = _viewport._windows[view]
        port._canvas.draw()
        port._camera.zoom = 1.25
        port._camera.local.position = port._camera.local.position + [
            0.15,
            0,
            0.1,
        ]
        position = port._camera.local.position.copy()
        rotation = port._camera.local.rotation.copy()
        bim.update(model)
        port._canvas.draw()
        assert port._camera.zoom == 1.25
        np.testing.assert_array_equal(port._camera.local.position, position)
        np.testing.assert_array_equal(port._camera.local.rotation, rotation)
    finally:
        view.close()


def test_update_failure_keeps_views_open_and_retryable(monkeypatch):
    from rebimboca import _ifc

    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    model, wall = _wall(0)
    a, b = bim.View(source=model), bim.View(source=wall)
    calls = []

    def fail(model, elements, **kwargs):
        calls.append(elements)
        raise RuntimeError("tessellation failed")

    try:
        a.show()
        b.show()
        old = a._geometry.shapes()[wall]
        wall.Name = "Force an IFC rebuild"
        with monkeypatch.context() as patch:
            patch.setattr(_ifc, "triangulate", fail)
            with pytest.raises(ExceptionGroup) as error:
                bim.update(model)
            assert len(error.value.exceptions) == 2
            assert calls == [{wall}, {wall}]
        assert a._presentations and b._presentations
        bim.update(model)
        assert a._geometry.shapes()[wall] is not old
        assert a._geometry.shapes()[wall] is b._geometry.shapes()[wall]
    finally:
        a.close()
        b.close()


def test_equal_source_can_change_its_origin():
    model, wall = _wall(0)
    view = bim.View(source=wall)
    original = view._geometry
    view.source = model
    assert view._geometry is original
    extra = model.create_entity("IfcWall", Representation=wall.Representation)
    bim.update(model)
    assert extra in view

    view.source = model, wall
    with pytest.raises(TypeError):
        view.source = (extra, bim.presets.hidden.behavior[0])
    wall.Representation = None
    bim.update(model)
    assert view.source() == {wall, extra}
    del view.source
    bim.update(model)
    assert not view.source


def test_resolution_visits_shared_sources_once():
    calls = []

    class Traced(dict):
        def items(self):
            calls.append(Traced)
            return super().items()

    parent = bim.Material(opacity=0)
    parent._declared = Traced(parent._declared)
    child = bim.Material(parent, opacity=0.7) @ "wall"
    view = bim.View(
        source="wall",
        style=bim.Style(
            material=(parent, child), behavior=bim.presets.hidden.behavior[0]
        ),
    )
    assert view.resolve("wall") == {"visible": False, "opacity": 0.7}
    del child.source.opacity
    calls.clear()
    assert view.resolve("wall") == {"visible": False, "opacity": 0}
    assert calls == [Traced]
