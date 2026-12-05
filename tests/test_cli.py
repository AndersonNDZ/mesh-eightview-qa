"""Unit tests for the CLI commands and exit codes."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from mesh_eightview_qa.cli import find_blender, main


class TestCli(unittest.TestCase):
    def test_evaluate_subcommand_pass_and_fail_exit_codes(self) -> None:
        payload = {
            "asset_name": "crate_lod0",
            "source_path": "crate.glb",
            "mesh_objects": 1,
            "triangles": 1800,
            "vertices": 980,
            "faces": 900,
            "disconnected_shells": 2,
            "boundary_edges": 0,
            "non_manifold_edges": 0,
            "zero_area_faces": 0,
            "bbox_min": [-0.4, -0.4, 0.0],
            "bbox_max": [0.4, 0.4, 0.8],
            "dimensions_m": [0.8, 0.8, 0.8],
            "center_xy_m": [0.0, 0.0],
            "uv_layer_count": 1,
            "uvs_out_of_unit_square": 0,
            "material_slots": 1,
            "unassigned_material_slots": 0,
        }

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "metrics.json"
            p.write_text(json.dumps(payload), encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc_pass = main(["evaluate", str(p), "--max-tris", "3000", "--json"])
            self.assertEqual(rc_pass, 0)
            parsed = json.loads(buf.getvalue())
            self.assertEqual(parsed["status"], "PASS")

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc_fail = main(["evaluate", str(p), "--max-tris", "1000"])
            self.assertEqual(rc_fail, 2)
            self.assertIn("`FAIL`", buf2.getvalue())

    def test_find_blender_explicit_missing_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            find_blender("/nonexistent/path/to/blender")


if __name__ == "__main__":
    unittest.main()
