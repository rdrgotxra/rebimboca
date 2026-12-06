from __future__ import annotations

from dataclasses import dataclass

import ifcopenshell
import numpy as np
import pygfx as gfx
from rendercanvas.auto import RenderCanvas, loop

_models: dict[ifcopenshell.file, ModelData] = {}
# _scenes: list[Scene]
# _views: list[View]


@dataclass
class ModelData:
    positions: np.ndarray
    indices: np.ndarray
    edges: np.ndarray
    normals: np.ndarray
    materials: list[str]
    material_ids: list[int]
    item_ids: list[int]


@dataclass
class Material:
    title: str
    color: str
    smooth: bool


@dataclass
class Camera:
    title: str
    ortographic: bool
    fov: float
    size: tuple[int, int]


@dataclass
class SceneParams:
    background: tuple = (1, 1, 1, 1)
    ambient_light: float = .5


class Scene:
    def __init__(self, *models, **params) -> None:
        pass


class View:
    def __init__(self, scene, **params) -> None:
        pass


# class View:
#     def __init__(
#         self,
#         scene: Scene,
#         title: str | None = None,
#         camera: Camera | None = None
#     ) -> None:
#         self.title = title
#         self.scene = scene
#         self.camera = camera
#         self._gfx_scene: gfx.Scene
#         self._gfx_camera: gfx.OrthographicCamera | gfx.PerspectiveCamera
#
#     def show(self) -> None:
#         pass
