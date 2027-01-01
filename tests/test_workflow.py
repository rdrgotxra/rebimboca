"""Check the console workflow from declarations through pixels."""

import numpy as np
import pygfx as gfx
import pytest
from ifcopenshell.api import geometry, material, root
from ifcopenshell.api import type as ifc_type
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca._material import Palette, appearance

from .models import _two_parts, _wall


def test_positional_sources_and_update_scope():
    data = ["a"]
    cursor = bim.Selection()
    view = bim.View(lambda: data, cursor, "other")
    cursor.set("b")
    assert view.source() == {"a", "b", "other"}
    data.clear()
    view.update()
    assert view.source() == {"b", "other"}
    with pytest.raises(TypeError, match="source="):
        bim.View("a", source="b")
    for value in (view, cursor, lambda: data, bim.Style()):
        with pytest.raises(TypeError, match="view.update"):
            bim.update(value)


def test_ifc_strings_are_shared_by_point_and_frame_resolution():
    model, wall, red, blue = _two_parts()
    kind = root.create_entity(model, ifc_class="IfcWallType", name="Wall type")
    ifc_type.assign_type(
        model,
        related_objects=[wall],
        relating_type=kind,
        should_map_representations=False,
    )
    concrete = material.add_material(model, name="Concrete")
    material.assign_material(model, products=[kind], material=concrete)
    red.Name = "Finish"
    ink = bim.Material(color="lime")
    view = bim.View(model)
    for key in (
        "ifcwall",
        "IFCPRODUCT",
        wall.GlobalId,
        f"#{wall.id()}",
        str(wall.id()),
        kind.Name,
        kind.GlobalId,
        concrete.Name,
    ):
        view.style = bim.Style(material=ink @ key @ "Finish")
        assert view.resolve(wall, surface=red) == ink.declared
        assert view.explain(wall, surface=blue)["resolved"] == {}
        parts = Palette().resolve(*view._representation())
        assert parts[wall, red].material.color == "lime"
        assert parts[wall, blue].material.color == "blue"
    view.style = bim.Style(material=ink @ "concrete")
    assert view.resolve(wall) == {}


def test_preset_styles_and_live_feedback_precedence():
    assert all(
        isinstance(getattr(bim.presets, k), bim.Style)
        for k in bim.presets.__all__
    )
    assert bim.presets.default.composition[-1].selection is bim.selection
    cursor = bim.Selection()
    cursor.set("a")
    view = bim.View(
        "a", selection=cursor, style=bim.presets.alert @ (cursor & {"a"})
    )
    expected = {"color": "#ff6347", "opacity": 1}
    assert view.explain("a")["presented"] == expected
    assert view._visible()["a"].base[1] == expected
    view.style = bim.Style(material=bim.Material(color="pink") @ cursor())
    assert view.explain("a")["presented"] == bim.presets.selected.resolve()
    view.style += (bim.Style(behavior=bim.Behavior(highlightable=False)),)
    assert view.explain("a")["presented"]["color"] == "pink"


def test_pbr_variants_and_rendering():
    paint = bim.Material(
        model="pbr", metallic=0.25, roughness=0.7, shading="flat", opacity=0.8
    )
    native = paint.pygfx
    assert isinstance(native, gfx.MeshStandardMaterial)
    assert native.metalness == pytest.approx(0.25)
    assert native.roughness == pytest.approx(0.7)
    assert native.flat_shading
    values = paint.resolve()
    assert appearance(values, ("white", 1)) == appearance(
        values | {"shininess": 9}, ("white", 1)
    )
    for name in ("metallic", "roughness"):
        for bad in (-1, 1.01, True, float("nan")):
            with pytest.raises((ValueError, TypeError)):
                setattr(paint, name, bad)
    model, wall = _wall(0)
    view = bim.View(
        model,
        style=bim.Style(
            material=paint, environment=bim.Environment(shadows=True)
        ),
    )
    part = Palette().resolve(*view._representation(), shadows=True)[wall, None]
    assert (
        part.receive_shadow
        and not part.cast_shadow
        and part.material.pick_write
    )
    pixels = view.render((80, 80))
    assert np.any(pixels != pixels[0, 0])
    paint.model = "phong"
    assert appearance(paint.resolve(), ("white", 1)).metallic is None


def test_camera_inheritance_framing_and_live_target(monkeypatch):
    model, wall = _wall(0)
    peer = root.create_entity(model, ifc_class="IfcWall")
    peer.Representation = wall.Representation
    matrix = np.eye(4)
    matrix[0, 3] = 12
    geometry.edit_object_placement(model, product=peer, matrix=matrix)
    cursor = bim.Selection()
    base = bim.Camera("perspective", fov=37)
    camera = bim.Camera(base, target=cursor)
    with pytest.raises(TypeError, match="camera"):
        bim.Style(camera=camera)
    assert camera.explain()["decisions"]["fov"][0]["definition"] is base
    view = bim.View(model, camera=camera)
    assert view.resolve().keys() == {"background"}
    trace = view.explain()["camera"]
    assert trace["resolved"] == camera.resolve()
    assert trace["decisions"]["fov"][0]["definition"] is base
    assert view.resolve(wall) == {}
    port = view.present(RenderCanvas(size=(120, 100)))
    try:
        image = port.canvas.draw()
        assert np.any(image != image[0, 0])
        assert port._camera.fov == 37
        assert port._controller.target == pytest.approx((0, 0, 0))
        cursor.set(peer)
        port.canvas.draw()
        assert port._controller.target[0] == pytest.approx(6)
        cursor.set()
        port.canvas.draw()
        assert port._controller.target[0] == pytest.approx(6)
        with monkeypatch.context() as patch:

            def unexpected(*args, **kwargs):
                pytest.fail("Camera edits must reuse the material palette")

            patch.setattr(Palette, "resolve", unexpected)
            base.projection = "orthographic"
            port.canvas.draw()
            assert port._camera.fov == 0 and base.fov == 37
            camera.target = wall
            port.canvas.draw()
            assert port._controller.target[0] == pytest.approx(-6)
            camera.target = view.source
            view.camera = bim.Camera(direction=(0, 0, 1))
            port.canvas.draw()
            assert port._controller.target == pytest.approx((0, 0, 0))
            assert port._camera.world.forward == pytest.approx((0, 0, 1))
            view.camera = camera
            base.projection = "perspective"
            port.canvas.draw()
            assert port._camera.fov == 37
        assert camera.position is None
    finally:
        view.close()
