"""Offer shared surface finishes for elements and surfaces."""

from ._style import Style as _Style

__all__ = ["acrylic", "cardboard", "concrete", "glass", "wood"]

cardboard = _Style(color="#c4a77d", model="pbr", roughness=0.95, opacity=1)
acrylic = _Style(color="#c6e3eb", model="pbr", roughness=0.12, opacity=0.35)
glass = _Style(color="#afcfdf", model="pbr", roughness=0.06, opacity=0.2)
concrete = _Style(color="#bcbab4", model="pbr", roughness=0.9)
wood = _Style(color="#ac784f", model="pbr", roughness=0.65)
