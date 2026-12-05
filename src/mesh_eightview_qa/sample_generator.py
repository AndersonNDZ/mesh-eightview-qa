"""Headless Blender generator for a CC0 procedural stone & brass lantern sample mesh.

Executed inside Blender via:
    blender -b --factory-startup --python sample_generator.py -- <output.glb>
"""

from __future__ import annotations

import math
import os
import sys

import bmesh  # type: ignore
import bpy  # type: ignore


def make_material(
    name: str,
    color: tuple[float, float, float, float],
    roughness: float,
    metallic: float = 0.0,
    emission: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if emission is not None and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = emission
            bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def add_uv_box_project(obj: bpy.types.Object) -> None:
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x, co.y
            elif ax >= ay:
                u, v = co.y, co.z
            else:
                u, v = co.x, co.z
            loop[uv_layer].uv = ((u * 0.45 + 0.5) % 1.0, (v * 0.45 + 0.5) % 1.0)
    bm.to_mesh(mesh)
    bm.free()


def build_lantern_pillar() -> bpy.types.Object:
    bpy.ops.wm.read_factory_settings(use_empty=True)

    stone = make_material("Lantern_Stone", (0.56, 0.52, 0.45, 1.0), roughness=0.84)
    iron = make_material("Lantern_Iron", (0.16, 0.17, 0.20, 1.0), roughness=0.42, metallic=0.82)
    amber = make_material(
        "Lantern_Glow",
        (0.98, 0.78, 0.34, 1.0),
        roughness=0.25,
        emission=(1.0, 0.72, 0.22, 1.0),
        emission_strength=2.2,
    )

    parts: list[bpy.types.Object] = []

    def add_box(size_xyz: tuple[float, float, float], z_bottom: float, mat: bpy.types.Material, bevel: float = 0.025) -> None:
        sx, sy, sz = size_xyz
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, z_bottom + sz * 0.5))
        obj = bpy.context.active_object
        obj.scale = (sx, sy, sz)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        bpy.ops.object.modifier_apply(modifier="Bevel")
        obj.data.materials.append(mat)
        parts.append(obj)

    def add_cylinder(radius: float, depth: float, z_bottom: float, verts: int, mat: bpy.types.Material, loc_xy: tuple[float, float] = (0.0, 0.0)) -> None:
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=verts,
            radius=radius,
            depth=depth,
            location=(loc_xy[0], loc_xy[1], z_bottom + depth * 0.5),
        )
        obj = bpy.context.active_object
        obj.data.materials.append(mat)
        parts.append(obj)

    # Stepped stone plinth (grounded cleanly at z = 0)
    add_box((0.72, 0.72, 0.14), 0.0, stone, bevel=0.02)
    add_box((0.56, 0.56, 0.14), 0.14, stone, bevel=0.02)

    # Tapered stone column shaft
    add_box((0.36, 0.36, 0.72), 0.28, stone, bevel=0.025)

    # Upper collar & iron base plate
    add_box((0.48, 0.48, 0.09), 1.00, stone, bevel=0.018)
    add_box((0.42, 0.42, 0.05), 1.09, iron, bevel=0.01)

    # Warm amber lantern core + 4 iron corner posts
    add_cylinder(0.14, 0.34, 1.14, 8, amber)
    for sx in (-0.15, 0.15):
        for sy in (-0.15, 0.15):
            add_cylinder(0.024, 0.36, 1.13, 8, iron, (sx, sy))

    # Tiered pyramid cap + iron finial
    bpy.ops.mesh.primitive_cone_add(
        vertices=4,
        radius1=0.38,
        radius2=0.05,
        depth=0.22,
        location=(0.0, 0.0, 1.49 + 0.11),
        rotation=(0.0, 0.0, math.radians(45)),
    )
    roof = bpy.context.active_object
    roof.data.materials.append(iron)
    parts.append(roof)

    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.055, location=(0.0, 0.0, 1.74))
    finial = bpy.context.active_object
    finial.data.materials.append(iron)
    parts.append(finial)

    # Join into one clean named asset with UVs
    bpy.ops.object.select_all(action="DESELECT")
    for obj in parts:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()

    asset = bpy.context.active_object
    asset.name = "StoneLanternPillar"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    add_uv_box_project(asset)
    return asset


def main() -> None:
    if "--" not in sys.argv:
        raise SystemExit("Usage: blender -b --factory-startup --python sample_generator.py -- <output.glb>")
    args = sys.argv[sys.argv.index("--") + 1 :]
    if not args:
        raise SystemExit("Expected output path, e.g. examples/sample_lantern.glb")

    out_path = os.path.abspath(args[0])
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    build_lantern_pillar()
    bpy.ops.export_scene.gltf(filepath=out_path, export_format="GLB", export_apply=True)
    print("Exported procedural sample:", out_path)


if __name__ == "__main__":
    main()
