"""Test directional shadows with real IFC geometry and depth maps."""

import numpy as np
import pytest
from ifcopenshell.api import geometry
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca._meshes import by_material
from rebimboca._presentation import Presentation

from .test_ifc import _wall
from .test_material import _two_parts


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
    assert bim.Environment.shadow_resolution.default == 2048
    assert bim.Behavior.cast_shadow.default is True
    assert bim.Behavior.receive_shadow.default is True
    assert bim.presets.ghost.resolve()["cast_shadow"] is False
    for name in ("cast_shadow", "receive_shadow"):
        with pytest.raises(TypeError, match=name):
            bim.Behavior(**{name: 1})
    with pytest.raises(TypeError, match="shadows"):
        bim.Environment(shadows=1)
    for bad in (True, 0, 300, 8192, 512.0):
        with pytest.raises((TypeError, ValueError), match="shadow_resolution"):
            bim.Environment(shadow_resolution=bad)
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
        environment=sun,
        style=(bim.Material(color="white"), cast @ caster, receive @ receiver),
    )
    panel = _panel(view)
    try:
        clean = _image(panel)
        frame = view._representation()
        eye = panel._camera.local.position.copy()
        sun.shadows = True
        dark = _image(panel)
        assert dark.mean() < clean.mean() - 2
        assert panel._renderer._shadow_view.size[:2] == (2048, 2048)
        assert view._representation() is frame
        meshes = panel._layout.group.children
        sun.shadow_resolution = 512
        _image(panel)
        assert panel._renderer._shadow_view.size[:2] == (512, 512)
        assert panel._layout.group.children == meshes
        sun.shadow_bias = 1
        assert _image(panel).mean() == pytest.approx(clean.mean(), abs=0.1)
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
        assert panel._renderer._shadow_view is None
        del sun.sun_intensity
        assert _image(panel).mean() < clean.mean() - 2
        sun.shadows = False
        np.testing.assert_array_equal(_image(panel), clean)
        np.testing.assert_array_equal(panel._camera.local.position, eye)
        assert panel._renderer._shadow_view is None
    finally:
        view.close()


def test_surface_rules_split_only_active_batches_and_preserve_picking():
    model, wall, red, blue = _two_parts()
    scene = bim.Environment()
    behavior = bim.Behavior(cast_shadow=False, receive_shadow=False)
    view = bim.View(
        source=model,
        environment=scene,
        style=(
            bim.Material(color="white", opacity=0.5),
            behavior @ wall @ red,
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
        del view.environment
        _image(panel)
        assert len(layout.group.children) == 1
    finally:
        panel.close()


def test_independent_maps_and_shared_environment_updates():
    models, _, _ = _walls()
    scene = bim.Environment(shadows=True, shadow_resolution=256)
    a = bim.View(source=models, environment=scene)
    b = bim.View(
        source=models,
        environment=bim.Environment(scene, shadow_resolution=512),
    )
    left, right = _panel(a), _panel(b)
    try:
        first = _image(left)
        second = _image(right)
        assert left._renderer._shadow_view.size[:2] == (256, 256)
        assert right._renderer._shadow_view.size[:2] == (512, 512)
        np.testing.assert_array_equal(first, _image(left))
        np.testing.assert_array_equal(second, _image(right))
        scene.shadows = False
        for port in (left, right):
            _image(port)
            assert port._renderer._shadow_view is None
    finally:
        a.close()
        b.close()
