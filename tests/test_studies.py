"""Exercise shared working styles and temporary study layers."""

import rebimboca as bim

from .test_ifc import _wall


def test_shared_working_style_and_explicit_view_variation():
    finish = bim.Material(opacity=0.6)
    paper = bim.Style(finish, background="ivory")
    left = bim.View(source="wall", style=paper)
    right = bim.View(source="wall", style=paper)
    assert left.style is right.style is paper

    left.style = bim.Style(paper, background="white")
    paper.background = "gray"
    finish.opacity = 0.4
    assert left.resolve() == {"background": "white"}
    assert right.resolve() == {"background": "gray"}
    assert left.resolve("wall") == right.resolve("wall") == {"opacity": 0.4}
    left.style = paper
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
    study = bim.Style(existing, supports)
    paper = bim.Style(background="ivory")
    left = bim.View(source=(model, other), style=(paper, study))
    right = bim.View(source=(model, other), style=(paper, study))

    translucent = (
        bim.Style(red, bim.Material(opacity=0.5)) @ existing.selection
    )
    left.style = (paper, translucent, supports)
    assert left.resolve(wall) == {"color": "red", "opacity": 0.5}
    assert right.resolve(wall) == {"color": "red"}
    assert left.resolve(column) == right.resolve(column) == {"color": "red"}

    red.color = "orange"
    extra = model.create_entity("IfcWall", Representation=wall.Representation)
    bim.update(left, right)
    assert left.resolve(extra) == {"color": "orange", "opacity": 0.5}
    assert right.resolve(extra) == {"color": "orange"}
    assert left.resolve(column) == right.resolve(column) == {"color": "orange"}

    left.style = (paper, supports)
    assert left.resolve(wall) == {}
    assert left.resolve(column) == {"color": "orange"}
    left.style = (paper, study)
    assert left.resolve(extra) == right.resolve(extra)
    left.style = paper
    assert left.resolve(column) == {}
    assert left.resolve() == {"background": "ivory"}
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
    bim.update(live)
    assert live.source() == {"other"}
    assert fixed.source() == {"wall"}
    assert rule.resolve("other") == bim.presets.ghost.resolve("other")
    assert rule.resolve("wall") == {}
