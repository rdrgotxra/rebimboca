"""Exercise Camera declarations and shared presentation integration."""

import subprocess
import sys
from unittest.mock import Mock

import numpy as np
import pytest
from ifcopenshell.api import geometry
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _viewport

from .test_ifc import _wall


def test_camera_import_is_lazy(monkeypatch):
    script = """
import sys
import rebimboca as bim
assert "pygfx" not in sys.modules
assert bim.Camera is not None
assert "pygfx" not in sys.modules
"""
    subprocess.run([sys.executable, "-c", script], check=True, timeout=30)


def test_camera_orthographic_and_perspective_pov():
    ortho = bim.Camera(
        "orthographic",
        position=(1, 2, 3),
        target=(0, 0, 0),
        width=10,
        height=8,
        zoom=2,
        depth_range=(-10, 50),
    )
    assert ortho.projection == "orthographic"
    assert ortho.position == pytest.approx((1, 2, 3))
    assert ortho.target == pytest.approx((0, 0, 0))
    assert ortho.fov == 0
    assert ortho.width == 10 and ortho.height == 8
    assert ortho.zoom == 2
    assert ortho.depth_range == (-10, 50)
    assert ortho.near < ortho.far
    with pytest.raises(ValueError, match="fov"):
        ortho.fov = 45
    with pytest.raises(ValueError, match="fov"):
        bim.Camera("orthographic", fov=45)

    persp = bim.Camera("perspective", fov=35, zoom=1.5)
    assert persp.projection == "perspective"
    assert persp.fov == 35
    persp.fov = 60
    persp.position = (5, 5, 5)
    persp.look_at((0, 0, 0))
    assert persp.target == pytest.approx((0, 0, 0))
    assert persp.pov == (persp.position, (0.0, 0.0, 0.0), persp.up)
    persp.pov = ((2, 3, 4), (0, 0, 1), (0, 1, 0))
    assert persp.position == pytest.approx((2, 3, 4))
    assert persp.target == pytest.approx((0, 0, 1))
    assert persp.up == pytest.approx((0, 1, 0))

    state = persp.get_state()
    persp.set_state(state)
    assert persp.position == pytest.approx((2, 3, 4))
    assert persp.target == pytest.approx((0, 0, 1))
    assert persp.fov == 60
    assert persp.zoom == 1.5
    assert persp.pygfx is not None

    with pytest.raises(ValueError, match="projection"):
        bim.Camera("invalid")
    with pytest.raises(ValueError, match="three"):
        persp.position = (1, 2)
    with pytest.raises(ValueError, match="position, target"):
        persp.pov = ((0, 0, 0), (0, 0, 1))


def test_camera_notifies_attached_listeners():
    camera = bim.Camera("perspective", position=(0, 0, 0))
    listener = Mock()
    listener._on_camera_changed = Mock()
    camera._attach(listener)
    camera.position = (1, 0, 0)
    camera.target = (0, 0, 0)
    camera.look_at((0, 1, 0))
    camera.zoom = 2
    assert listener._on_camera_changed.call_count == 4
    camera._detach(listener)
    camera.position = (2, 0, 0)
    assert listener._on_camera_changed.call_count == 4


def test_view_camera_assignment_and_shared_world_pov(monkeypatch):
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    model, wall = _wall(0)
    other = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    matrix = np.eye(4)
    matrix[:3, 3] = (10, -2, 1)
    geometry.edit_object_placement(model, product=other, matrix=matrix)

    full = bim.View(source=model, name="Full")
    detail = bim.View(source=other, name="Detail")
    camera = bim.Camera(
        "perspective", position=(20, -15, 8), target=(5, -2, 1), fov=40
    )
    full.camera = camera
    detail.camera = camera
    assert full.camera is camera and detail.camera is camera

    first = full.present(RenderCanvas(size=(96, 96)))
    second = detail.present(RenderCanvas(size=(96, 96)))
    try:
        first._canvas.draw()
        second._canvas.draw()
        for port in (first, second):
            world = (
                np.asarray(port._camera.local.position) + port._layout.origin
            )
            assert world == pytest.approx(camera.position)
        camera.position = (30, -20, 12)
        for port in (first, second):
            world = (
                np.asarray(port._camera.local.position) + port._layout.origin
            )
            assert world == pytest.approx(camera.position)
        target = camera.target
        radius = np.linalg.norm(
            np.asarray(camera.position) - np.asarray(target)
        )
        first._controller.rotate((0.15, 0.0), (0, 0, 96, 96))
        assert camera.position != pytest.approx((30, -20, 12))
        assert camera.target == pytest.approx(target, abs=1e-5)
        assert np.linalg.norm(
            np.asarray(camera.position) - np.asarray(camera.target)
        ) == pytest.approx(radius, abs=1e-5)
        world_second = (
            np.asarray(second._camera.local.position) + second._layout.origin
        )
        assert world_second == pytest.approx(camera.position)
    finally:
        first.close()
        second.close()

    detail.camera = None
    assert detail.camera is None
    with pytest.raises(TypeError, match="Camera"):
        detail.camera = object()
    del full.camera
    assert full.camera is None


@pytest.mark.parametrize("projection", ["orthographic", "perspective"])
def test_orbit_stays_centered_on_explicit_target(projection):
    model, _ = _wall(0)
    view = bim.View(source=model)
    target = (1, -2, 1)
    camera = bim.Camera(
        projection,
        position=(8, -8, 6),
        target=target,
        fov=45 if projection == "perspective" else None,
        width=10 if projection == "orthographic" else None,
        height=8 if projection == "orthographic" else None,
    )
    view.camera = camera
    port = view.present(RenderCanvas(size=(96, 96)))
    try:
        port._canvas.draw()
        radius = np.linalg.norm(
            np.asarray(camera.position) - np.asarray(target)
        )
        port._controller.rotate((0.3, 0.1), (0, 0, 96, 96))
        assert camera.target == pytest.approx(target, abs=1e-5)
        assert np.linalg.norm(
            np.asarray(camera.position) - np.asarray(camera.target)
        ) == pytest.approx(radius, abs=1e-5)
    finally:
        port.close()


def test_assigned_camera_is_authoritative_and_free_camera_restores(
    monkeypatch,
):
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    model, _ = _wall(0)
    view = bim.View(source=model)
    port = view.present(RenderCanvas(size=(96, 96)))
    try:
        port._canvas.draw()
        port._free_camera.zoom = 1.7
        free_position = port._free_camera.local.position.copy()
        camera = bim.Camera(
            "orthographic",
            position=(8, -8, 6),
            target=(1, -2, 1),
            width=10,
            height=8,
        )
        view.camera = camera
        port._canvas.draw()
        assert port._camera is not port._free_camera
        world = np.asarray(port._camera.local.position) + port._layout.origin
        assert world == pytest.approx(camera.position)
        before = camera.get_state()
        image = view.render((64, 64))
        assert image.shape == (64, 64, 4)
        assert camera.position == pytest.approx(before["position"])
        assert camera.target == before["target"]

        del view.camera
        port._canvas.draw()
        assert port._camera is port._free_camera
        assert port._free_camera.zoom == 1.7
        np.testing.assert_allclose(
            port._free_camera.local.position, free_position
        )
        assert port._canvas.draw().any()

        # A view born with an external camera refits its free camera.
        view2 = bim.View(source=model, camera=camera)
        port2 = view2.present(RenderCanvas(size=(96, 96)))
        try:
            port2._canvas.draw()
            del view2.camera
            port2._canvas.draw()
            assert port2._camera is port2._free_camera
            assert port2._canvas.draw().any()
        finally:
            port2.close()
    finally:
        port.close()
