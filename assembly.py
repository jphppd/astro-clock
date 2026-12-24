#!/usr/bin/env python3
"""Assemble the clock from its STL files: check collisions, export GLB and Blender.

Build the STL files with make first. Positions come from the PLACEMENT
dictionaries of the structure.py files. Units are millimetres.

    python3 assembly.py --check --glb clock.glb
    blender --background --python assembly.py -- --blend clock.blend

bpy, trimesh and manifold3d are only imported by the features that need them.
"""

from __future__ import annotations

import argparse
import re
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from itertools import combinations
from math import cos, pi, sin, sqrt
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from utils.constants.clock_to_sun import structure as clock_to_sun
from utils.constants.constants import DATA as CONSTANTS
from utils.constants.moon_to_zodiac import structure as moon_to_zodiac
from utils.constants.placement import Move, Placement, Rotate
from utils.constants import structure as frame
from utils.constants.sun_to_lunar_nodes import structure as sun_to_lunar_nodes
from utils.constants.sun_to_lunar_phases import structure as sun_to_lunar_phases
from utils.constants.sun_to_moon import structure as sun_to_moon

PLACEMENTS = {
    name: placement
    for module in (
        frame,
        clock_to_sun,
        sun_to_moon,
        moon_to_zodiac,
        sun_to_lunar_nodes,
        sun_to_lunar_phases,
    )
    for name, placement in module.PLACEMENT.items()
}

EXCLUDED_FOLDERS = {"tympan"}
# These parts share the position of the gear they are named after
ATTACHMENT_SUFFIX = re.compile(r"(?<=\d)_(coupling|cap)$")


# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------


def rotation(angle, axis):
    """3x3 rotation matrix about a unit vector (Rodrigues' formula)."""
    x, y, z = axis
    skew = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]], dtype=float)
    return np.eye(3) + sin(angle) * skew + (1 - cos(angle)) * skew @ skew


class Pose:
    """Position and orientation of a part, in millimetres."""

    # STL axes to world axes: local Z becomes world X
    IMPORT = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]], dtype=float)

    def __init__(self, placement: Placement):
        self.rot = self.IMPORT.copy()
        self.pos = np.zeros(3)

        for step in placement.before:
            self._apply(step)
        if placement.mirror:
            self._apply(Rotate(pi, "Z"))
        self._apply(
            Move(
                placement.layer * CONSTANTS["layer_thickness"],
                placement.radius * cos(placement.theta),
                placement.radius * sin(placement.theta),
            )
        )
        for step in placement.after:
            self._apply(step)

    def _apply(self, step):
        match step:
            case Rotate(angle, axis):
                self.rot = rotation(angle, np.eye(3)["XYZ".index(axis)]) @ self.rot
            case Move(x, y, z):
                self.pos += CONSTANTS["global_scale"] * np.array([x, y, z])
            case _:
                raise TypeError(f"unknown placement step: {step!r}")

    @property
    def axis(self):
        """World direction of the STL Z axis, the rotation axis of a gear."""
        return self.rot[:, 2]

    def matrix(self, scale=1.0):
        matrix = np.eye(4)
        matrix[:3, :3] = self.rot * scale
        matrix[:3, 3] = self.pos * scale
        return matrix


@dataclass(frozen=True)
class Part:
    name: str
    path: Path
    folders: tuple  # relative to the parts folder
    pose: Pose

    @property
    def is_gear(self):
        return "_gear_" in self.name


class Assembly:
    """All the parts found in a folder, each with its pose."""

    def __init__(self, folder: Path):
        self.parts = {}
        for path in sorted(folder.rglob("*.stl")):
            folders = path.relative_to(folder).parts[:-1]
            if EXCLUDED_FOLDERS.intersection(folders):
                continue
            name = path.stem
            if name in self.parts:
                raise ValueError(f"two STL files are named {name}")
            # Parts without a placement are modelled directly in place
            placement = PLACEMENTS.get(ATTACHMENT_SUFFIX.sub("", name), Placement())
            self.parts[name] = Part(name, path, folders, Pose(placement))
        if not self.parts:
            raise FileNotFoundError(f"no STL file in {folder}: run make first")

    def __iter__(self):
        return iter(self.parts.values())

    def __len__(self):
        return len(self.parts)


# --------------------------------------------------------------------------
# Collision detection
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Collision:
    first: str
    second: str
    volume: float  # mm^3
    vertices: np.ndarray
    faces: np.ndarray


@dataclass(frozen=True)
class PhaseOverlap:
    """Overlap that disappears when a gear is rotated: not a collision."""

    first: str
    second: str
    gear: str
    angle: float  # degrees


@dataclass
class Report:
    collisions: list = field(default_factory=list)
    phase_overlaps: list = field(default_factory=list)


class CollisionDetector:
    def __init__(self, min_volume=1.0, free_volume=0.05, span=30.0, step=0.25):
        self.min_volume = min_volume  # smaller overlaps are contacts
        self.free_volume = free_volume  # a rotated gear is free below this
        self.span = span  # degrees searched on each side
        self.step = step

    def run(self, assembly: Assembly) -> Report:
        solids = {part.name: self._solid(part) for part in assembly}
        report = Report()
        for a, b in combinations(assembly, 2):
            common = solids[a.name] ^ solids[b.name]
            volume = common.volume()
            if volume < self.min_volume:
                continue

            gear, other = (b, a) if b.is_gear else (a, b)
            if gear.is_gear:
                angle = self._free_angle(
                    solids[gear.name], solids[other.name], gear.pose
                )
                if angle is not None:
                    report.phase_overlaps.append(
                        PhaseOverlap(a.name, b.name, gear.name, angle)
                    )
                    continue

            mesh = common.to_mesh64()
            report.collisions.append(
                Collision(
                    a.name,
                    b.name,
                    volume,
                    np.asarray(mesh.vert_properties)[:, :3],
                    np.asarray(mesh.tri_verts),
                )
            )
        report.collisions.sort(key=lambda c: -c.volume)
        return report

    @staticmethod
    def _solid(part: Part):
        import trimesh
        from manifold3d import Error, Manifold, Mesh64

        mesh = trimesh.load_mesh(part.path)
        solid = Manifold(
            Mesh64(
                np.asarray(mesh.vertices, dtype=np.float64),
                np.asarray(mesh.faces, dtype=np.uint64),
            )
        )
        if solid.status() != Error.NoError:
            raise ValueError(f"{part.name} is not a valid solid: {solid.status()}")
        return solid.transform(part.pose.matrix()[:3])

    def _free_angle(self, solid, other, pose):
        """Smallest rotation of `solid` about its axis that clears `other`, or None."""

        def overlap(angle):
            matrix = np.eye(4)
            matrix[:3, :3] = rotation(np.radians(angle), pose.axis)
            matrix[:3, 3] = pose.pos - matrix[:3, :3] @ pose.pos
            return (solid.transform(matrix[:3]) ^ other).volume()

        best_angle, best = 0.0, float("inf")
        angles = np.arange(-self.span, self.span + self.step, self.step)
        for angle in sorted(angles, key=abs):
            volume = overlap(angle)
            if volume < self.free_volume:
                return float(angle)
            if volume < best:
                best_angle, best = angle, volume

        # The free window can be narrower than the coarse step
        fine = self.step / 12
        for angle in np.arange(best_angle - self.step, best_angle + self.step, fine):
            if overlap(angle) < self.free_volume:
                return float(angle)
        return None


# --------------------------------------------------------------------------
# Exports
# --------------------------------------------------------------------------


class Exporter(ABC):
    PALETTE = {
        "sun_to_moon": (0, 153, 0),
        "moon_to_zodiac": (255, 0, 0),
        "clock_to_sun": (255, 255, 0),
        "sun_to_lunar_phases": (204, 51, 255),
        "sun_to_lunar_nodes": (0, 51, 204),
        "structure": (235, 228, 155),
        "misc": (235, 228, 155),
        "shafts": (255, 184, 51),
        "carrier_1": (255, 184, 51),
        "carrier_2": (255, 184, 51),
        "carrier_3": (255, 184, 51),
        "motor": (255, 184, 51),
        "moon_shaft": (0, 153, 0),
        "zodiac_shaft": (255, 0, 0),
        "lunar_phases_shaft": (204, 51, 255),
        "lunar_nodes_shaft": (0, 51, 204),
        "sun_shaft": (255, 255, 0),
    }
    NEUTRAL = (180, 180, 180)
    HIGHLIGHT = (255, 0, 0)

    def color_key(self, part: Part):
        return part.name if part.name in self.PALETTE else part.folders[-1]

    def color(self, part: Part, report: Report | None):
        """Parts turn grey when there are collisions, so that these stand out."""
        if report and report.collisions:
            return self.NEUTRAL
        return self.PALETTE.get(self.color_key(part), self.NEUTRAL)

    @abstractmethod
    def export(self, assembly: Assembly, path: Path, report: Report | None = None):
        ...


class GlbExporter(Exporter):
    def export(self, assembly, path, report=None):
        import trimesh

        scene = trimesh.Scene()

        def add(mesh, color, name):
            mesh.visual.face_colors = [*color, 255]
            scene.add_geometry(mesh, node_name=name, geom_name=name)

        for part in assembly:
            mesh = trimesh.load_mesh(part.path)
            mesh.apply_transform(part.pose.matrix())
            add(mesh, self.color(part, report), part.name)

        for hit in report.collisions if report else ():
            add(
                trimesh.Trimesh(hit.vertices, hit.faces),
                self.HIGHLIGHT,
                f"collision {hit.first} {hit.second}",
            )
        scene.export(path, file_type="glb")


class BlenderExporter(Exporter):
    SCALE = 1e-3  # millimetres to metres

    def export(self, assembly, path, report=None):
        import bpy
        from mathutils import Matrix

        self.bpy = bpy
        self.materials = {}
        self.collections = {(): bpy.context.scene.collection}
        self._clear()

        for part in assembly:
            bpy.ops.object.select_all(action="DESELECT")
            bpy.ops.wm.stl_import(filepath=str(part.path))
            (obj,) = bpy.context.selected_objects
            obj.name = part.name
            obj.matrix_world = Matrix(part.pose.matrix(self.SCALE).tolist())
            self._link(obj, self._collection(part.folders))
            obj.data.materials.append(
                self._material(self.color_key(part), self.color(part, report))
            )

        if report and report.collisions:
            self._add_collisions(report)

        self._set_view()
        bpy.ops.wm.save_as_mainfile(filepath=str(path.resolve()))

    def _clear(self):
        for obj in list(self.bpy.data.objects):
            self.bpy.data.objects.remove(obj)
        for collection in list(self.bpy.data.collections):
            self.bpy.data.collections.remove(collection)

    def _collection(self, folders):
        if folders not in self.collections:
            collection = self.bpy.data.collections.new(folders[-1])
            self._collection(folders[:-1]).children.link(collection)
            self.collections[folders] = collection
        return self.collections[folders]

    @staticmethod
    def _link(obj, collection):
        for previous in list(obj.users_collection):
            previous.objects.unlink(obj)
        collection.objects.link(obj)

    def _material(self, name, color):
        if name not in self.materials:
            material = self.bpy.data.materials.new(name=name)
            material.diffuse_color = (*(c / 255 for c in color), 1.0)
            self.materials[name] = material
        return self.materials[name]

    def _add_collisions(self, report):
        collection = self._collection(("collisions",))
        material = self._material("collision", self.HIGHLIGHT)
        for hit in report.collisions:
            name = f"{hit.first} x {hit.second}"
            mesh = self.bpy.data.meshes.new(name)
            vertices = (hit.vertices * self.SCALE).tolist()
            mesh.from_pydata(vertices, [], hit.faces.tolist())
            mesh.materials.append(material)
            obj = self.bpy.data.objects.new(name, mesh)
            obj.show_in_front = True
            collection.objects.link(obj)

    def _set_view(self):
        from mathutils import Matrix

        view = Matrix(
            (
                (-sqrt(3), sqrt(3), 0, 0),
                (-1, -1, 2, 0),
                (sqrt(2), sqrt(2), sqrt(2), -sqrt(12)),
                (0, 0, 0, 1),
            )
        )
        for screen in self.bpy.data.screens:
            for area in screen.areas:
                if area.type == "VIEW_3D":
                    region = area.spaces[0].region_3d
                    region.view_perspective = "ORTHO"
                    region.view_matrix = view
                    region.view_distance = 0.5


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--parts", type=Path, default=ROOT / "parts")
    parser.add_argument("--check", action="store_true", help="detect collisions")
    parser.add_argument("--glb", type=Path, metavar="FILE")
    parser.add_argument("--blend", type=Path, metavar="FILE")
    parser.add_argument(
        "--min-volume", type=float, default=1.0, help="ignore overlaps below (mm^3)"
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    if not (args.check or args.glb or args.blend):
        args.check = True
    return args


def print_report(report: Report, verbose: bool):
    if verbose:
        for o in report.phase_overlaps:
            print(f"phase only: {o.first} / {o.second} ({o.gear}: {o.angle:+.2f} deg)")
    print(f"{len(report.phase_overlaps)} overlap(s) removed by rotating a gear")
    for c in report.collisions:
        print(f"COLLISION: {c.first} / {c.second}: {c.volume:.1f} mm^3")
    print(f"{len(report.collisions)} collision(s)")


def main(argv):
    args = parse_args(argv)
    assembly = Assembly(args.parts)
    print(f"{len(assembly)} parts")

    report = None
    if args.check:
        report = CollisionDetector(min_volume=args.min_volume).run(assembly)
        print_report(report, args.verbose)

    for exporter, path in ((GlbExporter(), args.glb), (BlenderExporter(), args.blend)):
        if path:
            exporter.export(assembly, path, report)
            print(f"written: {path}")

    return 1 if report and report.collisions else 0


if __name__ == "__main__":
    # Under Blender, our own arguments follow "--"
    if "--" in sys.argv:
        arguments = sys.argv[sys.argv.index("--") + 1 :]
    else:
        arguments = sys.argv[1:]
    sys.exit(main(arguments))
