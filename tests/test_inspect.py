"""Check provenance without a graphics backend."""

import rebimboca as bim


def test_explain_reports_nested_scope_and_shadowed_declarations():
    base = bim.Style(color="blue")
    scene = bim.Style(background="ivory")
    red = bim.Style(color="red")
    rule = red @ "w"
    top = bim.Style(rule) @ ["w", "d"]
    view = bim.View(
        source=["w", "d", "x"],
        style=(
            bim.Style(bim.Style(base), top),
            bim.Style(scene),
        ),
    )
    assert view.explain()["decisions"]["background"][0]["definition"] is scene
    assert view.explain("x")["content"] == "included"
    assert view.explain("outside")["content"] == "outside"
    assert view.explain("d")["presented"] == {"color": "blue"}
    try:
        bim.selection.set("w")
        report = view.explain("w")
        assert report["resolved"] == view.resolve("w")
        assert view._visible()["w"].for_surface() == (
            report["resolved"],
            report["presented"],
        )
        choices = report["decisions"]["color"]
        assert [item["status"] for item in choices] == [
            "winner",
            "overridden",
            "overridden",
        ]
        assert choices[0]["value"] == report["presented"]["color"]
        assert choices[1]["value"] == report["resolved"]["color"]
        assert [item["layer"] for item in choices] == [
            "selection",
            "style",
            "style",
        ]
        assert choices[1]["path"] == (view.style[0], top, rule)
        assert choices[1]["definition"] is red
        red.opacity = 0
        assert view.explain("w")["presented"]["color"] == "red"
    finally:
        bim.selection.set()


def test_explain_reports_selectable_declarations():
    study = bim.Style(selectable=False) @ "wall"
    view = bim.View(source="wall", style=bim.Style(study))
    report = view.explain("wall")
    assert report["presented"]["selectable"] is False
    assert report["decisions"]["selectable"][0]["layer"] == "style"


def test_shared_material_layer_has_two_paths_but_one_contribution():
    clay = bim.Style(color="ivory")
    glass = bim.Style(opacity=0.3)
    paper = bim.Style(clay)
    study = bim.Style(paper, bim.Style(glass), paper @ "wall")
    report = study.explain("wall")
    assert report["resolved"] == study.resolve("wall")
    assert report["appearance"]["resolved"] == {
        "color": "ivory",
        "opacity": 0.3,
    }
    paths = report["decisions"]["color"]
    assert [choice["definition"] for choice in paths] == [clay, clay]
    assert paths[0]["path"] == (study, study.composition[-1], clay)
    assert paths[1]["path"] == (study, paper, clay)
    assert "style" not in paths[0]
