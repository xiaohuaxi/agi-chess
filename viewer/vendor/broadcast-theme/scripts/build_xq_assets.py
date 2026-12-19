#!/usr/bin/env python3
"""Reproducible generator for Xiangqi broadcast-theme visual assets (100% MIT original).

Outputs (written to viewer/vendor/broadcast-theme/ by default):
  1. xq-wood-board.webp (900x1068, exact 9:10.68 Xiangqi board aspect ratio)
     - 100% deterministic MIT original procedural natural solid-wood surface
       (warm pearwood / light-walnut / basswood timber with low-frequency gently
       curved growth rings, subtle heartwood tonal drift, and soft diffuse wood
       fibers — zero straight "brushed metal" veneer streaks).
     - Calibrated matte luminance (mean luma ~0.72–0.74, base #D2B992, gentle
       grain swing ~3.5% p95-p05) with low edge vignette so top/bottom file
       numerals (1-9 / 九-一) remain crisp and legible even on 390px phones.
  2. xq-stage-summary.webp (1080x1440, 3:4)
     - Original MIT dark-studio slate atmosphere for the Xiangqi summary page
       (no Western chess pieces; harmonizes with #101318 + warm bronze-amber
       broadcast palette and post-studio anti-glare dark guidelines).

Usage:
  python3 viewer/vendor/broadcast-theme/scripts/build_xq_assets.py
"""
from __future__ import annotations

import argparse
import hashlib
import math
import pathlib
from PIL import Image, ImageDraw, ImageFilter

DEFAULT_OUT_DIR = pathlib.Path(__file__).resolve().parent.parent


def percentile(sorted_vals: list[float], q: float) -> float:
    idx = int(round((len(sorted_vals) - 1) * q))
    return sorted_vals[max(0, min(len(sorted_vals) - 1, idx))]


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _hash_u32(x: int, y: int, seed: int) -> float:
    """Deterministic float in [-1.0, 1.0] from integer coordinates and seed."""
    n = (x * 374761393 + y * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = (n ^ (n >> 16)) & 0xFFFFFFFF
    return (n / 2147483647.5) - 1.0


def _smooth_noise_field(
    W: int,
    H: int,
    gw: int,
    gh: int,
    seed: int,
) -> list[float]:
    """Build a deterministic smooth 2D float field on (W, H) via bicubic upsampling."""
    vals = [_hash_u32(gx, gy, seed) for gy in range(gh) for gx in range(gw)]
    im = Image.new("F", (gw, gh))
    im.putdata(vals)
    up = im.resize((W, H), Image.Resampling.BICUBIC)
    return list(up.get_flattened_data() if hasattr(up, "get_flattened_data") else up.getdata())


def _tpdf_dither(x: int, y: int) -> float:
    """Deterministic triangular-PDF dither in [-0.75, +0.75] to prevent 8-bit banding."""
    h1 = ((x * 374761393 + y * 668265263) ^ 0x5BF03635) * 1274126177
    h1 = ((h1 ^ (h1 >> 16)) & 0xFFFF) / 65535.0
    h2 = ((x * 2654435761 + y * 2246822519) ^ 0x27D4EB2D) * 668265263
    h2 = ((h2 ^ (h2 >> 16)) & 0xFFFF) / 65535.0
    return (h1 - h2) * 0.75


def build_xq_wood(out_dir: pathlib.Path) -> pathlib.Path:
    """Generate a warm, natural, non-brushed procedural solid-wood Xiangqi board (900x1068)."""
    W, H = 900, 1068  # exact 9 : 10.68 Xiangqi SVG viewBox ratio

    # Multi-scale smooth organic noise fields (pure deterministic Pillow float resampling)
    # Coherent low-frequency domain warp for natural sweeping single-plank timber arches
    warp_lo = _smooth_noise_field(W, H, 4, 5, seed=107)
    warp_md = _smooth_noise_field(W, H, 10, 12, seed=211)
    # Variable growth-year spacing modulation (breaks uniform synthetic ring period)
    ring_var = _smooth_noise_field(W, H, 6, 4, seed=277)
    # Broad single-plank heartwood / sapwood tonal warmth drift
    tone_drift = _smooth_noise_field(W, H, 4, 5, seed=313)
    # Organic fine timber fibers & soft matte wood pores (short, clustered, diffuse — zero metallic brushed lines)
    fiber_mask = _smooth_noise_field(W, H, 16, 20, seed=419)
    fiber_mid = _smooth_noise_field(W, H, 150, 36, seed=421)
    fiber_fine = _smooth_noise_field(W, H, 320, 72, seed=463)
    pore_matte = _smooth_noise_field(W, H, 360, 260, seed=523)

    raw_grain = [0.0] * (W * H)
    # Large-trunk rift/tangential cut (pith outside the plank edge): graceful sweeping curves, zero bullseye knots
    pith_x = -0.48
    pith_y = 0.56
    for y in range(H):
        v = y / (H - 1)
        row_off = y * W
        dv = v - pith_y
        # Subtle organic timber grain drift along board length
        axis_shift = 0.026 * math.sin(v * math.pi * 1.10 - 0.30)
        for x in range(W):
            u = x / (W - 1)
            idx = row_off + x
            du = (u - pith_x) + axis_shift

            # Sweeping curved growth rings with variable botanical spacing (~11-13 gentle bands across plank)
            r_cyl = math.hypot(du * 1.05, dv * 0.24)
            r_curved = r_cyl + 0.055 * math.sin(r_cyl * 9.5 + 0.4) + 0.045 * ring_var[idx]
            ring_coord = (
                r_curved * 12.2
                + 0.42 * warp_lo[idx]
                + 0.11 * warp_md[idx]
            )
            # Asymmetric botanical earlywood/latewood profile:
            # wide smooth earlywood + slightly denser warm-amber latewood edge (soft, never harsh stripes)
            frac = ring_coord - math.floor(ring_coord)
            skew_phase = 2.0 * math.pi * (frac + 0.16 * math.sin(2.0 * math.pi * frac))
            latewood = (0.5 - 0.5 * math.cos(skew_phase)) ** 2.15
            # Natural intensity variation between growth years (some rings fainter, some slightly richer)
            ring_strength = 0.72 + 0.28 * math.sin(r_cyl * 7.3 + 1.2 * warp_lo[idx])
            ring_signal = (0.36 - latewood) * ring_strength

            # Soft organic wood fibers & subtle diffuse satin pores (weighted slightly toward latewood)
            f_gate = max(0.0, 0.58 + 0.42 * fiber_mask[idx])
            fibers = (0.62 * fiber_mid[idx] + 0.38 * fiber_fine[idx]) * f_gate

            val = (
                0.52 * ring_signal
                + 0.22 * tone_drift[idx]
                + 0.18 * fibers
                + 0.08 * pore_matte[idx]
            )
            raw_grain[idx] = val

    # Calibrate grain swing cleanly to ~3.6% p95-p05: warm tactile solid wood, completely subordinate to lines & pieces
    s_raw = sorted(raw_grain)
    p05 = percentile(s_raw, 0.05)
    p50 = percentile(s_raw, 0.50)
    p95 = percentile(s_raw, 0.95)
    raw_span = max(p95 - p05, 1e-6)
    target_span = 0.0365
    scale = target_span / raw_span

    # Warm light natural wood base: #D2B992 (210, 185, 146), mean luma ~0.735
    BR, BG, BB = 210.0, 185.0, 146.0
    out_px = []
    lumas = []
    top_band_lumas = []
    bot_band_lumas = []
    cx, cy = (W - 1) / 2.0, (H - 1) / 2.0

    for y in range(H):
        ny = (y - cy) / cy
        row_off = y * W
        for x in range(W):
            nx = (x - cx) / cx
            idx = row_off + x
            v = (raw_grain[idx] - p50) * scale
            g = 0.030 * math.tanh(v / 0.030)

            # Warm organic timber chroma: latewood deepens richer honey-brown rather than flat gray
            dr = g * 255.0 * 0.96
            dg = g * 255.0 * 0.99
            db = g * 255.0 * 1.15

            # Ultra-subtle vignette weighted horizontally; top/bottom coordinate bands stay bright & clean
            r2 = 0.70 * nx * nx + 0.30 * ny * ny
            vig = 1.0 - 0.008 * max(0.0, r2 - 0.60)

            # Minimal 4px outer tabletop bevel shade (outside coordinate numerals)
            edge_d = min(x, W - 1 - x, y, H - 1 - y)
            edge_f = 1.0 - 0.016 * max(0.0, (4.0 - edge_d) / 4.0)

            dith = _tpdf_dither(x, y) * 0.45
            r = max(0, min(246, int(round((BR + dr) * vig * edge_f + dith))))
            gr = max(0, min(246, int(round((BG + dg) * vig * edge_f + dith))))
            b = max(0, min(246, int(round((BB + db) * vig * edge_f + dith))))
            out_px.append((r, gr, b))

            luma = (0.2126 * r + 0.7152 * gr + 0.0722 * b) / 255.0
            if 40 < x < W - 40 and 40 < y < H - 40:
                lumas.append(luma)
            if 20 < x < W - 20 and 8 <= y <= 34:
                top_band_lumas.append(luma)
            if 20 < x < W - 20 and H - 35 <= y <= H - 9:
                bot_band_lumas.append(luma)

    board = Image.new("RGB", (W, H))
    board.putdata(out_px)
    out_path = out_dir / "xq-wood-board.webp"
    board.save(out_path, quality=94, method=6)

    ls = sorted(lumas)
    print(
        f"xq-wood-board.webp: {W}x{H}, {out_path.stat().st_size} bytes, "
        f"mean_luma={sum(ls)/len(ls):.4f}, "
        f"top_band={sum(top_band_lumas)/len(top_band_lumas):.4f}, "
        f"bot_band={sum(bot_band_lumas)/len(bot_band_lumas):.4f}, "
        f"p95-p05={(percentile(ls, 0.95) - percentile(ls, 0.05))*100:.2f}%, "
        f"sha256={sha256_file(out_path)}"
    )
    return out_path


def build_xq_summary_backdrop(out_dir: pathlib.Path) -> pathlib.Path:
    """Generate a restrained, studio-grade Oriental dark slate backdrop (1080x1440)."""
    W, H = 1080, 1440
    px = []
    for y in range(H):
        yn = y / (H - 1)
        vy = (yn - 0.5) * 2.0
        for x in range(W):
            xn = x / (W - 1)
            vx = (xn - 0.5) * 2.0

            # Base studio #101318 (16, 19, 24)
            r, g, b = 16.0, 19.0, 24.0

            # Subtle overhead cool studio key light
            dx_top = (xn - 0.5) / 0.62
            dy_top = (yn + 0.05) / 0.44
            d_top = math.exp(-(dx_top * dx_top + dy_top * dy_top) * 1.35)
            r += 15.0 * d_top
            g += 20.0 * d_top
            b += 28.0 * d_top

            # Warm cinnabar-amber low ambient glow from bottom horizon (Oriental lacquered stage)
            dx_bot = (xn - 0.5) / 0.56
            dy_bot = (yn - 0.96) / 0.28
            d_bot = math.exp(-(dx_bot * dx_bot + dy_bot * dy_bot) * 1.45)
            r += 32.0 * d_bot
            g += 18.0 * d_bot
            b += 10.0 * d_bot

            # Subtle dark plinth reflection band at yn ~ 0.78..1.0
            if yn > 0.78:
                t = min(1.0, (yn - 0.78) / 0.22)
                plinth = math.sin(t * math.pi) * math.exp(-((xn - 0.5) / 0.52) ** 2)
                r += 13.0 * plinth
                g += 9.5 * plinth
                b += 6.5 * plinth

            # Gentle outer edge vignette
            vig = 1.0 - 0.14 * max(0.0, (vx * vx + vy * vy) - 0.65)
            d = _tpdf_dither(x, y)
            r = max(0, min(246, int(round(r * vig + d))))
            g = max(0, min(246, int(round(g * vig + d))))
            b = max(0, min(246, int(round(b * vig + d))))
            px.append((r, g, b))

    bg = Image.new("RGB", (W, H))
    bg.putdata(px)
    bg = bg.convert("RGBA")

    # Ultra-subtle perspective Oriental board grid etched into the bottom plinth (y = 1095..1430)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    horizon_y = 1095
    bottom_y = 1430
    vanish_x = W / 2.0

    # 6 horizontal receding lines
    for i in range(6):
        t = (i / 5.0) ** 1.55
        yy = int(round(horizon_y + (bottom_y - horizon_y) * t))
        half_w = 290 + 360 * t
        alpha = int(round(8 + 20 * math.sin(t * math.pi)))
        draw.line([(vanish_x - half_w, yy), (vanish_x + half_w, yy)], fill=(216, 174, 108, alpha), width=2)

    # 9 vertical perspective lines
    for i in range(-4, 5):
        u = i / 4.0
        x_top = vanish_x + u * 290
        x_bot = vanish_x + u * 650
        alpha = int(round(19 * (1.0 - 0.45 * abs(u))))
        draw.line([(x_top, horizon_y), (x_bot, bottom_y)], fill=(216, 174, 108, alpha), width=2)

    # Subtle palace diagonals in center of bottom plinth
    draw.line([(vanish_x - 72.5, horizon_y), (vanish_x + 162.5, bottom_y)], fill=(216, 174, 108, 20), width=2)
    draw.line([(vanish_x + 72.5, horizon_y), (vanish_x - 162.5, bottom_y)], fill=(216, 174, 108, 20), width=2)

    # Delicate amber-bronze studio horizon rim line fading symmetrically to edges
    for x in range(120, W - 120):
        u = abs(x - vanish_x) / (W / 2.0 - 120)
        a = int(round(34 * max(0.0, math.cos(u * math.pi * 0.5)) ** 2))
        if a > 0:
            draw.point((x, horizon_y), fill=(224, 182, 114, a))
            draw.point((x, horizon_y + 1), fill=(224, 182, 114, a // 2))

    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=0.85))
    bg = Image.alpha_composite(bg, overlay).convert("RGB")
    out_path = out_dir / "xq-stage-summary.webp"
    bg.save(out_path, quality=93, method=6)
    print(
        f"xq-stage-summary.webp: {W}x{H}, {out_path.stat().st_size} bytes, "
        f"sha256={sha256_file(out_path)}"
    )
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Xiangqi broadcast-theme visual assets (MIT original).")
    parser.add_argument(
        "--out-dir",
        type=pathlib.Path,
        default=DEFAULT_OUT_DIR,
        help=f"Output directory (default: {DEFAULT_OUT_DIR})",
    )
    parser.add_argument(
        "--only",
        choices=("all", "wood", "summary"),
        default="all",
        help="Which assets to generate (default: all)",
    )
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    if args.only in ("all", "wood"):
        build_xq_wood(args.out_dir)
    if args.only in ("all", "summary"):
        build_xq_summary_backdrop(args.out_dir)


if __name__ == "__main__":
    main()
