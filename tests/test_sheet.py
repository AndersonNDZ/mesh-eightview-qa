"""Unit tests for the Pillow 8-view contact sheet compositor."""

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from mesh_eightview_qa.models import MeshMetrics, ValidationSpec
from mesh_eightview_qa.sheet import VIEW_SLOTS, compose_eight_view_sheet
from mesh_eightview_qa.validator import evaluate_metrics


class TestSheetCompositor(unittest.TestCase):
    def test_composites_all_eight_views_with_insets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            renders: dict[str, Path] = {}
            palette = [
                (80, 110, 140),
                (90, 120, 110),
                (120, 95, 110),
                (100, 105, 130),
                (95, 115, 95),
                (115, 105, 90),
                (70, 125, 65),
                (65, 118, 60),
            ]
            for (key, _), color in zip(VIEW_SLOTS, palette):
                p = tmp_dir / f"{key}.png"
                Image.new("RGB", (256, 256), color).save(p)
                renders[key] = p

            for extra in ("game_front_far", "game_back_far"):
                p = tmp_dir / f"{extra}.png"
                Image.new("RGB", (256, 256), (55, 100, 50)).save(p)
                renders[extra] = p

            metrics = MeshMetrics(
                asset_name="test_prop",
                source_path="test_prop.glb",
                mesh_objects=1,
                triangles=1200,
                vertices=700,
                faces=600,
                disconnected_shells=1,
                boundary_edges=0,
                non_manifold_edges=0,
                zero_area_faces=0,
                bbox_min=(-0.5, -0.5, 0.0),
                bbox_max=(0.5, 0.5, 1.0),
                dimensions_m=(1.0, 1.0, 1.0),
                center_xy_m=(0.0, 0.0),
                uv_layer_count=1,
                uvs_out_of_unit_square=0,
                material_slots=1,
                unassigned_material_slots=0,
            )
            report = evaluate_metrics(metrics, ValidationSpec(max_tris=5000))
            out_path = tmp_dir / "sheet.png"

            result = compose_eight_view_sheet(renders, report, out_path, tile_size=256)
            self.assertTrue(result.exists())
            with Image.open(result) as im:
                # 4 cols * 256 + 3 * 10 gap + 2 * 14 pad = 1082
                self.assertEqual(im.width, 1082)
                self.assertGreater(im.height, 600)

    def test_handles_missing_renders_gracefully(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            metrics = MeshMetrics(
                asset_name="partial",
                source_path="partial.glb",
                mesh_objects=1,
                triangles=500,
                vertices=300,
                faces=250,
                disconnected_shells=1,
                boundary_edges=0,
                non_manifold_edges=1,
                zero_area_faces=0,
                bbox_min=(-0.2, -0.2, 0.0),
                bbox_max=(0.2, 0.2, 0.5),
                dimensions_m=(0.4, 0.4, 0.5),
                center_xy_m=(0.0, 0.0),
                uv_layer_count=1,
                uvs_out_of_unit_square=0,
                material_slots=1,
                unassigned_material_slots=0,
            )
            report = evaluate_metrics(metrics, ValidationSpec())
            out_path = tmp_dir / "partial_sheet.png"
            compose_eight_view_sheet({}, report, out_path, tile_size=128)
            self.assertTrue(out_path.exists())


if __name__ == "__main__":
    unittest.main()
