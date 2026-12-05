"""Headless Blender worker for 3D geometry inspection and 8-view rendering.

Executed inside Blender via:
    blender -b --factory-startup --python blender_worker.py -- <input> <out_dir> <tile_size>

Uses only Blender's built-in Python modules (`bpy`, `bmesh`, `mathutils`) + stdlib.
"""

from __future__ import annotations

import json
import math
import os
import sys
from collections import deque

import bmesh  # type: ignore
import bpy  # type: ignore
from mathutils import Vector  # type: ignore


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_asset(filepath: str) -> None:
    ext = os.path.splitext(filepath)[1].lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=filepath)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=filepath)
    elif ext == ".obj":
        if hasattr(bpy.ops.wm, "obj_import"):
            bpy.ops.wm.obj_import(filepath=filepath)
        else:
            bpy.ops.import_scene.obj(filepath=filepath)
    elif ext == ".blend":
        with bpy.data.libraries.load(filepath, link=False) as (data_from, data_to):
            data_to.objects = list(data_from.objects)
        for obj in data_to.objects:
            if obj is not None:
                bpy.context.scene.collection.objects.link(obj)
    else:
        raise ValueError(f"Unsupported 3D format '{ext}'. Supported: .glb, .gltf, .fbx, .obj, .blend")


def count_disconnected_shells(bm: bmesh.types.BMesh) -> int:
    bm.verts.ensure_lookup_table()
    visited: set[int] = set()
    shells = 0
    for vert in bm.verts:
        if vert.index in visited:
            continue
        shells += 1
        queue = deque([vert])
        visited.add(vert.index)
        while queue:
            curr = queue.popleft()
            for edge in curr.link_edges:
                other = edge.other_vert(curr)
                if other.index not in visited:
                    visited.add(other.index)
                    queue.append(other)
    return shells


def extract_metrics(filepath: str) -> tuple[dict, tuple[Vector, Vector]]:
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mesh_objects = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]

    triangles = 0
    vertices = 0
    faces = 0
    shells = 0
    boundary_edges = 0
    non_manifold_edges = 0
    zero_area_faces = 0
    uv_layers = 0
    uvs_out_of_unit = 0
    material_slots = 0
    unassigned_slots = 0
    used_materials: set[str] = set()

    min_v = Vector((float("inf"), float("inf"), float("inf")))
    max_v = Vector((float("-inf"), float("-inf"), float("-inf")))

    for obj in mesh_objects:
        material_slots += len(obj.material_slots)
        for slot in obj.material_slots:
            if slot.material is None:
                unassigned_slots += 1
            else:
                used_materials.add(slot.material.name)

        eval_obj = obj.evaluated_get(depsgraph)
        mesh = eval_obj.to_mesh()
        if mesh is None:
            continue

        try:
            uv_layers = max(uv_layers, len(mesh.uv_layers))
            if mesh.uv_layers:
                uv_data = mesh.uv_layers.active.data
                for loop_uv in uv_data:
                    u, v = loop_uv.uv.x, loop_uv.uv.y
                    if u < -1e-4 or u > 1.0001 or v < -1e-4 or v > 1.0001:
                        uvs_out_of_unit += 1

            bm = bmesh.new()
            bm.from_mesh(mesh)
            bm.transform(obj.matrix_world)

            vertices += len(bm.verts)
            faces += len(bm.faces)

            for v in bm.verts:
                min_v.x = min(min_v.x, v.co.x)
                min_v.y = min(min_v.y, v.co.y)
                min_v.z = min(min_v.z, v.co.z)
                max_v.x = max(max_v.x, v.co.x)
                max_v.y = max(max_v.y, v.co.y)
                max_v.z = max(max_v.z, v.co.z)

            for f in bm.faces:
                if f.calc_area() <= 1e-8:
                    zero_area_faces += 1

            # Weld split UV/normal seams before measuring true topological shells & open boundaries
            # (glTF/GLB exports split vertices along sharp edges and UV islands by design).
            bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-4)
            bm.edges.ensure_lookup_table()
            shells += count_disconnected_shells(bm)

            for e in bm.edges:
                lf = len(e.link_faces)
                if lf == 1:
                    boundary_edges += 1
                elif lf == 0 or lf > 2:
                    non_manifold_edges += 1

            bmesh.ops.triangulate(bm, faces=bm.faces[:])
            triangles += len(bm.faces)
            bm.free()
        finally:
            eval_obj.to_mesh_clear()

    if not mesh_objects or math.isinf(min_v.x):
        min_v = Vector((0.0, 0.0, 0.0))
        max_v = Vector((0.0, 0.0, 0.0))

    dims = max_v - min_v
    center = (min_v + max_v) * 0.5
    asset_name = os.path.splitext(os.path.basename(filepath))[0]

    metrics = {
        "asset_name": asset_name,
        "source_path": filepath,
        "mesh_objects": len(mesh_objects),
        "triangles": triangles,
        "vertices": vertices,
        "faces": faces,
        "disconnected_shells": shells,
        "boundary_edges": boundary_edges,
        "non_manifold_edges": non_manifold_edges,
        "zero_area_faces": zero_area_faces,
        "bbox_min": [round(min_v.x, 5), round(min_v.y, 5), round(min_v.z, 5)],
        "bbox_max": [round(max_v.x, 5), round(max_v.y, 5), round(max_v.z, 5)],
        "dimensions_m": [round(dims.x, 5), round(dims.y, 5), round(dims.z, 5)],
        "center_xy_m": [round(center.x, 5), round(center.y, 5)],
        "uv_layer_count": uv_layers,
        "uvs_out_of_unit_square": uvs_out_of_unit,
        "material_slots": len(used_materials) if used_materials else material_slots,
        "unassigned_material_slots": unassigned_slots,
        "blender_version": ".".join(str(x) for x in bpy.app.version),
    }
    return metrics, (min_v, max_v)


def pick_render_engine() -> str:
    available = {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    for candidate in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "CYCLES", "BLENDER_WORKBENCH"):
        if candidate in available:
            return candidate
    return next(iter(available))


def setup_studio(center: Vector, radius: float, tile_size: int) -> tuple[bpy.types.Object, bpy.types.Object]:
    scene = bpy.context.scene
    scene.render.engine = pick_render_engine()
    scene.render.resolution_x = tile_size
    scene.render.resolution_y = tile_size
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Standard"

    # Neutral mid-gray studio world so silhouettes read clearly
    world = bpy.data.worlds.new("QA_World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs[0].default_value = (0.28, 0.30, 0.34, 1.0)
        bg.inputs[1].default_value = 0.85

    # Three-point studio lighting
    def add_sun(name: str, rot_deg: tuple[float, float, float], energy: float, color: tuple[float, float, float]) -> None:
        ldata = bpy.data.lights.new(name=name, type="SUN")
        ldata.energy = energy
        ldata.color = color
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        scene.collection.objects.link(lobj)

    add_sun("QA_KeySun", (48, 0, 35), 2.8, (1.0, 0.97, 0.92))
    add_sun("QA_FillSun", (60, 0, -130), 1.1, (0.82, 0.90, 1.0))
    add_sun("QA_RimSun", (35, 0, 160), 1.0, (1.0, 0.96, 0.90))

    # 1m tiled reference floor plane (hidden for studio views 1-6, shown for GameCam views 7-8)
    grid_span = max(8.0, math.ceil(radius * 6.0))
    bpy.ops.mesh.primitive_plane_add(size=grid_span, location=(center.x, center.y, -0.001))
    floor = bpy.context.active_object
    floor.name = "QA_ReferenceGrid"

    mat = bpy.data.materials.new("QA_GridMat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    checker = nt.nodes.new("ShaderNodeTexChecker")
    # 1 meter tiles: Checker texture switches every 0.5 units -> scale = 1.0 gives 1m checkerboard?
    # For object coords in [-span/2, +span/2], scale = 1.0 gives 1m x 1m squares!
    checker.inputs["Scale"].default_value = 1.0
    checker.inputs["Color1"].default_value = (0.31, 0.45, 0.24, 1.0)
    checker.inputs["Color2"].default_value = (0.26, 0.39, 0.20, 1.0)
    nt.links.new(tex_coord.outputs["Object"], checker.inputs["Vector"])
    if bsdf is not None:
        nt.links.new(checker.outputs["Color"], bsdf.inputs["Base Color"])
        if "Roughness" in bsdf.inputs:
            bsdf.inputs["Roughness"].default_value = 0.92
    floor.data.materials.append(mat)
    floor.hide_render = True

    # Camera
    cam_data = bpy.data.cameras.new("QA_Camera")
    cam_obj = bpy.data.objects.new("QA_Camera", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    return cam_obj, floor


def point_camera(cam_obj: bpy.types.Object, location: Vector, target: Vector) -> None:
    cam_obj.location = location
    direction = target - location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def render_views(
    cam_obj: bpy.types.Object,
    floor: bpy.types.Object,
    min_v: Vector,
    max_v: Vector,
    out_dir: str,
) -> dict[str, str]:
    scene = bpy.context.scene
    dims = max_v - min_v
    center = (min_v + max_v) * 0.5
    max_extent = max(dims.x, dims.y, dims.z, 0.25)
    dist = max_extent * 4.0

    ortho_scale = max_extent * 1.38
    persp_dist = max_extent * 2.15

    # Studio orthographic & 3/4 perspective views (no floor)
    floor.hide_render = True
    studio_views = [
        ("front", "ORTHO", Vector((center.x, center.y - dist, center.z)), ortho_scale),
        ("back", "ORTHO", Vector((center.x, center.y + dist, center.z)), ortho_scale),
        ("left", "ORTHO", Vector((center.x - dist, center.y, center.z)), ortho_scale),
        ("right", "ORTHO", Vector((center.x + dist, center.y, center.z)), ortho_scale),
        ("top", "ORTHO", Vector((center.x, center.y - 0.0001, center.z + dist)), ortho_scale),
        (
            "persp",
            "PERSP",
            center + Vector((0.72, -0.82, 0.52)).normalized() * persp_dist,
            50.0,
        ),
    ]

    outputs: dict[str, str] = {}
    for key, cam_type, loc, param in studio_views:
        cam_obj.data.type = cam_type
        if cam_type == "ORTHO":
            cam_obj.data.ortho_scale = param
        else:
            cam_obj.data.lens = param
        point_camera(cam_obj, loc, center)
        path = os.path.join(out_dir, f"view_{key}.png")
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        outputs[key] = path

    # GameCam views (35-deg isometric ortho on 1m reference floor, close + far inset)
    floor.hide_render = False
    elev = math.radians(35.0)
    game_dist = max_extent * 6.0
    close_scale = max(max_extent * 2.35, 2.4)
    far_scale = close_scale * 2.1

    game_views = [
        ("game_front", 45.0, close_scale),
        ("game_front_far", 45.0, far_scale),
        ("game_back", 225.0, close_scale),
        ("game_back_far", 225.0, far_scale),
    ]
    for key, yaw_deg, scale in game_views:
        yaw = math.radians(yaw_deg)
        offset = Vector(
            (
                math.sin(yaw) * math.cos(elev),
                -math.cos(yaw) * math.cos(elev),
                math.sin(elev),
            )
        ) * game_dist
        cam_obj.data.type = "ORTHO"
        cam_obj.data.ortho_scale = scale
        point_camera(cam_obj, center + offset, center)
        path = os.path.join(out_dir, f"view_{key}.png")
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        outputs[key] = path

    return outputs


def main() -> None:
    if "--" not in sys.argv:
        raise SystemExit("Usage: blender -b --factory-startup --python blender_worker.py -- <input> <out_dir> <tile_size>")
    args = sys.argv[sys.argv.index("--") + 1 :]
    if len(args) < 3:
        raise SystemExit("Expected 3 arguments: <input_mesh> <out_dir> <tile_size>")

    input_mesh = os.path.abspath(args[0])
    out_dir = os.path.abspath(args[1])
    tile_size = int(args[2])
    os.makedirs(out_dir, exist_ok=True)

    clear_scene()
    import_asset(input_mesh)
    metrics, (min_v, max_v) = extract_metrics(input_mesh)

    dims = max_v - min_v
    center = (min_v + max_v) * 0.5
    radius = max(dims.x, dims.y, dims.z, 0.5) * 0.5
    cam_obj, floor = setup_studio(center, radius, tile_size)
    renders = render_views(cam_obj, floor, min_v, max_v, out_dir)

    payload = {"metrics": metrics, "renders": renders}
    with open(os.path.join(out_dir, "worker_output.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)


if __name__ == "__main__":
    main()
