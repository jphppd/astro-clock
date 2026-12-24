"""Vocabulary describing where parts sit in the assembly.

Each structure.py declares a PLACEMENT dictionary next to DATA (not inside it,
since py2scad.py only exports DATA). This module has no dependencies.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Rotate:
    """Rotation in radians about a world axis, around the part origin."""

    angle: float
    axis: str


@dataclass(frozen=True)
class Move:
    """Translation along the world axes, in unscaled design units."""

    x: float = 0.0
    y: float = 0.0
    z: float = 0.0


@dataclass(frozen=True)
class Placement:
    """Steps are applied in this order: before, mirror, polar position, after.

    The assembly axis is X; radius and theta are polar coordinates in (Y, Z),
    and layer is the position along X.
    """

    radius: float = 0.0
    theta: float = 0.0
    layer: float = 0.0
    mirror: bool = False
    before: tuple = ()
    after: tuple = ()


def gear_placements(group, data, layer):
    """Build the placement of each gear of a group from its DATA entries."""
    placements = {}
    for key, radius in data.items():
        if not key.endswith("_r"):
            continue
        idx = key.removesuffix("_r")
        placements[f"{group}_gear_{idx}"] = Placement(
            radius=radius,
            theta=data["theta"] + data.get(f"{idx}_theta", 0),
            layer=layer + data.get(f"{idx}_offset", 0),
            mirror=data.get(f"{idx}_mirror", False),
        )
    return placements
