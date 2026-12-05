"""Unit tests for the pure geometry validation engine and Markdown renderer."""

import unittest

from mesh_eightview_qa.models import MeshMetrics, ValidationSpec
from mesh_eightview_qa.validator import evaluate_metrics, render_markdown_report


def sample_metrics(**overrides) -> MeshMetrics:
    base = dict(
        asset_name="stone_lantern",
        source_path="examples/sample_lantern.glb",
        mesh_objects=1,
        triangles=2400,
        vertices=1350,
        faces=1200,
        disconnected_shells=3,
        boundary_edges=0,
        non_manifold_edges=0,
        zero_area_faces=0,
        bbox_min=(-0.36, -0.36, 0.0),
        bbox_max=(0.36, 0.36, 1.80),
        dimensions_m=(0.72, 0.72, 1.80),
        center_xy_m=(0.0, 0.0),
        uv_layer_count=1,
        uvs_out_of_unit_square=0,
        material_slots=3,
        unassigned_material_slots=0,
        blender_version="5.2.1",
    )
    base.update(overrides)
    return MeshMetrics(**base)


class TestValidator(unittest.TestCase):
    def test_clean_mesh_passes(self) -> None:
        report = evaluate_metrics(sample_metrics(), ValidationSpec(max_tris=5000, min_height_m=1.5, max_height_m=2.0))
        self.assertEqual(report.status, "PASS")
        self.assertTrue(report.passed)

    def test_triangle_budget_warn_and_fail(self) -> None:
        warn_report = evaluate_metrics(sample_metrics(triangles=9500), ValidationSpec(max_tris=10000))
        self.assertEqual(warn_report.status, "WARN")
        self.assertTrue(warn_report.passed)

        fail_report = evaluate_metrics(sample_metrics(triangles=10500), ValidationSpec(max_tris=10000))
        self.assertEqual(fail_report.status, "FAIL")
        self.assertFalse(fail_report.passed)

    def test_non_manifold_and_zero_area_fail(self) -> None:
        report = evaluate_metrics(
            sample_metrics(non_manifold_edges=4, zero_area_faces=2),
            ValidationSpec(),
        )
        self.assertEqual(report.status, "FAIL")
        codes = {c.code: c.status for c in report.checks}
        self.assertEqual(codes["non_manifold_edges"], "FAIL")
        self.assertEqual(codes["zero_area_faces"], "FAIL")

    def test_ungrounded_base_fails_when_required(self) -> None:
        floating = sample_metrics(bbox_min=(-0.3, -0.3, 0.12))
        fail_report = evaluate_metrics(floating, ValidationSpec(require_grounded=True))
        self.assertEqual(fail_report.status, "FAIL")

        ok_report = evaluate_metrics(floating, ValidationSpec(require_grounded=False))
        self.assertEqual(ok_report.status, "PASS")

    def test_height_bounds_check(self) -> None:
        too_tall = sample_metrics(dimensions_m=(0.7, 0.7, 2.8))
        report = evaluate_metrics(too_tall, ValidationSpec(min_height_m=0.8, max_height_m=2.0))
        self.assertEqual(report.status, "FAIL")
        codes = {c.code: c.status for c in report.checks}
        self.assertEqual(codes["height_bounds"], "FAIL")

    def test_missing_uv_fails(self) -> None:
        no_uv = sample_metrics(uv_layer_count=0)
        report = evaluate_metrics(no_uv, ValidationSpec(require_uvs=True))
        self.assertEqual(report.status, "FAIL")

    def test_shell_and_material_warnings(self) -> None:
        messy = sample_metrics(disconnected_shells=25, unassigned_material_slots=1, material_slots=6)
        report = evaluate_metrics(messy, ValidationSpec(max_shells=10, max_materials=4))
        self.assertEqual(report.status, "WARN")
        codes = {c.code: c.status for c in report.checks}
        self.assertEqual(codes["disconnected_shells"], "WARN")
        self.assertEqual(codes["material_assignment"], "WARN")
        self.assertEqual(codes["material_budget"], "WARN")

    def test_markdown_and_json_roundtrip(self) -> None:
        m = sample_metrics()
        restored = MeshMetrics.from_dict(m.to_dict())
        self.assertEqual(restored, m)

        report = evaluate_metrics(m, ValidationSpec(max_tris=5000))
        md = render_markdown_report(report, sheet_filename="eight_view_sample.png")
        self.assertIn("# 3D Asset QA Report — `stone_lantern`", md)
        self.assertIn("![Eight-view review sheet](eight_view_sample.png)", md)
        self.assertIn("`triangle_budget`", md)


if __name__ == "__main__":
    unittest.main()
