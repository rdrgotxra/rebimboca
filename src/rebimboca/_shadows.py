"""Isolate the pygfx 0.18 shadow texture binding for one canvas."""

from copy import copy

import pygfx as gfx


class ShadowRenderer(gfx.WgpuRenderer):
    """Use a private depth map without changing pygfx's shared state."""

    shadow_resolution = None
    _shadow_key = None
    _shadow_view = None
    _shadow_group = None

    def release_shadows(self):
        self._shadow_key = self._shadow_view = self._shadow_group = None

    def _render_recording(self, renderstate, flat, physical_viewport):
        # pygfx 0.18 shares a fixed 1024 map by light count. Substitute
        # both the render attachment and its sampler's texture together.
        sun = flat.lights["directional_lights"][0]
        if not sun.cast_shadow:
            self.release_shadows()
            return super()._render_recording(
                renderstate, flat, physical_viewport
            )

        size = self.shadow_resolution
        key = renderstate.wgpu_bind_group, size
        state = copy(renderstate)
        if self._shadow_key != key:
            original = (
                state.light_renderstate.directional_lights_shadow_texture
            )
            texture = state.device.create_texture(
                size=(size, size, 1),
                format=original.format,
                usage=original.usage,
            )
            state.bindings = list(state.bindings)
            for index, binding in enumerate(state.bindings):
                if binding.name == "u_shadow_map_dir_light":
                    local = copy(binding)
                    local.resource = texture.create_view(dimension="2d-array")
                    state.bindings[index] = local
                    break
            else:
                raise RuntimeError("Missing pygfx directional shadow binding")
            _, self._shadow_group = state._collect_bindings()
            self._shadow_view = texture.create_view()
            self._shadow_key = key
        state.wgpu_bind_group = self._shadow_group
        shadow = sun.shadow
        previous = shadow._wgpu_tex_view
        try:
            shadow._wgpu_tex_view = self._shadow_view
            return super()._render_recording(state, flat, physical_viewport)
        finally:
            shadow._wgpu_tex_view = previous
