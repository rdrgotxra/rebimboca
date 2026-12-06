from weakref import WeakSet

from ._setting import MergeSetting, ReplaceSetting, Setting


class Style:
    color = ReplaceSetting("white")
    light = ReplaceSetting(0.5)
    background = ReplaceSetting("white")
    hidden = MergeSetting({})
    colors = MergeSetting({})

    def __init__(self, **settings):
        self._validate_settings(settings)

        self._settings = {}
        self._dependents = WeakSet()

        for name, value in settings.items():
            setattr(self, name, value)

    def hide(self, *elements):
        hidden = dict(self._settings.get("hidden", {}))

        for element in elements:
            hidden[element] = True

        self.hidden = hidden

    def unhide(self, *elements):
        hidden = dict(self._settings.get("hidden", {}))

        for element in elements:
            hidden[element] = False

        self.hidden = hidden

    def _validate_settings(self, settings):
        for name in settings:
            setting = (
                getattr(type(self), name, None)
                if isinstance(name, str)
                else None
            )

            if not isinstance(setting, Setting):
                raise ValueError(f"Unknown setting: {name!r}")

    def _layers(self):
        yield self._settings

    def _set(self, name, value):
        self._settings[name] = value
        self._on_change()

    def _delete(self, name):
        if name in self._settings:
            del self._settings[name]
            self._on_change()

    def _on_change(self, visited=None):
        if visited is None:
            visited = set()

        if self in visited:
            return

        visited.add(self)

        for dependent in tuple(self._dependents):
            dependent._on_change(visited)
