"""Exercise local overrides independently of the reference style."""

import pytest
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _runtime
from rebimboca._definition import Composition

from .test_ifc import _wall


def test_positional_composition_rejects_replacement_at_declaration():
    with pytest.raises(TypeError, match="replaceable=True.*explicit family"):
        Composition(replaceable=True)


@pytest.mark.parametrize(
    "key, family",
    [
        ("style", bim.Style),
        ("material", bim.Material),
        ("behavior", bim.Behavior),
        ("environment", bim.Environment),
        ("camera", bim.Camera),
    ],
)
def test_descriptors_share_rules_but_only_views_allow_replacement(key, family):
    local = getattr(bim.View, key)
    fixed_key = "composition" if key == "style" else key
    fixed = getattr(bim.Style, fixed_key)
    for descriptor in (local, fixed):
        assert isinstance(descriptor, Composition)
        assert descriptor.family is family
        assert descriptor.restrictions is (
            family not in (bim.Environment, bim.Camera)
        )
        assert family.__name__ in descriptor.__doc__
    assert local.replaceable and not fixed.replaceable
    with pytest.raises(AttributeError, match="read-only"):
        delattr(bim.Style(), fixed_key)


def test_replacement_rebinds_before_notifying_once(monkeypatch):
    class Paint(bim.Material):
        def __eq__(self, other):
            raise AssertionError("Shared definitions compare by identity")

        __hash__ = object.__hash__

    class Plan(bim.View):
        pass

    events = []

    def observe(views, *, view_only=False):
        (view,) = views
        events.append((view._dependencies.definitions.copy(), view_only))

    monkeypatch.setattr(_runtime, "refresh", observe)
    first, second = Paint(color="red"), Paint(color="red")
    plan = Plan(material=first)
    plan.material = (first,)
    with pytest.raises(TypeError):
        plan.material += (bim.Behavior(),)
    assert not events
    plan.material = second
    assert len(events) == 1
    definitions, scene_only = events[0]
    assert second in definitions and first not in definitions
    assert not scene_only
    plan.environment += (bim.Environment(shadows=True),)
    del plan.environment
    assert [scene for _, scene in events] == [False, True, True]


@pytest.mark.parametrize(
    "key, item",
    [
        ("material", bim.Material()),
        ("material", bim.Material() @ "wall"),
        ("behavior", bim.Behavior()),
        ("behavior", bim.Behavior() @ "wall"),
        ("environment", bim.Environment()),
    ],
)
def test_style_requires_named_non_style_sources(key, item):
    with pytest.raises(TypeError, match=f"Style\\({key}="):
        bim.Style(bim.Style(), item)
    style = bim.Style(**{key: item})
    assert style.composition == ()
    assert getattr(style, key) == (item,)
    with pytest.raises(AttributeError):
        setattr(style, key, ())


def test_promoting_a_view_preserves_precedence_and_sharing():
    base = bim.Style(material=bim.Material(color="white", opacity=0.6))
    accent = bim.Style(material=bim.Material(color="blue")) @ "wall"
    tint = bim.Material(color="red")
    scene = bim.Environment(shadows=True)
    view = bim.View(
        source=("wall", "door"),
        style=(base, accent),
        material=tint @ "door",
        behavior=bim.presets.hidden.behavior[0] @ "wall",
        environment=scene,
    )
    study = bim.Style(
        *view.style,
        material=view.material,
        behavior=view.behavior,
        environment=view.environment,
    )
    assert study.composition == (base, accent)
    assert not hasattr(study, "style")
    other = bim.View(source=view.source, style=study)
    assert (
        other.resolve("wall")
        == view.resolve("wall")
        == {
            "color": "blue",
            "opacity": 0.6,
            "visible": False,
        }
    )
    tint.color = "green"
    assert (
        other.resolve("door")
        == view.resolve("door")
        == {
            "color": "green",
            "opacity": 0.6,
        }
    )
    assert other.resolve() == view.resolve()
    assert other.explain("door")["decisions"]["color"][0]["path"] == (
        study,
        view.material[0],
    )
    del view.material
    assert view.resolve("door")["color"] == "white"
    assert other.resolve("door")["color"] == "green"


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
    if key == "style":
        assert bim.Style(*items).composition == items
        with pytest.raises(TypeError, match="positionally"):
            bim.Style(style=items)
    else:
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
    base = bim.Style(material=paint, environment=sun)
    glass = bim.Material(opacity=0.3) @ "Glass"
    study = bim.Style(base, material=glass)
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
    view.style = bim.Style(material=bim.Material(color="green"))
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
        a.style = bim.Style(material=bim.Material(color="blue"))
        assert shadows() == [False, True]
        assert a.resolve(wall)["color"] == "orange"
        a.style += (bim.Style(study),)
        assert shadows() == [True, True]
        del a.style
        assert shadows() == [False, True]
    finally:
        a.close()
        b.close()
