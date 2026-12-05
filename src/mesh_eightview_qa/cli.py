"""Command-line interface for `mesh-eightview-qa`."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .models import MeshMetrics, ValidationSpec
from .sheet import compose_eight_view_sheet
from .validator import evaluate_metrics, render_markdown_report

BLENDER_CANDIDATES = (
    r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 5.0\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 4.4\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 4.3\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe",
    "/Applications/Blender.app/Contents/MacOS/Blender",
    "/usr/bin/blender",
    "/usr/local/bin/blender",
)


def find_blender(explicit_path: str | None = None) -> str:
    """Locate a Blender executable via flag, env var, PATH, or standard install paths."""
    if explicit_path:
        if os.path.exists(explicit_path):
            return explicit_path
        raise FileNotFoundError(f"Blender executable not found at: {explicit_path}")

    env_path = os.environ.get("BLENDER_BIN")
    if env_path and os.path.exists(env_path):
        return env_path

    which_path = shutil.which("blender")
    if which_path:
        return which_path

    for candidate in BLENDER_CANDIDATES:
        if os.path.exists(candidate):
            return candidate

    raise FileNotFoundError(
        "Could not find Blender. Pass --blender /path/to/blender or set BLENDER_BIN."
    )


def spec_from_args(args: argparse.Namespace) -> ValidationSpec:
    return ValidationSpec(
        max_tris=args.max_tris,
        min_height_m=args.min_height,
        max_height_m=args.max_height,
        max_shells=args.max_shells,
        max_non_manifold_edges=args.max_non_manifold,
        max_zero_area_faces=args.max_zero_area,
        max_boundary_edges=args.max_boundary,
        require_grounded=not args.allow_ungrounded,
        ground_tolerance_m=args.ground_tolerance,
        max_center_offset_xy_m=args.max_center_offset,
        require_uvs=not args.allow_missing_uvs,
        require_uvs_in_unit_square=args.strict_uv_bounds,
        max_materials=args.max_materials,
    )


def add_spec_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--max-tris", type=int, default=12000, help="Maximum triangle budget (default: 12000)")
    parser.add_argument("--min-height", type=float, default=None, help="Minimum asset height in meters")
    parser.add_argument("--max-height", type=float, default=None, help="Maximum asset height in meters")
    parser.add_argument("--max-shells", type=int, default=None, help="Warn if disconnected shells exceed this count")
    parser.add_argument("--max-non-manifold", type=int, default=0, help="Maximum non-manifold edges (default: 0)")
    parser.add_argument("--max-zero-area", type=int, default=0, help="Maximum degenerate zero-area faces (default: 0)")
    parser.add_argument("--max-boundary", type=int, default=None, help="Optional open boundary edge warning threshold")
    parser.add_argument("--allow-ungrounded", action="store_true", help="Skip z = 0 grounded pivot check")
    parser.add_argument("--ground-tolerance", type=float, default=0.02, help="Grounded z tolerance in meters (default: 0.02)")
    parser.add_argument("--max-center-offset", type=float, default=0.15, help="Max XY center offset warning in meters")
    parser.add_argument("--allow-missing-uvs", action="store_true", help="Allow meshes without UV layers")
    parser.add_argument("--strict-uv-bounds", action="store_true", help="Warn on UVs outside [0, 1]")
    parser.add_argument("--max-materials", type=int, default=4, help="Recommended maximum material slots (default: 4)")
    parser.add_argument("--strict", action="store_true", help="Treat WARN status as non-zero exit code")


def cmd_inspect(args: argparse.Namespace) -> int:
    mesh_path = Path(args.mesh).resolve()
    if not mesh_path.exists():
        print(f"Error: mesh file not found: {mesh_path}", file=sys.stderr)
        return 1

    blender_bin = find_blender(args.blender)
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    worker_script = Path(__file__).with_name("blender_worker.py")

    with tempfile.TemporaryDirectory(prefix="mesh_eightview_qa_") as tmp_dir:
        cmd = [
            blender_bin,
            "-b",
            "--factory-startup",
            "--python",
            str(worker_script),
            "--",
            str(mesh_path),
            tmp_dir,
            str(args.tile_size),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        worker_json = Path(tmp_dir) / "worker_output.json"
        if res.returncode != 0 or not worker_json.exists():
            print("Blender worker failed:", file=sys.stderr)
            print(res.stdout, file=sys.stderr)
            print(res.stderr, file=sys.stderr)
            return 1

        payload = json.loads(worker_json.read_text(encoding="utf-8"))
        metrics_data = dict(payload["metrics"])
        metrics_data["source_path"] = Path(args.mesh).as_posix()
        metrics = MeshMetrics.from_dict(metrics_data)
        spec = spec_from_args(args)
        report = evaluate_metrics(metrics, spec)

        sheet_name = args.sheet_name or f"eight_view_{metrics.asset_name}.png"
        sheet_path = out_dir / sheet_name
        compose_eight_view_sheet(
            renders=payload["renders"],
            report=report,
            output_path=sheet_path,
            tile_size=args.tile_size,
        )

        json_path = out_dir / "validation.json"
        md_path = out_dir / "VALIDATION.md"
        json_path.write_text(json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8")
        md_path.write_text(render_markdown_report(report, sheet_filename=sheet_name), encoding="utf-8")

    print(f"[{report.status}] {metrics.asset_name}: {metrics.triangles:,} tris | {metrics.disconnected_shells} shells | {metrics.non_manifold_edges} non-manifold")
    print(f"  Sheet:  {sheet_path}")
    print(f"  JSON:   {json_path}")
    print(f"  Report: {md_path}")

    if report.status == "FAIL" or (args.strict and report.status == "WARN"):
        return 2
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    input_path = Path(args.metrics_json).resolve()
    raw = json.loads(input_path.read_text(encoding="utf-8"))
    metrics_dict = raw["metrics"] if "metrics" in raw else raw
    metrics = MeshMetrics.from_dict(metrics_dict)
    spec = spec_from_args(args)
    report = evaluate_metrics(metrics, spec)

    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(render_markdown_report(report))

    if report.status == "FAIL" or (args.strict and report.status == "WARN"):
        return 2
    return 0


def cmd_sample(args: argparse.Namespace) -> int:
    blender_bin = find_blender(args.blender)
    gen_script = Path(__file__).with_name("sample_generator.py")
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        blender_bin,
        "-b",
        "--factory-startup",
        "--python",
        str(gen_script),
        "--",
        str(out_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not out_path.exists():
        print("Sample generation failed:", file=sys.stderr)
        print(res.stdout, file=sys.stderr)
        print(res.stderr, file=sys.stderr)
        return 1
    print(f"Generated procedural sample mesh: {out_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mesh-eightview-qa",
        description="Headless Blender 8-view contact sheet renderer and geometry validator for 3D assets.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="Inspect a 3D mesh in headless Blender and render an 8-view QA sheet")
    p_inspect.add_argument("mesh", help="Path to .glb, .gltf, .fbx, .obj, or .blend asset")
    p_inspect.add_argument("-o", "--out", default="qa_out", help="Output directory (default: qa_out)")
    p_inspect.add_argument("--blender", default=None, help="Explicit path to Blender binary")
    p_inspect.add_argument("--tile-size", type=int, default=512, help="Per-view square render size in px (default: 512)")
    p_inspect.add_argument("--sheet-name", default=None, help="Custom filename for the 8-view PNG")
    add_spec_flags(p_inspect)
    p_inspect.set_defaults(func=cmd_inspect)

    p_eval = sub.add_parser("evaluate", help="Evaluate pre-extracted metrics JSON against budget flags (no Blender required)")
    p_eval.add_argument("metrics_json", help="Path to validation.json or raw metrics JSON")
    p_eval.add_argument("--json", action="store_true", help="Print JSON output instead of Markdown")
    add_spec_flags(p_eval)
    p_eval.set_defaults(func=cmd_evaluate)

    p_sample = sub.add_parser("sample", help="Generate a clean procedural CC0 stone lantern .glb for self-testing")
    p_sample.add_argument("-o", "--out", default="examples/sample_lantern.glb", help="Output .glb path")
    p_sample.add_argument("--blender", default=None, help="Explicit path to Blender binary")
    p_sample.set_defaults(func=cmd_sample)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
