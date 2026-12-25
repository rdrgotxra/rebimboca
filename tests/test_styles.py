"""Check style declarations, composition and resolution."""

import gc
import typing
import weakref

import numpy as np
import pytest

import rebimboca as bim
from rebimboca import _runtime
from rebimboca._style import Setting
from rebimboca.presets import hidden, visible


def test_setting_scope_selects_element_or_view():
    assert isinstance(bim.Style.material, Setting)
    assert bim.Style.material.scope == "element"
    assert bim.Style.background.scope == "view"
    with pytest.raises(TypeError):
        Setting(int)
    with pytest.raises(ValueError, match="Expected 'element' or 'view'"):
        Setting(int, "_element")


def test_omitted_setting_leaves_subclass_property_untouched():
    class Ink(bim.Style):
        @property
        def color(self):
            return "black"

    ink = Ink(opacity=0.5)
    assert ink.color == "black"
    assert ink.resolve("wall") == {"opacity": 0.5}


def test_setting_domains_follow_subclass_overrides_and_live_values():
    class Ink(bim.Style):
        width = Setting(int, "element")
        color = Setting(str, "view")

    class Pen(Ink):
        width = None

    ink = Ink(color="red")
    ink.width = 1
    assert ink.resolve("wall") == {"width": 1}
    assert ink.resolve() == {"color": "red"}
    assert bim.Style(ink).color is None
    assert bim.Style(ink).resolve()["color"] == "red"
    assert Pen().resolve("wall") == {}
    assert ink.declared == {"color": "red", "width": 1}
    ink.width = 2
    assert ink.resolve("wall") == {"width": 2}
    assert bim.Style(color="red").resolve("wall") == {"color": "red"}


@pytest.mark.parametrize(
    "name",
    ["visible", "selectable", "opacity", "color", "background", "material"],
)
def test_none_restores_inheritance_on_construction_and_assignment(name):
    base = bim.Style(
        visible=False,
        selectable=False,
        opacity=0,
        color="red",
        background="white",
        material=lambda surface: None,
    )
    target = None if name == "background" else "wall"
    style = bim.Style(base, **{name: None})
    assert style.declared == {}
    assert getattr(style, name) is None
    assert style.resolve(target)[name] is getattr(base, name)
    setattr(style, name, getattr(base, name))
    assert name in style.declared
    setattr(style, name, None)
    assert style.declared == {}
    assert getattr(style, name) is None
    assert style.resolve(target)[name] is getattr(base, name)
    delattr(base, name)
    assert name not in style.resolve(target)
    assert getattr(style, name) is None


def test_effect_stores_only_valid_local_declarations():
    style = bim.Style()
    assert isinstance(bim.Style.visible, Setting)
    assert style.visible is None
    assert style.resolve("wall") == {}
    style.visible = False
    for invalid in (0, 1, "yes"):
        with pytest.raises(TypeError, match="visible expects bool"):
            style.visible = invalid
        with pytest.raises(TypeError, match="visible expects bool"):
            bim.Style(visible=invalid)
        assert style.visible is False
    del style.visible
    del style.visible
    assert style.visible is None
    assert style.resolve("wall") == {}


def test_selectable_is_an_element_setting_with_boolean_values():
    style = bim.Style(selectable=False)
    assert isinstance(bim.Style.selectable, Setting)
    assert bim.Style.selectable.scope == "element"
    assert style.resolve() == {}
    assert style.resolve("wall") == {"selectable": False}
    for invalid in (0, 1, "yes"):
        with pytest.raises(TypeError, match="selectable expects bool"):
            style.selectable = invalid
    style.selectable = True
    assert style.resolve("wall") == {"selectable": True}
    del style.selectable
    assert style.resolve("wall") == {}


def test_selectable_composes_by_scope_and_priority():
    base = bim.Style(selectable=False)
    doors = bim.Style(selectable=True) @ "door"
    study = base | doors
    assert study.resolve("wall") == {"selectable": False}
    assert study.resolve("door") == {"selectable": True}


def test_settings_expose_scope_defaults_and_documentation():
    assert bim.Setting is Setting
    custom = Setting(int, "element", default=2, doc="Width in mm.")
    assert custom.default == 2 and custom.doc == "Width in mm."
    assert custom.has_default is True
    plain = Setting(object, "element")
    assert plain.has_default is False and plain.default is None
    explicit = Setting(object, "element", default=None)
    assert explicit.has_default is True and explicit.default is None
    assert bim.Style.visible.name == "visible"
    assert bim.Style.visible.default is True
    assert bim.Style.selectable.default is True
    assert bim.Style.background.default == "white"
    assert bim.Style.opacity.default is None
    assert "drawn" in bim.Style.visible.doc
    with pytest.raises(AttributeError):
        custom.default = 3
    with pytest.raises(AttributeError):
        custom.doc = 3
    with pytest.raises(TypeError, match="default expects int"):
        Setting(int, "element", default="dois")
    with pytest.raises(TypeError, match="rule"):
        Setting(42, "element")
    with pytest.raises(TypeError, match="Callable"):
        Setting(callable, "element")
    with pytest.raises(TypeError, match="isinstance"):
        Setting(typing.Any, "element")
    with pytest.raises(TypeError, match="doc"):
        Setting(bool, "element", doc=1)


def test_custom_setting_names_cannot_shadow_style_api():
    with pytest.raises(TypeError, match="conflicts"):

        class BadName(bim.Style):
            name = bim.Setting(str, "view")

    with pytest.raises(TypeError, match="conflicts"):

        class BadMethod(bim.Style):
            resolve = bim.Setting(object, "element")

    with pytest.raises(TypeError, match="private"):

        class BadPrivate(bim.Style):
            _hidden = bim.Setting(bool, "view")


def test_volatile_setting_notifies_on_same_callable(monkeypatch):
    calls = []
    monkeypatch.setattr(
        _runtime, "refresh", lambda affected, **kwargs: calls.append(affected)
    )

    class Dynamic(bim.Style):
        computed = bim.Setting(object, "element")
        live = bim.Setting(object, "element", volatile=True)

    style = Dynamic()
    view = bim.View(source="wall", style=style)

    def compute(view, element):
        return True

    style.computed = compute
    style.computed = compute
    assert len(calls) == 1
    calls.clear()
    style.live = compute
    style.live = compute
    assert len(calls) == 2
    calls.clear()
    marker = object()
    style.live = marker
    style.live = marker
    assert len(calls) == 2
    assert view.style is style


def test_setting_handles_array_values_and_ambiguous_equality():
    class Values(bim.Style):
        value = bim.Setting(np.ndarray, "element")

    style = Values()
    first = np.array([1, 2])
    style.value = first
    style.value = np.array([1, 3])
    assert np.array_equal(style.value, [1, 3])

    class Ambiguous:
        def __eq__(self, other):
            raise ValueError("ambiguous")

    class Other(bim.Style):
        value = bim.Setting(object, "element")

    other = Other()
    other.value = Ambiguous()
    other.value = Ambiguous()
    assert isinstance(other.value, Ambiguous)


def test_opacity_accepts_numpy_scalars():
    assert bim.Style(opacity=np.float32(0.5)).opacity == pytest.approx(0.5)
    assert bim.Style(opacity=np.int64(1)).opacity == 1


def test_third_party_style_declares_and_accepts_custom_settings():
    class Review(bim.Style):
        width = bim.Setting(int, "element", default=2, doc="Width in mm.")
        page = bim.Setting(str, "view")

    review = Review(width=3, page="A3")
    assert Review.width.name == "width"
    assert Review.width.scope == "element"
    assert Review.width.default == 2
    assert review.width == 3 and review.page == "A3"
    assert review.resolve() == {"page": "A3"}
    assert review.resolve("wall") == {"width": 3}
    assert Review().resolve("wall") == {}
    with pytest.raises(TypeError, match="expects int"):
        review.width = "wide"
    with pytest.raises(TypeError, match="bogus"):
        Review(bogus=1)


def test_shadowed_setting_keyword_accepts_none():
    class Width(bim.Style):
        width = bim.Setting(int, "element")

    class HiddenWidth(Width):
        width = property(lambda self: 7)

    hidden = HiddenWidth(width=None, opacity=0.5)
    assert hidden.width == 7 and hidden.opacity == 0.5


def test_custom_callable_setting_is_data_not_evaluation():
    calls = []

    def compute(view, element):
        calls.append((view, element))
        return True

    class Dynamic(bim.Style):
        computed = bim.Setting(object, "element", doc="Consumer evaluates.")

    dynamic = Dynamic(computed=compute)
    view = bim.View(source="wall", style=dynamic)
    assert view.resolve("wall") == {"computed": compute}
    report = view.explain("wall")
    assert report["presented"]["computed"] is compute
    repr(dynamic)
    repr(view)
    bim.update(view)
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


def test_composition_operator_keeps_priority_and_live_sources():
    base = bim.Style(color="red", opacity=0.4)
    top = bim.Style(color="blue")
    composed = base | top
    assert isinstance(composed, bim.Style) and composed is not base
    assert composed.name is None and composed.declared == {}
    assert composed.resolve("wall") == {"color": "blue", "opacity": 0.4}
    base.opacity = 0.7
    assert composed.resolve("wall")["opacity"] == 0.7
    top.color = "green"
    assert composed.resolve("wall")["color"] == "green"
    assert top.opacity is None


def test_composition_operator_accepts_restrictions_in_both_orders():
    base = bim.Style(color="red")
    top = bim.Style(color="blue")
    rule = top @ "wall"
    left = base | rule
    right = rule | base
    assert left.resolve("wall") == {"color": "blue"}
    assert left.resolve("door") == {"color": "red"}
    assert right.resolve("wall") == {"color": "red"}
    assert right.resolve("door") == {"color": "red"}
    assert (rule | bim.Style(opacity=0.5)).resolve("wall") == {
        "color": "blue",
        "opacity": 0.5,
    }


def test_composition_operator_rejects_non_contributions():
    style = bim.Style()
    for other in (None, {}, [], "wall", 1):
        with pytest.raises(TypeError):
            style | other
        with pytest.raises(TypeError):
            bim.presets.ghost @ "wall" | other


def test_composition_operator_augmented_assignment_does_not_mutate():
    base = bim.Style(color="red")
    current = base
    current |= bim.Style(opacity=0.5)
    assert base.opacity is None
    assert base.resolve("wall") == {"color": "red"}
    assert current.resolve("wall") == {"color": "red", "opacity": 0.5}


def test_none_is_an_empty_base_for_augmented_composition():
    style = bim.Style(color="red")
    rule = style @ "wall"
    assert None | style is style
    assert None | rule is rule
    view = bim.View()
    view.style |= bim.presets.ghost
    assert view.style is bim.presets.ghost
    local = bim.Style(background="white")
    view.style = None
    view.style |= local
    assert view.style is local
    view.style.background = "blue"
    assert local.background == "blue"


def test_composition_operator_precedence_binds_restrictions_first():
    base = bim.Style(color="red")
    top = bim.Style(color="blue")
    composed = base | top @ "wall"
    assert composed.resolve("wall") == {"color": "blue"}
    assert composed.resolve("door") == {"color": "red"}


def test_composition_operator_is_a_plain_style_for_subclasses():
    class Ink(bim.Style):
        width = Setting(int, "element")

    ink = Ink(width=2, color="red")
    composed = ink | bim.presets.ghost
    assert type(composed) is bim.Style
    assert composed.resolve("wall") == {
        "width": 2,
        "color": "red",
        "opacity": 0.3,
    }


def test_composition_operator_repr_flattens_without_nesting():
    base = bim.Style(name="Base", color="red")
    ghost = bim.presets.ghost
    rule = bim.presets.highlight @ {"w1", "w2"}
    study = base | ghost | rule
    assert repr(study) == (
        "Style(name='Base', color='red') | "
        "Style(opacity=0.3) | "
        "Style(color='#ffb000') @ 2 elements"
    )
    assert repr(base | ghost) == (
        "Style(name='Base', color='red') | Style(opacity=0.3)"
    )


def test_style_constructor_accepts_one_source_only():
    base = bim.Style(color="red")
    top = bim.Style(opacity=0.5)
    with pytest.raises(TypeError):
        bim.Style(base, top)
    with pytest.raises(TypeError):
        bim.Style((base, top))
    with pytest.raises(TypeError):
        bim.Style(None)
    local = bim.Style(base | top, color="blue")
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
    source = bim.Style(hidden, opacity=0.3)
    a, b = bim.Style(source), bim.Style(source)
    assert isinstance(a, bim.Style)
    assert a is not b and a is not source
    assert a.declared == {} and b.declared == {}
    assert a.opacity is a.visible is None
    assert a.resolve("wall") == {"opacity": 0.3, "visible": False}
    a.visible = True
    source.opacity = 0.6
    assert a.resolve("wall") == {"opacity": 0.6, "visible": True}
    assert b.resolve("wall") == {"opacity": 0.6, "visible": False}


def test_restriction_keeps_the_original_style_without_copying_it():
    from rebimboca._style import Restriction

    class Ink(bim.Style):
        width = Setting(int, "element")

        def __copy__(self):
            raise AssertionError("Styles must not be copied")

    ink = Ink(opacity=0.4)
    ink.width = 1
    rule = ink @ "wall"
    assert isinstance(rule, Restriction)
    assert not isinstance(rule, bim.Style)
    assert rule.style is ink
    assert not hasattr(rule, "declared")
    assert not hasattr(rule, "opacity")
    with pytest.raises(AttributeError):
        rule.style = bim.Style()
    with pytest.raises(AttributeError):
        rule.opacity = 0.3
    ink.opacity = 0.2
    ink.width = 4
    assert rule.resolve("wall") == {"opacity": 0.2, "width": 4}
    assert rule.resolve("door") == {}
    with pytest.raises(TypeError, match="width"):
        ink.width = "thin"


def test_only_explicit_restrictions_limit_local_declarations():
    red = bim.Style(color="red")
    walls = red @ "wall"
    general = bim.Style(walls, opacity=0.5, background="blue")
    local = bim.Style(red, opacity=0.5) @ "wall"
    assert not hasattr(general, "scope")
    assert general.color is None
    assert general.resolve() == {"background": "blue"}
    assert general.resolve("door") == {"opacity": 0.5}
    assert general.resolve("wall") == local.resolve("wall")
    assert local.resolve("door") == {}
    assert not callable(red)


def test_composed_reads_are_local_and_resolution_follows_sources():
    base = bim.Style(color="red", background="white", opacity=0.7)
    top = bim.Style(color="blue")
    study = base | top | (bim.presets.hidden @ "wall")
    assert study.color is study.background is None
    assert study.resolve("wall")["color"] == "blue"
    assert study.resolve()["background"] == "white"
    assert study.visible is None
    assert study.resolve("wall")["visible"] is False
    del top.color
    assert study.resolve("wall")["color"] == "red"
    study.opacity = 0.2
    del study.opacity
    assert study.opacity is None
    assert study.resolve("wall")["opacity"] == 0.7


def test_repeated_restrictions_share_one_style():
    base = bim.Style(bim.presets.ghost)
    walls = base @ {"wall", "door"}
    repeated = walls @ "wall" @ "wall"
    assert repeated.style is walls.style is base
    base.opacity = 0.7
    assert repeated.resolve("door") == {}
    study = bim.Style(repeated)
    assert study.opacity is None
    assert study.resolve("wall") == {"opacity": 0.7}
    del base.opacity
    assert repeated.resolve("wall") == {"opacity": 0.3}


def test_existing_selections_remain_linked_on_both_sides_of_intersection():
    walls = ["wall"]
    floor = []
    detail = bim.presets.ghost @ (lambda: walls) @ (lambda: floor)
    assert detail.selection() == frozenset()
    floor.append("wall")
    bim.update(detail)
    assert detail.resolve("wall") == {"opacity": 0.3}
    walls.clear()
    bim.update(detail)
    assert detail.resolve("wall") == {}


def test_skipping_a_restriction_does_not_hide_a_shared_source():
    red = bim.Style(color="red")
    study = red | (bim.Style(color="blue") @ "door") | (red @ "wall")
    assert study.resolve("door") == {"color": "blue"}
    assert study.resolve("roof") == study.resolve("wall") == {"color": "red"}


def test_specialization_accepts_only_named_declarations():
    paper = bim.Style(opacity=0.3)
    with pytest.raises(TypeError):
        bim.Style(paper, "wall")
    for name in ("element", "opacty", "resolve", "_scope"):
        with pytest.raises(TypeError, match=name):
            bim.Style(paper, **{name: 1})
    with pytest.raises(ValueError, match="opacity"):
        bim.Style(paper, opacity=2)
    assert paper.opacity == 0.3


def test_successive_restrictions_include_later_local_declarations():
    walls = {"wall_1", "wall_2"}
    floor = {"wall_1", "door_1"}
    visible = bim.Style(visible=True)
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
    a = bim.Style(hidden) @ {"wall", "door"}
    study = a @ {"wall", "slab"}
    a.style.visible = True
    assert study.resolve("wall") == {"visible": True}
    assert study.resolve("door") == {}
    assert study.resolve("slab") == {}


def test_disjoint_scopes_stay_empty_after_specialization():
    empty = bim.Style(visible, opacity=0) @ "wall" @ "door"
    assert empty.resolve("wall") == empty.resolve("door") == {}
    with pytest.raises(AttributeError):
        empty.background = "white"


def test_selection_is_captured_and_empty_selection_matches_nothing():
    source = ["wall"]
    selection = (key for key in source)
    a = bim.Style(hidden) @ selection
    source.append("door")
    a.style.visible = True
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
    assert detail.selection() == frozenset({"w1", "d2"})
    with pytest.raises(TypeError, match="not Styles"):
        hidden @ (doors, [bim.presets.ghost])


def test_styles_are_not_selection_targets():
    mixed = ["wall", bim.presets.hidden]
    generated = (item for item in mixed)
    for target in (
        bim.Style(),
        bim.presets.ghost,
        bim.presets.hidden,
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
    ghost = bim.Style(opacity=0.3)

    assert (ghost @ wall).resolve(wall) == {"opacity": 0.3}
    assert (ghost @ wall).resolve(wall) == (ghost @ [wall]).resolve(wall)
    assert (ghost @ wall).selection() == frozenset({wall})


@pytest.mark.parametrize(
    ("name", "setting", "original", "custom"),
    [
        ("hidden", "visible", False, True),
        ("visible", "visible", True, False),
        ("ghost", "opacity", 0.3, 0.1),
    ],
)
def test_presets_share_local_edits_and_deletions(
    name, setting, original, custom
):
    preset = getattr(bim.presets, name)
    assert isinstance(preset, bim.Style)
    assert not hasattr(bim, name)
    a, b = bim.Style(preset), bim.Style(preset)
    assert a is not b
    assert getattr(preset, setting) == original
    assert preset.resolve("wall") == {setting: original}
    try:
        setattr(a, setting, original)
        setattr(preset, setting, custom)
        assert a.resolve("wall") == {setting: original}
        assert b.resolve("wall") == {setting: custom}
        delattr(a, setting)
        assert a.resolve("wall") == {setting: custom}
        delattr(preset, setting)
        assert getattr(preset, setting) is None
        assert preset.resolve("wall") == {}
        assert a.resolve("wall") == b.resolve("wall") == {}
    finally:
        setattr(preset, setting, original)


def test_opacity_is_a_local_declaration_and_accepts_endpoints():
    a = bim.Style()
    assert a.opacity is None
    assert a.resolve("wall") == {}
    a.opacity = 0
    assert a.opacity == 0
    assert bim.Style(opacity=1.0).opacity == 1.0
    del a.opacity
    assert a.opacity is None


@pytest.mark.parametrize("value", [True, False, "0.5"])
def test_opacity_rejects_invalid_types(value):
    style = bim.Style(opacity=0.3)
    with pytest.raises(TypeError, match="opacity expects"):
        style.opacity = value
    with pytest.raises(TypeError, match="opacity expects"):
        bim.Style(opacity=value)
    assert style.opacity == 0.3


@pytest.mark.parametrize(
    "value", [-0.1, 1.1, float("nan"), float("inf"), float("-inf")]
)
def test_opacity_rejects_invalid_range(value):
    with pytest.raises(ValueError, match="between 0 and 1"):
        bim.Style(opacity=value)


def test_background_uses_native_color_validation_before_storage():
    from pygfx import Color

    style = bim.Style(background=Color("white"))
    assert style.background == Color("white")
    style.background = (1, 0, 0)
    assert style.background == (1, 0, 0)
    style.background = Color("blue")
    with pytest.raises(ValueError):
        style.background = "not-a-color"
    assert style.background == Color("blue")
    style.background = None
    assert style.resolve() == {}


def test_only_the_receiving_styles_own_scope_limits_declarations():
    base = bim.Style(background="white", opacity=0.3)
    review = bim.Style(base, visible=True)
    scoped = review @ "wall"
    base.background = "blue"
    assert review.resolve() == {"background": "blue"}
    review.background = "red"
    assert scoped.resolve() == {}
    assert scoped.resolve("wall") == {"visible": True, "opacity": 0.3}
    assert scoped.resolve("door") == {}
    for style in (scoped, scoped @ []):
        with pytest.raises(AttributeError):
            style.background = "black"
        assert style.resolve() == {}


def test_style_repr_shows_effective_values_and_scope():
    assert repr(bim.Style()) == "Style()"
    assert repr(bim.Style(background="ivory")) == "Style(background='ivory')"
    assert repr(bim.Style(opacity=0.3)) == "Style(opacity=0.3)"
    assert repr(bim.Style(bim.presets.ghost)) == "Style(Style(opacity=0.3))"
    assert (
        repr(bim.presets.ghost @ {"wall", "door"})
        == "Style(opacity=0.3) @ 2 elements"
    )
    assert repr(bim.presets.ghost @ "wall") == "Style(opacity=0.3) @ 1 element"


def test_source_and_scope_are_read_only_links():
    paper = bim.Style(background="ivory")
    faint = bim.Style(paper, opacity=0.1)
    walls = faint @ {"w1", "w2"}
    assert faint.sources == (paper,) and paper.sources == ()
    assert walls.selection() == frozenset({"w1", "w2"})
    with pytest.raises(AttributeError):
        faint.sources = (paper,)
    with pytest.raises(AttributeError):
        walls.selection = bim.Selection()


def test_reading_a_setting_returns_the_local_value():
    paper = bim.Style(background="ivory")
    faint = bim.Style(paper, opacity=0.1)
    assert faint.opacity == 0.1
    assert faint.background is None
    assert faint.resolve()["background"] == "ivory"
    assert faint.declared == {"opacity": 0.1}
    assert paper.declared == {"background": "ivory"}
    assert repr(faint) == "Style(Style(background='ivory'), opacity=0.1)"


def test_view_wide_settings_do_not_cross_a_restriction():
    paper = bim.Style(background="ivory")
    restricted = paper @ {"wall"}
    assert paper.background == "ivory"
    assert restricted.style is paper
    assert restricted.resolve() == {}


def test_inherited_custom_settings_follow_view_and_element_scope():
    class Ink(bim.Style):
        width = Setting(int, "element")
        paper_size = Setting(str, "view")

    class Pen(Ink):
        __slots__ = ("label",)

        def __init__(self, label):
            super().__init__()
            self.label = label

    base = Pen("cut")
    ink = base
    ink.width = 2
    ink.paper_size = "A3"
    detail = Ink(ink) @ {"wall", "door"} @ "wall"
    assert detail.style.sources == (ink,)
    assert ink.label == "cut"
    assert ink.resolve() == {"paper_size": "A3"}
    assert detail.resolve() == {}
    with pytest.raises(AttributeError):
        detail.paper_size = "A4"
    plan = bim.View(source=("wall", "door"), style=ink | detail)
    detail.style.width = 0
    assert plan.resolve("wall") == {"width": 0}
    assert plan.resolve("door") == {"width": 2}
    del detail.style.width
    ink.width = 4
    assert plan.resolve("wall") == {"width": 4}


def test_resolution_releases_dynamic_subclasses():
    class Temporary(bim.Style):
        width = Setting(int, "element")

    ref = weakref.ref(Temporary)
    Temporary(opacity=0.5).resolve("wall")
    del Temporary
    gc.collect()
    assert ref() is None
