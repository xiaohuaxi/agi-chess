#!/usr/bin/env python3
"""Build Original Sculpted 2.5D Staunton SVG Sprite (MIT License).

Default broadcast-grade sculpted Staunton chess set authored from scratch for
agi-chess in a 40x40 cm-chessboard sprite coordinate system (#wk .. #bp).
Features porcelain-ivory (white) and gunmetal-steel + warm-copper (black)
studio lighting, coordinate-safe isotropic inset margins (baseline y ~34.8,
minY >= 2.5, minX >= 4.8), and baked multi-ellipse contact shadows (zero
SVG <filter>). Run with Python 3 to rebuild pieces-staunton.svg deterministically.
"""
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, indent, tostring

OUT_SVG = Path(__file__).resolve().with_name("pieces-staunton.svg")

# Uniform 5.2% isotropic inset around square center so all 12 pieces clear
# a8/a1 rank coordinates and a-h file coordinates while preserving stature
# (big-piece width ~75.1%, height ~77.0%..80.7%, baseline y ~34.8).
INSET_SCALE = 0.948
INSET_TX = 1.04
INSET_TY = 1.36
INSET_TRANSFORM = f"translate({INSET_TX:.2f} {INSET_TY:.2f}) scale({INSET_SCALE:.3f})"

SVG_HEADER = """<?xml version="1.0" encoding="UTF-8"?><!--
Original Sculpted 2.5D Staunton Chess Sprite (MIT License).
Default broadcast-grade sculptural Staunton set authored from scratch for
agi-chess with porcelain-ivory & gunmetal-copper studio lighting, coordinate-safe
inset margins, and baked multi-ellipse contact shadows (zero SVG <filter>).
Compatible with cm-chessboard 40x40 sprite (#wk..#bp).
-->
"""

svg = Element(
    'svg',
    xmlns='http://www.w3.org/2000/svg',
    width='40',
    height='40',
    viewBox='0 0 40 40',
    version='1.1',
)
defs = SubElement(svg, 'defs')


def num(x):
    return f'{x:.4f}'.rstrip('0').rstrip('.') if isinstance(x, float) else str(x)


def paint(c):
    if c == '-':
        return 'none'
    if c.startswith('#'):
        return c
    return f'url(#as-{side}-{c})'


def gradient(name, stops, axes=None):
    typ = 'radial' if axes and 'cx' in axes else 'linear'
    grad = SubElement(defs, typ + 'Gradient', id=f'as-{side}-{name}', **(axes or {}))
    for spec in stops.split():
        pos, color, *opacity = spec.split(':')
        s = SubElement(grad, 'stop', offset=pos + '%', **{'stop-color': '#' + color})
        if opacity:
            s.set('stop-opacity', opacity[0])


def palette():
    global ink, hi, edge, low
    ink, hi, edge, low = (
        ('#1D242E', '#FFFFFF', '#F8FDFF', '#5B6A7D')
        if white
        else ('#0B0E13', '#D3E3F2', '#CE8E60', '#10151D')
    )
    down = dict(x1='0', x2='0', y1='0', y2='1')
    diag = dict(x1='0', x2='.72', y1='0', y2='1')

    def grad(n, w, b, axes=None):
        gradient(n, w if white else b, axes)

    grad(
        'porcelain',
        '0:94A4B7 5:DCE5EF 17:FFFFFF 29:FFFFFF 46:E9EEF3 60:DDE4EC 79:A5B3C4 88:99A6B6 98:D6E0EA 100:FFFFFF',
        '0:95AEC5 5:4A5563 14:4D5663 23:454F5D 40:2C333E 55:252B33 74:13171D 85:14181F 94:302827 100:B7774C',
    )
    grad(
        'turn',
        '0:8F9DAF 4:CAD5E1 12:F4F9FF 23:FFFFFF 35:F4F7FA 54:E6EAEE 74:B2BDCB 86:919EB0 94:B8C4D1 100:F5FAFF',
        '0:B0C2D2 5:515C69 12:5E6B7C 22:4D5663 40:353E4B 55:252B33 73:151920 84:13171D 93:41312D 100:BA7A52',
    )
    grad(
        'flange',
        '0:69788B 9:A3B1C0 22:E8F0F7 39:D2DDE8 66:98A6B7 85:667486 100:A4B3C3',
        '0:424D5B 8:252B33 22:353D49 45:1E232B 70:0F1117 89:16191F 100:774831',
    )
    grad(
        'line',
        '0:8394A5 15:FFFFFF 36:FFFFFF 65:D8E3EE 91:AABBCE 100:FFFFFF',
        '0:6F4F42 12:D99A6A 26:E9B285 52:AD6D48 73:66402E 93:CE8E60 100:875133',
    )
    grad(
        'orb',
        '0:FFFFFF 16:FFFFFF 37:EFF4F9 57:DCE4ED 76:B2BDCB 89:91A0B4 100:C2CBD7',
        '0:78899D 18:566373 42:394350 61:252B33 80:13171D 92:12151B 100:3E302D',
        dict(cx='.33', cy='.255', r='.76', fx='.305', fy='.23'),
    )
    grad(
        'crest',
        '0:E4EDF6 18:FFFFFF 34:F1F6FB 56:D2DCEA 77:99A6B6 94:BAC5D2 100:FFFFFF',
        '0:8596AC 15:526071 36:303948 60:212933 81:13171D 96:473732 100:AD6E49',
    )
    grad(
        'cut',
        '0:FFFFFF 40:E6EAEE 76:9CABBE 100:768599',
        '0:708090 39:414D5C 78:1A2029 100:11141B',
        diag,
    )
    grad(
        'facet',
        '0:FFFFFF 46:F6FAFF 80:C4D0DC 100:AAB7C8',
        '0:8A9AAE 26:566372 65:303844 100:1A2029',
        diag,
    )
    grad(
        'bevel',
        '0:FFFFFF 23:FFFFFF 50:E1E7EE 100:9CABBE',
        '0:93A7BB 21:556373 49:303947 100:14181E',
        down,
    )
    grad(
        'soft',
        '0:354259:.67 55:556881:.22 100:536883:0',
        '0:060910:.95 55:0A0D14:.52 100:0B0E14:0',
        down,
    )
    grad(
        'round',
        '0:FFFFFF:.58 24:FFFFFF:.07 53:FFFFFF:0 85:38465E:.21 100:1D242E:.47',
        '0:B5C7D8:.28 25:AFC6DB:.04 50:1D222C:0 85:06080D:.31 100:05060B:.78',
        down,
    )
    grad(
        'beam',
        '0:FFFFFF:0 25:FFFFFF:.98 62:FFFFFF:.88 100:FFFFFF:0',
        '0:BFD4E8:0 25:C3D6E9:.83 62:99AFC5:.55 100:7288A3:0',
    )
    grad(
        'ember',
        '0:FFFFFF:0 60:F7FCFF:.95 100:FFFFFF:.46',
        '0:AC603C:0 65:CE8E60 100:B7774C:.4',
    )
    grad(
        'glint',
        '0:FFFFFF 24:FFFFFF:.9 100:FFFFFF:0',
        '0:E1EFFF:.92 20:C3D2E5:.53 100:D2DDEE:0',
        dict(cx='.5', cy='.5', r='.5'),
    )


def shape(tag, fill, stroke, width, alpha, **kw):
    attr = {k: num(v) for k, v in kw.items()}
    attr['fill'] = paint(fill)
    if stroke:
        attr.update(stroke=paint(stroke), **{'stroke-width': num(width)})
    if alpha != 1:
        attr['opacity'] = num(alpha)
    return SubElement(layer, tag, attr)


def path(d, f='turn', s=None, w=1, a=1):
    return shape('path', f, s, w, a, d=d)


def line(d, c, w=.45, a=1):
    path(d, '-', c, w, a)


def ellipse(x, y, rx, ry, f, s=None, w=1, a=1, rotation=0):
    t = {'transform': f'rotate({rotation} {x} {y})'} if rotation else {}
    return shape('ellipse', f, s, w, a, cx=x, cy=y, rx=rx, ry=ry, **t)


def relief(d, f='turn', w=1, shade='round'):
    path(d, f, ink, w)
    path(d, shade)
    line(d, ink, w)


def shade(small):
    # Nested contact ellipses. The last, densest layers sit directly under the foot.
    r = 12 if small else 15.65
    for i in range(14):
        t = i / 13
        ellipse(
            21.48 - 1.03 * t,
            35.14 - .76 * t,
            r + 2.25 - 3.8 * t,
            3.01 - 1.97 * t,
            '#180F10',
            a=.021 + .109 * t * t,
        )


def ball(x, y, r, sw=.88):
    ellipse(x, y, r, r, 'orb', ink, sw)

    def pt(a, b):
        return f'{num(x + a * r)} {num(y + b * r)}'

    path(f'M{pt(.92, -.14)} Q{pt(1, .72)} {pt(-.04, .92)} Q{pt(.71, .61)} {pt(.92, -.14)}Z', 'ember', a=.93)
    path(f'M{pt(-.91, -.04)} Q{pt(-.77, -.88)} {pt(.02, -.91)} Q{pt(-.62, -.73)} {pt(-.91, -.04)}Z', hi, a=.76)
    ellipse(x - .39 * r, y - .49 * r, .38 * r, .25 * r, 'glint', rotation=-33)
    ellipse(x - .39 * r, y - .513 * r, .16 * r, .083 * r, hi, a=.93, rotation=-33)


def plinth(pawn=False):
    global layer
    parent = layer
    if pawn:
        layer = SubElement(layer, 'g', transform='translate(4.8 3.475) scale(.76 .9)')
    # Ebonised lower lip and a fine inlaid wire, beneath the convex torus.
    d = 'M5.75 30.63 Q4.7 31.29 4.7 32.72 C4.7 35.41 35.3 35.41 35.3 32.72 Q35.3 31.29 34.25 30.63 Z'
    path(d, 'flange', ink, 1.04)
    line('M5.49 32.48 C6.4 34.51 33.6 34.51 34.51 32.48', 'line', .55)
    d = 'M10.04 26.5 C7.84 26.95 5.49 28.79 5.49 30.87 C5.49 33.53 34.51 33.53 34.51 30.87 C34.51 28.79 32.16 26.95 29.96 26.5 Z'
    relief(d, 'turn', .91)
    path('M6.16 30.95 Q8.5 29.04 18.9 29.3 Q8.04 27.73 6.16 30.95Z', 'beam')
    path('M6.64 31.02 Q8.73 29.62 13.32 29.89 Q8.96 29.94 6.64 31.02Z', hi, a=.57)
    path('M28.26 28.12 Q33.1 28.79 33.83 31.07 Q33.37 28.46 28.26 28.12Z', 'ember')
    line('M6.37 31.12 C9.41 32.8 30.65 32.8 33.63 31.12', 'line', .28, .8)
    d = 'M10.1 25.89 C8.64 26.21 8.06 26.78 8.06 27.5 C8.06 29.53 31.94 29.53 31.94 27.5 Q31.94 26.31 29.9 25.89Z'
    relief(d, 'flange', .8)
    path('M8.82 27.01 Q10.09 27.74 16.94 27.99 Q11.01 27.4 10.11 26.88Z', 'beam')
    line('M8.75 27.34 C10.2 28.82 29.8 28.82 31.25 27.34', 'line', .41)
    layer = parent


def stem(pawn=False):
    if pawn:
        d = 'M16 18.72 C16.54 23.17 14.74 25.35 12.53 27.12 C11.42 28.54 28.58 28.54 27.47 27.12 C25.26 25.35 23.46 23.17 24 18.72Z'
        shadow = 'M16.43 20.07 L23.57 20.07 Q23.34 22.29 24.57 24.48 Q19.59 25.27 15.41 24.49 Q16.66 21.97 16.43 20.07Z'
        shine = 'M17.31 21.13 Q17.43 25 13.4 27.19 Q18.39 25.73 17.31 21.13Z'
        rim = 'M23.26 21.38 Q22.56 25.66 26.77 27.2 Q23.84 24.91 23.26 21.38Z'
    else:
        d = 'M14.46 16.55 C14.88 21.79 12.53 24.28 10.01 26.14 C8.27 27.87 31.73 27.87 29.99 26.14 C27.47 24.28 25.12 21.79 25.54 16.55Z'
        shadow = 'M14.94 18 H25.06 Q25.07 20.5 26.31 22.72 Q19 23.36 13.69 22.72 Q14.94 20.5 14.94 18Z'
        shine = 'M16 19.28 Q16.09 23.9 11.03 26.13 Q17.18 24.58 16 19.28Z'
        rim = 'M24.15 19.69 Q23.24 24.2 29.07 26.32 Q25.08 23.7 24.15 19.69Z'
    path(d, 'porcelain', ink, 1.03)
    path(shine, 'beam', a=.83)
    path(rim, 'ember')
    path(shadow, 'soft')


def collar(y, small=False):
    global layer
    parent = layer
    scale = '.785 .87' if small else '1 1'
    layer = SubElement(layer, 'g', transform=f'translate(20 {y}) scale({scale})')
    relief('M-6.13 -1.15 Q-8.72 -.92 -8.72 .33 C-8.72 2.89 8.72 2.89 8.72 .33 Q8.72 -.92 6.13 -1.15Z', 'turn', .94)
    path('M-7.95 .36 Q-6.26 -.7 -.07 .14 Q-5.08 -.07 -7.95 .36Z', 'beam')
    line('M5.14 -.28 Q7.63 -.26 8 .33', 'ember', .43)
    line('M-7.48 1.03 C-4.57 2.15 4.57 2.15 7.48 1.03', 'line', .32)
    layer = parent


def pawn():
    plinth(True)
    stem(True)
    collar(19.27, True)
    ball(20, 12.53, 6.38, 1.04)
    if white:
        path('M14.62 11.44 A5.56 5.56 0 0 1 21.72 7.32 C17.82 7.52 18.72 10.53 14.62 11.44Z', '#C2D3E5', a=.86)
        ellipse(17.16, 9.14, 1.65, .77, hi, rotation=-38)
        ellipse(15.54, 10.98, .34, .33, hi)
        path('M15.54 15.02 Q19.87 18.99 25.26 13.83 Q22.17 20.71 15.54 15.02Z', '#F5FAFF', a=.48)
    else:
        path('M14.44 12.05 Q16.49 13.28 18.92 11.42 Q16.41 14.14 14.44 12.05Z', '#8799AF', a=.32)
        ellipse(15.68, 10.77, .3, .29, hi)


def band():
    relief('M11.47 14.42 Q11.31 16.38 13.24 17.03 C16.15 17.93 23.85 17.93 26.76 17.03 Q28.69 16.38 28.53 14.42Z', 'flange', .77)
    line('M12.43 15.54 C14.25 17.13 25.75 17.13 27.57 15.54', 'line', .58)


def king():
    plinth()
    stem()
    collar(17.94)
    band()
    path('M18.21 1.78 H21.79 L21.59 3.94 L24.34 3.7 V6.59 L21.55 6.35 L21.8 9.25 H18.2 L18.45 6.35 L15.66 6.59 V3.7 L18.41 3.94Z', 'cut', ink, 1.06)
    path('M18.71 2.34 H21.21 L20.68 3.04 H19.35 L19.25 4.65 L16.17 4.99 V4.22 L18.9 4.46Z', hi, a=.87)
    path('M20.63 3.02 L21.21 2.34 L21.06 4.54 L23.77 4.25 L23.08 5.01 L20.65 4.79Z', 'ember')
    path('M23.78 6.04 L21.01 5.78 L21.28 8.53 L20.52 7.9 L20.56 5.36 L23.09 5.41Z', low, a=.76)
    # Domed coronet with a raised central lobe.
    d = (
        'M11.7 15.05 C10.6 13.37 7.78 11.83 8.18 9.84 C8.73 7.1 13.48 7.62 16.51 8.85 '
        'H23.49 C26.52 7.62 31.27 7.1 31.82 9.84 C32.22 11.83 29.4 13.37 28.3 15.05 Q20 16.31 11.7 15.05Z'
    )
    path(d, 'crest', ink, 1.04)
    path('M8.95 10.51 Q8.85 7.69 15.48 9.07 L12.87 9.76 Q9.95 9.08 8.95 10.51Z', hi, a=.91)
    path('M9.62 10.65 Q12.42 10.44 14.52 14.22 Q10.97 11.14 9.62 10.65Z', 'cut')
    path('M24.73 9.12 Q29.74 7.26 31.06 9.86 Q29.18 8.61 25.57 9.92Z', 'beam')
    path('M31.18 9.85 Q31.46 11.26 27.38 14.49 Q30.24 10.71 31.18 9.85Z', 'ember')
    path('M30.23 10.36 Q27.63 10.12 25.45 14.23 Q27.07 10.02 30.23 10.36Z', 'flange')
    path('M11.85 14.19 Q10.69 12.61 9.71 11.95 Q11.32 12.09 13.6 14.36Z', 'flange', a=.68)
    path('M16.85 14.59 C13.25 9.96 14.83 7.72 20 7.72 C25.17 7.72 26.75 9.96 23.15 14.59Z', 'orb', ink, .88)
    path('M15.87 10.86 Q16.02 8.16 21.01 8.52 Q17.49 9.03 15.87 10.86Z', 'beam')
    path('M24.21 10.45 Q24.42 12.14 22.43 14.01 Q23.7 11.57 24.21 10.45Z', 'ember')
    path('M11.78 15.01 Q20 12.89 28.22 15.01 Q20 16.64 11.78 15.01Z', 'porcelain', ink, .71)
    line('M13.22 14.96 Q20 13.77 26.78 14.96', 'line', .39)


def queen():
    plinth()
    stem()
    collar(17.94)
    band()
    d = (
        'M6.94 7.14 Q7.78 10.59 11.57 14.87 Q20 16.31 28.43 14.87 Q32.22 10.59 33.06 7.14 '
        'Q24.79 13.92 26.89 5.08 Q22.91 14.22 20 3.71 Q17.09 14.22 13.11 5.08 Q15.21 13.92 6.94 7.14Z'
    )
    path(d, 'turn', ink, 1.01)
    path('M10.99 10.61 Q12.37 11.65 13.41 10.52 L15.35 14.09Z', low, a=.82)
    path('M15.69 10.08 Q17.08 10.76 18.23 9.5 L19.36 13.89Z', low, a=.79)
    path('M21.77 9.5 Q22.92 10.76 24.31 10.08 L20.64 13.89Z', low, a=.89)
    path('M26.59 10.52 Q27.63 11.65 29.01 10.61 L24.65 14.09Z', 'ember')
    path('M14.01 8.72 L15.8 11.84 L18.51 13.89 L16 13.62Z', 'facet')
    path('M20 6.59 L21.34 9.11 L20 13.36 L18.66 9.11Z', 'facet')
    path('M25.99 8.72 L24.2 11.84 L21.49 13.89 L24 13.62Z', 'cut')
    line('M12.28 14.51 Q20 12.65 27.72 14.51', ink, .63)
    line('M12.71 14.74 Q20 13.17 27.29 14.74', 'line', .45)
    line('M8.48 9.12 Q9.97 12.01 11.89 14.36', hi, .44, .87)
    line('M31.52 9.12 Q30.03 12.01 28.11 14.36', edge, .44, .87)
    for x, y, r in [(6.92, 6.94, 1.85), (13.06, 5.01, 1.94), (20, 4.08, 2.0), (26.94, 5.01, 1.94), (33.08, 6.94, 1.85)]:
        ball(x, y, r, .92)


def bishop():
    plinth()
    stem()
    collar(18.88)
    ball(20, 4.75, 2.23, .95)
    d = (
        'M20 6.04 C17.11 7.83 11.46 10.39 11.46 14.79 Q11.46 17.47 14.48 18.33 '
        'Q20 19.41 25.52 18.33 Q28.54 17.47 28.54 14.79 Q28.54 12.28 26.08 10.02 '
        'L20.52 14.85 Q19.66 15.47 18.94 14.73 Q18.26 14.06 18.97 13.25 L23.59 8.17 Q22.01 7.26 20 6.04Z'
    )
    path(d, 'porcelain', ink, 1.03)
    path('M12.26 15.84 Q11.33 11.63 19.58 7.22 Q14.38 11.02 12.26 15.84Z', hi, a=.8)
    path('M13.42 15.76 Q14.36 11.5 19.95 8.01 Q15.56 12.22 15.41 15.52Z', 'beam', a=.51)
    path('M27.28 12.64 Q29.62 17.4 23.3 17.98 Q27.43 16.52 27.28 12.64Z', 'ember')
    path('M18.56 15.08 Q17.38 14.3 18.57 12.95 L22.75 8.49 L18.16 12.54 Q16.68 14.63 18.56 15.08Z', low, a=.76)
    line('M19.12 15.56 Q19.96 16.21 21.14 15.24 L26.17 10.98', hi, .63, .93)
    line('M13.05 17.56 Q20 14.93 26.95 17.56', ink, .79)
    line('M13.88 17.87 Q20 15.87 26.12 17.87', 'line', .53)


def rook():
    plinth()
    path('M10.97 13.77 C11.66 19.56 11.12 23.15 9.42 26.19 C8.86 27.92 31.14 27.92 30.58 26.19 C28.88 23.15 28.34 19.56 29.03 13.77Z', 'porcelain', ink, 1.04)
    path('M11.64 15.34 H28.36 V20.28 H11.64Z', 'soft')
    path('M12.43 16.31 Q13.13 22.12 11.07 24.89 Q14.06 23.28 12.43 16.31Z', 'beam')
    path('M27.7 16.17 Q26.28 23.18 29.07 25.07 Q27.84 21.7 27.7 16.17Z', 'ember')
    line('M10.28 25.77 Q20 24.12 29.72 25.77', ink, .73)
    line('M10.49 26.18 Q20 24.87 29.51 26.18', 'line', .57)
    relief('M8.02 11.27 L10.65 15.48 Q20 17.02 29.35 15.48 L31.98 11.27Z', 'flange', .91)
    line('M10.76 14.53 Q20 15.98 29.24 14.53', 'line', .59)
    d = (
        'M6.22 3.38 H12.99 V7.87 H16.61 V3.38 H23.39 V7.87 H27.01 V3.38 H33.78 '
        'V11.94 Q20 14.04 6.22 11.94Z'
    )
    path(d, 'turn', ink, 1.08)
    for x in [6.77, 17.16, 27.56]:
        path(f'M{x} 3.98 h5.68 l-.95 1.13 h-3.8Z', 'bevel')
        path(f'M{x} 3.98 l.93 1.13 v4.55 l-.93 -.87Z', hi, a=.65)
        path(f'M{num(x + 5.68)} 3.98 l-.95 1.13 v4.6 l.95 -.85Z', low, a=.61)
    path('M6.81 10.05 Q20 11.73 33.19 10.05 V11.46 Q20 13.41 6.81 11.46Z', 'soft')
    line('M6.86 10.13 Q20 11.87 33.14 10.13', ink, .61)
    line('M7.16 10.61 Q20 12.29 32.84 10.61', 'line', .48)
    line('M33 4.88 V9.59', edge, .39, .76)


def knight():
    plinth()
    # Far ear, then the swept outline of the mane.
    path('M11.84 8.22 Q9.92 5.96 10.27 3.44 Q13.23 3.91 14.77 7.31Z', 'cut', ink, .96)
    path('M10.92 4.35 Q12.65 5.55 13.07 6.74 L11.82 6.94Z', low)
    mane = (
        'M16.83 5.81 Q21.56 3.63 27.52 7.09 L25.78 7.38 '
        'Q31.3 9.64 32.89 13.64 L30.95 13.11 Q34.28 16.21 34.74 20.68 L33.2 19.78 '
        'Q34.64 23.3 33.78 27.06 L23.36 26.04Z'
    )
    path(mane, 'cut', ink, 1)
    path('M19.3 5.6 Q22.6 4.93 25.35 6.56 Q22.27 5.82 19.3 5.6Z', hi, a=.71)
    path('M22.63 6.68 Q29.28 8.24 31.57 12.5 Q26.58 8.11 22.63 6.68Z', 'facet')
    path('M23.87 8 Q30.03 10.84 33.74 19.22 Q30.52 15.32 26.89 13.62Z', 'facet')
    path('M27.93 14.57 Q34.09 18.72 33.61 25.28 Q31.46 20.21 28.44 19.29Z', 'bevel')
    path('M29.4 20.08 Q32.81 22.93 33.11 26.27 L29.47 25.79Z', 'cut')
    for d in [
        'M24.59 7.47 Q28.48 8.68 31.57 12.46',
        'M28.96 12.74 Q32.85 15.15 33.79 19.13',
        'M30.93 18.26 Q33.85 21.11 33.42 25.23',
    ]:
        line(d, 'ember', .51)
    # The ears and poll flow into a convex crest and a concave throat.
    d = (
        'M14.31 6.44 Q15.17 3.81 17.78 2.97 Q18.77 4.5 18.44 6.21 '
        'C26.39 6.56 30.27 14.16 30.01 21.47 Q29.88 24.67 31.32 26.64 '
        'Q20.34 27.77 9.57 26.55 C10.76 22.04 17.27 20.14 17.79 15.27 '
        'Q16.31 16.49 14.37 16.12 L10.64 18.23 Q9.43 20.91 7.31 19.72 '
        'L5.52 18.65 Q4.61 17.97 5.1 15.56 L10.26 9.73 Q10.64 8.47 11.68 7.9 '
        'L9.52 8.12 Q11.03 5.56 14.31 6.44Z'
    )
    path(d, 'porcelain', ink, 1.03)
    path('M17.12 19.15 Q19.77 15.9 19.21 9.39 C27.18 13.45 21.91 21.73 11.02 25.84Z', 'cut')
    path('M11.17 25.94 C18.66 20.76 22.16 19.97 22.82 14.14 Q24.24 20.53 14.24 26.39Z', 'facet')
    path('M15.03 26.48 Q24.51 19.95 23.32 13.2 Q28.85 20.35 19.93 26.71Z', 'porcelain', a=.66)
    path('M16.15 26.35 Q23.87 20.91 23.51 15.72 Q24.58 21.59 16.15 26.35Z', 'beam')
    path('M19.32 7.06 Q29.46 10.27 28.4 25.79 Q25.66 10.6 19.32 7.06Z', 'cut')
    path('M20.45 7.09 C28.54 9.8 29.33 17.81 29.5 24.43 Q28.48 11.91 20.45 7.09Z', 'ember')
    path('M19.39 7.33 Q25.83 10.36 26.74 19.69 Q24.49 10.84 19.39 7.33Z', 'beam')
    # Sculpted cheek and jaw, with a shadow cutting into the throat.
    path('M9.17 18.15 L13.67 14.15 Q14.27 11.31 18.11 9.6 C22.97 9.26 21.08 16.29 17.91 16.14 Q16.62 16.55 14.36 15.62Z', 'cut')
    path('M13.63 14.38 C14.88 12.23 17.35 9.66 19.26 10.34 C20.71 10.95 18.68 13.57 17.08 14.29 Q15.55 15.1 13.63 14.38Z', 'facet')
    path('M14.42 13.74 Q16.24 10.21 18.6 10.48 Q16.76 11.02 14.42 13.74Z', 'beam')
    path('M15.41 15.29 Q19.36 13.75 20.01 11.28 Q19.61 14.4 15.41 15.29Z', 'ember', a=.83)
    path('M13.39 14.94 Q16.53 17.84 20.85 12.8 Q18.59 17.99 13.39 14.94Z', ink, a=.94)
    path('M9.99 16.99 L13.44 14.3 L13.92 15.42 L10.52 17.31Z', 'flange')
    path('M5.28 16.36 L10.83 10.07 L14.03 9.71 L12.57 12.41 L8.65 15.54Z', 'facet')
    path('M6.14 15.55 L10.88 10.25 L11.88 10.41Z', hi, a=.78)
    path('M9.31 15.53 Q11.65 12.08 13.74 11.43 Q12.26 13.96 9.31 15.53Z', low, a=.62)
    # Muzzle, nostril and lower lip.
    path('M5.54 16.04 Q6.89 13.5 9.43 15.61 L10.13 17.93 Q9.14 20.23 7.46 19.21 L5.62 18.11Z', 'cut')
    path('M5.99 17.31 Q6.07 14.74 8.56 15.63 Q7.14 16.11 6.83 17.41Z', ink)
    line('M6.15 15.9 Q7.16 14.48 8.61 15.36', hi, .39, .9)
    path('M6.44 18.52 Q8.26 17.97 9.67 16.97 Q9.29 18.34 7.38 19Z', ink)
    line('M7.98 19.04 L9.36 18.39', 'line', .33)
    # Near ear, brow ridge, inset eye with a pinpoint reflection.
    path('M14.68 7.18 Q15.21 4.98 17.49 3.75 Q18.13 5.45 17.57 7.86Z', 'facet')
    path('M15.31 7.26 Q15.95 5.56 17.21 4.67 Q16.74 5.63 16.94 7.77Z', ink, a=.9)
    path('M10.94 9.59 Q12.13 7.32 15.22 8.21 L17.19 9.01 Q14.09 8.61 10.94 9.59Z', 'bevel')
    path('M11.87 10.24 Q13.48 8.52 16.43 9.33 Q15.36 9.55 14.49 10.74 Q12.92 11.82 11.87 10.24Z', ink)
    line('M12.08 9.7 Q13.61 8.28 16.08 9.02', hi, .44, .86)
    ellipse(13.38, 10.02, .53, .36, '#FFFFFF', rotation=-23)
    line('M12.96 11.39 Q14.12 11.85 15.5 10.24', 'line', .34)
    # Turned mounting lip at the base of the bust.
    relief('M9.59 25.47 Q20 24.23 30.42 25.47 Q31.67 25.93 31.03 26.81 C29.27 28.16 10.73 28.16 8.97 26.81 Q8.33 25.93 9.59 25.47Z', 'turn', .78)
    line('M9.61 26.18 Q20 25.23 30.39 26.18', 'line', .46)


def main():
    global side, white, layer
    for side in 'wb':
        white = side == 'w'
        palette()
        for code, draw in zip('kqrbnp', (king, queen, rook, bishop, knight, pawn)):
            piece_g = SubElement(
                svg, 'g', id=side + code, **{'stroke-linejoin': 'round', 'stroke-linecap': 'round'}
            )
            layer = SubElement(piece_g, 'g', transform=INSET_TRANSFORM)
            shade(code == 'p')
            draw()

    indent(svg)
    OUT_SVG.write_text(SVG_HEADER + tostring(svg, encoding='unicode') + '\n', encoding='utf-8')
    print(f"Wrote {OUT_SVG} ({OUT_SVG.stat().st_size} bytes)")


if __name__ == '__main__':
    main()
