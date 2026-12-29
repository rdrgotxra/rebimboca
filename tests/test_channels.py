"""Exercise local overrides independently of the reference style."""

import pytest
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim

from .test_ifc import _wall


@pytest.mark.parametrize(
    "key, family, wrong",
    [
        ("style", bim.Style, bim.Material),
        ("material", bim.Material, bim.Behavior),
        ("behavior", bim.Behavior, bim.Style),
        ("environment", bim.Environment, bim.Material),
    ],
)
def test_channel_normalization_and_atomic_replacement(key, family, wrong):
    a, b = family(), family()
    view = bim.View(**{key: a})
    assert getattr(view, key) == (a,)
    items = (a, b)
    setattr(view, key, items)
    assert getattr(view, key) is items
    assert getattr(bim.Style(**{key: items}), key) == items
    for invalid in (wrong(), (a, wrong()), (items,), (None,), [a]):
        with pytest.raises(TypeError):
            setattr(view, key, invalid)
        with pytest.raises(TypeError):
            bim.Style(**{key: invalid})
        assert getattr(view, key) is items
    delattr(view, key)
    assert getattr(view, key) == ()
    setattr(view, key, a)
    setattr(view, key, None)
    assert getattr(view, key) == ()


def test_local_overrides_survive_reference_changes_and_retain_paths():
    sun = bim.Environment(shadows=True, sun_intensity=3)
    paint = bim.Material(color="ivory")
    base = bim.Style(paint, sun)
    glass = bim.Material(opacity=0.3) @ "Glass"
    study = bim.Style(style=base, material=glass)
    view = bim.View(source="w", style=study)
    view.material += (bim.Material(color="red") @ "w",)
    view.behavior += (bim.Behavior(selectable=False) @ "Glass",)
    view.environment += (bim.Environment(sun_intensity=1),)
    view.environment += (bim.Environment(background="white"),)
    assert view.resolve() == {
        "background": "white",
        "shadows": True,
        "sun_intensity": 1,
    }
    assert view.resolve("w", surface="Glass") == {
        "color": "red",
        "opacity": 0.3,
        "selectable": False,
    }
    choices = view.explain()["decisions"]["sun_intensity"]
    assert [x["layer"] for x in choices] == ["environment", "style"]
    assert choices[1]["path"] == (study, base, sun)
    assert view.explain("w")["decisions"]["color"][0]["layer"] == "material"
    assert study.resolve() == {"color": "ivory"}
    with pytest.raises(TypeError, match="Environment"):
        study @ "w"
    view.style = bim.Style(bim.Material(color="green"))
    assert view.resolve("w") == {"color": "red"}
    assert "shadows" not in view.resolve()
    assert view.resolve("w", surface="Glass")["selectable"] is False
    del view.material
    assert view.resolve("w") == {"color": "green"}
    view.style = (base, study)
    del view.environment
    assert view.resolve()["sun_intensity"] == 3


def test_shared_overrides_and_inherited_shadows_update_open_views():
    model, wall = _wall(0)
    scene = bim.Environment(shadows=True)
    paint = bim.Material(color="red")
    study = bim.Style(environment=scene)
    a, b = [
        bim.View(source=model, style=study, material=paint) for _ in range(2)
    ]
    try:
        panels = [v.present(RenderCanvas(size=(64, 64))) for v in (a, b)]

        def shadows():
            for panel in panels:
                panel.canvas.draw()
            return [panel._sun.cast_shadow for panel in panels]

        assert shadows() == [True, True]
        a.environment = bim.Environment(shadows=False)
        assert shadows() == [False, True]
        paint.color = "orange"
        assert a.resolve(wall) == b.resolve(wall) == {"color": "orange"}
        scene.shadows = False
        assert shadows() == [False, False]
        del a.environment
        scene.shadows = True
        assert shadows() == [True, True]
        a.style = bim.Style(bim.Material(color="blue"))
        assert shadows() == [False, True]
        assert a.resolve(wall)["color"] == "orange"
        a.style += (bim.Style(study),)
        assert shadows() == [True, True]
        del a.style
        assert shadows() == [False, True]
    finally:
        a.close()
        b.close()
