"""Check style declarations, composition and resolution."""

import gc
import typing
import weakref

import numpy as np
import pytest

import rebimboca as bim
from rebimboca import Setting, _runtime

hidden, visible = (
    bim.presets.hidden.behavior[0],
    bim.presets.visible.behavior[0],
)


@pytest.mark.parametrize("name", ["opacity", "color"])
def test_content_settings_belong_to_material(name):
    setting = getattr(bim.Material, name)
    assert isinstance(setting, Setting)
    assert not hasattr(setting, "scope")
    with pytest.raises(TypeError, match=name):
        bim.Style(**{name: None})
    with pytest.raises(AttributeError):
        setattr(bim.Style(), name, None)


def test_omitted_setting_leaves_subclass_property_untouched():
    class Ink(bim.Material):
        @property
        def color(self):
            return "black"

    ink = Ink(opacity=0.5)
    assert ink.color == "black"
    assert ink.resolve("wall") == {"opacity": 0.5}


def test_setting_domains_follow_subclass_overrides_and_live_values():
    class Ink(bim.Material):
        width = Setting(int)
        color = Setting(str)

    class Pen(Ink):
        width = None

    ink = Ink(color="red")
    ink.width = 1
    assert ink.resolve("wall") == {"width": 1, "color": "red"}
    assert ink.resolve() == {"color": "red", "width": 1}
    assert bim.Material(ink).color is None
    assert bim.Style(material=ink).resolve("wall")["color"] == "red"
    assert Pen().resolve("wall") == {}
    assert ink.declared == {"color": "red", "width": 1}
    ink.width = 2
    assert ink.resolve("wall") == {"width": 2, "color": "red"}
    assert bim.Material(color="red").resolve("wall") == {"color": "red"}


@pytest.mark.parametrize(
    "name",
    ["visible", "selectable", "opacity", "color", "background"],
)
def test_none_restores_inheritance_on_construction_and_assignment(name):
    if name == "background":
        base = bim.Environment(background="white")
    elif name in ("visible", "selectable"):
        base = bim.Behavior(visible=False, selectable=False)
    else:
        base = bim.Material(opacity=0, color="red")
    style = type(base)(base, **{name: None})
    assert style.declared == {}
    assert getattr(style, name) is None
    assert style.resolve()[name] is getattr(base, name)
    setattr(style, name, getattr(base, name))
    assert name in style.declared
    setattr(style, name, None)
    assert style.declared == {}
    assert getattr(style, name) is None
    assert style.resolve()[name] is getattr(base, name)
    delattr(base, name)
    assert name not in style.resolve()
    assert getattr(style, name) is None


def test_effect_stores_only_valid_local_declarations():
    style = bim.Behavior()
    assert isinstance(bim.Behavior.visible, Setting)
    assert style.visible is None
    assert style.resolve("wall") == {}
    style.visible = False
    for invalid in (0, 1, "yes"):
        with pytest.raises(TypeError, match="visible expects bool"):
            style.visible = invalid
        with pytest.raises(TypeError, match="visible expects bool"):
            bim.Behavior(visible=invalid)
        assert style.visible is False
    del style.visible
    del style.visible
    assert style.visible is None
    assert style.resolve("wall") == {}


def test_selectable_is_a_content_setting_with_boolean_values():
    style = bim.Behavior(selectable=False)
    assert isinstance(bim.Behavior.selectable, Setting)
    assert style.resolve() == {"selectable": False}
    assert style.resolve("wall") == {"selectable": False}
    for invalid in (0, 1, "yes"):
        with pytest.raises(TypeError, match="selectable expects bool"):
            style.selectable = invalid
    style.selectable = True
    assert style.resolve("wall") == {"selectable": True}
    del style.selectable
    assert style.resolve("wall") == {}


def test_selectable_composes_by_scope_and_priority():
    base = bim.Behavior(selectable=False)
    doors = bim.Behavior(selectable=True) @ "door"
    study = bim.Style(behavior=(base, doors))
    assert study.resolve("wall") == {"selectable": False}
    assert study.resolve("door") == {"selectable": True}


def test_settings_expose_defaults_and_documentation():
    assert bim.Setting is Setting
    custom = Setting(int, default=2, doc="Width in mm.")
    assert custom.default == 2 and custom.doc == "Width in mm."
    assert custom.has_default is True
    plain = Setting(object)
    assert plain.has_default is False and plain.default is None
    explicit = Setting(object, default=None)
    assert explicit.has_default is True and explicit.default is None
    assert bim.Behavior.visible.name == "visible"
    assert bim.Behavior.visible.default is True
    assert bim.Behavior.selectable.default is True
    assert bim.Environment.background.default == "white"
    assert bim.Material.opacity.default is None
    assert "drawn" in bim.Behavior.visible.doc
    with pytest.raises(AttributeError):
        custom.default = 3
    with pytest.raises(AttributeError):
        custom.doc = 3
    with pytest.raises(TypeError, match="default expects int"):
        Setting(int, default="dois")
    with pytest.raises(TypeError, match="rule"):
        Setting(42)
    with pytest.raises(TypeError, match="Callable"):
        Setting(callable)
    with pytest.raises(TypeError, match="isinstance"):
        Setting(typing.Any)
    with pytest.raises(TypeError, match="doc"):
        Setting(bool, doc=1)


def test_custom_setting_names_cannot_shadow_environment_api():
    with pytest.raises(TypeError, match="conflicts"):

        class BadName(bim.Environment):
            name = bim.Setting(str)

    with pytest.raises(TypeError, match="conflicts"):

        class BadMethod(bim.Environment):
            resolve = bim.Setting(object)

    with pytest.raises(TypeError, match="private"):

        class BadPrivate(bim.Environment):
            _hidden = bim.Setting(bool)

    with pytest.raises(TypeError, match="conflicts"):

        class BadFinish(bim.Environment):
            composition = bim.Setting(object)


def test_reassigning_same_callable_does_not_notify_twice(monkeypatch):
    calls = []
    monkeypatch.setattr(
        _runtime, "refresh", lambda affected, **kwargs: calls.append(affected)
    )

    class Dynamic(bim.Material):
        computed = bim.Setting(object)

    style = Dynamic()
    view = bim.View(source="wall", style=bim.Style(material=style))

    def compute(view, element):
        return True

    style.computed = compute
    style.computed = compute
    assert len(calls) == 1
    assert view.style[-1].material == (style,)


def test_setting_handles_array_values_and_ambiguous_equality():
    class Values(bim.Material):
        value = bim.Setting(np.ndarray)

    style = Values()
    first = np.array([1, 2])
    style.value = first
    style.value = np.array([1, 3])
    assert np.array_equal(style.value, [1, 3])

    class Ambiguous:
        def __eq__(self, other):
            raise ValueError("ambiguous")

    class Other(bim.Material):
        value = bim.Setting(object)

    other = Other()
    other.value = Ambiguous()
    other.value = Ambiguous()
    assert isinstance(other.value, Ambiguous)


def test_opacity_accepts_numpy_scalars():
    assert bim.Material(opacity=np.float32(0.5)).opacity == pytest.approx(0.5)
    assert bim.Material(opacity=np.int64(1)).opacity == 1


def test_third_party_environment_declares_and_accepts_custom_settings():
    class Review(bim.Environment):
        width = bim.Setting(int, default=2, doc="Width in mm.")
        page = bim.Setting(str)

    review = Review(width=3, page="A3")
    assert Review.width.name == "width"
    assert Review.width.default == 2
    assert review.width == 3 and review.page == "A3"
    assert review.resolve() == {"page": "A3", "width": 3}
    assert review.explain()["decisions"]["page"][0]["layer"] == "environment"
    assert Review().resolve() == {}
    with pytest.raises(TypeError, match="expects int"):
        review.width = "wide"
    with pytest.raises(TypeError, match="bogus"):
        Review(bogus=1)


def test_shadowed_setting_keyword_accepts_none():
    class Width(bim.Material):
        width = bim.Setting(int)

    class HiddenWidth(Width):
        width = property(lambda self: 7)

    hidden = HiddenWidth(width=None, opacity=0.5)
    assert hidden.width == 7 and hidden.opacity == 0.5


def test_custom_callable_setting_is_data_not_evaluation():
    calls = []

    def compute(view, element):
        calls.append((view, element))
        return True

    class Dynamic(bim.Material):
        computed = bim.Setting(object, doc="Consumer evaluates.")

    dynamic = Dynamic(computed=compute)
    view = bim.View(source="wall", style=bim.Style(material=dynamic))
    assert view.resolve("wall") == {"computed": compute}
    report = view.explain("wall")
    assert report["presented"]["computed"] is compute
    repr(dynamic)
    repr(view)
    view.update()
    assert calls == []
    assert dynamic.computed is compute


def test_unknown_public_attributes_and_foreign_operands_are_rejected():
    style = bim.Style()
    with pytest.raises(AttributeError):
        style.opacty = 0.5
    with pytest.raises(TypeError):
        bim.Style(opacty=0.5)
    with pytest.raises(TypeError):
        style | None
    with pytest.raises(TypeError):
        style + bim.Style()
    with pytest.raises(AttributeError):
        style.on("wall")


def test_composition_keeps_priority_and_live_sources():
    base = bim.Material(color="red", opacity=0.4)
    top = bim.Material(color="blue")
    composed = bim.Style(material=(base, top))
    assert isinstance(composed, bim.Style) and composed is not base
    assert composed.name is None and not hasattr(composed, "declared")
    assert composed.resolve("wall") == {"color": "blue", "opacity": 0.4}
    base.opacity = 0.7
    assert composed.resolve("wall")["opacity"] == 0.7
    top.color = "green"
    assert composed.resolve("wall")["color"] == "green"
    assert top.opacity is None


def test_composition_accepts_restrictions_in_both_orders():
    base = bim.Material(color="red")
    top = bim.Material(color="blue")
    rule = top @ "wall"
    left = bim.Style(material=(base, rule))
    right = bim.Style(material=(rule, base))
    assert left.resolve("wall") == {"color": "blue"}
    assert left.resolve("door") == {"color": "red"}
    assert right.resolve("wall") == {"color": "red"}
    assert right.resolve("door") == {"color": "red"}
    assert (bim.Style(material=(rule, bim.Material(opacity=0.5)))).resolve(
        "wall"
    ) == {
        "color": "blue",
        "opacity": 0.5,
    }


def test_visual_composition_rejects_pipes():
    style = bim.Style()
    rule = style @ "wall"
    for left, right in [(style, rule), (rule, style), (None, style)]:
        with pytest.raises(TypeError):
            left | right


def test_composition_precedence_binds_restrictions_first():
    base = bim.Material(color="red")
    top = bim.Material(color="blue")
    composed = bim.Style(material=(base, top @ "wall"))
    assert composed.resolve("wall") == {"color": "blue"}
    assert composed.resolve("door") == {"color": "red"}


def test_composition_is_a_plain_style_for_subclasses():
    class Ink(bim.Material):
        width = Setting(int)

    ink = Ink(width=2, color="red")
    composed = bim.Style(material=(ink, bim.Material(opacity=0.3)))
    assert type(composed) is bim.Style
    assert composed.resolve("wall") == {
        "width": 2,
        "color": "red",
        "opacity": 0.3,
    }


def test_composition_repr_preserves_explicit_groups():
    base = bim.Material(name="Base", color="red")
    rule = bim.presets.highlight.material[0] @ {"w1", "w2"}
    study = bim.Style(
        bim.Style(material=(base, bim.Material(opacity=0.3))), material=rule
    )
    assert repr(study) == (
        "Style(Style(material=(Material(name='Base', color='red'), "
        "Material(opacity=0.3))), "
        "material=Material(color='#ffb000') @ 2 elements)"
    )


def test_style_constructor_preserves_local_material_order():
    base = bim.Material(color="red")
    top = bim.Material(opacity=0.5)
    assert bim.Style(material=(base, top, base)).material == (base, top, base)
    with pytest.raises(TypeError):
        bim.Style((base, top))
    with pytest.raises(TypeError):
        bim.Style(None)
    local = bim.Style(material=(base, top, bim.Material(color="blue")))
    assert local.resolve("wall") == {
        "color": "blue",
        "opacity": 0.5,
    }


def test_augmented_restriction_rebinds_without_changing_the_shared_style():
    current = hidden
    current @= "wall"
    assert current.resolve("wall") == {"visible": False}
    assert current.resolve("door") == {}
    assert hidden.resolve("door") == {"visible": False}


def test_empty_specializations_are_independent_but_follow_the_source():
    source = bim.Behavior(hidden, selectable=False)
    a, b = bim.Behavior(source), bim.Behavior(source)
    assert a is not b and a is not source
    assert a.declared == b.declared == {}
    assert a.visible is None
    a.visible = True
    source.selectable = True
    assert a.resolve("wall") == {"visible": True, "selectable": True}
    assert b.resolve("wall") == {"visible": False, "selectable": True}


def test_restriction_keeps_the_original_style_without_copying_it():
    from rebimboca._definition import _Restriction

    class Ink(bim.Material):
        width = Setting(int)

        def __copy__(self):
            raise AssertionError("Styles must not be copied")

    ink = Ink(opacity=0.4)
    ink.width = 1
    rule = ink @ "wall"
    assert isinstance(rule, _Restriction)
    assert not isinstance(rule, bim.Style)
    assert rule.source is ink
    assert not hasattr(rule, "declared")
    assert not hasattr(rule, "opacity")
    with pytest.raises(AttributeError):
        rule.source = bim.Style()
    with pytest.raises(AttributeError):
        rule.opacity = 0.3
    ink.opacity = 0.2
    ink.width = 4
    assert rule.resolve("wall") == {"opacity": 0.2, "width": 4}
    assert rule.resolve("door") == {}
    with pytest.raises(TypeError, match="width"):
        ink.width = "thin"


def test_only_explicit_restrictions_limit_local_declarations():
    red = bim.Material(color="red")
    walls = red @ "wall"
    general = bim.Style(material=(walls, bim.Material(opacity=0.5)))
    local = bim.Style(material=(red, bim.Material(opacity=0.5))) @ "wall"
    assert not hasattr(general, "scope")
    assert not hasattr(general, "color")
    assert general.resolve() == {"opacity": 0.5}
    assert general.resolve("door") == {"opacity": 0.5}
    assert general.resolve("wall") == local.resolve("wall")
    assert local.resolve("door") == {}
    assert not callable(red)


def test_composed_reads_are_local_and_resolution_follows_sources():
    base = bim.Style(material=bim.Material(color="red", opacity=0.7))
    top = bim.Material(color="blue")
    study = bim.Style(
        base, material=top, behavior=bim.presets.hidden.behavior[0] @ "wall"
    )
    assert not hasattr(study, "background")
    assert study.resolve("wall")["color"] == "blue"
    assert study.resolve() == {"color": "blue", "opacity": 0.7}
    assert not hasattr(study, "visible")
    assert study.resolve("wall")["visible"] is False
    del top.color
    assert study.resolve("wall")["color"] == "red"
    top.opacity = 0.2
    del top.opacity
    assert top.opacity is None
    assert study.resolve("wall")["opacity"] == 0.7


def test_repeated_restrictions_share_one_style():
    top = bim.Material(bim.Material(opacity=0.3))
    base = bim.Style(material=top)
    walls = base @ {"wall", "door"}
    repeated = walls @ "wall" @ "wall"
    assert repeated.source is walls.source is base
    top.opacity = 0.7
    assert repeated.resolve("door") == {}
    assert bim.Style(repeated).resolve("wall") == {"opacity": 0.7}
    del top.opacity
    assert repeated.resolve("wall") == {"opacity": 0.3}


def test_existing_selections_remain_linked_on_both_sides_of_intersection():
    walls = ["wall"]
    floor = []
    detail = bim.presets.ghost @ (lambda: walls) @ (lambda: floor)
    assert detail.selections[1]() == frozenset()
    floor.append("wall")
    bim.update()
    assert detail.resolve("wall") == bim.presets.ghost.resolve("wall")
    walls.clear()
    bim.update()
    assert detail.resolve("wall") == {}


def test_skipping_a_restriction_does_not_hide_a_shared_source():
    red = bim.Material(color="red")
    study = bim.Style(
        material=(red, bim.Material(color="blue") @ "door", red @ "wall")
    )
    assert study.resolve("door") == {"color": "blue"}
    assert study.resolve("roof") == study.resolve("wall") == {"color": "red"}


def test_specialization_accepts_only_named_declarations():
    paper = bim.Material(opacity=0.3)
    with pytest.raises(TypeError):
        bim.Style("wall", material=paper)
    for name in ("content", "opacty", "resolve", "_scope"):
        with pytest.raises(TypeError, match=name):
            bim.Style(material=paper, **{name: 1})
    with pytest.raises(ValueError, match="opacity"):
        bim.Style(material=(paper, bim.Material(opacity=2)))
    assert paper.opacity == 0.3


def test_successive_restrictions_include_later_local_declarations():
    walls = {"wall_1", "wall_2"}
    floor = {"wall_1", "door_1"}
    visible = bim.Behavior(visible=True)
    variants = (
        visible @ walls @ floor,
        visible @ floor @ walls,
        visible @ (walls & floor),
    )
    for study in variants:
        assert study.resolve("wall_1") == {"visible": True}
        visible.visible = False
        assert study.resolve("wall_1") == {"visible": False}
        assert study.resolve("wall_2") == {}
        assert study.resolve("door_1") == {}
        visible.visible = True


def test_rescoping_keeps_intermediate_scoped_style_live():
    a = bim.Behavior(hidden) @ {"wall", "door"}
    study = a @ {"wall", "slab"}
    a.source.visible = True
    assert study.resolve("wall") == {"visible": True}
    assert study.resolve("door") == {}
    assert study.resolve("slab") == {}


def test_disjoint_scopes_stay_empty_after_specialization():
    empty = (
        bim.Style(material=bim.Material(opacity=0), behavior=visible)
        @ "wall"
        @ "door"
    )
    assert empty.resolve("wall") == empty.resolve("door") == {}
    with pytest.raises(AttributeError):
        empty.background = "white"


def test_selection_is_captured_and_empty_selection_matches_nothing():
    source = ["wall"]
    selection = (key for key in source)
    a = bim.Behavior(hidden) @ selection
    source.append("door")
    a.source.visible = True
    assert list(selection) == []
    assert a.resolve("wall") == {"visible": True}
    assert a.resolve("door") == {}
    assert (hidden @ 17).resolve(17) == {"visible": False}
    assert (hidden @ []).resolve("wall") == {}
    assert hidden.resolve("wall") == {"visible": False}
    empty = hidden @ None
    assert empty.selection() == frozenset()
    assert empty.resolve("wall") == empty.resolve(None) == {}


def test_nested_selections_unite_before_scopes_intersect():
    walls = ["w1", "w2"]
    doors = ("d1", "d2")
    scoped = hidden @ (walls, doors)
    walls.clear()
    assert scoped.selection() == frozenset({"w1", "w2", "d1", "d2"})
    detail = scoped @ ("w1", [["d2", "slab"]])
    assert detail.selections[0] is scoped.selection
    assert detail.selections[1]() == {"w1", "d2", "slab"}
    with pytest.raises(TypeError, match="not Styles"):
        hidden @ (doors, [bim.presets.ghost])


def test_styles_are_not_selection_targets():
    mixed = ["wall", bim.presets.hidden.behavior[0]]
    generated = (item for item in mixed)
    for target in (
        bim.Style(),
        bim.presets.ghost,
        bim.presets.hidden.behavior[0],
        mixed,
        generated,
        [hidden @ "wall"],
    ):
        with pytest.raises(TypeError, match="not Styles"):
            bim.presets.ghost @ target


def test_ifc_entity_is_a_single_selection_element():
    import ifcopenshell as ifc

    model = ifc.file(schema="IFC4")
    wall = model.create_entity("IfcWall", Name="Z")
    ghost = bim.Material(opacity=0.3)

    assert (ghost @ wall).resolve(wall) == {"opacity": 0.3}
    assert (ghost @ wall).resolve(wall) == (ghost @ [wall]).resolve(wall)
    assert (ghost @ wall).selection() == frozenset({wall})


@pytest.mark.parametrize(
    ("name", "setting", "original", "custom"),
    [
        ("hidden", "visible", False, True),
        ("visible", "visible", True, False),
        ("alert", "color", "#ff6347", "red"),
    ],
)
def test_presets_share_local_edits_and_deletions(
    name, setting, original, custom
):
    preset = getattr(bim.presets, name)
    assert isinstance(preset, bim.Style)
    preset = (preset.material or preset.behavior)[0]
    assert not hasattr(bim, name)
    a, b = type(preset)(preset), type(preset)(preset)
    assert a is not b
    assert getattr(preset, setting) == original
    remaining = preset.resolve("wall")
    assert remaining.pop(setting) == original
    assert preset.resolve("wall") == {**remaining, setting: original}
    try:
        setattr(a, setting, original)
        setattr(preset, setting, custom)
        assert a.resolve("wall") == {**remaining, setting: original}
        assert b.resolve("wall") == {**remaining, setting: custom}
        delattr(a, setting)
        assert a.resolve("wall") == {**remaining, setting: custom}
        delattr(preset, setting)
        assert getattr(preset, setting) is None
        assert preset.resolve("wall") == remaining
        assert a.resolve("wall") == b.resolve("wall") == remaining
    finally:
        setattr(preset, setting, original)


def test_opacity_is_a_local_declaration_and_accepts_endpoints():
    a = bim.Material()
    assert a.opacity is None
    assert a.resolve("wall") == {}
    a.opacity = 0
    assert a.opacity == 0
    assert bim.Material(opacity=1.0).opacity == 1.0
    del a.opacity
    assert a.opacity is None


@pytest.mark.parametrize("value", [True, False, "0.5"])
def test_opacity_rejects_invalid_types(value):
    style = bim.Material(opacity=0.3)
    with pytest.raises(TypeError, match="opacity expects"):
        style.opacity = value
    with pytest.raises(TypeError, match="opacity expects"):
        bim.Material(opacity=value)
    assert style.opacity == 0.3


@pytest.mark.parametrize(
    "value", [-0.1, 1.1, float("nan"), float("inf"), float("-inf")]
)
def test_opacity_rejects_invalid_range(value):
    with pytest.raises(ValueError, match="between 0 and 1"):
        bim.Material(opacity=value)


def test_background_uses_native_color_validation_before_storage():
    from pygfx import Color

    style = bim.Environment(background=Color("white"))
    assert style.background == Color("white")
    style.background = (1, 0, 0)
    assert style.background == (1, 0, 0)
    style.background = Color("blue")
    with pytest.raises(ValueError):
        style.background = "not-a-color"
    assert style.background == Color("blue")
    style.background = None
    assert style.resolve() == {}


def test_restricting_an_entire_style_distributes_all_content():
    base = bim.Material(opacity=0.3)
    review = bim.Style(material=base, behavior=bim.Behavior(visible=True))
    scoped = review @ "wall"
    assert scoped.resolve() == {}
    assert scoped.resolve("wall") == review.resolve()
    assert scoped.resolve("door") == {}
    base.opacity = 0.6
    assert scoped.resolve("wall") == {"visible": True, "opacity": 0.6}


def test_style_repr_shows_effective_values_and_scope():
    assert repr(bim.Style()) == "Style()"
    assert (
        repr(bim.Environment(background="ivory"))
        == "Environment(background='ivory')"
    )
    assert repr(bim.Material(opacity=0.3)) == "Material(opacity=0.3)"
    faint = bim.Material(opacity=0.3)
    assert (
        repr(bim.Style(material=faint))
        == "Style(material=Material(opacity=0.3))"
    )
    assert (
        repr(faint @ {"wall", "door"}) == "Material(opacity=0.3) @ 2 elements"
    )
    assert repr(faint @ "wall") == "Material(opacity=0.3) @ 1 element"


def test_source_and_scope_are_read_only_links():
    paper = bim.Material(opacity=0.4)
    faint = bim.Style(material=paper)
    walls = faint @ {"w1", "w2"}
    assert faint.material == (paper,) and paper.composition == ()
    assert walls.selection() == frozenset({"w1", "w2"})
    with pytest.raises(AttributeError):
        faint.composition = (paper,)
    with pytest.raises(AttributeError):
        walls.selection = bim.Selection()


def test_reading_a_setting_returns_the_local_value():
    paper = bim.Environment(background="ivory")
    faint = bim.Environment(paper, background="white")
    assert faint.background == "white"
    assert faint.declared == {"background": "white"}
    del faint.background
    assert faint.background is None
    assert faint.resolve()["background"] == "ivory"
    assert paper.declared == {"background": "ivory"}


def test_environment_cannot_be_distributed_or_used_as_content():
    paper = bim.Environment(background="ivory")
    with pytest.raises(TypeError):
        paper @ "wall"
    assert (
        bim.View(style=bim.Style(environment=paper) @ "wall").resolve()
        == paper.resolve()
    )
    with pytest.raises(TypeError):
        bim.View(style=paper)
    with pytest.raises(TypeError):
        bim.View(style=bim.Style(environment=bim.Style()))


def test_restricted_composition_keeps_live_behavior_and_independent_scene():
    class Studio(bim.Environment):
        exposure = Setting(float)

    scene = Studio(background="ivory", exposure=1.5)
    behavior = bim.Behavior()
    facade = bim.Style(behavior=behavior @ "Glass")
    view = bim.View(
        source=["a", "b"], style=(facade @ "a", bim.Style(environment=scene))
    )
    behavior.selectable = False
    scene.exposure = 2.0
    assert view.resolve() == {"background": "ivory", "exposure": 2.0}
    assert view.resolve("a", surface="Glass") == {"selectable": False}
    assert view.resolve("a", surface="Frame") == {}
    assert view.resolve("b", surface="Glass") == {}
    assert set(view.explain()["decisions"]) == {"background", "exposure"}


def test_ghost_specializes_appearance_and_behavior_independently():
    ghost = bim.presets.ghost
    assert isinstance(ghost, bim.Style)
    variant = bim.Style(
        ghost,
        material=bim.Material(opacity=0.6),
        behavior=bim.Behavior(selectable=True),
    )
    assert variant.resolve() == ghost.resolve() | {
        "opacity": 0.6,
        "selectable": True,
    }
    assert ghost.resolve()["selectable"] is False
    assert ghost.resolve()["opacity"] == 0.25
    assert bim.Material().pygfx.pick_write is False


def test_inherited_custom_settings_follow_view_and_element_scope():
    class Ink(bim.Material):
        width = Setting(int)

    class Paper(bim.Environment):
        paper_size = Setting(str)

    class Pen(Ink):
        __slots__ = ("label",)

        def __init__(self, label):
            super().__init__()
            self.label = label

    base = Pen("cut")
    ink = base
    ink.width = 2
    paper = Paper(paper_size="A3")
    detail = Ink(ink) @ {"wall", "door"} @ "wall"
    assert detail.source.composition == (ink,)
    assert ink.label == "cut"
    assert paper.resolve() == {"paper_size": "A3"}
    assert detail.resolve() == {}
    with pytest.raises(AttributeError):
        detail.paper_size = "A4"
    plan = bim.View(
        source=("wall", "door"),
        style=(
            bim.Style(material=(ink, detail)),
            bim.Style(environment=paper),
        ),
    )
    assert plan.resolve()["paper_size"] == "A3"
    detail.source.width = 0
    assert plan.resolve("wall") == {"width": 0}
    assert plan.resolve("door") == {"width": 2}
    del detail.source.width
    ink.width = 4
    assert plan.resolve("wall") == {"width": 4}


def test_resolution_releases_dynamic_subclasses():
    class Temporary(bim.Material):
        width = Setting(int)

    ref = weakref.ref(Temporary)
    Temporary(opacity=0.5).resolve("wall")
    del Temporary
    gc.collect()
    assert ref() is None


def test_constructor_validates_without_scanning_views(monkeypatch):
    calls = []
    monkeypatch.setattr(_runtime, "notify", lambda *args: calls.append(args))
    paper = bim.Behavior(visible=True)
    with pytest.raises(ValueError):
        bim.Material(opacity=2)
    assert not calls
    del paper.visible
    paper.visible = None
    assert calls == [(paper,)]
