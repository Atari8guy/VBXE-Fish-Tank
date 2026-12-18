#!/usr/bin/env python3
"""
Milestone 1 data generator for the VBXE fish tank.

Builds everything the 6502 engine loads:
  - 256-entry palette (laid out per the design doc's palette plan)
  - 4 rock colour variants (palette entries 64-95)
  - background 336x240 (water, light shafts, sand, rocks, back coral,
    sunken-ship back half and interior)
  - ship front layer sprite (side wall, portholes, broken ends)
  - foreground coral sprite
  - clownfish: 8 swim frames + 2 turn frames, 32x18, facing right
  - scripted fish path (one loop, 50 fps), with "inside ship" flags
  - VRAM image, XDLs, blitter control block lists
Outputs asm include files, binary data and preview images.
"""
import math, os
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

OUT = os.path.dirname(os.path.abspath(__file__))
W, H = 336, 240
rng = np.random.default_rng(1982)

# ------------------------------------------------------------------ palette
pal = np.zeros((256, 3), dtype=np.int32)

def ramp(i0, n, c0, c1, gamma=1.0):
    for k in range(n):
        t = (k / (n - 1)) ** gamma
        pal[i0 + k] = [round(c0[j] + (c1[j] - c0[j]) * t) for j in range(3)]

WATER0, NWATER = 1, 31
SAND0, NSAND = 32, 32
ROCK0, NROCK = 64, 32
PINK0, NPINK = 96, 11
PURP0, NPURP = 107, 11
ORNG0, NORNG = 118, 10
WOOD0, NWOOD = 128, 24
BRASS0, NBRASS = 152, 8
FISH0 = 160

ramp(WATER0, NWATER, (4, 18, 46), (70, 160, 200), 1.1)
ramp(SAND0, NSAND, (30, 30, 34), (220, 218, 212), 0.95)   # gravel (grey to start)
ROCK_VARIANTS = [
    ("grey",      (22, 22, 26), (205, 205, 210)),
    ("sandstone", (42, 28, 18), (232, 196, 146)),
    ("red",       (36, 12, 10), (214, 112, 86)),
    ("slate",     (14, 20, 32), (146, 172, 198)),
]
ramp(ROCK0, NROCK, ROCK_VARIANTS[0][1], ROCK_VARIANTS[0][2])
ramp(PINK0, NPINK, (60, 8, 30), (255, 160, 200))
ramp(PURP0, NPURP, (26, 8, 48), (205, 150, 255))
ramp(ORNG0, NORNG, (70, 28, 0), (255, 205, 90))
ramp(WOOD0, 12, (8, 10, 14), (92, 104, 116))              # ship: weathered blue-grey resin
ramp(WOOD0 + 11, 13, (92, 104, 116), (210, 208, 196))
ramp(BRASS0, NBRASS, (18, 40, 12), (130, 178, 64))         # ship: moss

# clownfish block (16 entries, 160-175)
FISH_COLS = [
    (8, 6, 6),        # 160 outline black
    (52, 20, 6),      # 161 dark edge
    (120, 38, 0),     # 162 orange ramp...
    (168, 60, 0),
    (210, 86, 6),
    (238, 112, 20),
    (252, 142, 40),
    (255, 178, 80),   # 167
    (140, 140, 150),  # 168 white ramp
    (190, 190, 200),
    (228, 228, 236),
    (255, 255, 255),  # 171
    (4, 4, 8),        # 172 eye
    (90, 30, 4),      # 173 deep orange
    (60, 60, 70),     # 174 grey shadow
    (255, 210, 150),  # 175 highlight
]
for k, c in enumerate(FISH_COLS):
    pal[FISH0 + k] = c

GRAVEL_VARIANTS = [
    ("grey",      (30, 30, 34), (220, 218, 212)),
    ("sandstone", (48, 36, 24), (242, 220, 172)),
    ("red",       (40, 16, 12), (230, 150, 118)),
    ("slate",     (18, 24, 36), (176, 196, 214)),
]
gravel_tables = []
for name, c0, c1 in GRAVEL_VARIANTS:
    t = []
    for k in range(NSAND):
        tt = (k / (NSAND - 1)) ** 0.95
        t.append([round(c0[j] + (c1[j] - c0[j]) * tt) for j in range(3)])
    gravel_tables.append(t)

SPARK0, NSPARK = 208, 8           # water-surface glints, rotated for shimmer
SPARK_COLS = [(110, 190, 225), (140, 210, 238), (180, 228, 248), (220, 244, 255),
              (250, 255, 255), (220, 244, 255), (180, 228, 248), (140, 210, 238)]
for k, c in enumerate(SPARK_COLS):
    pal[SPARK0 + k] = c

rock_tables = []
for name, c0, c1 in ROCK_VARIANTS:
    t = []
    for k in range(NROCK):
        tt = k / (NROCK - 1)
        t.append([round(c0[j] + (c1[j] - c0[j]) * tt) for j in range(3)])
    rock_tables.append(t)

# ------------------------------------------------------------------ helpers
BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16.0

def dither(level, n, ys, xs):
    """level 0..1 -> integer 0..n-1 with ordered dithering."""
    b = BAYER[ys % 4, xs % 4] - 0.5
    v = np.clip(level, 0, 1) * (n - 1) + b * 0.9
    return np.clip(np.round(v), 0, n - 1).astype(np.int32)

YY, XX = np.mgrid[0:H, 0:W]

def blur(a, r):
    return ndimage.gaussian_filter(a.astype(float), r)

def noise2(shape, scale, seed):
    r = np.random.default_rng(seed)
    small = r.random((shape[0] // scale + 3, shape[1] // scale + 3))
    big = ndimage.zoom(small, scale, order=3)[:shape[0], :shape[1]]
    return (big - big.min()) / (big.max() - big.min() + 1e-9)

def shade_mask(mask, r=3.0, light=(-0.7, -0.7), amb=0.35, k=2.2):
    """Height-map shading for a blob mask. Returns 0..1 level inside mask."""
    h = blur(mask, r)
    gy, gx = np.gradient(h)
    lam = amb + 0.45 * h + k * (gx * light[0] + gy * light[1])
    return np.clip(lam, 0, 1)

def shade_dome(mask, amb=0.22, k=0.55, light=(0.6, 0.8), tex=None):
    """Rounded shading: distance-to-edge height per component, lit from top-left."""
    d = ndimage.distance_transform_edt(mask)
    lab, n = ndimage.label(mask)
    if n:
        mx = ndimage.maximum(d, lab, index=np.arange(1, n + 1))
        norm = np.ones(n + 1)
        norm[1:] = np.maximum(mx, 1)
        h = np.sqrt(d / norm[lab])
    else:
        h = d
    h = blur(h, 0.8)
    gy, gx = np.gradient(h)
    lam = amb + 0.40 * h + k * 3.0 * (gx * light[0] + gy * light[1])
    return np.clip(lam, 0, 1)

def blob(cx, cy, rx, ry, seed, rough=0.18):
    r = np.random.default_rng(seed)
    ang = np.arctan2((YY - cy) / ry, (XX - cx) / rx)
    rad = np.hypot((XX - cx) / rx, (YY - cy) / ry)
    f = 1.0
    for k in range(2, 7):
        f = f + rough / k * np.sin(k * ang + r.random() * 6.28)
    return rad < f

# ------------------------------------------------------------------ scene geometry
def sand_top(x):
    return 204 + 3.5 * np.sin(x / 37.0) + 2.0 * np.sin(x / 13.0 + 1.0)

# ship (screen coordinates): aquarium-ornament style wreck, bow to the right
SHIP_OUTLINE = [
    (140, 214), (140, 112), (146, 112), (146, 106), (154, 106), (154, 112), (162, 112), (162, 106),
    (170, 106), (170, 112), (178, 112), (178, 106), (186, 106), (186, 140),
    (246, 142), (260, 140), (276, 134), (292, 124), (306, 114), (316, 106),
    (315, 120), (309, 138), (300, 158), (290, 178), (280, 198), (272, 216), (140, 216),
]
HOLE_Y = 176                       # centre line of the hull holes
FISH_BAND_Y = HOLE_Y - 9           # fish top when inside the ship
BOW_HOLE = (282, HOLE_Y, 22, 16)   # cx, cy, rx, ry  (fish enters here)
STERN_HOLE = (166, HOLE_Y, 22, 16) # fish leaves here
WINDOWS = [(236, HOLE_Y, 6.5), (210, HOLE_Y, 6.5)]
CASTLE_WINDOWS = [(150, 122, 6, 9), (166, 122, 6, 9)]   # x, y, w, h

def poly_mask(points, w=W, h=H):
    from PIL import ImageDraw
    img = Image.new("L", (w, h), 0)
    ImageDraw.Draw(img).polygon(points, fill=255)
    return np.array(img) > 0

hull_mask = poly_mask(SHIP_OUTLINE) & (YY <= sand_top(XX) + 2)
# chipped, uneven outline like a moulded ornament
_d = ndimage.distance_transform_edt(hull_mask)
_n = noise2((H, W), 2, 93)
hull_mask &= ~((_d < 2.5) & (_n > 0.60) & (YY < sand_top(XX) - 8))
hull_mask = ndimage.binary_opening(hull_mask, iterations=1)

# ------------------------------------------------------------------ background
bg = np.zeros((H, W), dtype=np.int32)

# water with light shafts and faint caustics near the top
lev = 0.92 - (YY / (H - 1)) ** 0.9 * 0.78
for x0, w, s in [(40, 16, 0.20), (130, 24, 0.16), (230, 14, 0.18), (300, 20, 0.12)]:
    d = XX - (x0 + YY * 0.32)
    lev += s * np.exp(-(d / w) ** 2) * (1 - YY / H) ** 1.3
caus = noise2((H, W), 9, 7)
lev += (caus - 0.5) * 0.10 * np.clip(1 - YY / 90.0, 0, 1)
bg[:] = WATER0 + dither(lev, NWATER, YY, XX)

# water surface: a bright band at the top with moving glints (the XDL
# ripples these 16 lines; the glint colours rotate)
SURF = 16
band = YY < SURF
fade_ = np.clip(1 - YY / SURF, 0, 1)
slev_ = lev + 0.07 * fade_ + 0.05 * fade_ * np.sin(XX / 5.0 + np.sin(YY * 1.3) * 2)
bg[band] = WATER0 + dither(np.clip(slev_, 0, 1), NWATER, YY, XX)[band]
net = np.abs(np.sin(XX / 6.5 + 1.8 * np.sin(YY / 2.3 + XX / 17.0))) * np.abs(np.sin(XX / 11.0 - YY / 3.1))
glint = band & (net > 0.80 + 0.15 * (YY / SURF) ** 2)
bg[glint] = SPARK0 + ((XX[glint] // 3 + YY[glint]) % NSPARK)

# back coral (purple branching, right side, and orange brain coral)
def branch_mask(segments, thick):
    img = Image.new("L", (W, H), 0)
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    for (x0, y0, x1, y1, t) in segments:
        d.line([(x0, y0), (x1, y1)], fill=255, width=int(t))
        d.ellipse([x1 - t / 2, y1 - t / 2, x1 + t / 2, y1 + t / 2], fill=255)
    return np.array(img) > 0

def grow(x, y, ang, length, thick, depth, r, segs):
    if depth == 0 or length < 3:
        return
    x1 = x + math.cos(ang) * length
    y1 = y + math.sin(ang) * length
    segs.append((x, y, x1, y1, thick))
    n = 2 if depth > 1 else 1
    for i in range(n):
        da = (r.random() - 0.5) * 0.9 + (0.45 if i == 0 else -0.45)
        grow(x1, y1, ang + da, length * (0.68 + r.random() * 0.15),
             max(2, thick * 0.75), depth - 1, r, segs)

r = np.random.default_rng(5)
segs = []
grow(318, 214, -1.62, 22, 6, 5, r, segs)
grow(326, 214, -1.35, 18, 5, 4, r, segs)
m = branch_mask(segs, 6)
lv = shade_dome(m, amb=0.20, k=0.9) + (noise2((H, W), 3, 11) - 0.5) * 0.15
bg[m] = PURP0 + dither(lv, NPURP, YY, XX)[m]

# sand
st = sand_top(XX)
sand = YY >= st
ripple = 0.08 * np.sin((XX * 0.9 + YY * 2.6) / 4.5) * np.clip((YY - st) / 8, 0, 1)
grain = (rng.random((H, W)) - 0.5) * 0.18
slev = 0.30 + 0.10 * (noise2((H, W), 7, 3) - 0.5) + grain * 0.5    # dark gaps
# aquarium gravel: small rounded pebbles, painted back to front
gr = np.random.default_rng(404)
npeb = 2600
pcx = gr.uniform(-2, W + 2, npeb)
pcy = gr.uniform(sand_top(pcx) - 1, H + 2)
order = np.argsort(pcy)
for k in order:
    cx_, cy_ = pcx[k], pcy[k]
    depthf = np.clip((cy_ - sand_top(cx_)) / 36.0, 0, 1)        # nearer = bigger
    rx_ = gr.uniform(1.3, 2.4) * (0.8 + 0.6 * depthf)
    ry_ = rx_ * gr.uniform(0.55, 0.8)
    base = gr.uniform(0.38, 0.80)
    x0, x1 = int(cx_ - rx_ - 1), int(cx_ + rx_ + 2)
    y0, y1 = int(cy_ - ry_ - 1), int(cy_ + ry_ + 2)
    x0, y0 = max(x0, 0), max(y0, 0)
    x1, y1 = min(x1, W), min(y1, H)
    if x0 >= x1 or y0 >= y1:
        continue
    yy_, xx_ = np.mgrid[y0:y1, x0:x1]
    ex = (xx_ - cx_) / rx_
    ey = (yy_ - cy_) / ry_
    e = ex ** 2 + ey ** 2
    m_ = e <= 1
    lit = base + 0.22 * (-(ex * 0.6 + ey * 0.8)) * m_ - 0.12 * e
    reg = slev[y0:y1, x0:x1]
    reg[m_] = lit[m_]
slev += 0.10 * np.exp(-((YY - st) / 3.0) ** 2)          # lit top edge
slev -= 0.22 * np.clip((YY - 226) / 20, 0, 1)            # darker at the front

# shadows on the sand from rocks and ship (computed below), applied later
rock_specs = [
    (96, 206, 30, 22, 21), (134, 214, 18, 13, 22), (66, 217, 17, 12, 23),
    (112, 226, 14, 9, 24), (34, 228, 12, 8, 25), (322, 224, 18, 14, 26),
    (300, 232, 10, 7, 27),
]
rocks = np.zeros((H, W), bool)
for cx, cy, rx, ry, sd in rock_specs:
    rocks |= blob(cx, cy, rx, ry, sd)

shadow_src = rocks
shadow = ndimage.shift(shadow_src.astype(float), (3, 6), order=0)
shadow = blur(shadow, 2.5)
slev -= 0.30 * shadow
bg[sand] = SAND0 + dither(slev, NSAND, YY, XX)[sand]

# rocks
rtex = noise2((H, W), 4, 41)
rl = shade_dome(rocks, amb=0.22, k=2.6) + (rtex - 0.5) * 0.28 + (rng.random((H, W)) - 0.5) * 0.08
edge = rocks & ~ndimage.binary_erosion(rocks)
rl[edge] -= 0.18
bg[rocks] = ROCK0 + dither(rl, NROCK, YY, XX)[rocks]

# ship back layer (mast, rigging, dark interior, chest): its own layer,
# composited onto the base background by the blitter at either side
sback = np.zeros((H, W), dtype=np.int32)

# mast, yard and rigging (fish swim in front of them)
from PIL import ImageDraw
rig = Image.new("L", (W, H), 0)
rd = ImageDraw.Draw(rig)
MAST_X = 228
rd.line([(MAST_X, 34), (MAST_X, 142)], fill=3, width=4)          # mast
rd.line([(212, 50), (244, 50)], fill=3, width=2)                 # yard
rd.line([(MAST_X - 4, 34), (MAST_X + 4, 34)], fill=3, width=2)   # cap
rd.line([(314, 108), (334, 96)], fill=3, width=3)                # bowsprit
for (a, b) in [((MAST_X, 38), (312, 110)), ((MAST_X, 38), (146, 108)),
               ((MAST_X, 64), (296, 124)), ((MAST_X, 64), (162, 108)),
               ((244, 50), (332, 97))]:
    rd.line([a, b], fill=1, width=1)                             # rigging lines
rig = np.array(rig)
spar = rig == 3
line = rig == 1
sl = 0.10 + 0.10 * np.cos((XX - MAST_X) / 2.0) * (np.abs(XX - MAST_X) < 3) + (noise2((H, W), 2, 52) - 0.5) * 0.08
sback[spar] = WOOD0 + dither(sl, NWOOD, YY, XX)[spar]
sback[line & ~spar] = WOOD0 + 2

# ship back half: dark interior, seen through the hull holes and windows
il = 0.05 + 0.06 * (noise2((H, W), 5, 61) - 0.5)
il += 0.03 * (noise2((H, W), 2, 62) - 0.5)                  # rough far side
sback[hull_mask] = WOOD0 + dither(il, NWOOD, YY, XX)[hull_mask]

# treasure chest on the sand by the stern
chest_body = (XX >= 150) & (XX <= 172) & (YY >= 214) & (YY <= 225)
chest_lid = (((XX - 161) / 11.5) ** 2 + ((YY - 214) / 6.0) ** 2 <= 1) & (YY < 214)
chest = chest_body | chest_lid
cl_ = 0.30 + 0.25 * (1 - (YY - 208) / 18.0) + 0.10 * np.sin(XX * 1.2)
cl_[chest_lid] += 0.25
band = (np.abs(XX - 161) < 2) | (np.abs(YY - 214) < 1)
cl_[band & chest] = 0.95
cl_[(np.abs(XX - 161) < 2) & (YY >= 216) & (YY <= 219)] = 0.05   # lock
sback[chest] = ORNG0 + dither(cl_, NORNG, YY, XX)[chest]

# airstone for the bubble stream, in the front gravel
AIRX, AIRY = 268, 227
air = (((XX - AIRX) / 9.0) ** 2 + ((YY - AIRY) / 4.2) ** 2) <= 1
airl = shade_dome(air, amb=0.42, k=1.4) + (rng.random((H, W)) - 0.5) * 0.25
airl -= 0.25 * (noise2((H, W), 1, 120) > 0.7)                 # porous
bg[air] = WOOD0 + dither(airl, NWOOD, YY, XX)[air]

# brain coral (orange) sitting on the sand
bc = blob(200, 228, 13, 8, 31, 0.12)
bl = shade_dome(bc, amb=0.20, k=1.0) + 0.12 * np.sin((XX * 1.3 + np.sin(YY * 0.7) * 4))
bg[bc] = ORNG0 + dither(bl, NORNG, YY, XX)[bc]



# ------------------------------------------------------------------ ship front layer
SX0, SY0 = 136, 104
SW, SH = 184, 116                     # sprite box: x 136-319, y 104-219
sy, sx = np.mgrid[SY0:SY0 + SH, SX0:SX0 + SW]
hm = hull_mask[SY0:SY0 + SH, SX0:SX0 + SW]

def ragged_ellipse(cx, cy, rx, ry, seed):
    r_ = np.random.default_rng(seed)
    ang = np.arctan2(sy - cy, sx - cx)
    f = 1 + 0.06 * np.sin(5 * ang + r_.random() * 6) + 0.04 * np.sin(9 * ang + r_.random() * 6)
    return ((sx - cx) / rx) ** 2 + ((sy - cy) / ry) ** 2 <= f ** 2

holes = ragged_ellipse(*BOW_HOLE, 91) | ragged_ellipse(*STERN_HOLE, 92)
for (wx, wy, wr) in WINDOWS:
    holes |= np.hypot(sx - wx, sy - wy) <= wr
for (wx, wy, ww, wh) in CASTLE_WINDOWS:
    holes |= (sx >= wx) & (sx < wx + ww) & (sy >= wy) & (sy < wy + wh)
for (wx, wy) in [(298, 134), (288, 146)]:        # small round windows near the bow
    holes |= np.hypot(sx - wx, sy - wy) <= 2.6

body = hm & ~holes
# depth below the top outline, per column
topy = np.argmax(hm, axis=0)
depth = (sy - SY0) - topy[None, :]

# weathered grey resin: lit from top-left, darker low down
d_edge = ndimage.distance_transform_edt(hm)
wl = 0.66 - 0.32 * np.clip(depth / 90.0, 0, 1)
wl += 0.08 * (noise2((SH, SW), 3, 71) - 0.5) + 0.10 * (noise2((SH, SW), 9, 74) - 0.5)
plank = (((depth + 1.5 * np.sin(sx / 23.0)).astype(int) % 7) == 6) & (sx > 186) & (noise2((SH, SW), 3, 73) > 0.25)
wl -= 0.16 * plank
crack = (noise2((SH, SW), 2, 75) > 0.86)
wl -= 0.18 * crack
# vertical drip stains and blotchy weathering
r_ = np.random.default_rng(76)
drip = ndimage.zoom(r_.random((SH // 14 + 2, SW // 2 + 2)), (14, 2), order=1)[:SH, :SW]
wl -= 0.22 * np.clip(drip - 0.62, 0, 1) * 3
wl -= 0.12 * (noise2((SH, SW), 4, 80) > 0.70)
wl += 0.22 * (depth < 3)                          # top surfaces catch the light
wl -= 0.30 * (d_edge < 1.5) * (depth >= 3)        # dark outline on the sides
castle = sx < 186
wl += 0.06 * castle - 0.12 * (castle & (np.abs(sx - 186) < 2))
# rims: darker band around every hole
rim = ndimage.binary_dilation(holes, iterations=2) & ~holes
wl -= 0.28 * rim
# a little extra shadow along the right side of each hole
rim2 = ndimage.shift(holes.astype(float), (0, 2), order=0) > 0
wl -= 0.12 * (rim2 & ~holes)

front = np.zeros((SH, SW), dtype=np.int32)
front[body] = WOOD0 + dither(wl, NWOOD, sy, sx)[body]

# moss: on top surfaces, in patches, and along the base
mn = noise2((SH, SW), 5, 77)
moss = body & (((depth < 9) & (mn > 0.55)) | (mn > 0.80) |
               ((sy > sand_top(sx) - 9) & (noise2((SH, SW), 3, 78) > 0.35)))
ml_ = 0.25 + 0.6 * noise2((SH, SW), 2, 79) - 0.25 * np.clip(depth / 80, 0, 1)
front[moss] = BRASS0 + dither(ml_, NBRASS, sy, sx)[moss]

# below the sand line the sand (background) shows
front[sy > sand_top(sx) + 1] = 0

# ------------------------------------------------------------------ rock arch
# Natural stone arch, opening facing the viewer. Three depths for fish:
#   behind  - drawn before the arch: seen only through the back opening
#   through - between the inner surfaces (back layer) and the front face
#   front   - drawn after the whole arch
AX0, AY0, AW, AH = 148, 84, 158, 134          # sprite box: x 148-305, y 84-217
ARCH_FRONT_OPEN = (228, 202, 38, 54)          # cx, cy, rx, ry (front face opening)
ARCH_BACK_OPEN = (234, 204, 29, 44)           # smaller, offset: the far side
arch = (blob(172, 170, 21, 50, 101, 0.14) | blob(285, 172, 19, 46, 102, 0.14) |
        blob(228, 124, 76, 27, 103, 0.12) | blob(194, 110, 26, 17, 104, 0.2) |
        blob(262, 114, 28, 18, 105, 0.2) | blob(228, 104, 18, 10, 112, 0.3))
arch &= (YY <= sand_top(XX) + 2) & (XX >= AX0) & (XX < AX0 + AW) & (YY >= AY0)
fo = (((XX - ARCH_FRONT_OPEN[0]) / ARCH_FRONT_OPEN[2]) ** 2 +
      ((YY - ARCH_FRONT_OPEN[1]) / ARCH_FRONT_OPEN[3]) ** 2 <= 1)
_ang = np.arctan2(YY - ARCH_FRONT_OPEN[1], XX - ARCH_FRONT_OPEN[0])
fo &= (((XX - ARCH_FRONT_OPEN[0]) / ARCH_FRONT_OPEN[2]) ** 2 +
       ((YY - ARCH_FRONT_OPEN[1]) / ARCH_FRONT_OPEN[3]) ** 2 <= (1 + 0.05 * np.sin(7 * _ang)) ** 2)
bo = (((XX - ARCH_BACK_OPEN[0]) / ARCH_BACK_OPEN[2]) ** 2 +
      ((YY - ARCH_BACK_OPEN[1]) / ARCH_BACK_OPEN[3]) ** 2 <= 1)
arch |= (XX >= 172) & (XX <= 285) & (YY >= 124) & (YY <= sand_top(XX) + 2)   # solid between the legs
arch = ndimage.binary_closing(arch, iterations=3) & (YY <= sand_top(XX) + 2)
arch |= fo & (YY <= sand_top(XX) + 2)          # the opening belongs to the arch
arch_front_m = arch & ~fo
arch_back_m = arch & fo & ~bo                 # inner surfaces seen through the opening

# front face: dome-shaded rock in the user's rock colour, with moss on top
al = shade_dome(arch & ~fo, amb=0.24, k=2.4) + (noise2((H, W), 4, 106) - 0.5) * 0.26 \
     + (rng.random((H, W)) - 0.5) * 0.08
al -= 0.22 * ((arch & ~fo) & ~ndimage.binary_erosion(arch & ~fo))
rim = ndimage.binary_dilation(fo, iterations=2) & arch_front_m
al -= 0.22 * rim
crk = noise2((H, W), 2, 107) > 0.85
al -= 0.15 * crk
afront = np.zeros((H, W), dtype=np.int32)
afront[arch_front_m] = ROCK0 + dither(al, NROCK, YY, XX)[arch_front_m]
atop = np.zeros_like(arch)
atop[1:] = (arch & ~fo)[1:] & ~(arch & ~fo)[:-1]
atop = ndimage.binary_dilation(atop, iterations=3) & arch_front_m
amoss = atop & (noise2((H, W), 4, 108) > 0.45) | (arch_front_m & (noise2((H, W), 6, 109) > 0.82))
aml = 0.3 + 0.6 * noise2((H, W), 2, 110)
afront[amoss] = BRASS0 + dither(aml, NBRASS, YY, XX)[amoss]
# inner surfaces: rock in shadow, lighter towards the opening's edge
ail = 0.08 + 0.26 * np.clip(ndimage.distance_transform_edt(~bo) / 10.0, 0, 1) \
      + (noise2((H, W), 3, 111) - 0.5) * 0.12
aback = np.zeros((H, W), dtype=np.int32)
aback[arch_back_m] = ROCK0 + dither(ail, NROCK, YY, XX)[arch_back_m]

# ------------------------------------------------------------------ foreground coral
CX0, CY0, CW, CH = 0, 168, 72, 72
r = np.random.default_rng(8)
segs = []
grow(30, 238, -1.45, 20, 7, 6, r, segs)
grow(46, 238, -1.80, 16, 6, 5, r, segs)
img_full = branch_mask(segs, 7)
cm = img_full[CY0:CY0 + CH, CX0:CX0 + CW]
cy_, cx_ = np.mgrid[CY0:CY0 + CH, CX0:CX0 + CW]
fullshade = shade_dome(img_full, amb=0.22, k=0.9)[CY0:CY0 + CH, CX0:CX0 + CW]
cl = fullshade + (noise2((CH, CW), 2, 81) - 0.5) * 0.18
tips = blur(cm, 1.2) < 0.45
cl += 0.15 * (tips & cm)
coral = np.zeros((CH, CW), dtype=np.int32)
coral[cm] = PINK0 + dither(cl, NPINK, cy_, cx_)[cm]

# ------------------------------------------------------------------ clownfish frames
FW, FH = 32, 18
SS = 6   # supersampling

def fish_rgba(phase, xscale=1.0):
    """Render one clownfish frame, facing right, at FW x FH. Returns RGBA float."""
    n = FH * SS, FW * SS
    py, px = (np.mgrid[0:n[0], 0:n[1]] + 0.5) / SS
    # turn: squash horizontally around the centre
    px = 16 + (px - 16) / xscale
    wag = math.sin(phase)
    # body bend: tail end swings, head steady
    bend = 1.1 * wag * np.clip((20 - px) / 14, 0, 1) ** 1.5
    qy = py - bend
    cx, cy, rx, ry = 17.0, 9.0, 11.2, 6.6
    e = ((px - cx) / rx) ** 2 + ((qy - cy) / ry) ** 2
    body = e <= 1.0
    # nose: slightly blunter front
    body |= (((px - 26.0) / 3.6) ** 2 + ((qy - 9.6) / 4.6) ** 2) <= 1
    # tail fin
    tx0 = 6.8
    tw = 6.2 + 0.6 * math.cos(phase)
    t = (tx0 - px) / tw                         # 0 at base, 1 at tip
    toff = 2.6 * wag
    half = 2.2 + 5.2 * t
    notch = 1.6 * np.clip(t - 0.6, 0, 1) * 4 * (np.abs(qy - (cy + toff * t)) < 1.4)
    tail = (t >= 0) & (t <= 1) & (np.abs(qy - (cy + toff * t)) <= half) & ~((t > 0.8) & (notch > 0))
    # dorsal fin (soft hump along the back)
    dors = (px > 9) & (px < 25) & (qy > cy - ry - 2.6 + 1.5 * np.cos((px - 17) / 8 * math.pi / 1.2)) & (qy < cy - ry + 1.5)
    # anal fin
    anal = (px > 10) & (px < 19) & (qy < cy + ry + 2.0 - 1.2 * np.abs(px - 14.5) / 4.5) & (qy > cy + ry - 1)
    # pectoral fin, flapping
    pa = 0.6 + 0.5 * math.sin(phase * 2)
    pect = (((px - 21.0) * math.cos(pa) + (qy - 11.0) * math.sin(pa)) / 2.5) ** 2 + \
           ((-(px - 21.0) * math.sin(pa) + (qy - 11.0) * math.cos(pa)) / 1.4) ** 2 <= 1

    fins = tail | dors | anal
    shape = body | fins
    col = np.zeros(n + (3,))
    # orange shading: lighter on top
    sh = np.clip(0.62 - (qy - cy) / ry * 0.30, 0, 1)
    orange = np.stack([255 * (0.55 + 0.45 * sh), 120 * (0.35 + 0.75 * sh), 20 * sh], -1)
    col[shape] = orange[shape]
    # white bands with black edges
    def band(xc, width, curve):
        xb = xc + curve * ((qy - cy) / ry) ** 2
        d = np.abs(px - xb)
        return d, xb
    bands = [(24.0, 1.6, -1.6), (16.2, 1.8, 1.4), (7.6, 1.2, 0.8)]
    edge_mask = np.zeros(n, bool)
    white = np.zeros(n, bool)
    for xc, wdt, curve in bands:
        d, xb = band(xc, wdt, curve)
        white |= (d <= wdt) & shape
        edge_mask |= (d > wdt) & (d <= wdt + 0.75) & shape
    wsh = np.clip(0.85 - (qy - cy) / ry * 0.15, 0, 1)
    col[white] = np.stack([255 * wsh, 255 * wsh, 262 * wsh], -1)[white]
    col[edge_mask] = (12, 8, 8)
    # black fin edges
    fin_edge = fins & ~ndimage.binary_erosion(fins, iterations=SS // 2 + 1)
    col[fin_edge & ~body] = (14, 8, 6)
    # pectoral (drawn over body)
    col[pect & body & ~white] = (200, 80, 10)
    # eye
    ex, ey = 25.0 if xscale == 1 else 16 + (25 - 16) * xscale, 7.0
    if xscale == 1.0:
        pass
    eye = np.hypot((px - 25.0), (qy - 7.0)) <= 1.7
    col[eye & shape] = (4, 4, 8)
    hl = np.hypot((px - 25.6), (qy - 6.4)) <= 0.55
    col[hl & shape] = (255, 255, 255)
    # body outline
    outl = shape & ~ndimage.binary_erosion(shape, iterations=SS // 2 + 1)
    col[outl & body] = col[outl & body] * 0.45
    alpha = shape.astype(float)
    # downsample
    def ds(a):
        return a.reshape(FH, SS, FW, SS, *a.shape[2:]).mean(axis=(1, 3))
    a = ds(alpha)
    c = ds(col * alpha[..., None]) / np.maximum(a[..., None], 1e-6)
    return c, a

fish_pal = np.array(FISH_COLS, float)

def quant_fish(c, a):
    out = np.zeros((FH, FW), dtype=np.int32)
    on = a >= 0.45
    flat = c[on]
    d = ((flat[:, None, :] - fish_pal[None, :, :]) ** 2).sum(-1)
    d[:, 12] += 3000   # reserve 172 (eye) for true near-black only
    out[on] = FISH0 + d.argmin(1)
    return out

fish_frames = []
for k in range(8):
    c, a = fish_rgba(2 * math.pi * k / 8)
    fish_frames.append(quant_fish(c, a))
for s in (0.62, 0.30):
    c, a = fish_rgba(0.0, s)
    fish_frames.append(quant_fish(c, a))
NFRAMES = len(fish_frames)   # 10

# ------------------------------------------------------------------ blue tang and neon tetra
TANG0, TETRA0 = 176, 192
TANG_COLS = [
    (6, 10, 30), (4, 4, 8), (20, 40, 110), (30, 62, 160), (42, 90, 210), (64, 122, 236),
    (92, 156, 250), (130, 190, 255), (196, 146, 0), (244, 204, 30), (255, 240, 120),
    (255, 255, 255), (14, 24, 70), (160, 214, 255), (140, 100, 0), (70, 70, 80),
]
TETRA_COLS = [
    (10, 14, 20), (44, 62, 72), (0, 90, 200), (0, 150, 235), (40, 205, 255), (130, 240, 255),
    (150, 10, 20), (220, 32, 44), (255, 96, 96), (110, 120, 130), (160, 168, 176),
    (204, 210, 216), (240, 244, 248), (4, 4, 8), (120, 140, 150), (255, 255, 255),
]
for k, c in enumerate(TANG_COLS):
    pal[TANG0 + k] = c
for k, c in enumerate(TETRA_COLS):
    pal[TETRA0 + k] = c

def supersample(fw, fh, ss, xscale):
    py, px = (np.mgrid[0:fh * ss, 0:fw * ss] + 0.5) / ss
    px = fw / 2 + (px - fw / 2) / xscale
    return py, px

def downsample(col, alpha, fw, fh, ss):
    def ds(a):
        return a.reshape(fh, ss, fw, ss, *a.shape[2:]).mean(axis=(1, 3))
    a = ds(alpha)
    c = ds(col * alpha[..., None]) / np.maximum(a[..., None], 1e-6)
    return c, a

def quantize(c, a, cols, base, fw, fh, reserve=()):
    out = np.zeros((fh, fw), dtype=np.int32)
    on = a >= 0.45
    flat = c[on]
    pc = np.array(cols, float)
    d = ((flat[:, None, :] - pc[None, :, :]) ** 2).sum(-1)
    for r_ in reserve:
        d[:, r_] += 3000
    out[on] = base + d.argmin(1)
    return out

def tang_rgba(phase, xscale=1.0):
    fw, fh, ss = 40, 24, 5
    py, px = supersample(fw, fh, ss, xscale)
    wag = math.sin(phase)
    bend = 1.0 * wag * np.clip((22 - px) / 14, 0, 1) ** 1.5
    qy = py - bend
    cx, cy, rx, ry = 22.0, 12.0, 14.0, 9.6
    body = ((px - cx) / rx) ** 2 + ((qy - cy) / ry) ** 2 <= 1
    body |= (((px - 34.0) / 3.4) ** 2 + ((qy - 11.0) / 4.4) ** 2) <= 1          # snout
    t = (8.6 - px) / 8.4
    toff = 2.8 * wag
    half = 2.4 + 6.4 * t
    lunate = (t > 0.85) & (np.abs(qy - (cy + toff * t)) < 2.2)
    tail = (t >= 0) & (t <= 1) & (np.abs(qy - (cy + toff * t)) <= half) & ~lunate
    finring = (((px - cx) / (rx + 0.8)) ** 2 + ((qy - cy) / (ry + 2.3)) ** 2 <= 1) & ~body
    dors = finring & (qy < cy) & (px > 9) & (px < 31)
    anal = finring & (qy > cy) & (px > 12) & (px < 29)
    shape = body | tail | dors | anal
    col = np.zeros(py.shape + (3,))
    sh = np.clip(0.62 - (qy - cy) / ry * 0.32, 0, 1)
    blue = np.stack([40 + 70 * sh, 70 + 110 * sh, 170 + 85 * sh], -1)
    col[shape] = blue[shape]
    # the black "palette" marking: a ring on the flank joined to the eye and the tail
    ring = ((((px - 19.5) / 10.5) ** 2 + ((qy - 11.2) / 5.6) ** 2) <= 1) & \
           ~((((px - 18.5) / 7.0) ** 2 + ((qy - 12.0) / 2.8) ** 2) <= 1)
    stripe = (np.abs(qy - (8.6 - (px - 30) * 0.05)) < 1.0) & (px > 27) & (px < 33)
    stripe |= (np.abs(qy - 11.5) < 1.1) & (px > 7) & (px < 10.5)
    mark = (ring | stripe) & body
    col[mark] = (6, 8, 16)
    col[tail] = np.stack([235 + 0 * sh, 190 + 40 * sh, 20 + 60 * sh], -1)[tail]
    fin_edge = (dors | anal) & ~body
    col[fin_edge] = (30, 60, 160)
    fe2 = fin_edge & ~ndimage.binary_erosion(fin_edge | body, iterations=2)
    col[fe2] = (6, 8, 16)
    pa = 0.4 + 0.5 * math.sin(phase * 2)
    pect = (((px - 27.5) * math.cos(pa) + (qy - 14.5) * math.sin(pa)) / 2.6) ** 2 + \
           ((-(px - 27.5) * math.sin(pa) + (qy - 14.5) * math.cos(pa)) / 1.1) ** 2 <= 1
    col[pect & body & ~mark] = (90, 140, 240)
    eye = np.hypot(px - 31.0, qy - 8.8) <= 1.9
    col[eye & shape] = (4, 4, 8)
    col[(np.hypot(px - 31.6, qy - 8.2) <= 0.6) & shape] = (255, 255, 255)
    outl = shape & ~ndimage.binary_erosion(shape, iterations=ss // 2 + 1)
    col[outl] = col[outl] * 0.4
    c, a = downsample(col, shape.astype(float), fw, fh, ss)
    return quantize(c, a, TANG_COLS, TANG0, fw, fh, reserve=(1,))

def tetra_rgba(phase, xscale=1.0):
    fw, fh, ss = 16, 8, 8
    py, px = supersample(fw, fh, ss, xscale)
    wag = math.sin(phase)
    bend = 0.5 * wag * np.clip((9 - px) / 6, 0, 1) ** 1.5
    qy = py - bend
    cx, cy, rx, ry = 9.0, 4.0, 6.6, 2.5
    body = ((px - cx) / rx) ** 2 + ((qy - cy) / ry) ** 2 <= 1
    t = (3.4 - px) / 3.2
    toff = 1.2 * wag
    tail = (t >= 0) & (t <= 1) & (np.abs(qy - (cy + toff * t)) <= 0.8 + 2.0 * t) & \
           ~((t > 0.75) & (np.abs(qy - (cy + toff * t)) < 0.8))
    dors = (px > 7) & (px < 10) & (qy > cy - ry - 1.0) & (qy < cy - ry + 0.6)
    shape = body | tail | dors
    col = np.zeros(py.shape + (3,))
    sil = np.clip(0.55 + (qy - cy) / ry * 0.35, 0, 1)
    col[shape] = np.stack([150 + 90 * sil, 160 + 85 * sil, 170 + 78 * sil], -1)[shape]
    back = body & (qy < cy - 1.2)
    col[back] = (44, 62, 72)
    neon = body & (np.abs(qy - (cy - 0.5)) < 0.75) & (px > 4.0) & (px < 14.5)
    col[neon] = (40, 210, 255)
    red = body & (np.abs(qy - (cy + 1.1)) < 0.7) & (px > 3.2) & (px < 9.5)
    col[red] = (225, 30, 44)
    col[tail | dors] = (120, 140, 150)
    eye = np.hypot(px - 13.6, qy - 3.4) <= 0.95
    col[eye & shape] = (4, 4, 8)
    c, a = downsample(col, shape.astype(float), fw, fh, ss)
    return quantize(c, a, TETRA_COLS, TETRA0, fw, fh, reserve=(13,))

def frames_for(fn):
    fr = [fn(2 * math.pi * k / 8) for k in range(8)]
    fr += [fn(0.0, 0.62), fn(0.0, 0.30)]
    return fr

# ------------------------------------------------------------------ angelfish, pufferfish, catfish, crab
EXTRA0 = 235
EXTRA_COLS = [(200, 168, 78), (232, 200, 112), (250, 230, 156), (122, 92, 40),     # puffer tan/yellow
              (78, 52, 24),                                                       # puffer spots
              (92, 82, 72), (132, 120, 102), (172, 160, 136)]                     # catfish greys/browns
for k, c in enumerate(EXTRA_COLS):
    pal[EXTRA0 + k] = c
# fish food flakes (milestone 5)
FLAKE0 = 243
FLAKE_COLS = [(226, 128, 44), (172, 84, 32), (242, 186, 78), (150, 56, 40)]
for k, c in enumerate(FLAKE_COLS):
    pal[FLAKE0 + k] = c
a_, b_, c_, d_ = FLAKE0, FLAKE0 + 1, FLAKE0 + 2, FLAKE0 + 3
FLAKES = [np.array(f, dtype=np.int32) for f in (
    [[0, a_, b_, 0], [a_, c_, a_, 0], [0, 0, 0, 0]],
    [[a_, b_, 0, 0], [0, a_, d_, 0], [0, 0, 0, 0]],
    [[0, c_, 0, 0], [c_, a_, b_, 0], [0, b_, 0, 0]],
    [[d_, a_, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])]
FLKW, FLKH = 4, 3

def draw_flakes(img, flakes):
    """flakes: list of (x, y, variant), drawn last, over everything"""
    for (x, y, v) in flakes:
        layer(img, FLAKES[v], x, y)

FISHPAL_IDX = list(range(160, 208)) + list(range(EXTRA0, EXTRA0 + len(EXTRA_COLS)))

def quant_any(c, a, fw, fh, idxs, reserve_black=True):
    out = np.zeros((fh, fw), dtype=np.int32)
    on = a >= 0.45
    flat = c[on]
    pc = pal[idxs].astype(float)
    d = ((flat[:, None, :] - pc[None, :, :]) ** 2).sum(-1)
    out[on] = np.array(idxs)[d.argmin(1)]
    return out

def angel_rgba(phase, xscale=1.0):
    fw, fh, ss = 32, 40, 5
    py, px = supersample(fw, fh, ss, xscale)
    wag = math.sin(phase)
    qy = py
    cx, cy = 18.0, 20.0
    body = ((px - cx) / 9.0) ** 2 + ((qy - cy) / 10.5) ** 2 <= 1
    body |= ((px - 26.0) / 3.0) ** 2 + ((qy - 19.0) / 4.0) ** 2 <= 1
    # tall sweeping fins (triangles), drifting with the wag
    def tri(ax, ay, bx, by, cx_, cy_):
        d1 = (px - bx) * (ay - by) - (ax - bx) * (qy - by)
        d2 = (px - cx_) * (by - cy_) - (bx - cx_) * (qy - cy_)
        d3 = (px - ax) * (cy_ - ay) - (cx_ - ax) * (qy - ay)
        neg = (d1 < 0) | (d2 < 0) | (d3 < 0)
        pos = (d1 > 0) | (d2 > 0) | (d3 > 0)
        return ~(neg & pos)
    sw = 1.2 * wag
    dors = tri(11, 12, 25, 12, 6 + sw, 0.5)
    anal = tri(11, 28, 25, 28, 6 + sw, 39.5)
    tail = tri(10.5, 20, 2 + sw * 0.6, 13, 2 + sw * 0.6, 27)
    fil = (np.abs(px - (19 - (qy - 28) * 0.25 + sw * 0.3)) < 0.6) & (qy > 27) & (qy < 38)    # pelvic filament
    fins = dors | anal | tail | fil
    shape = body | fins
    col = np.zeros(py.shape + (3,))
    sh = np.clip(0.65 - (qy - cy) / 10.5 * 0.25, 0, 1)
    col[shape] = np.stack([200 * sh + 40, 205 * sh + 40, 210 * sh + 40], -1)[shape]
    col[(qy < 15) & body] = (230, 220, 150)                      # yellowish crown
    for xs_ in (12.5, 18.5, 24.0):                               # black vertical stripes
        st_ = np.abs(px - (xs_ + (qy - cy) * 0.12)) < 1.0
        col[st_ & shape & (qy > 2) & (qy < 38)] = (10, 10, 14)
    col[fins & ~body] = col[fins & ~body] * 0.85
    eye = np.hypot(px - 25.5, qy - 17.0) <= 1.6
    col[eye & shape] = (150, 20, 20)
    col[(np.hypot(px - 25.5, qy - 17.0) <= 0.8) & shape] = (4, 4, 8)
    outl = shape & ~ndimage.binary_erosion(shape, iterations=ss // 2 + 1)
    col[outl] = col[outl] * 0.45
    c, a = downsample(col, shape.astype(float), fw, fh, ss)
    return quant_any(c, a, fw, fh, FISHPAL_IDX)

def puffer_rgba(phase, xscale=1.0):
    fw, fh, ss = 32, 24, 5
    py, px = supersample(fw, fh, ss, xscale)
    wag = math.sin(phase)
    qy = py
    cx, cy = 18.0, 12.5
    body = ((px - cx) / 11.5) ** 2 + ((qy - cy) / 9.8) ** 2 <= 1
    t = (7.2 - px) / 6.0
    tail = (t >= 0) & (t <= 1) & (np.abs(qy - (cy + 1.5 * wag * t)) <= 1.2 + 3.2 * t)
    pa = 0.5 + 0.7 * math.sin(phase * 2)
    pect = (((px - 22.0) * math.cos(pa) + (qy - 14.0) * math.sin(pa)) / 2.4) ** 2 + \
           ((-(px - 22.0) * math.sin(pa) + (qy - 14.0) * math.cos(pa)) / 1.0) ** 2 <= 1
    shape = body | tail
    col = np.zeros(py.shape + (3,))
    sh = np.clip(0.7 - (qy - cy) / 9.8 * 0.35, 0, 1)
    col[shape] = np.stack([150 + 100 * sh, 120 + 105 * sh, 50 + 90 * sh], -1)[shape]
    belly = body & (qy > cy + 3.5)
    col[belly] = (228, 228, 236)
    rr = np.random.default_rng(7)
    for _ in range(26):                                          # brown spots
        sx_, sy_ = rr.uniform(9, 27), rr.uniform(4, 15)
        col[(np.hypot(px - sx_, qy - sy_) < 0.9) & body & ~belly] = (78, 52, 24)
    col[tail] = (200, 168, 78)
    col[pect & body] = (232, 200, 112)
    eye = np.hypot(px - 25.0, qy - 8.5) <= 2.2
    col[eye & shape] = (250, 250, 250)
    col[(np.hypot(px - 25.6, qy - 8.7) <= 1.3) & shape] = (4, 4, 8)
    outl = shape & ~ndimage.binary_erosion(shape, iterations=ss // 2 + 1)
    col[outl] = col[outl] * 0.45
    c, a = downsample(col, shape.astype(float), fw, fh, ss)
    return quant_any(c, a, fw, fh, FISHPAL_IDX)

def catfish_rgba(phase, xscale=1.0):
    fw, fh, ss = 48, 14, 4
    py, px = supersample(fw, fh, ss, xscale)
    wag = math.sin(phase)
    bend = 0.8 * wag * np.clip((24 - px) / 18, 0, 1) ** 1.5
    qy = py - bend
    # long body: flat belly, rounded back, broad head on the right
    top = 6.5 - 3.6 * np.exp(-((px - 30) / 13) ** 2) + 1.5 * np.clip((14 - px) / 10, 0, 1)
    bot = 11.6 - 1.4 * np.clip((16 - px) / 12, 0, 1)
    body = (px > 7) & (px < 45) & (qy >= top) & (qy <= bot)
    body &= ~((px > 42) & ((qy - 8.6) ** 2 / 9 + (px - 42) ** 2 / 9 > 1))
    t = (8.5 - px) / 7.5
    tail = (t >= 0) & (t <= 1) & (np.abs(qy - (8.6 + 1.6 * wag * t)) <= 1.0 + 3.0 * t)
    dors = (px > 26) & (px < 31) & (qy < top + 0.5) & (qy > top - 3.2 + (px - 26) * 0.5)
    barb = ((np.abs(qy - (10.5 + (px - 44) * 0.55)) < 0.45) & (px > 43) & (px < 48)) | \
           ((np.abs(qy - (9.5 - (px - 44) * 0.15)) < 0.45) & (px > 43) & (px < 48))
    shape = body | tail | dors | barb
    col = np.zeros(py.shape + (3,))
    sh = np.clip(0.55 - (qy - 8.5) / 4 * 0.3, 0, 1)
    col[shape] = np.stack([70 + 110 * sh, 62 + 100 * sh, 54 + 85 * sh], -1)[shape]
    rr = np.random.default_rng(9)
    for _ in range(30):
        sx_, sy_ = rr.uniform(9, 42), rr.uniform(5, 10)
        col[(np.hypot(px - sx_, qy - sy_) < 0.8) & body] = (60, 50, 42)
    col[body & (qy > bot - 1.5)] = (172, 160, 136)
    col[barb] = (92, 82, 72)
    eye = np.hypot(px - 40.5, qy - 7.0) <= 1.0
    col[eye & shape] = (4, 4, 8)
    outl = shape & ~ndimage.binary_erosion(shape, iterations=ss // 2)
    col[outl & ~barb] = col[outl & ~barb] * 0.5
    c, a = downsample(col, shape.astype(float), fw, fh, ss)
    return quant_any(c, a, fw, fh, FISHPAL_IDX)

def crab_rgba(phase, xscale=1.0):
    fw, fh, ss = 24, 14, 6
    py, px = supersample(fw, fh, ss, 1.0)
    body = ((px - 12) / 7.5) ** 2 + ((py - 7.2) / 3.6) ** 2 <= 1
    claws = (np.hypot(px - 2.6, py - 4.0) <= 2.2) | (np.hypot(px - 21.4, py - 4.0) <= 2.2)
    arms = ((np.abs(py - (6.5 - (12 - np.abs(px - 12)) * 0)) < 0.8) & (np.abs(px - 12) > 6.5) & (np.abs(px - 12) < 9.5))
    stalks = ((np.abs(px - 10) < 0.5) | (np.abs(px - 14) < 0.5)) & (py > 2.2) & (py < 4.5)
    eyes = (np.hypot(px - 10, py - 2.0) <= 0.9) | (np.hypot(px - 14, py - 2.0) <= 0.9)
    legs = np.zeros(py.shape, bool)
    for k, lx in enumerate((6.5, 9.0, 11.5)):
        for sgn in (-1, 1):
            ph = phase + k * 2.1 + (0 if sgn < 0 else math.pi)
            lift = 0.9 * max(0.0, math.sin(ph))
            x0 = 12 + sgn * (12 - lx) * 0.55
            x1 = 12 + sgn * (12 - lx + 3.0 + 0.8 * math.cos(ph))
            y0, y1 = 9.0, 13.3 - lift
            tt = np.clip(((px - x0) * (x1 - x0) + (py - y0) * (y1 - y0)) / ((x1 - x0) ** 2 + (y1 - y0) ** 2), 0, 1)
            dd = np.hypot(px - (x0 + tt * (x1 - x0)), py - (y0 + tt * (y1 - y0)))
            legs |= dd < 0.55
    shape = body | claws | arms | stalks | eyes | legs
    col = np.zeros(py.shape + (3,))
    sh = np.clip(0.75 - (py - 7) / 4 * 0.4, 0, 1)
    col[shape] = np.stack([255 * (0.5 + 0.5 * sh), 120 * (0.3 + 0.7 * sh), 20 * sh], -1)[shape]
    col[body & (np.abs(px - 12) < 1.2)] = (255, 255, 255)        # a white band, clownfish style
    col[legs & ~body] = (168, 60, 0)
    col[eyes] = (4, 4, 8)
    outl = shape & ~ndimage.binary_erosion(shape, iterations=ss // 2)
    col[outl & ~eyes] = col[outl & ~eyes] * 0.45
    c, a = downsample(col, shape.astype(float), fw, fh, ss)
    return quantize(c, a, FISH_COLS, FISH0, fw, fh, reserve=(12,))

def crab_frames():
    fr = [crab_rgba(2 * math.pi * k / 8) for k in range(8)]
    return fr + [fr[0], fr[0]]          # crabs walk sideways: no turn frames

SPECIES = ["clownfish", "bluetang", "neontetra", "angelfish", "pufferfish", "catfish", "crab"]
species_frames = {"clownfish": fish_frames, "bluetang": frames_for(tang_rgba), "neontetra": frames_for(tetra_rgba),
                  "angelfish": frames_for(angel_rgba), "pufferfish": frames_for(puffer_rgba),
                  "catfish": frames_for(catfish_rgba), "crab": crab_frames()}
SPW = {"clownfish": (32, 18), "bluetang": (40, 24), "neontetra": (16, 8),
       "angelfish": (32, 40), "pufferfish": (32, 24), "catfish": (48, 14), "crab": (24, 14)}

# ------------------------------------------------------------------ scenes
# Full-screen layers for each centrepiece, drawn for the RIGHT-hand placement.
# The left-hand placement is the exact mirror image (x -> 335 - x); the
# engine mirrors the sprites with the blitter and the fish path in code.
sfront = np.zeros((H, W), dtype=np.int32)
sfront[SY0:SY0 + SH, SX0:SX0 + SW] = front
SBX0, SBY0, SBW, SBH = 136, 30, 200, 198      # ship back layer box
assert not sback[:SBY0].any() and not sback[SBY0 + SBH:].any()
assert not sback[:, :SBX0].any() and not sback[:, SBX0 + SBW:].any()
assert not afront[:, :AX0].any() and not afront[:, AX0 + AW:].any() and not afront[:AY0].any()
assert not aback[:, :AX0].any() and not aback[:, AX0 + AW:].any() and not aback[:AY0].any()

SCENES = {
    "ship": dict(back=sback, front=sfront,
                 backbox=(SBX0, SBY0, SBW, SBH), frontbox=(SX0, SY0, SW, SH)),
    "arch": dict(back=aback, front=afront,
                 backbox=(AX0, AY0, AW, AH), frontbox=(AX0, AY0, AW, AH)),
    "none": None,
}
CFGS = [("ship", 0), ("ship", 1), ("arch", 0), ("arch", 1), ("none", 0)]   # side 0 = right, 1 = left

coral_full = np.zeros((H, W), dtype=np.int32)
coral_full[CY0:CY0 + CH, CX0:CX0 + CW] = coral

def layer(img, sprite, ox, oy):
    h_, w_ = sprite.shape
    reg = img[oy:oy + h_, ox:ox + w_]
    m_ = sprite != 0
    reg[m_] = sprite[m_]

def over(img, full):
    m_ = full != 0
    img[m_] = full[m_]

def scene_layers(scene, side):
    sc = SCENES[scene]
    if not sc:
        return None, None
    back, front_ = sc["back"], sc["front"]
    if side:
        back, front_ = back[:, ::-1], front_[:, ::-1]
    return back, front_

def to_rgb(img, rock_variant=0, gravel_variant=None):
    if gravel_variant is None:
        gravel_variant = rock_variant
    pp_ = pal.copy()
    pp_[ROCK0:ROCK0 + NROCK] = rock_tables[rock_variant]
    pp_[SAND0:SAND0 + NSAND] = gravel_tables[gravel_variant]
    return pp_[img].astype(np.uint8)

def compose_multi(cfg, fish, rock_variant=0, as_index=False):
    """Reference picture by plain layering. fish: list of (species, x, y, frame, face_left, depth)
    in drawing order (index order). Behind fish, then the centrepiece back layer, then fish
    inside/through, then the front layer, then fish in front, then the foreground coral."""
    scene, side = CFGS[cfg]
    back, front_ = scene_layers(scene, side)
    img = bg.copy()
    def draw(d):
        for (sp, x, y, fr, left, dep) in fish:
            if dep == d:
                spr = species_frames[SPECIES[sp]][fr]
                layer(img, spr[:, ::-1] if left else spr, x, y)
    draw(2)
    if back is not None:
        over(img, back)
    draw(1)
    if front_ is not None:
        over(img, front_)
    draw(0)
    over(img, coral_full)
    return img if as_index else to_rgb(img, rock_variant)
# ------------------------------------------------------------------ fish behaviour data
# The roster is built by the engine from the counts chosen on the management
# page: individual fish (3 to 7) plus an optional school of 5 neon tetras.
MAXFISH = 12
FOLLOW_OFS = [(-14, -6), (-14, 7), (-28, -2), (-26, 10)]   # school members, top-left, leader facing right
# drawing order (later = in front at the same depth): bottom dwellers first
ROSTER_ORDER = ["crab", "catfish", "angelfish", "pufferfish", "clownfish", "bluetang"]
COUNT_MAX = {"clownfish": 3, "bluetang": 2, "angelfish": 2, "pufferfish": 2, "catfish": 1, "crab": 2}
DEFAULT_COUNTS = {"clownfish": 1, "bluetang": 1, "angelfish": 0, "pufferfish": 0, "catfish": 0, "crab": 0}

def fx88(v):
    return int(round(v * 256))

SPECIES_PARAMS = {
    # vmax px/frame, accel px/frame^2, centre-y band, hover mask, wants to visit
    # the centrepiece (chance per hover, of 256), may hide by the coral, no facing (crab)
    "clownfish":  dict(vmax=1.2, acc=0.047, ymin=40, ymax=186, hov=127, visp=56, coral=1, noface=0),
    "bluetang":   dict(vmax=1.0, acc=0.040, ymin=40, ymax=180, hov=127, visp=56, coral=0, noface=0),
    "neontetra":  dict(vmax=1.4, acc=0.060, ymin=50, ymax=170, hov=63,  visp=0,  coral=1, noface=0),
    "angelfish":  dict(vmax=0.8, acc=0.030, ymin=50, ymax=160, hov=127, visp=40, coral=0, noface=0),
    "pufferfish": dict(vmax=0.7, acc=0.030, ymin=60, ymax=180, hov=127, visp=120, coral=1, noface=0),
    "catfish":    dict(vmax=0.6, acc=0.020, ymin=194, ymax=199, hov=255, visp=0, coral=0, noface=0),
    "crab":       dict(vmax=0.35, acc=0.020, ymin=215, ymax=217, hov=255, visp=0, coral=0, noface=1),
}
FOLLOW_VMAX, FOLLOW_ACC = 2.0, 0.094
CORAL_SPOT = (36, 195)

# Visit routes, centre coordinates for the right-hand placement (mirrored in code
# for the left: cx -> 336 - cx). Each step: (cx, cy, depth, hover, vmax).
# The depth of a step applies from the moment the fish leaves the previous point.
ROUTES = {
    "ship": [
        (306, 196, 0, 20, 1.0),     # below the bow
        (282, 176, 0, 30, 0.6),     # in the bow hole
        (210, 176, 1, 70, 0.6),     # inside, at the window
        (166, 176, 1, 20, 0.6),     # looking out of the stern hole
        (120, 158, 0, 0, 0.9),      # out again
    ],
    "arch": [
        (120, 168, 0, 15, 0.9),     # beside the arch
        (234, 184, 2, 50, 0.6),     # behind it, seen through the far opening
        (234, 184, 1, 40, 0.5),     # into the opening
        (222, 184, 0, 0, 0.6),      # out towards the viewer
        (150, 120, 0, 0, 1.2),
    ],
    "arch_low": [                   # same visit a little lower, for the blue tang
        (120, 168, 0, 15, 0.9),
        (234, 189, 2, 50, 0.6),
        (234, 189, 1, 40, 0.5),
        (222, 192, 0, 0, 0.6),
        (150, 120, 0, 0, 1.2),
    ],
}

# safety: every depth change on a route happens at a point where no part of
# any frame of any fish allowed on that route (either facing, +-1 px bob)
# touches the centrepiece layers that change order.
def check_route(scene, rt, species_ok):
    for side in (0, 1):
        back, front_ = scene_layers(scene, side)
        prev_depth = 0
        prev_pt = None
        for k, (cx, cy, dep, hov, vm) in enumerate(rt):
            if dep != prev_depth:
                assert prev_pt is not None, "first step must be at depth 0"
                pcx, pcy = prev_pt
                if side:
                    pcx = W - pcx
                for sp in species_ok:
                    fw_, fh_ = SPW[SPECIES[sp]]
                    for fr in species_frames[SPECIES[sp]]:
                        for left in (False, True):
                            spr = fr[:, ::-1] if left else fr
                            for bob in (0,):          # no hover bob while on a route
                                x = pcx - fw_ // 2
                                y = pcy - fh_ // 2 + bob
                                m = np.zeros((H, W), bool)
                                m[y:y + fh_, x:x + fw_] = spr != 0
                                layers = []
                                lo, hi = sorted((prev_depth, dep))
                                if lo == 0 or hi == 2:
                                    pass
                                # layers between the two depths must not cover the fish
                                between = []
                                if {prev_depth, dep} & {2} and {prev_depth, dep} & {1, 0}:
                                    between.append(back)
                                if {prev_depth, dep} & {1, 2} and {prev_depth, dep} & {0}:
                                    between.append(front_)
                                for L_ in between:
                                    if (m & (L_ != 0)).any():
                                        return False
            prev_depth = dep
            prev_pt = (cx, cy)
        assert prev_depth == 0, "routes must end in front"
        for (cx, cy, dep, hov, vm) in rt:
            for sp in species_ok:
                fw_, fh_ = SPW[SPECIES[sp]]
                x = (W - cx if side else cx) - fw_ // 2
                y = cy - fh_ // 2
                if not (0 <= x <= W - fw_ and 0 <= y - 1 and y + fh_ + 1 <= H):
                    return False
                if y + fh_ > sand_top(np.array([x + fw_ // 2]))[0] + 4:     # would sink into the gravel
                    return False
    return True

# which species can safely take each route (checked for every frame, both
# facings, both sides of the tank)
ROUTE_FOR = {}          # (centrepiece, species) -> route name or None
for sp, nm in enumerate(SPECIES):
    for scene, variants in (("ship", ["ship"]), ("arch", ["arch", "arch_low"])):
        ROUTE_FOR[(scene, nm)] = None
        if SPECIES_PARAMS[nm]["visp"]:
            for rn in variants:
                if check_route(scene, ROUTES[rn], [sp]):
                    ROUTE_FOR[(scene, nm)] = rn
                    break
print("visit routes:", {f"{nm}/{sc}": r for (sc, nm), r in ROUTE_FOR.items() if r})

# ------------------------------------------------------------------ management page
# A panel drawn over the tank by the blitter: solid fills plus anti-aliased
# text from a DejaVu Sans glyph set in VRAM. Text pixels are TEXT0+level
# (level 1..7); XOR $38 moves them to the highlight ramp at TEXT0+8.
from PIL import ImageFont
TEXT0 = 216                 # 216-223 text ramp, 224-231 highlight ramp
UI_FILL, UI_BORDER = 232, 233
UI_COLS = {UI_FILL: (12, 26, 52), UI_BORDER: (96, 160, 210)}
for k, c in UI_COLS.items():
    pal[k] = c
def blend(a, b, t):
    return tuple(round(a[j] + (b[j] - a[j]) * t) for j in range(3))
for l in range(8):
    pal[TEXT0 + l] = blend(UI_COLS[UI_FILL], (236, 240, 246), l / 7)
    pal[TEXT0 + 8 + l] = blend(UI_COLS[UI_FILL], (255, 214, 90), l / 7)
UI_FIXED0, UI_FIXED1 = TEXT0, UI_BORDER + 1      # not dimmed by the lighting
SELXOR = 0x38
assert (TEXT0 ^ SELXOR) == TEXT0 + 8

FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 10)
asc_, desc_ = FONT.getmetrics()
GH = asc_ + desc_
glyphs = []
for ch in range(32, 127):
    gw = max(1, int(math.ceil(FONT.getlength(chr(ch)))))
    im = Image.new("L", (gw + 3, GH), 0)
    ImageDraw.Draw(im).text((0, 0), chr(ch), font=FONT, fill=255)
    a = np.array(im)[:, :gw].astype(float) / 255
    lv = np.clip(np.round(a * 7), 0, 7).astype(int)
    g_ = np.where(lv > 0, TEXT0 + lv, 0)
    glyphs.append(g_)
GW = [g_.shape[1] for g_ in glyphs]

def text_width(t):
    return sum(GW[ord(c) - 32] for c in t)

# panel layout
# below the rippling surface lines and inside the TV's safe area
PX0, PY0, PW, PH = 40, 18, 256, 203
ROWH, ROW0 = 12, PY0 + 19          # (glyph rows 0, 1 and 12 are always empty)
LABX, VALX, MARKX = PX0 + 18, PX0 + 140, PX0 + 7
TITLE = "Fish Tank"
FOOTER = "SELECT: done"
SPLIT_Y = PY0 + 16
TITLE_X, TITLE_Y = PX0 + 8, PY0 + 2
# settings block: what the config file holds (after a 3-byte header)
SET_NAMES = ["cent", "side", "rock", "gravel", "light", "bubbles", "sound",
             "clownfish", "bluetang", "angelfish", "pufferfish", "catfish", "crab", "tetras"]
COLOURS = ["Grey", "Sandstone", "Red", "Slate"]
MENU = [  # label, setting index, kind (0 = cycle, 1 = fish count), values
    ("Centrepiece", 0, 0, ["Pirate ship", "Rock arch", "None"]),
    ("Position", 1, 0, ["Right", "Left"]),
    ("Rocks & arch", 2, 0, COLOURS),
    ("Gravel colour", 3, 0, COLOURS),
    ("Lighting", 4, 0, ["Day", "Dusk", "Night", "Auto"]),
    ("Bubbles", 5, 0, ["Off", "On"]),
    ("Sound", 6, 0, ["Off", "On"]),
    ("Clownfish", 7, 1, ["0", "1", "2", "3"][:COUNT_MAX["clownfish"] + 1]),
    ("Blue tang", 8, 1, ["0", "1", "2", "3"][:COUNT_MAX["bluetang"] + 1]),
    ("Angelfish", 9, 1, ["0", "1", "2", "3"][:COUNT_MAX["angelfish"] + 1]),
    ("Pufferfish", 10, 1, ["0", "1", "2", "3"][:COUNT_MAX["pufferfish"] + 1]),
    ("Catfish", 11, 1, ["0", "1", "2", "3"][:COUNT_MAX["catfish"] + 1]),
    ("Crab", 12, 1, ["0", "1", "2", "3"][:COUNT_MAX["crab"] + 1]),
    ("Neon tetras", 13, 0, ["Off", "School of 5"]),
    ("Save settings", 14, 2, ["Fire to save", "Saved", "Disk error"]),
]
NROWS = len(MENU)
assert ROW0 + NROWS * ROWH <= PY0 + PH - 3
FOOT_Y = TITLE_Y                   # the hint sits at the right of the title line
FOOT_X = PX0 + PW - 8
DEFAULT_SET = [0, 0, 0, 0, 0, 1, 0] + [DEFAULT_COUNTS[n] for n in
               ["clownfish", "bluetang", "angelfish", "pufferfish", "catfish", "crab"]] + [0]
COUNT_SET = {"clownfish": 7, "bluetang": 8, "angelfish": 9, "pufferfish": 10, "catfish": 11, "crab": 12}
MIN_IND, MAX_IND = 1, 7
for row in MENU:
    for v in row[3]:
        assert LABX + text_width(row[0]) < VALX - 4 and VALX + text_width(v) < PX0 + PW - 6, (row, v)
assert text_width(FOOTER) < PW - 8

def render_panel(img, sel, settings, rows=None):
    """Reference: what the engine draws (into an index image)."""
    def fill(x0, y0, w_, h_, c):
        img[y0:y0 + h_, x0:x0 + w_] = c
    def text(x, y, t, hi=False):
        for ch in t:
            g_ = glyphs[ord(ch) - 32]
            if hi:
                g_ = np.where(g_ > 0, g_ ^ SELXOR, 0)
            reg = img[y:y + GH, x:x + g_.shape[1]]
            m_ = g_ != 0
            reg[m_] = g_[m_]
            x += g_.shape[1]
    if rows is None:
        fill(PX0, PY0, PW, PH, UI_BORDER)
        fill(PX0 + 2, PY0 + 2, PW - 4, PH - 4, UI_FILL)
        text(TITLE_X, TITLE_Y, TITLE)
        fill(PX0 + 6, SPLIT_Y, PW - 12, 1, UI_BORDER)
        text(FOOT_X - text_width(FOOTER), FOOT_Y, FOOTER)
        rows = range(NROWS)
    for r in rows:
        y = ROW0 + r * ROWH
        fill(PX0 + 3, y, PW - 6, ROWH, UI_FILL)
        lab, si, kind, vals = MENU[r]
        hi = r == sel
        if hi:
            text(MARKX, y, ">", True)
        text(LABX, y, lab, hi)
        text(VALX, y, vals[settings[si]], hi)
    return img

# ------------------------------------------------------------------ VRAM image
VRAM = bytearray(512 * 1024)
BUFA, BUFB = 0x00000, 0x13B00
WORKBG = 0x27600          # composed background, copied every frame
BASEBG = 0x3B100          # clean background (no centrepiece)
addr = BASEBG + W * H
def alloc(n):
    global addr
    a = addr
    addr += n
    return a
SHIPBACKV = alloc(SBW * SBH)
SHIPFRONTV = alloc(SW * SH)
ARCHBACKV = alloc(AW * AH)
ARCHFRONTV = alloc(AW * AH)
frame_addr = []
FISHV = addr
for nm in SPECIES:
    fw_, fh_ = SPW[nm]
    for f in species_frames[nm]:
        frame_addr.append(alloc(fw_ * fh_))
CORALV = alloc(CW * CH)
glyph_addr = []
for g_ in glyphs:
    glyph_addr.append(alloc(g_.size))
HOFS = addr - glyph_addr[0]          # highlighted copy of the glyphs follows
for g_ in glyphs:
    alloc(g_.size)
FLKV = alloc(FLKW * FLKH * len(FLAKES))
LOAD_END = addr
XDLV = 0x7E000            # XDL A +0, B +$100; scene builders +$200 + cfg*$100
BUILDV = 0x7E200
LISTV = 0x7F000           # frame list A +0, B +$400 (built every frame by the 6502)
LISTB_OFF = 0x400
assert addr <= XDLV, hex(addr)

def put(a, arr):
    b = np.ascontiguousarray(arr).astype(np.uint8).tobytes()
    VRAM[a:a + len(b)] = b
    return len(b)

def box(full, bx):
    x0, y0, w_, h_ = bx
    return full[y0:y0 + h_, x0:x0 + w_]

put(BASEBG, bg)
put(SHIPBACKV, box(sback, (SBX0, SBY0, SBW, SBH)))
put(SHIPFRONTV, front)
put(ARCHBACKV, box(aback, (AX0, AY0, AW, AH)))
put(ARCHFRONTV, box(afront, (AX0, AY0, AW, AH)))
k = 0
for nm in SPECIES:
    for f in species_frames[nm]:
        put(frame_addr[k], f)
        k += 1
put(CORALV, coral)
for k_, f_ in enumerate(FLAKES):
    put(FLKV + k_ * FLKW * FLKH, f_)
for a_, g_ in zip(glyph_addr, glyphs):
    put(a_, g_)
    put(a_ + HOFS, np.where(g_ > 0, g_ ^ SELXOR, 0))

GMON, OVOFF, RPTL, OVADR, ATT, END = 0x0002, 0x0004, 0x0020, 0x0040, 0x0800, 0x8000
OVPRI = 0xF0              # overlay in front of the playfields, behind players (bubbles)
def xdl(buf):
    """One entry per line for the top SURF lines (each gets its own start
    address for the ripple), then the rest of the picture in one entry.
    Returns the bytes and the offsets of the SURF address fields."""
    b = bytearray()
    ofs = []
    for i in range(SURF):
        ctrl = OVADR | (GMON | ATT if i == 0 else 0)
        b += ctrl.to_bytes(2, "little")
        ofs.append(len(b))
        b += (buf + i * W).to_bytes(3, "little") + W.to_bytes(2, "little")
        if i == 0:
            b += bytes([0x12, OVPRI])     # wide (336), palette 1
    b += (RPTL | OVADR).to_bytes(2, "little")
    b += bytes([H - SURF - 1])
    b += (buf + SURF * W).to_bytes(3, "little") + W.to_bytes(2, "little")
    b += (OVOFF | END).to_bytes(2, "little")
    return b, ofs
XDL_OFS = None
for i, buf in enumerate((BUFA, BUFB)):
    x_, XDL_OFS = xdl(buf)
    assert len(x_) <= 0x100
    VRAM[XDLV + i * 0x100: XDLV + i * 0x100 + len(x_)] = x_

def bcb(src, sstep, sstepx, dst, dstep, w, h, andm, xorm, ctrl):
    b = bytearray()
    b += src.to_bytes(3, "little") + (sstep & 0xFFFF).to_bytes(2, "little") + bytes([sstepx & 0xFF])
    b += dst.to_bytes(3, "little") + (dstep & 0xFFFF).to_bytes(2, "little") + bytes([1])
    b += (w - 1).to_bytes(2, "little") + bytes([h - 1])
    b += bytes([andm, xorm, 0, 0, 0, ctrl])
    assert len(b) == 21
    return b

NEXT = 8
FRAME_SLOTS = 47          # background copy + up to 47 blits per frame
for i, buf in enumerate((BUFA, BUFB)):        # each frame list starts with the background copy
    b0 = bcb(WORKBG, W, 1, buf, W, W, H, 0xFF, 0, 0 | NEXT)
    base_ = LISTV + i * LISTB_OFF
    VRAM[base_: base_ + 21] = b0
    for k in range(1, FRAME_SLOTS + 1):       # the fields the 6502 never changes
        VRAM[base_ + 21 * k: base_ + 21 * k + 21] = bcb(ZEROV if False else 0, 0, 1, 0, W, 1, 1, 0xFF, 0, 1)
    assert 21 * (FRAME_SLOTS + 1) <= LISTB_OFF

def sprite_blit(src, bx, dst, dstep, dx0, dy0, mirror, mode):
    x0, y0, w_, h_ = bx
    if mirror:
        return bcb(src + w_ - 1, w_, -1, dst + dy0 * dstep + dx0, dstep, w_, h_, 0xFF, 0, mode)
    return bcb(src, w_, 1, dst + dy0 * dstep + dx0, dstep, w_, h_, 0xFF, 0, mode)

def mx(bx, side):
    x0, y0, w_, h_ = bx
    return (W - x0 - w_) if side else x0

cfg_desc = []
for c, (scene, side) in enumerate(CFGS):
    items = [bcb(BASEBG, W, 1, WORKBG, W, W, H, 0xFF, 0, 0)]
    front_desc = back_desc = (0, 0, 0, 0, 0, 0)
    if scene != "none":
        sc = SCENES[scene]
        bsrc = SHIPBACKV if scene == "ship" else ARCHBACKV
        fsrc = SHIPFRONTV if scene == "ship" else ARCHFRONTV
        bb, fb = sc["backbox"], sc["frontbox"]
        items.append(sprite_blit(bsrc, bb, WORKBG, W, mx(bb, side), bb[1], side, 1))
        items.append(sprite_blit(fsrc, fb, WORKBG, W, mx(fb, side), fb[1], side, 1))
        # the engine clips straight from these sprites (reading them
        # backwards when the centrepiece is on the left)
        front_desc = (mx(fb, side), fb[1], fb[2], fb[3], fsrc, side)
        back_desc = (mx(bb, side), bb[1], bb[2], bb[3], bsrc, side)
    items.append(bcb(CORALV, CW, 1, WORKBG + CY0 * W + CX0, W, CW, CH, 0xFF, 0, 1))
    lst = bytearray()
    for kk, it in enumerate(items):
        it = bytearray(it)
        if kk < len(items) - 1:
            it[20] |= NEXT
        lst += it
    assert len(lst) <= 0x100
    a_ = BUILDV + c * 0x100
    VRAM[a_:a_ + len(lst)] = lst
    cfg_desc.append((front_desc, back_desc))

load_banks = sorted({a // 4096 for a in range(BASEBG, LOAD_END)} | {XDLV // 4096, LISTV // 4096})
with open(os.path.join(OUT, "vram4.bin"), "wb") as f:
    for bk in load_banks:
        f.write(VRAM[bk * 4096:(bk + 1) * 4096])
import lz
packed, pk_ofs = bytearray(), 0
with open(os.path.join(OUT, "vramload4.inc"), "w") as f:
    f.write("; generated by gen.py: load VRAM through the MEMAC window, 4K at a time;\n")
    f.write("; most chunks are packed (lz.py) and unpacked straight into VBXE memory\n")
    for kk, bk in enumerate(load_banks):
        raw_ = bytes(VRAM[bk * 4096:(bk + 1) * 4096])
        p_ = lz.pack(raw_)
        assert lz.unpack(p_) == raw_
        f.write(f"        org nextbank\n        dta ${bk:02X}\n")
        if len(p_) < 4096:
            f.write(f"        org $8000\n        ins 'vramlz.bin',{len(packed)},{len(p_)}\n        ini dpk\n")
            packed += p_
        else:
            f.write(f"        org $8000\n        ins 'vramlz.bin',{len(packed)},4096\n        ini cpbk\n")
            packed += raw_
with open(os.path.join(OUT, "vramlz.bin"), "wb") as f:
    f.write(packed)
print("VRAM load data:", len(load_banks) * 4096, "bytes, packed", len(packed))

# ------------------------------------------------------------------ milestone 3 data
RIPPLE = np.zeros((64, SURF), dtype=int)
for ph in range(64):
    for i in range(SURF):
        A = 2.0 * (1 - i / SURF)
        RIPPLE[ph, i] = int(round(A * (1 + math.sin(ph * 2 * math.pi / 64 + i * 0.55))))
assert RIPPLE.min() >= 0 and RIPPLE.max() <= 4
SCALE = np.array([[min(255, round(c * 2 * l / 15)) for c in range(128)] for l in range(16)], dtype=int)
# (R, G, B normal, R, G, B glow, bubble colour register value)
LIGHTS = [
    (15, 15, 15, 15, 15, 15, 0x9E),    # day
    (13, 9, 7, 14, 11, 10, 0x2A),      # dusk: warm, coral a little brighter
    (3, 4, 7, 11, 7, 13, 0x92),        # night: dim and blue, coral glows
]
BSHAPES = [
    [0b01000000, 0b10100000, 0b01000000],                                   # small
    [0b01100000, 0b10010000, 0b10010000, 0b01100000],                       # medium
    [0b00111000, 0b01000100, 0b10000010, 0b10000010, 0b01000100, 0b00111000],  # large
]
BMAXS = [4, 3, 1]                  # how far each can be shifted right inside the byte
BWOB = [int(round(2 + 2 * math.sin(i * 2 * math.pi / 32))) for i in range(32)]   # 0..4

def lit_palette(level, master):
    """What the engine writes for lighting 'level' (index into LIGHTS) and spark phase 0."""
    L_ = LIGHTS[level]
    out = np.zeros((256, 3), dtype=int)
    for i in range(256):
        lv = L_[3:6] if PINK0 <= i < ORNG0 + NORNG else L_[0:3]
        c = master[i]
        out[i] = [SCALE[lv[j], c[j] >> 1] for j in range(3)]
    return out

# ------------------------------------------------------------------ tables for the engine
def dtalist(vals):
    return "\n".join("        dta " + ",".join(f"${v & 255:02X}" for v in vals[i:i + 16])
                     for i in range(0, len(vals), 16))

def lohi(name, vals):
    return f"{name}l\n" + dtalist([v & 255 for v in vals]) + f"\n{name}h\n" + dtalist([(v >> 8) & 255 for v in vals]) + "\n"

with open(os.path.join(OUT, "tables4.inc"), "w") as f:
    f.write("; generated by gen.py for tank4.asm\n")
    f.write(f"SCRW    = {W}\nSCRH    = {H}\nBUFB    = ${BUFB:06X}\nXDLV    = ${XDLV:06X}\n")
    f.write(f"BUILDV  = ${BUILDV:06X}\nLISTV   = ${LISTV:06X}\nLISTBOFF = ${LISTB_OFF:04X}\n")
    f.write(f"MAXFISH = {MAXFISH}\nNCFG    = {len(CFGS)}\nNSPEC   = {len(SPECIES)}\n")
    f.write(f"CORALCX = {CORAL_SPOT[0]}\nCORALCY = {CORAL_SPOT[1]}\n")
    f.write(f"CORX1   = {CX0 + CW}\nCORY0   = {CY0}\nFSLOTS  = {FRAME_SLOTS}\n\n")
    f.write(f"FLKV    = ${FLKV:06X}\nFLKW    = {FLKW}\nFLKH    = {FLKH}\n\n")
    ys = [y * W for y in range(H)]
    f.write("ylo\n" + dtalist([v & 255 for v in ys]) + "\n")
    f.write("ymid\n" + dtalist([(v >> 8) & 255 for v in ys]) + "\n")
    f.write("yhi\n" + dtalist([(v >> 16) & 255 for v in ys]) + "\n")
    f.write("; frame addresses: species*10 + frame\n")
    f.write("flo\n" + dtalist([v & 255 for v in frame_addr]) + "\n")
    f.write("fmid\n" + dtalist([(v >> 8) & 255 for v in frame_addr]) + "\n")
    f.write("fhi\n" + dtalist([(v >> 16) & 255 for v in frame_addr]) + "\n")
    f.write("; species: " + ", ".join(f"{i}={n}" for i, n in enumerate(SPECIES)) + "\n")
    cols = {k: [] for k in ["spw", "sph", "sphw", "sphh", "spvl", "spvh", "spacc", "spxmin", "spxhr",
                            "spymin", "spyr", "sphov", "spfrb", "spvp", "spcor", "spmxl", "spmxh", "spmy", "spnf"]}
    for s_, nm in enumerate(SPECIES):
        fw_, fh_ = SPW[nm]
        P = SPECIES_PARAMS[nm]
        cols["spw"].append(fw_); cols["sph"].append(fh_)
        cols["sphw"].append(fw_ // 2); cols["sphh"].append(fh_ // 2)
        cols["spvl"].append(fx88(P["vmax"]) & 255); cols["spvh"].append(fx88(P["vmax"]) >> 8)
        cols["spacc"].append(max(1, fx88(P["acc"])))
        cols["spxmin"].append(fw_ // 2 + 4); cols["spxhr"].append((W - fw_ - 8) // 2)
        cols["spymin"].append(P["ymin"]); cols["spyr"].append(max(1, P["ymax"] - P["ymin"]))
        cols["sphov"].append(P["hov"]); cols["spfrb"].append(s_ * 10)
        cols["spvp"].append(P["visp"]); cols["spcor"].append(P["coral"])
        cols["spmxl"].append((W - fw_) & 255); cols["spmxh"].append((W - fw_) >> 8)
        cols["spmy"].append(H - fh_); cols["spnf"].append(P["noface"])
    for k_, v in cols.items():
        f.write(k_ + "\n" + dtalist(v) + "\n")
    f.write(f"FOLVL   = {fx88(FOLLOW_VMAX) & 255}\nFOLVH   = {fx88(FOLLOW_VMAX) >> 8}\nFOLACC  = {fx88(FOLLOW_ACC)}\n")
    f.write("folx\n" + dtalist([o[0] for o in FOLLOW_OFS]) + "\nfoly\n" + dtalist([o[1] for o in FOLLOW_OFS]) + "\n")
    f.write(f"TETRA   = {SPECIES.index('neontetra')}\n")
    f.write("; roster build order (drawing order) and where each count lives in the settings\n")
    f.write("rostsp\n" + dtalist([SPECIES.index(n) for n in ROSTER_ORDER]) + "\n")
    f.write("rostset\n" + dtalist([COUNT_SET[n] for n in ROSTER_ORDER]) + "\n")
    f.write(f"NROST   = {len(ROSTER_ORDER)}\n")
    # routes: 7 bytes per step
    for nm, rt in ROUTES.items():
        f.write(f"route_{nm}\n")
        for (cx, cy, dep, hov, vm) in rt:
            f.write(dtalist([cx & 255, cx >> 8, cy, dep, hov, fx88(vm) & 255, fx88(vm) >> 8]) + "\n")
    rl, rh, rn = [], [], []
    for scene in ("ship", "arch"):
        for nm in SPECIES:
            r_ = ROUTE_FOR[(scene, nm)]
            rl.append(f"<route_{r_}" if r_ else "0"); rh.append(f">route_{r_}" if r_ else "0")
            rn.append(len(ROUTES[r_]) if r_ else 0)
    f.write("; route per centrepiece (ship, arch) x species\n")
    f.write("rtl\n        dta " + ",".join(rl) + "\nrth\n        dta " + ",".join(rh) + "\n")
    f.write("rtn\n" + dtalist(rn) + "\n")
    f.write("bobtab\n" + dtalist([int(round(math.sin(i / 64 * 2 * math.pi))) for i in range(64)]) + "\n")
    f.write("turnseq\n" + dtalist([8, 8, 9, 9, 9, 9, 8, 8]) + "\n")
    # sprites redrawn over fish: 0 = centrepiece front, 1 = coral, 2 = centrepiece back
    sprs = [(0, 0, 0, 0, 0, 0), (CX0, CY0, CW, CH, CORALV, 0), (0, 0, 0, 0, 0, 0)]
    for name, idx, fn in [("sprx0l", 0, lambda v: v & 255), ("sprx0h", 0, lambda v: v >> 8),
                          ("spry0", 1, lambda v: v), ("sprw", 2, lambda v: v), ("sprh", 3, lambda v: v),
                          ("spral", 4, lambda v: v & 255), ("spram", 4, lambda v: (v >> 8) & 255),
                          ("sprah", 4, lambda v: v >> 16), ("sprmir", 5, lambda v: v)]:
        f.write(name + "\n" + dtalist([fn(sp[idx]) & 255 for sp in sprs]) + "\n")
    f.write("slotdummy dta 0\n")
    f.write("; configurations: " + ", ".join(f"{c}={sc}/{'left' if sd else 'right'}" for c, (sc, sd) in enumerate(CFGS)) + "\n")
    f.write("; per configuration 18 bytes: front then back (x0l x0h y0 w h al am ah mirror)\ncfgdesc\n")
    for (fd, bd) in cfg_desc:
        vals = []
        for (x0, y0, w_, h_, a_, mr) in (fd, bd):
            vals += [x0 & 255, x0 >> 8, y0, w_, h_, a_ & 255, (a_ >> 8) & 255, a_ >> 16, mr]
        f.write(dtalist(vals) + "\n")
    # ---- management page
    f.write(f"TEXT0   = {TEXT0}\nUI_FILL = {UI_FILL}\nUI_BORDER = {UI_BORDER}\nUI_FIX0 = {UI_FIXED0}\nUI_FIX1 = {UI_FIXED1}\n")
    f.write(f"HOFS    = ${HOFS:X}\nSELXOR  = ${SELXOR:02X}\nGH      = {GH}\nPX0     = {PX0}\nPY0     = {PY0}\nPW      = {PW}\nPH      = {PH}\n")
    f.write(f"ROWH    = {ROWH}\nROW0    = {ROW0}\nLABX    = {LABX}\nVALX    = {VALX}\nMARKX   = {MARKX}\n")
    f.write(f"SPLITY  = {SPLIT_Y}\nFOOTY   = {FOOT_Y}\nTITLEX  = {TITLE_X}\nTITLEY  = {TITLE_Y}\n")
    f.write(f"FOOTX   = {FOOT_X - text_width(FOOTER)}\nNROWS   = {NROWS}\nNSET    = {len(SET_NAMES)}\n")
    f.write(f"MININD  = {MIN_IND}\nMAXIND  = {MAX_IND}\n")
    f.write("glo\n" + dtalist([v & 255 for v in glyph_addr]) + "\ngmid\n" + dtalist([(v >> 8) & 255 for v in glyph_addr]) +
            "\nghi\n" + dtalist([v >> 16 for v in glyph_addr]) + "\ngwid\n" + dtalist(GW) + "\n")
    def cstr(name, t):
        return f"{name}\n        dta c'{t}',0\n"
    f.write(cstr("s_title", TITLE) + cstr("s_foot", FOOTER) + cstr("s_mark", ">"))
    for r, (lab, si, kind, vals) in enumerate(MENU):
        f.write(cstr(f"s_lab{r}", lab))
        for v_, t in enumerate(vals):
            f.write(cstr(f"s_val{r}_{v_}", t))
    f.write("labl\n        dta " + ",".join(f"<s_lab{r}" for r in range(NROWS)) + "\nlabh\n        dta " + ",".join(f">s_lab{r}" for r in range(NROWS)) + "\n")
    vl, vh = [], []
    for r, (lab, si, kind, vals) in enumerate(MENU):
        for v_ in range(4):
            nm_ = f"s_val{r}_{min(v_, len(vals) - 1)}"
            vl.append("<" + nm_); vh.append(">" + nm_)
    f.write("vall\n        dta " + ",".join(vl) + "\nvalh\n        dta " + ",".join(vh) + "\n")
    f.write("rowset\n" + dtalist([m[1] for m in MENU]) + "\nrowkind\n" + dtalist([m[2] for m in MENU]) +
            "\nrownv\n" + dtalist([len(m[3]) for m in MENU]) + "\n")
    f.write("rowy\n" + dtalist([ROW0 + r * ROWH for r in range(NROWS)]) + "\n")
    f.write("defset\n" + dtalist(DEFAULT_SET) + "\n")
    nv = [0] * (len(SET_NAMES) + 1)       # + the save row's status
    for (lab, si, kind, vals) in MENU:
        nv[si] = len(vals)
    f.write("setnv\n" + dtalist(nv) + "\n")
    p_ = pal.clip(0, 255)
    f.write("; palette 1, 256 entries x RGB\npaltab\n" + dtalist([int(c_) for c_ in p_.flatten()]) + "\n")
    f.write("; rock colour variants (32 x RGB): " + ", ".join(v[0] for v in ROCK_VARIANTS) + "\nrocktab\n")
    for t in rock_tables:
        f.write(dtalist([c_ for e in t for c_ in e]) + "\n")
    f.write("; matching gravel colours (32 x RGB)\ngravtab\n")
    for t in gravel_tables:
        f.write(dtalist([c_ for e in t for c_ in e]) + "\n")
    # --- milestone 3 ---
    f.write(f"SURF    = {SURF}\nSPARK0  = {SPARK0}\nNSPARK  = {NSPARK}\nAIRX    = {AIRX}\nAIRY    = {AIRY}\n")
    f.write(f"OVPRI   = ${OVPRI:02X}\nROCK0   = {ROCK0}\nSAND0   = {SAND0}\nGLOW0   = {PINK0}\nGLOW1   = {ORNG0 + NORNG}\n")
    f.write("; offsets of the SURF line-address fields inside each XDL\nxdlofs\n" + dtalist(XDL_OFS) + "\n")
    rb = [i * W for i in range(SURF)]
    f.write("ripl\n" + dtalist([v & 255 for v in rb]) + "\nripm\n" + dtalist([(v >> 8) & 255 for v in rb]) + "\n")
    f.write("; ripple: 64 phases x SURF lines, start-address offset 0..4 px\nriptab\n")
    f.write(dtalist(RIPPLE.flatten().tolist()) + "\n")
    f.write("; light scaling: 16 levels x 128 (component/2): value = c * level / 15\nscale\n")
    f.write(dtalist(SCALE.flatten().tolist()) + "\n")
    f.write("; lighting: day, dusk, night - levels R,G,B normal then R,G,B glow (coral), bubble colour\nlights\n")
    for L_ in LIGHTS:
        f.write(dtalist(list(L_)) + "\n")
    f.write("sparkc\n" + dtalist([c_ for e in SPARK_COLS for c_ in e]) + "\n")
    f.write("; bubble shapes (8 rows each, 0 = end), widths for the wobble limit\nbshape\n")
    for sh in BSHAPES:
        f.write(dtalist(sh + [0] * (8 - len(sh))) + "\n")
    f.write("bwob\n" + dtalist(BWOB) + "\n")
    f.write("bmaxs\n" + dtalist(BMAXS) + "\n")
    f.write("bhgt\n" + dtalist([len(sh) for sh in BSHAPES]) + "\n")
    f.write("; pre-shifted bubble shapes: (size*5 + shift)*8 + row\nbshift\n")
    for sz, sh in enumerate(BSHAPES):
        for k in range(5):
            f.write(dtalist([(r >> k) for r in sh] + [0] * (8 - len(sh))) + "\n")
    rbB = [BUFB + i * W for i in range(SURF)]
    f.write("ripbl\n" + dtalist([v & 255 for v in rbB]) + "\nripbm\n" + dtalist([(v >> 8) & 255 for v in rbB]) +
            "\nripbh\n" + dtalist([(v >> 16) & 255 for v in rbB]) + "\n")

if __name__ == "__main__":
    print("VRAM used up to", hex(addr), " loaded:", len(load_banks) * 4, "KB")
    prev = os.path.join(OUT, "preview")
    os.makedirs(prev, exist_ok=True)
    demo = [(0, 120, 60, 2, False, 0), (1, 200, 100, 3, True, 0), (2, 60, 140, 5, False, 0),
            (2, 76, 146, 1, False, 0), (2, 46, 150, 6, False, 0), (0, 218, 167, 0, False, 1)]
    for v in range(4):
        Image.fromarray(compose_multi(0, demo, v)).resize((W * 3, H * 3), Image.NEAREST).save(f"{prev}/m2_rock{v}.png")
