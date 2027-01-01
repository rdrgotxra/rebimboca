"""Test directional shadows with real IFC geometry and depth maps."""

import numpy as np
import pytest
from ifcopenshell.api import geometry
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _presentation
from rebimboca._material import Palette
from rebimboca._meshes import by_material
from rebimboca._presentation import Presentation

from .models import _two_parts, _wall


def _walls(origin=0):
    back, receiver = _wall(origin)
    front, caster = _wall(origin + 1)
    placement = np.eye(4)
    placement[:3, 3] = (origin + 1, -3, 1)
    geometry.edit_object_placement(front, product=caster, matrix=placement)
    return [front, back], caster, receiver


def _panel(view):
    panel = view.present(RenderCanvas(size=(200, 200), pixel_ratio=1))
    panel._camera.show_object(
        panel._layout.group, view_dir=(0, 1, 0), up=(0, 0, 1)
    )
    return panel


def _image(panel):
    return np.asarray(panel.canvas.draw())[..., :3].copy()


def test_defaults_and_validation():
    assert bim.Environment.shadows.default is False
    assert not bim.Behavior.cast_shadow.has_default
    assert bim.Behavior.receive_shadow.default is True
    assert bim.presets.ghost.resolve()["cast_shadow"] is False
    for name in ("cast_shadow", "receive_shadow"):
        with pytest.raises(TypeError, match=name):
            bim.Behavior(**{name: 1})
    with pytest.raises(TypeError, match="shadows"):
        bim.Environment(shadows=1)
    for bad in (False, np.inf, np.nan, -0.1):
        with pytest.raises((TypeError, ValueError), match="shadow_bias"):
            bim.Environment(shadow_bias=bad)


@pytest.mark.parametrize("origin", [0, 6_000_000])
def test_sun_cast_and_receive_change_pixels_without_reframing(origin):
    models, caster, receiver = _walls(origin)
    sun = bim.Environment(sun_direction=(1, -1, 0.2), ambient_intensity=0.2)
    cast, receive = bim.Behavior(), bim.Behavior()
    view = bim.View(
        source=models,
        style=(
            bim.Style(
                material=bim.Material(color="white"),
                behavior=(cast @ caster, receive @ receiver),
            ),
            bim.Style(environment=sun),
        ),
    )
    panel = _panel(view)
    try:
        clean = _image(panel)
        frame = view._representation()
        eye = panel._camera.local.position.copy()
        sun.shadows = True
        dark = _image(panel)
        assert dark.mean() < clean.mean() - 2
        assert panel._sun.cast_shadow
        assert view._representation() is frame
        meshes = panel._layout.group.children
        sun.shadow_bias = 1
        assert _image(panel).mean() == pytest.approx(clean.mean(), abs=0.1)
        assert panel._layout.group.children == meshes
        del sun.shadow_bias
        cast.cast_shadow = False
        assert _image(panel).mean() == pytest.approx(clean.mean(), abs=0.1)
        del cast.cast_shadow
        assert _image(panel).mean() < clean.mean() - 2
        receive.receive_shadow = False
        assert _image(panel).mean() == pytest.approx(clean.mean(), abs=0.1)
        del receive.receive_shadow
        sun.sun_intensity = 0
        _image(panel)
        assert not panel._sun.cast_shadow
        del sun.sun_intensity
        assert _image(panel).mean() < clean.mean() - 2
        sun.shadows = False
        np.testing.assert_array_equal(_image(panel), clean)
        np.testing.assert_array_equal(panel._camera.local.position, eye)
        assert not panel._sun.cast_shadow
    finally:
        view.close()


def test_surface_rules_split_only_active_batches_and_preserve_picking():
    model, wall, red, blue = _two_parts()
    scene = bim.Environment()
    behavior = bim.Behavior(cast_shadow=False, receive_shadow=False)
    view = bim.View(
        source=model,
        style=(
            bim.Style(
                material=bim.Material(color="white", opacity=0.5),
                behavior=(
                    bim.Behavior(cast_shadow=True) @ blue,
                    behavior @ wall @ red,
                ),
            ),
            bim.Style(environment=scene),
        ),
    )
    panel = Presentation(view, canvas=RenderCanvas(), key=by_material)
    try:
        layout = panel._layout
        assert len(layout.group.children) == 1
        scene.shadows = True
        _image(panel)
        meshes = {layout.pick(m, 0)[1]: m for m in layout.group.children}
        assert meshes[red].material is meshes[blue].material
        assert not meshes[red].cast_shadow and not meshes[red].receive_shadow
        assert meshes[blue].cast_shadow and meshes[blue].receive_shadow
        assert layout.pick_group.children
        assert not any(m.cast_shadow for m in layout.pick_group.children)
        assert view.resolve(wall, surface=red)["cast_shadow"] is False
        view.style = view.style[0]
        _image(panel)
        assert len(layout.group.children) == 1
    finally:
        panel.close()


def test_shared_environment_and_independent_sun_directions():
    models, _, _ = _walls()
    scene = bim.Environment(shadows=True, sun_direction=(1, -1, 0.2))
    a = bim.View(source=models, style=bim.Style(environment=scene))
    b = bim.View(
        source=models,
        style=bim.Style(
            environment=bim.Environment(scene, sun_direction=(-1, -1, 0.2))
        ),
    )
    left, right = _panel(a), _panel(b)
    try:
        first = _image(left)
        second = _image(right)
        assert not np.array_equal(first, second)
        np.testing.assert_array_equal(first, _image(left))
        np.testing.assert_array_equal(second, _image(right))
        scene.shadows = False
        for port in (left, right):
            _image(port)
            assert not port._sun.cast_shadow
    finally:
        a.close()
        b.close()


def test_auto_cast_uses_ifc_and_explicit_opacity_before_feedback():
    model, wall, glass, frame = _two_parts()
    frame.Styles[0].Transparency = 0
    cursor = bim.Selection()
    paint = bim.Material()
    override = bim.Behavior()
    view = bim.View(
        source=model,
        selection=cursor,
        style=bim.Style(material=paint, behavior=override @ glass),
    )
    palette = Palette()

    def casts():
        parts = palette.resolve(*view._representation(), shadows=True)
        return tuple(parts[wall, s].cast_shadow for s in (glass, frame))

    assert casts() == (False, True)
    cursor.set(wall)
    assert view.explain(wall, surface=glass)["presented"]["opacity"] == 1
    assert casts() == (False, True)
    override.cast_shadow = True
    assert casts() == (True, True)
    paint.opacity = 0.5
    assert casts() == (True, False)
    del override.cast_shadow
    assert casts() == (False, False)
    paint.opacity = 1
    assert casts() == (True, True)
    paint.color = "#ffffff80"
    assert casts() == (False, False)
    del paint.color
    override.cast_shadow = False
    assert casts() == (False, True)


def test_translucent_wall_passes_sun_until_explicitly_overridden():
    models, caster, _ = _walls()
    scene = bim.Environment(shadows=True, sun_direction=(1, -1, 0.2))
    rule = bim.Behavior()
    view = bim.View(
        source=models,
        style=(
            bim.Style(
                material=bim.Material(opacity=0.25) @ caster,
                behavior=rule @ caster,
            ),
            bim.Style(environment=scene),
        ),
    )
    panel = _panel(view)
    try:
        auto = _image(panel)
        rule.cast_shadow = True
        assert _image(panel).mean() < auto.mean() - 1
        rule.cast_shadow = False
        np.testing.assert_array_equal(_image(panel), auto)
    finally:
        view.close()


@pytest.mark.parametrize("shadows", [True, False])
def test_bounds_follow_occurrences_not_materials(monkeypatch, shadows):
    models, caster, _ = _walls()
    paint = bim.Material()
    view = bim.View(
        source=models,
        camera=None if shadows else bim.Camera(width=8),
        style=bim.Style(
            environment=bim.Environment(shadows=shadows), material=paint
        ),
    )
    measured = []
    original = _presentation.bounds

    def measure(parts):
        measured.append(len(parts))
        return original(parts)

    monkeypatch.setattr(_presentation, "bounds", measure)
    panel = _panel(view)
    try:
        _image(panel)
        paint.color = "red"
        _image(panel)
        base = view.style
        view.style = bim.Style(
            *base, behavior=bim.Behavior(cast_shadow=False) @ caster
        )
        _image(panel)
        assert measured == [2]
        view.style = bim.Style(
            *base, behavior=bim.presets.hidden.behavior[0] @ caster
        )
        _image(panel)
        assert measured == [2, 1]
        view.style = base
        _image(panel)
        assert measured == [2, 1, 2]
        bim.update(models[0])
        _image(panel)
        assert measured == [2, 1, 2]
        caster.Name = "Changed"
        bim.update(models[0])
        _image(panel)
        assert measured == [2, 1, 2, 2]
    finally:
        view.close()
