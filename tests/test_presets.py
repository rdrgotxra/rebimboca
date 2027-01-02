"""Exercise shared presets in their view channels."""

import pytest

import rebimboca as bim
from rebimboca import camera, style
from rebimboca._material import Palette

from .models import _two_parts


@pytest.mark.parametrize(
    ("library", "family"),
    [
        (style, bim.Style),
        (bim.material, bim.Style),
        (bim.scene, bim.Style),
        (camera, bim.Camera),
    ],
)
def test_each_library_exports_only_its_own_family(library, family):
    assert library.__all__
    for name in library.__all__:
        assert isinstance(getattr(library, name), family)


@pytest.mark.parametrize("library", [bim.material, bim.scene])
def test_collections_share_styles_and_keep_their_editorial_scope(library):
    for name in library.__all__:
        preset = getattr(library, name)
        assert getattr(style, name) is preset
        values = preset.resolve()
        assert values
        for key in values:
            assert getattr(bim.Style, key).scene is (library is bim.scene)


@pytest.mark.parametrize("library", [style, bim.material, bim.scene, camera])
def test_official_presets_are_read_only_but_variations_are_editable(library):
    for name in library.__all__:
        preset = getattr(library, name)
        key = "zoom" if library is camera else "opacity"
        with pytest.raises(AttributeError, match=rf"{name}\(\)"):
            setattr(preset, key, 0.5)
        with pytest.raises(AttributeError, match="read-only"):
            delattr(preset, key)
        with pytest.raises(AttributeError, match="read-only"):
            preset.name = "Local"
        local = preset()
        setattr(local, key, 0.5)
        assert local.resolve()[key] == 0.5
        delattr(local, key)
        assert local.resolve() == preset.resolve()


def test_catalog_names_and_restrictions_are_visible_in_the_console():
    assert repr(style.wood) == "material.wood"
    assert repr(camera.top(zoom=2)) == "camera.top(zoom=2.0)"
    assert repr(style.ghost(opacity=0.4)) == "style.ghost(opacity=0.4)"
    assert repr(style.maquette) == "style.maquette"
    local = bim.scene.night()
    rule = local @ "wall"
    assert repr(rule) == "scene.night() @ 1 element [no content settings]"
    local.color = "blue"
    assert repr(rule) == "scene.night(color='blue') @ 1 element"


def test_calling_a_preset_keeps_shared_sources_and_local_overrides():
    context = style.ghost(opacity=0.4, selectable=True)
    other = style.ghost()
    assert context.composition == other.composition == (style.ghost,)
    assert context.declared == {"opacity": 0.4, "selectable": True}
    assert other.declared == {}
    assert context.resolve() == style.ghost.resolve() | context.declared
    assert other.resolve()["opacity"] == 0.25
    context.opacity = None
    assert context.resolve()["opacity"] == 0.25


def test_append_keeps_previous_sources_and_validates_before_replacement():
    view = bim.View("wall", "door")
    view.style += style.maquette
    previous = view.style
    view.style += bim.scene.night
    paint = style.alert(color="red")
    view.style += paint @ "wall"
    assert previous == (style.maquette,)
    assert view.resolve() == bim.scene.night.resolve()
    assert view.resolve("wall")["color"] == "red"
    paint.color = "blue"
    assert view.resolve("wall")["color"] == "blue"
    view.style += (style.hidden @ "door", style.visible @ "wall")
    assert view.resolve("door")["visible"] is False
    view.camera += camera.top
    view.camera += bim.Camera(zoom=2)
    assert view.explain()["camera"]["resolved"]["zoom"] == 2
    current = view.style
    for invalid in (camera.top, None, (style.hidden, camera.top)):
        with pytest.raises(TypeError, match="view.style"):
            view.style += invalid
        assert view.style is current
    with pytest.raises(TypeError, match="view.camera"):
        view.camera += style.maquette
    assert len(view.camera) == 2


def test_calling_a_style_places_new_sources_before_local_settings():
    tint = bim.Style(color="red", background="white")
    accent = bim.Style(color="blue", background="black") @ "door"
    study = tint(accent, opacity=0.6, background="ivory")
    assert study.composition == (tint, accent)
    view = bim.View("door", "wall", style=study)
    assert view.resolve("door") == {"color": "blue", "opacity": 0.6}
    assert view.resolve("wall") == {"color": "red", "opacity": 0.6}
    assert view.resolve() == {"background": "ivory"}
    del study.background
    assert view.resolve() == {"background": "white"}
    assert view.explain()["decisions"]["background"][0]["path"] == (
        study,
        tint,
    )


def test_camera_call_preserves_the_preset_and_tracks_live_sources():
    first = camera.isometric(zoom=1.5)
    second = first(zoom=2)
    view = bim.View(camera=second)
    assert first.composition == (camera.isometric,)
    assert second.composition == (first,)
    assert view.explain()["camera"]["resolved"]["zoom"] == 2
    del second.zoom
    first.zoom = 3
    assert view.explain()["camera"]["resolved"]["zoom"] == 3
    assert camera.isometric.zoom is None


@pytest.mark.parametrize("preset", [style.alert, style.ghost, style.night])
def test_strings_are_not_positional_settings(preset):
    with pytest.raises(TypeError, match="Style"):
        preset("red")


def test_restricted_style_can_gain_and_lose_content_after_binding():
    calls = []

    def matches(item):
        calls.append(item)
        return True

    base = style.night()
    view = bim.View("wall", style=base @ bim.element(matches))
    assert view._visible()["wall"].base[0] == {}
    assert not calls
    base.visible = False
    assert not view._visible()
    assert calls == ["wall"]
    del base.visible
    assert view.resolve("wall") == {}
    assert calls == ["wall"]
    assert view.resolve() == style.default.resolve()


def test_local_variations_preserve_shared_presets():
    paint = style.wood(color="#112233")
    view = bim.View(
        "wall",
        "door",
        camera=camera.top,
        style=(
            style.ghost,
            bim.Style(paint @ "door", style.hidden @ "wall", style.studio),
        ),
    )
    assert view.resolve("wall")["visible"] is False
    assert view.resolve("door")["color"] == "#112233"
    assert view.resolve()["shadows"] is True
    assert view.explain()["camera"]["resolved"] == camera.top.resolve()
    del paint.color
    assert view.resolve("door")["color"] == style.wood.color != "#112233"


def test_maquette_chooses_a_finish_per_surface_and_accepts_restrictions():
    model, wall, frame, glass = _two_parts()
    frame.Styles[0].Transparency = 0.0
    view = bim.View(
        model, style=style.maquette @ wall, camera=camera.isometric
    )
    assert view.resolve(wall, surface=frame) == style.cardboard.resolve()
    assert view.resolve(wall, surface=glass) == style.acrylic.resolve()
    parts = Palette().resolve(*view._representation())
    assert parts[wall, frame].material.opacity == 1
    assert parts[wall, glass].material.opacity == pytest.approx(
        style.acrylic.opacity
    )
    assert view.render((128, 96)).shape == (96, 128, 4)
    view.camera = camera.top
    assert view.render((128, 96)).shape == (96, 128, 4)
