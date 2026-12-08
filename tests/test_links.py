"""Dependency registration, replacement, and lifetime."""

import gc
import subprocess
import sys
from textwrap import dedent
from weakref import ref

import pytest

import rebimboca as bim
from rebimboca._descriptors import DependencyLink


class LinkedScene(bim.Scene):
    alternate = DependencyLink(bim.Scene)


@pytest.mark.parametrize("factory", ["constructor", "derive"])
def test_child_registers_with_both_sources(factory):
    parent = bim.Scene(background="gray", opacity=0.5)
    style = bim.Style(background="black")
    if factory == "constructor":
        child = bim.Scene(parent=parent, style=style)
    else:
        child = parent.derive(style=style)

    assert child.style is style
    assert child.background == "black"
    assert child.opacity == 0.5
    assert set(parent._dependents) == {child}
    assert set(style._dependents) == {child}
    assert child._dependencies == {"parent": parent, "style": style}


@pytest.mark.parametrize(
    ("link", "source_type"), [("style", bim.Style), ("parent", bim.Scene)]
)
def test_link_reassignment_validation_and_deletion(link, source_type):
    old = source_type(background="gray")
    new = source_type(background="black")
    child = bim.Scene()
    sibling = bim.Scene()
    setattr(child, link, old)
    setattr(sibling, link, old)

    changes = []
    child._on_change = changes.append
    setattr(child, link, old)
    assert set(old._dependents) == {child, sibling}
    assert not changes

    with pytest.raises(TypeError, match=source_type.__name__):
        setattr(child, link, object())
    assert getattr(child, link) is old
    assert set(old._dependents) == {child, sibling}
    assert child.background == "gray"

    setattr(child, link, new)
    assert getattr(child, link) is new
    assert set(old._dependents) == {sibling}
    assert set(new._dependents) == {child}
    assert child.background == "black"
    assert sibling.background == "gray"

    delattr(child, link)
    delattr(child, link)
    assert getattr(child, link) is None
    assert not new._dependents
    assert set(old._dependents) == {sibling}
    assert child.background == "white"
    assert child._dependencies == {}
    assert changes == [link, link]


def test_null_links_are_not_stored():
    scene = bim.Scene()
    changes = []
    scene._on_change = changes.append
    assert scene._dependencies == {}

    scene.style = None
    scene.parent = None
    assert scene._dependencies == {}
    assert changes == []


def test_cycle_across_differently_named_links_preserves_graph():
    source = LinkedScene()
    middle = LinkedScene()
    target = LinkedScene()
    previous = bim.Scene()
    source.parent = middle
    middle.alternate = target
    target.parent = previous
    changes = []
    target._on_change = changes.append

    with pytest.raises(ValueError, match="parent would create a cycle"):
        target.parent = source

    assert target._dependencies == {"parent": previous}
    assert set(previous._dependents) == {target}
    assert not source._dependents
    assert changes == []


def test_multiple_links_keep_dependent_until_last_link_is_removed():
    child = LinkedScene()
    old = bim.Scene()
    new = bim.Scene()
    child.parent = old
    child.alternate = old
    assert set(old._dependents) == {child}

    child.parent = new
    assert set(old._dependents) == {child}
    assert set(new._dependents) == {child}

    child.alternate = None
    assert not old._dependents
    assert child._dependencies == {"parent": new}
    assert set(new._dependents) == {child}


def test_dependency_links_do_not_keep_children_alive():
    parent = bim.Scene()
    style = bim.Style()
    sibling = parent.derive(style=style)
    child = parent.derive(style=style)
    child_ref = ref(child)
    assert (
        set(parent._dependents) == set(style._dependents) == {sibling, child}
    )

    del child
    gc.collect()

    assert child_ref() is None
    assert set(parent._dependents) == set(style._dependents) == {sibling}


@pytest.mark.parametrize("target", ["child", "grandchild"])
def test_parent_cycle_is_rejected_without_changing_links(target):
    # A subprocess bounds the test even if resolving the scene hangs.
    script = dedent("""\
        import sys
        import rebimboca as bim

        root = bim.Scene(background="gray")
        child = root.derive()
        grandchild = child.derive()
        target = {"child": child, "grandchild": grandchild}[sys.argv[1]]
        try:
            child.parent = target
        except ValueError as error:
            assert "cycle" in str(error)
        else:
            # Probe the observable consequence before reporting the failure.
            assert child.background == "gray"
            raise AssertionError("cycle was accepted")

        assert child.parent is root
        assert set(root._dependents) == {child}
        assert set(child._dependents) == {grandchild}
        assert not grandchild._dependents
        assert grandchild.background == "gray"
    """)
    try:
        result = subprocess.run(
            [sys.executable, "-c", script, target],
            capture_output=True,
            check=False,
            text=True,
            timeout=3,
        )
    except subprocess.TimeoutExpired:
        pytest.fail(f"Reading a scene hung after assigning {target} as parent")
    assert result.returncode == 0, result.stderr
