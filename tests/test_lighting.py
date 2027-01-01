"""Exercise scene lighting, material variants and selection feedback."""

import numpy as np
import pygfx as gfx
import pytest
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca._material import Palette

from .models import _cylinder, _two_parts


@pytest.mark.parametrize(
    ("family", "name"),
    [
        (bim.Material, "shininess"),
        (bim.Material, "wireframe_thickness"),
        (bim.Material, "emissive_intensity"),
        (bim.Environment, "ambient_intensity"),
        (bim.Environment, "sun_intensity"),
    ],
)
def test_numeric_settings_reject_invalid_edits(family, name):
    obj = family(**{name: 2})
    for bad in (True, "2", -1, np.nan, np.inf):
        with pytest.raises((TypeError, ValueError), match=name):
            setattr(obj, name, bad)
    assert obj.resolve() == {name: 2}


def test_setting_validation_and_normalized_sun_direction():
    for bad in ((0, 0, 0), (1, 2), (1, 2, 3, 4), (0, np.nan, 1), (True, 0, 0)):
        with pytest.raises((ValueError, TypeError), match="sun_direction"):
            bim.Environment(sun_direction=bad)
    base = bim.Environment(sun_direction=[0, 3, 4])
    scene = bim.Environment(base, sun_direction=(0, 0, -5))
    assert scene.sun_direction == (0, 0, -1)
    del scene.sun_direction
    assert scene.resolve() == {"sun_direction": (0, 0.6, 0.8)}
    assert bim.Environment().resolve() == bim.Material().resolve() == {}
    with pytest.raises(ValueError, match="model"):
        bim.Material(model="flat")
    with pytest.raises(ValueError, match="wireframe_thickness"):
        bim.Material(wireframe_thickness=0)
    with pytest.raises(TypeError, match="highlightable"):
        bim.Behavior(highlightable=1)
    with pytest.raises(TypeError, match="wireframe"):
        bim.Material(wireframe=1)


def test_inactive_settings_survive_without_fragmenting_palette():
    model, wall, red, blue = _two_parts()
    paint = bim.Material(model="unlit", color="white", opacity=1)
    detail = bim.Material(
        shading="flat",
        shininess=75,
        specular=gfx.Color("orange"),
        emissive="red",
        emissive_intensity=2,
        wireframe_thickness=3,
    )
    view = bim.View(
        source=model, style=bim.Style(material=(paint, detail @ red))
    )
    palette = Palette()
    parts = palette.resolve(*view._representation())
    unlit = parts[wall, red].material
    assert unlit is parts[wall, blue].material
    assert type(unlit) is gfx.MeshBasicMaterial
    report = view.explain(wall, surface=red)["appearance"]
    assert report["resolved"]["shininess"] == 75
    assert report["effective"]["shininess"] is None
    del paint.model
    parts = palette.resolve(*view._representation())
    lit = parts[wall, red].material
    assert lit is not parts[wall, blue].material
    assert lit.flat_shading and lit.shininess == 75
    assert lit.specular == "orange" and lit.emissive == "red"
    assert lit.emissive_intensity == 2
    detail.wireframe = True
    assert detail.pygfx.wireframe_thickness == 3
    assert not detail.pygfx.pick_write


def test_black_and_disabled_emission_share_the_original_palette_entry():
    model, wall, red, _ = _two_parts()
    paint = bim.Material()
    view = bim.View(source=model, style=bim.Style(material=paint))
    palette = Palette()

    def native():
        return palette.resolve(*view._representation())[wall, red].material

    original = native()
    assert bim.Material.emissive_intensity.default == 1
    assert paint.resolve() == {}
    paint.emissive_intensity = 4
    for black in ("black", "#000", (0, 0, 0), gfx.Color("black")):
        paint.emissive = black
        assert native() is original
        assert paint.emissive_intensity == 4
    paint.emissive_intensity = 0
    paint.emissive = "red"
    assert native() is original
    report = view.explain(wall, surface=red)["appearance"]
    assert report["resolved"]["emissive"] == "red"
    assert report["effective"]["emissive"] is None
    del paint.emissive_intensity
    assert native().emissive_intensity == 1
    assert native().emissive == "red"


def test_live_lighting_emission_and_wireframe_pixels():
    model, _ = _cylinder()
    paint = bim.Material(color="gray")
    scene = bim.Environment(
        background="black", ambient_intensity=0, sun_intensity=0
    )
    view = bim.View(
        source=model, style=bim.Style(material=paint, environment=scene)
    )
    port = view.present(RenderCanvas(size=(200, 200), pixel_ratio=1))

    def draw():
        return np.asarray(port.canvas.draw())[..., :3].copy()

    try:
        dark = draw()
        frame = view._representation()
        mesh = port._layout.group.children[0]
        native = mesh.material
        scene.ambient_color = "blue"
        scene.ambient_intensity = 1
        assert draw()[..., 2].sum() > dark[..., 2].sum()
        scene.ambient_intensity = 0
        scene.sun_color = "red"
        scene.sun_intensity = 2
        sunlit = draw()
        assert sunlit[..., 0].sum() > dark[..., 0].sum()
        scene.sun_direction = (-3, 4, -8)
        assert not np.array_equal(sunlit, draw())
        assert view._representation() is frame
        assert port._layout.group.children[0] is mesh
        assert mesh.material is native
        scene.sun_intensity = 0
        paint.emissive = "lime"
        glowing = draw()
        assert glowing[..., 1].sum() > dark[..., 1].sum()
        paint.emissive_intensity = 0
        np.testing.assert_array_equal(draw(), dark)
        del paint.emissive_intensity
        np.testing.assert_array_equal(draw(), glowing)
        paint.model = "unlit"
        solid = draw()
        scene.ambient_intensity = 3
        np.testing.assert_array_equal(draw(), solid)
        paint.wireframe = True
        paint.wireframe_thickness = 0.5
        thin = draw()
        paint.wireframe_thickness = 2
        assert thin.sum() < draw().sum() <= solid.sum()
        paint.wireframe = False
        np.testing.assert_array_equal(draw(), solid)
    finally:
        view.close()


def test_highlight_is_independent_of_click_and_explicit_cursor_rules():
    model, wall, red, blue = _two_parts()
    cursor = bim.Selection()
    behavior = bim.Behavior(highlightable=False)
    manual = bim.Material(color="lime") @ cursor
    view = bim.View(
        source=model,
        selection=cursor,
        style=bim.Style(
            material=manual,
            behavior=(behavior @ red, bim.Behavior(selectable=False) @ blue),
        ),
    )
    cursor.set(wall)
    parts = Palette().resolve(*view._representation())
    assert parts[wall, red].material.pick_write
    assert parts[wall, red].material.color == "lime"
    assert not parts[wall, blue].material.pick_write
    assert parts[wall, blue].material.color == "lime"
    report = view.explain(wall, surface=red)
    assert report["resolved"] == report["presented"]
    assert report["decisions"]["color"][0]["layer"] == "style"
    del behavior.highlightable
    assert view.explain(wall, surface=red)["presented"]["color"] == "lime"
    assert cursor() == {wall}
