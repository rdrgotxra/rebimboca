"""Exercise fixed style sources and replaceable view channels."""

import pytest
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _runtime
from rebimboca._definition import Composition

from .models import _wall


def test_restricted_scene_is_global_through_nested_styles_and_empty_scopes():
    paper = bim.Environment(background="ivory", shadows=True)
    sun = bim.Environment(background="gray", sun_intensity=2)
    mixed = bim.Style(bim.style.hidden, environment=sun)
    restricted = mixed @ "wall" @ "wall"
    study = bim.Style(restricted)
    view = bim.View(
        "wall", "door", style=(bim.Style(environment=paper), study @ [])
    )
    assert view.resolve("wall") == {}
    assert view.resolve() == {
        "background": "gray",
        "shadows": True,
        "sun_intensity": 2,
    }
    report = view.explain()
    assert report["resolved"] == view.resolve()
    assert report["decisions"]["background"][0]["path"] == (
        view.style[-1],
        restricted,
        sun,
    )
    view.style = view.style[0], study
    assert view.resolve("wall") == {"visible": False}
    assert view.resolve("door") == {}
    del sun.background
    assert view.resolve()["background"] == "ivory"


def test_environment_only_style_ignores_content_predicates():
    def unexpected(_):
        pytest.fail("A global setting must not read an element")

    view = bim.View("wall", style=bim.style.night @ bim.element(unexpected))
    assert view.resolve() == bim.environment.night.resolve()
    assert view.resolve("wall") == {}
    assert view.explain("wall")["resolved"] == {}
    assert "wall" in view._visible()


def test_replacing_the_representation_preserves_the_camera():
    view = bim.View("wall", style=bim.style.hidden, camera=bim.camera.top)
    view.style = bim.Style(bim.style.concrete, bim.style.night)
    assert view.resolve("wall") == bim.material.concrete.resolve()
    assert view.camera == (bim.camera.top,)
    del view.style
    assert view.resolve() == bim.environment.default.resolve()
    assert view.camera == (bim.camera.top,)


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
    local = getattr(bim.View, key, None)
    fixed_key = "composition" if key == "style" else key
    fixed = getattr(bim.Style, fixed_key, None)
    assert (local is not None) == (key in ("style", "camera"))
    assert (fixed is not None) == (key != "camera")
    for descriptor in (local, fixed):
        if descriptor is None:
            continue
        assert isinstance(descriptor, Composition)
        assert descriptor.family is family
        assert descriptor.restrictions is (
            family not in (bim.Environment, bim.Camera)
        )
        assert family.__name__ in descriptor.__doc__
    if local:
        assert local.replaceable
    if not fixed:
        return
    assert not fixed.replaceable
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
    base = bim.Style(material=first)
    plan = Plan(style=base)
    plan.style = base
    with pytest.raises(TypeError):
        plan.style += (bim.Style(material=(bim.Behavior(),)),)
    assert not events
    plan.style = bim.Style(material=second)
    assert len(events) == 1
    definitions, scene_only = events[0]
    assert second in definitions and first not in definitions
    assert not scene_only
    plan.style += (bim.Style(environment=(bim.Environment(shadows=True),)),)
    del plan.style
    assert [scene for _, scene in events] == [False, True, False]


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
        style=(
            *(base, accent),
            bim.Style(
                material=tint @ "door",
                behavior=bim.presets.hidden.behavior[0] @ "wall",
                environment=scene,
            ),
        ),
    )
    study = bim.Style(*view.style)
    assert study.composition == view.style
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
        view.style[-1],
        view.style[-1].material[0],
    )
    del view.style
    assert view.resolve("door") == {}
    assert other.resolve("door")["color"] == "green"


@pytest.mark.parametrize(
    "key, family, wrong",
    [
        ("style", bim.Style, bim.Material),
        ("camera", bim.Camera, bim.Style),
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
        assert bim.Camera(*items).composition == items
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


def test_style_layers_preserve_priority_and_retain_paths():
    sun = bim.Environment(shadows=True, sun_intensity=3)
    paint = bim.Material(color="ivory")
    base = bim.Style(material=paint, environment=sun)
    glass = bim.Material(opacity=0.3) @ "Glass"
    study = bim.Style(base, material=glass)
    view = bim.View(source="w", style=study)
    view.style += (bim.Style(material=(bim.Material(color="red") @ "w",)),)
    view.style += (
        bim.Style(behavior=(bim.Behavior(selectable=False) @ "Glass",)),
    )
    view.style += (bim.Style(environment=(bim.Environment(sun_intensity=1),)),)
    view.style += (
        bim.Style(environment=(bim.Environment(background="white"),)),
    )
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
    assert [x["layer"] for x in choices] == ["style", "style"]
    assert choices[1]["path"] == (study, base, sun)
    assert view.explain("w")["decisions"]["color"][0]["layer"] == "style"
    assert study.resolve() == {"color": "ivory"}
    view.style = study @ "other" @ "w"
    assert view.resolve("w") == {}
    assert view.resolve()["sun_intensity"] == 3
    del view.style
    assert "sun_intensity" not in view.resolve()


def test_shared_overrides_and_inherited_shadows_update_open_views():
    model, wall = _wall(0)
    scene = bim.Environment(shadows=True)
    paint = bim.Material(color="red")
    study = bim.Style(environment=scene)
    a, b = [
        bim.View(source=model, style=(study, bim.Style(material=paint)))
        for _ in range(2)
    ]
    try:
        panels = [v.present(RenderCanvas(size=(64, 64))) for v in (a, b)]

        def shadows():
            for panel in panels:
                panel.canvas.draw()
            return [panel._sun.cast_shadow for panel in panels]

        assert shadows() == [True, True]
        original = a.style
        a.style += (bim.Style(environment=bim.Environment(shadows=False)),)
        assert shadows() == [False, True]
        paint.color = "orange"
        assert a.resolve(wall) == b.resolve(wall) == {"color": "orange"}
        scene.shadows = False
        assert shadows() == [False, False]
        a.style = original
        scene.shadows = True
        assert shadows() == [True, True]
        a.style = bim.Style(material=bim.Material(color="blue"))
        assert shadows() == [False, True]
        assert a.resolve(wall)["color"] == "blue"
        a.style += (bim.Style(study),)
        assert shadows() == [True, True]
        del a.style
        assert shadows() == [False, True]
    finally:
        a.close()
        b.close()
