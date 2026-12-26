"""Check declarative mesh materials and smooth IFC normals."""

import numpy as np
import pytest
from ifcopenshell.api import context, geometry, profile, root, unit
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca._materials import Palette

from .test_ifc import _wall


def _cylinder():
    import ifcopenshell as ifc

    model = ifc.file(schema="IFC4")
    root.create_entity(model, ifc_class="IfcProject")
    unit.assign_unit(model, length={"is_metric": True, "raw": "METERS"})
    scene = context.add_context(model, context_type="Model")
    body = context.add_context(
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=scene,
    )
    column = root.create_entity(model, ifc_class="IfcColumn")
    solid = profile.add_parameterized_profile(
        model, ifc_class="IfcCircleProfileDef"
    )
    solid.Radius = 0.5
    representation = geometry.add_profile_representation(
        model, context=body, profile=solid, depth=3
    )
    geometry.assign_representation(
        model, product=column, representation=representation
    )
    return model, column


def test_material_exposes_declarative_shading_and_pygfx_access():
    material = bim.Material()
    assert material.shading is None
    assert material.declared == {}
    assert material.pygfx.flat_shading is False
    assert material.pygfx.side == "both"
    assert repr(material) == "Material()"

    material.shading = "flat"
    snapshot = material.pygfx
    assert snapshot.flat_shading is True
    snapshot.opacity = 0.5
    assert material.opacity is None
    assert material.pygfx.opacity == 1
    material.shading = "flat"
    assert material.shading == "flat"
    material.shading = "smooth"
    assert material.pygfx.flat_shading is False
    assert snapshot.flat_shading is True
    assert bim.Material("flat").pygfx.flat_shading is True
    with pytest.raises(ValueError, match="smooth"):
        bim.Material("blurry")
    with pytest.raises(ValueError, match="smooth"):
        material.shading = "blurry"


def test_material_is_accepted_by_style_validation_and_palette():
    model, wall = _wall(0)
    material = bim.Material(shading="flat")
    view = bim.View(
        source=model,
        style=bim.Style(color="#afbaca", material=material),
    )
    parts = Palette().resolve(view._visible(), view._geometry.shapes())
    mesh = parts[wall, None].material
    assert mesh.flat_shading is True
    palette = Palette()
    palette.resolve(view._visible(), view._geometry.shapes())
    assert view in material._users
    assert not palette.interpreted

    with pytest.raises(TypeError, match="Material"):
        bim.Style(material=object())


def test_ifc_cylinder_keeps_smooth_normals_and_distinguishes_shading():
    model, column = _cylinder()
    view = bim.View(source=model)
    triangle = view._geometry.shapes()[column][None].geometry
    assert triangle.normals is not None
    assert triangle.normals.shape == triangle.positions.shape
    assert len(np.unique(triangle.normals.round(4), axis=0)) > 3

    def render(**style):
        view = bim.View(
            source=model,
            style=bim.Style(background="white", **style),
        )
        return view.render((240, 200))

    smooth = render(color="#afbaca", material=bim.Material("smooth"))
    flat = render(color="#afbaca", material=bim.Material("flat"))
    default = render(color="#afbaca")
    np.testing.assert_array_equal(default, smooth)
    assert not np.array_equal(smooth, flat)
    assert np.abs(smooth.astype(int) - flat.astype(int)).mean() > 0


def test_material_shading_changes_refresh_attached_presentation():
    model, _ = _cylinder()
    material = bim.Material()
    view = bim.View(
        source=model,
        style=bim.Style(background="white", material=material),
    )
    port = view.present(RenderCanvas(size=(160, 120), pixel_ratio=1))
    try:
        port.canvas.draw()
        before = np.asarray(port.canvas.draw()).copy()
        material.shading = "flat"
        port.canvas.draw()
        after = np.asarray(port.canvas.draw()).copy()
        assert not np.array_equal(before, after)
        mesh = port._layout.group.children[0]
        assert mesh.material.flat_shading is True
        material.shading = "smooth"
        port.canvas.draw()
        assert mesh.material.flat_shading is False
    finally:
        view.close()
