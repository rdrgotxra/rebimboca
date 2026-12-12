"""Compose scene settings, inheritance links and viewport state."""

from inspect import getattr_static
from itertools import count
from weakref import WeakSet, ref

from ._descriptors import (
    DependencyLink,
    DirectSetting,
    IndexedSetting,
    Setting,
)
from ._models import _register_model, _validate_models, get_geometries
from ._registry import RegistryView

_scenes = WeakSet()
scenes = RegistryView(_scenes, name="scenes")
_title_namespace = None
_title_numbers = count(1)


def _set_title_namespace(get_namespace):
    """Let the shell supply names without retaining its namespace."""
    global _title_namespace
    _title_namespace = ref(get_namespace)


def _automatic_title(scene):
    """Resolve a stable public shell alias or a numbered fallback."""
    if scene._inferred_title is not None:
        return scene._inferred_title

    provider = _title_namespace() if _title_namespace is not None else None
    if provider is not None:
        name = min(
            (
                name
                for name, value in provider().items()
                if value is scene
                and name.isidentifier()
                and not name.startswith("_")
            ),
            default=None,
        )
        if name is not None:
            scene._inferred_title = name
            return name

    # A fallback does not prevent discovery of a name on a later read.
    if scene._fallback_title is None:
        scene._fallback_title = f"Untitled {next(_title_numbers):02d}"
    return scene._fallback_title


def _validate_background(value):
    # The known default is validated at import, before loading pygfx.
    if type(value) is str and value == "white":
        return

    from pygfx import Color

    Color(value)


def _validate_material(value):
    import pygfx as gfx

    compatible = (
        gfx.MeshBasicMaterial,
        gfx.MeshNormalMaterial,
        gfx.MeshNormalLinesMaterial,
        gfx.MeshSliceMaterial,
    )
    if not isinstance(value, compatible):
        raise TypeError("material expects a pygfx mesh material")


def _sync_background(scene, changes=None):
    scene._viewport.set_background(scene.background)


def _sync_title(scene, changes=None):
    scene._viewport.set_title(scene.title)


def _sync_appearance(scene, changes=None):
    scene._sync_meshes(scene._viewport, scene._mesh_inputs(), redraw=True)


class _SettingSource:
    """Store declarations and track links in both directions."""

    background = DirectSetting(
        object,
        default="white",
        validate=_validate_background,
        apply=_sync_background,
    )
    edge = DirectSetting(bool, default=True)
    opacity = DirectSetting((int, float), default=1.0)
    color = IndexedSetting(object)
    material = IndexedSetting(
        object, validate=_validate_material, apply=_sync_appearance
    )
    visible = IndexedSetting(bool, apply=_sync_appearance)

    def __init__(self, **settings):
        self._declared = {}
        self._dependencies = {}
        self._dependents = WeakSet()
        self._apply_settings(**settings)

    def _apply_settings(self, **settings):
        for name, value in settings.items():
            setting = getattr(type(self), name, None)
            if not isinstance(setting, Setting):
                raise TypeError(f"Unknown setting: {name!r}")
            setting.__set__(self, value)

    def _on_change(self, name, changes=None):
        """Refresh each affected source once, then report failures."""
        setting = getattr(type(self), name, None)
        if isinstance(setting, Setting) and not setting.inherit:
            self._refresh(name, changes)
            return

        pending = [self]
        visited = set()
        errors = []

        while pending:
            source = pending.pop()
            if source in visited:
                continue

            visited.add(source)
            try:
                source._refresh(name, changes)
            except Exception as error:  # noqa: BLE001
                # Report failures after refreshing the other sources.
                errors.append(error)
            pending.extend(source._dependents)

        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise ExceptionGroup(
                f"Refresh failed after changing {name}", errors
            )

    def _refresh(self, name, changes=None):
        """React locally to a change without notifying dependents."""

    def __setattr__(self, name, value):
        if name.startswith("_"):
            return object.__setattr__(self, name, value)

        # Inspect the descriptor itself, not the value it would return.
        attr = getattr_static(type(self), name, None)
        if hasattr(type(attr), "__set__"):
            return object.__setattr__(self, name, value)

        raise AttributeError(
            f"{type(self).__name__} has no writable attribute {name!r}"
        )


class Style(_SettingSource):
    """Store reusable settings without owning models or a viewport."""

    def _sources(self):
        yield self


class Scene(_SettingSource):
    """Compose model sources and settings independently of a viewport.

    Inheritable settings consult this scene, its style, then repeat the
    lookup up the parent chain. Assign `parent` to change that chain
    without changing local declarations or the scene's own style.

    Pass IFC files or pygfx geometries positionally. With none, inherit
    `models` from the parent if present. To override inherited models
    with none, assign `scene.models = ()`.
    The title is local and defaults to a shell name or a numbered label.
    """

    models = DirectSetting(
        tuple, default=(), validate=_validate_models, apply=_sync_appearance
    )
    title = DirectSetting(
        str, default_factory=_automatic_title, inherit=False, apply=_sync_title
    )
    style = DependencyLink(Style)
    parent = DependencyLink()

    def __init__(self, *models, style=None, parent=None, **settings):
        if "models" in settings:
            raise TypeError("Pass models as positional arguments")

        super().__init__()
        self._viewport = None
        self._free_camera = None
        self._fitted = False
        self._inferred_title = None
        self._fallback_title = None
        self.parent = parent
        self.style = style

        self._apply_settings(**settings)
        if models:
            self.models = models

        _scenes.add(self)

    def __repr__(self):
        return f"<Scene {self.title!r}>"

    def _on_change(self, name, changes=None):
        if name == "models":
            for model in self._declared.get("models", ()):
                _register_model(model)
        super()._on_change(name, changes)

    def derive(self, *models, **settings):
        """Create a child scene with live inheritance from this scene.

        Positional models replace the inherited tuple when supplied.
        """
        return Scene(*models, parent=self, **settings)

    def show(self):
        """Open or refresh a viewport without starting an event loop.

        Return a displayable canvas if available, or `None`.
        """
        from ._viewport import Viewport

        mesh_inputs = self._mesh_inputs()
        viewport = self._viewport
        if viewport is not None and not viewport.closed:
            self._sync_meshes(viewport, mesh_inputs, request_draw=False)
            viewport.set_title(self.title)
            # In-place color edits bypass descriptor notifications.
            viewport.set_background(self.background)
            return viewport.show()

        viewport = Viewport(
            self.background,
            title=self.title,
            on_close=self._viewport_closed,
            camera=self._free_camera,
        )
        self._viewport = viewport
        self._free_camera = viewport.camera
        try:
            self._sync_meshes(viewport, mesh_inputs, request_draw=False)
            return viewport.show()
        except Exception:
            viewport.close()
            raise

    def _mesh_inputs(self):
        """Resolve geometry before changing any open representation."""
        return [(model, get_geometries(model)) for model in self.models]

    def _sync_meshes(self, viewport, mesh_inputs, **options):
        has_meshes = viewport.sync_meshes(
            mesh_inputs,
            self.material._layers(),
            self.visible._layers(),
            **options,
        )
        if has_meshes and not self._fitted:
            viewport.fit()
            self._fitted = True

    def pick(self, position):
        """Resolve a canvas position in the last frame to its origin.

        Pass logical pixels from the top-left corner. A missing hit
        returns None. face_index is local to the drawn mesh, while
        geometry_face indexes the base geometry and original_face the
        source tessellation. Enable pick_write on user materials.
        """
        viewport = self._viewport
        if viewport is None or viewport.closed:
            return None
        return viewport.pick(position)

    def _viewport_closed(self, viewport):
        if self._viewport is viewport:
            self._viewport = None

    def _refresh(self, name, changes=None):
        viewport = self._viewport
        if viewport is None or viewport.closed:
            return

        if name in ("style", "parent"):
            # Keep declaration order and resolve class overrides.
            attributes = {}
            for cls in reversed(type(self).__mro__):
                attributes.update(vars(cls))
            callbacks = {
                id(setting.apply): setting.apply
                for setting in attributes.values()
                if isinstance(setting, Setting)
                and setting.inherit
                and setting.apply is not None
            }
            for apply in callbacks.values():
                apply(self, None)
        else:
            setting = getattr(type(self), name, None)
            if isinstance(setting, Setting) and setting.apply is not None:
                setting.apply(self, changes)

    def close(self):
        """Close the viewport and keep the scene and camera intact."""
        if self._viewport is not None:
            self._viewport.close()

    def _sources(self):
        scene = self
        while scene is not None:
            yield scene

            style = scene.style
            if style is not None:
                yield style

            scene = scene.parent
