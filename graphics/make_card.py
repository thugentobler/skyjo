import numpy as np, math, sys
from scipy.spatial import Voronoi

W, H = 451, 678
X0, Y0, X1, Y1 = 38, 36, 413, 642      # inner coloured area
CX, CY = 225, 339

def cells(seed=7):
    rng = np.random.default_rng(seed)
    pts = []
    step = 52
    for y in np.arange(Y0-step, Y1+step, step*0.9):
        for x in np.arange(X0-step, X1+step, step):
            pts.append((x + rng.uniform(-16,16) + (step/2 if int((y-Y0)/(step*.9))%2 else 0),
                        y + rng.uniform(-16,16)))
    pts = np.array(pts)
    vor = Voronoi(pts)
    out = []
    for i, r in enumerate(vor.point_region):
        reg = vor.regions[r]
        if -1 in reg or len(reg) < 3: continue
        poly = vor.vertices[reg]
        c = poly.mean(axis=0)
        if X0-40 < c[0] < X1+40 and Y0-40 < c[1] < Y1+40:
            out.append(poly)
    return out

def svg(value="1", color="#4aa02c", fs_big=300, fs_small=92):
    yc = 450 if fs_big >= 300 else 416
    parts = []
    R = 250
    rng = np.random.default_rng(3)
    for poly in cells():
        c = poly.mean(axis=0)
        d = math.hypot((c[0]-CX)/0.85, (c[1]-CY)/1.25)
        op = max(0.0, 0.78*(1-d/R)) + rng.uniform(-0.04, 0.05)
        op = min(max(op, 0.0), 0.85)
        # slight dark tint for outer cells
        dark = 0.0
        if d > R*0.8: dark = rng.uniform(0, 0.12)
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in poly)
        fill = f'<polygon points="{pts}" fill="#fff" fill-opacity="{op:.2f}"/>'
        if dark:
            fill = f'<polygon points="{pts}" fill="#000" fill-opacity="{dark:.2f}"/>' + fill
        parts.append(fill)
    cell_svg = "\n    ".join(parts)
    # polygon outlines in one path-ish group
    outlines = "\n    ".join(
        '<polygon points="%s"/>' % " ".join(f"{x:.1f},{y:.1f}" for x, y in p) for p in cells())

    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
  <title>Card {value}</title>
  <!-- ============ EDIT HERE ============
       1) Card colour : change the fill on the rect marked CARD COLOUR (any CSS colour)
       2) Card value  : change the text inside <text id="value">
       Everything else (shading, number copies) follows automatically. -->
  <style>
    #value {{ font-family: Georgia, "Times New Roman", serif; font-weight: 700; text-anchor: middle; }}
  </style>
  <defs>
    <text id="value">{value}</text>
    <clipPath id="inner"><rect x="{X0}" y="{Y0}" width="{X1-X0}" height="{Y1-Y0}" rx="14"/></clipPath>
  </defs>

  <!-- card body (CARD COLOUR = fill of the coloured rect below) -->
  <rect x="2" y="2" width="{W-4}" height="{H-4}" rx="30" fill="#fff" stroke="#d9d9d9" stroke-width="1.5"/>
  <rect x="{X0}" y="{Y0}" width="{X1-X0}" height="{Y1-Y0}" rx="14" fill="{color}"/>

  <!-- stained-glass pattern -->
  <g clip-path="url(#inner)">
    {cell_svg}
    <g fill="none" stroke="#fff" stroke-width="2" stroke-opacity="0.9" stroke-linejoin="round">
    {outlines}
    </g>
  </g>

  <!-- corner ovals -->
  <ellipse cx="143" cy="112" rx="100" ry="68" transform="rotate(-9 143 112)" fill="#fff"/>
  <ellipse cx="308" cy="556" rx="100" ry="68" transform="rotate(-9 308 556)" fill="#fff"/>

  <!-- value: top-left -->
  <use xlink:href="#value" href="#value" x="130" y="{150 if fs_small>=90 else 145}" font-size="{fs_small}" fill="#2a2230"/>
  <!-- value: bottom-right (rotated 180°) -->
  <g transform="rotate(180 308 556)">
    <use xlink:href="#value" href="#value" x="295" y="{594 if fs_small>=90 else 589}" font-size="{fs_small}" fill="#2a2230" transform="translate(0 0)"/>
  </g>

  <!-- value: centre (white outline layer first, then the number on top) -->
  <use xlink:href="#value" href="#value" x="{CX}" y="{yc}" font-size="{fs_big}" fill="#fff"
       stroke="#fff" stroke-width="22" stroke-linejoin="round"/>
  <use xlink:href="#value" href="#value" x="{CX}" y="{yc}" font-size="{fs_big}" fill="#2a2230"/>
</svg>'''

# Skyjo colour scheme
def colour(v):
    if v <= -1: return "#2d4fa3"
    if v == 0:  return "#7cc8ec"
    if v <= 4:  return "#4aa02c"
    if v <= 8:  return "#f2d11b"
    return "#e0392b"

if __name__ == "__main__":
    out = "/mnt/user-data/outputs/skyjo_cards"
    open("/mnt/user-data/outputs/card_template.svg", "w").write(svg("1", "#4aa02c"))
    for v in range(-2, 13):
        s = str(v)
        big, small = (300, 92) if len(s) == 1 else (210, 64)
        # top-left/bottom-right y tweak for smaller font handled via fs_small
        open(f"{out}/card_{v}.svg", "w").write(svg(s, colour(v), big, small))
