"""Headless Blender 8-view contact sheet renderer and 3D geometry validator."""

from .models import CheckResult, MeshMetrics, ValidationReport, ValidationSpec
from .validator import evaluate_metrics, render_markdown_report

__all__ = [
    "CheckResult",
    "MeshMetrics",
    "ValidationReport",
    "ValidationSpec",
    "evaluate_metrics",
    "render_markdown_report",
]
__version__ = "0.1.0"
