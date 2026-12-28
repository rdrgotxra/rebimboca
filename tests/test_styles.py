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
    assert isinstance(bim.Display.color, Setting)
    assert bim.Display.color.scope == "element"
    assert bim.Environment.background.scope == "view"
    with pytest.raises(TypeError):
        Setting(int)
    with pytest.raises(ValueError, match="Expected 'element' or 'view'"):
        Setting(int, "_element")


def test_omitted_setting_leaves_subclass_property_untouched():
    class Ink(bim.Display):
        @property
        def color(self):
            return "black"

    ink = Ink(opacity=0.5)
    assert ink.color == "black"
    assert ink.resolve("wall") == {"opacity": 0.5}


def test_setting_domains_follow_subclass_overrides_and_live_values():
    class Ink(bim.Display):
        width = Setting(int, "element")
        color = Setting(str, "view")

    class Pen(Ink):
        width = None

    ink = Ink(color="red")
    ink.width = 1
    assert ink.resolve("wall") == {"width": 1}
    assert ink.resolve() == {"color": "red", "width": 1}
    assert bim.Display(ink).color is None
    assert bim.Style(ink).resolve()["color"] == "red"
    assert Pen().resolve("wall") == {}
    assert ink.declared == {"color": "red", "width": 1}
    ink.width = 2
    assert ink.resolve("wall") == {"width": 2}
    assert bim.Display(color="red").resolve("wall") == {"color": "red"}


@pytest.mark.parametrize(
    "name",
    ["visible", "selectable", "opacity", "color", "background"],
)
def test_none_restores_inheritance_on_construction_and_assignment(name):
    base = bim.Display(
        visible=False,
        selectable=False,
        opacity=0,
        color="red",
    )
    if name == "background":
        base = bim.Environment(background="white")
    target = None if name == "background" else "wall"
    style = type(base)(base, **{name: None})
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
    style = bim.Display()
    assert isinstance(bim.Display.visible, Setting)
    assert style.visible is None
    assert style.resolve("wall") == {}
    style.visible = False
    for invalid in (0, 1, "yes"):
        with pytest.raises(TypeError, match="visible expects bool"):
            style.visible = invalid
        with pytest.raises(TypeError, match="visible expects bool"):
            bim.Display(visible=invalid)
        assert style.visible is False
    del style.visible
    del style.visible
    assert style.visible is None
    assert style.resolve("wall") == {}


def test_selectable_is_an_element_setting_with_boolean_values():
    style = bim.Display(selectable=False)
    assert isinstance(bim.Display.selectable, Setting)
    assert bim.Display.selectable.scope == "element"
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
    base = bim.Display(selectable=False)
    doors = bim.Display(selectable=True) @ "door"
    study = bim.Style(base, doors)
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
    assert bim.Display.visible.name == "visible"
    assert bim.Display.visible.default is True
    assert bim.Display.selectable.default is True
    assert bim.Environment.background.default == "white"
    assert bim.Display.opacity.default is None
    assert "drawn" in bim.Display.visible.doc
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

        class BadName(bim.Display):
            name = bim.Setting(str, "view")

    with pytest.raises(TypeError, match="conflicts"):

        class BadMethod(bim.Display):
            resolve = bim.Setting(object, "element")

    with pytest.raises(TypeError, match="private"):

        class BadPrivate(bim.Display):
            _hidden = bim.Setting(bool, "view")

    with pytest.raises(TypeError, match="reserves 'material'"):

        class BadFinish(bim.Display):
            material = bim.Setting(object, "element")


def test_reassigning_same_callable_does_not_notify_twice(monkeypatch):
    calls = []
    monkeypatch.setattr(
        _runtime, "refresh", lambda affected, **kwargs: calls.append(affected)
    )

    class Dynamic(bim.Display):
        computed = bim.Setting(object, "element")

    style = Dynamic()
    view = bim.View(source="wall", layers=style)

    def compute(view, element):
        return True

    style.computed = compute
    style.computed = compute
    assert len(calls) == 1
    assert view.layers is style


def test_setting_handles_array_values_and_ambiguous_equality():
    class Values(bim.Display):
        value = bim.Setting(np.ndarray, "element")

    style = Values()
    first = np.array([1, 2])
    style.value = first
    style.value = np.array([1, 3])
    assert np.array_equal(style.value, [1, 3])

    class Ambiguous:
        def __eq__(self, other):
            raise ValueError("ambiguous")

    class Other(bim.Display):
        value = bim.Setting(object, "element")

    other = Other()
    other.value = Ambiguous()
    other.value = Ambiguous()
    assert isinstance(other.value, Ambiguous)


def test_opacity_accepts_numpy_scalars():
    assert bim.Display(opacity=np.float32(0.5)).opacity == pytest.approx(0.5)
    assert bim.Display(opacity=np.int64(1)).opacity == 1


def test_third_party_style_declares_and_accepts_custom_settings():
    class Review(bim.Display):
        width = bim.Setting(int, "element", default=2, doc="Width in mm.")
        page = bim.Setting(str, "view")

    review = Review(width=3, page="A3")
    assert Review.width.name == "width"
    assert Review.width.scope == "element"
    assert Review.width.default == 2
    assert review.width == 3 and review.page == "A3"
    assert review.resolve() == {"page": "A3", "width": 3}
    assert review.resolve("wall") == {"width": 3}
    assert Review().resolve("wall") == {}
    with pytest.raises(TypeError, match="expects int"):
        review.width = "wide"
    with pytest.raises(TypeError, match="bogus"):
        Review(bogus=1)


def test_shadowed_setting_keyword_accepts_none():
    class Width(bim.Display):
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

    class Dynamic(bim.Display):
        computed = bim.Setting(object, "element", doc="Consumer evaluates.")

    dynamic = Dynamic(computed=compute)
    view = bim.View(source="wall", layers=dynamic)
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


def test_composition_keeps_priority_and_live_sources():
    base = bim.Display(color="red", opacity=0.4)
    top = bim.Display(color="blue")
    composed = bim.Style(base, top)
    assert isinstance(composed, bim.Style) and composed is not base
    assert composed.name is None and not hasattr(composed, "declared")
    assert composed.resolve("wall") == {"color": "blue", "opacity": 0.4}
    base.opacity = 0.7
    assert composed.resolve("wall")["opacity"] == 0.7
    top.color = "green"
    assert composed.resolve("wall")["color"] == "green"
    assert top.opacity is None


def test_composition_accepts_restrictions_in_both_orders():
    base = bim.Display(color="red")
    top = bim.Display(color="blue")
    rule = top @ "wall"
    left = bim.Style(base, rule)
    right = bim.Style(rule, base)
    assert left.resolve("wall") == {"color": "blue"}
    assert left.resolve("door") == {"color": "red"}
    assert right.resolve("wall") == {"color": "red"}
    assert right.resolve("door") == {"color": "red"}
    assert (bim.Style(rule, bim.Display(opacity=0.5))).resolve("wall") == {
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
    base = bim.Display(color="red")
    top = bim.Display(color="blue")
    composed = bim.Style(base, top @ "wall")
    assert composed.resolve("wall") == {"color": "blue"}
    assert composed.resolve("door") == {"color": "red"}


def test_composition_is_a_plain_style_for_subclasses():
    class Ink(bim.Display):
        width = Setting(int, "element")

    ink = Ink(width=2, color="red")
    composed = bim.Style(ink, bim.Display(opacity=0.3))
    assert type(composed) is bim.Style
    assert composed.resolve("wall") == {
        "width": 2,
        "color": "red",
        "opacity": 0.3,
    }


def test_composition_repr_preserves_explicit_groups():
    base = bim.Display(name="Base", color="red")
    rule = bim.presets.highlight @ {"w1", "w2"}
    study = bim.Style(bim.Style(base, bim.Display(opacity=0.3)), rule)
    assert repr(study) == (
        "Style(Style(Display(name='Base', color='red'), "
        "Display(opacity=0.3)), Display(color='#ffb000') @ 2 elements)"
    )


def test_style_constructor_accepts_positional_contributions():
    base = bim.Display(color="red")
    top = bim.Display(opacity=0.5)
    assert bim.Style(base, top, base).layers == (base, top, base)
    with pytest.raises(TypeError):
        bim.Style((base, top))
    with pytest.raises(TypeError):
        bim.Style(None)
    with pytest.raises(TypeError, match="color"):
        bim.Style(base, top, color="blue")
    local = bim.Style(base, top, bim.Display(color="blue"))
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
    source = bim.Display(hidden, opacity=0.3)
    a, b = bim.Display(source), bim.Display(source)
    assert isinstance(a, bim.Display)
    assert a is not b and a is not source
    assert a.declared == {} and b.declared == {}
    assert a.opacity is a.visible is None
    assert a.resolve("wall") == {"opacity": 0.3, "visible": False}
    a.visible = True
    source.opacity = 0.6
    assert a.resolve("wall") == {"opacity": 0.6, "visible": True}
    assert b.resolve("wall") == {"opacity": 0.6, "visible": False}


def test_restriction_keeps_the_original_style_without_copying_it():
    from rebimboca._definition import Restriction

    class Ink(bim.Display):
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
    red = bim.Display(color="red")
    walls = red @ "wall"
    general = bim.Style(
        walls, bim.Display(opacity=0.5), bim.Environment(background="blue")
    )
    local = bim.Display(red, opacity=0.5) @ "wall"
    assert not hasattr(general, "scope")
    assert not hasattr(general, "color")
    assert general.resolve() == {"background": "blue", "opacity": 0.5}
    assert general.resolve("door") == {"opacity": 0.5}
    assert general.resolve("wall") == local.resolve("wall")
    assert local.resolve("door") == {}
    assert not callable(red)


def test_composed_reads_are_local_and_resolution_follows_sources():
    base = bim.Style(
        bim.Display(color="red", opacity=0.7),
        bim.Environment(background="white"),
    )
    top = bim.Display(color="blue")
    study = bim.Style(base, top, bim.presets.hidden @ "wall")
    assert not hasattr(study, "color") and not hasattr(study, "background")
    assert study.resolve("wall")["color"] == "blue"
    assert study.resolve()["background"] == "white"
    assert not hasattr(study, "visible")
    assert study.resolve("wall")["visible"] is False
    del top.color
    assert study.resolve("wall")["color"] == "red"
    top.opacity = 0.2
    assert study.resolve("wall")["opacity"] == 0.2
    del top.opacity
    assert top.opacity is None
    assert study.resolve("wall")["opacity"] == 0.7


def test_repeated_restrictions_share_one_style():
    override = bim.Display()
    base = bim.Style(bim.Display(opacity=0.3), override)
    walls = base @ {"wall", "door"}
    repeated = walls @ "wall" @ "wall"
    assert repeated.style is walls.style is base
    override.opacity = 0.7
    assert repeated.resolve("door") == {}
    study = bim.Style(repeated)
    assert not hasattr(study, "opacity")
    assert study.resolve("wall") == {"opacity": 0.7}
    del override.opacity
    assert repeated.resolve("wall") == {"opacity": 0.3}


def test_existing_selections_remain_linked_on_both_sides_of_intersection():
    walls = ["wall"]
    floor = []
    detail = bim.presets.ghost @ (lambda: walls) @ (lambda: floor)
    assert detail.selection() == frozenset()
    floor.append("wall")
    bim.update(detail)
    assert detail.resolve("wall") == bim.presets.ghost.resolve("wall")
    walls.clear()
    bim.update(detail)
    assert detail.resolve("wall") == {}


def test_skipping_a_restriction_does_not_hide_a_shared_source():
    red = bim.Display(color="red")
    study = bim.Style(red, bim.Display(color="blue") @ "door", red @ "wall")
    assert study.resolve("door") == {"color": "blue"}
    assert study.resolve("roof") == study.resolve("wall") == {"color": "red"}


def test_specialization_accepts_only_named_declarations():
    paper = bim.Display(opacity=0.3)
    with pytest.raises(TypeError):
        bim.Style(paper, "wall")
    for name in ("element", "opacty", "resolve", "_scope"):
        with pytest.raises(TypeError, match=name):
            bim.Style(paper, **{name: 1})
    with pytest.raises(ValueError, match="opacity"):
        bim.Display(paper, opacity=2)
    assert paper.opacity == 0.3


def test_successive_restrictions_include_later_local_declarations():
    walls = {"wall_1", "wall_2"}
    floor = {"wall_1", "door_1"}
    visible = bim.Display(visible=True)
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
    a = bim.Display(hidden) @ {"wall", "door"}
    study = a @ {"wall", "slab"}
    a.style.visible = True
    assert study.resolve("wall") == {"visible": True}
    assert study.resolve("door") == {}
    assert study.resolve("slab") == {}


def test_disjoint_scopes_stay_empty_after_specialization():
    empty = bim.Display(visible, opacity=0) @ "wall" @ "door"
    assert empty.resolve("wall") == empty.resolve("door") == {}
    with pytest.raises(AttributeError):
        empty.background = "white"


def test_selection_is_captured_and_empty_selection_matches_nothing():
    source = ["wall"]
    selection = (key for key in source)
    a = bim.Display(hidden) @ selection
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
    with pytest.raises(TypeError, match="not representation layers"):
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
        with pytest.raises(TypeError, match="not representation layers"):
            bim.presets.ghost @ target


def test_ifc_entity_is_a_single_selection_element():
    import ifcopenshell as ifc

    model = ifc.file(schema="IFC4")
    wall = model.create_entity("IfcWall", Name="Z")
    ghost = bim.Display(opacity=0.3)

    assert (ghost @ wall).resolve(wall) == {"opacity": 0.3}
    assert (ghost @ wall).resolve(wall) == (ghost @ [wall]).resolve(wall)
    assert (ghost @ wall).selection() == frozenset({wall})


@pytest.mark.parametrize(
    ("name", "setting", "original", "custom"),
    [
        ("hidden", "visible", False, True),
        ("visible", "visible", True, False),
        ("ghost", "opacity", 0.25, 0.1),
    ],
)
def test_presets_share_local_edits_and_deletions(
    name, setting, original, custom
):
    preset = getattr(bim.presets, name)
    display = preset.layers[-1] if isinstance(preset, bim.Style) else preset
    assert isinstance(display, bim.Display)
    assert not hasattr(bim, name)
    override = bim.Display()
    a, b = bim.Style(preset, override), bim.Style(preset)
    assert a is not b
    assert getattr(display, setting) == original
    remaining = preset.resolve("wall")
    assert remaining.pop(setting) == original
    assert preset.resolve("wall") == {**remaining, setting: original}
    try:
        setattr(override, setting, original)
        setattr(display, setting, custom)
        assert a.resolve("wall") == {**remaining, setting: original}
        assert b.resolve("wall") == {**remaining, setting: custom}
        delattr(override, setting)
        assert a.resolve("wall") == {**remaining, setting: custom}
        delattr(display, setting)
        assert getattr(display, setting) is None
        assert preset.resolve("wall") == remaining
        assert a.resolve("wall") == b.resolve("wall") == remaining
    finally:
        setattr(display, setting, original)


def test_opacity_is_a_local_declaration_and_accepts_endpoints():
    a = bim.Display()
    assert a.opacity is None
    assert a.resolve("wall") == {}
    a.opacity = 0
    assert a.opacity == 0
    assert bim.Display(opacity=1.0).opacity == 1.0
    del a.opacity
    assert a.opacity is None


@pytest.mark.parametrize("value", [True, False, "0.5"])
def test_opacity_rejects_invalid_types(value):
    style = bim.Display(opacity=0.3)
    with pytest.raises(TypeError, match="opacity expects"):
        style.opacity = value
    with pytest.raises(TypeError, match="opacity expects"):
        bim.Display(opacity=value)
    assert style.opacity == 0.3


@pytest.mark.parametrize(
    "value", [-0.1, 1.1, float("nan"), float("inf"), float("-inf")]
)
def test_opacity_rejects_invalid_range(value):
    with pytest.raises(ValueError, match="between 0 and 1"):
        bim.Display(opacity=value)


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


def test_only_the_receiving_styles_own_scope_limits_declarations():
    base = bim.Environment(background="white")
    review = bim.Style(base, bim.Display(opacity=0.3, visible=True))
    scoped = review @ "wall"
    base.background = "blue"
    assert review.resolve() == {
        "background": "blue",
        "visible": True,
        "opacity": 0.3,
    }
    base.background = "red"
    assert scoped.resolve() == {}
    assert scoped.resolve("wall") == {"visible": True, "opacity": 0.3}
    assert scoped.resolve("door") == {}
    for style in (scoped, scoped @ []):
        with pytest.raises(AttributeError):
            style.background = "black"
        assert style.resolve() == {}


def test_style_repr_shows_effective_values_and_scope():
    assert repr(bim.Style()) == "Style()"
    assert (
        repr(bim.Environment(background="ivory"))
        == "Environment(background='ivory')"
    )
    assert repr(bim.Display(opacity=0.3)) == "Display(opacity=0.3)"
    faint = bim.Display(opacity=0.3)
    assert repr(bim.Style(faint)) == "Style(Display(opacity=0.3))"
    assert (
        repr(faint @ {"wall", "door"}) == "Display(opacity=0.3) @ 2 elements"
    )
    assert repr(faint @ "wall") == "Display(opacity=0.3) @ 1 element"


def test_source_and_scope_are_read_only_links():
    paper = bim.Environment(background="ivory")
    faint = bim.Style(paper)
    walls = faint @ {"w1", "w2"}
    assert faint.layers == (paper,) and paper.bases == ()
    assert walls.selection() == frozenset({"w1", "w2"})
    with pytest.raises(AttributeError):
        faint.layers = (paper,)
    with pytest.raises(AttributeError):
        walls.selection = bim.Selection()


def test_reading_a_setting_returns_the_local_value():
    paper = bim.Display(color="ivory")
    faint = bim.Display(paper, opacity=0.1)
    assert faint.opacity == 0.1
    assert faint.color is None
    assert faint.resolve()["color"] == "ivory"
    assert faint.declared == {"opacity": 0.1}
    assert paper.declared == {"color": "ivory"}
    assert repr(faint) == "Display(Display(color='ivory'), opacity=0.1)"


def test_view_wide_settings_do_not_cross_a_restriction():
    paper = bim.Environment(background="ivory")
    with pytest.raises(TypeError, match="entire view"):
        paper @ {"wall"}
    restricted = bim.Style(paper) @ {"wall"}
    assert paper.background == "ivory"
    assert restricted.source.layers == (paper,)
    assert restricted.resolve() == {}


def test_inherited_custom_settings_follow_view_and_element_scope():
    class Ink(bim.Display):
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
    assert detail.style.bases == (ink,)
    assert ink.label == "cut"
    assert ink.resolve() == {"paper_size": "A3", "width": 2}
    assert detail.resolve() == {}
    with pytest.raises(AttributeError):
        detail.paper_size = "A4"
    plan = bim.View(source=("wall", "door"), layers=(ink, detail))
    detail.style.width = 0
    assert plan.resolve("wall") == {"width": 0}
    assert plan.resolve("door") == {"width": 2}
    del detail.style.width
    ink.width = 4
    assert plan.resolve("wall") == {"width": 4}


def test_resolution_releases_dynamic_subclasses():
    class Temporary(bim.Display):
        width = Setting(int, "element")

    ref = weakref.ref(Temporary)
    Temporary(opacity=0.5).resolve("wall")
    del Temporary
    gc.collect()
    assert ref() is None


def test_constructor_validates_without_scanning_views(monkeypatch):
    calls = []
    monkeypatch.setattr(_runtime, "notify", lambda *args: calls.append(args))
    paper = bim.Display(visible=True)
    bim.Style(bim.Material(opacity=0.4), paper)
    with pytest.raises(ValueError):
        bim.Material(opacity=2)
    assert not calls
    del paper.visible
    paper.visible = None
    assert calls == [(paper, bim.Display.visible)]
