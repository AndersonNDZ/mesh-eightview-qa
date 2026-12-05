"""Typed data models for 3D geometry metrics, specs, and QA validation reports."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class ValidationSpec:
    """Budget and geometry constraints for a 3D game asset."""

    max_tris: int = 12000
    warn_tris_ratio: float = 0.90
    min_height_m: float | None = None
    max_height_m: float | None = None
    max_shells: int | None = None
    max_non_manifold_edges: int = 0
    max_zero_area_faces: int = 0
    max_boundary_edges: int | None = None
    require_grounded: bool = True
    ground_tolerance_m: float = 0.02
    max_center_offset_xy_m: float | None = 0.15
    require_uvs: bool = True
    require_uvs_in_unit_square: bool = False
    max_materials: int | None = 4

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class MeshMetrics:
    """Raw geometry measurements extracted from a 3D asset in Blender."""

    asset_name: str
    source_path: str
    mesh_objects: int
    triangles: int
    vertices: int
    faces: int
    disconnected_shells: int
    boundary_edges: int
    non_manifold_edges: int
    zero_area_faces: int
    bbox_min: tuple[float, float, float]
    bbox_max: tuple[float, float, float]
    dimensions_m: tuple[float, float, float]
    center_xy_m: tuple[float, float]
    uv_layer_count: int
    uvs_out_of_unit_square: int
    material_slots: int
    unassigned_material_slots: int
    blender_version: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MeshMetrics":
        return cls(
            asset_name=str(data["asset_name"]),
            source_path=str(data.get("source_path", "")),
            mesh_objects=int(data["mesh_objects"]),
            triangles=int(data["triangles"]),
            vertices=int(data["vertices"]),
            faces=int(data["faces"]),
            disconnected_shells=int(data["disconnected_shells"]),
            boundary_edges=int(data["boundary_edges"]),
            non_manifold_edges=int(data["non_manifold_edges"]),
            zero_area_faces=int(data["zero_area_faces"]),
            bbox_min=tuple(float(v) for v in data["bbox_min"]),  # type: ignore[arg-type]
            bbox_max=tuple(float(v) for v in data["bbox_max"]),  # type: ignore[arg-type]
            dimensions_m=tuple(float(v) for v in data["dimensions_m"]),  # type: ignore[arg-type]
            center_xy_m=tuple(float(v) for v in data["center_xy_m"]),  # type: ignore[arg-type]
            uv_layer_count=int(data["uv_layer_count"]),
            uvs_out_of_unit_square=int(data["uvs_out_of_unit_square"]),
            material_slots=int(data["material_slots"]),
            unassigned_material_slots=int(data["unassigned_material_slots"]),
            blender_version=str(data.get("blender_version", "")),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CheckResult:
    """Result of a single validation rule."""

    code: str
    status: str  # "PASS" | "WARN" | "FAIL"
    message: str
    actual: Any
    expected: Any

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ValidationReport:
    """Complete evaluation report combining metrics, spec, and rule outcomes."""

    status: str  # "PASS" | "WARN" | "FAIL"
    metrics: MeshMetrics
    spec: ValidationSpec
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.status != "FAIL"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "passed": self.passed,
            "metrics": self.metrics.to_dict(),
            "spec": self.spec.to_dict(),
            "checks": [c.to_dict() for c in self.checks],
        }
