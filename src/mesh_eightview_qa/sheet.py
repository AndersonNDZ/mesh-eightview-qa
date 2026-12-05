"""Compose an 8-view 3D asset QA contact sheet with Pillow."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping

from PIL import Image, ImageDraw, ImageFont

from .models import ValidationReport

VIEW_SLOTS: tuple[tuple[str, str], ...] = (
    ("front", "1. FRONT (ORTHO)"),
    ("back", "2. BACK (ORTHO)"),
    ("left", "3. LEFT (ORTHO)"),
    ("right", "4. RIGHT (ORTHO)"),
    ("top", "5. TOP (ORTHO)"),
    ("persp", "6. PERSPECTIVE 3/4"),
    ("game_front", "7. GAMECAM FRONT (1m GRID)"),
    ("game_back", "8. GAMECAM BACK (1m GRID)"),
)

INSET_KEYS: dict[str, tuple[str, str]] = {
    "game_front": ("game_front_far", "FAR ZOOM"),
    "game_back": ("game_back_far", "FAR ZOOM"),
}

STATUS_COLORS: dict[str, tuple[int, int, int]] = {
    "PASS": (62, 198, 128),
    "WARN": (236, 179, 64),
    "FAIL": (235, 87, 87),
}


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        ["consolab.ttf", "DejaVuSansMono-Bold.ttf", "segoeuib.ttf", "arialbd.ttf"]
        if bold
        else ["consola.ttf", "DejaVuSansMono.ttf", "segoeui.ttf", "arial.ttf"]
    )
    search_dirs = [
        r"C:\Windows\Fonts",
        "/usr/share/fonts/truetype/dejavu",
        "/usr/share/fonts/truetype/liberation",
        "/System/Library/Fonts",
    ]
    for folder in search_dirs:
        for name in candidates:
            path = os.path.join(folder, name)
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, size)
                except OSError:
                    continue
    return ImageFont.load_default()


def compose_eight_view_sheet(
    renders: Mapping[str, str | Path],
    report: ValidationReport,
    output_path: str | Path,
    tile_size: int = 512,
) -> Path:
    """Composite up to 8 renders (plus optional far-zoom insets) into a single QA sheet."""
    cols, rows = 4, 2
    gap = 10
    label_h = 28
    header_h = 56
    pad = 14

    cell_w = tile_size
    cell_h = tile_size + label_h
    sheet_w = pad * 2 + cols * cell_w + (cols - 1) * gap
    sheet_h = header_h + pad + rows * cell_h + (rows - 1) * gap + pad

    canvas = Image.new("RGB", (sheet_w, sheet_h), (18, 21, 29))
    draw = ImageDraw.Draw(canvas)

    f_title = _load_font(20, bold=True)
    f_meta = _load_font(15, bold=False)
    f_label = _load_font(14, bold=True)
    f_inset = _load_font(11, bold=True)

    # Top header bar
    draw.rectangle([0, 0, sheet_w, header_h], fill=(24, 29, 40))
    draw.line([0, header_h - 1, sheet_w, header_h - 1], fill=(48, 56, 74), width=1)

    status_color = STATUS_COLORS.get(report.status, (180, 190, 205))
    badge_x0, badge_y0, badge_x1, badge_y1 = pad, 13, pad + 82, 43
    draw.rounded_rectangle([badge_x0, badge_y0, badge_x1, badge_y1], radius=6, fill=status_color)
    draw.text((badge_x0 + 18, badge_y0 + 7), report.status, font=f_label, fill=(14, 17, 24))

    m = report.metrics
    dx, dy, dz = m.dimensions_m
    header_text = (
        f"{m.asset_name.upper()}  |  "
        f"{m.triangles:,}/{report.spec.max_tris:,} TRIS  ·  "
        f"{m.disconnected_shells} SHELLS  ·  "
        f"{m.non_manifold_edges} NM  ·  "
        f"{m.boundary_edges} BND  ·  "
        f"{dx:.2f}×{dy:.2f}×{dz:.2f}m"
    )
    draw.text((badge_x1 + 14, 17), header_text, font=f_title, fill=(238, 241, 246))

    # Draw 2x4 tiles
    for idx, (key, title) in enumerate(VIEW_SLOTS):
        r = idx // cols
        c = idx % cols
        x0 = pad + c * (cell_w + gap)
        y0 = header_h + pad + r * (cell_h + gap)

        # Label bar
        draw.rectangle([x0, y0, x0 + cell_w, y0 + label_h], fill=(28, 34, 46))
        draw.text((x0 + 10, y0 + 6), title, font=f_label, fill=(214, 221, 234))

        img_y0 = y0 + label_h
        img_path = renders.get(key)
        if img_path and Path(img_path).exists():
            tile = Image.open(img_path).convert("RGB")
            if tile.size != (tile_size, tile_size):
                tile = tile.resize((tile_size, tile_size), Image.Resampling.LANCZOS)
            canvas.paste(tile, (x0, img_y0))
        else:
            draw.rectangle([x0, img_y0, x0 + cell_w, img_y0 + tile_size], fill=(34, 38, 48))
            draw.text((x0 + 18, img_y0 + tile_size // 2 - 8), "MISSING RENDER", font=f_meta, fill=(150, 160, 175))

        # Optional far-zoom inset in bottom-right of GameCam tiles
        if key in INSET_KEYS:
            inset_key, inset_label = INSET_KEYS[key]
            inset_path = renders.get(inset_key)
            if inset_path and Path(inset_path).exists():
                inset_size = max(96, int(tile_size * 0.34))
                inset_img = Image.open(inset_path).convert("RGB").resize(
                    (inset_size, inset_size), Image.Resampling.LANCZOS
                )
                ix0 = x0 + cell_w - inset_size - 10
                iy0 = img_y0 + tile_size - inset_size - 10
                canvas.paste(inset_img, (ix0, iy0))
                draw.rectangle(
                    [ix0, iy0, ix0 + inset_size, iy0 + inset_size],
                    outline=(236, 198, 92),
                    width=2,
                )
                draw.rectangle([ix0 + 2, iy0 + 2, ix0 + 74, iy0 + 18], fill=(20, 24, 32))
                draw.text((ix0 + 6, iy0 + 4), inset_label, font=f_inset, fill=(236, 198, 92))

        draw.rectangle([x0, y0, x0 + cell_w, y0 + cell_h], outline=(46, 54, 70), width=1)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, "PNG", optimize=True)
    return out
