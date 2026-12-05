# 3D Asset QA Report — `sample_lantern`

**Overall Status:** `PASS`

![Eight-view review sheet](eight_view_sample.png)

## Geometry Summary

| Metric | Value |
| --- | --- |
| Mesh Objects | `1` |
| Triangles | `860` (budget: `6,000`) |
| Vertices | `1,704` |
| Disconnected Shells | `12` |
| Boundary Edges | `0` |
| Non-Manifold Edges | `0` |
| Zero-Area Faces | `0` |
| Dimensions (W × D × H) | `0.720m × 0.720m × 1.795m` |
| Base Z (`bbox_min.z`) | `+0.0000m` |
| UV Layers / Out-of-Range Loops | `1` / `0` |
| Materials (Unassigned) | `3` (`0`) |

## Validation Checks

| Status | Check | Actual | Expected | Details |
| --- | --- | --- | --- | --- |
| `PASS` | `mesh_non_empty` | `860` | `> 0` | Loaded 1 mesh object(s) with 860 triangles. |
| `PASS` | `triangle_budget` | `860` | `<= 6000` | Triangle count 860 / 6,000 within budget. |
| `PASS` | `height_bounds` | `1.795` | `[1.50m, 2.00m]` | Height 1.795m within [1.50m, 2.00m]. |
| `PASS` | `grounded_origin` | `0.0` | `|z| <= 0.02` | Base rests at z = +0.0000m (tolerance ±0.020m). |
| `PASS` | `xy_centering` | `0.0` | `<= 0.15` | Bounding-box XY center offset 0.000m within 0.150m. |
| `PASS` | `non_manifold_edges` | `0` | `<= 0` | Non-manifold edges: 0 (limit 0). |
| `PASS` | `zero_area_faces` | `0` | `<= 0` | Zero-area faces: 0 (limit 0). |
| `PASS` | `uv_layers` | `1` | `>= 1` | Found 1 UV layer(s). |
| `PASS` | `material_assignment` | `0` | `0` | All 3 material slot(s) assigned. |
