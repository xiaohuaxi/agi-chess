#!/usr/bin/env python3
"""Build Original Modern 2.5D Staunton SVG Sprite (MIT License).

Optional Modern-clarity Staunton chess set authored specifically for agi-chess
in a 40x40 cm-chessboard sprite coordinate system (#wk .. #bp).
Features unified turned two-tier pedestals, sculpted cold-silver (white) and
gunmetal-steel + disciplined warm-copper (black) studio lighting, coordinate-safe
inset margins (baseline y ~34.8, minY >= 2.4, minX >= 4.8), and static baked
multi-ellipse contact shadows (zero SVG <filter>).
"""
import pathlib

OUT_DIR = pathlib.Path(__file__).resolve().parent
OUT_SVG = OUT_DIR / "pieces-modern.svg"

# Uniform isotropic inset around square center so all 12 pieces clear a8/a1 rank
# and a-h file coordinates while aligning pedestal baseline at y ~34.8.
INSET_SCALE = 0.92
INSET_TX = 1.60
INSET_TY = 1.86
INSET_TRANSFORM = f"translate({INSET_TX:.2f} {INSET_TY:.2f}) scale({INSET_SCALE:.2f})"


def contact_shadow(cx: float, cy: float, rx: float, ry: float) -> str:
    """Static baked multi-ellipse contact shadow offset bottom-right (inside 0..40, no <filter>)."""
    layers = [
        (cx + 1.78, cy + 0.90, rx * 1.09, ry * 1.35, 0.08),
        (cx + 1.34, cy + 0.68, rx * 1.02, ry * 1.15, 0.12),
        (cx + 0.88, cy + 0.45, rx * 0.94, ry * 0.95, 0.16),
        (cx + 0.44, cy + 0.22, rx * 0.84, ry * 0.74, 0.24),
    ]
    parts = ['    <g class="piece-shadow" data-role="shadow">']
    for x, y, a, b, op in layers:
        parts.append(
            f'      <ellipse cx="{x:.2f}" cy="{y:.2f}" rx="{a:.2f}" ry="{b:.2f}" '
            f'fill="#0B0A09" fill-opacity="{op:.2f}"/>'
        )
    parts.append("    </g>")
    return "\n".join(parts)


def build_defs() -> str:
    return """  <defs>
    <!-- White: Sculpted Cold Silver / Porcelain-Ivory studio gradients
         Calibrated midtones (#E6EAEE) with crisp #FFFFFF key highlights and
         cool silver-blue-gray form shadows (#B6C0CC -> #9FAAB8) plus subtle right rim bounce. -->
    <linearGradient id="c2-w-body" x1="10%" y1="8%" x2="90%" y2="92%">
      <stop offset="0%" stop-color="#FAFCFE"/>
      <stop offset="22%" stop-color="#EEF2F6"/>
      <stop offset="48%" stop-color="#E3E8EE"/>
      <stop offset="74%" stop-color="#B9C3CF"/>
      <stop offset="89%" stop-color="#9FAAB8"/>
      <stop offset="100%" stop-color="#C7D1DC"/>
    </linearGradient>
    <linearGradient id="c2-w-cyl" x1="0%" y1="28%" x2="100%" y2="56%">
      <stop offset="0%" stop-color="#C8D2DD"/>
      <stop offset="19%" stop-color="#FFFFFF"/>
      <stop offset="33%" stop-color="#F2F5F9"/>
      <stop offset="56%" stop-color="#DCE2EA"/>
      <stop offset="82%" stop-color="#9FAAB8"/>
      <stop offset="100%" stop-color="#C6D0DC"/>
    </linearGradient>
    <linearGradient id="c2-w-base-low" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#A8B4C2"/>
      <stop offset="21%" stop-color="#ECF1F6"/>
      <stop offset="49%" stop-color="#C3CDD8"/>
      <stop offset="82%" stop-color="#8F9CAB"/>
      <stop offset="100%" stop-color="#B5C0CC"/>
    </linearGradient>
    <radialGradient id="c2-w-sphere" cx="30%" cy="25%" r="70%" fx="26%" fy="21%">
      <stop offset="0%" stop-color="#FFFFFF"/>
      <stop offset="28%" stop-color="#F1F5F8"/>
      <stop offset="58%" stop-color="#D4DCE6"/>
      <stop offset="85%" stop-color="#9EAAB8"/>
      <stop offset="100%" stop-color="#B9C4D1"/>
    </radialGradient>
    <linearGradient id="c2-w-hi" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.98"/>
      <stop offset="56%" stop-color="#FFFFFF" stop-opacity="0.52"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="c2-w-hi-band" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.18"/>
      <stop offset="38%" stop-color="#FFFFFF" stop-opacity="0.96"/>
      <stop offset="72%" stop-color="#FFFFFF" stop-opacity="0.78"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="c2-w-sh" x1="0%" y1="15%" x2="100%" y2="75%">
      <stop offset="0%" stop-color="#4A5A6E" stop-opacity="0"/>
      <stop offset="46%" stop-color="#4A5A6E" stop-opacity="0.20"/>
      <stop offset="86%" stop-color="#2C394A" stop-opacity="0.42"/>
      <stop offset="100%" stop-color="#3C4C5F" stop-opacity="0.26"/>
    </linearGradient>
    <linearGradient id="c2-w-drop" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#222E3C" stop-opacity="0.42"/>
      <stop offset="100%" stop-color="#222E3C" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="c2-w-step-sh" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#253241" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="#253241" stop-opacity="0"/>
    </linearGradient>

    <!-- Black: Gunmetal Steel with disciplined Warm Copper accents (+6% lifted midtones & restrained copper) -->
    <linearGradient id="c2-b-body" x1="10%" y1="8%" x2="90%" y2="92%">
      <stop offset="0%" stop-color="#6B798D"/>
      <stop offset="26%" stop-color="#495464"/>
      <stop offset="56%" stop-color="#2E3541"/>
      <stop offset="85%" stop-color="#191F27"/>
      <stop offset="100%" stop-color="#2E3643"/>
    </linearGradient>
    <linearGradient id="c2-b-cyl" x1="0%" y1="30%" x2="100%" y2="58%">
      <stop offset="0%" stop-color="#475363"/>
      <stop offset="22%" stop-color="#718197"/>
      <stop offset="38%" stop-color="#546173"/>
      <stop offset="62%" stop-color="#2E3541"/>
      <stop offset="87%" stop-color="#181E26"/>
      <stop offset="100%" stop-color="#3C4656"/>
    </linearGradient>
    <linearGradient id="c2-b-base-low" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#37414F"/>
      <stop offset="24%" stop-color="#5F6D80"/>
      <stop offset="56%" stop-color="#272E38"/>
      <stop offset="86%" stop-color="#141920"/>
      <stop offset="100%" stop-color="#45372F"/>
    </linearGradient>
    <radialGradient id="c2-b-sphere" cx="33%" cy="28%" r="68%" fx="29%" fy="24%">
      <stop offset="0%" stop-color="#94A4B9"/>
      <stop offset="32%" stop-color="#4F5B6D"/>
      <stop offset="70%" stop-color="#272E38"/>
      <stop offset="100%" stop-color="#151A22"/>
    </radialGradient>
    <linearGradient id="c2-b-copper" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#D49B71"/>
      <stop offset="48%" stop-color="#AD754E"/>
      <stop offset="100%" stop-color="#7C4D30"/>
    </linearGradient>
    <linearGradient id="c2-b-copper-h" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#85593C"/>
      <stop offset="28%" stop-color="#C5916B"/>
      <stop offset="65%" stop-color="#9B6B4A"/>
      <stop offset="100%" stop-color="#6F4930"/>
    </linearGradient>
    <!-- Toned-down pedestal bronze reflection (-22% sat/lum to prevent bright gold line across back rank) -->
    <linearGradient id="c2-b-copper-pedestal" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#6B4D3A"/>
      <stop offset="28%" stop-color="#A67C5D"/>
      <stop offset="65%" stop-color="#7E5B42"/>
      <stop offset="100%" stop-color="#5B402E"/>
    </linearGradient>
    <!-- Subtle cool-silver left-biased silhouette halo for dark square (#705343) separation -->
    <linearGradient id="c2-b-halo" x1="0%" y1="15%" x2="100%" y2="85%">
      <stop offset="0%" stop-color="#CDD6E0" stop-opacity="0.36"/>
      <stop offset="50%" stop-color="#BCC3CC" stop-opacity="0.20"/>
      <stop offset="100%" stop-color="#B0B0AD" stop-opacity="0.12"/>
    </linearGradient>
    <linearGradient id="c2-b-hi" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#C0CEE0" stop-opacity="0.60"/>
      <stop offset="60%" stop-color="#7E8EA2" stop-opacity="0.18"/>
      <stop offset="100%" stop-color="#7E8EA2" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="c2-b-sh" x1="0%" y1="15%" x2="100%" y2="75%">
      <stop offset="0%" stop-color="#05070A" stop-opacity="0"/>
      <stop offset="52%" stop-color="#05070A" stop-opacity="0.24"/>
      <stop offset="100%" stop-color="#040608" stop-opacity="0.54"/>
    </linearGradient>
    <linearGradient id="c2-b-drop" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#05070A" stop-opacity="0.60"/>
      <stop offset="100%" stop-color="#05070A" stop-opacity="0"/>
    </linearGradient>
  </defs>"""


def pal(side: str):
    if side == "w":
        return {
            "body": "url(#c2-w-body)",
            "cyl": "url(#c2-w-cyl)",
            "base_low": "url(#c2-w-base-low)",
            "sphere": "url(#c2-w-sphere)",
            "hi": "url(#c2-w-hi)",
            "sh": "url(#c2-w-sh)",
            "drop": "url(#c2-w-drop)",
            "stroke": "#1E252E",
            "groove": "#3B4756",
            "ridge": "#FFFFFF",
            "ridge_op": "0.94",
            "pedestal_ridge": "#FFFFFF",
            "pedestal_ridge_op_top": "0.92",
            "pedestal_ridge_op_bot": "0.90",
            "accent": "#FFFFFF",
            "accent_op": "0.94",
            "rim": "#FFFFFF",
            "rim_op": "0.66",
            "glint": "#FFFFFF",
            "cleft": "#25303D",
            "cleft_edge": "#FFFFFF",
            "eye": "#1D242D",
            "eye_glint": "#FFFFFF",
            "mane_ridge": "#667587",
            "mane_op": "0.46",
            "lip_shade": "#24303D",
            "lip_shade_op": "0.28",
        }
    return {
        "body": "url(#c2-b-body)",
        "cyl": "url(#c2-b-cyl)",
        "base_low": "url(#c2-b-base-low)",
        "sphere": "url(#c2-b-sphere)",
        "hi": "url(#c2-b-hi)",
        "sh": "url(#c2-b-sh)",
        "drop": "url(#c2-b-drop)",
        "stroke": "#090C10",
        "groove": "#090C10",
        "ridge": "url(#c2-b-copper-h)",
        "ridge_op": "0.68",
        "pedestal_ridge": "url(#c2-b-copper-pedestal)",
        "pedestal_ridge_op_top": "0.50",
        "pedestal_ridge_op_bot": "0.58",
        "accent": "#AEBCCF",
        "accent_op": "0.58",
        "rim": "#C58A60",
        "rim_op": "0.70",
        "glint": "#D8E2EE",
        "cleft": "#080A0E",
        "cleft_edge": "#DDA276",
        "eye": "#DDA276",
        "eye_glint": "#FFF4EA",
        "mane_ridge": "url(#c2-b-copper)",
        "mane_op": "0.80",
        "lip_shade": "#05070A",
        "lip_shade_op": "0.38",
    }


def pedestal_paths(hw: float, y_top: float = 29.8, y_bot: float = 35.3, cx: float = 20.0):
    """Return (lower_plinth_d, upper_tier_d, y_mid, x1_l, x1_r, x2_l, x2_r, y_arc, y_ctrl)."""
    y_mid = y_top + 2.30
    x1_l, x1_r = cx - hw * 0.84, cx + hw * 0.84
    x2_l, x2_r = cx - hw, cx + hw
    y_arc = y_bot - 0.90
    y_ctrl = y_bot + 0.80
    low_d = (
        f"M {x2_l + 0.55:.2f},{y_mid:.2f} L {x2_r - 0.55:.2f},{y_mid:.2f} "
        f"Q {x2_r + 0.15:.2f},{y_mid + 0.6:.2f} {x2_r:.2f},{y_arc:.2f} "
        f"Q {cx:.2f},{y_ctrl:.2f} {x2_l:.2f},{y_arc:.2f} "
        f"Q {x2_l - 0.15:.2f},{y_mid + 0.6:.2f} {x2_l + 0.55:.2f},{y_mid:.2f} Z"
    )
    up_d = (
        f"M {x1_l + 0.7:.2f},{y_top:.2f} L {x1_r - 0.7:.2f},{y_top:.2f} "
        f"C {x1_r + 0.5:.2f},{y_top + 0.6:.2f} {x2_r - 0.5:.2f},{y_mid - 0.4:.2f} {x2_r - 0.45:.2f},{y_mid:.2f} "
        f"Q {cx:.2f},{y_mid + 0.95:.2f} {x2_l + 0.45:.2f},{y_mid:.2f} "
        f"C {x2_l + 0.5:.2f},{y_mid - 0.4:.2f} {x1_l - 0.5:.2f},{y_top + 0.6:.2f} {x1_l + 0.7:.2f},{y_top:.2f} Z"
    )
    return low_d, up_d, y_mid, x1_l, x1_r, x2_l, x2_r, y_arc, y_ctrl


def turned_pedestal(side: str, hw: float, y_top: float = 29.8, y_bot: float = 35.3, cx: float = 20.0) -> str:
    """Shared sculptural two-tier turned Staunton pedestal."""
    p = pal(side)
    low_d, up_d, y_mid, x1_l, x1_r, x2_l, x2_r, y_arc, y_ctrl = pedestal_paths(hw, y_top, y_bot, cx)
    w_top = "0.74" if side == "w" else "0.56"
    w_bot = "0.74" if side == "w" else "0.60"

    # Extra sculptural step shadow & left-lit chamfer sheen on White two-tier pedestal
    white_step_xml = ""
    white_hi_xml = ""
    if side == "w":
        white_step_xml = (
            f'\n      <!-- Crisp step shadow cast by upper tier onto lower plinth -->\n'
            f'      <path d="M {x2_l + 0.65:.2f},{y_mid + 0.15:.2f} Q {cx:.2f},{y_mid + 1.05:.2f} {x2_r - 0.65:.2f},{y_mid + 0.15:.2f}\n'
            f'               L {x2_r - 0.35:.2f},{y_mid + 1.35:.2f} Q {cx:.2f},{y_mid + 2.15:.2f} {x2_l + 0.35:.2f},{y_mid + 1.35:.2f} Z"\n'
            f'            fill="url(#c2-w-step-sh)"/>'
        )
        white_hi_xml = (
            f'\n      <!-- Focused left key-light sheen on turned pedestal tiers -->\n'
            f'      <path d="M {x1_l + 1.8:.2f},{y_top + 0.42:.2f} L {cx - hw * 0.14:.2f},{y_top + 0.56:.2f}\n'
            f'               L {cx - hw * 0.20:.2f},{y_mid + 0.15:.2f} L {x2_l + 1.5:.2f},{y_mid - 0.05:.2f} Z"\n'
            f'            fill="url(#c2-w-hi-band)" fill-opacity="0.72"/>\n'
            f'      <path d="M {x2_l + 1.8:.2f},{y_mid + 0.80:.2f} Q {cx - hw * 0.36:.2f},{y_mid + 1.25:.2f} {cx - hw * 0.16:.2f},{y_mid + 1.28:.2f}"\n'
            f'            fill="none" stroke="#FFFFFF" stroke-width="0.92" stroke-opacity="0.88"/>'
        )

    return f"""      <!-- Turned Two-Tier Staunton Pedestal -->
      <!-- Lower plinth -->
      <path d="{low_d}"
            fill="{p['base_low']}" stroke="{p['stroke']}" stroke-width="1.05" stroke-linejoin="round"/>{white_step_xml}
      <!-- Soft underside bevel shade on lower plinth -->
      <path d="M {x2_l + 0.8:.2f},{y_arc - 0.25:.2f} Q {cx:.2f},{y_ctrl - 0.75:.2f} {x2_r - 0.8:.2f},{y_arc - 0.25:.2f}
               L {x2_r - 0.4:.2f},{y_arc + 0.05:.2f} Q {cx:.2f},{y_ctrl - 0.15:.2f} {x2_l + 0.4:.2f},{y_arc + 0.05:.2f} Z"
            fill="{p['lip_shade']}" fill-opacity="{p['lip_shade_op']}"/>
      <!-- Upper pedestal tier -->
      <path d="{up_d}"
            fill="{p['cyl']}" stroke="{p['stroke']}" stroke-width="1.05" stroke-linejoin="round"/>{white_hi_xml}
      <!-- Pedestal bevel highlights -->
      <path d="M {x1_l + 1.1:.2f},{y_top + 0.55:.2f} Q {cx:.2f},{y_top + 1.15:.2f} {x1_r - 1.1:.2f},{y_top + 0.55:.2f}"
            fill="none" stroke="{p['pedestal_ridge']}" stroke-width="{w_top}" stroke-opacity="{p['pedestal_ridge_op_top']}"/>
      <path d="M {x2_l + 1.0:.2f},{y_mid + 0.65:.2f} Q {cx:.2f},{y_mid + 1.40:.2f} {x2_r - 1.0:.2f},{y_mid + 0.65:.2f}"
            fill="none" stroke="{p['pedestal_ridge']}" stroke-width="{w_bot}" stroke-opacity="{p['pedestal_ridge_op_bot']}"/>"""


def build_king(side: str) -> str:
    p = pal(side)
    # Refined taller, crisper cross + loftier royal dual-arch crown; raised baseline y ~35.25
    sh = contact_shadow(20.0, 34.50, 14.6, 1.96)
    pedestal = turned_pedestal(side, hw=15.0, y_top=29.8, y_bot=35.3)
    ped_low, ped_up = pedestal_paths(15.0, 29.8, 35.3)[:2]
    cross_hi = "#FFFFFF" if side == "w" else "#D5A178"

    cross_d = (
        "M 18.92,8.45 L 18.92,4.78 L 16.62,4.78 L 16.62,2.98 L 18.92,2.98 L 18.92,1.15 "
        "L 21.08,1.15 L 21.08,2.98 L 23.38,2.98 L 23.38,4.78 L 21.08,4.78 L 21.08,8.45 Z"
    )
    stem_d = "M 11.2,25.6 L 28.8,25.6 C 29.3,27.4 31.0,28.7 32.6,29.9 L 7.4,29.9 C 9.0,28.7 10.7,27.4 11.2,25.6 Z"
    dome_d = "M 15.2,12.2 C 15.6,8.2 17.9,7.25 20.0,7.25 C 22.1,7.25 24.4,8.2 24.8,12.2 L 24.4,23.6 L 15.6,23.6 Z"
    crown_d = (
        "M 10.8,24.2 "
        "C 6.9,22.2 4.3,18.4 4.8,14.2 "
        "C 5.3,10.0 9.6,8.4 13.8,9.8 "
        "C 16.6,10.8 18.7,13.0 20.0,15.4 "
        "C 21.3,13.0 23.4,10.8 26.2,9.8 "
        "C 30.4,8.4 34.7,10.0 35.2,14.2 "
        "C 35.7,18.4 33.1,22.2 29.2,24.2 "
        "Q 20.0,25.5 10.8,24.2 Z"
    )
    collar_d = (
        "M 10.2,23.6 Q 20.0,22.5 29.8,23.6 "
        "C 30.7,23.8 30.7,25.8 29.8,26.0 "
        "Q 20.0,27.1 10.2,26.0 "
        "C 9.3,25.8 9.3,23.8 10.2,23.6 Z"
    )

    halo = ""
    if side == "b":
        halo = f"""      <!-- Subtle left-biased ambient separation halo for dark squares -->
      <g fill="none" stroke="url(#c2-b-halo)" stroke-linejoin="round">
        <path d="{cross_d}" stroke-width="1.90" stroke-linejoin="miter"/>
        <path d="{dome_d}" stroke-width="1.92"/>
        <path d="{crown_d}" stroke-width="1.98"/>
        <path d="{collar_d}" stroke-width="1.90"/>
        <path d="{stem_d}" stroke-width="1.90"/>
        <path d="{ped_up}" stroke-width="1.92"/>
        <path d="{ped_low}" stroke-width="1.92"/>
      </g>
"""

    white_dome_sculpt = ""
    white_lobe_sculpt = ""
    if side == "w":
        white_dome_sculpt = """      <!-- Sculpted pure-white left dome highlight & cool-silver right roll -->
      <path d="M 19.6,7.9 C 17.7,8.1 16.2,9.4 15.9,12.2 L 18.2,13.5 C 18.0,10.6 18.6,8.8 19.6,7.9 Z"
            fill="url(#c2-w-hi)"/>
      <path d="M 20.5,7.8 C 22.3,8.0 24.0,9.2 24.4,12.1 L 24.2,14.5 L 21.4,14.5 C 21.7,11.6 21.4,9.2 20.5,7.8 Z"
            fill="url(#c2-w-sh)"/>"""
        white_lobe_sculpt = """      <!-- Pure-white sculpted crescent highlight on left crown lobe -->
      <path d="M 9.8,21.5 C 6.6,19.1 5.6,15.5 6.8,12.6 C 8.3,9.9 12.2,9.7 15.6,11.8
               C 12.6,11.2 9.9,11.8 8.9,14.0 C 8.1,15.9 9.1,18.9 11.7,21.2 Z"
            fill="url(#c2-w-hi)"/>
      <ellipse cx="9.6" cy="13.2" rx="1.85" ry="1.05" transform="rotate(-26 9.6 13.2)"
               fill="#FFFFFF" fill-opacity="0.92"/>"""

    return f"""  <g id="{side}k">
{sh}
    <g class="piece-body" stroke-linecap="round" stroke-linejoin="round">
{halo}      <!-- Refined Tall Sculptural Cross Finial -->
      <path d="{cross_d}"
            fill="{p['cyl']}" stroke="{p['stroke']}" stroke-width="1.05" stroke-linejoin="miter"/>
      <path d="M 19.55,1.80 L 19.55,7.55 M 17.30,3.62 L 22.15,3.62"
            fill="none" stroke="{cross_hi}" stroke-width="0.62" stroke-opacity="0.90"/>

      <!-- Stem / Skirt beneath collar -->
      <path d="{stem_d}"
            fill="{p['cyl']}" stroke="{p['stroke']}" stroke-width="1.05"/>
      <path d="M 11.6,26.0 L 28.4,26.0 L 29.1,27.5 L 10.9,27.5 Z" fill="{p['drop']}"/>

      <!-- Central Crown Dome (loftier royal arch behind twin lobes) -->
      <path d="{dome_d}"
            fill="{p['body']}" stroke="{p['stroke']}" stroke-width="1.05"/>
{white_dome_sculpt}
      <path d="M 17.6,8.7 C 16.7,9.9 16.5,11.6 16.8,13.6"
            fill="none" stroke="{p['accent']}" stroke-width="0.86" stroke-opacity="{p['accent_op']}"/>

      <!-- Sculptural Dual-Arch Royal Crown Body -->
      <path d="{crown_d}"
            fill="{p['body']}" stroke="{p['stroke']}" stroke-width="1.1"/>

      <!-- 2.5D Form Shadow on right lobe -->
      <path d="M 20.0,15.4 C 21.3,13.0 23.4,10.8 26.2,9.8 C 30.4,8.4 34.7,10.0 35.2,14.2
               C 35.7,18.4 33.1,22.2 29.2,24.2 Q 24.6,24.9 20.0,24.9 Z"
            fill="{p['sh']}"/>
{white_lobe_sculpt}

      <!-- Soft sculptural center facet crease (highlight left + soft shadow right) -->
      <path d="M 19.4,16.0 L 19.4,23.5" fill="none" stroke="{p['accent']}" stroke-width="0.70" stroke-opacity="{0.76 if side == 'w' else 0.54}"/>
      <path d="M 20.1,15.7 L 20.1,23.6" fill="none" stroke="{p['groove']}" stroke-width="0.72" stroke-opacity="{0.56 if side == 'w' else 0.50}"/>

      <!-- Left lobe key-light arc & right lobe rim light -->
      <path d="M 9.3,21.8 C 6.3,19.2 5.8,15.5 6.8,13.2 C 8.4,10.5 12.2,10.2 15.3,12.2"
            fill="none" stroke="{p['accent']}" stroke-width="{1.15 if side == 'w' else 1.02}" stroke-opacity="{p['accent_op']}"/>
      <path d="M 30.2,22.5 C 33.4,20.0 34.5,16.4 33.8,13.5 C 33.1,11.2 30.3,10.2 27.4,10.8"
            fill="none" stroke="{p['rim']}" stroke-width="0.84" stroke-opacity="{p['rim_op']}"/>

      <!-- Turned Neck Collar Ring -->
      <path d="{collar_d}"
            fill="{p['cyl']}" stroke="{p['stroke']}" stroke-width="1.05"/>
      <path d="M 11.0,24.4 Q 20.0,23.5 29.0,24.4"
            fill="none" stroke="{p['ridge']}" stroke-width="0.68" stroke-opacity="{p['ridge_op']}"/>

{pedestal}
    </g>
  </g>"""


def build_queen(side: str) -> str:
    p = pal(side)
    # Fuller, bolder 5 crown tines & larger pearls for crisp 390px/H.264 legibility; raised baseline y ~35.25
    sh = contact_shadow(20.0, 34.50, 14.6, 1.96)
    pedestal = turned_pedestal(side, hw=15.0, y_top=29.8, y_bot=35.3)
    ped_low, ped_up = pedestal_paths(15.0, 29.8, 35.3)[:2]

    pearls_data = [
        (6.0, 8.2, 1.86),
        (12.4, 4.9, 1.98),
        (20.0, 3.4, 2.12),
        (27.6, 4.9, 1.98),
        (34.0, 8.2, 1.86),
    ]
    pearls_xml = []
    halo_pearls = []
    glint_r = "0.74" if side == "w" else "0.64"
    glint_op = "0.98" if side == "w" else "0.90"
    for cx, cy, r in pearls_data:
        pearls_xml.append(
            f'      <circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.2f}" '
            f'fill="{p["sphere"]}" stroke="{p["stroke"]}" stroke-width="1.02"/>\n'
            f'      <circle cx="{cx - 0.62:.2f}" cy="{cy - 0.62:.2f}" r="{glint_r}" '
            f'fill="{p["glint"]}" fill-opacity="{glint_op}"/>'
        )
        halo_pearls.append(
            f'        <circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.2f}" stroke-width="1.90"/>'
        )
    pearls_str = "\n".join(pearls_xml)

    stem_d = "M 11.1,24.2 L 28.9,24.2 C 29.2,26.8 30.9,28.5 32.6,29.9 L 7.4,29.9 C 9.1,28.5 10.8,26.8 11.1,24.2 Z"
    crown_d = (
        "M 10.2,23.2 "
        "L 5.5,9.7 L 7.2,9.2 "
        "L 12.2,17.2 "
        "L 11.5,6.4 L 13.4,6.2 "
        "L 16.4,16.4 "
        "L 19.0,5.0 L 21.0,5.0 "
        "L 23.6,16.4 "
        "L 26.6,6.2 L 28.5,6.4 "
        "L 27.8,17.2 "
        "L 32.8,9.2 L 34.5,9.7 "
        "L 29.8,23.2 "
        "Q 20.0,21.8 10.2,23.2 Z"
    )
    collar_d = (
        "M 10.0,22.6 Q 20.0,21.2 30.0,22.6 "
        "C 30.8,22.9 30.8,24.8 30.0,25.1 "
        "Q 20.0,26.2 10.0,25.1 "
        "C 9.2,24.8 9.2,22.9 10.0,22.6 Z"
    )

    halo = ""
    if side == "b":
        halo = f"""      <!-- Subtle left-biased ambient separation halo for dark squares -->
      <g fill="none" stroke="url(#c2-b-halo)" stroke-linejoin="round">
        <path d="{crown_d}" stroke-width="1.96"/>
        <path d="{collar_d}" stroke-width="1.90"/>
        <path d="{stem_d}" stroke-width="1.90"/>
        <path d="{ped_up}" stroke-width="1.92"/>
        <path d="{ped_low}" stroke-width="1.92"/>
{chr(10).join(halo_pearls)}
      </g>
"""

    white_crown_hi = ""
    if side == "w":
        white_crown_hi = """      <!-- Sculpted pure-white facet bands on left & center crown tines -->
      <path d="M 6.4,10.2 L 7.3,9.9 L 11.7,18.2 L 10.4,22.4 Z" fill="url(#c2-w-hi)"/>
      <path d="M 12.1,7.0 L 13.3,6.9 L 15.8,17.6 L 14.2,21.8 L 12.6,17.8 Z" fill="url(#c2-w-hi)"/>
      <path d="M 19.3,5.8 L 20.2,5.8 L 19.8,21.4 L 17.5,21.5 L 18.0,16.8 Z" fill="url(#c2-w-hi)"/>"""

    return f"""  <g id="{side}q">
{sh}
    <g class="piece-body" stroke-linecap="round" stroke-linejoin="round">
{halo}      <!-- Waist / Skirt Stem -->
      <path d="{stem_d}"
            fill="{p['cyl']}" stroke="{p['stroke']}" stroke-width="1.05"/>
      <path d="M 11.3,24.6 L 28.7,24.6 L 29.2,26.4 L 10.8,26.4 Z" fill="{p['drop']}"/>

      <!-- Five-Point Sculpted Royal Crown (bold, tapered tines) -->
      <path d="{crown_d}"
            fill="{p['body']}" stroke="{p['stroke']}" stroke-width="1.08"/>

      <!-- Right-side 2.5D Form Shadow across crown facets -->
      <path d="M 20.0,5.4 L 21.0,5.4 L 23.6,16.4 L 26.6,6.6 L 28.4,6.8 L 27.8,17.2 L 32.8,9.6 L 34.2,10.0 L 29.5,22.9 Q 24.7,22.3 20.0,22.3 Z"
            fill="{p['sh']}"/>
{white_crown_hi}

      <!-- Crown tine specular ridges (left key light + right rim light) -->
      <path d="M 7.0,11.6 L 10.8,21.6 M 12.6,8.4 L 14.6,20.8 M 19.6,6.8 L 18.8,20.8"
            fill="none" stroke="{p['accent']}" stroke-width="{1.06 if side == 'w' else 0.92}" stroke-opacity="{p['accent_op']}"/>
      <path d="M 33.1,11.8 L 29.2,21.6 M 27.3,8.6 L 26.3,18.2"
            fill="none" stroke="{p['rim']}" stroke-width="0.80" stroke-opacity="{p['rim_op']}"/>

      <!-- Turned Double Crown Collar -->
      <path d="{collar_d}"
            fill="{p['cyl']}" stroke="{p['stroke']}" stroke-width="1.05"/>
      <path d="M 10.8,23.4 Q 20.0,22.3 29.2,23.4"
            fill="none" stroke="{p['ridge']}" stroke-width="0.68" stroke-opacity="{p['ridge_op']}"/>

{pedestal}

      <!-- 5 Polished Crown Pearls -->
{pearls_str}
    </g>
  </g>"""


def build_rook(side: str) -> str:
    p = pal(side)
    # Raised baseline y ~35.25, w ~30.0 (75.0%), h ~32.7 (81.8%)
    sh = contact_shadow(20.0, 34.50, 14.5, 1.96)
    pedestal = turned_pedestal(side, hw=15.0, y_top=29.8, y_bot=35.3)
    ped_low, ped_up = pedestal_paths(15.0, 29.8, 35.3)[:2]
    top_hi = "#FFFFFF" if side == "w" else "#BFCDE0"

    shaft_d = "M 11.4,13.8 L 28.6,13.8 L 30.2,28.6 L 9.8,28.6 Z"
    collar_d = "M 9.2,28.2 L 30.8,28.2 L 32.1,29.9 L 7.9,29.9 Z"
    eaves_d = "M 7.8,11.2 L 32.2,11.2 L 28.8,14.0 L 11.2,14.0 Z"
    battlement_d = (
        "M 7.8,11.2 L 7.8,2.6 L 13.4,2.6 L 13.4,6.3 L 16.8,6.3 L 16.8,2.6 "
        "L 23.2,2.6 L 23.2,6.3 L 26.6,6.3 L 26.6,2.6 L 32.2,2.6 L 32.2,11.2 Z"
    )

    halo = ""
    if side == "b":
        halo = f"""      <!-- Subtle left-biased ambient separation halo for dark squares -->
      <g fill="none" stroke="url(#c2-b-halo)" stroke-linejoin="miter">
        <path d="{battlement_d}" stroke-width="1.80"/>
        <path d="{eaves_d}" stroke-width="1.76" stroke-linejoin="round"/>
        <path d="{shaft_d}" stroke-width="1.80"/>
        <path d="{collar_d}" stroke-width="1.76" stroke-linejoin="round"/>
        <path d="{ped_up}" stroke-width="1.78" stroke-linejoin="round"/>
        <path d="{ped_low}" stroke-width="1.78" stroke-linejoin="round"/>
      </g>
"""

    white_shaft_sculpt = ""
    white_merlon_sculpt = ""
    if side == "w":
        white_shaft_sculpt = """      <!-- Crisp cylindrical pure-white specular column & right silver-blue shadow roll -->
      <path d="M 13.4,14.5 L 16.8,14.5 L 16.2,27.8 L 12.2,27.8 Z" fill="url(#c2-w-hi-band)"/>
      <path d="M 22.8,14.3 L 28.3,14.3 L 29.7,28.1 L 23.4,28.1 Z" fill="url(#c2-w-sh)"/>"""
        white_merlon_sculpt = """      <!-- Sculpted pure-white key facets & right cool-silver shadow on merlons -->
      <path d="M 8.4,3.2 L 11.4,3.2 L 11.4,10.2 L 8.4,10.2 Z" fill="url(#c2-w-hi-band)" fill-opacity="0.80"/>
      <path d="M 17.4,3.2 L 20.6,3.2 L 20.6,10.2 L 17.4,10.2 Z" fill="url(#c2-w-hi-band)" fill-opacity="0.78"/>
      <path d="M 27.0,3.2 L 31.6,3.2 L 31.6,10.6 L 27.0,10.6 Z"
            fill="url(#c2-w-sh)"/>"""

    return f"""  <g id="{side}r">
{sh}
    <g class="piece-body" stroke-linecap="round" stroke-linejoin="round">
{halo}      <!-- Tapered Citadel Tower Shaft -->
      <path d="{shaft_d}"
            fill="{p['cyl']}" stroke="{p['stroke']}" stroke-width="1.08" stroke-linejoin="miter"/>
{white_shaft_sculpt}
      <!-- Cast shadow beneath battlements -->
      <path d="M 11.7,14.2 L 28.3,14.2 L 28.6,17.4 L 11.4,17.4 Z" fill="{p['drop']}"/>
      <!-- Subtle right rim light inside tower -->
      <line x1="28.7" y1="15.0" x2="29.4" y2="27.6" stroke="{p['rim']}" stroke-width="0.82" stroke-opacity="{p['rim_op']}"/>

      <!-- Lower Tower Collar Ring -->
      <path d="{collar_d}"
            fill="{p['cyl']}" stroke="{p['stroke']}" stroke-width="1.05"/>
      <path d="M 10.0,28.8 L 30.0,28.8" fill="none" stroke="{p['ridge']}" stroke-width="0.66" stroke-opacity="{p['ridge_op']}"/>

      <!-- Corbelled Turret Eaves (angled bevel) -->
      <path d="{eaves_d}"
            fill="{p['base_low']}" stroke="{p['stroke']}" stroke-width="1.05"/>
      <path d="M 8.8,11.8 L 31.2,11.8" fill="none" stroke="{p['ridge']}" stroke-width="0.66" stroke-opacity="{p['ridge_op']}"/>

      <!-- Bold 3-Merlon Battlement Crown -->
      <path d="{battlement_d}"
            fill="{p['cyl']}" stroke="{p['stroke']}" stroke-width="1.08" stroke-linejoin="miter"/>
{white_merlon_sculpt}

      <!-- Unified Top & Left-Edge Bevel Speculars on all 3 merlons -->
      <path d="M 8.6,5.2 L 8.6,3.45 L 12.6,3.45
               M 17.6,5.2 L 17.6,3.45 L 22.4,3.45
               M 27.4,5.2 L 27.4,3.45 L 31.4,3.45"
            fill="none" stroke="{top_hi}" stroke-width="{0.88 if side == 'w' else 0.78}" stroke-opacity="{0.96 if side == 'w' else 0.84}" stroke-linejoin="miter"/>
      <path d="M 31.4,4.0 L 31.4,10.4" fill="none" stroke="{p['rim']}" stroke-width="0.72" stroke-opacity="{0.56 if side == 'w' else 0.48}"/>
      <path d="M 8.6,10.5 L 31.4,10.5" fill="none" stroke="{p['groove']}" stroke-width="0.65" stroke-opacity="0.65"/>

{pedestal}
    </g>
  </g>"""


def build_bishop(side: str) -> str:
    p = pal(side)
    # Widened diagonal cleft (+25-30% opening) for instant 390px Pawn separation; raised baseline y ~35.25
    sh = contact_shadow(20.0, 34.50, 14.5, 1.96)
    pedestal = turned_pedestal(side, hw=15.0, y_top=29.8, y_bot=35.3)
    ped_low, ped_up = pedestal_paths(15.0, 29.8, 35.3)[:2]

    # True notched mitre contour; White cleft refined ~10% slimmer for crisper read
    if side == "w":
        mitre_d = (
            "M 20.0,5.5 "
            "C 14.0,8.5 10.4,14.0 11.2,19.0 "
            "C 11.7,21.5 13.1,22.9 14.5,23.5 "
            "L 25.5,23.5 "
            "C 26.9,22.9 28.3,21.5 28.8,19.0 "
            "C 29.2,16.8 29.0,14.6 28.28,12.58 "
            "L 19.96,18.52 "
            "L 18.68,16.68 "
            "L 26.75,10.30 "
            "C 25.1,8.1 22.8,6.5 20.0,5.5 Z"
        )
        cleft_back_d = "M 18.58,16.68 L 26.65,10.20 L 28.38,12.58 L 19.96,18.62 Z"
        sh_upper_d = "M 20.0,5.9 C 22.6,6.8 24.6,8.2 26.25,10.30 L 19.55,15.55 C 21.0,12.3 21.3,8.8 20.0,5.9 Z"
        sh_lower_d = (
            "M 27.9,13.18 C 28.5,14.85 28.7,16.8 28.4,18.9 C 27.9,21.2 26.6,22.6 25.3,23.2 "
            "L 20.0,23.2 C 21.8,21.2 22.5,19.2 22.3,17.4 Z"
        )
        cleft_bevel_d = "M 20.05,18.92 L 27.9,13.18"
        mitre_sw = "1.02"
    else:
        mitre_d = (
            "M 20.0,5.5 "
            "C 14.0,8.5 10.4,14.0 11.2,19.0 "
            "C 11.7,21.5 13.1,22.9 14.5,23.5 "
            "L 25.5,23.5 "
            "C 26.9,22.9 28.3,21.5 28.8,19.0 "
            "C 29.2,16.8 29.0,14.6 28.4,12.8 "
            "L 20.1,18.7 "
            "L 18.5,16.5 "
            "L 26.6,10.1 "
            "C 25.0,8.0 22.8,6.5 20.0,5.5 Z"
        )
        cleft_back_d = "M 18.4,16.5 L 26.5,10.0 L 28.5,12.8 L 20.1,18.8 Z"
        sh_upper_d = "M 20.0,5.9 C 22.6,6.8 24.6,8.2 26.1,10.1 L 19.4,15.4 C 21.0,12.3 21.3,8.8 20.0,5.9 Z"
        sh_lower_d = (
            "M 28.0,13.4 C 28.5,15.0 28.7,16.9 28.4,18.9 C 27.9,21.2 26.6,22.6 25.3,23.2 "
            "L 20.0,23.2 C 21.8,21.2 22.5,19.2 22.3,17.6 Z"
        )
        cleft_bevel_d = "M 20.2,19.1 L 28.0,13.4"
        mitre_sw = "1.08"
    stem_d = "M 13.1,24.2 L 26.9,24.2 C 27.6,26.6 29.9,28.4 32.4,29.9 L 7.6,29.9 C 10.1,28.4 12.4,26.6 13.1,24.2 Z"
    collar_d = (
        "M 11.4,22.7 Q 20.0,21.8 28.6,22.7 "
        "C 29.6,23.0 29.6,24.8 28.6,25.1 "
        "Q 20.0,26.0 11.4,25.1 "
        "C 10.4,24.8 10.4,23.0 11.4,22.7 Z"
    )

    halo = ""
    if side == "b":
        halo = f"""      <!-- Subtle left-biased ambient separation halo for dark squares -->
      <g fill="none" stroke="url(#c2-b-halo)" stroke-linejoin="round">
        <circle cx="20.0" cy="3.5" r="2.05" stroke-width="1.90"/>
        <path d="{mitre_d}" stroke-width="1.96"/>
        <path d="{collar_d}" stroke-width="1.90"/>
        <path d="{stem_d}" stroke-width="1.90"/>
        <path d="{ped_up}" stroke-width="1.92"/>
        <path d="{ped_low}" stroke-width="1.92"/>
      </g>
"""

    white_mitre_glint = ""
    if side == "w":
        white_mitre_glint = """      <!-- Focused pure-white specular core on upper-left mitre curve -->
      <path d="M 14.3,19.8 C 12.7,16.7 13.5,11.9 18.2,8.2 C 16.0,11.9 15.5,16.1 16.7,19.6 Z"
            fill="#FFFFFF" fill-opacity="0.72"/>
      <ellipse cx="15.3" cy="12.2" rx="1.25" ry="2.25" transform="rotate(24 15.3 12.2)"
               fill="#FFFFFF" fill-opacity="0.92"/>"""

    finial_glint_r = "0.74" if side == "w" else "0.62"
    finial_glint_op = "0.98" if side == "w" else "0.90"

    return f"""  <g id="{side}b">
{sh}
    <g class="piece-body" stroke-linecap="round" stroke-linejoin="round">
{halo}      <!-- Graceful Flared Lower Column -->
      <path d="{stem_d}"
            fill="{p['cyl']}" stroke="{p['stroke']}" stroke-width="1.05"/>
      <path d="M 13.3,24.6 L 26.7,24.6 L 27.5,26.4 L 12.5,26.4 Z" fill="{p['drop']}"/>

      <!-- Recessed Wide Cleft Interior Backing (high-contrast slot clearly readable at 390px) -->
      <path d="{cleft_back_d}"
            fill="{p['cleft']}" stroke="none"/>

      <!-- Sculpted Teardrop Mitre Head with Diagonal Cleft -->
      <path d="{mitre_d}" fill="{p['body']}" stroke="{p['stroke']}" stroke-width="{mitre_sw}"/>

      <!-- 2.5D Form Shadow on Right Half of Mitre -->
      <path d="{sh_upper_d}"
            fill="{p['sh']}"/>
      <path d="{sh_lower_d}"
            fill="{p['sh']}"/>

      <!-- Left Crescent Key-Light Highlight on Mitre -->
      <path d="M 14.5,20.9 C 12.4,17.5 13.2,12.0 18.6,7.7 C 15.7,12.0 15.1,16.9 16.7,20.9 Z"
            fill="{p['hi']}"/>
{white_mitre_glint}

      <!-- Crisp High-Contrast Bevel Highlight Along Lower Edge of Diagonal Cleft + Right Rim -->
      <path d="{cleft_bevel_d}"
            fill="none" stroke="{p['cleft_edge']}" stroke-width="{1.04 if side == 'w' else 0.96}" stroke-opacity="0.96"/>
      <path d="M 25.8,21.8 C 27.6,20.0 28.3,17.1 27.9,14.2"
            fill="none" stroke="{p['rim']}" stroke-width="0.82" stroke-opacity="{p['rim_op']}"/>

      <!-- Turned Double Neck Collar -->
      <path d="{collar_d}"
            fill="{p['cyl']}" stroke="{p['stroke']}" stroke-width="1.05"/>
      <path d="M 12.2,23.4 Q 20.0,22.6 27.8,23.4"
            fill="none" stroke="{p['ridge']}" stroke-width="0.68" stroke-opacity="{p['ridge_op']}"/>

{pedestal}

      <!-- 3D Top Finial Sphere -->
      <circle cx="20.0" cy="3.5" r="2.05" fill="{p['sphere']}" stroke="{p['stroke']}" stroke-width="1.02"/>
      <circle cx="19.35" cy="2.85" r="{finial_glint_r}" fill="{p['glint']}" fill-opacity="{finial_glint_op}"/>
    </g>
  </g>"""


def build_knight(side: str) -> str:
    p = pal(side)
    # Raised baseline y ~35.25, w ~30.1 (75.2%), h ~33.6 (84.0%)
    sh = contact_shadow(20.0, 34.50, 14.5, 1.96)
    pedestal = turned_pedestal(side, hw=15.0, y_top=29.9, y_bot=35.3)
    ped_low, ped_up = pedestal_paths(15.0, 29.9, 35.3)[:2]

    rear_ear_d = "M 18.8,5.8 C 19.6,3.3 21.0,2.1 22.3,2.0 C 22.4,3.7 22.0,5.6 21.3,7.0 Z"
    horse_d = (
        "M 9.6,30.0 "
        "C 9.6,26.0 11.4,23.2 14.3,20.9 "
        "C 16.4,19.3 17.6,17.8 17.4,16.2 "
        "C 15.2,17.7 12.8,19.4 10.3,20.6 "
        "C 9.1,21.1 8.2,20.6 8.5,19.6 "
        "C 7.1,20.5 5.6,20.1 5.0,18.8 "
        "C 4.5,17.6 5.1,15.9 6.6,13.8 "
        "C 8.5,11.2 11.2,8.3 14.4,6.2 "
        "C 14.3,3.8 15.0,2.1 16.3,1.65 "
        "C 17.5,2.5 18.2,4.1 18.6,5.7 "
        "C 21.8,5.5 25.5,6.9 28.4,9.8 "
        "C 29.7,11.1 30.8,12.7 31.5,14.5 "
        "C 32.3,15.9 32.8,17.8 33.1,19.9 "
        "C 33.6,22.7 33.6,26.0 33.2,30.0 Z"
    )

    halo = ""
    if side == "b":
        halo = f"""      <!-- Subtle left-biased ambient separation halo for dark squares -->
      <g fill="none" stroke="url(#c2-b-halo)" stroke-linejoin="round">
        <path d="{rear_ear_d}" stroke-width="1.88"/>
        <path d="{horse_d}" stroke-width="1.98"/>
        <path d="{ped_up}" stroke-width="1.92"/>
        <path d="{ped_low}" stroke-width="1.92"/>
      </g>
"""

    white_knight_sculpt = ""
    if side == "w":
        white_knight_sculpt = """      <!-- Pure-white sculpted key planes on cheekbone, brow ridge & arched neck -->
      <path d="M 16.0,7.8 C 18.2,8.0 20.0,9.5 19.7,11.8 C 19.4,13.4 17.9,14.6 16.2,14.9
               C 17.2,13.4 17.4,11.4 16.0,7.8 Z"
            fill="url(#c2-w-hi)" fill-opacity="0.88"/>
      <path d="M 19.5,15.4 C 21.7,18.0 22.6,22.4 21.8,28.8 L 18.8,28.8
               C 19.5,23.2 19.2,18.8 18.2,16.4 Z"
            fill="url(#c2-w-hi)" fill-opacity="0.86"/>
      <path d="M 15.2,3.4 C 15.1,4.8 14.9,5.8 14.3,6.8"
            fill="none" stroke="#FFFFFF" stroke-width="0.82" stroke-opacity="0.92"/>"""

    return f"""  <g id="{side}n">
{sh}
    <g class="piece-body" stroke-linecap="round" stroke-linejoin="round">
{halo}      <!-- Recessed Rear Ear (true 3D depth) -->
      <path d="{rear_ear_d}"
            fill="{p['base_low']}" stroke="{p['stroke']}" stroke-width="1.0"/>

      <!-- Main Sculptural Warhorse Head, Arched Neck & Flowing Mane -->
      <path d="{horse_d}"
            fill="{p['body']}" stroke="{p['stroke']}" stroke-width="1.12"/>

      <!-- Back Neck & Layered Sculpted Mane Shadow Plane -->
      <path d="M 21.3,6.1
               C 25.5,7.1 29.0,9.7 31.2,13.9
               C 33.1,17.7 33.6,23.0 33.0,29.6
               L 25.4,29.6
               C 26.5,22.8 26.3,16.5 24.0,11.4
               C 23.0,9.3 21.9,7.6 20.7,6.3 Z"
            fill="{p['sh']}"/>

      <!-- Sculpted Mane Flowing Layered Ridges -->
      <path d="M 22.1,6.7 C 26.3,8.0 29.5,11.1 31.3,15.7 C 32.5,19.1 32.7,23.5 32.0,29.3"
            fill="none" stroke="{p['mane_ridge']}" stroke-width="1.50" stroke-opacity="{p['mane_op']}"/>
      <path d="M 20.8,8.6 C 24.2,10.1 27.1,13.1 28.6,17.3 C 29.7,20.5 29.8,24.4 29.1,29.3"
            fill="none" stroke="{p['groove']}" stroke-width="0.90" stroke-opacity="{0.64 if side == 'w' else 0.58}"/>
      <path d="M 21.4,9.3 C 24.5,10.7 27.1,13.6 28.5,17.5 C 29.4,20.3 29.5,24.0 28.8,28.8"
            fill="none" stroke="{p['accent']}" stroke-width="{0.82 if side == 'w' else 0.65}" stroke-opacity="{0.84 if side == 'w' else 0.40}"/>

      <!-- Throat & Jawline Sculptural Under-Shadow -->
      <path d="M 17.7,15.8 C 16.0,17.5 13.3,19.2 10.3,20.3 C 12.8,17.8 15.6,15.4 17.9,13.6
               C 19.6,15.0 19.7,17.9 17.3,20.5 C 14.6,23.3 12.4,25.6 11.7,29.4 L 10.0,29.4
               C 10.0,25.8 11.7,23.0 14.6,20.7 C 16.6,19.2 17.8,17.6 17.7,15.8 Z"
            fill="{p['sh']}"/>

      <!-- Forehead, Chiseled Bridge of Nose & Chest Key-Light Sweeps -->
      <path d="M 14.6,7.2 C 12.0,9.3 9.5,12.1 7.0,15.4 C 6.3,16.4 6.0,17.5 6.4,18.4
               C 7.2,16.6 9.6,13.2 13.8,9.3 Z"
            fill="{p['hi']}"/>
      <path d="M 15.6,21.4 C 12.9,23.6 11.3,26.0 11.1,29.0 L 13.7,29.0 C 14.0,26.2 15.3,23.8 17.3,21.8 Z"
            fill="{p['hi']}" fill-opacity="{0.92 if side == 'w' else 0.72}"/>
{white_knight_sculpt}

      <!-- Inner Front Ear Detail, Cheekbone Crease & Crisp Mouth Line -->
      <path d="M 16.1,3.3 C 16.5,4.2 16.7,5.1 16.7,5.9"
            fill="none" stroke="{p['groove']}" stroke-width="0.68" stroke-opacity="0.58"/>
      <path d="M 17.6,15.4 C 19.5,14.4 20.7,12.8 20.6,11.0"
            fill="none" stroke="{p['groove']}" stroke-width="0.80" stroke-opacity="{0.68 if side == 'w' else 0.62}"/>
      <path d="M 8.3,19.4 C 9.2,18.8 10.1,18.3 10.9,18.0"
            fill="none" stroke="{p['groove']}" stroke-width="0.78" stroke-opacity="0.78"/>

      <!-- Expressive Almond Eye & Crisp Nostril -->
      <ellipse cx="13.8" cy="10.4" rx="0.72" ry="1.35"
               transform="rotate(28 13.8 10.4)" fill="{p['eye']}"/>
      <circle cx="14.05" cy="9.85" r="0.34" fill="{p['eye_glint']}"/>
      <ellipse cx="7.2" cy="17.2" rx="0.70" ry="0.45"
               transform="rotate(-32 7.2 17.2)" fill="{p['eye']}"/>

{pedestal}
    </g>
  </g>"""


def build_pawn(side: str) -> str:
    p = pal(side)
    # Fuller spherical head (r=4.95) + classic Staunton hyperbolic concave turned column; raised baseline y ~35.25
    sh = contact_shadow(20.0, 34.50, 11.7, 1.86)
    pedestal = turned_pedestal(side, hw=12.0, y_top=29.8, y_bot=35.3)
    ped_low, ped_up = pedestal_paths(12.0, 29.8, 35.3)[:2]

    column_d = (
        "M 16.1,17.2 L 23.9,17.2 "
        "C 23.3,19.2 23.1,21.2 23.8,23.5 "
        "C 24.7,26.2 27.0,28.2 29.7,29.9 "
        "L 10.3,29.9 "
        "C 13.0,28.2 15.3,26.2 16.2,23.5 "
        "C 16.9,21.2 16.7,19.2 16.1,17.2 Z"
    )
    collar_d = (
        "M 13.6,15.3 Q 20.0,14.6 26.4,15.3 "
        "C 27.3,15.5 27.3,17.3 26.4,17.6 "
        "Q 20.0,18.4 13.6,17.6 "
        "C 12.7,17.3 12.7,15.5 13.6,15.3 Z"
    )

    halo = ""
    if side == "b":
        halo = f"""      <!-- Subtle left-biased ambient separation halo for dark squares -->
      <g fill="none" stroke="url(#c2-b-halo)" stroke-linejoin="round">
        <circle cx="20.0" cy="10.65" r="4.95" stroke-width="1.96"/>
        <path d="{collar_d}" stroke-width="1.90"/>
        <path d="{column_d}" stroke-width="1.96"/>
        <path d="{ped_up}" stroke-width="1.92"/>
        <path d="{ped_low}" stroke-width="1.92"/>
      </g>
"""

    white_col_sh = ""
    white_head_sculpt = ""
    if side == "w":
        white_col_sh = """      <!-- Cool-silver right form shadow on hyperbolic column -->
      <path d="M 20.8,17.8 L 23.5,17.8 C 23.0,19.6 22.9,21.5 23.6,23.6 C 24.5,26.1 26.6,27.9 28.9,29.4
               L 21.8,29.4 C 21.3,26.4 20.9,22.0 20.8,17.8 Z"
            fill="url(#c2-w-sh)"/>"""
        white_head_sculpt = """      <!-- Focused studio specular core on pawn sphere -->
      <ellipse cx="18.10" cy="8.70" rx="1.65" ry="1.25" transform="rotate(-32 18.10 8.70)"
               fill="#FFFFFF" fill-opacity="0.96"/>
      <circle cx="17.75" cy="8.35" r="0.72" fill="#FFFFFF" fill-opacity="1.0"/>"""
    else:
        white_head_sculpt = """      <circle cx="18.25" cy="8.90" r="1.42" fill="{glint}" fill-opacity="0.76"/>""".format(
            glint=p["glint"]
        )

    return f"""  <g id="{side}p">
{sh}
    <g class="piece-body" stroke-linecap="round" stroke-linejoin="round">
{halo}      <!-- Classic Staunton Hyperbolic Concave Turned Column -->
      <path d="{column_d}"
            fill="{p['cyl']}" stroke="{p['stroke']}" stroke-width="1.08"/>
{white_col_sh}

      <!-- Under-collar shadow on upper neck waist -->
      <path d="M 16.0,17.5 L 24.0,17.5 L 23.6,20.0 L 16.4,20.0 Z" fill="{p['drop']}"/>

      <!-- Left curved specular & right rim light following the hyperbolic waist -->
      <path d="M 17.4,19.0 C 17.7,21.2 17.5,23.0 16.8,24.8 C 15.9,26.8 14.3,28.2 12.5,29.3 L 14.8,29.3
               C 16.4,28.0 17.7,26.5 18.4,24.6 C 19.0,22.9 19.0,21.1 18.7,19.0 Z"
            fill="{p['hi']}"/>
      <path d="M 22.8,19.4 C 22.7,21.3 23.0,23.2 23.9,25.0 C 24.9,26.9 26.5,28.2 28.2,29.2"
            fill="none" stroke="{p['rim']}" stroke-width="0.82" stroke-opacity="{p['rim_op']}"/>

      <!-- Turned Neck Collar Ring -->
      <path d="{collar_d}"
            fill="{p['cyl']}" stroke="{p['stroke']}" stroke-width="1.05"/>
      <path d="M 14.3,16.0 Q 20.0,15.4 25.7,16.0"
            fill="none" stroke="{p['ridge']}" stroke-width="0.66" stroke-opacity="{p['ridge_op']}"/>

{pedestal}

      <!-- Fuller 3D Spherical Head with studio key-light glint -->
      <circle cx="20.0" cy="10.65" r="4.95" fill="{p['sphere']}" stroke="{p['stroke']}" stroke-width="1.08"/>
{white_head_sculpt}
      <!-- Subtle bottom-right rim reflection on head sphere -->
      <path d="M 22.0,14.6 A 4.4,4.4 0 0 0 24.2,11.1"
            fill="none" stroke="{p['rim']}" stroke-width="0.76" stroke-opacity="{p['rim_op']}"/>
    </g>
  </g>"""


def apply_inset(piece_xml: str) -> str:
    """Wrap the body & contact shadow inside each <g id=".."> with the uniform inset transform."""
    lines = piece_xml.splitlines()
    assert lines[0].startswith('  <g id="') and lines[-1] == "  </g>"
    inner = "\n".join("  " + ln if ln else "" for ln in lines[1:-1])
    return f'{lines[0]}\n    <g transform="{INSET_TRANSFORM}">\n{inner}\n    </g>\n  </g>'


def main():
    header = """<?xml version="1.0" encoding="UTF-8"?><!--
Original Modern 2.5D Staunton Chess Sprite (MIT License).
Optional high-clarity Staunton set authored from scratch for agi-chess with
sculptural turned two-tier pedestals, cold-silver & gunmetal-copper studio
lighting, coordinate-safe inset margins, and baked multi-ellipse contact
shadows (zero SVG <filter>). Compatible with cm-chessboard 40x40 sprite (#wk..#bp).
-->
<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40" viewBox="0 0 40 40" version="1.1">
"""
    builders = {
        "k": build_king,
        "q": build_queen,
        "r": build_rook,
        "b": build_bishop,
        "n": build_knight,
        "p": build_pawn,
    }
    pieces_xml = []
    for side in ("w", "b"):
        for piece in ("k", "q", "r", "b", "n", "p"):
            pieces_xml.append(apply_inset(builders[piece](side)))

    svg_text = header + build_defs() + "\n" + "\n".join(pieces_xml) + "\n</svg>\n"
    OUT_SVG.write_text(svg_text, encoding="utf-8")
    print(f"Wrote {OUT_SVG} ({OUT_SVG.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
