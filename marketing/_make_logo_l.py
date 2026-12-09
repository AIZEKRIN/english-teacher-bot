'''One-off generator for the abstract L + sound-wave logo.'''

from __future__ import annotations

import math
import os

from PIL import Image, ImageDraw

SIZE = 512
RADIUS = 116
BG_TOP = (0x6C, 0x5C, 0xE7)
BG_BOTTOM = (0x48, 0x34, 0xD4)
WHITE = (255, 255, 255, 255)
AMBER = (0xFF, 0xB0, 0x20, 255)

STEM = (150, 120, 230, 392)
FOOT = (150, 312, 390, 392)
BAR_RADIUS = 40

WAVE_X0, WAVE_X1 = 252, 404
WAVE_CY, WAVE_AMP, WAVE_PERIODS = 206, 30, 1.5
WAVE_WIDTH = 20


def wave_points(samples=60):
    pts = []
    span = 2 * math.pi * WAVE_PERIODS
    for i in range(samples + 1):
        t = i / samples
        x = WAVE_X0 + (WAVE_X1 - WAVE_X0) * t
        y = WAVE_CY + WAVE_AMP * math.sin(span * t)
        pts.append((x, y))
    return pts


def diagonal_gradient():
    img = Image.new('RGBA', (SIZE, SIZE))
    px = img.load()
    denom = 2 * (SIZE - 1)
    for y in range(SIZE):
        for x in range(SIZE):
            t = (x + y) / denom
            px[x, y] = (
                round(BG_TOP[0] + (BG_BOTTOM[0] - BG_TOP[0]) * t),
                round(BG_TOP[1] + (BG_BOTTOM[1] - BG_TOP[1]) * t),
                round(BG_TOP[2] + (BG_BOTTOM[2] - BG_TOP[2]) * t),
                255,
            )
    return img


def rounded_mask():
    mask = Image.new('L', (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, SIZE - 1, SIZE - 1], radius=RADIUS, fill=255)
    return mask


def render_png(path, points):
    base = diagonal_gradient()
    base.putalpha(rounded_mask())
    canvas = Image.new('RGBA', (SIZE, SIZE), (0, 0, 0, 0))
    canvas.alpha_composite(base)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(STEM, radius=BAR_RADIUS, fill=WHITE)
    draw.rounded_rectangle(FOOT, radius=BAR_RADIUS, fill=WHITE)
    draw.line(points, fill=AMBER, width=WAVE_WIDTH, joint='curve')
    r = WAVE_WIDTH / 2
    for end in (points[0], points[-1]):
        draw.ellipse([end[0] - r, end[1] - r, end[0] + r, end[1] + r], fill=AMBER)
    canvas.save(path, 'PNG')


def render_svg(path, points):
    d = 'M ' + ' L '.join(f'{x:.1f} {y:.1f}' for x, y in points)
    svg = f'''<svg xmlns='http://www.w3.org/2000/svg' width='512' height='512' viewBox='0 0 512 512' role='img' aria-label='Liana logo'>
  <defs>
    <linearGradient id='violet' x1='0' y1='0' x2='1' y2='1'>
      <stop offset='0' stop-color='#6C5CE7'/>
      <stop offset='1' stop-color='#4834D4'/>
    </linearGradient>
  </defs>
  <rect width='512' height='512' rx='116' fill='url(#violet)'/>
  <rect x='{STEM[0]}' y='{STEM[1]}' width='{STEM[2] - STEM[0]}' height='{STEM[3] - STEM[1]}' rx='{BAR_RADIUS}' fill='#FFFFFF'/>
  <rect x='{FOOT[0]}' y='{FOOT[1]}' width='{FOOT[2] - FOOT[0]}' height='{FOOT[3] - FOOT[1]}' rx='{BAR_RADIUS}' fill='#FFFFFF'/>
  <path d='{d}' fill='none' stroke='#FFB020' stroke-width='{WAVE_WIDTH}' stroke-linecap='round' stroke-linejoin='round'/>
</svg>
'''
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(svg)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    points = wave_points()
    render_png(os.path.join(here, 'logo_l.png'), points)
    render_svg(os.path.join(here, 'logo_l.svg'), points)
    print('saved logo_l.png and logo_l.svg in', here)


if __name__ == '__main__':
    main()

