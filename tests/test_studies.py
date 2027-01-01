"""Exercise shared working styles and temporary study layers."""

import pytest

import rebimboca as bim

from .models import _wall


def test_environment_changes_reuse_prepared_content():
    model, wall = _wall(0)
    behavior = bim.Behavior(selectable=False)
    study = bim.Style(material=bim.Material(color="lime"), behavior=behavior)
    view = bim.View(source=model, style=study)
    frame = view._representation()
    scene = bim.Environment(background="white")
    view.style += (bim.Style(environment=scene),)
    scene.background = "black"
    assert view._representation() is frame
    assert view.explain()["decisions"]["background"][0]["definition"] is scene
    view.style = study
    assert view._representation() is frame
    assert view.resolve() == bim.presets.default.environment[0].resolve()
    assert view.style == (study,)
    behavior.selectable = True
    assert view._representation() is not frame
    assert view.resolve(wall) == {"selectable": True, "color": "lime"}


def test_invalid_replacements_preserve_both_bindings():
    scene = bim.Environment(background="ivory")
    study = bim.Style(behavior=bim.Behavior(visible=False))
    view = bim.View(style=(study, bim.Style(environment=scene)))
    with pytest.raises(TypeError):
        view.style = bim.Style(environment=study)
    with pytest.raises(TypeError):
        view.style = scene
    assert view.style[-1].environment == (scene,) and view.style[0] is study


def test_shared_working_style_and_explicit_view_variation():
    finish = bim.Material(opacity=0.6)
    paper = bim.Environment(background="ivory")
    left = bim.View(
        source="wall", style=bim.Style(material=finish, environment=paper)
    )
    right = bim.View(
        source="wall", style=bim.Style(material=finish, environment=paper)
    )
    assert (
        left.style[-1].environment[0]
        is right.style[-1].environment[0]
        is paper
    )

    left.style = bim.Style(
        *left.style, environment=bim.Environment(paper, background="white")
    )
    paper.background = "gray"
    finish.opacity = 0.4
    assert left.resolve() == {"background": "white"}
    assert right.resolve() == {"background": "gray"}
    assert left.resolve("wall") == right.resolve("wall") == {"opacity": 0.4}
    left.style = right.style
    assert left.resolve() == right.resolve()


def test_replace_one_part_of_a_shared_study_and_restore_it():
    model, wall = _wall(0)
    other, support = _wall(4)
    column = other.create_entity(
        "IfcColumn", Representation=support.Representation
    )

    def walls():
        return model.by_type("IfcWall")

    red = bim.Material(color="red")
    existing = red @ walls
    supports = red @ column
    study = bim.Style(material=(existing, supports))
    paper = bim.Environment(background="ivory")
    left = bim.View(
        source=(model, other), style=(study, bim.Style(environment=paper))
    )
    right = bim.View(
        source=(model, other), style=(study, bim.Style(environment=paper))
    )

    translucent = (
        bim.Style(material=(red, bim.Material(opacity=0.5)))
        @ existing.selection
    )
    left.style = bim.Style(translucent, material=supports)
    assert left.resolve(wall) == {"color": "red", "opacity": 0.5}
    assert right.resolve(wall) == {"color": "red"}
    assert left.resolve(column) == right.resolve(column) == {"color": "red"}

    red.color = "orange"
    extra = model.create_entity("IfcWall", Representation=wall.Representation)
    bim.update()
    assert left.resolve(extra) == {"color": "orange", "opacity": 0.5}
    assert right.resolve(extra) == {"color": "orange"}
    assert left.resolve(column) == right.resolve(column) == {"color": "orange"}

    left.style = bim.Style(material=supports)
    assert left.resolve(wall) == {}
    assert left.resolve(column) == {"color": "orange"}
    left.style = study
    assert left.resolve(extra) == right.resolve(extra)
    del left.style
    assert left.resolve(column) == {}
    assert left.resolve() == bim.environment.default.resolve()
    assert right.resolve(column) == {"color": "orange"}


def test_reuse_an_intersection_as_a_view_source_or_a_snapshot():
    floor = ["wall"]
    walls = ["wall", "other"]

    def level():
        return floor

    rule = bim.presets.ghost @ walls @ level
    intersection = rule.selections[0] & rule.selections[1]
    live = bim.View(source=intersection)
    fixed = bim.View(source=intersection())
    floor[:] = ["other"]
    live.update()
    assert live.source() == {"other"}
    assert fixed.source() == {"wall"}
    assert rule.resolve("other") == bim.presets.ghost.resolve("other")
    assert rule.resolve("wall") == {}
