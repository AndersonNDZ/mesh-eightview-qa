# mesh-eightview-qa

[![CI](https://github.com/AndersonNDZ/mesh-eightview-qa/actions/workflows/ci.yml/badge.svg)](https://github.com/AndersonNDZ/mesh-eightview-qa/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](pyproject.toml)

**Headless Blender 8-view contact sheet renderer and deterministic 3D geometry validator** built for indie game developers, CI pipelines, and multimodal coding-agent QA loops.

AI 3D generators (Tripo3D, Meshy, Hunyuan3D, Rodin) and procedural scripts often look great from a single preview angle — then break in-engine with blown triangle budgets, floating debris shells, ungrounded pivots, non-manifold holes, or unreadable silhouettes at game-camera distance. `mesh-eightview-qa` catches both **numerical topology defects** and **visual silhouette defects** in one CLI command.

![Eight-view QA contact sheet rendered by Blender 5.2](examples/eight_view_sample.png)

## What It Produces

Given any `.glb`, `.gltf`, `.fbx`, `.obj`, or `.blend` asset, `mesh-eightview-qa inspect` outputs:

1. **Eight-View Review Sheet (`eight_view_<name>.png`)**
   - `1–4`: Orthographic Front, Back, Left, Right
   - `5`: Orthographic Top
   - `6`: 3/4 Perspective
   - `7–8`: 35° Isometric **GameCam Front & Back** on a 1 m tiled reference floor, each with a **Far Zoom** inset so you can judge silhouette readability at actual play zoom.
   - Status header (`PASS` / `WARN` / `FAIL`) with live geometry telemetry.
2. **Structured Metrics & Rule Evaluation (`validation.json`)**
   - Triangle budget, bounding-box dimensions (meters), grounded pivot (`bbox_min.z ≈ 0`), XY centering, glTF-seam-aware topological shells, boundary & non-manifold edges, zero-area faces, UV layers, and material slot checks.
   - Deterministic exit code (`0` pass, `2` fail; `--strict` fails on warnings) ready for CI and coding agents.
3. **Markdown QA Report (`VALIDATION.md`)**
   - Ready to drop into PR comments, asset review hubs, or multimodal LLM critiques.

## Quick Start

### Requirements
- Python **3.10+** (`Pillow` is the only dependency — nothing needs to be installed inside Blender's bundled Python)
- **Blender 4.2+ / 5.x** (only required for `inspect` and `sample`; `evaluate` runs anywhere without Blender)

### Install

```bash
git clone https://github.com/AndersonNDZ/mesh-eightview-qa.git
cd mesh-eightview-qa
pip install -e .
```

### Generate & Inspect the Built-In Sample Mesh

```bash
# 1. Generate a procedural CC0 stone lantern sample (.glb)
mesh-eightview-qa sample --out examples/sample_lantern.glb

# 2. Run headless Blender geometry QA + 8-view sheet render
mesh-eightview-qa inspect examples/sample_lantern.glb \
  --out examples \
  --sheet-name eight_view_sample.png \
  --max-tris 6000 \
  --min-height 1.5 \
  --max-height 2.0
```

### Inspect Any Game Asset

```bash
mesh-eightview-qa inspect path/to/character.glb \
  --out qa_review \
  --max-tris 10500 \
  --min-height 1.0 \
  --max-height 1.6 \
  --max-shells 20 \
  --max-non-manifold 0 \
  --strict
```

### Re-Evaluate JSON Metrics Without Blender (CI Mode)

```bash
mesh-eightview-qa evaluate examples/validation.json --max-tris 6000 --json
```

## Designed for Coding Agents & Multimodal QA Loops

Because `mesh-eightview-qa` emits **both** deterministic JSON metrics (`validation.json`) and a single standardized visual sheet (`eight_view.png`), coding agents (Grok Build, Claude Code, Codex, Gemini) can run closed-loop 3D refinement autonomously:

```text
Generate / Edit Mesh -> mesh-eightview-qa inspect -> Check exit code + validation.json
                                                  -> Visually inspect eight_view.png
                                                  -> Fix geometry / scale / materials -> Repeat
```

### Why Topological Welding Matters on `.glb` / `.gltf`
glTF exports split vertex buffers along hard normals and UV seams by specification. Running naive `bmesh` shell/boundary checks directly on an imported `.glb` falsely reports hundreds of "disconnected shells" and "open boundary edges". `mesh-eightview-qa` preserves the raw vertex count for GPU budget reporting while welding coincident seam vertices (`1e-4 m`) before counting true topological shells, open boundaries, and non-manifold edges.

## Sample Output

- [`examples/eight_view_sample.png`](examples/eight_view_sample.png) — rendered directly via headless Blender 5.2
- [`examples/VALIDATION.md`](examples/VALIDATION.md) — generated Markdown QA report
- [`examples/validation.json`](examples/validation.json) — machine-readable schema

## Architecture

```text
src/mesh_eightview_qa/
├── models.py            # ValidationSpec, MeshMetrics, CheckResult, ValidationReport
├── validator.py         # Pure deterministic rule engine + Markdown report builder (no bpy)
├── sheet.py             # Pillow 8-view contact sheet compositor + far-zoom insets
├── blender_worker.py    # Headless Blender 4.x/5.x importer, bmesh analyzer & 10-cam renderer
├── sample_generator.py  # Procedural CC0 stone lantern sample generator
└── cli.py               # `inspect`, `evaluate`, and `sample` commands
```

## Development & Tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT — built by [Anderson (@AndersonNDZ)](https://andersonndz.github.io/).
