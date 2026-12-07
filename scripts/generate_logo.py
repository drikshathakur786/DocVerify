"""Render high-resolution anti-aliased PNG of the DocVerify logo mark."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw


def build_logo_png(out_path: Path, size: int = 256) -> None:
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded squircle base (#14532D deep forest emerald)
    pad = int(0.05 * s)
    r = int(0.22 * s)
    draw.rounded_rectangle(
        (pad, pad, s - pad, s - pad),
        radius=r,
        fill=(20, 83, 45, 255),
        outline=(255, 255, 255, 45),
        width=2 * scale,
    )

    # Folded document (#F7F5F0 warm ivory)
    doc_l, doc_t, doc_r, doc_b = int(0.27 * s), int(0.19 * s), int(0.70 * s), int(0.76 * s)
    fold = int(0.14 * s)
    poly = [
        (doc_l, doc_t),
        (doc_r - fold, doc_t),
        (doc_r, doc_t + fold),
        (doc_r, doc_b),
        (doc_l, doc_b),
    ]
    draw.polygon(poly, fill=(247, 245, 240, 255))
    # Corner fold shadow
    draw.polygon(
        [(doc_r - fold, doc_t), (doc_r, doc_t + fold), (doc_r - fold, doc_t + fold)],
        fill=(214, 211, 205, 255),
    )

    # Clause bars
    bar_l = int(0.35 * s)
    bar_h = int(0.036 * s)
    draw.rounded_rectangle(
        (bar_l, int(0.39 * s), int(0.62 * s), int(0.39 * s) + bar_h),
        radius=bar_h // 2,
        fill=(24, 24, 27, 210),
    )
    draw.rounded_rectangle(
        (bar_l, int(0.48 * s), int(0.55 * s), int(0.48 * s) + bar_h),
        radius=bar_h // 2,
        fill=(24, 24, 27, 100),
    )
    draw.rounded_rectangle(
        (bar_l, int(0.57 * s), int(0.50 * s), int(0.57 * s) + bar_h),
        radius=bar_h // 2,
        fill=(24, 24, 27, 100),
    )

    # Verification seal badge (outer ring #0B2E1A + amber-gold seal #D97706)
    cx, cy = int(0.69 * s), int(0.68 * s)
    outer_r = int(0.175 * s)
    inner_r = int(0.145 * s)
    draw.ellipse((cx - outer_r, cy - outer_r, cx + outer_r, cy + outer_r), fill=(11, 46, 26, 255))
    draw.ellipse((cx - inner_r, cy - inner_r, cx + inner_r, cy + inner_r), fill=(217, 119, 6, 255))

    # Crisp checkmark inside seal
    pts = [
        (cx - int(0.062 * s), cy + int(0.002 * s)),
        (cx - int(0.018 * s), cy + int(0.045 * s)),
        (cx + int(0.068 * s), cy - int(0.045 * s)),
    ]
    draw.line(pts, fill=(255, 251, 235, 255), width=int(0.034 * s), joint="curve")

    final = img.resize((size, size), Image.Resampling.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    final.save(out_path, format="PNG")


if __name__ == "__main__":
    build_logo_png(Path("docs/assets/docverify_logo.png"), size=256)
    print("Saved docs/assets/docverify_logo.png")
