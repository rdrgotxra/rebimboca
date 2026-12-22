"""Check provenance without a graphics backend."""

import rebimboca as bim


def test_explain_reports_nested_scope_and_shadowed_declarations():
    base = bim.Style(color="blue", background="ivory")
    red = bim.Style(color="red")
    rule = red @ "w"
    top = bim.Style(rule) @ ["w", "d"]
    view = bim.View(
        source=["w", "d", "x"], exclude="x", style=base, overlay=top
    )
    assert view.explain()["decisions"]["background"][0]["style"] is base
    assert view.explain("x")["content"] == "excluded"
    assert view.explain("outside")["content"] == "outside"
    assert view.explain("d")["presented"] == {"color": "blue"}
    try:
        bim.selection.set("w")
        report = view.explain("w")
        assert report["resolved"] == view.resolve("w")
        assert report["presented"] == view._visible()["w"]
        choices = report["decisions"]["color"]
        assert [item["layer"] for item in choices] == [
            "selection",
            "overlay",
            "style",
        ]
        assert choices[1]["path"] == (top, top.sources[0], rule, red)
        assert choices[1]["style"] is red
        red.opacity = 0
        assert view.explain("w")["presented"]["color"] == "red"
    finally:
        bim.selection.set()
