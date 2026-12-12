"""Verify experimental IFC layouts with in-memory tessellation."""

from weakref import ref

import ifcopenshell
import numpy as np
import pytest

from rebimboca._ifc_importer import extract, organize


@pytest.mark.parametrize(
    ("layout", "mesh_count"), [("aggregate", 1), ("style", 3), ("element", 2)]
)
def test_layouts_preserve_faces_items_elements_and_styles(
    styled_model, layout, mesh_count
):
    model, elements, (red, blue) = styled_model
    data = extract(model)
    geometries = organize(data, layout)
    assert len(geometries) == mesh_count
    assert len(data["indices"]) == 4

    appearances = dict(data["styles"])
    assert appearances[red.id()] == pytest.approx((1, 0, 0, 1))
    assert appearances[blue.id()] == pytest.approx((0, 0, 1, 0.6))
    assert sorted(data["style_ids"]) == [-1, 0, 1, 1]
    assert set(data["element_ids"]) == {element.id() for element in elements}
    assert set(data["item_ids"]) == {
        item.id()
        for element in elements
        for item in element.Representation.Representations[0].Items
    }

    coverage = []
    for shape in geometries:
        meta = shape._rebimboca
        faces = meta.get("face_ids")
        if faces is None:
            assert layout == "aggregate"
            faces = np.arange(shape.indices.nitems)
        assert meta["face_offsets"][0] == 0
        assert meta["face_offsets"][-1] == len(faces)
        assert (np.diff(meta["face_offsets"]) > 0).all()
        np.testing.assert_array_equal(
            np.repeat(meta["element_ids"], np.diff(meta["face_offsets"])),
            data["element_ids"][faces],
        )
        coverage.extend(faces)
        for name in ("item_ids", "style_ids"):
            np.testing.assert_array_equal(meta[name], data[name][faces])
        assert meta["styles"] is data["styles"]
        for name in ("positions", "normals"):
            np.testing.assert_allclose(
                getattr(shape, name).data[shape.indices.data],
                data[name][data["indices"][faces]],
            )
        if layout == "style":
            assert len(set(meta["style_ids"])) == 1
        if layout == "element":
            assert len(set(meta["element_ids"])) == 1
    assert sorted(coverage) == list(range(4))


def test_organizing_again_isolated_from_mutable_graphics(styled_model):
    source, _, _ = styled_model
    data = extract(source)
    (base,) = organize(data, "aggregate")
    base.positions.data[:] = 0
    base._rebimboca["style_ids"][:] = -1

    parts = organize(data, "style")
    assert any(np.any(part.positions.data) for part in parts)
    assert (
        sum(
            np.count_nonzero(part._rebimboca["style_ids"] >= 0)
            for part in parts
        )
        == 3
    )


def test_empty_ifc_is_successful_and_yields_no_geometries(ifc_file):
    data = extract(ifc_file)
    for layout in ("aggregate", "style", "element"):
        assert organize(data, layout) == ()
    with pytest.raises(ValueError, match="Unknown IFC geometry layout"):
        organize(data, "unknown")


def test_tessellation_buffers_survive_source_collection(styled_model):
    original, _, _ = styled_model
    source = ifcopenshell.file.from_string(original.to_string())
    reference = ref(source)
    data = extract(source)
    del source
    assert reference() is None

    (base,) = organize(data, "aggregate")
    del data
    assert base.positions.nitems == 12
    assert base.indices.nitems == 4
    assert np.all(np.isfinite(base.normals.data))
