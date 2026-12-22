#!/usr/bin/env python3
"""
LaxFoo Racing: lacrosse player, crosse and lacrosse props.

Everything is modelled procedurally with Blender's Python API (the `bpy` pip module, headless)
and exported as plain GLB (no Draco, no meshopt, no image textures).

    python3 tools/blender_lax.py                      build every asset
    python3 tools/blender_lax.py --only player,stick  build a subset
    python3 tools/blender_lax.py --out <dir>          output directory (default: OUT_DEFAULT below)
    python3 tools/blender_lax.py --preview            also render Cycles previews into <out>/preview
    python3 tools/blender_lax.py --preview --samples 32 --hdri sky.hdr     preview quality / lighting

Coordinate contract of every GLB (glTF space): Y up, meters, real-world size, "front" = +X.
While modelling we work in Blender space, where that is: front = +X, up = +Z, and the
player's own LEFT = +Y.  The exporter's Y-up conversion maps Blender (x, y, z) to glTF (x, z, -y),
so the player's left ends up on glTF -Z.

Material names are a contract with the game (it re-materials by name); see MATDEF.
"""
import bpy, bmesh, math, os, sys, json, struct, argparse, time
from mathutils.bvhtree import BVHTree
from math import sin, cos, pi, radians, degrees, sqrt, atan2
from mathutils import Vector, Matrix

V = Vector
X, Y, Z = V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1))
OUT_DEFAULT = "/tmp/claude-0/s/772304682528/scratchpad/out/lax"            # GLBs; previews go in <out>/preview
HDRI = "/tmp/claude-0/s/772304682528/scratchpad/ph/hdri/suburban_garden_1k.hdr"

# =============================================================================================
# small math helpers
# =============================================================================================
def lerp(a, b, t):
    return a + (b - a) * t

def smooth(e0, e1, x):
    """Smoothstep from 0 (x <= e0) to 1 (x >= e1)."""
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)

def sgnpow(v, e):
    return math.copysign(abs(v) ** e, v)

def table(rows, x):
    """Piecewise-linear lookup in rows of (x, a, b, ...) sorted by x. Returns the tuple (a, b, ...)."""
    if x <= rows[0][0]: return tuple(rows[0][1:])
    if x >= rows[-1][0]: return tuple(rows[-1][1:])
    for r0, r1 in zip(rows, rows[1:]):
        if r0[0] <= x <= r1[0]:
            t = (x - r0[0]) / (r1[0] - r0[0])
            return tuple(lerp(a, b, t) for a, b in zip(r0[1:], r1[1:]))

def spline(pts, k=6, closed=False):
    """Catmull-Rom spline through pts, k samples per span. Returns a list of Vectors."""
    P = [V(p) for p in pts]; n = len(P); out = []
    spans = n if closed else n - 1
    for i in range(spans):
        p0 = P[(i - 1) % n] if (closed or i > 0) else P[0] * 2 - P[1]
        p1, p2 = P[i], P[(i + 1) % n]
        p3 = P[(i + 2) % n] if (closed or i + 2 < n) else P[-1] * 2 - P[-2]
        for s in range(k):
            t = s / k; t2 = t * t; t3 = t2 * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    if not closed: out.append(P[-1].copy())
    return out

# =============================================================================================
# geometry kit: every primitive returns a Geo (a bmesh whose faces carry material names)
# =============================================================================================
class Geo:
    """A chunk of geometry. Faces index into self.mats (material names); UVs live in self.uv."""
    def __init__(self):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.verify()
        self.mats = []

    def mi(self, name):
        if name not in self.mats: self.mats.append(name)
        return self.mats.index(name)

    def copy(self):
        g = Geo.__new__(Geo)
        g.bm = self.bm.copy(); g.uv = g.bm.loops.layers.uv.verify(); g.mats = list(self.mats)
        return g

    def xf(self, M):
        """Transform in place by a 4x4 matrix (reflections keep the faces pointing outward)."""
        bmesh.ops.transform(self.bm, matrix=M, verts=self.bm.verts)
        if M.to_3x3().determinant() < 0:
            bmesh.ops.reverse_faces(self.bm, faces=self.bm.faces[:])
        return self

    def moved(self, v):
        return self.copy().xf(Matrix.Translation(V(v)))

    def mirrored(self):
        """Copy mirrored left <-> right (across the XZ plane)."""
        return self.copy().xf(Matrix.Diagonal((1, -1, 1, 1)))

    def set_mat(self, name):
        self.mats = [name]
        for f in self.bm.faces: f.material_index = 0
        return self

    def tris(self):
        return sum(len(f.verts) - 2 for f in self.bm.faces)

    def bounds(self):
        co = [v.co for v in self.bm.verts]
        return (V((min(c.x for c in co), min(c.y for c in co), min(c.z for c in co))),
                V((max(c.x for c in co), max(c.y for c in co), max(c.z for c in co))))


def mark_sharp(bm, angle):
    """Mark edges whose faces meet at more than `angle` degrees as sharp (everything is smooth shaded)."""
    if angle is None: return
    thr = radians(angle)
    bm.normal_update()
    for e in bm.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > thr:
            e.smooth = False

def orient_faces(bm, mode):
    """Make face normals point outward. mode: 'auto' (away from the centroid), a Vector hint, or None."""
    if mode is None or not bm.faces: return
    bm.normal_update()
    if isinstance(mode, str):
        c = sum((v.co for v in bm.verts), V()) / len(bm.verts)
        s = sum((f.calc_center_median() - c).dot(f.normal) * f.calc_area() for f in bm.faces)
    else:
        s = sum(f.normal.dot(V(mode)) * f.calc_area() for f in bm.faces)
    if s < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])

def skin(rings, mat, closed=True, cap0=None, cap1=None, orient='auto', sharp=60.0, uv=None,
         mat_fn=None, cap_mat=None):
    """Loft a surface through `rings` (equal-length lists of points).
    closed: rings are loops.  cap0/cap1: None, 'flat' (n-gon), 'fan' (apex at the ring centre) or an apex point.
    uv(i, j) -> (u, v) for ring i, point j (j == n on the seam of a closed ring).
    mat_fn(i, j) -> material name for the quad after ring i / point j."""
    g = Geo(); bm = g.bm
    n = len(rings[0]); m = n if closed else n - 1
    vr = [[bm.verts.new(V(p)) for p in r] for r in rings]
    for i in range(len(rings) - 1):
        for j in range(m):
            j1 = (j + 1) % n
            f = bm.faces.new((vr[i][j], vr[i][j1], vr[i + 1][j1], vr[i + 1][j]))
            f.material_index = g.mi(mat_fn(i, j) if mat_fn else mat)
            if uv:
                for l, k in zip(f.loops, ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j))):
                    l[g.uv].uv = uv(*k)
    def cap(kind, r, rev):
        if kind is None: return
        mi = g.mi(cap_mat or mat)
        if isinstance(kind, str) and kind == 'flat':
            bm.faces.new(r[::-1] if rev else r).material_index = mi
            return
        apex = sum((v.co for v in r), V()) / n if isinstance(kind, str) else V(kind)
        av = bm.verts.new(apex)
        for j in range(m):
            a, b = r[j], r[(j + 1) % n]
            bm.faces.new((av, b, a) if rev else (av, a, b)).material_index = mi
    cap(cap0, vr[0], True)
    cap(cap1, vr[-1], False)
    orient_faces(bm, orient)
    mark_sharp(bm, sharp)
    return g

def ring(c, rx, ry, n=16, p=2.0, ax=X, ay=Y, phase=0.0):
    """Superellipse ring (power p; 2 = ellipse, higher = boxier) of n points around centre c."""
    c = V(c); e = 2.0 / p; out = []
    for j in range(n):
        a = 2 * pi * (j + phase) / n
        out.append(c + ax * (rx * sgnpow(cos(a), e)) + ay * (ry * sgnpow(sin(a), e)))
    return out

def limb(st, n, mat, cap0=None, cap1=None, sharp=60.0, mat_fn=None, cap_mat=None):
    """Vertical loft. st rows: (z, cx, cy, rx, ry[, power])."""
    rings = [ring((r[1], r[2], r[0]), r[3], r[4], n, r[5] if len(r) > 5 else 2.0) for r in st]
    return skin(rings, mat, cap0=cap0, cap1=cap1, sharp=sharp, mat_fn=mat_fn, cap_mat=cap_mat)

def ball(c, r, mat, n=12, m=7, scale=(1, 1, 1), axis='Z', sharp=None):
    """UV sphere / ellipsoid: radius r times scale, poles along `axis`."""
    c = V(c); rings = []
    for i in range(1, m):
        lat = -pi / 2 + pi * i / m
        rings.append([V((r * cos(lat) * cos(2 * pi * j / n), r * cos(lat) * sin(2 * pi * j / n), r * sin(lat)))
                      for j in range(n)])
    g = skin(rings, mat, cap0=V((0, 0, -r)), cap1=V((0, 0, r)), sharp=sharp)
    M = Matrix.Diagonal((scale[0], scale[1], scale[2], 1))
    if axis == 'X': M = M @ Matrix.Rotation(pi / 2, 4, 'Y')
    if axis == 'Y': M = M @ Matrix.Rotation(-pi / 2, 4, 'X')
    return g.xf(Matrix.Translation(c) @ M)

def tube(path, r, mat, n=6, closed=False, caps=True, up=None, section=None, sharp=60.0, phase=0.0,
         uv=None, orient='auto'):
    """Sweep a cross-section along `path`.
    r: radius, (rN, rB) pair, or a function i -> radius / pair (per path point).
    up: optional fixed 'up' hint so the section does not twist (N stays in the plane of up and the tangent).
    section: optional list of (u, v) 2D points (in units of r) replacing the circle."""
    P = [V(p) for p in path]; k = len(P); rings = []
    N = None
    for i in range(k):
        if closed: T = (P[(i + 1) % k] - P[i - 1]).normalized()
        else: T = (P[min(i + 1, k - 1)] - P[max(i - 1, 0)]).normalized()
        if up is not None:
            u = V(up(i)) if callable(up) else V(up)
            N = (u - T * u.dot(T)).normalized()
        elif N is None:
            h = X if abs(T.x) < 0.8 else Y
            N = (h - T * h.dot(T)).normalized()
        else:
            N = (N - T * N.dot(T)).normalized()          # parallel transport
        B = T.cross(N)
        rr = r(i) if callable(r) else r
        rn, rb = rr if isinstance(rr, (tuple, list)) else (rr, rr)
        if section:
            rings.append([P[i] + N * (rn * u_) + B * (rb * v_) for u_, v_ in section])
        else:
            rings.append([P[i] + N * (rn * cos(2 * pi * (j + phase) / n)) + B * (rb * sin(2 * pi * (j + phase) / n))
                          for j in range(n)])
    if closed:
        rings.append(rings[0])
        g = Geo(); bm = g.bm; nn = len(rings[0])
        vr = [[bm.verts.new(p) for p in rg] for rg in rings[:-1]]
        for i in range(k):
            for j in range(nn):
                a, b = vr[i][j], vr[i][(j + 1) % nn]; c, d = vr[(i + 1) % k][(j + 1) % nn], vr[(i + 1) % k][j]
                bm.faces.new((a, b, c, d)).material_index = g.mi(mat)
        orient_faces(bm, orient); mark_sharp(bm, sharp)
        return g
    return skin(rings, mat, cap0='fan' if caps else None, cap1='fan' if caps else None, sharp=sharp, uv=uv,
                orient=orient)

RECT = [(1, 1), (-1, 1), (-1, -1), (1, -1)]          # square section for tube(): 4 crisp sides

def box(size, loc, mat, bev=0.0, segs=2, rot=None, sharp=35.0):
    """Box (optionally bevelled) centred at loc."""
    g = Geo(); bm = g.bm
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=V(size), verts=bm.verts)
    if bev > 0:
        bev = min(bev, min(size) * 0.49)
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bev, offset_type='OFFSET', segments=segs, profile=0.5,
                        affect='EDGES', clamp_overlap=True)
    g.mi(mat)
    M = Matrix.Translation(V(loc))
    if rot is not None: M = M @ (rot if isinstance(rot, Matrix) else rot.to_matrix().to_4x4())
    g.xf(M)
    orient_faces(bm, 'auto'); mark_sharp(bm, sharp)
    return g

def grid(fn, nu, nv, mat, uv=None, orient=None, sharp=None):
    """Open surface fn(u, v) -> point for u, v in 0..1, with (nu x nv) quads. uv(u, v) -> texture coords."""
    rings = [[V(fn(j / nu, i / nv)) for j in range(nu + 1)] for i in range(nv + 1)]
    uvf = (lambda i, j: uv(j / nu, i / nv)) if uv else (lambda i, j: (j / nu, i / nv))
    return skin(rings, mat, closed=False, orient=orient, sharp=sharp, uv=uvf)

def lathe(profile, n, mat, sharp=40.0, cap0=None, cap1=None, phase=0.0):
    """Revolve a (radius, z) profile around the Z axis. Profile points with radius 0 become apexes."""
    prof = list(profile)
    if prof[0][0] <= 1e-9: cap0 = V((0, 0, prof[0][1])); prof = prof[1:]
    if prof[-1][0] <= 1e-9: cap1 = V((0, 0, prof[-1][1])); prof = prof[:-1]
    rings = [[V((r * cos(2 * pi * (j + phase) / n), r * sin(2 * pi * (j + phase) / n), z)) for j in range(n)]
             for r, z in prof]
    return skin(rings, mat, cap0=cap0, cap1=cap1, sharp=sharp)

def cut_plane(g, co, no, fill=True, fill_mat=None):
    """Slice Geo g with a plane, drop the side the normal points to, and cap the cut."""
    bm = g.bm
    res = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=V(co),
                                 plane_no=V(no).normalized(), clear_outer=True, clear_inner=False)
    if fill:
        edges = [e for e in res['geom_cut'] if isinstance(e, bmesh.types.BMEdge)]
        r = bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=True, edges=edges, normal=V(no))
        mi = g.mi(fill_mat or g.mats[0])
        for f in r['geom']:
            if isinstance(f, bmesh.types.BMFace):
                f.material_index = mi
                if f.normal.dot(V(no)) < 0: f.normal_flip()
        for e in edges: e.smooth = False
    return g

# =============================================================================================
# scene, materials, nodes
# =============================================================================================
# name: (base colour (linear RGB), metallic, roughness, preview-only Principled extras, double sided)
MATDEF = {
    # player
    "jersey":     ((0.020, 0.045, 0.170), 0.0, 0.80, {"Sheen Weight": 0.5}),
    "jerseyTrim": ((0.85, 0.85, 0.85), 0.0, 0.78, {"Sheen Weight": 0.4}),
    "shorts":     ((0.016, 0.034, 0.120), 0.0, 0.82, {"Sheen Weight": 0.5}),
    "skin":       ((0.62, 0.38, 0.26), 0.0, 0.55, {}),
    "helmet":     ((0.88, 0.88, 0.88), 0.0, 0.16, {"Coat Weight": 1.0, "Coat Roughness": 0.05}),
    "helmetTrim": ((0.018, 0.035, 0.13), 0.0, 0.32, {"Coat Weight": 0.4}),
    "facemask":   ((0.82, 0.83, 0.86), 1.0, 0.22, {}),
    "strap":      ((0.80, 0.80, 0.80), 0.0, 0.75, {}),
    "gloves":     ((0.86, 0.86, 0.86), 0.0, 0.55, {}),
    "glovesTrim": ((0.020, 0.040, 0.14), 0.0, 0.60, {}),
    "pads":       ((0.060, 0.063, 0.072), 0.0, 0.62, {}),
    "socks":      ((0.86, 0.86, 0.86), 0.0, 0.88, {"Sheen Weight": 0.4}),
    "cleats":     ((0.020, 0.020, 0.024), 0.0, 0.40, {}),
    "sole":       ((0.82, 0.82, 0.82), 0.0, 0.55, {}),
    "number":     ((0.90, 0.90, 0.90), 0.0, 0.80, {}),
    "liner":      ((0.022, 0.022, 0.025), 0.0, 0.95, {}),
    "palm":       ((0.035, 0.035, 0.040), 0.0, 0.75, {}),
    "eyes":       ((0.9, 0.9, 0.9), 0.0, 0.12, {}),
    "faceShadow": ((0.012, 0.010, 0.009), 0.0, 0.95, {}),
    # stick
    "shaft":      ((0.62, 0.64, 0.68), 1.0, 0.32, {}),
    "head":       ((0.88, 0.88, 0.88), 0.0, 0.35, {}),
    "pocket":     ((0.86, 0.86, 0.84), 0.0, 0.85, {}, True),
    "strings":    ((0.90, 0.78, 0.10), 0.0, 0.80, {}),
    "tape":       ((0.88, 0.88, 0.86), 0.0, 0.90, {}),
    "buttCap":    ((0.030, 0.030, 0.034), 0.0, 0.65, {}),
    "ball":       ((0.92, 0.92, 0.90), 0.0, 0.55, {}),
    # props
    "goalPipe":   ((0.90, 0.22, 0.02), 0.2, 0.42, {}),
    "net":        ((0.86, 0.86, 0.86), 0.0, 0.85, {}, True),
    "bucket":     ((0.86, 0.86, 0.85), 0.0, 0.38, {}, True),
    "metal":      ((0.60, 0.62, 0.65), 1.0, 0.35, {}),
    "ballWhite":  ((0.92, 0.92, 0.90), 0.0, 0.55, {}),
    "ballYellow": ((0.85, 0.75, 0.05), 0.0, 0.55, {}),
    "ballOrange": ((0.90, 0.28, 0.03), 0.0, 0.55, {}),
    "bottle":     ((0.05, 0.42, 0.14), 0.0, 0.35, {}),
    "bottleCap":  ((0.90, 0.30, 0.03), 0.0, 0.40, {}),
    "cone":       ((0.92, 0.25, 0.02), 0.0, 0.45, {}, True),
    "rubber":     ((0.025, 0.025, 0.028), 0.0, 0.80, {}),
    "bagFabric":  ((0.020, 0.040, 0.140), 0.0, 0.85, {"Sheen Weight": 0.4}),
    "bagTrim":    ((0.03, 0.03, 0.035), 0.0, 0.70, {}),
    "gold":       ((0.90, 0.62, 0.18), 1.0, 0.22, {}),
    "woodDark":   ((0.070, 0.035, 0.018), 0.0, 0.40, {"Coat Weight": 0.6}),
    "plate":      ((0.85, 0.70, 0.35), 1.0, 0.30, {}),
}

def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = 'METRIC'

def material(name):
    """Principled BSDF material by contract name (created on first use in the current scene)."""
    m = bpy.data.materials.get(name)
    if m: return m
    d = MATDEF[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*d[0], 1.0)
    bsdf.inputs["Metallic"].default_value = d[1]
    bsdf.inputs["Roughness"].default_value = d[2]
    m.use_backface_culling = not (len(d) > 4 and d[4])       # thin surfaces export as doubleSided
    m.diffuse_color = (*d[0], 1.0)
    return m

def make_empty(name, loc=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_size = 0.05
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = V(loc)
    return ob

PIVOT = {}      # node name -> pivot in model space (rest pose, before any rest rotation)

def make_node(name, geos, pivot=(0, 0, 0), parent=None, weighted=True):
    """Merge Geos into one mesh object whose origin is `pivot` (model space), parented under `parent`."""
    pivot = V(pivot)
    me = bpy.data.meshes.new(name)
    bm = bmesh.new(); uvl = bm.loops.layers.uv.verify()
    slots = []
    for g in geos:
        vmap = {v: bm.verts.new(v.co - pivot) for v in g.bm.verts}
        for f in g.bm.faces:
            nm = g.mats[f.material_index]
            if nm not in slots: slots.append(nm)
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.material_index = slots.index(nm); nf.smooth = True
            for ls, ld in zip(f.loops, nf.loops): ld[uvl].uv = ls[g.uv].uv
        for e in g.bm.edges:
            if not e.smooth:
                ne = bm.edges.get((vmap[e.verts[0]], vmap[e.verts[1]]))
                if ne: ne.smooth = False
    bm.to_mesh(me); bm.free()
    for nm in slots: me.materials.append(material(nm))
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = pivot - (PIVOT[parent.name] if parent else V())
    PIVOT[name] = pivot
    if weighted:        # face-area weighted normals: big flat faces stay flat next to bevels / rounded caps
        wn = ob.modifiers.new("wn", 'WEIGHTED_NORMAL')
        wn.keep_sharp = True; wn.weight = 50; wn.mode = 'FACE_AREA'
    return ob

# =============================================================================================
# PLAYER
# =============================================================================================
# Joint pivots in model space (Blender: +X front, +Y player's left, +Z up). Limbs are modelled
# hanging straight down; the natural stance comes from the small rest rotations in REST_ROT.
J = {
    "pelvis":   V((0, 0, 0.980)),
    "torso":    V((0, 0, 1.080)),
    "head":     V((0, 0, 1.530)),
    "shoulder": V((0, 0.190, 1.455)),
    "elbow":    V((0, 0.190, 1.160)),
    "wrist":    V((0, 0.190, 0.895)),
    "hip":      V((0, 0.100, 0.950)),
    "knee":     V((0, 0.100, 0.515)),
    "ankle":    V((0, 0.100, 0.095)),
}
HEAD_C = V((0.012, 0, 1.694))          # helmet / head centre (helmet top lands on z = 1.83)

# ---------------------------------------------------------------------------------- helmet
def helmet_geos(hollow=False):
    """Lacrosse helmet in head space (origin = head centre, +X front, +Z up).
    hollow: leave room for a real head, with a dark foam liner inside instead of a filled-in face."""
    G = []
    tau = radians(14)                                   # the face opening looks slightly downward
    P = V((cos(tau), 0, -sin(tau))); U = V((sin(tau), 0, cos(tau))); L = Y
    RXF, RXB, RY, RZT, RZB = 0.134, 0.150, 0.119, 0.136, 0.160
    BOT_CO, BOT_NO = V((0, 0, -0.119)), V((0.10, 0, -1)).normalized()      # bottom rim plane (lower at the chin)

    def dirv(al, ps):                                   # direction at colatitude al from the face pole, longitude ps
        return P * cos(al) + (U * cos(ps) + L * sin(ps)) * sin(al)

    def shell(d, off=0.0):                              # shell surface point for direction d
        a = RXF if d.x >= 0 else RXB
        c = RZT if d.z >= 0 else RZB
        p = V((d.x * a, d.y * RY, d.z * c))
        if off:
            p += V((p.x / (a * a), p.y / (RY * RY), p.z / (c * c))).normalized() * off
        return p

    def a_open(ps):                                     # edge of the face opening: rounded shield shape
        c, s = cos(ps), sin(ps)
        aw = radians(41 + 6 * c)                        # wider at the brow than at the chin
        ah = radians(31 if c >= 0 else 33)
        q = 3.2
        return (abs(s / aw) ** q + abs(c / ah) ** q) ** (-1 / q)

    def edge(ps, off=0.0):
        return shell(dirv(a_open(ps), ps), off)

    # ---- shell: longitudes fan out from the face opening and meet at the back of the head
    n = 40
    lon = [2 * pi * j / n for j in range(n)]
    S = [0.0, 0.045, 0.11, 0.19, 0.28, 0.38, 0.48, 0.58, 0.68, 0.78, 0.88, 0.955]
    rings = [[edge(ps) * 0.85 + V((0.004, 0, 0)) for ps in lon]]               # inner rim (shell thickness)
    for s in S:
        rings.append([shell(dirv(lerp(a_open(ps), pi, s), ps)) for ps in lon])
    g = skin(rings, "helmet", cap1=shell(-P), sharp=55)
    cut_plane(g, BOT_CO, BOT_NO, fill=not hollow)
    G.append(g)
    bvh = BVHTree.FromBMesh(g.bm)
    def on_shell(d, off):                               # point on the actual shell mesh (for thin decals)
        d = V(d).normalized()
        hit, nrm, _, _ = bvh.ray_cast(d * 0.6, -d)
        return hit + nrm * off if hit is not None else shell(d, off)

    # ---- dark face / liner blob filling the opening (keeps the inside from being see-through)
    if hollow:
        rings = [[shell(dirv(lerp(a_open(ps), pi, s), ps), -0.009 - 0.004 * smooth(0, 0.1, s)) for ps in lon] for s in S[::2]]
        g = skin(rings, "liner", cap1=shell(-P, -0.013), orient=None, sharp=None)
        orient_faces(g.bm, 'auto'); bmesh.ops.reverse_faces(g.bm, faces=g.bm.faces[:])
        cut_plane(g, BOT_CO, BOT_NO, fill=False)
        G.append(g)
        for s in (1, -1):                               # cheek pads either side of the jaw
            G.append(ball((0.046, s * 0.074, -0.060), 1.0, "liner", n=10, m=6, scale=(0.028, 0.013, 0.026)))
    else:
        g = ball((0, 0, 0), 1.0, "faceShadow", n=10, m=6, scale=(RXF * 0.89, RY * 0.89, RZT * 0.89), axis='X')
        cut_plane(g, BOT_CO + V((0, 0, 0.004)), BOT_NO, fill=True)
        G.append(g)

    # ---- visor: brow plate + brim following the top edge of the opening
    PV = radians(76); rings = []
    for i in range(17):
        ps = lerp(-PV, PV, i / 16); w = max(0.0, cos(ps / PV * pi / 2)) ** 0.6
        al = a_open(ps); B = edge(ps)
        fwd = V((1, 0, -0.14)).normalized()
        top = shell(dirv(al + radians(13 + 3 * w), ps), 0.002)
        hump = shell(dirv(al + radians(6), ps), 0.006 + 0.003 * w)
        lip_t = B + fwd * (0.006 + 0.040 * w) + Z * 0.005
        lip_b = lip_t - Z * 0.006 - fwd * 0.004
        root = edge(ps, -0.002) - Z * 0.006 + V((0.004 * w, 0, 0))
        back = edge(ps, -0.008)
        rings.append([top, hump, lip_t, lip_b, root, back])
    G.append(skin(rings, "helmetTrim", cap0='fan', cap1='fan', sharp=40))

    # ---- chin piece: bar wrapping the jaw, pointed forward
    PC = radians(68); rings = []
    for i in range(13):
        ps = pi + lerp(-PC, PC, i / 12); w = max(0.0, cos((ps - pi) / PC * pi / 2)) ** 0.7
        B = edge(ps)
        f = V((B.x / RXF ** 2, B.y / RY ** 2, 0)).normalized()
        hd, hh = 0.008 + 0.012 * w, 0.012 + 0.010 * w
        C = B + f * (0.002 + 0.026 * w) - Z * (0.006 + 0.005 * w)
        rings.append(ring(C, hd, hh, 8, 2.6, ax=f, ay=Z))
    G.append(skin(rings, "helmetTrim", cap0='fan', cap1='fan', sharp=75))

    # ---- facemask: welded bars bulging forward between visor and chin
    side = []                                            # opening edge sampled down the player's left side
    for k in range(0, 181, 2):
        e = edge(radians(k)); side.append((e.z, e.y, e.x))
    zlo, zhi = min(e[0] for e in side) + 0.004, max(e[0] for e in side) - 0.004
    def side_at(z):                                      # (half width, x) of the opening edge at height z
        z = min(zhi, max(zlo, z)); best = None
        for a, b in zip(side, side[1:]):
            if (a[0] - z) * (b[0] - z) <= 0 and a[0] != b[0]:
                t = (z - a[0]) / (b[0] - a[0]); y = lerp(a[1], b[1], t); x = lerp(a[2], b[2], t)
                if best is None or y > best[0]: best = (y, x)
        return best
    def xfront(z): return 0.172 - 5.4 * (z + 0.037) ** 2     # mask centre line (side view)
    def mask(y, z):
        w, xs = side_at(z)
        return xs + (xfront(z) - xs) * max(0.0, 1 - abs(y / w) ** 2.4) ** (1 / 2.4)
    BR = 0.0036
    for z in (0.027, -0.010, -0.047, -0.084):
        w, xs = side_at(z); pts = []
        for i in range(13):
            y = w * sin(lerp(-pi / 2, pi / 2, i / 12))          # denser where the bar turns back to the shell
            pts.append(V((mask(y, z), y, z)))
        pts = [pts[0] + V((-0.012, 0, 0))] + pts + [pts[-1] + V((-0.012, 0, 0))]
        G.append(tube(pts, BR, "facemask", n=5, sharp=None))
    for s in (1, -1):
        pts = []
        for i in range(9):
            z = lerp(0.050, -0.116, i / 8); y = s * lerp(0.024, 0.018, i / 8)
            pts.append(V((mask(y, z) + BR * 1.9, y, z)))
        G.append(tube(pts, BR, "facemask", n=5, sharp=None))

    # ---- vents and trim plates: rounded slots lying on the shell
    def slot(cdir, along, length, width, off=0.0012, mat="helmetTrim", across=(-1, 1)):
        c = V(cdir).normalized()
        e1 = V(along); e1 = (e1 - c * e1.dot(c)).normalized(); e2 = c.cross(e1)
        R = 0.13; rings = []
        on = lambda s, t: on_shell(c + (e1 * (s * length / 2) + e2 * (t * width / 2)) / R, off)
        for s in (-0.93, -0.74, -0.38, 0.0, 0.38, 0.74, 0.93):
            hw = (1 - abs(s) ** 4) ** 0.25
            rings.append([on(s, t * hw) for t in across])
        return skin(rings, mat, closed=False, cap0=on(-1, 0), cap1=on(1, 0), orient=c, sharp=None)
    for s in (1, -1):
        G.append(slot((0.46, s * 0.36, 0.80), (1, s * 0.30, 0), 0.078, 0.016))      # crown, front pair
        G.append(slot((-0.32, s * 0.38, 0.86), (1, -s * 0.16, 0), 0.072, 0.016))    # crown, rear pair
        G.append(slot((0.10, s * 0.80, 0.59), (1, 0, 0.12), 0.065, 0.015))          # above the ears
        G.append(slot((-0.78, s * 0.42, 0.42), (0.3, s * 1, 0.1), 0.055, 0.015))    # back
        for k in range(3):                                                           # ear slots
            G.append(slot((0.015 - 0.085 * k, s * 0.985, -0.10 + 0.03 * k), (0.25, 0, 1), 0.034, 0.008))
    G.append(slot((-0.93, 0, -0.34), (0, 1, 0), 0.105, 0.036, off=0.0026, across=(-1, 0, 1)))   # rear adjuster plate
    rings = []                                           # centre stripe from the visor over the crown to the back
    for k in range(23):
        th = radians(lerp(52, 184, k / 22)); hw = 0.011 * (1 - 0.30 * smooth(150, 184, degrees(th)))
        d = V((cos(th), 0, sin(th)))
        rings.append([on_shell(d + V((0, t * hw / 0.12, 0)), 0.0014) for t in (-1, 0, 1)])
    G.append(skin(rings, "helmetTrim", closed=False, orient=Z, sharp=None))

    # ---- chin strap: two ribbons per side from snaps on the shell down to a chin cup
    cup = V((0.094, 0, -0.126))
    def strap(anchor, s):
        a = shell(V(anchor).normalized(), 0.002); a.y *= s
        b = V((cup.x - 0.010, s * 0.034, cup.z + 0.004))
        pts = []
        for i in range(8):
            t = i / 7; p = a.lerp(b, t)
            q = on_shell(p, 0.002)                        # keep the ribbon on (or outside) the shell
            if p.length < q.length and p.z > -0.112: p = q
            pts.append(p)
        G.append(ball(a, 0.0065, "facemask", n=5, m=3))   # snap
        return tube(pts, (0.0012, 0.008), "strap", section=RECT, up=lambda i: pts[i], sharp=40)
    for s in (1, -1):
        G.append(strap((0.28, 0.93, -0.22), s))
        G.append(strap((-0.14, 0.90, -0.46), s))
    G.append(ball(cup, 1.0, "strap", n=10, m=5, scale=(0.028, 0.042, 0.021)))
    return G

# ---------------------------------------------------------------------------------- torso
# Jersey worn loose over shoulder pads. (z, centre x, half depth, half width, superellipse power)
TORSO = [
    (0.992, -0.002, 0.127, 0.178, 2.5),     # hem, hangs over the shorts
    (1.030, -0.002, 0.124, 0.174, 2.5),
    (1.080,  0.000, 0.117, 0.163, 2.4),     # waist
    (1.160,  0.004, 0.117, 0.158, 2.4),
    (1.232,  0.008, 0.123, 0.160, 2.5),
    (1.268,  0.015, 0.136, 0.165, 2.5),     # lower edge of the chest plate
    (1.320,  0.016, 0.139, 0.168, 2.5),     # chest over the pads
    (1.390,  0.015, 0.141, 0.173, 2.5),
    (1.420,  0.012, 0.127, 0.244, 2.4),     # underside of the shoulder pads
    (1.455,  0.008, 0.118, 0.264, 2.3),     # shoulder tips
    (1.494,  0.004, 0.106, 0.256, 2.3),
    (1.519,  0.002, 0.093, 0.214, 2.3),
    (1.535,  0.000, 0.085, 0.150, 2.2),
    (1.546,  0.000, 0.078, 0.097, 2.0),     # collar
]

def torso_geos():
    G = []; n = 32
    z0, cx0, rx0, ry0, p0 = TORSO[0]
    rings = [ring((cx0, 0, z0 + 0.045), rx0 * 0.86, ry0 * 0.86, n, p0),          # inside of the hem
             ring((cx0, 0, z0 + 0.001), rx0 - 0.005, ry0 - 0.005, n, p0)]
    rings += [ring((cx, 0, z), rx, ry, n, p) for z, cx, rx, ry, p in TORSO]
    top = len(rings) - 2
    def mf(i, j):                                        # side panels under the arms, trim collar
        ang = (j + 0.5) / n * 360
        side = abs(ang - 90) < 12 or abs(ang - 270) < 12
        return "jerseyTrim" if (side and 2 <= i <= 8) or i == top else "jersey"
    G.append(skin(rings, "jersey", cap0='fan', cap1='fan', mat_fn=mf, sharp=70))
    # rolled collar edge and neck
    zc, _, rxc, ryc, _ = TORSO[-1]
    pts = [V((rxc * cos(a), ryc * sin(a), zc + 0.001)) for a in [2 * pi * k / 14 for k in range(14)]]
    G.append(tube(pts, 0.0055, "jerseyTrim", n=5, closed=True, sharp=None))
    G.append(limb([(1.50, 0.004, 0, 0.058, 0.060), (1.57, 0.006, 0, 0.055, 0.057), (1.64, 0.010, 0, 0.055, 0.057)],
                  12, "skin"))
    return G

def number_patch(front):
    """Curved number patch hugging the jersey: 0.30 m along the surface, 0.34 m tall, 3 mm proud."""
    z0, z1 = (1.115, 1.455) if front else (1.125, 1.465)
    zs = sorted(set([z0, z1] + [r[0] for r in TORSO if z0 < r[0] < z1]))
    nu = 8; rows = []
    for z in zs:
        cx, rx, ry, p = table(TORSO, z); e = 2.0 / p
        a0 = 0.0 if front else pi
        def pt(a): return V((cx + rx * sgnpow(cos(a), e), ry * sgnpow(sin(a), e), z))
        row = []
        for j in range(nu + 1):                          # step along the cross-section by arc length
            target = (j / nu - 0.5) * 0.30
            a = a0; acc = 0.0; da = 0.004 * (1 if target > 0 else -1); prev = pt(a)
            while abs(acc) < abs(target):
                a += da; cur = pt(a); acc += (cur - prev).length * (1 if da > 0 else -1); prev = cur
            q0, q1 = pt(a - 0.01), pt(a + 0.01)
            tan = (q1 - q0).normalized(); nrm = V((tan.y, -tan.x, 0))
            row.append(pt(a) + nrm * 0.003)
        rows.append(row)
    # u runs left -> right as seen by someone reading the number, v runs bottom -> top
    def uv(i, j):
        return (j / nu, (zs[i] - z0) / (z1 - z0))
    return skin(rows, "number", closed=False, orient=(X if front else -X), sharp=None, uv=uv)

# ---------------------------------------------------------------------------------- pelvis
def pelvis_geos():
    st = [  # z, cx, cy, rx, ry, power
        (1.095, 0.000, 0, 0.104, 0.148, 2.3),
        (1.070, 0.000, 0, 0.108, 0.154, 2.3),
        (1.030, -0.002, 0, 0.113, 0.162, 2.4),
        (0.985, -0.005, 0, 0.120, 0.171, 2.5),      # hips / glutes
        (0.930, -0.006, 0, 0.123, 0.180, 2.5),
        (0.880, -0.004, 0, 0.112, 0.162, 2.4),
        (0.848, 0.000, 0, 0.070, 0.090, 2.0),
    ]
    return [limb(st, 24, "shorts", cap0='fan', cap1='fan', sharp=60)]

# ---------------------------------------------------------------------------------- limbs (player's left side)
def arm_upper_geos():
    sx, sy, sz = J["shoulder"]; G = []
    G.append(ball(J["shoulder"], 0.061, "jersey", n=12, m=6))
    # loose short sleeve with a trim band; the hem turns in so nothing is see-through from below
    st = [(1.455, 0, sy, 0.061, 0.061), (1.400, 0.001, sy, 0.066, 0.063), (1.330, 0.002, sy, 0.070, 0.066),
          (1.312, 0.002, sy, 0.071, 0.067), (1.298, 0.002, sy, 0.072, 0.068), (1.296, 0.002, sy, 0.067, 0.063),
          (1.325, 0.002, sy, 0.056, 0.053)]
    G.append(limb(st, 12, "jersey", cap1='fan', sharp=50,
                  mat_fn=lambda i, j: "jerseyTrim" if i == 3 else "jersey"))
    st = [(1.340, 0.002, sy, 0.054, 0.051), (1.285, 0.005, sy, 0.057, 0.052), (1.240, 0.003, sy, 0.052, 0.050)]
    G.append(limb(st, 12, "skin"))
    # arm guard, upper cuff
    st = [(1.262, 0.002, sy, 0.053, 0.051), (1.255, 0.002, sy, 0.058, 0.056), (1.215, 0.001, sy, 0.060, 0.057),
          (1.203, 0.001, sy, 0.053, 0.051), (1.196, 0.001, sy, 0.057, 0.055), (1.160, 0, sy, 0.058, 0.056)]
    G.append(limb(st, 12, "pads", cap0='fan'))
    G.append(ball(J["elbow"], 1.0, "pads", n=12, m=6, scale=(0.0575, 0.0555, 0.057)))
    return G

def arm_lower_geos():
    ex, ey, ez = J["elbow"]; G = []
    G.append(ball(J["elbow"], 1.0, "pads", n=12, m=6, scale=(0.0575, 0.0555, 0.057)))
    G.append(ball((-0.026, ey, ez - 0.008), 1.0, "pads", n=10, m=6, scale=(0.040, 0.046, 0.054)))    # hard elbow cap
    st = [(1.160, 0, ey, 0.058, 0.056), (1.122, -0.001, ey, 0.058, 0.055), (1.114, 0, ey, 0.052, 0.049),
          (1.106, 0, ey, 0.056, 0.052), (1.070, 0, ey, 0.053, 0.049), (1.062, 0, ey, 0.048, 0.045),
          (1.054, 0, ey, 0.052, 0.047), (1.022, 0, ey, 0.049, 0.045), (1.012, 0, ey, 0.045, 0.041)]
    G.append(limb(st, 12, "pads", cap1='fan'))
    st = [(1.030, 0, ey, 0.046, 0.042), (0.960, 0, ey, 0.040, 0.035), (0.895, 0, ey, 0.033, 0.028)]
    G.append(limb(st, 10, "skin"))
    G.append(ball(J["wrist"], 0.032, "skin", n=10, m=5, scale=(1, 0.9, 1)))
    return G

# Glove, modelled in hand space: a = wrist -> knuckles, b = out of the palm, c = toward the thumb.
GRIP = V((0.092, 0.0225, 0.0))          # centre of the channel a held shaft passes through (axis = c)

def glove_geos():
    G = []
    A, B, C = X, Y, Z                    # hand-space axes stored as x, y, z
    # cuff: flared, covers the wrist joint
    cuff = [(-0.062, 0.057, 0.048), (-0.046, 0.058, 0.049), (-0.040, 0.055, 0.046), (-0.012, 0.053, 0.043),
            (-0.006, 0.049, 0.039), (0.000, 0.052, 0.040), (0.030, 0.047, 0.030)]
    rings = [ring((a, -0.004, 0), rc, rb, 12, 2.6, ax=C, ay=B) for a, rc, rb in cuff]
    inner = [ring((-0.062, -0.004, 0), 0.051, 0.042, 12, 2.6, ax=C, ay=B),
             ring((-0.040, -0.004, 0), 0.046, 0.038, 12, 2.6, ax=C, ay=B)]
    G.append(skin(inner[::-1] + rings, "gloves", cap0='fan', cap1='fan', sharp=50,
                  mat_fn=lambda i, j: "glovesTrim" if i <= 2 else "gloves", cap_mat="glovesTrim"))
    # hand body, palm and the padded rolls across the back of the hand
    G.append(box((0.100, 0.030, 0.096), (0.050, -0.007, 0), "gloves", bev=0.009, segs=2))
    G.append(box((0.082, 0.004, 0.088), (0.046, 0.0085, 0), "glovesTrim"))
    for k, a in enumerate((0.030, 0.055, 0.080)):
        G.append(box((0.022, 0.020, 0.102), (a, -0.030, 0), "glovesTrim" if k == 1 else "gloves", bev=0.0075, segs=2))
    # fingers: padded segments curling around the grip channel
    rc = 0.0275
    def finger(c, width, phi_end, thick=0.013):
        phis = [-25, 0, 30, 42, 54, 80, 106, 118, 130, 158, phi_end]
        rings = []
        for k, ph in enumerate(phis):
            groove = ph in (42, 118)
            ro = thick + (0.0 if groove else 0.0035)      # padding on the outside of each segment
            out = (A * sin(radians(ph)) - B * cos(radians(ph)))
            ctr = GRIP + out * rc + C * c
            hw = width / 2 - (0.0015 if groove else 0)
            rings.append([ctr + out * ro + C * hw * 0.72, ctr + out * ro * 0.45 + C * hw, ctr - out * thick + C * hw * 0.80,
                          ctr - out * thick - C * hw * 0.80, ctr + out * ro * 0.45 - C * hw, ctr + out * ro - C * hw * 0.72])
        ph = phi_end + 12
        tip = GRIP + (A * sin(radians(ph)) - B * cos(radians(ph))) * rc + C * c
        return skin(rings, "gloves", cap0='fan', cap1=tip, sharp=42)
    G.append(finger(0.0365, 0.0235, 186))
    G.append(finger(0.0122, 0.0235, 194))
    G.append(finger(-0.0122, 0.0235, 186))
    G.append(finger(-0.0365, 0.0225, 172, thick=0.012))
    # thumb: wraps the shaft from the other side
    tp = spline([(0.028, -0.004, 0.044), (0.052, 0.012, 0.064), (0.074, 0.034, 0.066), (0.090, 0.052, 0.052)], 3)
    def trad(i):
        t = i / (len(tp) - 1)
        return (0.0155 - 0.003 * t + (0.0 if i in (4,) else 0.002), 0.0145 - 0.002 * t)
    G.append(tube(tp, trad, "gloves", n=6, sharp=45))
    return G

def glove_matrix(side):
    """Hand space -> model space for the left (+1) or right (-1) hand hanging at the side."""
    w = J["wrist"]
    return Matrix(((0, 0, 1, w.x), (0, -side, 0, side * w.y), (-1, 0, 0, w.z), (0, 0, 0, 1)))

def leg_upper_geos():
    hx, hy, hz = J["hip"]; G = []
    G.append(ball(J["hip"], 0.094, "shorts", n=14, m=7))
    st = [(0.950, 0, hy, 0.094, 0.093), (0.850, 0, hy, 0.097, 0.092), (0.720, 0.002, hy + 0.001, 0.094, 0.088),
          (0.610, 0.003, hy + 0.002, 0.093, 0.088), (0.588, 0.003, hy + 0.002, 0.094, 0.089),
          (0.586, 0.003, hy + 0.002, 0.089, 0.084), (0.615, 0.003, hy + 0.002, 0.076, 0.072)]
    G.append(limb(st, 14, "shorts", cap1='fan', sharp=50))
    st = [(0.640, 0.004, hy, 0.084, 0.080), (0.585, 0.004, hy, 0.076, 0.071), (0.550, 0.003, hy, 0.068, 0.064),
          (0.515, 0.002, hy, 0.062, 0.059)]
    G.append(limb(st, 12, "skin"))
    G.append(ball(J["knee"] + V((0.002, 0, 0)), 1.0, "skin", n=12, m=6, scale=(0.0615, 0.0585, 0.060)))
    return G

def leg_lower_geos():
    kx, ky, kz = J["knee"]; G = []
    G.append(ball(J["knee"] + V((0.002, 0, 0)), 1.0, "skin", n=12, m=6, scale=(0.0615, 0.0585, 0.060)))
    st = [(0.515, 0.002, ky, 0.062, 0.059), (0.470, -0.002, ky, 0.059, 0.058), (0.420, -0.011, ky, 0.066, 0.064),
          (0.380, -0.014, ky, 0.069, 0.064), (0.320, -0.010, ky, 0.059, 0.055), (0.262, -0.005, ky, 0.047, 0.046)]
    G.append(limb(st, 12, "skin"))
    st = [(0.290, -0.007, ky, 0.047, 0.046), (0.286, -0.007, ky, 0.054, 0.052), (0.258, -0.005, ky, 0.051, 0.050),
          (0.200, -0.003, ky, 0.044, 0.043), (0.135, 0, ky, 0.040, 0.039), (0.095, 0, ky, 0.040, 0.040)]
    G.append(limb(st, 12, "socks", cap0='fan', sharp=50))
    G.append(ball(J["ankle"], 0.041, "socks", n=10, m=5))
    return G

def foot_geos():
    ax_, ay_, az_ = J["ankle"]; G = []
    z0 = 0.026                                           # top of the sole plate
    # x, half width, top height, centre y offset
    sec = [(-0.080, 0.025, 0.070, 0), (-0.064, 0.037, 0.100, 0), (-0.036, 0.043, 0.128, 0), (0.000, 0.045, 0.136, 0),
           (0.036, 0.045, 0.124, 0), (0.070, 0.048, 0.098, 0.001), (0.116, 0.052, 0.076, 0.003),
           (0.165, 0.052, 0.061, 0.004), (0.200, 0.042, 0.051, 0.004), (0.217, 0.025, 0.043, 0.003)]
    def D(x, wy, zt, dy, n=12):
        zc = z0 + 0.016; pts = []
        for j in range(n):
            a = 2 * pi * j / n; c, s = cos(a), sin(a)
            if s >= 0: pts.append(V((x, ay_ + dy + wy * sgnpow(c, 0.8), zc + (zt - zc) * sgnpow(s, 0.8))))
            else: pts.append(V((x, ay_ + dy + wy * sgnpow(c, 0.45), zc + (zc - z0) * sgnpow(s, 0.45))))
        return pts
    rings = [D(*s) for s in sec]
    G.append(skin(rings, "cleats", cap0=V((-0.086, ay_, 0.050)), cap1=V((0.223, ay_ + 0.003, 0.036)), sharp=50))
    # padded collar around the ankle
    pts = [V((-0.002 + 0.044 * cos(a), ay_ + 0.042 * sin(a), 0.132 - 0.008 * cos(a))) for a in [2 * pi * k / 10 for k in range(10)]]
    G.append(tube(pts, 0.0065, "cleats", n=5, closed=True, sharp=None))
    # laces
    for k in range(4):
        x = 0.054 + 0.023 * k; wy, zt, dy = table(sec, x)
        pts = [V((x, ay_ + dy + wy * 0.55 * t, z0 + 0.016 + (zt - z0 - 0.016) * (1 - 0.30 * abs(t) ** 1.5) + 0.002))
               for t in (-1, -0.4, 0.4, 1)]
        G.append(tube(pts, (0.0022, 0.004), "sole", n=4, sharp=None, up=Z, caps=False))
    # sole plate and studs
    rings = []
    for x, wy, zt, dy in [(-0.086, 0.020, 0, 0)] + sec + [(0.223, 0.016, 0, 0.003)]:
        w = wy + 0.003
        rings.append([V((x, ay_ + dy + w, 0.028)), V((x, ay_ + dy + w, 0.016)), V((x, ay_ + dy + w - 0.006, 0.012)),
                      V((x, ay_ + dy - w + 0.006, 0.012)), V((x, ay_ + dy - w, 0.016)), V((x, ay_ + dy - w, 0.028))])
    G.append(skin(rings, "sole", cap0='fan', cap1='fan', sharp=35))
    for x, y in ((-0.062, 0.022), (-0.062, -0.022), (-0.018, 0.0), (0.108, 0.035), (0.108, -0.031),
                 (0.154, 0.035), (0.154, -0.031), (0.196, 0.004)):
        G.append(lathe([(0.0085, 0.013), (0.0055, 0.0), (0.0, 0.0)], 5, "sole", sharp=35).xf(Matrix.Translation((x, ay_ + y, 0))))
    return G

# ---------------------------------------------------------------------------------- assembly
# Rest pose rotations (degrees, Blender XYZ Euler about the node's own pivot) that turn the straight
# build pose into a natural stance. Values are for the LEFT side; the right side mirrors X and Z.
REST_ROT = {"arm_upper": (7.0, 3.0, 0.0), "arm_lower": (0.0, -12.0, 0.0)}

def build_player():
    reset_scene(); PIVOT.clear()
    root = make_empty("player"); PIVOT["player"] = V()
    pelvis = make_node("pelvis", pelvis_geos(), J["pelvis"], root, weighted=False)
    torso = make_node("torso", torso_geos(), J["torso"], pelvis, weighted=False)
    make_node("head", [g.moved(HEAD_C) for g in helmet_geos()], J["head"], torso)
    make_node("numberBack", [number_patch(False)], J["torso"], torso, weighted=False)
    make_node("numberFront", [number_patch(True)], J["torso"], torso, weighted=False)
    for side, s in (("L", 1), ("R", -1)):
        flip = (lambda g: g) if s > 0 else (lambda g: g.mirrored())
        piv = lambda k: V((J[k].x, s * J[k].y, J[k].z))
        au = make_node("arm%s_upper" % side, [flip(g) for g in arm_upper_geos()], piv("shoulder"), torso, weighted=False)
        al = make_node("arm%s_lower" % side, [flip(g) for g in arm_lower_geos()], piv("elbow"), au, weighted=False)
        M = glove_matrix(s)
        hand = make_node("hand" + side, [g.copy().xf(M) for g in glove_geos()], piv("wrist"), al)
        grip = make_empty("grip" + side, M @ GRIP - piv("wrist"), hand)
        # grip axes (Blender): local Z = shaft direction (toward the thumb), local X = out of the palm.
        # After export that is glTF local +Y along the shaft and +X out of the palm.
        zc = (M.to_3x3() @ Z).normalized(); xc = (M.to_3x3() @ Y).normalized(); yc = zc.cross(xc)
        grip.rotation_mode = 'QUATERNION'
        grip.rotation_quaternion = Matrix((xc, yc, zc)).transposed().to_quaternion()
        lu = make_node("leg%s_upper" % side, [flip(g) for g in leg_upper_geos()], piv("hip"), pelvis, weighted=False)
        ll = make_node("leg%s_lower" % side, [flip(g) for g in leg_lower_geos()], piv("knee"), lu, weighted=False)
        make_node("foot" + side, [flip(g) for g in foot_geos()], piv("ankle"), ll)
        for ob, key in ((au, "arm_upper"), (al, "arm_lower")):
            rx, ry, rz = REST_ROT[key]
            ob.rotation_mode = 'XYZ'
            ob.rotation_euler = (radians(rx * s), radians(ry), radians(rz * s))
    REST_Q.clear()
    for ob in bpy.context.scene.objects:
        REST_Q[ob.name] = ob.rotation_quaternion.copy() if ob.rotation_mode == 'QUATERNION' else ob.rotation_euler.to_quaternion()
    return root

# ---------------------------------------------------------------------------------- posing
# Test pose for the previews: athletic stance, stick held in both hands (right hand on top).
# Values are three.js Euler angles in degrees, order 'XYZ', in the glTF frame of the exported file:
#     node.rotation.set(rad(x), rad(y), rad(z))
# so the game can reproduce the pose exactly. The stick is parented to gripR at (0, -STICK_GRIP, 0).
STICK_GRIP = 0.60
POSE = {
    "torso": (0, 0, -8), "head": (0, 6, 6),
    "legL_upper": (7, 0, 18), "legL_lower": (0, 0, -36), "footL": (-7, 0, 18),
    "legR_upper": (-7, 0, 18), "legR_lower": (0, 0, -36), "footR": (7, 0, 18),
    # arms: solved numerically so that gripL lands on the shaft 0.44 m below gripR (stick diagonal across the body)
    "armR_upper": (0.8, -25.6, 6.6), "armR_lower": (0, 0, 125.8), "handR": (1.5, -49.7, -40.6),
    "armL_upper": (70.0, -49.5, 68.4), "armL_lower": (0, 0, 41.1), "handL": (-27.2, 9.8, 15.8),
}
# Second test pose: seated / driving, hips and knees bent ~85 degrees, arms reaching forward. It is only
# here to prove that the rounded joints stay closed under large rotations.
SEATED = {
    "torso": (0, 0, 6), "head": (0, 0, -4),
    "legL_upper": (4, 0, 85), "legL_lower": (0, 0, -80), "footL": (0, 0, -5),
    "legR_upper": (-4, 0, 85), "legR_lower": (0, 0, -80), "footR": (0, 0, -5),
    "armL_upper": (10, 0, 55), "armL_lower": (0, 0, 50), "handL": (0, 0, 0),
    "armR_upper": (-10, 0, 55), "armR_lower": (0, 0, 50), "handR": (0, 0, 0),
}
REST_Q = {}             # node name -> rest rotation (filled by build_player)

def three_euler_quat(x, y, z):
    """three.js Euler(x, y, z, 'XYZ') (degrees, glTF Y-up frame) -> Blender quaternion for the same node."""
    Rg = Matrix.Rotation(radians(x), 3, 'X') @ Matrix.Rotation(radians(y), 3, 'Y') @ Matrix.Rotation(radians(z), 3, 'Z')
    C = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))        # glTF axes -> Blender axes
    return (C @ Rg @ C.transposed()).to_quaternion()

def apply_pose(pose):
    """Set absolute local rotations (they replace the rest rotation, like node.rotation.set in three.js)."""
    for name, q in REST_Q.items():
        ob = bpy.data.objects[name]
        ob.rotation_mode = 'QUATERNION'; ob.rotation_quaternion = q
    for name, e in pose.items():
        ob = bpy.data.objects[name]
        ob.rotation_mode = 'QUATERNION'; ob.rotation_quaternion = three_euler_quat(*e)
    # put the soles back on the ground
    root = bpy.data.objects["player"]; root.location = (0, 0, 0)
    bpy.context.view_layer.update()
    zmin = min((bpy.data.objects[n].matrix_world @ v.co).z for n in ("footL", "footR") for v in bpy.data.objects[n].data.vertices)
    root.location = (0, 0, -zmin)
    bpy.context.view_layer.update()
    return -zmin

def add_stick(parent, loc):
    """Add the stick (and its ball) under `parent`, for the posed preview."""
    G, bg, bc = stick_geos()
    PIVOT[parent.name] = V()
    stick = make_node("stick", G, (0, 0, 0), parent)
    stick.location = V(loc)
    make_node("ball", [bg.moved(bc)], bc, stick)
    return stick

# =============================================================================================
# STICK (attack / midfield crosse, 1.02 m). Stick space: butt at the origin, shaft along +Z
# (glTF +Y), pocket opening toward +X.
# =============================================================================================
def stick_geos():
    """Returns (list of Geo for the stick, Geo for the ball, ball centre)."""
    G = []
    R8 = 0.0125 / cos(pi / 8)                             # octagon, 25 mm across the flats (front to back)
    def octr(z, grow=0.0):
        return [V(((R8 + grow) * cos(pi / 8 + k * pi / 4), (R8 + grow) * 0.92 * sin(pi / 8 + k * pi / 4), z)) for k in range(8)]
    G.append(skin([octr(0.010), octr(0.790)], "shaft", cap0='flat', cap1='flat', sharp=30))
    # rubber butt-end cap
    prof = [(0.0, 0.0), (0.0150, 0.0), (0.0174, 0.003), (0.0174, 0.013), (0.0158, 0.017), (0.0156, 0.037), (0.0138, 0.040)]
    G.append(lathe(prof, 8, "buttCap", sharp=40, phase=0.5).xf(Matrix.Diagonal((1, 0.94, 1, 1))))
    # tape wraps: overlapping turns near the butt and under the head
    def tape(za, zb, turns):
        rings = []; h = (zb - za) / turns
        for k in range(turns):
            rings += [octr(za + k * h, 0.0018), octr(za + (k + 0.96) * h, 0.0009)]
        return skin(rings, "tape", cap0='flat', cap1='flat', sharp=30)
    G.append(tape(0.041, 0.185, 6))
    G.append(tape(0.630, 0.752, 5))

    # head outline: F = front (face) rail, K = back rail / pocket edge; player's-left half, throat -> scoop centre
    Fc = [(0.010, 0.0165, 0.790), (0.012, 0.022, 0.812), (0.017, 0.034, 0.845), (0.019, 0.052, 0.890),
          (0.019, 0.068, 0.935), (0.020, 0.0765, 0.972), (0.022, 0.074, 0.996), (0.026, 0.058, 1.0085),
          (0.029, 0.032, 1.0150), (0.030, 0.0, 1.0162)]
    Kc = [(-0.011, 0.0150, 0.790), (-0.018, 0.019, 0.812), (-0.030, 0.029, 0.845), (-0.036, 0.046, 0.890),
          (-0.030, 0.062, 0.935), (-0.016, 0.071, 0.968), (-0.004, 0.069, 0.990), (0.002, 0.054, 1.003),
          (0.004, 0.030, 1.009), (0.005, 0.0, 1.0105)]
    SP = 4
    FL = spline(Fc, SP); KL = spline(Kc, SP)
    full = lambda Lh: Lh + [V((p.x, -p.y, p.z)) for p in Lh[-2::-1]]
    F = full(FL); K = full(KL); N = len(F)
    def nout(Pth, i):                                    # outward normal of the outline, in the face plane
        T = Pth[min(i + 1, N - 1)] - Pth[max(i - 1, 0)]
        return V((0, T.z, -T.y)).normalized()
    G.append(tube(F, (0.0036, 0.0034), "head", section=RECT, up=X, sharp=30))
    G.append(tube(K, (0.0030, 0.0028), "head", section=RECT, up=X, sharp=30))
    def band(i0, i1, t=0.0022):                          # solid wall between the two rails
        rings = []
        for i in range(i0, i1 + 1):
            nf, nk = nout(F, i), nout(K, i)
            rings.append([F[i] + nf * t, F[i] - nf * t, K[i] - nk * t, K[i] + nk * t])
        return skin(rings, "head", cap0='flat', cap1='flat', sharp=30)
    isc = int(5.4 * SP)                                  # scoop starts just above the widest point
    G.append(band(isc, N - 1 - isc))
    G.append(band(0, 7)); G.append(band(N - 8, N - 1))
    for a, b in ((9, 11), (13, 11), (13, 15), (17, 15), (17, 19), (21, 19)):   # sidewall struts (open truss)
        for mir in (False, True):
            pa, pb = (F[N - 1 - a], K[N - 1 - b]) if mir else (F[a], K[b])
            G.append(tube([pa, pb], (0.0024, 0.0022), "head", section=RECT, up=Y, sharp=30))
    # throat: socket over the shaft flaring into the sidewalls
    st = [(0.748, 0, 0, 0.0162, 0.0152, 2.6), (0.756, 0, 0, 0.0186, 0.0176, 2.8), (0.778, -0.001, 0, 0.0186, 0.0186, 3.0),
          (0.796, -0.001, 0, 0.0150, 0.0200, 3.5), (0.804, -0.001, 0, 0.0125, 0.0180, 3.5)]
    G.append(limb(st, 12, "head", cap0='flat', cap1='flat', sharp=40))
    # the screw that pins the head to the shaft (back of the throat)
    screw = lathe([(0.0, 0.0022), (0.0030, 0.0022), (0.0046, 0.0012), (0.0046, -0.002)], 8, "shaft", sharp=35)
    G.append(screw.xf(Matrix.Translation((-0.0196, 0, 0.767)) @ Matrix.Rotation(radians(-90), 4, 'Y')))

    # pocket: Coons patch between the back rails, the throat and the scoop, sagging into a bag
    i0 = 5
    def Kat(x):                                          # back rail at fractional index x
        i = min(int(x), N - 2); t = x - i
        return K[i].lerp(K[i + 1], t)
    inset = lambda p: V((p.x, p.y * 0.93, p.z))
    Lf = lambda v: inset(Kat(lerp(i0, isc, v)))
    Rf = lambda v: inset(Kat(lerp(N - 1 - i0, N - 1 - isc, v)))
    Tf = lambda u: inset(Kat(lerp(isc, N - 1 - isc, u))) - V((0, 0, 0.002))
    Bf = lambda u: Lf(0).lerp(Rf(0), u)
    def pocket(u, v):
        p = (Lf(v) * (1 - u) + Rf(v) * u + Bf(u) * (1 - v) + Tf(u) * v
             - (Lf(0) * (1 - u) * (1 - v) + Rf(0) * u * (1 - v) + Lf(1) * (1 - u) * v + Rf(1) * u * v))
        sag = 0.036 * sin(pi * v ** 0.72) ** 1.1 * (1 - abs(2 * u - 1) ** 2.4)
        return p - X * sag
    plen = sum((pocket(0.5, (k + 1) / 20) - pocket(0.5, k / 20)).length for k in range(20))
    cell = 0.16 / 12                                     # one diamond of mesh: 12 across the widest part
    G.append(grid(pocket, 10, 15, "pocket", uv=lambda u, v: (u * 12, v * plen / cell)))
    # shooting strings across the upper pocket, tied off around the sidewalls
    for v in (0.66, 0.76, 0.86):
        pts = [pocket(u, v) + X * 0.0028 for u in [k / 10 for k in range(11)]]
        pts = [pts[0] + V((0.004, 0.008, 0))] + pts + [pts[-1] + V((0.004, -0.008, 0))]
        G.append(tube(pts, 0.0021, "strings", n=4, sharp=None))
    # sidewall and top strings lacing the pocket to the back rail
    def lace(ia, ib, step=1):
        pts = []
        for k, i in enumerate(range(ia, ib + 1, step)):
            nk = nout(K, i)
            pts.append(K[i] + nk * 0.0042 - X * 0.001 if k % 2 == 0 else K[i] - nk * 0.0045 - X * 0.004)
        return tube(pts, 0.0016, "strings", n=3, sharp=None)
    G.append(lace(i0, isc)); G.append(lace(N - 1 - isc, N - 1 - i0)); G.append(lace(isc, N - 1 - isc))
    # bottom string: ties the foot of the pocket down into the throat
    pts = [Bf(k / 6) + X * 0.002 - Z * (0.0045 if k % 2 else 0.0) for k in range(7)]
    G.append(tube(pts, 0.0016, "strings", n=3, sharp=None))
    # ball resting in the deepest part of the pocket
    vs = min((k / 40 for k in range(8, 30)), key=lambda v: pocket(0.5, v).x)
    deep = pocket(0.5, vs)
    bc = V((deep.x + 0.0318 + 0.0015, 0, deep.z))
    return G, ball_geo(), bc

def ball_geo(mat="ball", n=16, m=10):
    """Lacrosse ball (31.8 mm radius) centred on the origin."""
    return ball((0, 0, 0), 0.0318, mat, n=n, m=m)

def build_stick():
    reset_scene(); PIVOT.clear()
    G, bg, bc = stick_geos()
    stick = make_node("stick", G, (0, 0, 0))
    make_node("ball", [bg.moved(bc)], bc, stick)
    return stick

# =============================================================================================
# PROPS. One GLB each, origin at the bottom centre on the ground unless stated otherwise.
# =============================================================================================
def rounded_path(corners, radius, k=4):
    """Polyline through `corners` with each interior corner replaced by a small arc (for bent pipe)."""
    C = [V(c) for c in corners]; out = [C[0]]
    for i in range(1, len(C) - 1):
        a = (C[i - 1] - C[i]).normalized(); b = (C[i + 1] - C[i]).normalized()
        p0, p1 = C[i] + a * radius, C[i] + b * radius
        for s in range(k + 1):
            t = s / k
            out.append(p0 * (1 - t) ** 2 + C[i] * 2 * t * (1 - t) + p1 * t ** 2)
    out.append(C[-1])
    return out

def plane_uv(points_fn, origin, e1, e2, scale):
    """UV function projecting on the plane (origin, e1, e2); `scale` metres per UV unit."""
    e1 = V(e1).normalized(); e2 = V(e2).normalized(); origin = V(origin)
    return lambda u, v: ((points_fn(u, v) - origin).dot(e1) / scale, (points_fn(u, v) - origin).dot(e2) / scale)

def build_goal():
    """Regulation goal: 6 ft x 6 ft opening facing +X, pyramid net running back 2.1 m to a point on the ground."""
    reset_scene(); PIVOT.clear()
    R = 0.025; W = 0.915 + R; H = 1.83 + R; D = 2.10
    root = make_empty("goal"); PIVOT["goal"] = V()
    G = []
    path = rounded_path([(0, W, 0), (0, W, H), (0, -W, H), (0, -W, 0)], 0.07, 4)
    G.append(tube(path, R, "goalPipe", n=10, sharp=None))
    path = rounded_path([(0, W, R), (-D, 0, R), (0, -W, R)], 0.10, 4)
    G.append(tube(path, R, "goalPipe", n=10, sharp=None))
    make_node("frame", G, (0, 0, 0), root, weighted=False)
    # net: sloped top/back panel + two sides, each a fan of rows from the back point, sagging a little
    apex = V((-D + 0.03, 0, 0.02)); TL, TR = V((-0.01, W, H)), V((-0.01, -W, H))
    N = []
    def panel(a, b, sag_dir, sag, e1, e2):
        flat = lambda u, v: apex + (a.lerp(b, u) - apex) * v
        def fn(u, v):
            return flat(u, v) + V(sag_dir) * (sag * (4 * u * (1 - u)) ** 0.8 * sin(pi * v ** 0.8) ** 1.0)
        vs = [lerp(0.02, 1.0, i / 8) for i in range(9)]   # the tip is gathered and tied at the back point
        rows = [[fn(j / 8, v) for j in range(9)] for v in vs]
        uvf = plane_uv(flat, apex, e1, e2, 0.25)
        return skin(rows, "net", closed=False, orient=None, sharp=None, uv=lambda i, j: uvf(j / 8, vs[i]))
    slope = (TL.lerp(TR, 0.5) - apex)
    N.append(panel(TL, TR, (0.25, 0, -1), 0.10, Y, slope))
    for s in (1, -1):
        top = V((-0.01, s * W, H)); bot = V((-0.01, s * W, 0.02))
        N.append(panel(bot, top, (0.1, -s, -0.15), 0.07, (bot - apex), Z))
    make_node("net", N, (0, 0, 0), root, weighted=False)
    return root

def build_helmet():
    reset_scene(); PIVOT.clear()
    G = helmet_geos()
    zmin = min(g.bounds()[0].z for g in G)
    xmid = (min(g.bounds()[0].x for g in G) + max(g.bounds()[1].x for g in G)) / 2
    return make_node("helmet", [g.xf(Matrix.Translation((-xmid, 0, -zmin))) for g in G], (0, 0, 0))

def build_glove():
    """One (right-hand) glove lying palm down."""
    reset_scene(); PIVOT.clear()
    M = Matrix.Rotation(radians(-9), 4, 'Y') @ Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))
    G = [g.xf(M) for g in glove_geos()]
    lo = V((min(g.bounds()[0][a] for g in G) for a in range(3))); hi = V((max(g.bounds()[1][a] for g in G) for a in range(3)))
    T = Matrix.Translation((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z))
    return make_node("glove", [g.xf(T) for g in G], (0, 0, 0))

def build_bucket():
    """White 5-gallon bucket (0.30 m across, 0.37 m tall) heaped with lacrosse balls."""
    reset_scene(); PIVOT.clear()
    G = []
    prof = [(0.0, 0.0), (0.124, 0.0), (0.129, 0.005), (0.1455, 0.300), (0.1515, 0.303), (0.1515, 0.311), (0.1465, 0.314),
            (0.1478, 0.334), (0.1545, 0.337), (0.1545, 0.349), (0.1488, 0.352), (0.1500, 0.370), (0.1455, 0.370),
            (0.1440, 0.330), (0.1425, 0.296), (0.0, 0.296)]
    G.append(lathe(prof, 28, "bucket", sharp=35))
    # wire bail resting against the side, with its plastic grip
    Rb = 0.186; th = math.acos(0.153 / Rb)
    pts = [V((Rb * sin(ph) * cos(th), Rb * cos(ph), 0.343 - Rb * sin(ph) * sin(th))) for ph in [pi * k / 18 for k in range(19)]]
    pts = [V((0, 0.150, 0.343))] + pts + [V((0, -0.150, 0.343))]
    G.append(tube(pts, 0.0028, "metal", n=5, sharp=None))
    mid = pts[10]
    G.append(tube([mid + Y * 0.055, mid + Y * 0.02, mid - Y * 0.02, mid - Y * 0.055], lambda i: 0.0105 if i in (1, 2) else 0.009,
                  "bucket", n=8, sharp=50))
    for s in (1, -1):                                     # bail lugs
        G.append(box((0.03, 0.012, 0.03), (0, s * 0.156, 0.343), "bucket", bev=0.004, segs=1))
    # heap of balls (deterministic pseudo-random jitter and colours)
    rb = 0.0318; d = 2 * rb + 0.001; k = 0
    def rnd(i, j): return (math.sin(i * 12.9898 + j * 78.233) * 43758.5453) % 1.0 - 0.5
    spots = [(0, 0, 0.326)] + [(d * cos(a), d * sin(a), 0.326) for a in [pi / 3 * i for i in range(6)]]
    spots += [(1.732 * d * cos(a), 1.732 * d * sin(a), 0.322) for a in [pi / 3 * i + pi / 6 for i in range(6)]]
    spots += [(0.058 * cos(a), 0.058 * sin(a), 0.378) for a in [pi / 3 * i + pi / 6 for i in range(0, 6, 2)]]
    spots += [(0.095 * cos(a), 0.095 * sin(a), 0.366) for a in [pi / 3 * i + pi / 6 for i in range(1, 6, 2)]]
    spots += [(0.000, 0.004, 0.428)]
    for i, (x, y, z) in enumerate(spots):
        col = "ballYellow" if i % 5 == 2 else ("ballOrange" if i % 7 == 3 else "ballWhite")
        G.append(ball((x + 0.006 * rnd(i, 1), y + 0.006 * rnd(i, 2), z + 0.004 * rnd(i, 3)), rb, col, n=12, m=7))
    return make_node("bucket", G, (0, 0, 0), weighted=False)

def build_bottle():
    """Team squeeze bottle, 0.27 m tall: ribbed grip band and pull-top cap."""
    reset_scene(); PIVOT.clear()
    body = [(0.0, 0.0), (0.033, 0.0), (0.037, 0.004), (0.0375, 0.076), (0.0355, 0.079)]
    z = 0.079
    for k in range(6):
        body += [(0.0358, z + 0.002), (0.0358, z + 0.007), (0.0340, z + 0.009)]; z += 0.010
    body += [(0.0355, z + 0.002), (0.0375, z + 0.005), (0.0375, 0.196), (0.0350, 0.210), (0.0285, 0.224), (0.0250, 0.230)]
    n_grip = (4, 23)
    rings_mat = lambda i, j: "bottleCap" if n_grip[0] <= i < n_grip[1] else "bottle"
    prof = body[1:]
    rings = [[V((r * cos(2 * pi * j / 20), r * sin(2 * pi * j / 20), zz)) for j in range(20)] for r, zz in prof]
    G = [skin(rings, "bottle", cap0=V((0, 0, 0)), cap1='fan', sharp=40, mat_fn=lambda i, j: rings_mat(i + 1, j))]
    cap = [(0.0270, 0.226), (0.0282, 0.229), (0.0282, 0.246), (0.0250, 0.2505), (0.0150, 0.2525), (0.0125, 0.2525),
           (0.0110, 0.262), (0.0135, 0.2635), (0.0135, 0.268), (0.0105, 0.270), (0.0, 0.270)]
    G.append(lathe(cap, 20, "bottleCap", sharp=40, cap0='fan'))
    return make_node("bottle", G, (0, 0, 0), weighted=False)

def build_cone():
    """Orange sport cone, 0.23 m tall, on a square base."""
    reset_scene(); PIVOT.clear()
    G = [box((0.150, 0.150, 0.012), (0, 0, 0.006), "cone", bev=0.004, segs=1)]
    prof = [(0.066, 0.011), (0.060, 0.016), (0.0135, 0.230), (0.0105, 0.230), (0.0125, 0.205), (0.0, 0.205)]
    G.append(lathe(prof, 20, "cone", sharp=40))
    return make_node("cone", G, (0, 0, 0), weighted=False)

def build_disc():
    """Low disc cone: 0.19 m across, 0.05 m tall."""
    reset_scene(); PIVOT.clear()
    prof = [(0.0, 0.0), (0.091, 0.0), (0.095, 0.002), (0.094, 0.005), (0.084, 0.013), (0.062, 0.033), (0.044, 0.045),
            (0.030, 0.050), (0.024, 0.050), (0.024, 0.044), (0.0, 0.044)]
    return make_node("disc", [lathe(prof, 24, "cone", sharp=40)], (0, 0, 0), weighted=False)

def build_rebounder():
    """Bounce-back: tilted 1.2 m x 1.0 m steel frame on a stand, taut net laced in with bungee."""
    reset_scene(); PIVOT.clear()
    G = []; tilt = radians(22); HW = 0.60; HT = 1.00; Z0 = 0.16; T = 0.016
    P = lambda u, v, off=0.0: V((-v * sin(tilt) + off * cos(tilt), u, Z0 + v * cos(tilt) + off * sin(tilt)))
    nrm = V((cos(tilt), 0, sin(tilt)))
    sq = lambda path, **kw: tube(path, T, "metal", section=RECT, sharp=30, **kw)
    frame = [P(-HW, 0), P(HW, 0), P(HW, HT), P(-HW, HT)]
    for a, b in zip(frame, frame[1:] + frame[:1]):
        G.append(sq([a + (a - b).normalized() * T, b + (b - a).normalized() * T], up=nrm))
    for s in (1, -1):                                     # stand: ground skid, front upright, rear brace
        y = s * (HW + 2 * T)
        G.append(sq([V((0.16, y, T)), V((-0.86, y, T))], up=Z))
        G.append(sq([V((0.0, y, T)), P(s * HW, 0) + V((0, s * 2 * T, 0))], up=Y))
        G.append(sq([V((-0.82, y, T)), P(s * HW, 0.80) + V((0, s * 2 * T, 0))], up=Y))
        G.append(sq([P(s * HW, 0.0) + V((0, s * T, 0)), P(s * HW, 0.0) + V((0, s * 3 * T, 0))], up=Z))
        G.append(sq([P(s * HW, 0.80) + V((0, s * T, 0)), P(s * HW, 0.80) + V((0, s * 3 * T, 0))], up=Z))
        for x in (0.16, -0.86):                           # rubber feet
            G.append(box((0.05, 0.042, 0.040), (x, y, 0.020), "rubber", bev=0.006, segs=1))
    G.append(sq([V((-0.84, -(HW + 2 * T), T)), V((-0.84, HW + 2 * T, T))], up=Z))
    # net, inset from the frame, and the bungee lacing around it
    IN = 0.085
    netp = lambda u, v: P(lerp(-HW + IN, HW - IN, u), lerp(IN, HT - IN, v))
    G.append(grid(netp, 6, 5, "net", uv=lambda u, v: (u * (2 * HW - 2 * IN) / 0.25, v * (HT - 2 * IN) / 0.25), orient=nrm))
    edge = []
    per = [(u, 0) for u in [k / 12 for k in range(12)]] + [(1, v) for v in [k / 10 for k in range(10)]] \
        + [(1 - u, 1) for u in [k / 12 for k in range(12)]] + [(0, 1 - v) for v in [k / 10 for k in range(10)]]
    for k, (u, v) in enumerate(per):
        inner = netp(u, v)
        outer = P(lerp(-HW, HW, u), lerp(0, HT, v))
        edge.append(inner if k % 2 == 0 else outer + (inner - outer).normalized() * T)
    G.append(tube(edge, 0.0035, "rubber", n=3, closed=True, sharp=None))
    return make_node("rebounder", G, (0, 0, 0), weighted=False)

def build_bag():
    """Equipment duffel, 0.9 m long (long axis = glTF Z), straps, zipper line, a stick shaft poking out one end."""
    reset_scene(); PIVOT.clear()
    G = []; Lh = 0.45; Wd = 0.17; Ht = 0.30
    def sect(y, sc, n=16):
        sag = 1 - 0.07 * cos(pi * y / (2 * Lh)) ** 2      # the top slumps a little in the middle
        pts = []
        for j in range(n):
            a = 2 * pi * j / n; c, s = cos(a), sin(a)
            x = Wd * sc * sgnpow(c, 0.5)
            z = Ht / 2 + (Ht / 2) * sc * sgnpow(s, 0.5) * (sag if s > 0 else 1.0) - (1 - sc) * 0.02
            pts.append(V((x, y, max(z, 0.0))))
        return pts
    ys = [(-Lh, 0.62), (-Lh + 0.012, 0.86), (-Lh + 0.05, 0.98), (-0.25, 1.0), (0.0, 1.0), (0.25, 1.0), (Lh - 0.05, 0.98),
          (Lh - 0.012, 0.86), (Lh, 0.62)]
    G.append(skin([sect(y, sc) for y, sc in ys], "bagFabric", cap0='fan', cap1='fan', sharp=55))
    top = lambda y: Ht * (1 - 0.07 * cos(pi * y / (2 * Lh)) ** 2 / 2) - (0.0 if abs(y) < Lh - 0.05 else 0.004)
    zp = [V((0, y, top(y) + 0.001)) for y in [lerp(-0.38, 0.38, k / 10) for k in range(11)]]
    G.append(tube(zp, (0.003, 0.009), "bagTrim", section=RECT, up=Z, sharp=30))                 # zipper
    G.append(box((0.006, 0.03, 0.010), (0, -0.37, top(-0.37) + 0.010), "bagTrim", bev=0.002, segs=1))   # zipper pull
    for y in (-0.20, 0.20):                               # webbing straps around the girth, with carry handles
        loop = [p + (p - V((0, y, Ht / 2))).normalized() * 0.003 for p in sect(y, 1.0, 20)]
        loop = [V((p.x, p.y, max(p.z, 0.002))) for p in loop]       # nothing below the ground plane
        G.append(tube(loop, (0.0015, 0.022), "bagTrim", section=RECT, closed=True, sharp=40,
                      up=lambda i, loop=loop, y=y: loop[i] - V((0, y, Ht / 2))))
    for s in (1, -1):
        hp = spline([(s * 0.085, -0.20, top(-0.2) - 0.004), (s * 0.115, -0.15, top(-0.15) + 0.045), (s * 0.135, 0.0, top(0) + 0.070),
                     (s * 0.115, 0.15, top(0.15) + 0.045), (s * 0.085, 0.20, top(0.2) - 0.004)], 4)
        G.append(tube(hp, (0.0025, 0.014), "bagTrim", section=RECT, up=Z, sharp=40))
    G.append(box((0.19, 0.008, 0.15), (0, Lh - 0.004, 0.15), "bagTrim", bev=0.003, segs=1))     # end pocket panel
    # stick shaft poking out of the other end
    R8 = 0.0125 / cos(pi / 8)
    a, b = V((0.03, -0.10, 0.20)), V((0.05, -0.78, 0.245)); ax = (b - a).normalized()
    N1 = (Z - ax * Z.dot(ax)).normalized(); B1 = ax.cross(N1)
    octr = lambda c, r: [c + N1 * (r * cos(pi / 8 + k * pi / 4)) + B1 * (r * sin(pi / 8 + k * pi / 4)) for k in range(8)]
    G.append(skin([octr(a, R8), octr(b, R8)], "shaft", cap1='flat', sharp=30))
    G.append(skin([octr(b - ax * 0.035, R8 + 0.002), octr(b + ax * 0.004, R8 + 0.002)], "bagTrim", cap0='flat', cap1='flat', sharp=30))
    return make_node("bag", G, (0, 0, 0), weighted=False)

def build_ball():
    """Lacrosse ball, 31.8 mm radius, with the faint moulded seam around its equator. Origin at the bottom."""
    reset_scene(); PIVOT.clear()
    r = 0.0318; n = 20; rings = []
    for lat, k in ((-76, 1), (-62, 1), (-48, 1), (-34, 1), (-20, 1), (-7, 1), (-1.6, 1.0), (0, 1.012), (1.6, 1.0), (7, 1),
                   (20, 1), (34, 1), (48, 1), (62, 1), (76, 1)):
        la = radians(lat)
        rings.append([V((r * k * cos(la) * cos(2 * pi * j / n), r * k * cos(la) * sin(2 * pi * j / n), r * k * sin(la))) for j in range(n)])
    g = skin(rings, "ball", cap0=V((0, 0, -r)), cap1=V((0, 0, r)), sharp=None)
    g.xf(Matrix.Translation((0, 0, r * 1.012)) @ Matrix.Rotation(radians(90), 4, 'X') @ Matrix.Rotation(radians(20), 4, 'Y'))
    return make_node("ball", [g], (0, 0, 0), weighted=False)

def build_trophy():
    """Gold cup on a dark wood base with a blank plate on the front (+X), about 0.45 m tall."""
    reset_scene(); PIVOT.clear()
    G = [box((0.170, 0.170, 0.070), (0, 0, 0.035), "woodDark", bev=0.006),
         box((0.125, 0.125, 0.024), (0, 0, 0.082), "woodDark", bev=0.005),
         box((0.003, 0.095, 0.036), (0.0858, 0, 0.036), "plate", bev=0.001, segs=1)]
    prof = [(0.0, 0.094), (0.046, 0.094), (0.048, 0.100), (0.040, 0.106), (0.022, 0.116), (0.012, 0.134), (0.010, 0.166),
            (0.019, 0.176), (0.019, 0.184), (0.010, 0.194), (0.013, 0.214), (0.032, 0.230), (0.058, 0.258), (0.076, 0.305),
            (0.084, 0.370), (0.090, 0.438), (0.094, 0.447), (0.092, 0.452), (0.088, 0.447), (0.081, 0.370), (0.071, 0.305),
            (0.052, 0.262), (0.0, 0.246)]
    G.append(lathe(prof, 24, "gold", sharp=50))
    for s in (1, -1):
        hp = spline([(0, s * 0.084, 0.415), (0, s * 0.120, 0.432), (0, s * 0.150, 0.395), (0, s * 0.128, 0.320),
                     (0, s * 0.092, 0.282), (0, s * 0.058, 0.268)], 3)
        G.append(tube(hp, lambda i: 0.0065 - 0.002 * i / 15, "gold", n=6, sharp=None))
    return make_node("trophy", G, (0, 0, 0), weighted=False)

# =============================================================================================
# export + validation
# =============================================================================================
def export_glb(path):
    """Plain GLB: modifiers applied, +Y up, no Draco / meshopt / textures / animation."""
    kw = dict(filepath=path, export_format='GLB', use_selection=False, export_apply=True, export_yup=True,
              export_texcoords=True, export_normals=True, export_tangents=False, export_materials='EXPORT',
              export_cameras=False, export_lights=False, export_animations=False, export_skins=False,
              export_morph=False, export_draco_mesh_compression_enable=False, export_extras=False,
              export_attributes=False, export_shared_accessors=False)
    props = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in kw.items() if k in props})

def glb_info(path):
    """Parse a GLB: triangles, bounding box (glTF space, rest pose), node transforms, materials."""
    from mathutils import Quaternion
    with open(path, 'rb') as f: data = f.read()
    jlen = struct.unpack_from('<I', data, 12)[0]
    js = json.loads(data[20:20 + jlen]); bin0 = 20 + jlen + 8
    nodes = js.get('nodes', [])
    def local(n):
        M = Matrix.Identity(4)
        if 'matrix' in n:
            m = n['matrix']; return Matrix([m[0::4], m[1::4], m[2::4], m[3::4]])
        if 'translation' in n: M = Matrix.Translation(n['translation'])
        if 'rotation' in n:
            x, y, z, w = n['rotation']; M = M @ Quaternion((w, x, y, z)).to_matrix().to_4x4()
        if 'scale' in n: M = M @ Matrix.Diagonal((*n['scale'], 1))
        return M
    world = {}; parent = {}
    def walk(i, P):
        W = P @ local(nodes[i]); world[i] = W
        for c in nodes[i].get('children', []): parent[c] = i; walk(c, W)
    for r in js['scenes'][js.get('scene', 0)]['nodes']: walk(r, Matrix.Identity(4))
    tris = 0; per = {}; lo = [1e9] * 3; hi = [-1e9] * 3
    for i, n in enumerate(nodes):
        if 'mesh' not in n: continue
        t = 0
        for prim in js['meshes'][n['mesh']]['primitives']:
            acc = js['accessors'][prim['indices']] if 'indices' in prim else js['accessors'][prim['attributes']['POSITION']]
            t += acc['count'] // 3
            pa = js['accessors'][prim['attributes']['POSITION']]; bv = js['bufferViews'][pa['bufferView']]
            off = bin0 + bv.get('byteOffset', 0) + pa.get('byteOffset', 0); stride = bv.get('byteStride', 12)
            for k in range(pa['count']):
                p = world[i] @ V(struct.unpack_from('<3f', data, off + k * stride))
                for a in range(3): lo[a] = min(lo[a], p[a]); hi[a] = max(hi[a], p[a])
        per[n.get('name')] = t; tris += t
    return dict(tris=tris, per=per, size=len(data), lo=lo, hi=hi, json=js, world=world, parent=parent,
                nodes=nodes, materials=[m['name'] for m in js.get('materials', [])],
                ext=js.get('extensionsUsed', []), images=len(js.get('images', [])))

def report(name, path, verbose=False):
    i = glb_info(path)
    print("%-10s %6d tris  %7.1f kB  bbox x[%.3f, %.3f] y[%.3f, %.3f] z[%.3f, %.3f]" % (
        name, i['tris'], i['size'] / 1024, i['lo'][0], i['hi'][0], i['lo'][1], i['hi'][1], i['lo'][2], i['hi'][2]))
    print("           materials: %s%s%s" % (", ".join(i['materials']),
          ("  EXTENSIONS: %s" % i['ext']) if i['ext'] else "", ("  IMAGES: %d" % i['images']) if i['images'] else ""))
    for k, n in enumerate(i['nodes']):
        if verbose or len(i['nodes']) > 1:
            w = i['world'][k].to_translation(); t = n.get('translation', [0, 0, 0]); r = n.get('rotation')
            print("           node %-12s tris %5d  world (%.4f, %.4f, %.4f)  local (%.4f, %.4f, %.4f)%s" % (
                n.get('name'), i['per'].get(n.get('name'), 0), w.x, w.y, w.z, t[0], t[1], t[2],
                ("  rot xyzw (%.4f, %.4f, %.4f, %.4f)" % tuple(r)) if r else ""))
    return i

# =============================================================================================
# previews (Cycles on the CPU, HDRI lighting, neutral ground)
# =============================================================================================
SUN_AZ0 = -36.0         # azimuth of the sun in the unrotated HDRI (degrees, Blender world)

def number_image(text="24"):
    """Block numerals on a transparent background, for the preview of the number patches only."""
    import numpy as np
    W, H = 300, 340
    img = np.zeros((H, W, 4), np.float32)
    SEG = {'0': 'ABCDEF', '1': 'BC', '2': 'ABGED', '3': 'ABGCD', '4': 'FGBC', '5': 'AFGCD', '6': 'AFGECD',
           '7': 'ABC', '8': 'ABCDEFG', '9': 'ABFGCD'}
    dw, dh, gap = 100, 190, 26; t = 28
    x = (W - (len(text) * dw + (len(text) - 1) * gap)) / 2; y0 = (H - dh) / 2 - 8; y1 = y0 + dh; ym = (y0 + y1) / 2
    def rect(xa, ya, xb, yb, col, grow=0):
        img[int(ya - grow):int(yb + grow), int(xa - grow):int(xb + grow)] = col
    for pas, col, grow in ((0, (0.80, 0.55, 0.05, 1), 5), (1, (0.92, 0.92, 0.92, 1), 0)):
        xx = x
        for ch in text:
            xa, xb = xx, xx + dw
            R = {'A': (xa, y1 - t, xb, y1), 'D': (xa, y0, xb, y0 + t), 'G': (xa, ym - t / 2, xb, ym + t / 2),
                 'F': (xa, ym, xa + t, y1), 'B': (xb - t, ym, xb, y1), 'E': (xa, y0, xa + t, ym), 'C': (xb - t, y0, xb, ym)}
            for sgm in SEG[ch]: rect(*R[sgm], col, grow)
            xx += dw + gap
    im = bpy.data.images.new("previewNumber", W, H, alpha=True)
    im.pixels.foreach_set(img.ravel()); im.pack()
    return im

def preview_tweaks():
    """Preview-only shading (never exported): coat / sheen, cloth bump, skin scattering, patterned nets."""
    for m in bpy.data.materials:
        if m.name not in MATDEF or not m.node_tree or m.get("previewed"): continue
        m["previewed"] = True
        nt = m.node_tree; bsdf = nt.nodes.get("Principled BSDF")
        for k, v in MATDEF[m.name][3].items():
            if k in bsdf.inputs: bsdf.inputs[k].default_value = v
        def bump(scale, strength, detail=2.0, dist=0.001):
            tc = nt.nodes.new("ShaderNodeTexCoord"); nz = nt.nodes.new("ShaderNodeTexNoise"); bp = nt.nodes.new("ShaderNodeBump")
            nz.inputs["Scale"].default_value = scale; nz.inputs["Detail"].default_value = detail
            bp.inputs["Strength"].default_value = strength; bp.inputs["Distance"].default_value = dist
            nt.links.new(tc.outputs["Object"], nz.inputs["Vector"]); nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
            nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
        if m.name in ("jersey", "jerseyTrim", "shorts", "socks", "bagFabric", "strap", "tape"):
            bump(900, 0.35)
        elif m.name in ("gloves", "glovesTrim", "pads", "cleats", "bagTrim"):
            bump(500, 0.25)
        elif m.name == "skin":
            bump(300, 0.08)
            for k, v in (("Subsurface Weight", 0.25), ("Subsurface Scale", 0.01)):
                if k in bsdf.inputs: bsdf.inputs[k].default_value = v
        elif m.name == "number":
            tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = number_image()
            tex.extension = 'CLIP'
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
            nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        elif m.name in ("pocket", "net"):
            # procedural diamond / square mesh so thin surfaces read as netting in the previews
            uvn = nt.nodes.new("ShaderNodeUVMap"); sep = nt.nodes.new("ShaderNodeSeparateXYZ")
            nt.links.new(uvn.outputs["UV"], sep.inputs["Vector"])
            def mnode(op, a, b=None, val=None):
                nd = nt.nodes.new("ShaderNodeMath"); nd.operation = op
                for k, src in enumerate((a, b)):
                    if src is None: continue
                    if isinstance(src, (int, float)): nd.inputs[k].default_value = src
                    else: nt.links.new(src, nd.inputs[k])
                return nd.outputs[0]
            if m.name == "pocket":       # diamonds: lines along u+v and u-v
                a = mnode('ADD', sep.outputs["X"], sep.outputs["Y"]); b = mnode('SUBTRACT', sep.outputs["X"], sep.outputs["Y"])
                thick = 0.30
            else:                         # square mesh: 4 cells per UV unit
                a = mnode('MULTIPLY', sep.outputs["X"], 4.0); b = mnode('MULTIPLY', sep.outputs["Y"], 4.0)
                thick = 0.14
            fa = mnode('ABSOLUTE', mnode('SUBTRACT', mnode('FRACT', a), 0.5))
            fb = mnode('ABSOLUTE', mnode('SUBTRACT', mnode('FRACT', b), 0.5))
            line = mnode('MAXIMUM', mnode('GREATER_THAN', fa, 0.5 - thick / 2), mnode('GREATER_THAN', fb, 0.5 - thick / 2))
            nt.links.new(line, bsdf.inputs["Alpha"])

def setup_render(samples=56):
    sc = bpy.context.scene
    preview_tweaks()
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'; sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.02
    sc.cycles.use_denoising = True
    try: sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception: pass
    sc.cycles.max_bounces = 6; sc.cycles.diffuse_bounces = 2; sc.cycles.glossy_bounces = 3
    sc.cycles.transparent_max_bounces = 8
    sc.render.threads_mode = 'FIXED'; sc.render.threads = 4
    sc.render.image_settings.file_format = 'PNG'
    sc.view_settings.view_transform = 'AgX'
    try: sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception: pass
    sc.view_settings.exposure = 0.35
    # world: the HDRI lights the scene; the camera sees a soft neutral backdrop instead
    w = bpy.data.worlds.new("preview"); sc.world = w
    w.use_nodes = True
    nt = w.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld"); bg = nt.nodes.new("ShaderNodeBackground")
    bg2 = nt.nodes.new("ShaderNodeBackground"); mix = nt.nodes.new("ShaderNodeMixShader")
    lp = nt.nodes.new("ShaderNodeLightPath"); env = nt.nodes.new("ShaderNodeTexEnvironment")
    mp = nt.nodes.new("ShaderNodeMapping"); mp.name = "sunTurn"; tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"]); nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
    bg.inputs["Strength"].default_value = 1.0
    if os.path.exists(HDRI):
        env.image = bpy.data.images.load(HDRI)
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    else:                                                # no HDRI: plain overcast sky so the script still runs
        print("  (HDRI not found: %s, using a flat sky)" % HDRI)
        bg.inputs["Color"].default_value = (0.75, 0.80, 0.90, 1)
    bg2.inputs["Color"].default_value = (0.42, 0.44, 0.46, 1); bg2.inputs["Strength"].default_value = 1.0
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg.outputs[0], mix.inputs[1]); nt.links.new(bg2.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    # neutral ground
    gm = bpy.data.materials.new("previewGround"); gm.use_nodes = True
    b = gm.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.34, 0.35, 0.36, 1); b.inputs["Roughness"].default_value = 0.85
    me = bpy.data.meshes.new("previewGround"); bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=80.0); bm.to_mesh(me); bm.free()
    me.materials.append(gm)
    gr = bpy.data.objects.new("previewGround", me); sc.collection.objects.link(gr)
    cam = bpy.data.objects.new("previewCam", bpy.data.cameras.new("previewCam")); sc.collection.objects.link(cam)
    sc.camera = cam
    return cam

def shoot(cam, path, eye, target, lens=70, res=(960, 540), sun=50.0):
    """Render one still. The HDRI is turned so its sun sits `sun` degrees to the left of the camera."""
    sc = bpy.context.scene
    eye, target = V(eye), V(target)
    cam.location = eye
    cam.rotation_euler = (target - eye).to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = lens; cam.data.clip_start = 0.02
    cam_az = degrees(atan2(eye.y - target.y, eye.x - target.x))
    sc.world.node_tree.nodes["sunTurn"].inputs["Rotation"].default_value = (0, 0, radians(SUN_AZ0 - (cam_az + sun)))
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = path
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print("  rendered %s (%.0f s)" % (os.path.basename(path), time.time() - t))

def orbit(lo, hi, az, el, lens, res, fill=0.85):
    """Camera position looking at the bbox centre from azimuth az / elevation el (degrees), framing the box."""
    lo, hi = V(lo), V(hi)
    c = (lo + hi) / 2
    d = V((cos(radians(el)) * cos(radians(az)), cos(radians(el)) * sin(radians(az)), sin(radians(el))))
    fwd = -d; right = fwd.cross(Z).normalized(); up = right.cross(fwd)
    hw = hh = 0.0
    for k in range(8):                                   # project the box corners on the camera axes
        p = V((hi.x if k & 1 else lo.x, hi.y if k & 2 else lo.y, hi.z if k & 4 else lo.z)) - c
        hw = max(hw, abs(p.dot(right))); hh = max(hh, abs(p.dot(up)))
    aspect = res[0] / res[1]
    tan_h = (18.0 / lens) if aspect >= 1 else (18.0 * aspect / lens)
    tan_v = tan_h / aspect
    dist = max(hw / tan_h, hh / tan_v) / fill + (hi - lo).length * 0.5
    return c + d * dist, c

def scene_bounds():
    lo = V((1e9,) * 3); hi = V((-1e9,) * 3)
    dg = bpy.context.evaluated_depsgraph_get()
    for ob in bpy.context.scene.objects:
        if ob.type != 'MESH' or ob.name.startswith("preview"): continue
        for c in ob.bound_box:
            p = ob.evaluated_get(dg).matrix_world @ V(c)
            for a in range(3): lo[a] = min(lo[a], p[a]); hi[a] = max(hi[a], p[a])
    return lo, hi

def preview_player(out, samples, dev=False):
    cam = setup_render(samples)
    lo, hi = scene_bounds()
    P = lambda n: os.path.join(out, "preview", n)
    if dev == "pose":
        return preview_pose(cam, out, True)
    if dev:
        eye, tgt = orbit(lo, hi, -32, 8, 85, (720, 960), 0.9)
        shoot(cam, P("dev_player.png"), eye, tgt, 85, (540, 720))
        shoot(cam, P("dev_head.png"), V((0.80, -0.55, 1.76)), V((0.02, 0, 1.68)), 85, (640, 480))
        shoot(cam, P("dev_head_side.png"), V((0.05, -1.0, 1.70)), V((0.02, 0, 1.68)), 85, (640, 480), sun=30)
        return
    eye, tgt = orbit(lo, hi, -32, 8, 85, (960, 540), 0.9)
    shoot(cam, P("player_front34.png"), eye, tgt, 85, (960, 540))
    eye, tgt = orbit(lo, hi, 148, 8, 85, (960, 540), 0.9)
    shoot(cam, P("player_back34.png"), eye, tgt, 85, (960, 540))
    eye, tgt = orbit(lo, hi, -28, 6, 85, (720, 960), 0.9)
    shoot(cam, P("player_portrait.png"), eye, tgt, 85, (720, 960))
    apply_pose(SEATED)                                   # joint stress test
    lo, hi = scene_bounds()
    eye, tgt = orbit(lo, hi, -55, 12, 70, (960, 540), 0.9)
    shoot(cam, P("player_seated.png"), eye, tgt, 70, (960, 540))
    preview_pose(cam, out)

def preview_pose(cam, out, dev=False):
    """Posed test: athletic stance, both hands on the stick (parented to gripR)."""
    P = lambda n: os.path.join(out, "preview", n)
    apply_pose(POSE)
    add_stick(bpy.data.objects["gripR"], (0, 0, -STICK_GRIP))
    preview_tweaks()
    bpy.context.view_layer.update()
    lo, hi = scene_bounds()
    if dev:
        eye, tgt = orbit(lo, hi, -30, 6, 85, (720, 960), 0.9)
        shoot(cam, P("dev_pose.png"), eye, tgt, 85, (540, 720))
        eye, tgt = orbit(lo, hi, 60, 10, 85, (720, 960), 0.9)
        shoot(cam, P("dev_pose2.png"), eye, tgt, 85, (540, 720))
        return
    eye, tgt = orbit(lo, hi, -30, 6, 85, (960, 540), 0.92)
    shoot(cam, P("player_pose.png"), eye, tgt, 85, (960, 540))
    eye, tgt = orbit(lo, hi, -18, 5, 85, (720, 960), 0.92)
    shoot(cam, P("player_pose_portrait.png"), eye, tgt, 85, (720, 960))

def preview_stick(out, samples, dev=False):
    cam = setup_render(samples)
    stick = bpy.data.objects["stick"]
    # hero angle: shaft across the frame, tipped up a little, pocket toward the camera
    stick.rotation_euler = (radians(-75), 0, radians(-60)); stick.location = (0, 0, 0.02)
    bpy.context.view_layer.update()
    lo, hi = scene_bounds()
    P = lambda n: os.path.join(out, "preview", n)
    eye, tgt = orbit(lo, hi, -60, 22, 70, (960, 540), 0.92)
    shoot(cam, P("stick.png"), eye, tgt, 70, (960, 540))
    head = stick.matrix_world @ V((0, 0, 0.90))
    shoot(cam, P("stick_head.png"), head + V((0.30, -0.42, 0.30)), head, 70, (960, 540))
    if not dev:
        shoot(cam, P("stick_head_back.png"), head + V((-0.28, 0.40, 0.22)), head, 70, (960, 540), sun=20)

# asset: (azimuth, elevation, lens) of the preview camera
PROP_VIEW = {"goal": (-36, 12, 50), "helmet": (-38, 12, 85), "glove": (-50, 28, 85), "bucket": (-40, 22, 85),
             "bottle": (-40, 14, 85), "cone": (-40, 16, 85), "disc": (-40, 24, 85), "rebounder": (-38, 12, 50),
             "bag": (-35, 20, 70), "ball": (-40, 18, 85), "trophy": (-28, 10, 85)}

def preview_prop(name):
    def run(out, samples, dev=False):
        cam = setup_render(samples)
        lo, hi = scene_bounds()
        az, el, lens = PROP_VIEW[name]
        eye, tgt = orbit(lo, hi, az, el, lens, (960, 540), 0.80)
        shoot(cam, os.path.join(out, "preview", name + ".png"), eye, tgt, lens, (960, 540))
    return run

# =============================================================================================
# main
# =============================================================================================
BUILDERS = {"player": build_player, "stick": build_stick, "goal": build_goal, "helmet": build_helmet,
            "glove": build_glove, "bucket": build_bucket, "bottle": build_bottle, "cone": build_cone, "disc": build_disc,
            "rebounder": build_rebounder, "bag": build_bag, "ball": build_ball, "trophy": build_trophy}
PREVIEWS = {"player": preview_player, "stick": preview_stick}
PREVIEWS.update({k: preview_prop(k) for k in PROP_VIEW})

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=OUT_DEFAULT, help="output directory for the GLBs (previews go in <out>/preview)")
    ap.add_argument("--only", default="", help="comma separated subset, e.g. player,stick,goal")
    ap.add_argument("--preview", action="store_true", help="also render Cycles previews")
    ap.add_argument("--samples", type=int, default=56)
    ap.add_argument("--hdri", default=HDRI, help="equirectangular .hdr used to light the previews")
    ap.add_argument("--dev", nargs="?", const=True, default=False, help="development close-ups instead of the full preview set")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
    globals()["HDRI"] = args.hdri
    os.makedirs(os.path.join(args.out, "preview"), exist_ok=True)
    only = [s for s in args.only.split(",") if s]
    for name, fn in BUILDERS.items():
        if only and name not in only: continue
        fn()
        path = os.path.join(args.out, name + ".glb")
        export_glb(path)
        report(name, path)
        if args.preview and name in PREVIEWS:
            PREVIEWS[name](args.out, args.samples, args.dev)

if __name__ == "__main__":
    main()
