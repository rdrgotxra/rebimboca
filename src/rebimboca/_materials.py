"""Translate IFC surface styles into view-local mesh materials."""

from typing import NamedTuple

import pygfx as gfx

from ._definition import as_tuple, resolve
from ._geometry import Occurrence
from ._ifc import surface_appearance
from ._style import appearance, dependencies


class Part(NamedTuple):
    """One visible occurrence with its resolved graphical material."""

    occurrence: Occurrence
    material: gfx.MeshAbstractMaterial


_CACHE_LIMIT = 1024


class Palette:
    """Cache material variants for one presentation."""

    def __init__(self):
        self._materials = {}

    def resolve(self, visible, shapes):
        """Reuse matching appearances within a presentation."""
        originals = {}
        parts = {}
        finishes = _finishes(shapes.keys())
        for element, shape in shapes.items():
            if shape is None:
                continue
            props = visible[element]
            rules = as_tuple(props.get("material"))
            for surface, occurrence in shape.items():
                if surface not in originals:
                    originals[surface] = surface_appearance(surface)
                finish = finishes(rules, element, surface)
                key = appearance(finish, props, originals[surface])
                if key not in self._materials:
                    self._materials[key] = _make(*key)
                    if len(self._materials) > _CACHE_LIMIT:
                        self._materials.pop(next(iter(self._materials)))
                parts[element, surface] = Part(
                    occurrence, self._materials[key]
                )
        return parts


def _finishes(elements):
    """Reuse answers within one draw when only the surface matters."""
    tables = {}
    snapshots = {}

    def lookup(rules, element, surface):
        if not rules:
            return {}
        if rules not in tables:
            scopes = dependencies(rules).selections
            by_element = any(
                not elements.isdisjoint(scope._snapshot(snapshots))
                for scope in scopes
            )
            tables[rules] = None if by_element else {}
        table = tables[rules]
        if table is None:
            return resolve(
                rules, element, surface=surface, snapshots=snapshots
            )
        if surface not in table:
            table[surface] = resolve(
                rules, surface=surface, snapshots=snapshots
            )
        return table[surface]

    return lookup


def native(finish):
    """Create an independent preview without an IFC surface."""
    return _make(*appearance(finish, {"selectable": False}, ("white", 1)))


def _make(color, opacity, selectable, shading, blend, side):
    if blend == "screen_bayer":
        # Shared screen samples keep overlapping context layers light.
        return gfx.MeshBasicMaterial(
            color=color,
            opacity=opacity,
            side=side,
            alpha_config={
                "method": "stochastic",
                "pattern": "bayer",
                "seed": "screen",
            },
            render_queue=2700,
            depth_write=False,
            pick_write=selectable,
        )
    return gfx.MeshPhongMaterial(
        color=color,
        opacity=opacity,
        alpha_mode=blend,
        flat_shading=shading == "flat",
        side=side,
        pick_write=selectable,
    )
