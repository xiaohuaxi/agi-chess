#!/usr/bin/env python3
"""Deterministic extractor for 36 Xiangqi board glyphs from LXGW WenKai TC Medium.

Outputs:
  - viewer/vendor/broadcast-theme/xq-glyphs.js (default; ESM module with centered 100-em SVG paths)
  - Optional --preview <path> (36-glyph verification sheet with crosshairs)

Usage:
  python3 viewer/vendor/broadcast-theme/scripts/extract_xq_glyphs.py \
    --font /path/to/LXGWWenKaiTC-Medium.ttf
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import pathlib
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

DEFAULT_OUT_JS = pathlib.Path(__file__).resolve().parent.parent / "xq-glyphs.js"

# 14 pieces + 4 river + 9 red files + 9 black files = 36 unique characters
GROUPS = [
    ("紅方棋子 (7)", "帥仕相傌俥炮兵"),
    ("黑方棋子 (7)", "將士象馬車砲卒"),
    ("楚河漢界 (4)", "楚河漢界"),
    ("紅方路數 (9)", "九八七六五四三二一"),
    ("黑方路數 (9)", "１２３４５６７８９"),
]
CHARS = "".join(chars for _, chars in GROUPS)
assert len(CHARS) == 36 and len(set(CHARS)) == 36

NORM_EM = 100.0
DECIMALS = 1


def fmt_num(val: float) -> str:
    r = round(val, DECIMALS)
    if r == 0:
        return "0"
    s = f"{r:.{DECIMALS}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def extract_all(font_path: pathlib.Path) -> tuple[dict[str, str], dict[str, dict]]:
    font = TTFont(font_path)
    upm = font["head"].unitsPerEm
    scale = NORM_EM / upm
    cmap = font.getBestCmap()
    glyph_set = font.getGlyphSet()

    paths: dict[str, str] = {}
    metrics: dict[str, dict] = {}
    missing = [ch for ch in CHARS if ord(ch) not in cmap]
    if missing:
        raise RuntimeError(f"Missing glyphs in {font_path.name}: {missing}")

    for ch in CHARS:
        gname = cmap[ord(ch)]
        glyph = glyph_set[gname]

        # 1. Exact Bezier extrema bounding box in font units
        bpen = BoundsPen(glyph_set)
        glyph.draw(bpen)
        if bpen.bounds is None:
            raise RuntimeError(f"Empty glyph outline for {ch!r} ({gname})")
        minx, miny, maxx, maxy = bpen.bounds

        # 2. Geometric center -> (0, 0), uniform unitsPerEm -> NORM_EM, flip Y for SVG
        cx = (minx + maxx) / 2.0
        cy = (miny + maxy) / 2.0
        tx = -cx * scale
        ty = cy * scale

        spen = SVGPathPen(glyph_set, ntos=fmt_num)
        tpen = TransformPen(spen, (scale, 0, 0, -scale, tx, ty))
        glyph.draw(tpen)
        d = spen.getCommands()

        # Verify centered bounds via BoundsPen on transformed geometry
        vbpen = BoundsPen(glyph_set)
        vtpen = TransformPen(vbpen, (scale, 0, 0, -scale, tx, ty))
        glyph.draw(vtpen)
        vminx, vminy, vmaxx, vmaxy = vbpen.bounds
        assert abs(vminx + vmaxx) < 1e-9 and abs(vminy + vmaxy) < 1e-9

        paths[ch] = d
        metrics[ch] = {
            "glyph": gname,
            "codepoint": f"U+{ord(ch):04X}",
            "w": round((maxx - minx) * scale, 2),
            "h": round((maxy - miny) * scale, 2),
            "raw_bounds": [round(x, 2) for x in (minx, miny, maxx, maxy)],
            "d_len": len(d),
        }

    return paths, metrics


def write_js(out_js: pathlib.Path, paths: dict[str, str], sha256: str) -> bytes:
    lines = [
        "// Pre-baked centered SVG path outlines for 36 Xiangqi board characters.",
        "// Source: LXGW WenKai TC Medium v1.530 (https://github.com/lxgw/LxgwWenkaiTC)",
        f"// Source TTF SHA-256: {sha256}",
        "// License: SIL Open Font License 1.1 (see LICENSE / SOURCE.md).",
        "// Copyright 2022-2026 The LXGW WenKai Project Authors (https://github.com/lxgw/LxgwWenkaiTC)",
        "// Copyright 2020 The Klee Project Authors (https://github.com/fontworks-fonts/Klee)",
        "//",
        "// Coordinate system: normalized to unitsPerEm = 100 (SVG y-down).",
        "// Each glyph's exact curve bounding box is centered at (0, 0).",
        "// Render at em-size S centered at (x, y) via:",
        "//   <path d={XQ_GLYPHS[ch]} transform={`translate(${x},${y}) scale(${S / XQ_GLYPH_EM})`} />",
        "",
        f"export const XQ_GLYPH_EM = {int(NORM_EM)};",
        "",
        "export const XQ_GLYPHS = Object.freeze({",
    ]
    for ch, d in paths.items():
        lines.append(f"  {json.dumps(ch, ensure_ascii=False)}: {json.dumps(d)},")
    lines.append("});")
    lines.append("")
    content = "\n".join(lines).encode("utf-8")
    out_js.write_bytes(content)
    return content


def write_preview_svg(out_svg: pathlib.Path, paths: dict[str, str], metrics: dict[str, dict]) -> tuple[int, int]:
    cols = 9
    cell_w, cell_h = 128, 146
    pad_x, pad_y = 28, 24
    header_h = 62
    section_label_h = 26

    # Layout rows by semantic group
    y_cursor = pad_y + header_h
    layout_rows = []
    for title, chars in GROUPS:
        layout_rows.append((title, chars, y_cursor))
        y_cursor += section_label_h + cell_h + 10

    W = pad_x * 2 + cols * cell_w
    H = y_cursor + pad_y

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f'  <rect width="{W}" height="{H}" fill="#ffffff"/>',
        f'  <text x="{pad_x}" y="{pad_y + 24}" font-family="-apple-system,BlinkMacSystemFont,sans-serif" font-size="22" font-weight="700" fill="#111111">LXGW WenKai TC v1.530 Medium — 36 Xiangqi Pre-baked Centered SVG Glyphs</text>',
        f'  <text x="{pad_x}" y="{pad_y + 46}" font-family="-apple-system,BlinkMacSystemFont,sans-serif" font-size="13" fill="#555555">Normalized em = 100 | Exact Bezier bbox centered at (0, 0) | Red crosshair = (0, 0), red circle = r 46 (piece inner ring), blue dashed box = glyph exact bbox</text>',
    ]

    scale_px = 0.84  # 100 em -> 84px inside 128px cell

    for title, chars, y_sec in layout_rows:
        parts.append(
            f'  <text x="{pad_x}" y="{y_sec + 18}" font-family="-apple-system,BlinkMacSystemFont,sans-serif" font-size="14" font-weight="600" fill="#333333">{title}</text>'
        )
        y_row = y_sec + section_label_h
        for i, ch in enumerate(chars):
            x0 = pad_x + i * cell_w
            cx = x0 + cell_w / 2.0
            cy = y_row + 58.0
            m = metrics[ch]
            bw = m["w"] * scale_px
            bh = m["h"] * scale_px

            parts.append(
                f'  <rect x="{x0 + 4}" y="{y_row + 2}" width="{cell_w - 8}" height="{cell_h - 6}" rx="8" fill="#ffffff" stroke="#e2e2e2" stroke-width="1"/>'
            )
            # Piece reference circle (r = 46px)
            parts.append(
                f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="46" fill="none" stroke="#e53935" stroke-width="0.9" stroke-opacity="0.55"/>'
            )
            # Exact normalized bbox rectangle
            parts.append(
                f'  <rect x="{cx - bw / 2:.2f}" y="{cy - bh / 2:.2f}" width="{bw:.2f}" height="{bh:.2f}" fill="none" stroke="#1e88e5" stroke-width="0.7" stroke-dasharray="2,2" stroke-opacity="0.7"/>'
            )
            # Red center crosshair
            parts.append(
                f'  <line x1="{cx - 52:.1f}" y1="{cy:.1f}" x2="{cx + 52:.1f}" y2="{cy:.1f}" stroke="#e53935" stroke-width="0.75" stroke-opacity="0.75"/>'
            )
            parts.append(
                f'  <line x1="{cx:.1f}" y1="{cy - 52:.1f}" x2="{cx:.1f}" y2="{cy + 52:.1f}" stroke="#e53935" stroke-width="0.75" stroke-opacity="0.75"/>'
            )
            # The pre-baked SVG glyph path itself
            parts.append(
                f'  <path d="{paths[ch]}" transform="translate({cx:.1f},{cy:.1f}) scale({scale_px})" fill="#111111"/>'
            )
            # Center dot on top (tiny)
            parts.append(
                f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="1.5" fill="#e53935"/>'
            )
            # Label: Unicode + bbox w x h
            parts.append(
                f'  <text x="{cx:.1f}" y="{y_row + 121}" text-anchor="middle" font-family="ui-monospace,Menlo,monospace" font-size="10.5" fill="#444444">{m["codepoint"]}</text>'
            )
            parts.append(
                f'  <text x="{cx:.1f}" y="{y_row + 134}" text-anchor="middle" font-family="ui-monospace,Menlo,monospace" font-size="9.5" fill="#777777">{m["w"]:.1f}×{m["h"]:.1f}</text>'
            )

    parts.append("</svg>")
    out_svg.write_text("\n".join(parts), encoding="utf-8")
    return int(W), int(H)


def main() -> None:
    ap = argparse.ArgumentParser(description="Extract 36 centered Xiangqi SVG glyph paths from LXGW WenKai TC Medium.")
    ap.add_argument("--font", type=pathlib.Path, required=True, help="Path to LXGWWenKaiTC-Medium.ttf (v1.530)")
    ap.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT_JS, help=f"Output JS path (default: {DEFAULT_OUT_JS})")
    ap.add_argument("--preview", type=pathlib.Path, default=None, help="Optional verification preview SVG output path")
    args = ap.parse_args()

    sha256 = hashlib.sha256(args.font.read_bytes()).hexdigest()
    paths, metrics = extract_all(args.font)
    js_bytes = write_js(args.out, paths, sha256)
    gz_bytes = gzip.compress(js_bytes, compresslevel=9)

    print(f"Font: {args.font.name}")
    print(f"SHA-256: {sha256}")
    print(f"Extracted glyphs: {len(paths)} / {len(CHARS)} (0 missing)")
    print(f"Output JS: {args.out}")
    print(f"xq-glyphs.js raw size:  {len(js_bytes):,} bytes ({len(js_bytes)/1024:.2f} KiB)")
    print(f"xq-glyphs.js gzip size: {len(gz_bytes):,} bytes ({len(gz_bytes)/1024:.2f} KiB)")
    if args.preview is not None:
        w, h = write_preview_svg(args.preview, paths, metrics)
        print(f"Preview SVG: {args.preview} ({w}x{h})")


if __name__ == "__main__":
    main()
