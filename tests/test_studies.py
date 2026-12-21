"""Exercise identical study workflows in both style implementations."""

import rebimboca as bim

from .test_ifc import _wall


def test_shared_working_style_and_explicit_view_variation():
    paper = bim.Style(background="ivory", opacity=0.6)
    left = bim.View(source="wall", style=paper)
    right = bim.View(source="wall", style=paper)
    assert left.style is right.style is paper

    left.style = bim.Style(paper, background="white")
    paper.background = "gray"
    paper.opacity = 0.4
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
    walls = bim.Selection(lambda: model.by_type("IfcWall"))
    red = bim.Style(color="red")
    existing = red @ walls
    supports = red @ column
    study = bim.Style(existing, supports)
    paper = bim.Style(background="ivory")
    left = bim.View(source=(model, other), style=paper, overlay=study)
    right = bim.View(source=(model, other), style=paper, overlay=study)

    translucent = bim.Style(red, opacity=0.5) @ existing.selection
    left.overlay = bim.Style(translucent, supports)
    assert left.resolve(wall) == {"color": "red", "opacity": 0.5}
    assert right.resolve(wall) == {"color": "red"}
    assert left.resolve(column) == right.resolve(column) == {"color": "red"}

    red.color = "orange"
    extra = model.create_entity("IfcWall", Representation=wall.Representation)
    bim.session.update(model)
    assert left.resolve(extra) == {"color": "orange", "opacity": 0.5}
    assert right.resolve(extra) == {"color": "orange"}
    assert left.resolve(column) == right.resolve(column) == {"color": "orange"}

    left.overlay = supports
    assert left.resolve(wall) == {}
    assert left.resolve(column) == {"color": "orange"}
    left.overlay = study
    assert left.resolve(extra) == right.resolve(extra)
    del left.overlay
    assert left.resolve(column) == {}
    assert left.resolve() == {"background": "ivory"}
    assert right.overlay is study


def test_reuse_an_intersection_as_a_view_source_or_a_snapshot():
    floor = ["wall"]
    walls = bim.Selection(["wall", "other"])
    level = bim.Selection(lambda: floor)
    rule = bim.presets.ghost @ walls @ level
    live = bim.View(source=rule.selection)
    fixed = bim.View(source=rule.selection())
    floor[:] = ["other"]
    bim.session.update()
    assert live.source == {"other"}
    assert fixed.source == {"wall"}
    assert rule.resolve("other") == {"opacity": 0.3}
    assert rule.resolve("wall") == {}
