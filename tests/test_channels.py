"""Exercise fixed style sources and replaceable view channels."""

import pytest
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _runtime
from rebimboca._definition import Composition

from .models import _wall


def test_scene_skips_restricted_subtrees_even_when_the_target_matches():
    paper = bim.Style(background="ivory", shadows=True)
    sun = bim.Style(background="gray", sun_intensity=2)
    mixed = bim.Style(bim.style.hidden, sun)
    restricted = mixed @ "wall" @ "wall"
    study = bim.Style(restricted)
    view = bim.View("wall", "door", style=(paper, mixed @ []))
    assert view.resolve("wall") == {}
    assert view.resolve() == paper.declared
    view.style = paper, study
    assert view.resolve("wall") == {"visible": False}
    assert view.resolve("door") == {}
    report = view.explain()
    assert report["resolved"] == view.resolve() == paper.declared
    assert "sun_intensity" not in report["decisions"]
    assert report["decisions"]["background"][0]["path"] == (paper,)
    assert all(
        d["definition"] is not sun for d in report["decisions"]["background"]
    )


def test_later_scene_edits_affect_only_unrestricted_uses():
    finish = bim.Style(color="red")
    local = bim.View("wall", style=finish @ "wall")
    full = bim.View("wall", style=finish)
    before = local.resolve()
    finish.background = "black"
    finish.shadows = True
    finish.color = "blue"
    assert local.resolve() == before
    assert full.resolve() == {"background": "black", "shadows": True}
    assert local.resolve("wall") == full.resolve("wall") == {"color": "blue"}
    local.style = finish, finish @ "wall"
    assert local.resolve() == full.resolve()
    assert local.explain()["decisions"]["background"][0]["path"] == (finish,)


def test_environment_only_style_ignores_content_predicates():
    def unexpected(_):
        pytest.fail("A global setting must not read an element")

    view = bim.View("wall", style=bim.style.night @ bim.element(unexpected))
    assert view.resolve() == bim.style.default.resolve()
    assert view.resolve("wall") == {}
    assert view.explain("wall")["resolved"] == {}
    assert "wall" in view._visible()


def test_replacing_the_representation_preserves_the_camera():
    view = bim.View("wall", style=bim.style.hidden, camera=bim.camera.top)
    view.style = bim.Style(bim.style.concrete, bim.style.night)
    assert view.resolve("wall") == bim.style.concrete.resolve()
    assert view.camera == (bim.camera.top,)
    del view.style
    assert view.resolve() == bim.style.default.resolve()
    assert view.camera == (bim.camera.top,)


def test_positional_composition_rejects_replacement_at_declaration():
    with pytest.raises(TypeError, match="replaceable=True.*explicit family"):
        Composition(replaceable=True)


@pytest.mark.parametrize(
    "key, family",
    [
        ("style", bim.Style),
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
        assert descriptor.restrictions is (family is bim.Style)
        assert family.__name__ in descriptor.__doc__
    if local:
        assert local.replaceable
    if not fixed:
        return
    assert not fixed.replaceable
    with pytest.raises(AttributeError, match="read-only"):
        delattr(bim.Style(), fixed_key)


def test_replacement_rebinds_before_notifying_once(monkeypatch):
    class Paint(bim.Style):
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
    base = bim.Style(first)
    plan = Plan(style=base)
    plan.style = base
    with pytest.raises(TypeError):
        plan.style += (bim.Camera(),)
    assert not events
    plan.style = bim.Style(second)
    assert len(events) == 1
    definitions, scene_only = events[0]
    assert second in definitions and first not in definitions
    assert not scene_only
    plan.style += (bim.Style(bim.Style(shadows=True)),)
    del plan.style
    assert [scene for _, scene in events] == [False, True, False]


@pytest.mark.parametrize(
    "key, item",
    [
        ("material", bim.Style()),
        ("material", bim.Style() @ "wall"),
        ("behavior", bim.Style()),
        ("behavior", bim.Style() @ "wall"),
        ("environment", bim.Style()),
    ],
)
def test_style_rejects_obsolete_channels(key, item):
    with pytest.raises(TypeError, match=key):
        bim.Style(**{key: item})
    assert not hasattr(bim.Style(), key)


def test_promoting_a_view_preserves_precedence_and_sharing():
    base = bim.Style(bim.Style(color="white", opacity=0.6))
    accent = bim.Style(bim.Style(color="blue")) @ "wall"
    tint = bim.Style(color="red")
    scene = bim.Style(shadows=True)
    view = bim.View(
        source=("wall", "door"),
        style=(
            *(base, accent),
            bim.Style(tint @ "door", bim.style.hidden @ "wall", scene),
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
        view.style[-1].composition[0],
    )
    del view.style
    assert view.resolve("door") == {}
    assert other.resolve("door")["color"] == "green"


@pytest.mark.parametrize(
    "key, family, wrong",
    [
        ("style", bim.Style, bim.Camera),
        ("camera", bim.Camera, bim.Style),
    ],
)
def test_channel_normalization_and_atomic_replacement(key, family, wrong):
    a, b = family(), family()
    view = bim.View(**{key: a})
    assert getattr(view, key) == (a,)
    items = (a, b)
    setattr(view, key, items)
    current = getattr(view, key)
    assert isinstance(current, tuple)
    assert current == items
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
        assert getattr(view, key) is current
    delattr(view, key)
    assert getattr(view, key) == ()
    setattr(view, key, a)
    setattr(view, key, None)
    assert getattr(view, key) == ()


def test_style_layers_preserve_priority_and_retain_paths():
    sun = bim.Style(shadows=True, sun_intensity=3)
    paint = bim.Style(color="ivory")
    base = bim.Style(paint, sun)
    glass = bim.Style(opacity=0.3) @ "Glass"
    study = bim.Style(base, glass)
    view = bim.View(source="w", style=study)
    view.style += (bim.Style(bim.Style(color="red") @ "w"),)
    view.style += (bim.Style(bim.Style(selectable=False) @ "Glass"),)
    view.style += (bim.Style(bim.Style(sun_intensity=1)),)
    view.style += (bim.Style(bim.Style(background="white")),)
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
    assert study.resolve() == {"color": "ivory", **sun.declared}
    view.style = study @ "other" @ "w"
    assert view.resolve("w") == {}
    assert "sun_intensity" not in view.resolve()
    del view.style
    assert "sun_intensity" not in view.resolve()


def test_shared_overrides_and_inherited_shadows_update_open_views():
    model, wall = _wall(0)
    scene = bim.Style(shadows=True)
    paint = bim.Style(color="red")
    study = bim.Style(scene)
    a, b = [
        bim.View(source=model, style=(study, bim.Style(paint)))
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
        a.style += (bim.Style(bim.Style(shadows=False)),)
        assert shadows() == [False, True]
        paint.color = "orange"
        assert a.resolve(wall) == b.resolve(wall) == {"color": "orange"}
        scene.shadows = False
        assert shadows() == [False, False]
        a.style = original
        scene.shadows = True
        assert shadows() == [True, True]
        a.style = bim.Style(color="blue")
        assert shadows() == [False, True]
        assert a.resolve(wall)["color"] == "blue"
        a.style += (bim.Style(study),)
        assert shadows() == [True, True]
        del a.style
        assert shadows() == [False, True]
    finally:
        a.close()
        b.close()
