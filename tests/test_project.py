"""Exercise Project ownership, inventories and scoped updates."""

import gc
import weakref
from unittest.mock import Mock

import ifcopenshell
import pytest

import rebimboca as bim

from .test_ifc import _wall


def test_project_models_and_source_inheritance():
    model_a, wall_a = _wall(0)
    model_b, wall_b = _wall(4)
    project = bim.Project(
        models=model_a, name="Obra", description="Estudo principal"
    )
    assert project.name == "Obra"
    assert project.description == "Estudo principal"
    assert project.models == (model_a,)

    view = bim.View(project=project, name="Herdeira")
    assert view.project is project
    assert view.source == {wall_a}
    assert project.views["Herdeira"] is view

    empty = bim.View(project=project, name="Vazia", source=())
    assert empty.source == frozenset()
    detail = bim.View(project=project, name="Detalhe", source=[wall_a])
    assert detail.source == {wall_a}

    with pytest.raises(ValueError, match="outside"):
        bim.View(project=project, source=model_b)
    project.add_model(model_b)
    assert view.source == {wall_a, wall_b}
    assert detail.source == {wall_a}
    detail.source = None
    assert detail.source == {wall_a, wall_b}

    with pytest.raises(TypeError):
        bim.Project(models=[object()])
    with pytest.raises(TypeError):
        project.add_model("not a model")
    with pytest.raises(TypeError):
        project.register(object())


def test_project_selection_and_style_registration():
    project = bim.Project()
    view = bim.View(project=project, source=["w"])
    other_cursor = bim.Selection()
    independent = bim.View(
        project=project, source=["w"], selection=other_cursor
    )
    assert view.selection is project.selection
    assert independent.selection is other_cursor
    project.selection.set("w")
    assert project.selection() == {"w"}
    assert other_cursor() == frozenset()

    ink = bim.Style(name="Ink", color="red")
    assert project.register(ink) is ink
    assert project.styles["Ink"] is ink
    paper = bim.Style(color="blue")
    assert project.register(paper) is paper
    assert paper in project.styles
    assert bim.presets.ghost not in project.styles
    external = bim.Style(color="green")
    view.overlay = external @ ["w"]
    assert project.users(external) == {view}
    assert project.users(ink) == set()


def test_project_users_do_not_run_queries():
    project = bim.Project()
    query = Mock(return_value=["w"])
    view = bim.View(project=project, source=query)
    query.assert_called_once_with()
    query.reset_mock()
    assert project.users(query) == {view}
    query.assert_not_called()


def test_project_update_scopes_queries_once_per_cycle():
    project = bim.Project()
    query = Mock(return_value=["w"])
    a = bim.View(project=project, source=query)
    b = bim.View(project=project, source=query)
    query.reset_mock()
    project.update()
    query.assert_called_once_with()
    assert a.source == b.source == {"w"}
    assert bim.update(a) is None


def test_project_update_explicit_view_stays_scoped():
    project = bim.Project()
    first = Mock(return_value=["a"])
    second = Mock(return_value=["b"])
    a = bim.View(project=project, source=first)
    b = bim.View(project=project, source=second)
    first.reset_mock()
    second.reset_mock()
    project.update(a)
    first.assert_called_once_with()
    second.assert_not_called()
    assert b.source == {"b"}


def test_project_update_validates_registered_models_and_views():
    model_a, wall_a = _wall(0)
    model_b, _ = _wall(4)
    project = bim.Project(models=[model_a])
    view_a = bim.View(project=project, name="A")
    view_b = bim.View(source=model_b)
    with pytest.raises(ValueError, match="View is not registered"):
        project.update(view_b)
    with pytest.raises(ValueError, match="Model is not registered"):
        project.update(model_b)
    with pytest.raises(TypeError, match="Create project views"):
        project.register(view_b)

    with pytest.raises(ValueError, match="outside"):
        view_a.source = model_b
    assert view_a.source == {wall_a}


def test_live_query_cannot_migrate_to_unregistered_model():
    model_a, wall_a = _wall(0)
    _, wall_b = _wall(4)
    project = bim.Project(models=[model_a])
    query = Mock(return_value=[wall_a])
    view = bim.View(project=project, source=query)
    query.return_value = [wall_b]
    with pytest.raises(ValueError, match="outside"):
        project.update(view)


def test_query_only_update_preserves_cached_geometry():
    model, wall = _wall(0)
    project = bim.Project(models=[model])
    query = Mock(return_value=[wall])
    view = bim.View(project=project, overlay=bim.presets.ghost @ query)
    old = view._geometry.shapes()[wall]
    query.return_value = []
    project.update(query)
    assert view._geometry.shapes()[wall] is old


def test_shared_model_update_refreshes_all_live_views():
    model, _ = _wall(0)
    project = bim.Project(models=[model])
    first = bim.View(project=project, name="Project")
    second = bim.View(source=model)
    first_port, second_port = Mock(), Mock()
    first._presentations.add(first_port)
    second._presentations.add(second_port)
    try:
        project.update(model)
        first_port.update.assert_called_once()
        second_port.update.assert_called_once()
    finally:
        first._presentations.clear()
        second._presentations.clear()


def test_project_weak_definitions_and_lifecycle():
    model, _ = _wall(0)
    project = bim.Project(models=[model])
    view = bim.View(project=project, name="View")
    style = bim.Style(name="Style")
    project.register(style)
    view.style = style
    view_ref = weakref.ref(view)
    style_ref = weakref.ref(style)
    project_ref = weakref.ref(project)

    del view
    gc.collect()
    assert view_ref() is None
    assert len(project.views) == 0
    del style
    gc.collect()
    assert style_ref() is None
    assert len(project.styles) == 0

    del project
    gc.collect()
    assert project_ref() is None

    empty = ifcopenshell.file()
    project = bim.Project(models=[empty])
    view = bim.View(project=project)
    project_ref = weakref.ref(project)
    del project
    gc.collect()
    assert project_ref() is None
    assert view.project is None
    assert view.source == frozenset()
