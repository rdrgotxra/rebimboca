import pygfx as gfx
from rendercanvas.auto import RenderCanvas

from .style import Composition
from .scene import Scene


# class View(Composition):
#     def __init__(self, scene: Scene):
#         super().__init__(parent=scene)
#
#         self._canvas = RenderCanvas()
#         self._renderer = gfx.WgpuRenderer(self._canvas)
#
#         self._gfx_scene = gfx.Scene()
#         self._gfx_camera = gfx.PerspectiveCamera(50)
#
#         self._background = gfx.Background(
#             None,
#             gfx.BackgroundMaterial(self.background)
#         )
#
#         self._ambient = gfx.AmbientLight(
#             intensity=self.ambient_light
#         )
#
#         cube = gfx.Mesh(
#             gfx.box_geometry(1, 1, 1),
#             gfx.MeshStandardMaterial(color="#aaaaaa")
#         )
#
#         self._gfx_scene.add(
#             self._background,
#             self._ambient,
#             cube
#         )
#
#         self._gfx_camera.show_object(cube)
#
#         self._controller = gfx.OrbitController(
#             self._gfx_camera,
#             register_events=self._renderer
#         )
#
#         self._dirty = True
#         self._shown = False
#
#         scene._views.add(self)
#
#     @property
#     def scene(self):
#         return self._parent
#
#     def _on_change(self):
#         self._dirty = True
#
#         if self._shown:
#             self._canvas.request_draw()
#
#     def _refresh(self):
#         self._background.material.set_colors(
#             self.background
#         )
#
#         self._ambient.intensity = self.ambient_light
#
#         self._dirty = False
#
#     def _draw(self):
#         if self._dirty:
#             self._refresh()
#
#         self._renderer.render(
#             self._gfx_scene,
#             self._gfx_camera
#         )
#
#     def show(self):
#         self._shown = True
#         self._canvas.request_draw(self._draw)
