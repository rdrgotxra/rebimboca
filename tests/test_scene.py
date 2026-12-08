"""Derivation, Style, precedence and models."""

import pytest

import rebimboca as bim

# --- Vertical inheritance ------------------------------------------------


def test_derived_inherits_parent():
    parent = bim.Scene(background="blue")
    assert parent.derive().background == "blue"


def test_parent_change_propagates_to_existing_child():
    parent = bim.Scene(background="blue")
    child = parent.derive()
    parent.background = "red"
    assert child.background == "red"


def test_child_local_wins_over_parent():
    parent = bim.Scene(background="blue")
    child = parent.derive(background="red")
    assert child.background == "red"
    assert parent.background == "blue"


def test_delete_on_child_falls_back_to_inheritance():
    parent = bim.Scene(background="blue")
    child = parent.derive(background="red")
    del child.background
    assert child.background == "blue"


def test_derive_creates_another_scene_with_parent():
    parent = bim.Scene()
    child = parent.derive()
    assert child is not parent
    assert child.parent is parent


def test_reassigning_parent_changes_inheritance_but_keeps_local_settings(
    ifc_file, other_ifc_file
):
    existing = bim.Scene(ifc_file, opacity=0.25)
    proposal = bim.Scene(other_ifc_file, opacity=0.75)
    style = bim.Style(edge=False)
    detail = existing.derive(style=style, background="gray")
    assert detail.models == (ifc_file,)
    assert detail.opacity == 0.25

    detail.parent = proposal
    assert detail.parent is proposal
    assert detail.models == (other_ifc_file,)
    assert detail.opacity == 0.75
    assert detail.background == "gray"
    assert detail.style is style

    detail.parent = None
    assert detail.parent is None
    assert detail.models == ()
    assert detail.opacity == 1.0
    assert detail.background == "gray"
    assert detail.edge is False


# --- Transversal inheritance (Style) -------------------------------------


def test_style_applies_to_scene():
    style = bim.Style(background="gray")
    assert bim.Scene(style=style).background == "gray"


def test_scene_local_wins_over_own_style():
    scene = bim.Scene(style=bim.Style(background="gray"))
    scene.background = "blue"
    assert scene.background == "blue"


def test_child_style_wins_over_parent_local_declaration():
    """Deliberate rule: precedence follows proximity, not the nature
    of the source. A child's style beats a parent's local declaration."""
    maquette = bim.Style(background="white")
    technical = bim.Style(background="gray")

    parent = bim.Scene(style=maquette)
    parent.background = "blue"
    child = parent.derive(style=technical)

    assert parent.background == "blue"
    assert child.background == "gray"


def test_ancestor_style_still_applies_without_own_style():
    parent = bim.Scene(style=bim.Style(background="gray"))
    child = parent.derive(style=None)
    assert child.style is None
    assert child.background == "gray"


def test_shared_style_reflects_changes():
    style = bim.Style(background="white")
    a = bim.Scene(style=style)
    b = bim.Scene(style=style)
    style.background = "black"
    assert a.background == "black"
    assert b.background == "black"


def test_style_accepts_only_style_or_none():
    with pytest.raises(TypeError, match="Style"):
        bim.Scene(style="maquette")


def test_style_has_no_models():
    with pytest.raises(TypeError, match="Unknown .*models"):
        bim.Style(models=())


# --- Models --------------------------------------------------------------


def test_models_positional(ifc_file, other_ifc_file):
    assert bim.Scene(ifc_file, other_ifc_file).models == (
        ifc_file,
        other_ifc_file,
    )


def test_models_inherited_by_derived(ifc_file, other_ifc_file):
    parent = bim.Scene(ifc_file, other_ifc_file)
    assert parent.derive().models == (ifc_file, other_ifc_file)


def test_models_replaced_in_derivation(ifc_file, other_ifc_file):
    parent = bim.Scene(ifc_file, other_ifc_file)
    assert parent.derive(other_ifc_file).models == (other_ifc_file,)


def test_derive_without_models_does_not_declare_empty_tuple(ifc_file):
    # Zero positional models is the same as no argument at all: inherit.
    # To declare "no models" you must assign: scene.models = ().
    parent = bim.Scene(ifc_file)
    child = parent.derive()
    assert "models" not in child._declared
    assert child.models == (ifc_file,)
    assert parent.derive(*()).models == (ifc_file,)


def test_empty_tuple_means_no_models(ifc_file):
    child = bim.Scene(ifc_file).derive()
    child.models = ()
    assert child.models == ()


def test_delete_models_falls_back_to_inheritance(ifc_file):
    child = bim.Scene(ifc_file).derive()
    child.models = ()
    del child.models
    assert child.models == (ifc_file,)


def test_scene_without_models_is_valid():
    assert bim.Scene().models == ()


# --- Models storage contract ---------------------------------------------


def test_models_as_single_file_raises(ifc_file):
    # The classic mistake: forgetting the comma in (ifc_file,).
    with pytest.raises(TypeError, match="tuple"):
        bim.Scene().models = ifc_file


def test_models_as_list_raises(ifc_file):
    with pytest.raises(TypeError, match="tuple"):
        bim.Scene().models = [ifc_file]


def test_models_requires_ifc_file():
    with pytest.raises(TypeError, match="ifcopenshell.file"):
        bim.Scene().models = (object(),)


def test_valid_models_pass_through_creation_derivation_and_assignment(
    ifc_file,
):
    parent = bim.Scene(ifc_file)
    child = parent.derive(ifc_file)
    child.models = (ifc_file,)
    assert child.models == (ifc_file,)
