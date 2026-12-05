"""Pure deterministic geometry validation engine and Markdown report builder.

Zero Blender (`bpy`) dependency so rules can run in unit tests, CI pipelines,
and agent verification scripts anywhere Python is available.
"""

from __future__ import annotations

import math

from .models import CheckResult, MeshMetrics, ValidationReport, ValidationSpec


def evaluate_metrics(metrics: MeshMetrics, spec: ValidationSpec) -> ValidationReport:
    """Evaluate extracted mesh metrics against a ValidationSpec."""
    checks: list[CheckResult] = []

    # 1. Mesh presence
    if metrics.mesh_objects <= 0 or metrics.triangles <= 0:
        checks.append(
            CheckResult(
                code="mesh_non_empty",
                status="FAIL",
                message="Asset contains no triangle geometry.",
                actual={"mesh_objects": metrics.mesh_objects, "triangles": metrics.triangles},
                expected=">= 1 mesh object with > 0 triangles",
            )
        )
    else:
        checks.append(
            CheckResult(
                code="mesh_non_empty",
                status="PASS",
                message=f"Loaded {metrics.mesh_objects} mesh object(s) with {metrics.triangles:,} triangles.",
                actual=metrics.triangles,
                expected="> 0",
            )
        )

    # 2. Triangle budget
    warn_threshold = int(spec.max_tris * spec.warn_tris_ratio)
    if metrics.triangles > spec.max_tris:
        checks.append(
            CheckResult(
                code="triangle_budget",
                status="FAIL",
                message=f"Triangle count {metrics.triangles:,} exceeds budget {spec.max_tris:,}.",
                actual=metrics.triangles,
                expected=f"<= {spec.max_tris}",
            )
        )
    elif metrics.triangles >= warn_threshold:
        checks.append(
            CheckResult(
                code="triangle_budget",
                status="WARN",
                message=f"Triangle count {metrics.triangles:,} is within 10% of budget {spec.max_tris:,}.",
                actual=metrics.triangles,
                expected=f"<= {spec.max_tris}",
            )
        )
    else:
        checks.append(
            CheckResult(
                code="triangle_budget",
                status="PASS",
                message=f"Triangle count {metrics.triangles:,} / {spec.max_tris:,} within budget.",
                actual=metrics.triangles,
                expected=f"<= {spec.max_tris}",
            )
        )

    # 3. Height bounds
    height = metrics.dimensions_m[2]
    if spec.min_height_m is not None or spec.max_height_m is not None:
        too_short = spec.min_height_m is not None and height < spec.min_height_m
        too_tall = spec.max_height_m is not None and height > spec.max_height_m
        lo = f"{spec.min_height_m:.2f}m" if spec.min_height_m is not None else "0m"
        hi = f"{spec.max_height_m:.2f}m" if spec.max_height_m is not None else "inf"
        checks.append(
            CheckResult(
                code="height_bounds",
                status="FAIL" if (too_short or too_tall) else "PASS",
                message=(
                    f"Height {height:.3f}m outside [{lo}, {hi}]."
                    if (too_short or too_tall)
                    else f"Height {height:.3f}m within [{lo}, {hi}]."
                ),
                actual=round(height, 4),
                expected=f"[{lo}, {hi}]",
            )
        )

    # 4. Grounded base at z = 0
    if spec.require_grounded:
        min_z = metrics.bbox_min[2]
        grounded = abs(min_z) <= spec.ground_tolerance_m
        checks.append(
            CheckResult(
                code="grounded_origin",
                status="PASS" if grounded else "FAIL",
                message=(
                    f"Base rests at z = {min_z:+.4f}m (tolerance ±{spec.ground_tolerance_m:.3f}m)."
                    if grounded
                    else f"Base min_z = {min_z:+.4f}m is not grounded at z = 0 (±{spec.ground_tolerance_m:.3f}m)."
                ),
                actual=round(min_z, 4),
                expected=f"|z| <= {spec.ground_tolerance_m}",
            )
        )

    # 5. XY centering
    if spec.max_center_offset_xy_m is not None:
        offset = math.hypot(metrics.center_xy_m[0], metrics.center_xy_m[1])
        ok = offset <= spec.max_center_offset_xy_m
        checks.append(
            CheckResult(
                code="xy_centering",
                status="PASS" if ok else "WARN",
                message=(
                    f"Bounding-box XY center offset {offset:.3f}m within {spec.max_center_offset_xy_m:.3f}m."
                    if ok
                    else f"Bounding-box XY center offset {offset:.3f}m exceeds {spec.max_center_offset_xy_m:.3f}m."
                ),
                actual=round(offset, 4),
                expected=f"<= {spec.max_center_offset_xy_m}",
            )
        )

    # 6. Non-manifold edges
    nm_ok = metrics.non_manifold_edges <= spec.max_non_manifold_edges
    checks.append(
        CheckResult(
            code="non_manifold_edges",
            status="PASS" if nm_ok else "FAIL",
            message=(
                f"Non-manifold edges: {metrics.non_manifold_edges} (limit {spec.max_non_manifold_edges})."
                if nm_ok
                else f"Found {metrics.non_manifold_edges} non-manifold edge(s) (limit {spec.max_non_manifold_edges})."
            ),
            actual=metrics.non_manifold_edges,
            expected=f"<= {spec.max_non_manifold_edges}",
        )
    )

    # 7. Degenerate / zero-area faces
    za_ok = metrics.zero_area_faces <= spec.max_zero_area_faces
    checks.append(
        CheckResult(
            code="zero_area_faces",
            status="PASS" if za_ok else "FAIL",
            message=(
                f"Zero-area faces: {metrics.zero_area_faces} (limit {spec.max_zero_area_faces})."
                if za_ok
                else f"Found {metrics.zero_area_faces} degenerate zero-area face(s) (limit {spec.max_zero_area_faces})."
            ),
            actual=metrics.zero_area_faces,
            expected=f"<= {spec.max_zero_area_faces}",
        )
    )

    # 8. Optional boundary edges limit
    if spec.max_boundary_edges is not None:
        bnd_ok = metrics.boundary_edges <= spec.max_boundary_edges
        checks.append(
            CheckResult(
                code="boundary_edges",
                status="PASS" if bnd_ok else "WARN",
                message=(
                    f"Boundary edges: {metrics.boundary_edges} (limit {spec.max_boundary_edges})."
                    if bnd_ok
                    else f"Open boundary edges {metrics.boundary_edges} exceed limit {spec.max_boundary_edges}."
                ),
                actual=metrics.boundary_edges,
                expected=f"<= {spec.max_boundary_edges}",
            )
        )

    # 9. Optional disconnected shells limit
    if spec.max_shells is not None:
        sh_ok = metrics.disconnected_shells <= spec.max_shells
        checks.append(
            CheckResult(
                code="disconnected_shells",
                status="PASS" if sh_ok else "WARN",
                message=(
                    f"Disconnected shells: {metrics.disconnected_shells} (limit {spec.max_shells})."
                    if sh_ok
                    else f"Found {metrics.disconnected_shells} disconnected shells (limit {spec.max_shells}); check for floating fragments."
                ),
                actual=metrics.disconnected_shells,
                expected=f"<= {spec.max_shells}",
            )
        )

    # 10. UV map check
    if spec.require_uvs:
        uv_ok = metrics.uv_layer_count >= 1
        checks.append(
            CheckResult(
                code="uv_layers",
                status="PASS" if uv_ok else "FAIL",
                message=(
                    f"Found {metrics.uv_layer_count} UV layer(s)."
                    if uv_ok
                    else "Missing UV layer on mesh."
                ),
                actual=metrics.uv_layer_count,
                expected=">= 1",
            )
        )

    if spec.require_uvs_in_unit_square:
        uv_range_ok = metrics.uvs_out_of_unit_square == 0
        checks.append(
            CheckResult(
                code="uv_unit_square",
                status="PASS" if uv_range_ok else "WARN",
                message=(
                    "All UV coordinates fall within [0, 1]."
                    if uv_range_ok
                    else f"{metrics.uvs_out_of_unit_square} UV loop(s) lie outside [0, 1]."
                ),
                actual=metrics.uvs_out_of_unit_square,
                expected="0",
            )
        )

    # 11. Material slots & assignments
    if metrics.unassigned_material_slots > 0:
        checks.append(
            CheckResult(
                code="material_assignment",
                status="WARN",
                message=f"{metrics.unassigned_material_slots} empty/unassigned material slot(s) detected.",
                actual=metrics.unassigned_material_slots,
                expected="0",
            )
        )
    else:
        checks.append(
            CheckResult(
                code="material_assignment",
                status="PASS",
                message=f"All {metrics.material_slots} material slot(s) assigned.",
                actual=metrics.unassigned_material_slots,
                expected="0",
            )
        )

    if spec.max_materials is not None and metrics.material_slots > spec.max_materials:
        checks.append(
            CheckResult(
                code="material_budget",
                status="WARN",
                message=f"Material count {metrics.material_slots} exceeds recommended limit {spec.max_materials}.",
                actual=metrics.material_slots,
                expected=f"<= {spec.max_materials}",
            )
        )

    if any(c.status == "FAIL" for c in checks):
        overall = "FAIL"
    elif any(c.status == "WARN" for c in checks):
        overall = "WARN"
    else:
        overall = "PASS"

    return ValidationReport(status=overall, metrics=metrics, spec=spec, checks=checks)


def render_markdown_report(report: ValidationReport, sheet_filename: str | None = None) -> str:
    """Format a ValidationReport as clean, scannable Markdown."""
    m = report.metrics
    dx, dy, dz = m.dimensions_m
    lines = [
        f"# 3D Asset QA Report — `{m.asset_name}`",
        "",
        f"**Overall Status:** `{report.status}`",
        "",
    ]

    if sheet_filename:
        lines.extend([f"![Eight-view review sheet]({sheet_filename})", ""])

    lines.extend(
        [
            "## Geometry Summary",
            "",
            "| Metric | Value |",
            "| --- | --- |",
            f"| Mesh Objects | `{m.mesh_objects}` |",
            f"| Triangles | `{m.triangles:,}` (budget: `{report.spec.max_tris:,}`) |",
            f"| Vertices | `{m.vertices:,}` |",
            f"| Disconnected Shells | `{m.disconnected_shells}` |",
            f"| Boundary Edges | `{m.boundary_edges}` |",
            f"| Non-Manifold Edges | `{m.non_manifold_edges}` |",
            f"| Zero-Area Faces | `{m.zero_area_faces}` |",
            f"| Dimensions (W × D × H) | `{dx:.3f}m × {dy:.3f}m × {dz:.3f}m` |",
            f"| Base Z (`bbox_min.z`) | `{m.bbox_min[2]:+.4f}m` |",
            f"| UV Layers / Out-of-Range Loops | `{m.uv_layer_count}` / `{m.uvs_out_of_unit_square}` |",
            f"| Materials (Unassigned) | `{m.material_slots}` (`{m.unassigned_material_slots}`) |",
            "",
            "## Validation Checks",
            "",
            "| Status | Check | Actual | Expected | Details |",
            "| --- | --- | --- | --- | --- |",
        ]
    )

    for c in report.checks:
        lines.append(f"| `{c.status}` | `{c.code}` | `{c.actual}` | `{c.expected}` | {c.message} |")

    lines.append("")
    return "\n".join(lines)
