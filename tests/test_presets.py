"""Exercise shared presets in their view channels."""

import pytest

import rebimboca as bim
from rebimboca import behavior, camera, environment, material, style
from rebimboca._material import Palette

from .models import _two_parts


@pytest.mark.parametrize(
    ("library", "family"),
    [
        (style, bim.Style),
        (material, bim.Material),
        (behavior, bim.Behavior),
        (environment, bim.Environment),
        (camera, bim.Camera),
    ],
)
def test_each_library_exports_only_its_own_family(library, family):
    assert library.__all__
    for name in library.__all__:
        assert isinstance(getattr(library, name), family)


def test_original_presets_share_the_same_objects():
    for name in bim.presets.__all__:
        assert getattr(style, name) is getattr(bim.presets, name)
    assert style.default.environment == (environment.default,)
    assert style.ghost.material == (material.ghost,)
    assert style.ghost.behavior == (behavior.ghost,)
    assert style.hidden.behavior == (behavior.hidden,)
    assert style.selected.material == (material.selected,)


def test_local_variations_preserve_shared_presets():
    paint = bim.Material(material.wood, color="#112233")
    view = bim.View(
        "wall",
        "door",
        camera=camera.top,
        style=(
            style.ghost,
            bim.Style(
                material=paint @ "door",
                behavior=behavior.hidden @ "wall",
                environment=environment.studio,
            ),
        ),
    )
    assert view.resolve("wall")["visible"] is False
    assert view.resolve("door")["color"] == "#112233"
    assert view.resolve()["shadows"] is True
    assert view.explain()["camera"]["resolved"] == camera.top.resolve()
    del paint.color
    assert view.resolve("door")["color"] == material.wood.color != "#112233"


def test_maquette_chooses_a_finish_per_surface_and_accepts_restrictions():
    model, wall, frame, glass = _two_parts()
    frame.Styles[0].Transparency = 0.0
    view = bim.View(
        model, style=style.maquette @ wall, camera=camera.isometric
    )
    assert view.resolve(wall, surface=frame) == material.cardboard.resolve()
    assert view.resolve(wall, surface=glass) == material.acrylic.resolve()
    parts = Palette().resolve(*view._representation())
    assert parts[wall, frame].material.opacity == 1
    assert parts[wall, glass].material.opacity == pytest.approx(
        material.acrylic.opacity
    )
    assert view.render((128, 96)).shape == (96, 128, 4)
    view.camera = camera.top
    assert view.render((128, 96)).shape == (96, 128, 4)
