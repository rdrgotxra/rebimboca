"""Verify the style experiment with plain Python element keys."""

import pytest

import rebimboca as bim
from rebimboca._style import DirectEffect
from rebimboca.styles import hidden, visible


def test_effect_stores_only_valid_local_declarations():
    style = bim.Style()
    assert isinstance(bim.Style.visible, DirectEffect)
    assert style.visible is None
    assert style.resolve("wall") == {}
    style.visible = False
    for invalid in (None, 0, 1, "yes"):
        with pytest.raises(TypeError, match="visible expects bool"):
            style.visible = invalid
        with pytest.raises(TypeError, match="visible expects bool"):
            bim.Style(visible=invalid)
        assert style.visible is False
    del style.visible
    del style.visible
    assert style.visible is None
    assert style.resolve("wall") == {}


def test_unknown_public_attributes_and_foreign_operands_are_rejected():
    style = bim.Style()
    with pytest.raises(AttributeError):
        style.opacty = 0.5
    with pytest.raises(TypeError):
        bim.Style(opacty=0.5)
    with pytest.raises(TypeError):
        style + object()
    with pytest.raises(TypeError):
        style | bim.Style()


def test_composition_uses_last_applicable_value_and_preserves_occurrences():
    hide = hidden()
    show = visible()
    combined = hide + show.on("wall") + hide
    assert combined.resolve("wall") == {"visible": False}
    assert (hide + show.on("wall")).resolve("wall") == {"visible": True}
    assert (show.on("wall") + hide).resolve("wall") == {"visible": False}
    assert (hide + bim.Style()).resolve("wall") == {"visible": False}


def test_assignment_does_not_change_composition_order():
    earlier = visible()
    later = hidden()
    combined = earlier + later
    earlier.visible = False
    earlier.visible = True
    assert combined.resolve("wall") == {"visible": False}
    del later.visible
    assert combined.resolve("wall") == {"visible": True}


def test_composition_keeps_intermediate_nodes_and_their_local_declarations():
    a = visible()
    b = bim.Style()
    middle = a + b
    left = hidden() + middle
    right = middle + hidden()
    assert middle.visible is None
    middle.visible = False
    assert left.resolve("wall") == {"visible": False}
    del middle.visible
    assert left.resolve("wall") == {"visible": True}
    assert right.resolve("wall") == {"visible": False}
    b.visible = False
    assert left.resolve("wall") == {"visible": False}


def test_augmented_addition_rebinds_without_changing_the_shared_style():
    shared = hidden()
    current = shared
    current += visible().on("wall")
    assert current.resolve("wall") == {"visible": True}
    assert shared.resolve("wall") == {"visible": False}


def test_matmul_binds_before_addition_and_calls_resolve_each_domain():
    paper = bim.Style(background="white")
    ghost = bim.Style(opacity=0.3)
    walls = {"wall"}
    review = paper + ghost @ walls
    detail = (paper + ghost) @ walls

    assert review() == review.resolve() == {"background": "white"}
    assert detail() == {}
    assert review("wall") == detail("wall") == {"opacity": 0.3}
    assert review("door") == review.resolve("door") == {}
    ghost.opacity = 0.5
    assert review("wall") == detail("wall") == {"opacity": 0.5}


def test_successive_restrictions_include_later_local_declarations():
    show = visible()
    walls = {"wall_1", "wall_2"}
    floor = {"wall_1", "door_1"}
    variants = (
        show @ walls @ floor,
        show.on(walls).on(floor),
        show.on(floor).on(walls),
        show.on(walls & floor),
    )
    for study in variants:
        assert study.resolve("wall_1") == {"visible": True}
        study.visible = False
        assert study.resolve("wall_1") == {"visible": False}
        assert study.resolve("wall_2") == {}
        assert study.resolve("door_1") == {}


def test_rescoping_keeps_intermediate_scoped_style_live():
    a = hidden().on({"wall", "door"})
    study = a.on({"wall", "slab"})
    a.visible = True
    assert study.resolve("wall") == {"visible": True}
    assert study.resolve("door") == {}
    assert study.resolve("slab") == {}


def test_composed_style_has_its_own_scope():
    review = visible().on("wall_1") + hidden().on("window_1")
    study = review.on({"wall_1", "door_1", "window_1"})
    study.visible = False
    assert study.resolve("door_1") == {"visible": False}
    assert study.resolve("wall_2") == {}
    del study.visible
    assert study.resolve("door_1") == {}
    assert study.resolve("wall_1") == {"visible": True}
    assert study.resolve("window_1") == {"visible": False}


def test_on_restricts_effects_and_isolation_requires_a_base_declaration():
    walls = {"wall_1", "wall_2"}
    doors = {"door_1", "door_2"}
    floor = {"wall_1", "door_1", "slab_1"}
    universe = walls | doors | floor | {"slab_2"}
    hide = hidden()
    show = visible()
    review = hide + show.on(walls) + show.on(doors)
    scoped = review.on(floor)
    study = hide + scoped

    def shown(style):
        return {
            key for key in universe if style.resolve(key).get("visible", True)
        }

    assert shown(study) == {"wall_1", "door_1"}
    assert shown(scoped) == universe - {"slab_1"}
    assert scoped.resolve("wall_2") == {}


def test_selection_is_captured_and_empty_selection_matches_nothing():
    hide = hidden()
    source = ["wall"]
    selection = (key for key in source)
    a = hide.on(selection)
    source.append("door")
    a.visible = True
    assert list(selection) == []
    assert a.resolve("wall") == {"visible": True}
    assert a.resolve("door") == {}
    assert hide.on(17).resolve(17) == {"visible": False}
    assert hide.on([("wall", 1)]).resolve(("wall", 1)) == {"visible": False}
    assert hide.on([]).resolve("wall") == {}
    assert hide.resolve("wall") == {"visible": False}
    with pytest.raises(TypeError):
        hide.on([["wall"]])


@pytest.mark.parametrize("factory", [hidden, visible])
def test_factory_calls_are_independent(factory):
    a, b = factory(), factory()
    assert a is not b
    del a.visible
    assert a.visible is None
    assert b.visible is (factory is visible)


def test_opacity_is_a_local_declaration_and_accepts_endpoints():
    a = bim.Style()
    assert a.opacity is None
    assert a.resolve("wall") == {}
    a.opacity = 0
    assert a.opacity == 0
    assert bim.Style(opacity=1.0).opacity == 1.0
    del a.opacity
    assert a.opacity is None


@pytest.mark.parametrize("value", [None, True, False, "0.5"])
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


def test_opacity_and_visibility_have_independent_precedence():
    base = bim.Style(visible=False, opacity=0.3)
    overlay = bim.Style(opacity=0.7)
    floor = overlay.on({"wall_1", "slab_1"})
    study = base + visible().on({"wall_1", "wall_2"}) + floor
    assert study.resolve("wall_1") == {"visible": True, "opacity": 0.7}
    assert study.resolve("wall_2") == {"visible": True, "opacity": 0.3}
    assert study.resolve("slab_1") == {"visible": False, "opacity": 0.7}
    del overlay.opacity
    assert study.resolve("wall_1") == {"visible": True, "opacity": 0.3}


def test_view_wide_and_element_effects_resolve_separately():
    base = bim.Style(background="white", opacity=0.3)
    overlay = bim.Style(background="red")
    study = base + overlay + hidden().on("wall")
    assert study.background is None
    assert study.resolve() == {"background": "red"}
    assert study.resolve("wall") == {"visible": False, "opacity": 0.3}
    assert study.resolve("door") == {"opacity": 0.3}
    study.background = "#202020"
    base.background = "blue"
    assert study.resolve() == {"background": "#202020"}
    del study.background
    del overlay.background
    assert study.resolve() == {"background": "blue"}
    del base.background
    assert study.resolve() == {}


def test_background_uses_native_color_validation_before_storage():
    from pygfx import Color

    style = bim.Style(background=Color("white"))
    assert style.background == Color("white")
    style.background = (1, 0, 0)
    assert style.background == (1, 0, 0)
    style.background = Color("blue")
    with pytest.raises(ValueError):
        style.background = "not-a-color"
    with pytest.raises(TypeError):
        style.background = None
    assert style.background == Color("blue")


def test_only_the_receiving_styles_own_scope_limits_declarations():
    base = bim.Style(background="white", opacity=0.3)
    review = base + visible()
    scoped = review.on("wall")
    base.background = "blue"
    assert review.resolve() == {"background": "blue"}
    review.background = "red"
    assert scoped.resolve() == {}
    assert scoped.resolve("wall") == {"visible": True, "opacity": 0.3}
    assert scoped.resolve("door") == {}
    for style in (scoped, scoped.on([])):
        with pytest.raises(ValueError, match="background"):
            style.background = "black"
        assert style.background is None


def test_sum_of_restricted_styles_has_unrestricted_local_effects():
    walls = {"wall_1", "wall_2"}
    doors = {"door"}
    ghost = bim.Style(opacity=0.3)
    review = ghost.on(walls) + hidden().on(doors)
    detail = review.on(walls | doors)
    review.background = "black"
    review.opacity = 0.5
    detail.opacity = 0.8
    ghost.opacity = 0.2
    assert review.resolve() == {"background": "black"}
    assert review.resolve("slab") == {"opacity": 0.5}
    assert detail.resolve("slab") == {}
    assert detail.resolve("door") == {"visible": False, "opacity": 0.8}
    del detail.opacity
    assert detail.resolve("wall_1") == {"opacity": 0.5}
    del review.opacity
    assert review.resolve("slab") == {}
    assert detail.resolve("wall_1") == {"opacity": 0.2}
