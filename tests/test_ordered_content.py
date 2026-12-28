"""Compare ordered content declarations with the parts sent to pygfx."""

import pygfx as gfx
import pytest

import rebimboca as bim
from rebimboca._material import Palette
from rebimboca._meshes import Layout, by_material, by_surface

from .test_ifc import _wall
from .test_material import _two_parts


def _check_parts(view, palette, pairs):
    parts = palette.resolve(*view._representation())
    visible = set()
    for element, surface in pairs:
        props = view.resolve(element, surface=surface)
        if not props.get("visible", True) or props["opacity"] == 0:
            continue
        visible.add((element, surface))
        mesh = parts[element, surface].material
        assert mesh.color == gfx.Color(props["color"])
        assert mesh.opacity == pytest.approx(props["opacity"])
        assert mesh.pick_write is props.get("selectable", True)
        assert mesh.flat_shading is (props.get("shading") == "flat")
    assert parts.keys() == visible
    return parts


def test_visibility_and_opacity_can_be_restored_independently():
    model, wall, red, blue = _two_parts()
    glass = bim.Material(opacity=0)
    context = bim.Style(glass, visible=False, selectable=False)
    restore = bim.Material(opacity=1)
    view = bim.View(source=model, style=(context, restore @ red))
    palette = Palette()

    def parts():
        return palette.resolve(*view._representation())

    assert not parts()
    view.style = context, restore @ red, bim.presets.visible @ blue
    assert not parts()
    view.style = context, restore @ red, bim.presets.visible @ wall
    assert parts().keys() == {(wall, red)}
    assert not parts()[wall, red].material.pick_write
    context.selectable = True
    assert parts()[wall, red].material.pick_write
    assert glass.declared == {"opacity": 0}


def test_nested_order_and_local_overrides_are_per_property():
    model, wall, red, blue = _two_parts()
    base = bim.Material(color="white", opacity=0.2)
    finish = bim.Material(bim.Material(shading="flat"), color="lime")
    override = bim.Material(opacity=0.5)
    paper = bim.Style(base, bim.Style(finish @ red), override)
    glass = bim.Material(opacity=0.7)
    view = bim.View(source=model, style=(paper, glass @ red))
    palette = Palette()
    pairs = [(wall, red), (wall, blue)]
    assert finish.resolve(wall, surface=red) == {
        "color": "lime",
        "shading": "flat",
    }
    assert paper.resolve(wall, surface=red) == {
        **finish.resolve(),
        "opacity": 0.5,
    }
    assert view.resolve(wall, surface=red) == {
        **finish.resolve(),
        "opacity": 0.7,
    }
    assert view.resolve(wall, surface=blue) == {
        "color": "white",
        "opacity": 0.5,
    }
    _check_parts(view, palette, pairs)
    override.color = "yellow"
    del glass.opacity
    assert view.resolve(wall, surface=red) == {
        "color": "yellow",
        "opacity": 0.5,
        "shading": "flat",
    }
    _check_parts(view, palette, pairs)


@pytest.mark.parametrize(
    "definition", [lambda **kw: bim.Style(bim.Material(**kw)), bim.Material]
)
def test_federated_scopes_match_every_restriction_on_the_pair(definition):
    first, a, red, blue = _two_parts()
    second, b, other, back = _two_parts()
    assert first != second and red.id() == other.id()
    red.Name = other.Name = "Glass"
    blue.Name = back.Name = "glass"
    tint = definition(color="lime") @ "Glass"
    local = definition(opacity=0.4) @ red
    rule = definition(opacity=0.6) @ b @ "Glass" @ other
    view = bim.View(
        source=(a, b),
        style=(bim.Material(color="white", opacity=1), tint, rule, local),
    )
    expected = {
        (a, red): ("lime", 0.4),
        (a, blue): ("white", 1),
        (b, other): ("lime", 0.6),
        (b, back): ("white", 1),
    }
    for (element, surface), (color, opacity) in expected.items():
        assert view.resolve(element, surface=surface) == {
            "color": color,
            "opacity": opacity,
        }
    assert rule.resolve(a, surface=other) == {}
    assert rule.resolve(b, surface=red) == {}
    assert rule.resolve(b, surface=other) == {"opacity": 0.6}
    _check_parts(view, Palette(), expected)


@pytest.mark.parametrize(
    "definition", [lambda **kw: bim.Style(bim.Material(**kw)), bim.Material]
)
def test_live_scopes_on_shared_surfaces_and_unstyled_geometry(definition):
    model, wall, red, blue = _two_parts()
    peer = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    plain_model, plain = _wall(0)
    plain.Name = red.Name = "Glass"
    targets = bim.Selection()
    accent = definition(color="lime")
    study = bim.Style(accent @ (targets | "Glass")) @ (wall, peer, plain)
    view = bim.View(
        source=(model, plain_model),
        style=(bim.Material(color="white", opacity=1), study),
    )
    pairs = [(e, s) for e in (wall, peer) for s in (red, blue)]
    pairs.append((plain, None))
    palette = Palette()
    for target in (wall, peer, plain, blue, None):
        targets.set(target)
        for element, surface in pairs:
            match = surface == red or element in targets or surface in targets
            expected = "lime" if match else "white"
            assert view.resolve(element, surface=surface)["color"] == expected
        _check_parts(view, palette, pairs)


@pytest.mark.parametrize("layout", [by_surface, by_material])
def test_visibility_picking_and_selection_follow_each_surface(layout):
    model, wall, red, blue = _two_parts()
    cursor = bim.Selection()
    restore = bim.Material(opacity=0.5)
    block = bim.Style(visible=False, selectable=False)
    view = bim.View(
        source=model,
        selection=cursor,
        style=(
            bim.Material(color="white", opacity=0),
            restore @ red,
            bim.Material(opacity=0.5) @ blue,
            block @ blue,
        ),
    )
    palette = Palette()
    pairs = [(wall, red), (wall, blue)]
    assert _check_parts(view, palette, pairs).keys() == {(wall, red)}
    cursor.set(wall)
    parts = palette.resolve(*view._representation())
    assert parts.keys() == {(wall, red)}
    selected = gfx.Color(bim.presets.selected.color)
    assert parts[wall, red].material.color == selected
    restore.opacity = 0
    assert not palette.resolve(*view._representation())
    cursor.set()
    restore.opacity = 0.5
    block.visible = True
    meshes = Layout(layout)
    for selectable in (False, True, False):
        block.selectable = selectable
        parts = _check_parts(view, palette, pairs)
        assert parts.keys() == set(pairs)
        meshes.update(parts)
        for group in (meshes.group, meshes.pick_group):
            assert {
                meshes.pick(mesh, face)
                for mesh in group.children
                if mesh.material.pick_write
                for face in range(mesh.geometry.indices.nitems)
            } == (set(pairs) if selectable else {(wall, red)})
