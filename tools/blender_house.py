#!/usr/bin/env python3
"""LaxFoo Racing: the house.

Builds the house shell the Home Circuit runs through (rooms, door and window openings, ceilings,
roof, yard, pool) as one GLB, places the CC0 Poly Haven furniture so it shades the bake, and bakes
the indirect + sky + lamp lighting with Cycles into three lightmaps (floor, walls, ceiling).
The sun's DIRECT light is left out of the bake on purpose: the game adds it in real time so the
rigs cast proper shadows through the windows.

  python3 tools/blender_house.py --track track.json --models <polyhaven models dir> --hdri sky.hdr --out build/house [--bake]

Plan coordinates are the game's (x right, y down, units); Blender is (x, -y, z up) so the default
glTF export lands on three.js (x, height, y).  1 real metre of house = S_REAL units (the rigs are
RC scale: 1 rig metre = 11.3 units, so the house is 10x).
"""
import bpy, json, math, os, sys, argparse, glob
import numpy as np
from mathutils import Vector

ap = argparse.ArgumentParser()
ap.add_argument('--track', required=True); ap.add_argument('--models', required=True)
ap.add_argument('--hdri', required=True); ap.add_argument('--out', required=True)
ap.add_argument('--layout', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'house_layout.json'))
ap.add_argument('--bake', action='store_true'); ap.add_argument('--samples', type=int, default=160)
ap.add_argument('--preview', action='store_true')
args = ap.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:])
os.makedirs(args.out, exist_ok=True)

S_REAL = 113.0
CEIL, DOOR_H, WALL_T = 305.0, 237.0, 14.0
LOT = (-260.0, -180.0, 3460.0, 2480.0)
TRK = json.load(open(args.track))
PTS = np.array([[p[0], p[1]] for p in TRK['pts']])
WALL_OFF = TRK['WALL']
POOL = TRK['pool']; POOL_R = (POOL['x'], POOL['y'], POOL['x']+POOL['w'], POOL['y']+POOL['h'])

def track_dist(x, y):
    return float(np.sqrt(((PTS - np.array([x, y]))**2).sum(1).min()))

# ------------------------------------------------------------------ floor plan
ROOMS = {   # rect = x0,y0,x1,y1 ; paint = linear wall colour ; lamp = (w,d,radiance rgb)
    'garage':  dict(rect=(600, 1500, 1560, 2300), floor='floorConcrete', tile=340, paint=(0.72, 0.72, 0.70)),
    'bedroom': dict(rect=(1560, 1500, 2080, 2300), floor='floorCarpet', tile=170, paint=(0.42, 0.55, 0.70)),
    'kitchen': dict(rect=(1500, 80, 2080, 800), floor='floorTile', tile=226, paint=(0.80, 0.77, 0.68)),
    'living':  dict(rect=(600, 380, 1500, 1500), floor='floorWood', tile=250, paint=(0.76, 0.74, 0.70)),
    'hall':    dict(rect=(60, 900, 600, 2300), floor='floorParquet', tile=200, paint=(0.62, 0.70, 0.62)),
}
PATCHES = [  # outdoor hard surfaces: name, rect, tile
    ('floorConcrete', (720, 2300, 1200, 2480), 340),     # driveway apron outside the garage door
    ('patio', (2080, 1600, 2340, 2180), 226),            # outside the bedroom slider
    ('patio', (2080, 150, 2340, 650), 226),              # outside the kitchen door
    ('patio', (POOL_R[0]-70, POOL_R[1]-70, POOL_R[2]+70, POOL_R[3]+70), 226),
]
# wall runs: (axis, at, a0, a1, sideA, sideB, [manual openings (a0,a1,z0,z1,kind)])
# for axis 'x' (a wall along y at x=at): sideA is the room on the -x side, sideB on the +x side
# for axis 'y' (a wall along x at y=at): sideA is the room on the -y side, sideB on the +y side
# a side is a room name, 'ext' (visible exterior), or None (never seen: no face)
W, D = 'window', 'door'
RUNS = [
    ('x', 60, 900, 2300, None, 'hall', [(1080, 1280, 95, 237, W), (1480, 1680, 95, 237, W), (1900, 2100, 95, 237, W)]),
    ('y', 900, 60, 600, None, 'hall', [(230, 430, 95, 237, W)]),
    ('y', 2300, 60, 600, 'hall', None, [(230, 430, 95, 237, W)]),
    ('x', 600, 380, 900, None, 'living', [(520, 760, 80, 237, W)]),
    ('x', 600, 900, 1500, 'hall', 'living', []),
    ('x', 600, 1500, 2300, 'hall', 'garage', []),
    ('y', 380, 600, 1500, None, 'living', [(720, 960, 80, 237, W), (1100, 1340, 80, 237, W)]),
    ('x', 1500, 80, 380, None, 'kitchen', []),
    ('x', 1500, 380, 800, 'living', 'kitchen', []),
    ('x', 1500, 800, 1500, 'living', 'ext', [(960, 1400, 60, 240, W)]),
    ('y', 80, 1500, 2080, None, 'kitchen', [(1640, 1940, 118, 237, W)]),
    ('x', 2080, 80, 800, 'kitchen', 'ext', []),
    ('y', 800, 1500, 2080, 'kitchen', 'ext', [(1700, 1980, 95, 237, W)]),
    ('y', 1500, 600, 1500, 'living', 'garage', []),
    ('y', 1500, 1500, 1560, 'ext', 'garage', []),
    ('y', 1500, 1560, 2080, 'ext', 'bedroom', [(1700, 1960, 95, 237, W)]),
    ('x', 1560, 1500, 2300, 'garage', 'bedroom', []),
    ('x', 2080, 1500, 2300, 'bedroom', 'ext', []),
    ('y', 2300, 1560, 2080, 'bedroom', None, [(1700, 1960, 95, 237, W)]),
    ('y', 2300, 600, 1560, 'garage', None, [(770, 1150, 0, 240, D), (1290, 1470, 120, 237, W)]),
]
LAMPS = {  # ceiling fixtures: room -> (w, d, radiance rgb, [(x,y)...])
    'garage':  (170, 26, (16, 17, 18), [(840, 1740), (1320, 1740), (840, 2110), (1320, 2110)]),
    'bedroom': (56, 56, (15, 12.5, 9.5), [(1820, 1740), (1820, 2090)]),
    'kitchen': (38, 38, (22, 19, 15), [(1640, 250), (1800, 250), (1960, 250), (1640, 620), (1800, 620), (1960, 620)]),
    'living':  (40, 40, (22, 18.5, 14), [(780, 640), (1090, 640), (1350, 930), (820, 1010), (1100, 1250), (1350, 1320)]),
    'hall':    (44, 44, (18, 15.5, 12), [(330, 1050), (330, 1400), (330, 1750), (330, 2110)]),
}
LM_A = dict(x0=LOT[0], y0=LOT[1], w=LOT[2]-LOT[0], h=LOT[3]-LOT[1], px=(1680, 1200))       # floor / ground, planar
LM_C = dict(x0=40.0, y0=60.0, w=2060.0, h=2260.0, px=(640, 704))                            # ceilings, planar
LM_B = dict(px=(2048, 2048), scale=0.72, pad=6)                                              # walls, packed strips
LM_MAX, LM_GAMMA = 1.5, 3.0     # stored = (radiance_for_white / LM_MAX) ** (1/LM_GAMMA)

def room_at(x, y):
    for n, r in ROOMS.items():
        x0, y0, x1, y1 = r['rect']
        if x0 <= x < x1 and y0 <= y < y1: return n
    return None

# ------------------------------------------------------------------ geometry buffers
class Buf:
    def __init__(s, name, lm): s.name = name; s.lm = lm; s.v = []; s.f = []; s.uv0 = []; s.uv1 = []; s.col = []
    def quad(s, pts, n, uv0, uv1, col=(1, 1, 1)):
        """pts: 4 plan-space (x,y,z) corners in order around the quad; n: plan-space normal it must face."""
        b = [Vector((p[0], -p[1], p[2])) for p in pts]
        fn = (b[1]-b[0]).cross(b[2]-b[0])
        if fn.dot(Vector((n[0], -n[1], n[2]))) < 0: pts = pts[::-1]; uv0 = uv0[::-1]; uv1 = uv1[::-1]
        i = len(s.v); s.v += [(p[0], -p[1], p[2]) for p in pts]; s.f.append((i, i+1, i+2, i+3))
        s.uv0 += [(u, 1-v) for u, v in uv0]; s.uv1 += [(u, 1-v) for u, v in uv1]; s.col += [col]*4
BUFS = {}
def buf(name, lm=None):
    if name not in BUFS: BUFS[name] = Buf(name, lm)
    return BUFS[name]
def uvA(x, y): return ((x-LM_A['x0'])/LM_A['w'], (y-LM_A['y0'])/LM_A['h'])
def uvC(x, y): return ((x-LM_C['x0'])/LM_C['w'], (y-LM_C['y0'])/LM_C['h'])

def hquad(name, lm, x0, y0, x1, y1, z, tile, up=True, uvf=uvA, col=(1, 1, 1)):
    pts = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    buf(name, lm).quad(pts, (0, 0, 1 if up else -1), [(p[0]/tile, p[1]/tile) for p in pts], [uvf(p[0], p[1]) for p in pts], col)

def box(name, x0, y0, z0, x1, y1, z1, tile=100.0, lm=None, uv1=None, faces='xXyYzZ', col=(1, 1, 1)):
    """axis-aligned box; `faces` picks which sides to emit (x = -x side, X = +x side ...). uv1: fn(x,y,z) or None."""
    f1 = uv1 or (lambda x, y, z: (0.0, 0.0)); b = buf(name, lm)
    def q(pts, n, ax):
        if ax == 'x': uv0 = [(p[1]/tile, -p[2]/tile) for p in pts]
        elif ax == 'y': uv0 = [(p[0]/tile, -p[2]/tile) for p in pts]
        else: uv0 = [(p[0]/tile, p[1]/tile) for p in pts]
        b.quad(pts, n, uv0, [f1(*p) for p in pts], col)
    if 'x' in faces: q([(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)], (-1, 0, 0), 'x')
    if 'X' in faces: q([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], (1, 0, 0), 'x')
    if 'y' in faces: q([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], (0, -1, 0), 'y')
    if 'Y' in faces: q([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], (0, 1, 0), 'y')
    if 'z' in faces: q([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)], (0, 0, -1), 'z')
    if 'Z' in faces: q([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], (0, 0, 1), 'z')

# ------------------------------------------------------------------ ground
def build_ground():
    regions = [(r['floor'], r['rect'], r['tile'], 0.0) for r in ROOMS.values()] + [(n, rc, t, 0.0) for n, rc, t in PATCHES]
    xs = sorted({LOT[0], LOT[2], POOL_R[0], POOL_R[2]} | {v for _, rc, _, _ in regions for v in (rc[0], rc[2])})
    ys = sorted({LOT[1], LOT[3], POOL_R[1], POOL_R[3]} | {v for _, rc, _, _ in regions for v in (rc[1], rc[3])})
    for i in range(len(xs)-1):
        for j in range(len(ys)-1):
            x0, x1, y0, y1 = xs[i], xs[i+1], ys[j], ys[j+1]; cx, cy = (x0+x1)/2, (y0+y1)/2
            if POOL_R[0] <= cx < POOL_R[2] and POOL_R[1] <= cy < POOL_R[3]: continue
            hit = next((r for r in regions if r[1][0] <= cx < r[1][2] and r[1][1] <= cy < r[1][3]), None)
            if hit: hquad(hit[0], 'A', x0, y0, x1, y1, 0.0, hit[2])
            else: hquad('lawn', 'A', x0, y0, x1, y1, 0.0, 300.0)
    # pool basin (water is added by the game)
    px0, py0, px1, py1 = POOL_R
    b = buf('poolTile')
    for pts, n in [([(px0, py0, -70), (px1, py0, -70), (px1, py0, 0), (px0, py0, 0)], (0, 1, 0)), ([(px0, py1, -70), (px1, py1, -70), (px1, py1, 0), (px0, py1, 0)], (0, -1, 0)),
                   ([(px0, py0, -70), (px0, py1, -70), (px0, py1, 0), (px0, py0, 0)], (1, 0, 0)), ([(px1, py0, -70), (px1, py1, -70), (px1, py1, 0), (px1, py0, 0)], (-1, 0, 0))]:
        b.quad(pts, n, [((p[0]+p[1])/60, -p[2]/60) for p in pts], [(0, 0)]*4)
    b.quad([(px0, py0, -70), (px1, py0, -70), (px1, py1, -70), (px0, py1, -70)], (0, 0, 1), [(px0/60, py0/60), (px1/60, py0/60), (px1/60, py1/60), (px0/60, py1/60)], [(0, 0)]*4)
    # coping stones around the pool
    for (a, b_, c, d) in [(px0-12, py0-12, px1+12, py0), (px0-12, py1, px1+12, py1+12), (px0-12, py0, px0, py1), (px1, py0, px1+12, py1)]:
        box('coping', a, b_, 0, c, d, 3.5, tile=80, faces='xXyYZ')

# ------------------------------------------------------------------ walls
ATLAS = []      # (key, length, height) strips to pack
STRIPS = {}     # key -> (u0, v0, pixels per unit) in atlas pixels
OPENINGS = []   # for the game/debug: dict(axis, at, a0, a1, z0, z1, kind)
def auto_openings(axis, at, a0, a1):
    out = []; start = None; step = 2.0; a = a0
    while a <= a1+1e-6:
        x, y = (at, a) if axis == 'x' else (a, at)
        near = track_dist(x, y) < WALL_OFF + 26
        if near and start is None: start = a
        if (not near or a + step > a1) and start is not None:
            end = a if not near else a1
            if end - start > 40: out.append((max(a0, start-2), min(a1, end+2), 0.0, DOOR_H, 'door'))
            start = None
        a += step
    return out

def strip_uv(key):
    u0, v0, s = STRIPS[key]; Wp, Hp = LM_B['px']
    return lambda a, z: ((u0 + a*s)/Wp, (v0 + (CEIL - z)*s)/Hp)     # a = distance along the strip, z = height

def build_walls(emit):
    """Two passes: emit=False collects atlas strips, emit=True writes geometry."""
    for ri, (axis, at, a0, a1, sA, sB, manual) in enumerate(RUNS):
        ops = sorted(manual + auto_openings(axis, at, a0, a1))
        e0, e1 = a0 - WALL_T/2, a1 + WALL_T/2            # close the corners
        for side, room, sgn in (('A', sA, -1), ('B', sB, 1)):
            if room is None: continue
            key = (ri, side); L = e1 - e0
            if not emit: ATLAS.append((key, L, CEIL)); continue
            f = strip_uv(key); off = at + sgn*WALL_T/2
            ext = room == 'ext'
            name = 'brick' if ext else 'wallPaint'; tile = 113.0 if ext else 226.0
            col = (1, 1, 1) if ext else ROOMS[room]['paint']
            def wq(b0, b1, z0, z1):
                if b1 - b0 < 0.01 or z1 - z0 < 0.01: return
                P = lambda a, z: ((off, a, z) if axis == 'x' else (a, off, z))
                pts = [P(b0, z0), P(b1, z0), P(b1, z1), P(b0, z1)]
                n = (sgn, 0, 0) if axis == 'x' else (0, sgn, 0)
                buf(name, 'B').quad(pts, n, [(b0/tile, -z0/tile), (b1/tile, -z0/tile), (b1/tile, -z1/tile), (b0/tile, -z1/tile)],
                                    [f(b0-e0, z0), f(b1-e0, z0), f(b1-e0, z1), f(b0-e0, z1)], col)
            cur = e0
            for (o0, o1, z0, z1, kind) in ops:
                wq(cur, o0, 0, CEIL); wq(o0, o1, 0, z0); wq(o0, o1, z1, CEIL); cur = o1
            wq(cur, e1, 0, CEIL)
            if not ext:      # baseboard + casing around each opening
                P = lambda a, z, d=0.0: ((off+sgn*d, a, z) if axis == 'x' else (a, off+sgn*d, z))
                n = (sgn, 0, 0) if axis == 'x' else (0, sgn, 0)
                def tq(b0, b1, z0, z1, d=1.6):
                    pts = [P(b0, z0, d), P(b1, z0, d), P(b1, z1, d), P(b0, z1, d)]
                    buf('trim', 'B').quad(pts, n, [(b0/80, z0/80), (b1/80, z0/80), (b1/80, z1/80), (b0/80, z1/80)], [f(b0-e0, z0), f(b1-e0, z0), f(b1-e0, z1), f(b0-e0, z1)])
                    if z1 < 40:   # top lip of the baseboard
                        pts = [P(b0, z1, 0), P(b1, z1, 0), P(b1, z1, d), P(b0, z1, d)]
                        buf('trim', 'B').quad(pts, (0, 0, 1), [(0, 0)]*4, [f(b0-e0, z1+2), f(b1-e0, z1+2), f(b1-e0, z1+2), f(b0-e0, z1+2)])
                cur = e0
                for (o0, o1, z0, z1, kind) in ops:
                    tq(cur, o0 - (11 if z0 == 0 else 0), 0, 10)
                    if z0 > 0: tq(o0, o1, 0, 10)
                    tq(o0-11, o0, z0 if z0 > 0 else 0, z1+11); tq(o1, o1+11, z0 if z0 > 0 else 0, z1+11); tq(o0-11, o1+11, z1, z1+11)
                    if z0 > 0: tq(o0-14, o1+14, z0-9, z0, 4.0)        # window stool
                    cur = o1 + (11 if z0 == 0 else 0)
                tq(cur, e1, 0, 10)
        if not emit: continue
        # reveals (jambs, heads, sills) through the wall thickness, lit like the nearest interior face
        lit = (ri, 'B') if (sB and sB != 'ext') else ((ri, 'A') if sA and sA != 'ext' else None)
        f = strip_uv(lit) if lit else (lambda a, z: (0, 0))
        col = ROOMS[sB]['paint'] if sB in ROOMS else (ROOMS[sA]['paint'] if sA in ROOMS else (1, 1, 1))
        lo, hi = at - WALL_T/2, at + WALL_T/2
        def rq(pts, n, a, z):
            u = f(a - e0, z); buf('trim', 'B').quad(pts, n, [(0, 0), (0.2, 0), (0.2, 0.2), (0, 0.2)], [u]*4)
        P = lambda a, t, z: ((t, a, z) if axis == 'x' else (a, t, z))
        N = lambda da: ((0, da, 0) if axis == 'x' else (da, 0, 0))
        for (o0, o1, z0, z1, kind) in ops:
            rq([P(o0, lo, z0), P(o0, hi, z0), P(o0, hi, z1), P(o0, lo, z1)], N(1), o0-3, (z0+z1)/2)
            rq([P(o1, lo, z0), P(o1, hi, z0), P(o1, hi, z1), P(o1, lo, z1)], N(-1), o1+3, (z0+z1)/2)
            if z1 < CEIL: rq([P(o0, lo, z1), P(o1, lo, z1), P(o1, hi, z1), P(o0, hi, z1)], (0, 0, -1), (o0+o1)/2, z1+4)
            if z0 > 0: rq([P(o0, lo, z0), P(o1, lo, z0), P(o1, hi, z0), P(o0, hi, z0)], (0, 0, 1), (o0+o1)/2, z0-4)
            OPENINGS.append(dict(axis=axis, at=at, a0=o0, a1=o1, z0=z0, z1=z1, kind=kind, ext=(sA in (None, 'ext') or sB in (None, 'ext'))))
            if kind == 'window':       # frame bars + glass
                fr = 5.0
                def bar(b0, b1, zz0, zz1):
                    if axis == 'x': box('frame', at-3, b0, zz0, at+3, b1, zz1, tile=60)
                    else: box('frame', b0, at-3, zz0, b1, at+3, zz1, tile=60)
                bar(o0, o1, z0, z0+fr); bar(o0, o1, z1-fr, z1); bar(o0, o0+fr, z0, z1); bar(o1-fr, o1, z0, z1)
                nm = max(1, round((o1-o0)/130))
                for k in range(1, nm): c = o0 + (o1-o0)*k/nm; bar(c-2.5, c+2.5, z0, z1)
                pts = [P(o0, at, z0), P(o1, at, z0), P(o1, at, z1), P(o0, at, z1)]
                buf('glass').quad(pts, N(0) if False else ((1, 0, 0) if axis == 'x' else (0, 1, 0)), [(0, 0), (1, 0), (1, 1), (0, 1)], [(0, 0)]*4)

def pack_atlas():
    """first-fit-decreasing: every strip is CEIL tall, so rows are a 1-D bin packing problem"""
    Wp, Hp = LM_B['px']; s = LM_B['scale']; pad = LM_B['pad']; rowh = CEIL*s + pad
    rows = []       # used width per row
    for key, L, H in sorted(ATLAS, key=lambda t: -t[1]):
        w = L*s + pad
        r = next((i for i, used in enumerate(rows) if used + w <= Wp - pad), None)
        if r is None: rows.append(pad); r = len(rows)-1
        STRIPS[key] = (rows[r], pad + r*rowh, s); rows[r] += w
    assert pad + len(rows)*rowh <= Hp, 'wall lightmap atlas overflow: %d rows' % len(rows)
    print('wall atlas:', len(rows), 'rows,', len(ATLAS), 'strips, uses', round(pad + len(rows)*rowh), 'of', Hp, 'px')

# ------------------------------------------------------------------ ceilings, roof, lamps
def build_ceilings():
    for name, r in ROOMS.items():
        x0, y0, x1, y1 = r['rect']
        hquad('ceiling', 'C', x0, y0, x1, y1, CEIL, 226.0, up=False, uvf=uvC)
        e = 36.0
        box('roof', x0-e, y0-e, CEIL+0.6, x1+e, y1+e, CEIL+22, tile=200, faces='zZ')
        box('fascia', x0-e, y0-e, CEIL+0.6, x1+e, y1+e, CEIL+22, tile=200, faces='xXyY')
    for room, (w, d, rad, spots) in LAMPS.items():
        for (x, y) in spots:
            hquad('lamp_'+room, None, x-w/2, y-d/2, x+w/2, y+d/2, CEIL-1.2, 50.0, up=False)
            box('frame', x-w/2-3, y-d/2-3, CEIL-2.4, x+w/2+3, y+d/2+3, CEIL, tile=50, faces='xXyY')

# ------------------------------------------------------------------ fitted kitchen
COUNTER_H = 102.0
def build_kitchen():
    def base(x0, y0, x1, y1, faces):          # cabinet carcass with a toe-kick, worktop on top
        box('cabinet', x0, y0, 10, x1, y1, COUNTER_H-4, tile=140, faces=faces)
        box('kick', x0+4, y0+4, 0, x1-4, y1-4, 10, tile=140, faces=faces)
        box('counterTop', x0-2, y0-2, COUNTER_H-4, x1+2, y1+2, COUNTER_H, tile=180, faces='xXyYzZ')
    base(1507, 87, 1575, 290, 'XY')            # west run
    base(1575, 87, 1735, 155, 'XY')            # north run, left of the stove
    base(1825, 87, 2073, 155, 'xY')            # north run, right of the stove
    box('counterTop', 1505, 85, COUNTER_H, 1737, 89, COUNTER_H+12, tile=180, faces='YZxX')      # upstands
    box('counterTop', 1823, 85, COUNTER_H, 2075, 89, COUNTER_H+12, tile=180, faces='YZxX')
    box('cabinet', 1507, 87, 168, 1632, 125, 258, tile=140, faces='XYz')                        # wall cabinets either side of the window
    box('cabinet', 1948, 87, 168, 2073, 125, 258, tile=140, faces='xYz')
    box('fridge', 1507, 292, 2, 1592, 376, 204, tile=200, faces='xXyYZ')
    box('fridgeTrim', 1592, 296, 60, 1595, 300, 190, tile=50, faces='XyY')                      # door handle
    box('fridgeTrim', 1592, 292, 128, 1592.6, 376, 129.5, tile=50, faces='X')                   # door split

# ------------------------------------------------------------------ Blender scene
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'
    sc.cycles.samples = args.samples; sc.cycles.max_bounces = 5; sc.cycles.diffuse_bounces = 4
    sc.cycles.glossy_bounces = 1; sc.cycles.transmission_bounces = 2; sc.cycles.caustics_reflective = False; sc.cycles.caustics_refractive = False
    sc.cycles.sample_clamp_indirect = 6.0
    try: sc.cycles.use_denoising = True; sc.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception as e: print("no denoiser", e)
    sc.render.threads_mode = 'AUTO'
    try: sc.view_settings.view_transform = 'Standard'
    except Exception: pass
    return sc

BASE = dict(floorConcrete=(0.36, 0.35, 0.33), floorCarpet=(0.42, 0.44, 0.48), floorTile=(0.55, 0.45, 0.38), floorWood=(0.40, 0.29, 0.19),
            floorParquet=(0.36, 0.22, 0.12), lawn=(0.10, 0.19, 0.05), patio=(0.32, 0.33, 0.34), wallPaint=(0.8, 0.8, 0.8), ceiling=(0.86, 0.86, 0.84),
            brick=(0.33, 0.16, 0.12), trim=(0.82, 0.82, 0.80), frame=(0.80, 0.80, 0.80), roof=(0.16, 0.16, 0.18), poolTile=(0.25, 0.55, 0.65), glass=(1, 1, 1),
            cabinet=(0.50, 0.56, 0.50), kick=(0.05, 0.05, 0.05), counterTop=(0.75, 0.74, 0.72), fridge=(0.55, 0.56, 0.58), fridgeTrim=(0.3, 0.3, 0.3), coping=(0.6, 0.6, 0.58), fascia=(0.82, 0.82, 0.80))
LM_IMG = {}
def lm_image(k):
    if k not in LM_IMG:
        w, h = {'A': LM_A, 'B': LM_B, 'C': LM_C}[k]['px']
        im = bpy.data.images.new('lm'+k, w, h, alpha=False, float_buffer=True); im.colorspace_settings.name = 'Non-Color'
        LM_IMG[k] = im
    return LM_IMG[k]

def make_material(name, lm):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    if name.startswith('lamp_'):
        rad = LAMPS[name[5:]][2]; mx = max(rad)
        bsdf.inputs['Base Color'].default_value = (0, 0, 0, 1)
        bsdf.inputs['Emission Color'].default_value = (rad[0]/mx, rad[1]/mx, rad[2]/mx, 1); bsdf.inputs['Emission Strength'].default_value = mx
        m['radiance'] = list(rad)
    else:
        c = BASE.get(name, (0.6, 0.6, 0.6)); bsdf.inputs['Base Color'].default_value = (*c, 1); bsdf.inputs['Roughness'].default_value = 0.7
        if name == 'wallPaint':
            ca = nt.nodes.new('ShaderNodeVertexColor'); ca.layer_name = 'Col'; nt.links.new(ca.outputs['Color'], bsdf.inputs['Base Color'])
        if name == 'glass':
            bsdf.inputs['Alpha'].default_value = 0.15; bsdf.inputs['Roughness'].default_value = 0.05
    if lm:
        tn = nt.nodes.new('ShaderNodeTexImage'); tn.image = lm_image(lm); tn.name = 'LM'; nt.nodes.active = tn; tn.select = True
    return m

SHELL = []
def make_objects():
    for name, b in BUFS.items():
        if not b.f: continue
        me = bpy.data.meshes.new(name); me.from_pydata(b.v, [], b.f)
        uv = me.uv_layers.new(name='UVMap'); uv.data.foreach_set('uv', [c for t in b.uv0 for c in t])
        if b.lm:
            u1 = me.uv_layers.new(name='UVLM'); u1.data.foreach_set('uv', [c for t in b.uv1 for c in t])
        if name == 'wallPaint':
            ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'CORNER'); ca.data.foreach_set('color', [c for t in b.col for c in (*t, 1.0)])
        me.materials.append(make_material(name, b.lm)); me.update()
        ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); ob['lm'] = b.lm or ''
        SHELL.append(ob)

# ------------------------------------------------------------------ sky + sun
def setup_light(sc):
    im = bpy.data.images.load(os.path.abspath(args.hdri)); w, h = im.size
    a = np.empty(w*h*4, dtype=np.float32); im.pixels.foreach_get(a); a = a.reshape(h, w, 4)
    T = 50.0; over = np.clip(a[:, :, :3] - T, 0, None)
    lat = (np.arange(h) + 0.5)/h*math.pi - math.pi/2; dO = (2*math.pi/w)*(math.pi/h)*np.cos(lat)
    E = (over*dO[:, None, None]).sum((0, 1))                       # sun irradiance on a surface facing it (rgb)
    wgt = over.sum(2)*dO[:, None]; tot = wgt.sum()
    v_idx, u_idx = np.indices((h, w)); u = ((u_idx+0.5)/w*wgt).sum()/tot; v = ((v_idx+0.5)/h*wgt).sum()/tot
    el = (v-0.5)*math.pi; az = (u-0.5)*2*math.pi
    sun3 = (math.cos(az)*math.cos(el), math.sin(el), math.sin(az)*math.cos(el))     # three.js direction TO the sun (x, up, z)
    a[:, :, :3] = np.minimum(a[:, :, :3], T); sky = bpy.data.images.new('skyNoSun', w, h, alpha=False, float_buffer=True)
    sky.colorspace_settings.name = im.colorspace_settings.name
    sky.pixels.foreach_set(np.ascontiguousarray(a.ravel())); sky.update()
    sky.filepath_raw = os.path.join(os.path.abspath(args.out), 'sky_nosun.hdr'); sky.file_format = 'HDR'; sky.save()
    skyE = (a[:, :, :3]*dO[:, None, None]*np.clip(np.sin(lat), 0, None)[:, None, None]).sum((0, 1))   # sky irradiance on the ground
    world = bpy.data.worlds.new('w'); sc.world = world; world.use_nodes = True; nt = world.node_tree
    env = nt.nodes.new('ShaderNodeTexEnvironment'); env.image = sky
    mp = nt.nodes.new('ShaderNodeMapping'); tc = nt.nodes.new('ShaderNodeTexCoord'); mp.inputs['Rotation'].default_value = (0, 0, math.pi)
    nt.links.new(tc.outputs['Generated'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], env.inputs['Vector'])
    nt.links.new(env.outputs['Color'], nt.nodes['Background'].inputs['Color'])
    sl = bpy.data.lights.new('sun', 'SUN'); mx = float(E.max()); sl.color = tuple(float(c)/mx for c in E); sl.energy = mx; sl.angle = math.radians(1.2)
    so = bpy.data.objects.new('sun', sl); sc.collection.objects.link(so)
    d = Vector((sun3[0], -sun3[2], sun3[1]))                      # Blender direction to the sun
    so.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()      # a sun lamp shines along its -Z
    print('sun dir three', [round(c, 4) for c in sun3], 'irradiance', [round(float(c), 3) for c in E], 'sky irradiance', [round(float(c), 3) for c in skyE])
    return dict(dir=[round(c, 5) for c in sun3], E=[round(float(c), 4) for c in E], skyE=[round(float(c), 4) for c in skyE]), so, world

# ------------------------------------------------------------------ furniture
def place_props(layout):
    cache = {}; placed = []
    for p in layout:
        mid = p['m']; g = glob.glob(os.path.join(args.models, mid, '*.gltf'))
        if not g: print('MISSING MODEL', mid); continue
        if mid not in cache:
            before = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=os.path.abspath(g[0]))
            objs = [o for o in bpy.data.objects if o not in before]
            root = bpy.data.objects.new('ph_'+mid, None); bpy.context.scene.collection.objects.link(root)
            for o in objs:
                if o.parent is None: o.parent = root
            root.hide_render = True; cache[mid] = (root, objs)
            for o in objs: o.hide_render = True
        root, objs = cache[mid]
        inst = bpy.data.objects.new('p_'+mid, None); bpy.context.scene.collection.objects.link(inst)
        s = S_REAL*p.get('s', 1.0); inst.scale = (s, s, s); inst.location = (p['x'], -p['y'], p.get('z', 0.0)); inst.rotation_euler = (0, 0, p.get('r', 0.0))
        mp = {}
        for o in [root]+objs:
            if o is root: continue
            c = o.copy(); bpy.context.scene.collection.objects.link(c); c.hide_render = False; mp[o] = c
        for o, c in mp.items(): c.parent = mp.get(o.parent, inst) if o.parent is not root else inst
        placed.append(inst)
        d = track_dist(p['x'], p['y'])
        if d < WALL_OFF + p.get('rad', 30): print('WARNING: %s at (%d,%d) is %d from the centreline (needs > %d)' % (mid, p['x'], p['y'], d, WALL_OFF+p.get('rad', 30)))
    return placed

# ------------------------------------------------------------------ bake
def bake_group(k, passes):
    objs = [o for o in SHELL if o.get('lm') == k]
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True); o.data.uv_layers.active = o.data.uv_layers['UVLM']
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.bake(type='DIFFUSE', pass_filter=passes, margin=4, use_clear=True)
    im = LM_IMG[k]; w, h = im.size; a = np.empty(w*h*4, dtype=np.float32); im.pixels.foreach_get(a)
    for o in objs: o.data.uv_layers.active = o.data.uv_layers['UVMap']
    return a.reshape(h, w, 4)[:, :, :3].copy()

def gauss(a, sigma):
    r = max(1, int(sigma*3)); k = np.exp(-0.5*(np.arange(-r, r+1)/sigma)**2); k /= k.sum()
    for ax in (0, 1):
        p = np.pad(a, [(r, r) if i == ax else (0, 0) for i in range(a.ndim)], mode='edge')
        a = sum(k[i]*np.take(p, range(i, i+a.shape[ax]), axis=ax) for i in range(2*r+1))
    return a
def clean(a, sigma=1.7):
    """path-tracing noise -> smooth light: 3x3 median (fireflies), then a blur that ignores texels nothing was baked into"""
    p = np.pad(a, ((1, 1), (1, 1), (0, 0)), mode='edge'); H, W = a.shape[:2]
    med = np.median(np.stack([p[i:i+H, j:j+W] for i in range(3) for j in range(3)]), axis=0)
    valid = (a.max(2) > 0).astype(np.float32)[:, :, None]
    out = gauss(med*valid, sigma)/np.maximum(gauss(valid, sigma), 1e-3)
    return np.where(gauss(valid, sigma) > 0.02, out, 0.0)

def save_lm(k, a, mask):
    from PIL import Image
    e = np.clip(a/LM_MAX, 0, 1)**(1.0/LM_GAMMA)
    img = Image.fromarray((e[::-1]*255 + 0.5).astype(np.uint8))        # row 0 of a Blender image is the bottom
    img.save(os.path.join(args.out, 'lm%s.png' % k)); img.save(os.path.join(args.out, 'lm%s.webp' % k), quality=92, method=6)
    np.save(os.path.join(args.out, 'lm%s.npy' % k), a.astype(np.float16))
    mi = Image.fromarray((np.clip(mask[::-1], 0, 1)*255 + 0.5).astype(np.uint8), 'L')
    mi.save(os.path.join(args.out, 'sun%s.png' % k)); mi.save(os.path.join(args.out, 'sun%s.webp' % k), quality=88, method=6)
    print('lightmap', k, a.shape, 'mean %.3f max %.3f' % (a.mean(), a.max()), 'sunlit %.1f%%' % (100*mask.mean()))

def main():
    sc = reset()
    build_ground(); build_walls(False); pack_atlas(); build_walls(True); build_ceilings(); build_kitchen()
    make_objects()
    sun_info, sun_obj, world = setup_light(sc)
    layout = json.load(open(args.layout)) if os.path.exists(args.layout) else []
    place_props(layout)
    bpy.ops.object.select_all(action='DESELECT')
    for o in SHELL: o.select_set(True)
    bpy.context.view_layer.objects.active = SHELL[0]
    kw = dict(filepath=os.path.join(args.out, 'house.glb'), export_format='GLB', use_selection=True, export_apply=True, export_yup=True, export_cameras=False, export_lights=False)
    try: bpy.ops.export_scene.gltf(**kw, export_vertex_color='MATERIAL')
    except TypeError: bpy.ops.export_scene.gltf(**kw)
    zones = [room_at(p[0], p[1]) or 'yard' for p in PTS.tolist()]
    info = dict(sun=sun_info, ceil=CEIL, sReal=S_REAL, rooms={n: dict(rect=r['rect'], paint=r['paint']) for n, r in ROOMS.items()},
                lmA=dict(x0=LM_A['x0'], y0=LM_A['y0'], w=LM_A['w'], h=LM_A['h']), lmMax=LM_MAX, lmGamma=LM_GAMMA, zones=zones,
                lamps={r: dict(w=v[0], d=v[1], rad=v[2], at=v[3]) for r, v in LAMPS.items()}, openings=OPENINGS, pool=POOL_R, props=layout)
    json.dump(info, open(os.path.join(args.out, 'house.json'), 'w'))
    print('shell exported:', {o.name: len(o.data.polygons) for o in SHELL})
    if args.preview:
        cam = bpy.data.cameras.new('c'); co = bpy.data.objects.new('c', cam); sc.collection.objects.link(co); sc.camera = co
        cam.lens = 18; cam.clip_end = 20000; sc.render.resolution_x = 960; sc.render.resolution_y = 540; sc.cycles.samples = 48; sc.cycles.use_denoising = True
        for i, (pos, look) in enumerate([((1000, 1950, 80), (1500, 1935, 40)), ((1150, 950, 90), (700, 1180, 30)), ((1900, 420, 90), (1500, 560, 30)), ((2500, 1800, 90), (2100, 1880, 60)), ((420, 1300, 90), (400, 1800, 40))]):
            co.location = (pos[0], -pos[1], pos[2]); co.rotation_euler = (Vector((look[0], -look[1], look[2])) - co.location).to_track_quat('-Z', 'Y').to_euler()
            sc.render.filepath = os.path.join(os.path.abspath(args.out), 'preview%d.png' % i); bpy.ops.render.render(write_still=True)
    if not args.bake: return
    # pass 1: everything.  pass 2: the sun's direct light alone.  pass 3: the same again with nothing casting shadows.
    #   lightmap rgb = 1 - 2   (sky + lamps + every bounce, the sun's included: all the light the game does not compute live)
    #   sun mask     = 2 / 3   (0..1: can this spot see the sun?  the game multiplies its real-time sun by it)
    full = {k: bake_group(k, {'DIRECT', 'INDIRECT'}) for k in ('A', 'B', 'C')}
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0
    for m in bpy.data.materials:
        if m.name.startswith('lamp_'): m.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 0.0
    sc.cycles.samples = max(16, args.samples//4)
    shadowed = {k: bake_group(k, {'DIRECT'}) for k in ('A', 'B', 'C')}
    for o in bpy.data.objects:
        try: o.visible_shadow = False
        except Exception: pass
    sc.cycles.samples = 8
    lum = lambda a: a.max(2)
    for k in ('A', 'B', 'C'):
        open_ = lum(bake_group(k, {'DIRECT'}))
        mask = np.where(open_ > 0.03, lum(shadowed[k])/np.maximum(open_, 1e-4), 0.0)
        save_lm(k, clean(np.clip(full[k] - shadowed[k], 0, None)), gauss(np.clip(mask, 0, 1), 0.7))

main()
