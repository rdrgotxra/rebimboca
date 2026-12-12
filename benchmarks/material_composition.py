"""Probe material composition with native pygfx objects."""

import json
import platform
from copy import copy, deepcopy
from functools import partial
from importlib.metadata import version
from unittest.mock import patch

import numpy as np
import pygfx as gfx
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from examples.ifc_material_mapping import demo_model, inspect_surfaces
from rebimboca import _viewport
from rebimboca._models import get_geometries

_MATERIALS = (
    gfx.MeshBasicMaterial,
    gfx.MeshPhongMaterial,
    gfx.MeshStandardMaterial,
    gfx.MeshNormalMaterial,
)


def _square(*, colors=None):
    attributes = {} if colors is None else {"colors": colors}
    return gfx.Geometry(
        positions=[[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]],
        indices=[[0, 1, 2], [0, 2, 3]],
        normals=[[0, 0, 1]] * 4,
        texcoords=[[0, 0], [1, 0], [1, 1], [0, 1]],
        **attributes,
    )


def _texture():
    return gfx.Texture(np.array([[[32, 32, 224, 255]]], np.uint8), dim=2)


def _setup(canvas):
    renderer = gfx.WgpuRenderer(canvas)
    camera = gfx.OrthographicCamera(3.2, 2)
    camera.local.z = 3
    scene = gfx.Scene()
    scene.add(
        gfx.Background(None, gfx.BackgroundMaterial("black")),
        gfx.AmbientLight(intensity=1.5),
        gfx.DirectionalLight(intensity=2),
    )
    canvas.request_draw(lambda: renderer.render(scene, camera))
    return scene


def _color_modes():
    canvas = RenderCanvas(size=(160, 100))
    try:
        scene = _setup(canvas)
        modes = {}
        for material_type in _MATERIALS:
            pixels = {}
            for mode in ("uniform", "auto", "vertex", "face"):
                size = 2 if mode == "face" else 4
                geometry = _square(
                    colors=np.tile([1, 0.25, 0.125, 1], (size, 1)).astype(
                        np.float32
                    )
                )
                mesh = gfx.Mesh(
                    geometry,
                    material_type(color="#40ffff", color_mode=mode),
                )
                scene.add(mesh)
                pixels[mode] = canvas.draw()[25, 55].tolist()
                scene.remove(mesh)
            modes[material_type.__name__] = pixels

        def sample(geo, **kwargs):
            mesh = gfx.Mesh(geo, gfx.MeshBasicMaterial(**kwargs))
            scene.add(mesh)
            try:
                return canvas.draw()[25, 55].tolist()
            finally:
                scene.remove(mesh)

        texture = _texture()
        textured_colors = _square(
            colors=np.tile([1, 0, 0, 1], (4, 1)).astype(np.float32)
        )
        textures = {
            "texture_only_auto": sample(_square(), map=texture),
            "texture_and_vertex_auto": sample(textured_colors, map=texture),
            "texture_and_vertex_explicit": sample(
                textured_colors, map=texture, color_mode="vertex"
            ),
            "opaque_texture": sample(
                _square(), map=texture, opacity=1.0, alpha_mode="blend"
            ),
            "half_opacity_texture": sample(
                _square(), map=texture, opacity=0.5, alpha_mode="blend"
            ),
        }
        return (
            dict(gfx.renderers.wgpu.get_shared().adapter.info),
            modes,
            textures,
        )
    finally:
        canvas.close()


def _factory():
    texture = _texture()
    definition = partial(
        gfx.MeshStandardMaterial,
        color="white",
        roughness=0.9,
        metalness=0.6,
        map=texture,
        alpha_mode="blend",
        opacity=0.8,
    )
    original = definition()
    red = definition(color="red")
    translucent = definition(opacity=0.5)
    shallow = copy(original)
    shallow.opacity = 0.25
    shallow_mutated_original = original.opacity
    original.opacity = 0.8
    try:
        deep = deepcopy(original)
    except (TypeError, ValueError) as error:
        deep_result = type(error).__name__
    else:
        deep_result = {
            "uniforms_shared": original.uniform_buffer is deep.uniform_buffer
        }

    definition.keywords["roughness"] = 0.25
    after_definition_change = definition()
    red.color = "green"
    red.opacity = 0.3
    return {
        "shallow_shares_uniforms": original.uniform_buffer
        is shallow.uniform_buffer,
        "original_opacity_after_shallow_mutation": shallow_mutated_original,
        "deep_copy": deep_result,
        "derived_uniforms_independent": (
            original.uniform_buffer is not red.uniform_buffer
            and original.uniform_buffer is not translucent.uniform_buffer
        ),
        "texture_shared": all(
            material.map.texture is texture
            for material in (
                original,
                red,
                translucent,
                after_definition_change,
            )
        ),
        "maps_independent": original.map is not red.map,
        "preserved_metalness": red.metalness,
        "preserved_alpha_mode": str(red.alpha_mode),
        "original_roughness_after_definition_edit": original.roughness,
        "new_roughness_after_edit": after_definition_change.roughness,
        "original_after_red_derivative_mutated": {
            "color": list(original.color),
            "opacity": original.opacity,
        },
        "opacity_override": translucent.opacity,
    }


def _grouping_and_restore():
    canvas = RenderCanvas(size=(160, 100))
    try:
        scene = _setup(canvas)
        base = _square()
        # Alternate two RGB values. The opaque, unlit case makes the
        # material- and color-based versions comparable pixel by pixel.
        colors = ((1, 0, 0, 1), (0, 0, 1, 1))
        definition = partial(gfx.MeshBasicMaterial, opacity=1)
        requests = colors * 500
        uncached = [definition(color=color) for color in requests]
        shared = {color: definition(color=color) for color in colors}
        derived = [
            gfx.Mesh(
                gfx.Geometry(
                    positions=base.positions, indices=base.indices.data[[face]]
                ),
                shared[color],
            )
            for face, color in enumerate(colors)
        ]
        scene.add(*derived)
        assembled = canvas.draw().copy()
        scene.remove(*derived)

        geometry = gfx.Geometry(
            positions=base.positions,
            indices=base.indices,
            colors=np.array(colors, dtype=np.float32),
        )
        mesh = gfx.Mesh(geometry, definition(color_mode="face"))
        scene.add(mesh)
        by_face = canvas.draw().copy()
    finally:
        canvas.close()

    original = definition(color="#407060")
    replacement = shared[colors[0]]
    parent = bim.Scene(base)
    parent.material[base] = original
    child = parent.derive()
    with patch.object(_viewport, "RenderCanvas", RenderCanvas):
        try:
            child.show()
            viewport = child._viewport
            first = viewport._canvas.draw().copy()
            child.material[base] = replacement
            overridden = viewport._canvas.draw().copy()
            del child.material[base]
            restored = viewport._canvas.draw().copy()
            native = next(iter(viewport._graphics.meshes.values()))
            restore_identity = native.material is original
            original.color = "yellow"
            child.show()
            mutated = viewport._canvas.draw().copy()
        finally:
            child.close()
    return {
        "element_override_requests": len(requests),
        "uncached_materials": len({id(material) for material in uncached}),
        "reused_materials": len(shared),
        "material_group_meshes": len(derived),
        "color_based_meshes": 1,
        "opaque_rgb_frames_equal": np.array_equal(assembled, by_face),
        "position_buffer_shared": geometry.positions is base.positions,
        "index_buffer_shared_by_color_geometry": geometry.indices
        is base.indices,
        "override_changes_frame": not np.array_equal(first, overridden),
        "deletion_restores_frame": np.array_equal(first, restored),
        "deletion_restores_original_material_identity": restore_identity,
        "show_renders_shared_material_mutation": not np.array_equal(
            restored, mutated
        ),
    }


def main():
    """Print material measurements and a synthetic IFC inventory."""
    adapter, modes, textures = _color_modes()
    source = demo_model()
    surfaces = inspect_surfaces(source)
    (geometry,) = get_geometries(source)
    metadata = geometry._rebimboca
    surfaces["synthetic_face_appearance"] = [
        {
            "item_id": int(item_id),
            "style_step_id": metadata["styles"][style_id][0],
        }
        for item_id, style_id in zip(
            metadata["item_ids"], metadata["style_ids"], strict=True
        )
    ]
    result = {
        "python": platform.python_version(),
        "pygfx": version("pygfx"),
        "wgpu": version("wgpu"),
        "adapter": adapter,
        "rgba_pixels_by_material_and_mode": modes,
        "texture_pixels": textures,
        "constructor_factory": _factory(),
        "strategies": _grouping_and_restore(),
        "ifc_surfaces": surfaces,
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
