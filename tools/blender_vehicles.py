#!/usr/bin/env python3
"""
LaxFoo Racing - vehicle asset builder (Blender / bpy, headless).

Builds twelve recognisable 4WD SUVs procedurally and exports one plain GLB per
vehicle (no Draco, no meshopt, no textures).

    python3 tools/blender_vehicles.py                      # all twelve
    python3 tools/blender_vehicles.py --only bronco96,willys
    python3 tools/blender_vehicles.py --out some/dir --preview
    python3 tools/blender_vehicles.py --no-ao              # leave out the vertex-colour AO
    python3 tools/blender_vehicles.py --preview --debug-normals   # back faces show up magenta

HOW A VEHICLE IS MADE
---------------------
1. `Body` lofts a sheet-metal shell from a handful of side-view / plan-view
   curves (roof+hood line, belt line, rocker line, half width) through a fixed
   cross-section recipe: rocker radius, barrelled body side, shoulder, belt
   shelf, tumble-home greenhouse, roof-edge radius and a crowned top.
2. Boolean cutters open the wheel arches, windows and roof hatch.  The pieces
   the cutters remove are kept as conforming patches: window glass (with a
   rubber seal ring), light lenses, grille recesses and thin dark shut lines for
   doors / bonnet / tailgate.
3. The shell is given real thickness (inner skin + returns on every opening) so
   pillars, window frames, arch lips and the hatch are not paper thin and the
   cabin is hollow.
4. A per-vehicle `design_*` function adds what makes that model recognisable
   (face, lamps, bumpers, flares, racks, spare ...); shared helpers add the
   chassis, interior, mirrors, wipers and so on.
5. Wheels are built once per vehicle (tyre with tread lugs, rim, lug nuts,
   brake disc) and the four wheel nodes share that mesh.
6. Finishing: triangulate, box-project UVs (1 unit per metre), sharp edges +
   weighted normals, the outer skin takes its normals from the uncut loft, and
   ambient occlusion is ray-cast into a vertex colour (COLOR_0) on the body.

EXPORT CONTRACT (glTF, +Y up, metres)
-------------------------------------
nose toward +X, car centred between the axles on X=0 and on Z=0, tyres on Y=0.
  rig                      root node
    body                   all static geometry, one primitive per material
    wheel_frontLeft/...    origin at wheel centre, axle along glTF Z, no rotation
    mount                  empty: where a standing player's feet go
    lampFL lampFR lampRL lampRR exhaust   empties
Left is the driver's left when looking forward: Blender +Y, i.e. glTF -Z.
Materials: paint paint2 trim chrome glass tire rim lightFront lightRear
lightAmber interior grille canvas plate under (+ stripeA/B/C on runner85).
The body carries COLOR_0 = baked ambient occlusion (linear grey, multiply it
into the base colour; three.js does so by itself).  The wheels have none.
A report.json with triangle counts, bounds and mount positions is written
next to the GLBs.
"""
import bpy, bmesh, math, os, sys, argparse, time
from contextlib import contextmanager
import numpy as np
from mathutils import Vector, Matrix, Euler
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc

HDRI = "/tmp/claude-0/s/772304682528/scratchpad/ph/hdri/suburban_garden_1k.hdr"
DEFAULT_OUT = "/tmp/claude-0/s/772304682528/scratchpad/out/vehicles"

# =============================================================================
# materials
# =============================================================================
MAT_ORDER = ["paint", "paint2", "trim", "chrome", "glass", "tire", "rim", "lightFront", "lightRear",
             "lightAmber", "interior", "grille", "canvas", "plate", "under", "stripeA", "stripeB", "stripeC"]
MI = {n: i for i, n in enumerate(MAT_ORDER)}
MATS = {}

# name: (base colour, metallic, roughness, extras)
MAT_DEFAULTS = {
    "paint":      ((0.45, 0.03, 0.03), 0.00, 0.32, dict(coat=1.0, coat_rough=0.04)),
    "paint2":     ((0.86, 0.86, 0.83), 0.00, 0.38, dict(coat=0.7, coat_rough=0.08)),
    "trim":       ((0.025, 0.025, 0.028), 0.00, 0.62, {}),
    "chrome":     ((0.86, 0.87, 0.88), 1.00, 0.09, {}),
    "glass":      ((0.03, 0.05, 0.055), 0.00, 0.04, dict(alpha=0.42, ior=1.5)),
    "tire":       ((0.022, 0.022, 0.024), 0.00, 0.88, {}),
    "rim":        ((0.72, 0.73, 0.74), 0.90, 0.30, {}),
    "lightFront": ((0.93, 0.93, 0.90), 0.00, 0.10, dict(emission=(1.0, 0.96, 0.86), emit=0.6, coat=1.0)),
    "lightRear":  ((0.55, 0.02, 0.02), 0.00, 0.14, dict(emission=(0.8, 0.03, 0.02), emit=0.45, coat=1.0)),
    "lightAmber": ((0.90, 0.36, 0.03), 0.00, 0.14, dict(emission=(1.0, 0.42, 0.03), emit=0.35, coat=1.0)),
    "interior":   ((0.17, 0.16, 0.15), 0.00, 0.80, {}),
    "grille":     ((0.02, 0.02, 0.022), 0.20, 0.50, {}),
    "canvas":     ((0.30, 0.25, 0.17), 0.00, 0.92, dict(sheen=0.5)),
    "plate":      ((0.82, 0.82, 0.78), 0.00, 0.45, {}),
    "under":      ((0.035, 0.035, 0.037), 0.10, 0.80, {}),
    "stripeA":    ((0.86, 0.50, 0.05), 0.00, 0.40, dict(coat=0.6)),
    "stripeB":    ((0.80, 0.22, 0.04), 0.00, 0.40, dict(coat=0.6)),
    "stripeC":    ((0.52, 0.07, 0.04), 0.00, 0.40, dict(coat=0.6)),
}


def make_materials(overrides):
    """Create the Principled materials for one vehicle.
    `overrides`: name -> colour, or (colour, metallic, roughness[, extras such as dict(coat=0.0)])."""
    MATS.clear()
    for name in MAT_ORDER:
        col, metal, rough, ex = MAT_DEFAULTS[name]
        ov = overrides.get(name)
        if ov is not None:
            if len(ov) == 3 and not isinstance(ov[0], (tuple, list)):
                col = ov
            else:
                col, metal, rough = ov[0], ov[1], ov[2]
                if len(ov) > 3:
                    ex = dict(ex, **ov[3])
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes.get("Principled BSDF")
        b.inputs["Base Color"].default_value = (*col, 1.0)
        b.inputs["Metallic"].default_value = metal
        b.inputs["Roughness"].default_value = rough
        b.inputs["Coat Weight"].default_value = ex.get("coat", 0.0)
        b.inputs["Coat Roughness"].default_value = ex.get("coat_rough", 0.05)
        b.inputs["Sheen Weight"].default_value = ex.get("sheen", 0.0)
        b.inputs["IOR"].default_value = ex.get("ior", 1.45)
        if "emission" in ex:
            b.inputs["Emission Color"].default_value = (*ex["emission"], 1.0)
            b.inputs["Emission Strength"].default_value = ex["emit"]
        if "alpha" in ex:
            b.inputs["Alpha"].default_value = ex["alpha"]
            m.surface_render_method = 'BLENDED'
            m.blend_method = 'BLEND'
        m.use_backface_culling = True          # exported as single sided
        MATS[name] = m
    return MATS


# =============================================================================
# small maths helpers
# =============================================================================
def lerp(a, b, t):
    return a + (b - a) * t


def smooth01(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def interp(pts, x):
    """Piecewise linear lookup in [(x, v), ...] (or a bare number)."""
    if isinstance(pts, (int, float)):
        return float(pts)
    return float(np.interp(x, [p[0] for p in pts], [p[1] for p in pts]))


def conic(P0, C, P1, r, n, dmin=0.0, frac=0.48):
    """Round the corner C of the 2D polyline P0-C-P1 with radius r.
    Returns n+1 points on an exact circular arc (rational quadratic Bezier).
    `dmin` keeps the samples apart even when the polyline is straight."""
    ax, ay = C[0] - P0[0], C[1] - P0[1]
    bx, by = P1[0] - C[0], P1[1] - C[1]
    la, lb = math.hypot(ax, ay), math.hypot(bx, by)
    ax, ay, bx, by = ax / la, ay / la, bx / lb, by / lb
    phi = math.acos(max(-1.0, min(1.0, ax * bx + ay * by)))
    d = r * math.tan(phi / 2) if phi < math.pi - 1e-3 else frac * min(la, lb)
    d = min(max(d, dmin), frac * la, frac * lb)
    A = (C[0] - ax * d, C[1] - ay * d)
    B = (C[0] + bx * d, C[1] + by * d)
    w = math.cos(phi / 2)
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c = (1 - t) ** 2, 2 * t * (1 - t) * w, t * t
        s = a + b + c
        out.append(((a * A[0] + b * C[0] + c * B[0]) / s, (a * A[1] + b * C[1] + c * B[1]) / s))
    return out


def _rad(radii, i):
    return radii[i] if isinstance(radii, (list, tuple)) else radii


def fillet_open(pts, radii, n=3):
    """Open 2D polyline with its interior corners rounded."""
    out = [tuple(pts[0])]
    for i in range(1, len(pts) - 1):
        r = _rad(radii, i)
        out += [tuple(pts[i])] if r <= 1e-6 else conic(pts[i - 1], pts[i], pts[i + 1], r, n)
    out.append(tuple(pts[-1]))
    return out


def fillet_closed(pts, radii, n=3):
    """Closed 2D polygon with rounded corners."""
    N = len(pts)
    out = []
    for i in range(N):
        r = _rad(radii, i)
        out += [tuple(pts[i])] if r <= 1e-6 else conic(pts[i - 1], pts[i], pts[(i + 1) % N], r, n)
    return out


def fillet3d(pts, r, n=3):
    """Open 3D polyline with rounded corners (used for tubes: roll bars, rails ...)."""
    pts = [Vector(p) for p in pts]
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b = pts[i] - pts[i - 1], pts[i + 1] - pts[i]
        la, lb = a.length, b.length
        a, b = a / la, b / lb
        phi = a.angle(b)
        ri = _rad(r, i)
        if phi < 1e-3 or ri <= 0:
            out.append(pts[i])
            continue
        d = min(ri * math.tan(phi / 2), 0.48 * la, 0.48 * lb)
        A, B, w = pts[i] - a * d, pts[i] + b * d, math.cos(phi / 2)
        for k in range(n + 1):
            t = k / n
            c0, c1, c2 = (1 - t) ** 2, 2 * t * (1 - t) * w, t * t
            out.append((A * c0 + pts[i] * c1 + B * c2) / (c0 + c1 + c2))
    out.append(pts[-1])
    return out


def rect(x0, z0, x1, z1):
    """Counter-clockwise rectangle as a point list."""
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


def map2d(plane, u, v, a):
    """Lift a 2D point into 3D: 'XZ' side view, 'YZ' front/rear view, 'XY' plan view."""
    if plane == 'XZ':
        return (u, a, v)
    if plane == 'YZ':
        return (a, u, v)
    return (u, v, a)


_HAND = {'XY': 1.0, 'XZ': -1.0, 'YZ': 1.0}       # is (u, v, extrusion axis) right handed?
X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
AXES = {'X': (X, Y, Z), 'Y': (Y, Z, X), 'Z': (Z, X, Y), '-X': (-X, Y, -Z), '-Y': (-Y, Z, -X), '-Z': (-Z, X, -Y)}


def inset2d(poly, d):
    """Convex polygon shrunk by d (clipped against each edge moved inward).  Used for lamp rims and
    grille frames: an inset operator on the cut-up skin faces would fold over at thin slivers."""
    pts = list(poly)
    if sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1])) < 0:
        pts.reverse()
    out = list(pts)
    for (px, py), (qx, qy) in zip(pts, pts[1:] + pts[:1]):
        l = math.hypot(qx - px, qy - py)
        if l < 1e-9:
            continue
        nx, ny = -(qy - py) / l, (qx - px) / l          # inward normal of a counter-clockwise polygon
        ox, oy = px + nx * d, py + ny * d
        res = []
        for (ax, ay), (bx, by) in zip(out, out[1:] + out[:1]):
            da, db = (ax - ox) * nx + (ay - oy) * ny, (bx - ox) * nx + (by - oy) * ny
            if da >= 0:
                res.append((ax, ay))
            if (da >= 0) != (db >= 0):
                f = da / (da - db)
                res.append((ax + (bx - ax) * f, ay + (by - ay) * f))
        out = res
        if len(out) < 3:
            return []
    clean = []
    for q in out:
        if not clean or math.hypot(q[0] - clean[-1][0], q[1] - clean[-1][1]) > 1e-5:
            clean.append(q)
    if len(clean) > 1 and math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) < 1e-5:
        clean.pop()
    return clean if len(clean) >= 3 else []


def rot(rx=0.0, ry=0.0, rz=0.0):
    """Rotation matrix from Euler angles in degrees."""
    return Euler((math.radians(rx), math.radians(ry), math.radians(rz))).to_matrix().to_4x4()


# =============================================================================
# Geo: accumulates geometry (one bmesh, a material index on every face)
# =============================================================================
class Geo:
    def __init__(self):
        self.bm = bmesh.new()
        self.flag = self.bm.faces.layers.int.new("flag")   # 1 = body shell skin (gets reference normals), 2 = has UVs
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.M = None

    # --- bookkeeping ---------------------------------------------------------
    def v(self, co):
        co = Vector(co)
        return self.bm.verts.new(self.M @ co if self.M is not None else co)

    def face(self, vs, mat, smooth=True):
        try:
            f = self.bm.faces.new(vs)
        except ValueError:
            return None
        f.material_index = MI[mat]
        f.smooth = smooth
        return f

    @contextmanager
    def xform(self, M):
        old = self.M
        self.M = M if old is None else old @ M
        try:
            yield
        finally:
            self.M = old

    def mark(self):
        return (len(self.bm.faces), len(self.bm.verts))

    def since(self, mark):
        self.bm.faces.ensure_lookup_table()
        self.bm.verts.ensure_lookup_table()
        return self.bm.faces[mark[0]:], self.bm.verts[mark[1]:]

    def mirror(self, mark):
        """Duplicate everything added since `mark` to the other side of the car (y -> -y)."""
        faces, verts = self.since(mark)
        vmap = {v: self.bm.verts.new((v.co.x, -v.co.y, v.co.z)) for v in verts}
        for f in faces:
            nf = self.bm.faces.new([vmap[v] for v in reversed(f.verts)])
            nf.material_index, nf.smooth, nf[self.flag] = f.material_index, f.smooth, f[self.flag]
            for lo, ln in zip(reversed(f.loops), nf.loops):
                ln[self.uv].uv = lo[self.uv].uv

    def poly(self, pts, mat, facing=None, smooth=False):
        """Single n-gon; flipped if needed so its normal agrees with `facing`."""
        vs = [self.v(p) for p in pts]
        f = self.face(vs, mat, smooth)
        if f and facing is not None:
            f.normal_update()
            if f.normal.dot(Vector(facing)) < 0:
                f.normal_flip()
        return f

    def add_bm(self, src, mat=None, M=None, smooth=True, flag=0, free=True):
        """Copy a temporary bmesh in (optionally transformed, optionally one material).
        flag=None keeps the per-face flags of the source."""
        sfl = src.faces.layers.int.get("flag")
        if M is not None and self.M is not None:
            M = self.M @ M
        elif M is None:
            M = self.M
        vmap = {v: self.bm.verts.new(M @ v.co if M is not None else v.co) for v in src.verts}
        suv = src.loops.layers.uv.active
        for f in src.faces:
            try:
                nf = self.bm.faces.new([vmap[v] for v in f.verts])
            except ValueError:
                continue
            nf.material_index = MI[mat] if mat else f.material_index
            nf.smooth = smooth if flag is not None else f.smooth
            nf[self.flag] = flag if flag is not None else (f[sfl] if sfl else 0)
            if suv:
                for lo, ln in zip(f.loops, nf.loops):
                    ln[self.uv].uv = lo[suv].uv
        if free:
            src.free()

    def add_mesh(self, me, **kw):
        t = bmesh.new()
        t.from_mesh(me)
        self.add_bm(t, **kw)

    # --- primitives ----------------------------------------------------------
    def box(self, size, loc, mat, R=None, bev=0.0, segs=1, smooth=True):
        """Box, optionally with every edge bevelled (segs=1: chamfer, 2+: rounded)."""
        t = bmesh.new()
        bmesh.ops.create_cube(t, size=1.0)
        bmesh.ops.scale(t, vec=Vector(size), verts=t.verts)
        if bev > 0:
            bmesh.ops.bevel(t, geom=t.edges[:], offset=min(bev, min(size) * 0.45), segments=segs,
                            profile=0.5, affect='EDGES', clamp_overlap=True)
        M = Matrix.Translation(Vector(loc))
        if R is not None:
            M = M @ R
        self.add_bm(t, mat, M, smooth=smooth)

    def lathe(self, prof, mat, loc=(0, 0, 0), axis='Y', segs=24, smooth=True):
        """Revolve the (radius, height) profile about `axis`.  Walk the profile counter-clockwise
        around the solid (radius to the right, height up) and the normals point outward."""
        a, e1, e2 = AXES[axis]
        loc = Vector(loc)
        rows = []
        for r, h in prof:
            if r < 1e-6:
                rows.append([self.v(loc + a * h)] * segs)
            else:
                rows.append([self.v(loc + a * h + (e1 * math.cos(2 * math.pi * i / segs)
                                                   + e2 * math.sin(2 * math.pi * i / segs)) * r) for i in range(segs)])
        for j in range(len(prof) - 1):
            for i in range(segs):
                vs = []
                for q in (rows[j][i], rows[j][(i + 1) % segs], rows[j + 1][(i + 1) % segs], rows[j + 1][i]):
                    if q not in vs:
                        vs.append(q)
                if len(vs) >= 3:
                    self.face(vs, mat, smooth)

    def sweep(self, path, prof, mat, up=(0, 0, 1), ups=None, closed_path=False, closed_prof=True,
              caps=True, transport=False, smooth=True):
        """Sweep a 2D profile (u, v) along a 3D path.  v runs along `up` (made perpendicular to
        the path), u along up x tangent.  A counter-clockwise closed profile gives outward
        normals; an open profile faces the right-hand side of its direction of travel."""
        path = [Vector(p) for p in path]
        n, m = len(path), len(prof)
        rows, prev = [], None
        for i, p in enumerate(path):
            t = (path[(i + 1) % n] - path[i - 1]) if closed_path else (path[min(i + 1, n - 1)] - path[max(i - 1, 0)])
            t.normalize()
            u = prev if (transport and prev is not None) else Vector(ups[i] if ups else up)
            n2 = u - t * u.dot(t)
            if n2.length < 1e-6:
                n2 = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
                n2 = n2 - t * n2.dot(t)
            n2.normalize()
            n1 = n2.cross(t)
            prev = n2
            rows.append([self.v(p + n1 * a + n2 * b) for a, b in prof])
        for i in range(n if closed_path else n - 1):
            r0, r1 = rows[i], rows[(i + 1) % n]
            for j in range(m if closed_prof else m - 1):
                self.face((r0[j], r0[(j + 1) % m], r1[(j + 1) % m], r1[j]), mat, smooth)
        if caps and closed_prof and not closed_path:
            self.face(list(reversed(rows[0])), mat, False)
            self.face(rows[-1], mat, False)

    def tube(self, path, r, mat, sides=6, fillet=0.0, caps=True, closed=False):
        """Round tube along a 3D polyline (corners optionally filleted)."""
        if fillet > 0 and len(path) > 2:
            path = fillet3d(path, fillet)
        prof = [(r * math.cos(2 * math.pi * i / sides), r * math.sin(2 * math.pi * i / sides)) for i in range(sides)]
        p0, p1 = Vector(path[0]), Vector(path[1])
        up = Vector((0, 0, 1)) if abs((p1 - p0).normalized().z) < 0.9 else Vector((0, 1, 0))
        self.sweep(path, prof, mat, up=up, transport=True, caps=caps, closed_path=closed)

    def prism(self, outline, plane, a0, a1, mat, cap0=True, cap1=True, smooth=False):
        """Extrude a 2D outline between a0 and a1 along the axis perpendicular to `plane`."""
        area = sum(outline[i - 1][0] * outline[i][1] - outline[i][0] * outline[i - 1][1] for i in range(len(outline)))
        if area * _HAND[plane] * (a1 - a0) < 0:
            outline = list(reversed(outline))
        r0 = [self.v(map2d(plane, u, v, a0)) for u, v in outline]
        r1 = [self.v(map2d(plane, u, v, a1)) for u, v in outline]
        m = len(outline)
        for j in range(m):
            self.face((r0[j], r0[(j + 1) % m], r1[(j + 1) % m], r1[j]), mat, smooth)
        if cap0:
            self.face(list(reversed(r0)), mat, False)
        if cap1:
            self.face(r1, mat, False)

    def ball(self, r, loc, mat, segs=10, rings=5, squash=(1, 1, 1)):
        prof = [(r * math.sin(math.pi * j / rings), -r * math.cos(math.pi * j / rings)) for j in range(rings + 1)]
        prof[0], prof[-1] = (0, -r), (0, r)
        with self.xform(Matrix.Translation(Vector(loc)) @ Matrix.Diagonal((*squash, 1.0))):
            self.lathe(prof, mat, segs=segs, axis='Z')


CUT = len(MAT_ORDER)          # material index reserved for cutter faces while booleans run


def ensure_material_index(me):
    """A mesh whose faces all use slot 0 carries no material_index attribute, and the boolean modifier
    then drops the cutter's indices too (so the CUT faces could not be told apart).  Always keep one."""
    if "material_index" not in me.attributes:
        me.attributes.new("material_index", 'INT', 'FACE')


def mesh_from_bm(bm, name="tmp", free=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    if free:
        bm.free()
    ensure_material_index(me)
    for n in MAT_ORDER:
        me.materials.append(MATS[n])
    me.materials.append(MATS[MAT_ORDER[0]])            # slot CUT
    return me


def boolean(me_a, me_b, op, use_self=False):
    """Exact boolean of two mesh datablocks -> new mesh datablock.  me_a is the (open) body
    skin; only pieces of me_a survive - faces contributed by the cutter are dropped."""
    col = bpy.context.scene.collection
    oa, ob = bpy.data.objects.new("bool_a", me_a), bpy.data.objects.new("bool_b", me_b)
    col.objects.link(oa)
    col.objects.link(ob)
    m = oa.modifiers.new("b", 'BOOLEAN')
    m.operation, m.object, m.solver, m.use_self, m.material_mode = op, ob, 'EXACT', use_self, 'INDEX'
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    res = bpy.data.meshes.new_from_object(oa.evaluated_get(dg))
    bpy.data.objects.remove(oa)
    bpy.data.objects.remove(ob)
    t = bmesh.new()
    t.from_mesh(res)
    junk = [f for f in t.faces if f.material_index == CUT]
    if junk:
        bmesh.ops.delete(t, geom=junk, context='FACES')
    t.to_mesh(res)
    t.free()
    ensure_material_index(res)
    return res


def cutter_mesh(prisms=(), sweeps=()):
    """Closed cutter volume(s): prisms = [(plane, outline, a0, a1)], sweeps = [(path, up, width, v0, v1, closed)]."""
    g = Geo()
    for plane, outline, a0, a1 in prisms:
        g.prism(outline, plane, a0, a1, "trim")
    for path, up, w, v0, v1, closed in sweeps:
        g.sweep(path, [(-w / 2, v0), (w / 2, v0), (w / 2, v1), (-w / 2, v1)], "trim", up=up, closed_path=closed)
    bmesh.ops.recalc_face_normals(g.bm, faces=g.bm.faces[:])
    for f in g.bm.faces:
        f.material_index = CUT
    return mesh_from_bm(g.bm, "cutter")


# =============================================================================
# Body: the lofted sheet-metal shell
# =============================================================================
# Half cross-section sample layout (index 0 at the rocker lip, 16 on the centre line):
#   0 lip | 1-3 rocker radius | 4-5 body side | 6-8 shoulder | 9 belt shelf corner |
#   10-13 roof / bonnet edge radius | 14-15 top | 16 centre
SEG = ['lip', 'rocker', 'rocker', 'side', 'side', 'side', 'shoulder', 'shoulder',
       'shelf', 'green', 'edge', 'edge', 'edge', 'top', 'top', 'top']
K = 16
K_SHELF, K_EDGE0, K_EDGE1 = 9, 10, 13
H0 = 0.10          # height of the band that stands in for the greenhouse on bonnet / bed stations


class Body:
    """Spec keys used here:
       top    [(x, z, r)]  side-view outline of bonnet + screen + roof, rear to front (r = corner radius)
       belt   z or [(x, z)]   belt line (window sill); where `top` drops to it the greenhouse vanishes
       bot    [(x, z)]        rocker / lower edge
       plan   [(x, halfwidth)], plan_r (rear, front) plan-view corner radii
       tuck, barrel, r_rocker, r_sh, shelf, tumble (deg), r_roof, r_hood, crown_roof, crown_hood
    """

    def __init__(s, S):
        s.S = S
        top = S['top']
        s.xr, s.xf = top[0][0], top[-1][0]
        poly = [(s.xr, top[0][1] - 1.0)] + [(p[0], p[1]) for p in top] + [(s.xf, top[-1][1] - 1.0)]
        rad = [0.0] + [p[2] for p in top] + [0.0]
        dense = fillet_open(poly, rad, 3)[1:-1]
        px, pz = [dense[0][0]], [dense[0][1]]
        for x, z in dense[1:]:
            px.append(max(x, px[-1] + 0.003))      # keep x strictly increasing (near-vertical walls)
            pz.append(z)
        s.px, s.pz = px, pz
        xs = list(px)

        def add(x, tol):
            if s.xr < x < px[-1] and all(abs(x - q) > tol for q in xs):
                xs.append(x)
        for r, xe, sg in ((S['plan_r'][0], s.xr, 1), (S['plan_r'][1], s.xf, -1)):
            for th in (0, 30, 60):
                add(xe + sg * r * (1 - math.sin(math.radians(th))), 0.012)
        for x in S.get('stations', []):
            add(x, 0.012)
        xs.sort()
        out = [xs[0]]
        for a, b in zip(xs, xs[1:]):
            n = int(math.ceil((b - a) / S.get('max_dx', 0.30) - 1e-6))
            out += [a + (b - a) * i / n for i in range(1, n)] + [b]
        s.xs = out

    # --- longitudinal curves -------------------------------------------------
    def ztop(s, x):
        return float(np.interp(x, s.px, s.pz))

    def zbelt(s, x):
        return interp(s.S['belt'], x)

    def zbot(s, x):
        return interp(s.S['bot'], x)

    def halfw(s, x):
        w = interp(s.S['plan'], x)
        for r, xe, sg in ((s.S['plan_r'][0], s.xr, 1), (s.S['plan_r'][1], s.xf, -1)):
            d = min((xe + sg * r - x) * sg, r)
            if d > 0:
                w -= r - math.sqrt(max(r * r - d * d, 0.0))
        return w

    def green(s, x):
        """0 on bonnet / bed stations, 1 where the full greenhouse stands."""
        return smooth01((s.ztop(x) - s.zbelt(x) - H0) / 0.15)

    def roofline(s, x):
        return s.ztop(x) + s.crown(x)

    def crown(s, x):
        S = s.S
        if 'crown' in S:
            return interp(S['crown'], x)
        return lerp(S['crown_hood'], S['crown_roof'], s.green(x))

    def section(s, x):
        """Half cross-section at x: 17 (y, z) points from the rocker lip up and over to the centre line."""
        S = s.S
        w, zt, zb = s.halfw(x), s.ztop(x), s.zbot(x)
        gh = zt - s.zbelt(x)
        g, t = max(gh, H0), s.green(x)
        zc = zt - g
        shelf = interp(S['shelf'], x) * t
        rise = lerp(0.04, 0.012, t)
        tum = math.tan(math.radians(interp(S['tumble'], x)))
        tuck = interp(S['tuck'], x)
        A, B = (w - tuck - 0.07, zb), (w - tuck, zb)
        C, C2 = (w, zc), (w - shelf, zc + rise)
        D = (w - shelf - tum * (g - rise) * t, zt)
        cr = s.crown(x)
        Ev = (0.0, zt + 2 * cr)
        rd = interp(S['r_edge'], x) if 'r_edge' in S else lerp(S['r_hood'], S['r_roof'], t)
        cb = conic(A, B, C, S['r_rocker'], 2)
        cc = conic(B, C, C2, S['r_sh'], 2, dmin=0.006, frac=0.4)
        cd = conic(C2, D, Ev, rd, 3, dmin=0.006)
        pts = [A] + cb
        b1, c0 = cb[-1], cc[0]
        bar = interp(S['barrel'], x)
        for f in (1 / 3, 2 / 3):
            pts.append((lerp(b1[0], c0[0], f) + bar * 4 * f * (1 - f), lerp(b1[1], c0[1], f)))
        pts += cc + [C2] + cd
        yd, zd = cd[-1]
        crp = cr * yd / max(D[0], 1e-6)
        for f in (2 / 3, 1 / 3, 0.0):
            pts.append((yd * f, zd + crp * (1 - f * f)))
        return pts

    # --- surface queries (used to stick details onto the body) ---------------
    def side_y(s, x, z):
        """y of the body side at height z (left side)."""
        sec = s.section(min(max(x, s.xr), s.xf))
        for k in range(1, K_EDGE1):
            (y0, z0), (y1, z1) = sec[k], sec[k + 1]
            if z0 <= z <= z1 and z1 > z0:
                return lerp(y0, y1, (z - z0) / (z1 - z0))
        return sec[1][0] if z < sec[1][1] else sec[K_EDGE1][0]

    def top_z(s, x, y):
        """z of the top surface (bonnet / screen / roof) at lateral position y."""
        sec = s.section(min(max(x, s.xr), s.xf))
        ay = abs(y)
        for k in range(K_EDGE0, K):
            (y0, z0), (y1, z1) = sec[k], sec[k + 1]
            if y1 <= ay <= y0 and y0 > y1:
                return lerp(z0, z1, (y0 - ay) / (y0 - y1))
        return sec[K][1] if ay < sec[K][0] + 1e-6 else sec[K_EDGE0][1]

    def top_halfw(s, x):
        """Half width of the flat-ish top surface (inside the edge radius)."""
        return s.section(x)[K_EDGE1][0]

    def edge_z(s, x):
        """Height where the roof-edge radius starts (top of the side glass zone)."""
        return s.section(x)[K_EDGE0][1]

    # --- mesh ----------------------------------------------------------------
    def grid_mesh(s):
        bm = bmesh.new()
        matf = s.S.get('shell_mat')
        rows = []
        for x in s.xs:
            sec = s.section(x)
            row = [bm.verts.new((x, y, z)) for y, z in sec]
            row += [bm.verts.new((x, -sec[k][0], sec[k][1])) for k in range(K - 1, -1, -1)]
            rows.append(row)
        for i in range(len(rows) - 1):
            xc = 0.5 * (s.xs[i] + s.xs[i + 1])
            for m in range(2 * K):
                k = m if m < K else 2 * K - 1 - m
                f = bm.faces.new((rows[i][m], rows[i][m + 1], rows[i + 1][m + 1], rows[i + 1][m]))
                f.material_index = MI[matf(xc, SEG[k], s) if matf else 'paint']
                f.smooth = True
        for i, tag in ((0, 'capR'), (len(rows) - 1, 'capF')):
            L = lambda k: rows[i][k]
            R = lambda k: rows[i][2 * K - k]
            faces = [[L(k), R(k), R(k + 1), L(k + 1)] for k in range(K_EDGE1 - 1)]
            faces.append([L(K_EDGE1 - 1), R(K_EDGE1 - 1)] + [R(k) for k in range(K_EDGE1, K)] + [L(k) for k in range(K, K_EDGE1 - 1, -1)])
            for vs in faces:
                f = bm.faces.new(vs if tag == 'capR' else list(reversed(vs)))
                f.material_index = MI[matf(s.xs[i], tag, s) if matf else 'paint']
                f.smooth = True
        return mesh_from_bm(bm, "shell0")


# =============================================================================
# Ctx: one vehicle under construction (shell features + detail geometry)
# =============================================================================
class Ctx:
    def __init__(s, vid, S):
        s.vid, s.S = vid, S
        s.b, s.G = Body(S), Geo()
        s.holes, s.windows, s.patches, s.lines = [], [], [], []
        s.empties = {}
        s.ref = None
        s.kind = 'hatch'                 # 'hatch' (hard top with roof hatch) or 'open'

    # --- shell features ------------------------------------------------------
    def hole(s, plane, outline, a0, a1):
        s.holes.append((plane, outline, a0, a1))

    def window(s, plane, outline, a0, a1):
        s.windows.append((plane, outline, a0, a1))

    def patch(s, prisms, mat, border=None, bw=0.008, recess=0.0, wall='trim', offset=0.0, cut_lines=False):
        """Replace the shell inside the cutter(s) with a conforming patch of another material
        (lamp lens, grille recess, stripe ...), optionally framed by a border ring and/or sunk
        in by `recess`.  cut_lines=True lets the door shut lines run across it (stripes)."""
        s.patches.append(dict(prisms=prisms, mat=mat, border=border, bw=bw, recess=recess, wall=wall, offset=offset,
                              cut_lines=cut_lines))

    def line(s, path, up, v0, v1, closed=False, w=0.007):
        """Thin dark shut line: the cutter is a w-wide ribbon swept along `path`, v0..v1 deep along `up`."""
        s.lines.append((path, up, w, v0, v1, closed))

    def side_window(s, pts, r=0.05):
        s.window('XZ', fillet_closed(pts, r), -1.7, 1.7)

    def side_line(s, pts, closed=False, r=0.0, sides=(1, -1), w=0.007):
        p = (fillet_closed(pts, r) if closed else fillet_open(pts, r)) if r else pts
        for sg in sides:
            s.line([(x, 0, z) for x, z in p], (0, sg, 0), 0.25, 1.7, closed, w)

    def top_line(s, pts, z0, z1, closed=False, r=0.0, w=0.007):
        p = (fillet_closed(pts, r) if closed else fillet_open(pts, r)) if r else pts
        s.line([(x, y, 0) for x, y in p], (0, 0, 1), z0, z1, closed, w)

    def end_line(s, pts, front, closed=False, r=0.0, depth=0.08, w=0.007):
        p = (fillet_closed(pts, r) if closed else fillet_open(pts, r)) if r else pts
        v = (s.b.xf - depth, s.b.xf + 0.2) if front else (s.b.xr - 0.2, s.b.xr + depth)
        s.line([(0, y, z) for y, z in p], (1, 0, 0), v[0], v[1], closed, w)

    def end_patch(s, outline, front, mat, sym=True, depth=0.10, **kw):
        """Patch on the nose (front=True) or tail; outline in (y, z); `depth` = how far it wraps round the corner."""
        a = (s.b.xf - depth, s.b.xf + 0.3) if front else (s.b.xr - 0.3, s.b.xr + depth)
        prisms = [('YZ', outline, a[0], a[1])]
        if sym:
            prisms.append(('YZ', [(-y, z) for y, z in outline], a[0], a[1]))
        s.patch(prisms, mat, **kw)

    def side_patch(s, outline, mat, sides=(1, -1), **kw):
        s.patch([('XZ', outline, 0.25 * sg, 1.7 * sg) for sg in sides], mat, **kw)

    def side_glass(s, x0, x1=None, zb=0.04, zt=0.045, r=0.045, rear_top=0.0, front_top=0.0, apw=(0.105, 0.085)):
        """Side window from x0 (rear edge) to x1 (front edge); x1=None: the front edge follows the A-pillar.
        zb / zt are margins above the belt and below the roof-edge radius."""
        b = s.b
        xm = x0 + 0.2
        z1 = b.edge_z(xm) - zt
        if x1 is None:
            zf = b.zbelt(s.S['x_cowl'] - 0.15) + zb
            f0, f1 = (s.apx(zf) - apw[0], zf), (s.apx(z1) - apw[1], z1)
        else:
            f0, f1 = (x1, b.zbelt(x1) + zb), (x1 + front_top, min(z1, b.edge_z(x1 - 0.05) - zt))
        s.side_window([(x0, b.zbelt(x0) + zb), f0, f1, (x0 + rear_top, z1)], r=r)

    def door(s, x0, x1, zl, zd=None, follow=False, notch=None, skip_front=False, r=0.03, front_top=0.0, rear_top=0.0):
        """Door shut line.  x0 rear edge, x1 front edge, zl sill height, zd top (None: stop at the belt =
        frameless / half door).  follow: the front edge runs up the A-pillar.  notch=(dx, dz) clips the
        lower rear corner round a wheel arch (or a list of (x, z) points for a custom cut-out).
        skip_front: leave out the edge shared with the door ahead."""
        b = s.b
        if notch and isinstance(notch[0], (tuple, list)):
            rear = list(notch)                           # explicit points, bottom-front -> top-rear
        else:
            rear = [(x0 + notch[0], zl), (x0, zl + notch[1])] if notch else [(x0, zl)]
        if zd is None:
            zt = b.zbelt(x0) + 0.012
            pts = [(x0, zt)] + rear[::-1] + [(x1, zl)] + ([] if skip_front else [(x1, b.zbelt(x1) + 0.012)])
            s.side_line(pts, closed=False, r=r)
            return
        # the door top must stay on the steep part of the roof-edge radius; on the flat of the roof the
        # cutter would graze the skin and leave a wide dark wedge (roofs usually drop toward the header)
        ztop = lambda x: min(zd, b.edge_z(x) + 0.022)
        if follow:
            zk = b.zbelt(x1) + 0.035
            zf = ztop(s.apx(zd) - 0.045)
            front = [(x1, zl), (x1, zk - 0.055), (s.apx(zk) - 0.045, zk), (s.apx(zf) - 0.045, zf)]
        else:
            front = [(x1, zl), (x1 + front_top, ztop(x1 + front_top))]
        top_rear = (x0 + rear_top, ztop(x0 + rear_top))
        if skip_front:
            s.side_line([front[-1], top_rear] + rear[::-1] + [front[0]], closed=False, r=r)
        else:
            s.side_line(rear[::-1] + front + [top_rear], closed=True, r=r)

    def open_top(s, x0, x1, inset=0.03, r=0.05):
        """Remove the top skin between x0 and x1 (open tub / pickup bed), leaving a rail of width `inset`."""
        b = s.b
        y0, y1 = b.top_halfw(x0 + 0.05) - inset, b.top_halfw(x1 - 0.05) - inset
        zr = max(b.ztop(x0), b.ztop(x1))
        s.hole('XY', fillet_closed([(x0, -y0), (x1, -y1), (x1, y1), (x0, y0)], r, 3), zr - 0.15, zr + 0.6)

    def apx(s, z):
        """x of the windscreen line at height z (straight line cowl -> header)."""
        xc, xh = s.S['x_cowl'], s.S['x_head']
        zc, zh = s.b.ztop(xc), s.b.ztop(xh)
        return xc + (xh - xc) * (z - zc) / (zh - zc)

    def windshield(s, side=0.065, top=0.05, bot=0.04, r=0.06):
        b = s.b
        xc, xh = s.S['x_cowl'], s.S['x_head']
        k = (xc - xh) / math.hypot(xc - xh, b.ztop(xh) - b.ztop(xc))     # margins are measured along the glass
        x0, x1 = xc - bot * k, xh + top * k
        z0, z1 = b.ztop(x0), b.ztop(x1)
        y0, y1 = b.top_halfw(x0) - side, b.top_halfw(x1) - side
        s.window('YZ', fillet_closed([(-y0, z0), (y0, z0), (y1, z1), (-y1, z1)], r), xh - 0.2, xc + 0.2)
        s.ws = (x0, z0, y0, x1, z1, y1)

    def hatch(s, xc, L=0.95, W=0.90, r=0.09):
        """Open roof hatch with a rubber frame; also sets the player mount under it."""
        b = s.b
        o = fillet_closed(rect(xc - L / 2, -W / 2, xc + L / 2, W / 2), r, 3)
        zr = b.ztop(xc)
        s.hole('XY', o, zr - 0.08, zr + 0.4)
        prof = [(-0.024, -0.003), (0.005, -0.003), (0.005, 0.011), (-0.003, 0.017), (-0.017, 0.015), (-0.024, 0.006)]
        s.G.sweep([(x, y, b.top_z(x, y)) for x, y in o], prof, 'trim', up=(0, 0, 1), closed_path=True)
        s.empties['mount'] = (xc, 0.0, b.roofline(xc) - 1.02)

    # --- shell assembly ------------------------------------------------------
    def build_shell(s):
        S, b, G = s.S, s.b, s.G
        s0 = b.grid_mesh()
        s.ref = s0
        cuts = s.holes + s.windows
        s1 = boolean(s0, cutter_mesh(cuts), 'DIFFERENCE', use_self=True) if cuts else s0
        if s.windows:                                   # glass panes with a rubber seal ring, set back a little
            t = bmesh.new()
            t.from_mesh(boolean(s0, cutter_mesh(s.windows), 'INTERSECT', use_self=True))
            faces = t.faces[:]
            for f in faces:
                f.material_index = MI['glass']
            ring = bmesh.ops.inset_region(t, faces=faces, thickness=S.get('seal_w', 0.014), use_boundary=True,
                                          use_even_offset=False)['faces']
            for f in ring:
                f.material_index = MI[S.get('seal_mat', 'trim')]
            t.normal_update()
            for v in t.verts:
                v.co -= v.normal * 0.012
            G.add_bm(t)
        rem = s1
        for p in s.patches:                             # lenses, grille recess ... (earlier ones win)
            cm = cutter_mesh(p['prisms'])
            pm = boolean(rem, cm, 'INTERSECT')
            rem = boolean(rem, cm, 'DIFFERENCE')
            if not pm.polygons:
                print("  [warn] empty patch", p['mat'])
                continue
            if p['border']:                             # frame ring: the patch minus the same outline shrunk by bw
                inner = [(pl, inset2d(o, p['bw']), a0, a1) for pl, o, a0, a1 in p['prisms']]
                inner = [q for q in inner if q[1]]
                if inner:
                    cm = cutter_mesh(inner)
                    ring = bmesh.new()
                    ring.from_mesh(boolean(pm, cm, 'DIFFERENCE'))
                    for f in ring.faces:
                        f.material_index = MI[p['border']]
                    G.add_bm(ring, flag=1)
                    pm = boolean(pm, cm, 'INTERSECT')
            t = bmesh.new()
            t.from_mesh(pm)
            for f in t.faces:
                f.material_index = MI[p['mat']]
            t.normal_update()
            if p['recess']:                             # sink the patch and wall in the step round its edge
                edges = [(e.link_loops[0].vert, e.link_loops[0].link_loop_next.vert) for e in t.edges if e.is_boundary]
                verts = t.verts[:]
                rim = {v: t.verts.new(v.co) for v in {v for e in edges for v in e}}
                for v in verts:
                    v.co -= v.normal * p['recess']
                for v1, v2 in edges:
                    t.faces.new((v2, v1, rim[v1], rim[v2])).material_index = MI[p['wall']]
            if p['offset']:
                for v in t.verts:
                    v.co += v.normal * p['offset']
            if p['cut_lines']:
                p['mesh'] = mesh_from_bm(t, "stripe")
            else:
                G.add_bm(t, flag=0 if p['recess'] else 1)
        striped = [p for p in s.patches if p.get('cut_lines') and p.get('mesh')]
        if s.lines:                                     # shut lines: dark strips cut into the skin
            cm = cutter_mesh(sweeps=s.lines)
            for src in [rem] + [p['mesh'] for p in striped]:
                t = bmesh.new()
                t.from_mesh(boolean(src, cm, 'INTERSECT', use_self=True))
                for f in t.faces:
                    f.material_index = MI['trim']
                G.add_bm(t, flag=1)
            rem = boolean(rem, cm, 'DIFFERENCE', use_self=True)
            for p in striped:
                G.add_mesh(boolean(p['mesh'], cm, 'DIFFERENCE', use_self=True), flag=1)
        else:
            for p in striped:
                G.add_mesh(p['mesh'], flag=1)
        G.add_mesh(rem, flag=1)

        # inner skin + returns round every opening (window frames, arch lips, hatch, lower edge)
        t = bmesh.new()
        t.from_mesh(s1)
        t.normal_update()
        th = S.get('thick', 0.03)
        xfw = S['x_cowl'] + 0.12
        inner_mat = S.get('inner_mat', lambda x, z: 'interior')
        off, topv = {}, {}

        def o(v):
            if v not in off:
                off[v] = G.bm.verts.new(v.co - v.normal * th)
            return off[v]

        def tv(v):
            if v not in topv:
                topv[v] = G.bm.verts.new(v.co)
            return topv[v]
        for f in t.faces:
            c = f.calc_center_median()
            if c.x > xfw:
                continue
            G.face([o(v) for v in reversed(f.verts)], inner_mat(c.x, c.z))
        for e in t.edges:
            if not e.is_boundary:
                continue
            l = e.link_loops[0]
            v1, v2 = l.vert, l.link_loop_next.vert
            cz, cx = 0.5 * (v1.co.z + v2.co.z), 0.5 * (v1.co.x + v2.co.x)
            if 'rim_mat' in S:
                rm = S['rim_mat'](cx, cz)
            else:
                rm = 'trim' if (b.green(cx) > 0.5 and cz > b.zbelt(cx) - 0.01) else 'paint'
            G.face((tv(v2), tv(v1), o(v1), o(v2)), rm)
        t.free()


# =============================================================================
# wheels
# =============================================================================
def build_wheel(W):
    """Wheel centred on the origin with its axle along Y.  Mirror-symmetric, so one mesh
    serves all four corners without any node rotation.
    W: R (tyre radius), w (tyre width), rim (bead-seat radius), style 'alloy'|'steel', spokes, cap."""
    g = Geo()
    R, w, rr = W['R'], W['w'], W['rim']
    hw, lug = w / 2, W.get('lug', 0.011)
    Rc = R - lug
    segs, NU = 24, 12
    # --- tyre carcass (cylindrical UVs: u round the circumference, v across the section)
    half = [(rr + 0.004, 0.72 * hw), (rr + 0.028, 0.94 * hw), (lerp(rr, Rc, 0.55), hw), (Rc - 0.035, 0.97 * hw),
            (Rc - 0.008, 0.84 * hw), (Rc, 0.58 * hw)]
    prof = [(r, -h) for r, h in half] + [(r, h) for r, h in reversed(half)]
    arc = [0.0]
    for (r0, h0), (r1, h1) in zip(prof, prof[1:]):
        arc.append(arc[-1] + math.hypot(r1 - r0, h1 - h0))
    rows = [[g.v((r * math.sin(2 * math.pi * i / segs), h, r * math.cos(2 * math.pi * i / segs))) for i in range(segs)]
            for r, h in prof]
    for j in range(len(prof) - 1):
        for i in range(segs):
            f = g.face((rows[j][i], rows[j][(i + 1) % segs], rows[j + 1][(i + 1) % segs], rows[j + 1][i]), 'tire')
            f[g.flag] = 2
            for lp, (di, dj) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
                lp[g.uv].uv = ((i + di) / segs * NU, arc[j + dj] / arc[-1])
    # --- tread lugs: two staggered rows of blocks that wrap over the shoulder
    n = W.get('lugs', 15)
    for sg in (1, -1):
        for i in range(n):
            th = 2 * math.pi * (i + (0.5 if sg < 0 else 0.0)) / n
            dth = 0.29 * 2 * math.pi / n
            sec = [(-0.05 * hw, Rc - 0.003), (-0.05 * hw, R), (0.66 * hw, R), (0.955 * hw, Rc - 0.028)]

            def P(k, a):
                h, r = sec[k]
                return (r * math.sin(a), sg * h, r * math.cos(a))
            rad = (math.sin(th), 0, math.cos(th))
            tan = (math.cos(th), 0, -math.sin(th))
            fs = [g.poly([P(1, th - dth), P(1, th + dth), P(2, th + dth), P(2, th - dth)], 'tire', facing=rad),
                  g.poly([P(2, th - dth), P(2, th + dth), P(3, th + dth), P(3, th - dth)], 'tire', facing=rad),
                  g.poly([P(0, th + dth), P(1, th + dth), P(2, th + dth), P(3, th + dth)], 'tire', facing=tan),
                  g.poly([P(0, th - dth), P(1, th - dth), P(2, th - dth), P(3, th - dth)], 'tire', facing=[-q for q in tan]),
                  g.poly([P(0, th - dth), P(0, th + dth), P(1, th + dth), P(1, th - dth)], 'tire', facing=(0, -sg, 0))]
            for f in fs:
                f[g.flag] = 2
                for lp in f.loops:
                    p = lp.vert.co
                    a = math.atan2(p.x, p.z)
                    if a < th - math.pi:
                        a += 2 * math.pi
                    if a > th + math.pi:
                        a -= 2 * math.pi
                    lp[g.uv].uv = (a / (2 * math.pi) * NU, 0.5 + 0.3 * p.y / hw)
    # --- rim: flange lips + barrel
    hf = 0.74 * hw
    lip = [(rr + 0.012, hf - 0.004), (rr + 0.007, hf + 0.011), (rr - 0.007, hf + 0.006), (rr - 0.016, hf - 0.028)]
    g.lathe(lip + [(r, -h) for r, h in reversed(lip)], 'rim', segs=segs)
    style, ns = W.get('style', 'alloy'), W.get('spokes', 5)
    nb, rb = W.get('nuts', 5), W.get('pcd', 0.057)
    # --- wheel face on the +Y side; mirrored afterwards so the wheel is symmetric
    mk = g.mark()
    if style == 'steel':
        # pressed dish with oval vent holes and (optionally) a chrome dog-dish cap
        dish = [(rr - 0.016, hf - 0.028), (rr - 0.030, hf - 0.036), (rr * 0.55, hf - 0.008), (rr * 0.42, hf + 0.004),
                (rr * 0.36, hf + 0.012), (0.0, hf + 0.016)]
        g.lathe(dish, 'rim', segs=18)
        dh = lambda r: float(np.interp(r, [q[0] for q in reversed(dish)], [q[1] for q in reversed(dish)]))
        rh = rr * 0.70
        for i in range(ns):
            with g.xform(Matrix.Rotation(2 * math.pi * i / ns, 4, 'Y')):
                g.poly([(dx * 0.020, dh(rh + dz * 0.015) + 0.003, rh + dz * 0.015) for dx, dz in
                        ((-1, -1), (1, -1), (1.35, 0), (1, 1), (-1, 1), (-1.35, 0))], 'trim', facing=(0, 1, 0))
        if W.get('cap'):
            g.lathe([(rr * 0.47, hf - 0.004), (rr * 0.44, hf + 0.022), (rr * 0.24, hf + 0.040), (0.0, hf + 0.044)],
                    'chrome', segs=14)
    else:
        # cast alloy: tapered spokes into a hub
        r0, r1 = 0.060, rr - 0.010
        h0, h1 = hf + 0.002, hf - 0.016
        a0, a1 = W.get('spoke_w', 0.036), W.get('spoke_w', 0.036) * 0.62
        dp = 0.035
        for i in range(ns):
            with g.xform(Matrix.Rotation(2 * math.pi * i / ns, 4, 'Y')):
                g.poly([(-a0, h0, r0), (a0, h0, r0), (a1, h1, r1), (-a1, h1, r1)], 'rim', facing=(0, 1, 0), smooth=True)
                g.poly([(a0, h0, r0), (a0, h0 - dp, r0), (a1, h1 - dp, r1), (a1, h1, r1)], 'rim', facing=(1, 0, 0), smooth=True)
                g.poly([(-a0, h0, r0), (-a0, h0 - dp, r0), (-a1, h1 - dp, r1), (-a1, h1, r1)], 'rim', facing=(-1, 0, 0), smooth=True)
        g.lathe([(0.082, hf - 0.04), (0.082, hf + 0.004), (0.050, hf + 0.012), (0.0, hf + 0.014)], 'rim', segs=12)
    nut_h = hf + (0.002 if style == 'steel' else 0.008)
    for i in range(nb):
        a = 2 * math.pi * (i + 0.5) / nb
        g.lathe([(0.011, 0.0), (0.011, 0.014), (0.0, 0.017)], 'chrome',
                loc=(rb * math.sin(a), nut_h, rb * math.cos(a)), segs=5)
    # mirror this face to the other side of the wheel
    faces, verts = g.since(mk)
    vmap = {v: g.bm.verts.new((v.co.x, -v.co.y, v.co.z)) for v in verts}
    for f in faces:
        nf = g.bm.faces.new([vmap[v] for v in reversed(f.verts)])
        nf.material_index, nf.smooth = f.material_index, f.smooth
    # --- brake disc + hub drum in the middle plane
    rd = rr - 0.035
    g.lathe([(0.05, -0.008), (rd, -0.008), (rd, 0.008), (0.05, 0.008)], 'chrome', segs=16)
    if style != 'steel':
        g.lathe([(0.07, -(hf - 0.04)), (0.07, hf - 0.04)], 'under', segs=10)
    return g


# =============================================================================
# shared detail parts
# =============================================================================
def arch_path(xa, A, n=16):
    """Wheel-arch outline in side view, front -> over the top -> rear."""
    if A.get('kind', 'round') == 'round':
        r, zc, sq = A['r'], A['zc'], A.get('squash', 1.0)
        return [(xa + r * math.cos(a), zc + sq * r * math.sin(a)) for a in np.linspace(math.radians(-40), math.radians(220), n + 1)]
    raw = [(xa + A['bot'], 0.1), (xa + A['top'], A['z']), (xa - A['top'], A['z']), (xa - A['bot'], 0.1)]
    return fillet_open(raw, A.get('rc', 0.10), 4)


def clip_above(pts, zfun):
    """Keep the part of an (x, z) path that lies above zfun(x) (adds the crossing points)."""
    out = []
    for i, (x, z) in enumerate(pts):
        up = z > zfun(x)
        if i > 0:
            x0, z0 = pts[i - 1]
            up0 = z0 > zfun(x0)
            if up != up0:
                lo, hi = 0.0, 1.0
                for _ in range(20):
                    m = 0.5 * (lo + hi)
                    xm, zm = lerp(x0, x, m), lerp(z0, z, m)
                    if (zm > zfun(xm)) == up0:
                        lo = m
                    else:
                        hi = m
                out.append((lerp(x0, x, lo), lerp(z0, z, lo)))
        if up:
            out.append((x, z))
    return out


FLARE_PROFILES = {
    # (radial, outboard) sections swept round the arch; first point sits on the body above the opening
    'lip':   lambda o, b_: [(0.020, 0.001), (0.017, 0.010), (0.002, 0.014), (-0.006, 0.010), (-0.006, -0.03)],
    'flare': lambda o, b_: [(b_, 0.002), (b_ * 0.88, o * 0.5), (b_ * 0.35, o), (0.0, o), (-0.012, o - 0.012), (-0.012, -0.03)],
    'box':   lambda o, b_: [(b_, 0.002), (b_, o * 0.9), (b_ - 0.012, o), (0.0, o), (-0.012, o - 0.012), (-0.012, -0.03)],
}


def add_arches(c):
    """Cut the four wheel arches, add lips / flares and the dark wheel-well liners."""
    S, b, G = c.S, c.b, c.G
    yw, tw = S['track'] / 2, S['wheel']['w']
    for end, xa in (('front', S['wb'] / 2), ('rear', -S['wb'] / 2)):
        A = dict(S['arch'])
        A.update(S.get('arch_' + end, {}))
        path = arch_path(xa, A)
        vis = clip_above(path, lambda x: b.zbot(x) + 0.001)
        if A.get('cut', True):
            c.hole('XZ', path, -1.7, 1.7)
            P = [Vector((x, b.side_y(x, z), z)) for x, z in vis]
            mk = G.mark()
            fl = A.get('flare')
            if fl:
                prof = FLARE_PROFILES[fl['style']](fl.get('out', 0.05), fl.get('band', 0.07))
                G.sweep(P, prof, fl.get('mat', 'trim'), up=(0, 1, 0), closed_prof=False)
            yin = yw - tw / 2 - 0.07
            G.sweep(P, [(0.006, -0.02), (0.006, yin - P[len(P) // 2].y)], 'under', up=(0, 1, 0), closed_prof=False)
            G.poly([(x, yin, z + 0.006) for x, z in vis], 'under', facing=(0, 1, 0))
            G.mirror(mk)
        A['x'], A['vis'] = xa, vis
        S['_arch_' + end] = A


def add_chassis(c):
    """Belly plates, ladder frame, axles, diffs, prop shafts, tank, exhaust."""
    S, b, G = c.S, c.b, c.G
    R, wb, yw, tw = S['wheel']['R'], S['wb'], S['track'] / 2, S['wheel']['w']
    yin = yw - tw / 2 - 0.07
    zb = b.zbot(0.0)
    xr, xf = b.xr + 0.04, b.xf - 0.04
    knots = [p[0] for p in S['plan']] + [p[0] for p in S['bot']] + list(np.arange(xr, xf, 0.3))

    def belly(x0, x1, inner):
        """Belly plate strip from x0 to x1 that follows the plan and the rocker line; inner=True: the
        middle strip between the wheels, else the two side strips out to the sills."""
        xs = sorted({x0, x1} | {x for x in knots if x0 + 0.02 < x < x1 - 0.02})
        row = [(x, b.halfw(x) - 0.05, b.zbot(x) + 0.04) for x in xs]
        for (xa, wa, za), (xb, wb_, zb_) in zip(row, row[1:]):
            if inner:
                wa, wb_ = min(wa, yin), min(wb_, yin)
                G.poly([(xa, -wa, za), (xb, -wb_, zb_), (xb, wb_, zb_), (xa, wa, za)], 'under', facing=(0, 0, -1))
            elif min(wa, wb_) > yin + 0.01:
                for sg in (1, -1):
                    G.poly([(xa, sg * yin, za), (xb, sg * yin, zb_), (xb, sg * wb_, zb_), (xa, sg * wa, za)], 'under', facing=(0, 0, -1))
    belly(xr, xf, True)
    af, ar = S['_arch_front']['vis'], S['_arch_rear']['vis']
    for x0, x1 in ((xr, min(p[0] for p in ar)), (max(p[0] for p in ar), min(p[0] for p in af)), (max(p[0] for p in af), xf)):
        if x1 - x0 > 0.02:
            belly(x0, x1, False)
    mk = G.mark()
    # frame rails
    G.box((xf - xr - 0.25, 0.07, 0.13), ((xf + xr) / 2, 0.40, zb - 0.03), 'under')
    G.mirror(mk)
    for xm in (xr + 0.25, -wb / 2 + 0.55, 0.0, wb / 2 - 0.5, xf - 0.3):
        G.box((0.06, 0.8, 0.07), (xm, 0, zb - 0.03), 'under')
    # axles, diffs, shafts
    for xa, yd in ((wb / 2, 0.22), (-wb / 2, 0.0)):
        G.tube([(xa, -yw + tw / 2, R), (xa, yw - tw / 2, R)], 0.042, 'under', sides=7, caps=False)
        G.ball(0.125, (xa, yd, R), 'under', segs=8, rings=4, squash=(1.0, 0.9, 1.0))
        G.tube([(xa, yd, R), (0.25 if xa > 0 else -0.05, yd * 0.6, zb - 0.06)], 0.03, 'under', sides=6, caps=False)
        for sg in (1, -1):                              # dampers
            G.tube([(xa - 0.09, sg * (yw - tw / 2 - 0.10), R - 0.02), (xa - 0.13, sg * 0.50, zb + 0.10)], 0.022, 'under', sides=5, caps=False)
    G.box((0.55, 0.30, 0.20), (0.15, 0.06, zb - 0.07), 'under', bev=0.03)                 # gearbox / transfer case
    G.box((0.50, 0.44, 0.20), (wb / 2 - 0.05, 0, zb - 0.05), 'under', bev=0.03)           # sump
    G.box((0.62, 0.50, 0.17), (-wb / 2 - 0.52 if b.xr < -wb / 2 - 0.9 else -wb / 2 + 0.62, 0.0, zb - 0.04), 'under', bev=0.025)  # tank
    # exhaust: under the floor to the tail (side given by the spec)
    ex = S.get('exhaust', dict())
    sy = ex.get('side', -1)
    xe = ex.get('x', b.xr - 0.06)
    ze = ex.get('z', zb - 0.07)
    ye = sy * ex.get('y', 0.58)
    G.tube([(0.6, sy * 0.22, zb - 0.09), (-wb / 2 + 0.75, sy * 0.24, zb - 0.09), (-wb / 2 + 0.3, sy * 0.24, zb + 0.0),
            (-wb / 2 - 0.3, ye, zb - 0.0), (xe + 0.25, ye, ze)], 0.028, 'under', sides=6, fillet=0.08, caps=False)
    G.box((0.45, 0.22, 0.13), (-wb / 2 + 1.0, sy * 0.24, zb - 0.09), 'under', bev=0.04, segs=2)
    G.lathe([(0.030, 0.0), (0.034, 0.02), (0.034, 0.26), (0.029, 0.26), (0.027, 0.02)], 'chrome', loc=(xe + 0.26, ye, ze), axis='-X', segs=10)
    c.empties['exhaust'] = (xe, ye, ze)


def add_interior(c):
    """Floor, bulkhead, dashboard, steering wheel, seats, rear wheel housings and (hard tops) the
    standing deck under the hatch.  Options live in S['interior']:
      seat_mat, headrest, bench (front bench seat), rear_bench (x of its backrest), deck,
      floor_mat, x_bed + bed_z + bed_mat (load bed behind x_bed), drive_y, wheel_r, dash_back ..."""
    S, b, G = c.S, c.b, c.G
    I = S.get('interior', {})
    xc, zf = S['x_cowl'], S['z_floor']
    belt = b.zbelt(xc - 0.6)
    xfw, xre = xc + 0.10, I.get('x_rear', b.xr + 0.05)
    win = b.halfw(xc - 0.6) - 0.045
    fm = I.get('floor_mat', 'interior')
    xbed = I.get('x_bed')
    yin = S['track'] / 2 - S['wheel']['w'] / 2 - 0.10

    def floor(x0, x1, z, mat):
        """Floor panel; outboard of the chassis rails it stops short of the wheel housings."""
        G.poly([(x0, -yin, z), (x1, -yin, z), (x1, yin, z), (x0, yin, z)], mat, facing=(0, 0, 1))
        if win - yin < 0.02:
            return
        segs = [(x0, x1)]
        mk = G.mark()
        for end in ('rear', 'front'):
            A_ = S['_arch_' + end]
            xs_ = [x for x, zz in A_['vis'] if zz > z - 0.02] if A_.get('cut', True) else []
            if xs_:
                lo, hi = min(xs_) - 0.045, max(xs_) + 0.045
                segs = [q for s0, s1 in segs for q in ((s0, min(s1, lo)), (max(s0, hi), s1)) if q[1] - q[0] > 0.01]
        for s0, s1 in segs:
            G.poly([(s0, yin, z), (s1, yin, z), (s1, win, z), (s0, win, z)], mat, facing=(0, 0, 1))
        G.mirror(mk)
    if xbed is None:
        floor(xre, xfw, zf, fm)
        zr, rm = zf, fm
    else:
        zr, rm = I.get('bed_z', zf), I.get('bed_mat', 'paint')
        floor(xbed, xfw, zf, fm)
        floor(xre, xbed, zr, rm)
        G.poly([(xbed, -win, zf), (xbed, win, zf), (xbed, win, zr), (xbed, -win, zr)], rm, facing=(-1, 0, 0))

    def housing(end, z, mat):
        """Wheel housing inside the cabin / bed: the arch outline, a little larger than the liner.
        The front ones only show where the arch reaches back past the bulkhead; returns the height
        at which a front housing meets the bulkhead."""
        A = dict(S['_arch_' + end])
        if not A.get('cut', True) or win - yin < 0.05:
            return z
        if A.get('kind', 'round') == 'round':
            A['r'] += 0.035
        else:
            A['bot'], A['top'], A['z'] = A['bot'] + 0.035, A['top'] + 0.035, A['z'] + 0.035
        front = end == 'front'
        hp = clip_above(arch_path(A['x'], A, 12), lambda x: z + 0.002 if (not front or x < xfw) else 1e9)
        if len(hp) < 3:
            return z
        mk = G.mark()
        G.sweep([(x, win + 0.02, zz) for x, zz in hp], [(0.0, yin - win - 0.02), (0.0, 0.0)], mat, up=(0, 1, 0), closed_prof=False)
        G.poly([(x, yin, zz) for x, zz in hp] + ([(xfw, yin, z)] if front else []), mat, facing=(0, -1, 0))
        G.mirror(mk)
        return hp[0][1]
    housing('rear', zr, rm)
    zh = housing('front', zf, fm)
    # bulkhead: stays inside the bonnet and steps over the front wheel housings
    wfw, zfw = min(win, b.halfw(xfw) - 0.045), min(b.ztop(xc), b.ztop(xfw)) - 0.02
    yb = min(yin, wfw)
    G.poly([(xfw, -yb, zf), (xfw, yb, zf), (xfw, yb, zfw), (xfw, -yb, zfw)], 'interior', facing=(-1, 0, 0))
    if wfw > yb + 0.01 and zfw > zh + 0.01:
        for sg in (1, -1):
            G.poly([(xfw, sg * yb, zh), (xfw, sg * wfw, zh), (xfw, sg * wfw, zfw), (xfw, sg * yb, zfw)], 'interior', facing=(-1, 0, 0))
    # dashboard
    dm = I.get('dash_mat', 'interior')
    dz = I.get('dash_z', belt - 0.02)
    xd = xc - I.get('dash_back', 0.16)
    wd = b.halfw(xc - 0.1) - 0.05
    G.box((I.get('dash_d', 0.36), 2 * wd, I.get('dash_h', 0.26)), (xd - 0.02, 0, dz - I.get('dash_h', 0.26) / 2), dm, bev=0.045, segs=2)
    ys = I.get('drive_y', 0.38)
    G.box((0.14, 0.34, 0.09), (xd - 0.10, ys, dz + 0.02), 'interior', bev=0.03)          # instrument binnacle
    # steering wheel + column
    with G.xform(Matrix.Translation((xd - 0.30, ys, dz + 0.01)) @ rot(0, -62, 0)):
        r, tr = I.get('wheel_r', 0.185), 0.015
        G.lathe([(r + tr * math.cos(a), tr * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 6, endpoint=False)] + [(r + tr, 0.0)],
                'trim', axis='Z', segs=14)
        G.box((0.03, 2 * r, 0.012), (0, 0, -0.01), 'trim')
        G.box((r, 0.03, 0.012), (-r / 2, 0, -0.01), 'trim')
        G.lathe([(0.035, -0.03), (0.035, 0.0), (0.0, 0.004)], 'trim', axis='Z', segs=8)
        G.tube([(0, 0, -0.02), (0, 0, -0.30)], 0.022, 'trim', sides=6, caps=False)
    # front seats
    xs = xd - I.get('seat_back', 0.92)
    zs = zf + I.get('seat_h', 0.30)
    sm = I.get('seat_mat', 'interior')
    bh = I.get('back_h', 0.60)
    if I.get('bench'):
        G.box((0.50, 2 * win - 0.12, 0.15), (xs + 0.22, 0, zs - 0.06), sm, bev=0.045, segs=2)
        G.box((0.13, 2 * win - 0.12, bh), (xs - 0.08, 0, zs - 0.01 + bh / 2), sm, R=rot(0, -12, 0), bev=0.045, segs=2)
        G.box((0.46, 2 * win - 0.2, zs - 0.12 - zf), (xs + 0.22, 0, (zs - 0.12 + zf) / 2), 'interior')
    else:
        mk = G.mark()
        G.box((0.50, 0.48, 0.15), (xs + 0.22, ys, zs - 0.06), sm, bev=0.045, segs=2)
        G.box((0.13, 0.48, bh), (xs - 0.08, ys, zs - 0.01 + bh / 2), sm, R=rot(0, -14, 0), bev=0.045, segs=2)
        if I.get('headrest', True):
            G.box((0.10, 0.26, 0.17), (xs - 0.165, ys, zs + bh + 0.09), sm, R=rot(0, -14, 0), bev=0.04, segs=2)
        G.box((0.46, 0.40, zs - 0.12 - zf), (xs + 0.22, ys, (zs - 0.12 + zf) / 2), 'interior')
        G.mirror(mk)
        if I.get('console', True):
            G.box((0.55, 0.20, 0.16), (xs + 0.25, 0, zf + 0.08), 'interior', bev=0.03)
    G.tube([(xs + 0.52, 0.0, zf + 0.02), (xs + 0.47, 0.02, zf + 0.44)], 0.012, 'trim', sides=5)     # gear lever
    G.ball(0.028, (xs + 0.47, 0.02, zf + 0.46), 'trim', segs=6, rings=3)
    rb = I.get('rear_bench')
    if rb is not None:
        wb_ = min(win - 0.03, yin - 0.02) if I.get('bench_narrow', True) else win - 0.05
        G.box((0.46, 2 * wb_, 0.14), (rb + 0.26, 0, zr + 0.24), sm, bev=0.045, segs=2)
        G.box((0.12, 2 * wb_, 0.50), (rb, 0, zr + 0.50), sm, R=rot(0, -12, 0), bev=0.045, segs=2)
        G.box((0.42, 2 * wb_ - 0.1, 0.18), (rb + 0.26, 0, zr + 0.09), 'interior')
    c.seat_x = xs
    # standing deck under the hatch (hard tops): a carpeted load platform at mount height
    m = c.empties.get('mount')
    if m and c.kind == 'hatch' and I.get('deck', True) and m[2] > zf + 0.04:
        x1 = min(xs - 0.22, m[0] + 0.55)
        x0 = max(I.get('deck_rear', b.xr + 0.10), m[0] - 1.3)
        G.box((x1 - x0, 2 * yin + 0.04, m[2] - zf), ((x0 + x1) / 2, 0, (m[2] + zf) / 2), fm, bev=0.02)


def bumper(c, front, z, h, depth, mat, hw, wrap=0.22, r=0.07, gap=0.015, prof=None):
    """Bar bumper that wraps round the body corners.  Returns the x of its outer face."""
    b, G = c.b, c.G
    if front:
        x1 = b.xf + gap + depth
        pts = [(b.xf - wrap, hw), (x1, hw), (x1, -hw), (b.xf - wrap, -hw)]
    else:
        x1 = b.xr - gap - depth
        pts = [(b.xr + wrap, -hw), (x1, -hw), (x1, hw), (b.xr + wrap, hw)]
    path = [(x, y, z) for x, y in fillet_open(pts, r, 4)]
    if prof is None:
        e = min(0.035, h * 0.3)
        prof = [(-depth, -h / 2), (-e, -h / 2), (0, -h / 2 + e), (0, h / 2 - e), (-e, h / 2), (-depth, h / 2)]
    G.sweep(path, prof, mat, up=(0, 0, 1))
    return x1


def round_lamp(c, pos, r, axis='X', lens='lightFront', bezel='chrome', bz=0.012, dome=0.018, back=0.03, segs=16, sym=True):
    """Round lamp (sealed beam / marker): bezel ring + domed lens, facing along `axis`."""
    G = c.G
    mk = G.mark()
    rb = r + bz
    G.lathe([(rb, -back), (rb, 0.004), (rb - 0.004, 0.012), (r, 0.009)], bezel, pos, axis, segs)
    G.lathe([(r, 0.009), (r * 0.72, 0.009 + dome * 0.62), (0.0, 0.009 + dome)], lens, pos, axis, segs)
    if sym:
        G.mirror(mk)


def side_mirror(c, x, z, style='modern', mat='trim'):
    """Door mirrors (both sides)."""
    b, G = c.b, c.G
    y = b.side_y(x, z)
    mk = G.mark()
    if style == 'modern':
        G.box((0.06, 0.10, 0.035), (x, y + 0.035, z - 0.03), 'trim', bev=0.01)
        G.box((0.09, 0.21, 0.15), (x - 0.01, y + 0.17, z + 0.02), mat, bev=0.035, segs=2)
        G.poly([(x - 0.058, y + 0.08, z - 0.04), (x - 0.058, y + 0.26, z - 0.04), (x - 0.058, y + 0.26, z + 0.08), (x - 0.058, y + 0.08, z + 0.08)], 'chrome', facing=(-1, 0, 0))
    elif style == 'truck':                              # tall rectangular head on a pair of tube arms
        for dz in (-0.07, 0.07):
            G.tube([(x, y - 0.01, z + dz), (x - 0.02, y + 0.17, z + dz * 0.9)], 0.008, mat, sides=5)
        G.box((0.035, 0.15, 0.22), (x - 0.03, y + 0.22, z), mat, bev=0.012)
        G.poly([(x - 0.049, y + 0.155, z - 0.10), (x - 0.049, y + 0.285, z - 0.10), (x - 0.049, y + 0.285, z + 0.10), (x - 0.049, y + 0.155, z + 0.10)], 'chrome', facing=(-1, 0, 0))
    else:                                               # small round / square head on a single stalk
        G.tube([(x, y - 0.01, z - 0.08), (x - 0.01, y + 0.13, z - 0.02), (x - 0.01, y + 0.15, z + 0.04)], 0.008, mat, sides=5, fillet=0.03)
        G.box((0.03, 0.13, 0.13), (x - 0.015, y + 0.17, z + 0.08), mat, bev=0.03, segs=2)
        G.poly([(x - 0.031, y + 0.115, z + 0.025), (x - 0.031, y + 0.225, z + 0.025), (x - 0.031, y + 0.225, z + 0.135), (x - 0.031, y + 0.115, z + 0.135)], 'chrome', facing=(-1, 0, 0))
    G.mirror(mk)


def door_handle(c, x, z, mat='chrome', style='pull'):
    b, G = c.b, c.G
    y = b.side_y(x, z)
    mk = G.mark()
    if style == 'pull':
        G.box((0.14, 0.008, 0.055), (x, y + 0.001, z), 'trim', bev=0.003)
        G.box((0.11, 0.022, 0.024), (x, y + 0.016, z + 0.006), mat, bev=0.008)
    else:                                               # push-button handle with a grab bar
        G.box((0.12, 0.02, 0.02), (x, y + 0.02, z), mat, bev=0.007)
        G.box((0.02, 0.03, 0.03), (x + 0.07, y + 0.008, z), mat, bev=0.006)
        G.box((0.02, 0.03, 0.03), (x - 0.05, y + 0.008, z), mat, bev=0.006)
    G.mirror(mk)


def wipers(c, n=2):
    """Wiper arms + blades parked at the base of the screen."""
    b, G = c.b, c.G
    x0, z0, y0, x1, z1, y1 = c.ws
    for i in range(n):
        yp = (0.42 - 0.72 * i) if n == 2 else 0.0
        P = lambda f, y: Vector((lerp(x0, x1, f), y, b.top_z(lerp(x0, x1, f), y) + 0.016))
        piv = P(-0.10, yp)
        tip = P(0.10, yp + 0.42)
        G.tube([piv, tip], 0.006, 'trim', sides=4)
        G.tube([P(0.02, yp + 0.06), P(0.13, yp + 0.60)], 0.009, 'trim', sides=4)


def antenna(c, x, y, h=0.75):
    z = c.b.top_z(x, y)
    c.G.lathe([(0.014, -0.005), (0.012, 0.02), (0.0, 0.022)], 'trim', loc=(x, y, z), axis='Z', segs=6)
    c.G.tube([(x, y, z + 0.02), (x - 0.03, y, z + h)], 0.0035, 'chrome', sides=4)


def plate(c, x, z, facing, y=0.0, frame=True):
    """Licence plate (blank) with a dark backing frame, facing +x or -x."""
    G = c.G
    sg = 1 if facing > 0 else -1
    if frame:
        G.box((0.012, 0.34, 0.185), (x + sg * 0.004, y, z), 'trim', bev=0.004)
    G.poly([(x + sg * 0.0115, y - 0.152, z - 0.076), (x + sg * 0.0115, y + 0.152, z - 0.076),
            (x + sg * 0.0115, y + 0.152, z + 0.076), (x + sg * 0.0115, y - 0.152, z + 0.076)], 'plate', facing=(sg, 0, 0))


def tow_hooks(c, x, z, ys=(0.42,), front=True, mat='trim'):
    G = c.G
    sg = 1 if front else -1
    mk = G.mark()
    for y in ys:
        G.tube([(x - sg * 0.06, y - 0.025, z), (x + sg * 0.03, y - 0.025, z), (x + sg * 0.05, y, z - 0.03), (x + sg * 0.03, y + 0.025, z), (x - sg * 0.06, y + 0.025, z)],
               0.011, mat, sides=5, fillet=0.02)
    G.mirror(mk)


def side_strip(c, x0, x1, z, h=0.05, t=0.012, mat='trim', n=None):
    """Body-side moulding / stripe that follows the body surface (both sides)."""
    b, G = c.b, c.G
    n = n or max(2, int((x1 - x0) / 0.25) + 1)
    path = [(x, b.side_y(x, z) - 0.002, z) for x in np.linspace(x0, x1, n)]
    mk = G.mark()
    G.sweep(path, [(0.0, -h / 2), (t, -h / 2 + min(0.008, h * 0.3)), (t, h / 2 - min(0.008, h * 0.3)), (0.0, h / 2)], mat, up=(0, 0, 1))
    G.mirror(mk)


def spare_wheel(c, pos, axis='X'):
    """Full-size spare (a copy of the wheel mesh, part of `body`); axis = direction of its axle."""
    M = Matrix.Translation(Vector(pos))
    if axis == 'X':
        M = M @ Matrix.Rotation(math.radians(90), 4, 'Z')
    elif axis == 'Z':
        M = M @ Matrix.Rotation(math.radians(90), 4, 'X')
    c.G.add_bm(c.wheel.bm, M=M, flag=None, free=False)


def roof_rails(c, x0, x1, y=None, h=0.07, mat='trim', bars=()):
    """Longitudinal roof rails on feet, optional cross bars."""
    b, G = c.b, c.G
    mk = G.mark()
    yy = y if y is not None else b.top_halfw((x0 + x1) / 2) - 0.07
    zf = lambda x: b.top_z(x, yy)
    n = 5
    pts = [(x0 - 0.0, yy, zf(x0) + 0.0)] + [(x, yy, zf(x) + h) for x in np.linspace(x0 + 0.06, x1 - 0.06, n)] + [(x1, yy, zf(x1))]
    G.tube(pts, 0.014, mat, sides=6, fillet=0.03)
    for x in np.linspace(x0 + 0.06, x1 - 0.06, 3)[1:-1]:
        G.box((0.05, 0.026, h), (x, yy, zf(x) + h / 2 - 0.006), mat)
    G.mirror(mk)
    for x in bars:
        G.box((0.05, 2 * yy, 0.022), (x, 0, zf(x) + h + 0.004), mat, bev=0.006)


def rect_lamp(c, y, z, w, h, front=True, x=None, lens='lightFront', bezel='chrome', bz=0.011, d=0.024, sym=True):
    """Rectangular sealed-beam style lamp standing proud of the nose / tail panel."""
    G = c.G
    sg = 1 if front else -1
    x = (c.b.xf if front else c.b.xr) if x is None else x
    mk = G.mark()
    G.box((d, w + 2 * bz, h + 2 * bz), (x + sg * (d / 2 - 0.008), y, z), bezel, bev=0.007)
    G.box((0.012, w, h), (x + sg * (d - 0.006), y, z), lens, bev=0.005)
    if sym:
        G.mirror(mk)


def grille_bars(c, y0, y1, z0, z1, n, vertical=True, mat='chrome', t=0.014, d=0.022, front=True, inset=0.017):
    """Slats across a (recessed) grille opening on the nose or tail."""
    b, G = c.b, c.G
    x = (b.xf - inset) if front else (b.xr + inset)
    if vertical:
        for y in np.linspace(y0, y1, n):
            G.box((d, t, z1 - z0), (x, y, (z0 + z1) / 2), mat)
    else:
        for z in np.linspace(z0, z1, n):
            G.box((d, y1 - y0, t), (x, (y0 + y1) / 2, z), mat)


def roll_bar(c, x, hw, z0, z1, r=0.028, mat='trim', lean=0.0, braces=None, fillet=0.13, sides=7):
    """Tubular roll hoop across the car at x; braces=(x_foot, z_foot) adds two rear stays."""
    G = c.G
    G.tube([(x, -hw, z0), (x - lean, -hw, z1), (x - lean, hw, z1), (x, hw, z0)], r, mat, sides=sides, fillet=fillet, caps=False)
    if braces:
        for sg in (1, -1):
            G.tube([(x - lean, sg * hw, z1 - fillet * 0.9), (braces[0], sg * hw, braces[1])], r * 0.9, mat, sides=sides, caps=False)
            G.lathe([(r * 1.9, 0.0), (r * 1.9, 0.012), (0.0, 0.012)], mat, loc=(braces[0], sg * hw, braces[1] - 0.004), axis='Z', segs=8)
    for sg in (1, -1):
        G.lathe([(r * 1.9, 0.0), (r * 1.9, 0.012), (0.0, 0.012)], mat, loc=(x, sg * hw, z0 - 0.002), axis='Z', segs=8)


def roof_rack(c, x0, x1, hw, h=0.10, mat='trim', slats=(), legs=3, r=0.013, rail2=True):
    """Expedition-style basket rack: perimeter rail(s) on legs plus cross slats at the given x positions
    (none are placed over the roof hatch, so the player can still stand through it)."""
    b, G = c.b, c.G
    zr = max(b.top_z(x, hw) for x in np.linspace(x0, x1, 7)) + h
    ring = [(x0, -hw), (x1, -hw), (x1, hw), (x0, hw)]
    for dz in ((0.0, -0.055) if rail2 else (0.0,)):
        G.tube([(x, y, zr + dz) for x, y in fillet_closed(ring, 0.07, 3)], r, mat, sides=6, closed=True, caps=False)
    mk = G.mark()
    for x in np.linspace(x0 + 0.12, x1 - 0.12, legs):
        zf = b.top_z(x, hw) - 0.004
        G.box((0.035, 0.022, zr - zf), (x, hw, (zr + zf) / 2), mat)
        G.box((0.09, 0.05, 0.014), (x, hw, zf + 0.007), mat)
    G.mirror(mk)
    for x in slats:
        G.box((0.045, 2 * hw, 0.014), (x, 0, zr - 0.055 if rail2 else zr - 0.012), mat)


def snorkel(c, side=-1, mat='trim'):
    """Raised air intake: out of the wing side, up the A-pillar, mushroom head above the roof."""
    S, b, G = c.S, c.b, c.G
    xc = S['x_cowl']
    zw = b.ztop(xc + 0.3) - 0.10
    zt = b.ztop(S['x_head']) + 0.10
    yo = lambda x, z: side * (b.side_y(x, z) + 0.05)
    za = b.zbelt(xc - 0.1) + 0.06
    path = [(xc + 0.42, side * (b.halfw(xc + 0.42) + 0.045), zw), (xc + 0.10, side * (b.halfw(xc + 0.1) + 0.045), zw),
            (c.apx(za) + 0.035, yo(c.apx(za), za), za), (c.apx(zt - 0.12) + 0.035, yo(c.apx(zt - 0.14), zt - 0.14), zt - 0.12),
            (c.apx(zt - 0.12) + 0.035, yo(c.apx(zt - 0.14), zt - 0.14), zt)]
    G.tube(path, 0.036, mat, sides=7, fillet=0.06)
    xh, yh = path[-1][0], path[-1][1]
    G.box((0.15, 0.10, 0.12), (xh + 0.02, yh, zt + 0.03), mat, bev=0.03, segs=2)
    G.poly([(xh + 0.096, yh - 0.035, zt - 0.01), (xh + 0.096, yh + 0.035, zt - 0.01), (xh + 0.096, yh + 0.035, zt + 0.07),
            (xh + 0.096, yh - 0.035, zt + 0.07)], 'grille', facing=(1, 0, 0))
    G.box((0.02, 0.05, 0.05), (xc + 0.44, path[0][1] - side * 0.012, zw), mat, bev=0.008)


def fender(c, pts, y1, t=0.03, mat='paint', r=0.06, flare=0.0, flare_mat='trim', inner=None):
    """Separate mudguard (Jeep style): a slab that follows the side-view path `pts` [(x, z)] (rear -> front)
    and spans from the bonnet side out to y1; `flare` adds a plastic lip of that width along its outer edge."""
    b, G = c.b, c.G
    P = fillet_open(pts, r, 4) if r else list(pts)
    n = len(P)
    mk = G.mark()
    rows = []
    for i, (x, z) in enumerate(P):
        (xa, za), (xb_, zb_) = P[max(i - 1, 0)], P[min(i + 1, n - 1)]
        l = math.hypot(xb_ - xa, zb_ - za)
        nx, nz = -(zb_ - za) / l, (xb_ - xa) / l
        yi = (inner(x) if inner else b.halfw(min(max(x, b.xr), b.xf))) - 0.012
        rows.append((G.v((x, yi, z)), G.v((x, y1, z)), G.v((x - nx * t, y1, z - nz * t)), G.v((x - nx * t, yi, z - nz * t))))
    for a, d in zip(rows, rows[1:]):
        G.face((a[0], d[0], d[1], a[1]), mat)
        G.face((a[1], d[1], d[2], a[2]), mat)
        G.face((a[2], d[2], d[3], a[3]), mat)
    G.face(rows[0], mat, False)
    G.face(tuple(reversed(rows[-1])), mat, False)
    if flare:
        G.sweep([(x, y1, z) for x, z in P], [(-0.004, -t - 0.004), (flare, -0.048), (flare, -0.022), (-0.004, 0.004)], flare_mat, up=(0, 0, 1))
    G.mirror(mk)


def hinges(c, pts, mat='trim', size=(0.075, 0.018, 0.034)):
    """Exposed door / bonnet hinges on the body side at the given (x, z) points."""
    b, G = c.b, c.G
    mk = G.mark()
    for x, z in pts:
        G.box(size, (x, b.side_y(x, z) + size[1] / 2 - 0.003, z), mat, bev=0.005)
    G.mirror(mk)


def running_board(c, x0, x1, z, w=0.15, t=0.035, mat='trim', tube=False):
    """Side step under the doors (board or nerf bar), both sides."""
    b, G = c.b, c.G
    xm = (x0 + x1) / 2
    y = b.side_y(xm, b.zbot(xm) + 0.03)
    mk = G.mark()
    if tube:
        G.tube([(x0 + 0.06, y - 0.06, z + 0.05), (x0, y + w * 0.55, z), (x1, y + w * 0.55, z), (x1 - 0.06, y - 0.06, z + 0.05)], t * 0.9, mat, sides=7, fillet=0.07)
    else:
        G.box((x1 - x0, w, t), (xm, y - 0.02 + w / 2, z), mat, bev=0.012)
        for x in (x0 + 0.15, x1 - 0.15):
            G.box((0.05, 0.12, 0.03), (x, y - 0.06, z + 0.005), 'under')
    G.mirror(mk)


def vent_bar(c, x, lean=0.0):
    """Quarter-light divider on the front door glass (old trucks)."""
    b, G = c.b, c.G
    z0 = b.zbelt(x) + 0.03
    z1 = b.edge_z(x) - 0.04
    mk = G.mark()
    G.tube([(x, b.side_y(x, z0) - 0.004, z0), (x + lean, b.side_y(x + lean, z1) - 0.004, z1)], 0.011, 'trim', sides=4, caps=False)
    G.mirror(mk)


def glass_pane(c, pts, mat='glass'):
    """Free-standing glass (seen from both sides)."""
    c.G.poly(pts, mat, facing=(1, 0, 0))
    c.G.poly([(x - 0.004, y, z) for x, y, z in pts], mat, facing=(-1, 0, 0))



def arch_notch(c, x0, zl, clear=0.03, end='rear'):
    """Points for Ctx.door(notch=...): the lower rear corner of a door whose rear edge (x0) stands over a
    wheel arch follows that arch (and its flare) at a small clearance.  None if the door clears the arch."""
    A = dict(c.S['_arch_' + end])
    fl = A.get('flare')
    d = clear + ((0.022 if fl['style'] == 'lip' else fl.get('band', 0.07)) if fl else 0.0)
    if A.get('kind', 'round') == 'round':
        A['r'] = A['r'] + d
    else:
        A['bot'], A['top'], A['z'] = A['bot'] + d, A['top'] + d, A['z'] + d
    path = arch_path(A['x'], A, 24)                     # front -> over the top -> rear
    out = []
    for (xa, za), (xb_, zb_) in zip(path, path[1:]):
        if za <= zl < zb_:
            f = (zl - za) / (zb_ - za)
            out = [(lerp(xa, xb_, f), zl)]
        elif out and xa > x0 >= xb_:
            f = (xa - x0) / (xa - xb_)
            out += [(xa, za), (x0, lerp(za, zb_, f))]
            return out
        elif out:
            out.append((xa, za))
    return None



# =============================================================================
# vehicles
# =============================================================================
def design_bronco96(c):
    """1996 Ford Bronco XLT: full-size two-door, white removable rear cap, chrome bumpers, rear spare."""
    S, b, G = c.S, c.b, c.G
    xr, xf, belt = b.xr, b.xf, 1.235
    ez = b.edge_z(-0.2)
    # glass
    c.windshield()
    zb, zt = belt + 0.04, ez - 0.045
    c.side_window([(-0.47, zb), (c.apx(zb) - 0.105, zb), (c.apx(zt) - 0.085, zt), (-0.47, zt)], r=0.045)
    c.side_window([(-2.19, zb + 0.01), (-0.84, zb + 0.01), (-0.74, zt - 0.01), (-2.12, zt - 0.01)], r=0.07)
    c.window('YZ', fillet_closed([(-0.68, 1.335), (0.68, 1.335), (0.63, 1.725), (-0.63, 1.725)], 0.07), xr - 0.2, xr + 0.3)
    c.hatch(-1.20)
    # shut lines: doors, bonnet, tailgate, fuel flap
    zl, zd = 0.60, ez + 0.02
    c.side_line([(-0.52, zl), (0.66, zl), (0.66, 1.215), (c.apx(1.27) - 0.045, 1.27), (c.apx(zd) - 0.045, zd), (-0.52, zd)], closed=True, r=0.03)
    c.top_line([(0.80, -0.87), (1.915, -0.815), (1.915, 0.815), (0.80, 0.87)], 1.0, 1.5, closed=True, r=0.04)
    c.end_line(rect(-0.80, 0.70, 0.80, 1.225), front=False, closed=True, r=0.03)
    c.side_line(rect(-2.03, 0.93, -1.89, 1.07), closed=True, r=0.02, sides=(1,))
    # face: aero headlamps, amber corner lamps, chrome grille
    c.end_patch(fillet_closed(rect(0.50, 0.865, 0.80, 1.03), 0.015), True, 'lightFront', border='chrome', bw=0.010, recess=0.014, wall='chrome')
    c.end_patch(fillet_closed(rect(0.815, 0.865, 1.05, 1.03), 0.015), True, 'lightAmber', border='chrome', bw=0.008, depth=0.17)
    c.end_patch(fillet_closed(rect(-0.47, 0.80, 0.47, 1.035), 0.02), True, 'grille', sym=False, border='chrome', bw=0.022, recess=0.03, wall='grille')
    for y in (-0.31, -0.155, 0, 0.155, 0.31):
        G.box((0.022, 0.014, 0.19), (xf - 0.017, y, 0.9175), 'chrome')
    G.box((0.024, 0.90, 0.026), (xf - 0.016, 0, 0.9175), 'chrome')
    xb = bumper(c, True, 0.60, 0.21, 0.13, 'chrome', 0.975, wrap=0.26, r=0.09)
    plate(c, xb, 0.605, 1)
    G.box((0.05, 1.50, 0.11), (xf + 0.04, 0, 0.455), 'trim', bev=0.015)
    tow_hooks(c, xf + 0.13, 0.47, ys=(0.45,))
    for sg in (1, -1):                                  # bumper guards
        G.box((0.05, 0.07, 0.25), (xb + 0.012, sg * 0.30, 0.61), 'trim', bev=0.02, segs=2)
    # tail
    c.end_patch(fillet_closed(rect(0.80, 0.86, 1.05, 1.21), 0.012), False, 'lightRear', border='chrome', bw=0.006, depth=0.11)
    xb = bumper(c, False, 0.60, 0.19, 0.14, 'chrome', 0.97, wrap=0.22, r=0.07)
    G.box((0.10, 1.2, 0.012), (xr - 0.09, 0, 0.70), 'trim')
    plate(c, xb, 0.60, -1)
    W = S['wheel']
    xs = xr - 0.06 - W['w'] / 2
    spare_wheel(c, (xs, -0.18, 1.04))
    G.tube([(xr - 0.07, -0.86, 0.68), (xr - 0.07, -0.86, 1.04), (xr - 0.05, -0.18, 1.04)], 0.022, 'trim', fillet=0.06)
    G.box((0.05, 0.20, 0.20), (xr - 0.05, -0.18, 1.04), 'trim', bev=0.02)
    c.empties.update(lampFL=(xf, 0.65, 0.95), lampFR=(xf, -0.65, 0.95), lampRL=(xr, 0.90, 1.03), lampRR=(xr, -0.90, 1.03))
    # sides
    side_mirror(c, 0.60, 1.31, 'truck', 'chrome')
    door_handle(c, -0.38, 1.12)
    side_strip(c, -0.78, 0.78, 0.80, h=0.045, t=0.010, mat='chrome')
    side_strip(c, -2.36, -1.88, 0.80, h=0.045, t=0.010, mat='chrome')
    wipers(c)
    antenna(c, 1.05, -0.86)


def spec_bronco96():
    xr, xf = -2.42, 1.99

    def shell_mat(xc, seg, b):
        if seg == 'shelf' and -2.30 < xc < 0.34:
            return 'trim'
        if xc < -0.62 and seg in ('green', 'edge', 'top'):
            return 'paint2'
        return 'paint'
    return dict(
        wb=2.66, track=1.66,
        wheel=dict(R=0.385, w=0.265, rim=0.195, style='alloy', spokes=5, spoke_w=0.04),
        top=[(xr, 1.26, 0.0), (xr + 0.085, 1.845, 0.10), (-0.7, 1.872, 4.0), (0.30, 1.845, 0.07), (0.74, 1.235, 0.03),
             (1.45, 1.20, 3.0), (xf, 1.13, 0.06)],
        belt=1.235,
        bot=[(xr, 0.68), (-1.92, 0.52), (1.90, 0.52), (xf, 0.64)],
        plan=[(xr, 0.965), (-1.3, 0.985), (0.7, 0.985), (1.4, 0.975), (xf, 0.945)], plan_r=(0.05, 0.13),
        tuck=0.03, barrel=0.012, r_rocker=0.04, r_sh=0.02, shelf=0.012, tumble=16, r_roof=0.07, r_hood=0.035,
        crown=[(xr, 0.0), (xr + 0.1, 0.03), (0.22, 0.03), (0.36, 0.05), (0.70, 0.05), (0.82, 0.022), (xf - 0.08, 0.02), (xf, 0.008)],
        stations=[-0.62], x_cowl=0.74, x_head=0.30, z_floor=0.62,
        shell_mat=shell_mat,
        arch=dict(kind='round', r=0.475, zc=0.40, squash=0.96, flare=dict(style='lip', mat='chrome')),
        colors=dict(paint=(0.42, 0.02, 0.025), paint2=(0.88, 0.88, 0.85)),
        design=design_bronco96,
    )


def design_bronco66(c):
    """1966 Ford Bronco half-cab: slab sides, round lamps in a plain full-width grille panel, white cab, open bed."""
    S, b, G = c.S, c.b, c.G
    xr, xf, belt, xcb = b.xr, b.xf, S['belt'], S['xcb']
    ez = b.edge_z(0.0)
    bed_z = S['interior']['bed_z']
    c.kind = 'open'
    # glass + open bed (the player stands in the bed)
    c.windshield(side=0.06, top=0.045, bot=0.035, r=0.05)
    c.side_glass(-0.31, zb=0.035, zt=0.04, r=0.04)
    c.window('YZ', fillet_closed(rect(-0.56, belt + 0.10, 0.56, ez - 0.07), 0.06), xcb - 0.15, xcb + 0.17)
    c.open_top(xr + 0.04, xcb - 0.035, inset=0.035, r=0.03)
    c.empties['mount'] = (-1.15, 0.0, bed_z)
    wb_ = b.halfw(-1.0) - 0.035
    G.box((0.036, 2 * wb_, belt - bed_z + 0.02), (xcb - 0.012, 0, (belt + bed_z) / 2), 'paint')      # bed front wall
    # shut lines
    zl, zd = 0.58, ez + 0.02
    c.door(-0.37, 0.56, zl, zd, follow=True)
    c.top_line([(0.66, -0.80), (xf - 0.05, -0.78), (xf - 0.05, 0.78), (0.66, 0.80)], 0.9, 1.4, closed=True, r=0.03)
    c.end_line(rect(-0.71, 0.62, 0.71, belt - 0.03), front=False, closed=True, r=0.025)
    # face: white stamped grille panel, round sealed beams at its ends, amber signals, centre slot
    c.end_patch(fillet_closed(rect(0.425, 0.845, 0.515, 0.905), 0.012), True, 'lightAmber', border='chrome', bw=0.006)
    c.end_patch(fillet_closed(rect(-0.38, 0.845, 0.38, 0.93), 0.02), True, 'grille', sym=False, recess=0.03, wall='trim')
    c.end_patch(fillet_closed(rect(-0.80, 0.80, 0.80, 1.065), 0.035), True, 'paint2', sym=False, recess=0.012, wall='paint2')
    round_lamp(c, (xf - 0.010, 0.63, 0.935), 0.088, bz=0.014)
    G.box((0.02, 0.74, 0.016), (xf - 0.022, 0, 0.8875), 'chrome')
    G.box((0.016, 0.50, 0.03), (xf - 0.008, 0, 0.99), 'chrome', bev=0.006)
    xb = bumper(c, True, 0.63, 0.13, 0.085, 'chrome', 0.87, wrap=0.10, r=0.045)
    plate(c, xb, 0.635, 1)
    # tail
    c.end_patch(fillet_closed(rect(0.745, 0.84, 0.825, 1.03), 0.012), False, 'lightRear', border='chrome', bw=0.006)
    xb = bumper(c, False, 0.63, 0.13, 0.085, 'chrome', 0.87, wrap=0.10, r=0.045)
    plate(c, xb, 0.635, -1)
    G.box((0.018, 0.10, 0.03), (xr - 0.008, 0, belt - 0.09), 'chrome', bev=0.006)                    # tailgate latch
    c.empties.update(lampFL=(xf, 0.63, 0.935), lampFR=(xf, -0.63, 0.935), lampRL=(xr, 0.785, 0.93), lampRR=(xr, -0.785, 0.93))
    # sides
    side_strip(c, xr + 0.05, xf - 0.06, 0.975, h=0.03, t=0.007, mat='paint')                         # body crease
    side_mirror(c, 0.50, belt + 0.10, 'round', 'chrome')
    door_handle(c, -0.26, belt - 0.11, 'chrome', 'push')
    vent_bar(c, 0.22)
    for x in (-0.80, -0.68):                                                                         # twin filler caps
        G.lathe([(0.034, -0.004), (0.034, 0.016), (0.0, 0.022)], 'chrome', loc=(x, b.side_y(x, 1.03), 1.03), axis='Y', segs=10)
    wipers(c)
    antenna(c, 0.95, -0.78, h=0.7)


def spec_bronco66():
    xr, xf, belt, xcb = -1.83, 1.86, 1.13, -0.47

    def shell_mat(xc, seg, b):
        if xcb - 0.03 < xc < 0.42 and seg in ('green', 'edge', 'top'):
            return 'paint2'
        return 'paint'
    return dict(
        wb=2.337, track=1.45, belt=belt, xcb=xcb,
        wheel=dict(R=0.365, w=0.20, rim=0.19, style='steel', spokes=6, cap=True, lugs=14),
        top=[(xr, 1.02, 0.0), (xr + 0.02, belt, 0.012), (xcb, belt, 0.0), (xcb + 0.05, 1.775, 0.045), (0.0, 1.80, 2.0),
             (0.42, 1.765, 0.05), (0.62, belt, 0.02), (1.3, 1.125, 0.0), (xf, 1.10, 0.03)],
        bot=[(xr, 0.60), (xr + 0.25, 0.52), (xf - 0.25, 0.52), (xf, 0.60)],
        plan=[(xr, 0.84), (-1.0, 0.85), (0.8, 0.85), (xf, 0.84)], plan_r=(0.03, 0.035),
        tuck=0.02, barrel=0.004, r_rocker=0.03, r_sh=0.012, shelf=0.012, tumble=12, r_roof=0.05, r_hood=0.022,
        crown_hood=0.008, crown_roof=0.022,
        stations=[xcb - 0.04], x_cowl=0.62, x_head=0.42, z_floor=0.62,
        shell_mat=shell_mat,
        inner_mat=lambda x, z: 'paint' if x < xcb + 0.02 else 'interior',
        arch=dict(kind='round', r=0.44, zc=0.40, squash=0.92, flare=dict(style='lip', mat='paint')),
        interior=dict(x_bed=xcb, bed_z=0.72, bed_mat='paint', bench=True, headrest=False, seat_back=0.70, dash_mat='paint',
                      wheel_r=0.20),
        colors=dict(paint=(0.30, 0.50, 0.66), paint2=(0.88, 0.88, 0.84), rim=((0.86, 0.86, 0.82), 0.0, 0.40)),
        design=design_bronco66,
    )


def soft_top(c, xm, L=0.94, W=0.90):
    """Fitted canvas top over an open rear body: vinyl windows, piping, and the roof panel rolled back above the player at xm."""
    b, S, G = c.b, c.S, c.G
    x0, xr, belt = S['xcb'] + 0.035, b.xr + 0.03, S['belt']
    zr = b.ztop(S['xcb'] + 0.07) + 0.012                      # sits just proud of the cab roof
    yb, yt, xt = b.halfw(-1.4) - 0.012, b.top_halfw(-0.2) - 0.02, xr + 0.25
    ha, hb = xm + L / 2, xm - L / 2
    sm = lambda a: a * a * (3 - 2 * a)
    # stations along the car (front to rear) and round the section (driver's rail, over the roof, to the other rail)
    xs = sorted({round(v, 4) for a, z in ((x0, ha), (ha, hb), (hb, xt)) for v in np.linspace(a, z, 7 if a == ha else 5)}, reverse=True)
    side = [(0.0, 0), (0.16, 0), (0.30, 0), (0.45, 0), (0.60, 0), (0.75, 0), (0.88, 0)]
    arc = [(0.88 + 0.12 * math.sin(t), 1 - math.cos(t)) for t in (0.35, 0.8, 1.2)]
    roof = [0.93 * yt, W / 2, 0.30, 0.12]
    def pt(x, k, sg):
        f = (x0 - x) / (x0 - xt)
        bow = [x0, ha, hb, xt]
        i = max(j for j in range(3) if x <= bow[j] + 1e-6)
        sag = 0.013 * math.sin(math.pi * (bow[i] - x) / (bow[i] - bow[i + 1])) ** 2
        if k < len(side) + len(arc):
            h, inn = side[k] if k < len(side) else arc[k - len(side)]
            y = lerp(yb, yt + 0.05, h) - inn * 0.075 - sag * math.sin(math.pi * h)
            z = belt - 0.012 + h * (zr - 0.03 - belt)
            xx = x0 + f * (lerp(xr, xt, h) - x0)                # the rear edge leans forward
        else:
            y = roof[k - len(side) - len(arc)]
            z = zr - 0.03 + 0.030 * (1 - (y / yt) ** 2) - sag * 0.9
            xx = x
        return Vector((xx, sg * y, z))
    n = len(side) + len(arc) + len(roof)
    ks = [(k, 1) for k in range(n)] + [(k, -1) for k in reversed(range(n))]
    P = [[pt(x, k, sg) for k, sg in ks] for x in xs]
    m = len(ks)
    def nrm(i, j):
        a = P[min(i + 1, len(xs) - 1)][j] - P[max(i - 1, 0)][j]
        d = P[i][min(j + 1, m - 1)] - P[i][max(j - 1, 0)]
        q = d.cross(a).normalized()
        return q if q.dot(P[i][j] - Vector((P[i][j].x, 0, 1.2))) > 0 else -q
    N = [[nrm(i, j) for j in range(m)] for i in range(len(xs))]
    kh = len(side) + len(arc) + 1                            # section index of the opening's edge
    def kind(i, j):
        k, sg = min(ks[j][0], ks[j + 1][0]), ks[j][1]
        mid = (xs[i] + xs[i + 1]) / 2
        if hb < mid < ha and k >= kh:
            return None                                      # rolled back
        if 1 <= k < 5 and 1 <= i < len(xs) - 2:
            return 'glass'
        return 'canvas'
    for off, flip in ((0.0, False), (-0.010, True)):
        V = [[G.v(P[i][j] + N[i][j] * off) for j in range(m)] for i in range(len(xs))]
        for i in range(len(xs) - 1):
            for j in range(m - 1):
                k = kind(i, j)
                if not k or (k == 'glass' and flip):
                    continue
                q = [V[i][j], V[i][j + 1], V[i + 1][j + 1], V[i + 1][j]]
                f = G.face(q, k)
                f.normal_update()
                if (f.normal.dot(N[i][j]) < 0) != flip:
                    f.normal_flip()
    lift = lambda i, j, d=0.004: P[i][j] + N[i][j] * d
    # rear curtain with its own window
    rows = [[P[-1][j] for j in range(n)], [P[-1][m - 1 - j] for j in range(n)]]
    zt = rows[0][-1].z
    ny = 9
    def rp(a, h):                                            # a: -1..1 across, h: 0..1 up
        z = lerp(belt - 0.012, zt, h)
        e = min(range(n), key=lambda q: abs(rows[0][q].z - z))
        lo = max(0, e - 1) if rows[0][e].z > z else e
        hi = min(n - 1, lo + 1)
        t = 0 if hi == lo or rows[0][hi].z == rows[0][lo].z else (z - rows[0][lo].z) / (rows[0][hi].z - rows[0][lo].z)
        q = rows[0][lo].lerp(rows[0][hi], min(1, max(0, t)))
        top = zr - 0.03 + 0.030 * (1 - (a * q.y / yt) ** 2)
        return Vector((q.x - 0.012 * (1 - a * a), a * q.y, min(z, top) if h < 1 else top))
    aa, hh = [-1, -0.80, -0.55, -0.27, 0, 0.27, 0.55, 0.80, 1], [0, 0.14, 0.32, 0.5, 0.68, 0.82, 0.92, 1]
    for off, face in ((0.0, -1), (0.010, 1)):
        V = [[G.v(rp(a, h) + Vector((off, 0, 0))) for a in aa] for h in hh]
        for i in range(len(hh) - 1):
            for j in range(len(aa) - 1):
                k = 'glass' if 1 <= i < 5 and 1 <= j < len(aa) - 2 else 'canvas'
                if k == 'glass' and face > 0:
                    continue
                f = G.face([V[i][j], V[i][j + 1], V[i + 1][j + 1], V[i + 1][j]], k)
                if f:
                    f.normal_update()
                    if f.normal.x * face < 0:
                        f.normal_flip()
    # piping round every window, a bound front edge, and the rolled-up panel with its straps
    for sg in (1, -1):
        jj = [j for j in range(m) if ks[j][1] == sg and 1 <= ks[j][0] <= 5]
        jj.sort(key=lambda j: ks[j][0])
        ii = range(1, len(xs) - 1)
        loop = [lift(i, jj[0]) for i in ii] + [lift(ii[-1], j) for j in jj[1:]] + [lift(i, jj[-1]) for i in reversed(ii[:-1])] + [lift(1, j) for j in reversed(jj[1:-1])]
        G.tube(loop, 0.0075, 'canvas', sides=5, closed=True)
        G.tube([lift(i, 0 if sg > 0 else m - 1, 0.002) for i in range(len(xs))], 0.009, 'trim', sides=5)
    G.tube([rp(a, hh[1]) for a in aa[1:-1]] + [rp(aa[-2], h) for h in hh[2:6]] + [rp(a, hh[5]) for a in reversed(aa[1:-2])] + [rp(aa[1], h) for h in reversed(hh[2:5])],
           0.0075, 'canvas', sides=5, closed=True)
    G.tube([lift(0, j, 0.0) for j in range(m)], 0.010, 'canvas', sides=6)
    G.tube([lift(len(xs) - 1, j, 0.0) for j in range(m)], 0.010, 'canvas', sides=6)
    ztop = zr - 0.004
    for sg in (1, -1):
        G.tube([(ha, sg * W / 2, ztop - 0.008), (xm, sg * W / 2, ztop - 0.017), (hb, sg * W / 2, ztop - 0.008)], 0.012, 'canvas', sides=6)
    roll = [(0.042 + 0.006 * math.cos(3 * t), t) for t in np.linspace(0, 2 * math.pi, 11)[:-1]]
    prof = [(r * math.cos(t), r * 0.86 * math.sin(t)) for r, t in roll]
    G.sweep([(hb - 0.035, y, ztop + 0.026 + 0.004 * math.sin(y * 9)) for y in np.linspace(-W / 2 - 0.02, W / 2 + 0.02, 12)], prof, 'canvas')
    G.tube([(ha, -W / 2, ztop), (ha, 0, ztop + 0.012), (ha, W / 2, ztop)], 0.013, 'canvas', sides=6)
    for y in (-0.27, 0.27):
        G.sweep([(hb - 0.035 + 0.050 * math.cos(t), y, ztop + 0.026 + 0.044 * math.sin(t)) for t in np.linspace(-0.4, math.pi + 0.4, 9)],
                [(-0.014, -0.002), (0.014, -0.002), (0.014, 0.003), (-0.014, 0.003)], 'trim', up=(0, 1, 0))
    for x in (ha + 0.01, hb - 0.03):                          # bows
        roll_bar(c, x, yt - 0.035, belt - 0.12, ztop - 0.035, r=0.013, mat='trim', fillet=0.09, sides=6)


def design_runner85(c):
    """1985 Toyota 4Runner SR5 with the fitted tan canvas top: three-colour side stripes, chrome bumpers, quad square lamps."""
    S, b, G = c.S, c.b, c.G
    xr, xf, belt, xcb = b.xr, b.xf, S['belt'], S['xcb']
    ez = b.edge_z(0.0)
    zf = S['z_floor']
    c.kind = 'open'
    # glass; the cab back is open (only its hoop stays) and the rear body is an open tub
    c.windshield()
    c.side_glass(-0.36, zb=0.035, zt=0.04)
    c.hole('YZ', fillet_closed([(-0.725, belt - 0.03), (0.725, belt - 0.03), (0.61, ez - 0.03), (-0.61, ez - 0.03)], [0, 0, 0.08, 0.08]),
           xcb - 0.2, xcb + 0.2)
    c.open_top(xr + 0.04, xcb + 0.005, inset=0.035, r=0.03)
    c.empties['mount'] = (-1.32, 0.0, zf)
    soft_top(c, -1.32)
    # shut lines
    zl, zd = 0.56, ez + 0.02
    c.door(-0.40, 0.62, zl, zd, follow=True)
    c.top_line([(0.77, -0.76), (xf - 0.06, -0.73), (xf - 0.06, 0.73), (0.77, 0.76)], 0.9, 1.4, closed=True, r=0.04)
    c.end_line(rect(-0.66, 0.62, 0.66, 0.985), front=False, closed=True, r=0.025)
    c.side_line(rect(-2.03, 0.74, -1.91, 0.86), closed=True, r=0.02, sides=(1,))
    # 1980s stripes: three bands along the flank that kick up behind the cab
    def band(z, h):
        lo = [(xf - 0.12, z), (-0.22, z), (-0.44, z + 0.075), (xr + 0.06, z + 0.075)]
        return lo + [(x, zz + h) for x, zz in reversed(lo)]
    for i, m in enumerate(('stripeC', 'stripeB', 'stripeA')):
        c.side_patch(band(0.845 + i * 0.046, 0.036), m, cut_lines=True)
    # face: chrome-framed black grille with four rectangular sealed beams, amber lamps beneath
    c.end_patch(fillet_closed(rect(0.42, 0.772, 0.77, 0.815), 0.01), True, 'lightAmber', border='chrome', bw=0.006)
    c.end_patch(fillet_closed(rect(-0.785, 0.835, 0.785, 1.005), 0.02), True, 'grille', sym=False, border='chrome', bw=0.016,
                recess=0.02, wall='trim')
    rect_lamp(c, 0.672, 0.92, 0.160, 0.100, x=xf - 0.02)
    rect_lamp(c, 0.482, 0.92, 0.160, 0.100, x=xf - 0.02)
    grille_bars(c, -0.375, 0.375, 0.875, 0.965, 3, vertical=False, mat='chrome', t=0.012)
    xb = bumper(c, True, 0.645, 0.15, 0.10, 'chrome', 0.83, wrap=0.20, r=0.06)
    plate(c, xb, 0.645, 1)
    G.box((0.04, 1.36, 0.10), (xf + 0.03, 0, 0.51), 'trim', bev=0.015)
    tow_hooks(c, xf + 0.12, 0.50, ys=(0.40,))
    # tail
    c.end_patch(fillet_closed(rect(0.675, 0.845, 0.785, 0.985), 0.01), False, 'lightRear', border='chrome', bw=0.006)
    c.end_patch(fillet_closed(rect(0.675, 0.745, 0.785, 0.838), 0.01), False, 'lightAmber', border='chrome', bw=0.006)
    xb = bumper(c, False, 0.63, 0.15, 0.11, 'chrome', 0.82, wrap=0.18, r=0.05)
    G.box((0.10, 0.9, 0.012), (xr - 0.07, 0, 0.71), 'trim')
    plate(c, xb, 0.63, -1)
    G.box((0.02, 0.16, 0.035), (xr - 0.009, 0, 0.93), 'chrome', bev=0.008)
    c.empties.update(lampFL=(xf, 0.58, 0.92), lampFR=(xf, -0.58, 0.92), lampRL=(xr, 0.73, 0.91), lampRR=(xr, -0.73, 0.91))
    # sides
    side_mirror(c, 0.55, belt + 0.10, 'round', 'chrome')
    door_handle(c, -0.27, 1.035, 'chrome')
    vent_bar(c, 0.27)
    wipers(c)
    antenna(c, 1.05, -0.74, h=0.8)


def spec_runner85():
    xr, xf, belt, xcb = -2.30, 2.02, 1.10, -0.50
    return dict(
        wb=2.625, track=1.43, belt=belt, xcb=xcb,
        wheel=dict(R=0.36, w=0.225, rim=0.19, style='steel', spokes=8, cap=True, lugs=15),
        top=[(xr, 1.00, 0.0), (xr + 0.02, belt, 0.012), (xcb, belt, 0.0), (xcb + 0.06, 1.665, 0.04), (0.0, 1.685, 2.0),
             (0.36, 1.655, 0.06), (0.72, belt, 0.02), (1.4, 1.085, 0.0), (xf, 1.04, 0.04)],
        bot=[(xr, 0.62), (xr + 0.30, 0.50), (xf - 0.30, 0.50), (xf, 0.58)],
        plan=[(xr, 0.80), (-1.5, 0.815), (0.8, 0.815), (xf, 0.79)], plan_r=(0.035, 0.05),
        tuck=0.03, barrel=0.008, r_rocker=0.035, r_sh=0.015, shelf=0.012, tumble=14, r_roof=0.055, r_hood=0.025,
        crown_hood=0.010, crown_roof=0.022,
        stations=[xcb - 0.04], x_cowl=0.72, x_head=0.36, z_floor=0.64,
        rim_mat=lambda x, z: 'trim' if (z > belt - 0.01 and xcb + 0.2 < x < 0.75) else 'paint',
        arch=dict(kind='round', r=0.43, zc=0.40, squash=0.95, flare=dict(style='lip', mat='chrome')),
        interior=dict(seat_back=0.76, back_h=0.50),
        colors=dict(paint=(0.56, 0.40, 0.22), canvas=(0.50, 0.365, 0.215), rim=((0.80, 0.81, 0.82), 1.0, 0.16),
                    stripeA=(0.90, 0.60, 0.04), stripeB=(0.85, 0.24, 0.03), stripeC=(0.50, 0.035, 0.03)),
        design=design_runner85,
    )


def design_cherokeeXJ(c):
    """Jeep Cherokee XJ: razor-square two-box, slotted grille between rectangular lamps, flat-topped arches."""
    S, b, G = c.S, c.b, c.G
    xr, xf, belt = b.xr, b.xf, S['belt']
    ez = b.edge_z(-0.5)
    xB, xC = -0.16, -1.00
    c.windshield()
    c.side_glass(xB + 0.045)
    c.side_glass(xC + 0.045, xB - 0.045)
    c.side_glass(-1.90, xC - 0.05, rear_top=0.10, r=0.05)
    c.window('YZ', fillet_closed([(-0.66, belt + 0.08), (0.66, belt + 0.08), (0.59, ez - 0.05), (-0.59, ez - 0.05)], 0.06), xr - 0.2, xr + 0.4)
    c.hatch(-0.86)
    zl, zd = 0.47, ez + 0.02
    c.door(xB, 0.62, zl, zd, follow=True)
    c.door(xC, xB, zl, zd, notch=arch_notch(c, xC, zl), skip_front=True)
    c.top_line([(0.74, -0.79), (xf - 0.05, -0.75), (xf - 0.05, 0.75), (0.74, 0.79)], 0.8, 1.3, closed=True, r=0.03)
    c.end_line(rect(-0.68, 0.60, 0.68, 0.985), front=False, closed=True, r=0.03)
    c.side_line(rect(-1.99, 0.74, -1.87, 0.86), closed=True, r=0.02, sides=(1,))
    # face: amber corner lamps, black header panel, chrome slotted grille, rectangular sealed beams
    c.end_patch(fillet_closed(rect(0.70, 0.705, 0.86, 0.868), 0.012), True, 'lightAmber', border='trim', bw=0.006, depth=0.15)
    c.end_patch(fillet_closed(rect(-0.69, 0.69, 0.69, 0.885), 0.012), True, 'grille', sym=False, recess=0.014, wall='trim')
    rect_lamp(c, 0.54, 0.787, 0.20, 0.135, x=xf - 0.014)
    grille_bars(c, -0.36, 0.36, 0.715, 0.86, 9, vertical=True, mat='chrome', t=0.034, d=0.02)
    for z in (0.708, 0.868):
        G.box((0.022, 0.80, 0.018), (xf - 0.016, 0, z), 'chrome')
    xb = bumper(c, True, 0.565, 0.13, 0.085, 'trim', 0.85, wrap=0.22, r=0.06)
    plate(c, xb, 0.565, 1, frame=False)
    G.box((0.03, 1.30, 0.09), (xf + 0.02, 0, 0.455), 'trim', bev=0.012)
    tow_hooks(c, xf + 0.10, 0.47, ys=(0.38,))
    # tail: tall corner lamps, liftgate
    c.end_patch(fillet_closed(rect(0.70, 0.655, 0.815, 0.735), 0.01), False, 'lightAmber', depth=0.12)
    c.end_patch(fillet_closed(rect(0.70, 0.74, 0.815, 0.985), 0.01), False, 'lightRear', depth=0.12)
    xb = bumper(c, False, 0.565, 0.13, 0.085, 'trim', 0.84, wrap=0.20, r=0.05)
    plate(c, xr, 0.80, -1)
    G.box((0.02, 0.22, 0.03), (xr - 0.008, 0, 0.93), 'trim', bev=0.008)
    c.empties.update(lampFL=(xf, 0.54, 0.79), lampFR=(xf, -0.54, 0.79), lampRL=(xr, 0.76, 0.86), lampRR=(xr, -0.76, 0.86))
    # sides
    side_mirror(c, 0.585, belt + 0.09, 'modern', 'trim')
    door_handle(c, xB + 0.13, belt - 0.085, 'trim')
    door_handle(c, xC + 0.13, belt - 0.085, 'trim')
    side_strip(c, -0.70, 0.72, 0.70, h=0.05, t=0.012, mat='trim')
    roof_rails(c, -1.75, -0.12, bars=(-1.50, -0.26))
    wipers(c)
    antenna(c, 1.00, -0.76, h=0.7)


def spec_cherokeeXJ():
    xr, xf, belt = -2.14, 1.96, 1.02
    return dict(
        wb=2.576, track=1.47, belt=belt,
        wheel=dict(R=0.355, w=0.225, rim=0.19, style='alloy', spokes=5, spoke_w=0.046),
        top=[(xr, 1.00, 0.0), (xr + 0.24, 1.585, 0.07), (-0.8, 1.615, 3.0), (0.22, 1.585, 0.06), (0.70, belt, 0.02),
             (1.4, 0.995, 0.0), (xf, 0.935, 0.035)],
        bot=[(xr, 0.56), (-1.85, 0.44), (1.75, 0.44), (xf, 0.52)],
        plan=[(xr, 0.83), (-1.4, 0.86), (0.6, 0.86), (xf, 0.815)], plan_r=(0.05, 0.07),
        tuck=0.03, barrel=0.006, r_rocker=0.035, r_sh=0.015, shelf=0.010, tumble=18, r_roof=0.05, r_hood=0.025,
        crown_hood=0.010, crown_roof=0.02,
        x_cowl=0.70, x_head=0.22, z_floor=0.52,
        arch=dict(kind='trap', bot=0.47, top=0.36, z=0.80, rc=0.07, flare=dict(style='flare', out=0.035, band=0.045, mat='trim')),
        colors=dict(paint=(0.16, 0.012, 0.025)),
        design=design_cherokeeXJ,
    )


def design_runner3g(c):
    """1997 Toyota 4Runner Limited: rounded 90s body, colour-keyed flares and bumpers, chrome grille, roof rack."""
    S, b, G = c.S, c.b, c.G
    xr, xf, belt = b.xr, b.xf, S['belt']
    ez = b.edge_z(-0.5)
    xB, xC = -0.12, -1.04
    c.windshield(side=0.07, top=0.06, bot=0.05, r=0.08)
    c.side_glass(xB + 0.05, r=0.05)
    c.side_glass(xC + 0.05, xB - 0.05, r=0.05)
    c.side_glass(-2.03, xC - 0.06, rear_top=0.17, r=0.06)
    c.window('YZ', fillet_closed([(-0.62, belt + 0.10), (0.62, belt + 0.10), (0.55, ez - 0.06), (-0.55, ez - 0.06)], 0.08), xr - 0.2, xr + 0.4)
    c.hatch(-0.92)
    zl, zd = 0.54, ez + 0.02
    c.door(xB, 0.70, zl, zd, follow=True)
    c.door(xC, xB, zl, zd, notch=arch_notch(c, xC, zl), skip_front=True)
    c.top_line([(0.86, -0.74), (xf - 0.14, -0.64), (xf - 0.14, 0.64), (0.86, 0.74)], 0.8, 1.3, closed=True, r=0.09)
    c.end_line(rect(-0.56, 0.66, 0.56, 1.06), front=False, closed=True, r=0.05)
    c.side_line(rect(-2.13, 0.88, -2.01, 1.00), closed=True, r=0.025, sides=(1,))
    # face
    c.end_patch(fillet_closed(rect(0.70, 0.805, 0.88, 0.925), 0.015), True, 'lightAmber', depth=0.25)
    c.end_patch(fillet_closed([(0.41, 0.80), (0.72, 0.80), (0.72, 0.93), (0.41, 0.95)], 0.02), True, 'lightFront', border='chrome', bw=0.008, depth=0.25)
    c.end_patch(fillet_closed(rect(-0.385, 0.795, 0.385, 0.955), 0.03), True, 'grille', sym=False, border='chrome', bw=0.022, recess=0.025, wall='trim')
    grille_bars(c, -0.35, 0.35, 0.845, 0.91, 2, vertical=False, mat='chrome', t=0.016)
    xb = bumper(c, True, 0.635, 0.25, 0.11, 'paint', 0.80, wrap=0.42, r=0.17,
                prof=[(-0.11, -0.125), (-0.04, -0.125), (0.0, -0.07), (0.0, 0.07), (-0.035, 0.125), (-0.11, 0.125)])
    G.box((0.02, 0.60, 0.06), (xb - 0.005, 0, 0.565), 'grille', bev=0.012)
    mk = G.mark()
    G.box((0.02, 0.17, 0.05), (xb - 0.004, 0.50, 0.665), 'lightAmber', bev=0.01)
    G.mirror(mk)
    plate(c, xb, 0.67, 1, frame=False)
    G.box((0.05, 1.30, 0.08), (xf + 0.02, 0, 0.465), 'trim', bev=0.015)
    # tail
    c.end_patch(fillet_closed(rect(0.59, 0.925, 0.83, 0.975), 0.01), False, 'lightAmber', depth=0.20)
    c.end_patch(fillet_closed(rect(0.59, 0.84, 0.83, 1.07), 0.02), False, 'lightRear', depth=0.20)
    xb = bumper(c, False, 0.63, 0.22, 0.10, 'paint', 0.80, wrap=0.30, r=0.13)
    G.box((0.08, 1.10, 0.012), (xr - 0.07, 0, 0.745), 'trim')
    plate(c, xr, 0.84, -1)
    G.box((0.022, 0.52, 0.04), (xr - 0.008, 0, 0.985), 'chrome', bev=0.01)
    c.empties.update(lampFL=(xf, 0.56, 0.87), lampFR=(xf, -0.56, 0.87), lampRL=(xr, 0.70, 0.95), lampRR=(xr, -0.70, 0.95))
    # sides
    side_mirror(c, 0.64, belt + 0.10, 'modern', 'paint')
    door_handle(c, xB + 0.14, belt - 0.10, 'chrome')
    door_handle(c, xC + 0.14, belt - 0.10, 'chrome')
    running_board(c, -0.80, 0.72, 0.455, w=0.16)
    roof_rails(c, -1.86, -0.10, bars=(-1.56, -0.28))
    wipers(c)
    antenna(c, 1.00, -0.78, h=0.6)


def spec_runner3g():
    xr, xf, belt = -2.30, 2.05, 1.10
    return dict(
        wb=2.675, track=1.50, belt=belt,
        wheel=dict(R=0.385, w=0.26, rim=0.205, style='alloy', spokes=6, spoke_w=0.036),
        top=[(xr, 1.08, 0.0), (xr + 0.20, 1.695, 0.12), (-0.8, 1.725, 3.0), (0.20, 1.69, 0.12), (0.80, belt, 0.03),
             (1.5, 1.075, 1.5), (xf, 0.99, 0.09)],
        bot=[(xr, 0.64), (-1.95, 0.50), (1.85, 0.50), (xf, 0.60)],
        plan=[(xr, 0.80), (-1.6, 0.845), (0.6, 0.845), (1.5, 0.83), (xf, 0.77)], plan_r=(0.10, 0.16),
        tuck=0.04, barrel=0.015, r_rocker=0.05, r_sh=0.03, shelf=0.008, tumble=16, r_roof=0.09, r_hood=0.05,
        crown_hood=0.02, crown_roof=0.025,
        x_cowl=0.80, x_head=0.20, z_floor=0.60,
        arch=dict(kind='round', r=0.455, zc=0.40, squash=0.95, flare=dict(style='flare', out=0.04, band=0.065, mat='paint')),
        colors=dict(paint=(0.015, 0.075, 0.045)),
        design=design_runner3g,
    )


def design_runner5g(c):
    """Toyota 4Runner TRD Pro (5th gen): chunky bumper with fog pods, black heritage grille, hood scoop, basket rack."""
    S, b, G = c.S, c.b, c.G
    xr, xf = b.xr, b.xf
    belt = b.zbelt(0.0)
    ez = b.edge_z(-0.5)
    xB, xC = -0.10, -1.06
    c.windshield(side=0.075, top=0.06, bot=0.05, r=0.09)
    c.side_glass(xB + 0.05, r=0.05)
    c.side_glass(xC + 0.05, xB - 0.05, r=0.05)
    c.side_glass(-2.10, xC - 0.07, rear_top=0.24, r=0.07)
    c.window('YZ', fillet_closed([(-0.60, 1.31), (0.60, 1.31), (0.54, ez - 0.06), (-0.54, ez - 0.06)], 0.08), xr - 0.2, xr + 0.45)
    c.hatch(-0.90)
    zl, zd = 0.57, ez + 0.02
    c.door(xB, 0.74, zl, zd, follow=True)
    c.door(xC, xB, zl, zd, notch=arch_notch(c, xC, zl), skip_front=True)
    c.top_line([(0.98, -0.80), (xf - 0.13, -0.70), (xf - 0.13, 0.70), (0.98, 0.80)], 0.9, 1.4, closed=True, r=0.09)
    c.end_line(rect(-0.60, 0.74, 0.60, 1.10), front=False, closed=True, r=0.05)
    c.side_line(rect(-2.25, 0.95, -2.13, 1.07), closed=True, r=0.025, sides=(1,))
    # face: slim swept-back lamps, black grille
    c.end_patch(fillet_closed([(0.50, 0.945), (0.92, 0.98), (0.92, 1.055), (0.54, 1.045)], 0.012), True, 'lightFront', border='trim', bw=0.009, depth=0.36)
    c.end_patch(fillet_closed([(-0.49, 0.89), (0.49, 0.89), (0.53, 1.045), (-0.53, 1.045)], 0.02), True, 'grille', sym=False, recess=0.03, wall='trim')
    grille_bars(c, -0.47, 0.47, 0.93, 1.01, 3, vertical=False, mat='trim', t=0.02)
    xb = bumper(c, True, 0.68, 0.40, 0.16, 'paint', 0.875, wrap=0.44, r=0.18,
                prof=[(-0.16, -0.20), (-0.07, -0.20), (0.0, -0.10), (0.0, 0.13), (-0.05, 0.20), (-0.16, 0.20)])
    G.box((0.03, 1.04, 0.21), (xb - 0.009, 0, 0.665), 'grille', bev=0.02)
    for z in (0.62, 0.71):
        G.box((0.02, 0.98, 0.022), (xb + 0.002, 0, z), 'trim')
    mk = G.mark()
    G.box((0.03, 0.15, 0.25), (xb - 0.008, 0.635, 0.675), 'trim', bev=0.02)                # fog lamp pod
    G.mirror(mk)
    round_lamp(c, (xb + 0.004, 0.635, 0.64), 0.036, bezel='trim', bz=0.008, dome=0.008, back=0.01, segs=10)
    G.box((0.22, 0.74, 0.03), (xb - 0.10, 0, 0.485), 'paint2', R=rot(0, -22, 0), bev=0.008)  # skid plate
    plate(c, xb + 0.008, 0.665, 1, frame=False)
    zs = b.top_z(1.45, 0.0)
    G.box((0.56, 0.52, 0.06), (1.45, 0, zs + 0.012), 'paint', bev=0.022, segs=2)             # hood scoop
    G.poly([(1.731, -0.21, zs + 0.004), (1.731, 0.21, zs + 0.004), (1.731, 0.21, zs + 0.034), (1.731, -0.21, zs + 0.034)], 'grille', facing=(1, 0, 0))
    # tail
    c.end_patch(fillet_closed([(0.63, 0.98), (0.90, 0.98), (0.90, 1.26), (0.66, 1.26)], 0.02), False, 'lightRear', border='trim', bw=0.008, depth=0.32)
    xb = bumper(c, False, 0.66, 0.27, 0.10, 'paint', 0.87, wrap=0.30, r=0.14)
    G.box((0.03, 1.00, 0.10), (xb + 0.008, 0, 0.60), 'trim', bev=0.015)
    plate(c, xr, 0.93, -1)
    G.box((0.024, 0.60, 0.045), (xr - 0.008, 0, 1.075), 'trim', bev=0.01)
    G.box((0.22, 1.16, 0.03), (xr + 0.25, 0, b.ztop(xr + 0.33) + 0.005), 'paint', bev=0.012)   # roof spoiler
    c.empties.update(lampFL=(xf, 0.70, 1.00), lampFR=(xf, -0.70, 1.00), lampRL=(xr, 0.78, 1.10), lampRR=(xr, -0.78, 1.10))
    # sides
    side_mirror(c, 0.76, belt + 0.11, 'modern', 'trim')
    door_handle(c, xB + 0.14, belt - 0.11, 'paint')
    door_handle(c, xC + 0.14, belt - 0.11, 'paint')
    side_strip(c, -0.86, 0.82, 0.575, h=0.10, t=0.03, mat='trim')                            # rocker cladding
    roof_rack(c, -1.62, 0.12, b.top_halfw(-0.8) - 0.045, h=0.11, slats=(-1.50, -0.30, -0.12, 0.04), legs=4)
    wipers(c)


def spec_runner5g():
    xr, xf = -2.42, 2.18
    return dict(
        wb=2.79, track=1.61,
        wheel=dict(R=0.40, w=0.27, rim=0.215, style='alloy', spokes=6, spoke_w=0.04, nuts=6),
        top=[(xr, 1.12, 0.0), (xr + 0.24, 1.765, 0.12), (-0.9, 1.80, 3.0), (0.26, 1.765, 0.12), (0.92, 1.175, 0.03),
             (1.6, 1.16, 1.5), (xf, 1.06, 0.10)],
        belt=[(xr, 1.215), (-1.45, 1.215), (-1.05, 1.165), (xf, 1.165)],
        bot=[(xr, 0.68), (-2.05, 0.52), (1.95, 0.52), (xf, 0.62)],
        plan=[(xr, 0.87), (-1.7, 0.915), (0.7, 0.915), (1.6, 0.90), (xf, 0.84)], plan_r=(0.10, 0.15),
        tuck=0.05, barrel=0.02, r_rocker=0.05, r_sh=0.035, shelf=0.010, tumble=17, r_roof=0.10, r_hood=0.06,
        crown_hood=0.022, crown_roof=0.025,
        x_cowl=0.92, x_head=0.26, z_floor=0.62,
        arch=dict(kind='trap', bot=0.56, top=0.40, z=0.90, rc=0.17, flare=dict(style='flare', out=0.04, band=0.075, mat='paint')),
        colors=dict(paint=((0.42, 0.44, 0.46), 0.55, 0.30), paint2=((0.55, 0.56, 0.57), 0.8, 0.35),
                    rim=((0.03, 0.03, 0.033), 0.5, 0.42)),
        design=design_runner5g,
    )


def design_disco2(c):
    """Land Rover Discovery II: stepped roof with alpine lights, white roof, spare on the side-hinged tail door."""
    S, b, G = c.S, c.b, c.G
    xr, xf, belt = b.xr, b.xf, S['belt']
    ezf, ezr = b.edge_z(0.0), b.edge_z(-1.2)
    xB, xC = -0.10, -1.00
    c.windshield()
    zb, zt = belt + 0.04, min(ezf, ezr) - 0.045
    c.side_window([(xB + 0.05, zb), (c.apx(zb) - 0.105, zb), (c.apx(zt) - 0.085, zt), (xB + 0.05, zt)], r=0.045)
    c.side_window(rect(xC + 0.05, zb, xB - 0.05, zt), r=0.045)
    c.side_window(rect(-2.22, zb, xC - 0.06, zt), r=0.05)
    c.side_window(rect(-2.10, ezr + 0.04, -0.72, ezr + 0.135), r=0.035)                      # alpine lights
    c.window('YZ', fillet_closed(rect(-0.64, belt + 0.09, 0.64, zt), 0.06), xr - 0.2, xr + 0.3)
    c.hatch(-1.08)
    zl, zd = 0.56, zt + 0.065
    c.door(xB, 0.64, zl, zd, follow=True)
    c.door(xC, xB, zl, zd, notch=arch_notch(c, xC, zl), skip_front=True)
    c.top_line([(0.80, -0.82), (xf - 0.07, -0.77), (xf - 0.07, 0.77), (0.80, 0.82)], 0.9, 1.4, closed=True, r=0.06)
    c.end_line(rect(-0.72, 0.70, 0.72, 1.135), front=False, closed=True, r=0.04)
    c.side_line(rect(-2.22, 0.90, -2.10, 1.02), closed=True, r=0.025, sides=(-1,))
    # face: wrap-round indicators, rectangular lamps, black slatted grille, big plastic bumper
    c.end_patch(fillet_closed(rect(0.76, 0.875, 0.92, 1.02), 0.015), True, 'lightAmber', depth=0.19)
    c.end_patch(fillet_closed(rect(0.49, 0.875, 0.775, 1.02), 0.02), True, 'lightFront', border='trim', bw=0.008, depth=0.19)
    c.end_patch(fillet_closed(rect(-0.47, 0.875, 0.47, 1.02), 0.02), True, 'grille', sym=False, recess=0.028, wall='trim')
    grille_bars(c, -0.45, 0.45, 0.91, 0.985, 3, vertical=False, mat='trim', t=0.02, d=0.026)
    xb = bumper(c, True, 0.675, 0.26, 0.12, 'trim', 0.905, wrap=0.40, r=0.12,
                prof=[(-0.12, -0.13), (-0.04, -0.13), (0.0, -0.08), (0.0, 0.07), (-0.03, 0.13), (-0.12, 0.13)])
    round_lamp(c, (xb + 0.002, 0.60, 0.66), 0.045, bezel='under', bz=0.012, dome=0.008, back=0.01, segs=12)
    plate(c, xb, 0.675, 1, frame=False)
    # tail: lamps high in the pillars and low in the bumper, spare on the door
    c.end_patch(fillet_closed(rect(0.72, 1.27, 0.87, 1.41), 0.012), False, 'lightAmber', depth=0.10)
    c.end_patch(fillet_closed(rect(0.72, 1.27, 0.87, 1.62), 0.012), False, 'lightRear', depth=0.10)
    xb = bumper(c, False, 0.665, 0.25, 0.10, 'trim', 0.905, wrap=0.30, r=0.09)
    mk = G.mark()
    G.box((0.02, 0.20, 0.07), (xb - 0.004, 0.62, 0.68), 'lightRear', bev=0.01)
    G.mirror(mk)
    W = S['wheel']
    spare_wheel(c, (xr - 0.05 - W['w'] / 2, -0.12, 1.03))
    G.box((0.06, 0.22, 0.22), (xr - 0.04, -0.12, 1.03), 'trim', bev=0.02)
    plate(c, xr, 0.88, -1, y=0.50)
    G.box((0.03, 0.05, 0.16), (xr - 0.012, 0.66, 0.95), 'trim', bev=0.01)                    # door handle
    c.empties.update(lampFL=(xf, 0.63, 0.95), lampFR=(xf, -0.63, 0.95), lampRL=(xr, 0.79, 1.45), lampRR=(xr, -0.79, 1.45))
    # sides
    side_mirror(c, 0.62, belt + 0.10, 'modern', 'trim')
    door_handle(c, xB + 0.13, belt - 0.10, 'trim')
    door_handle(c, xC + 0.13, belt - 0.10, 'trim')
    side_strip(c, -0.76, 0.72, 0.78, h=0.07, t=0.014, mat='trim')
    roof_rails(c, -2.18, -0.60, h=0.055)
    wipers(c)
    antenna(c, 0.95, 0.80, h=0.6)


def spec_disco2():
    xr, xf, belt = -2.36, 1.98, 1.15

    def shell_mat(xc, seg, b):
        return 'paint2' if (seg in ('edge', 'top') and xr + 0.08 < xc < 0.34) else 'paint'
    return dict(
        wb=2.54, track=1.54, belt=belt,
        wheel=dict(R=0.375, w=0.25, rim=0.205, style='alloy', spokes=5, spoke_w=0.05),
        top=[(xr, 1.15, 0.0), (xr + 0.06, 1.90, 0.08), (-0.50, 1.915, 0.04), (-0.32, 1.845, 0.04), (0.34, 1.82, 0.07),
             (0.74, belt, 0.03), (1.4, 1.13, 1.5), (xf, 1.07, 0.06)],
        bot=[(xr, 0.66), (-2.0, 0.50), (1.75, 0.50), (xf, 0.60)],
        plan=[(xr, 0.87), (-1.5, 0.905), (0.6, 0.905), (xf, 0.86)], plan_r=(0.06, 0.10),
        tuck=0.035, barrel=0.012, r_rocker=0.04, r_sh=0.02, shelf=0.012, tumble=10, r_roof=0.08, r_hood=0.04,
        r_edge=[(xr, 0.03), (xr + 0.07, 0.20), (-0.52, 0.20), (-0.30, 0.08), (0.5, 0.08), (0.8, 0.04), (xf, 0.04)],
        crown_hood=0.015, crown_roof=0.02,
        x_cowl=0.74, x_head=0.34, z_floor=0.60,
        shell_mat=shell_mat,
        arch=dict(kind='round', r=0.46, zc=0.40, squash=0.95, flare=dict(style='flare', out=0.03, band=0.05, mat='trim')),
        colors=dict(paint=(0.02, 0.07, 0.25), paint2=(0.88, 0.88, 0.85)),
        design=design_disco2,
    )


def design_rangeclassic(c):
    """Range Rover Classic: floating roof on black pillars, clamshell bonnet with castellations, split tailgate."""
    S, b, G = c.S, c.b, c.G
    xr, xf, belt = b.xr, b.xf, S['belt']
    ez = b.edge_z(-0.5)
    xB, xC = -0.12, -1.02
    c.windshield(side=0.06, top=0.045, bot=0.035, r=0.05)
    c.side_glass(xB + 0.04, zb=0.03, zt=0.035, r=0.035)
    c.side_glass(xC + 0.04, xB - 0.04, zb=0.03, zt=0.035, r=0.035)
    c.side_glass(xr + 0.20, xC - 0.04, zb=0.03, zt=0.035, r=0.035, rear_top=0.09)
    c.window('YZ', fillet_closed([(-0.70, belt + 0.05), (0.70, belt + 0.05), (0.64, ez - 0.04), (-0.64, ez - 0.04)], 0.05), xr - 0.2, xr + 0.3)
    c.hatch(-0.92)
    zl, zd = 0.58, ez + 0.02
    c.door(xB, 0.62, zl, zd, follow=True)
    c.door(xC, xB, zl, zd, notch=arch_notch(c, xC, zl), skip_front=True)
    zc_ = belt - 0.06
    c.side_line([(0.705, zc_ + 0.005), (xf - 0.02, zc_ - 0.012)])                              # clamshell bonnet edge
    c.end_line([(-0.88, 1.03), (0.88, 1.03)], front=True)
    c.top_line([(0.75, -0.88), (0.75, 0.88)], 0.9, 1.4)
    c.end_line(rect(-0.74, 0.66, 0.74, 1.075), front=False, closed=True, r=0.03)              # lower tailgate
    c.side_line(rect(-2.12, 0.86, -2.00, 0.98), closed=True, r=0.02, sides=(-1,))
    # face: black grille panel, round lamps, indicator stacks, black bumper
    c.end_patch(fillet_closed(rect(0.775, 0.835, 0.865, 0.995), 0.008), True, 'lightAmber', depth=0.08)
    c.end_patch(rect(-0.765, 0.815, 0.765, 1.012), True, 'grille', sym=False, recess=0.018, wall='trim')
    round_lamp(c, (xf - 0.014, 0.62, 0.915), 0.088, bezel='trim', bz=0.018)
    grille_bars(c, -0.50, 0.50, 0.845, 0.985, 5, vertical=False, mat='trim', t=0.016, d=0.024)
    xb = bumper(c, True, 0.64, 0.13, 0.09, 'trim', 0.875, wrap=0.20, r=0.05)
    plate(c, xb, 0.64, 1, frame=False)
    G.box((0.05, 1.50, 0.11), (xf + 0.03, 0, 0.50), 'trim', bev=0.02)
    mk = G.mark()
    G.box((xf - 0.82, 0.13, 0.03), ((xf + 0.80) / 2, b.top_halfw(1.4) - 0.05, b.ztop(1.4) + 0.008), 'paint', bev=0.012, segs=2)   # castellation
    G.mirror(mk)
    # tail
    c.end_patch(fillet_closed(rect(0.755, 0.945, 0.855, 1.06), 0.008), False, 'lightAmber', depth=0.07)
    c.end_patch(fillet_closed(rect(0.755, 0.80, 0.855, 1.06), 0.008), False, 'lightRear', depth=0.07)
    xb = bumper(c, False, 0.64, 0.13, 0.09, 'trim', 0.87, wrap=0.18, r=0.05)
    plate(c, xr, 0.86, -1)
    G.box((0.022, 0.20, 0.03), (xr - 0.008, 0, 1.02), 'trim', bev=0.008)
    c.empties.update(lampFL=(xf, 0.62, 0.915), lampFR=(xf, -0.62, 0.915), lampRL=(xr, 0.80, 0.93), lampRR=(xr, -0.80, 0.93))
    # sides
    side_mirror(c, 0.60, belt + 0.08, 'modern', 'trim')
    door_handle(c, xB + 0.12, belt - 0.16, 'trim')
    door_handle(c, xC + 0.12, belt - 0.16, 'trim')
    side_strip(c, -0.80, 0.70, 0.80, h=0.045, t=0.012, mat='trim')
    wipers(c)
    antenna(c, 0.95, -0.82, h=0.7)


def spec_rangeclassic():
    xr, xf, belt = -2.26, 2.02, 1.10

    def shell_mat(xc, seg, b):
        if seg == 'green' and xr + 0.02 < xc < 0.36:          # black B / C / D pillars: the roof floats
            return 'trim'
        if seg in ('edge', 'top') and xc < xr + 0.10:         # black upper-tailgate frame
            return 'trim'
        return 'paint'
    return dict(
        wb=2.54, track=1.49, belt=belt,
        wheel=dict(R=0.365, w=0.215, rim=0.205, style='alloy', spokes=3, spoke_w=0.075),
        top=[(xr, 1.09, 0.0), (xr + 0.12, 1.755, 0.05), (-0.8, 1.78, 3.0), (0.40, 1.755, 0.05), (0.72, belt, 0.02),
             (1.4, 1.09, 0.0), (xf, 1.055, 0.03)],
        bot=[(xr, 0.66), (-1.95, 0.52), (1.80, 0.52), (xf, 0.60)],
        plan=[(xr, 0.85), (-1.5, 0.885), (0.6, 0.885), (xf, 0.86)], plan_r=(0.05, 0.06),
        tuck=0.03, barrel=0.012, r_rocker=0.035, r_sh=0.02, shelf=0.02, tumble=12, r_roof=0.05, r_hood=0.02,
        crown_hood=0.008, crown_roof=0.02,
        x_cowl=0.72, x_head=0.40, z_floor=0.62,
        shell_mat=shell_mat,
        arch=dict(kind='round', r=0.44, zc=0.42, squash=0.92, flare=dict(style='lip', mat='paint')),
        colors=dict(paint=(0.012, 0.055, 0.03)),
        design=design_rangeclassic,
    )


def design_defender90(c):
    """Land Rover Defender 90: flat panels, waist shelf, slab bonnet, eyebrow arches, snorkel, rack, rear spare."""
    S, b, G = c.S, c.b, c.G
    xr, xf, belt = b.xr, b.xf, S['belt']
    ez = b.edge_z(-0.5)
    c.windshield(side=0.07, top=0.05, bot=0.035, r=0.03)
    zb, zt = belt + 0.05, ez - 0.05
    c.side_glass(-0.22, zb=0.05, zt=0.05, r=0.03, apw=(0.09, 0.08))
    c.side_window(rect(-1.62, zb + 0.03, -0.42, zt - 0.05), r=0.04)                          # sliding side windows
    c.side_window(rect(-1.55, ez + 0.03, -0.50, ez + 0.095), r=0.025)                         # alpine lights
    c.window('YZ', fillet_closed(rect(-0.40, 1.33, 0.40, zt - 0.03), 0.04), xr - 0.2, xr + 0.3)
    c.hatch(-0.95)
    zl, zd = 0.64, ez + 0.01
    c.door(-0.30, 0.50, zl, zd, follow=True, r=0.02)
    c.end_line(rect(-0.52, 0.64, 0.52, ez - 0.02), front=False, closed=True, r=0.03, depth=0.10)
    # face: recessed grille between the wings, black lamp panels with round lamps
    c.end_patch(rect(-0.43, 0.80, 0.43, 1.15), True, 'grille', sym=False, recess=0.05, wall='trim')
    c.end_patch(fillet_closed(rect(0.455, 0.80, 0.765, 1.15), 0.012), True, 'trim')
    round_lamp(c, (xf, 0.612, 1.01), 0.088, bezel='under', bz=0.014)
    round_lamp(c, (xf, 0.552, 0.868), 0.034, lens='lightFront', bezel='under', bz=0.008, dome=0.012, segs=10)
    round_lamp(c, (xf, 0.672, 0.868), 0.034, lens='lightAmber', bezel='under', bz=0.008, dome=0.012, segs=10)
    for z in (0.92, 1.035):
        G.box((0.02, 0.86, 0.025), (xf - 0.038, 0, z), 'trim')
    for y in (-0.15, 0.15):
        G.box((0.02, 0.025, 0.35), (xf - 0.038, y, 0.975), 'trim')
    zh = b.ztop(1.2)
    G.box((xf - 0.585, 1.30, 0.05), ((xf + 0.615) / 2, 0, zh + 0.022), 'paint', bev=0.016, segs=2)      # slab bonnet
    G.box((0.03, 1.10, 0.03), (0.62, 0, zh + 0.05), 'trim', bev=0.008)                                   # scuttle vents
    xb = xf + 0.11
    G.box((0.09, 1.60, 0.12), (xf + 0.065, 0, 0.69), 'trim', bev=0.012)                                  # bumper
    G.tube([(xb, -0.36, 0.70), (xb + 0.04, -0.36, 1.06), (xb + 0.04, 0.36, 1.06), (xb, 0.36, 0.70)], 0.025, 'trim', sides=7, fillet=0.09, caps=False)
    G.tube([(xb + 0.03, -0.36, 0.90), (xb + 0.03, 0.36, 0.90)], 0.02, 'trim', sides=6, caps=False)
    plate(c, xb + 0.0, 0.69, 1, frame=False)
    # tail: stacked round lamps, cross-member, spare on the door
    round_lamp(c, (xr, 0.70, 1.03), 0.04, axis='-X', lens='lightRear', bezel='under', bz=0.008, dome=0.012, segs=10)
    round_lamp(c, (xr, 0.70, 0.915), 0.04, axis='-X', lens='lightAmber', bezel='under', bz=0.008, dome=0.012, segs=10)
    G.box((0.07, 1.56, 0.11), (xr - 0.02, 0, 0.615), 'trim', bev=0.012)
    W = S['wheel']
    spare_wheel(c, (xr - 0.05 - W['w'] / 2, -0.08, 1.02))
    G.box((0.06, 0.22, 0.22), (xr - 0.04, -0.08, 1.02), 'trim', bev=0.02)
    plate(c, xr - 0.06, 0.615, -1, y=0.42, frame=False)
    hingep = [(xr - 0.004, sg * 0.50, z) for sg in (1,) for z in (0.80, 1.20, 1.60)]
    for p_ in hingep:
        G.box((0.02, 0.08, 0.035), p_, 'trim', bev=0.005)
    c.empties.update(lampFL=(xf, 0.612, 1.01), lampFR=(xf, -0.612, 1.01), lampRL=(xr, 0.70, 1.03), lampRR=(xr, -0.70, 1.03))
    # sides
    hinges(c, [(0.505, 0.82), (0.505, 1.12)])
    side_mirror(c, 0.50, belt + 0.16, 'round', 'trim')
    door_handle(c, -0.20, belt - 0.15, 'trim', 'push')
    c.side_patch(fillet_closed(rect(0.78, belt - 0.21, 1.10, belt - 0.12), 0.01), 'grille', sides=(-1,), recess=0.008, wall='trim')   # wing air intake
    snorkel(c, side=-1)
    roof_rack(c, -1.74, 0.36, b.top_halfw(-0.8) + 0.05, h=0.12, slats=(-1.62, -0.30, -0.13, 0.04, 0.21), legs=4)
    wipers(c)
    antenna(c, 0.75, 0.74, h=0.7)


def spec_defender90():
    xr, xf, belt = -1.88, 1.73, 1.215

    def shell_mat(xc, seg, b):
        return 'paint2' if (seg in ('edge', 'top') and xr + 0.05 < xc < 0.44) else 'paint'
    return dict(
        wb=2.36, track=1.486, belt=belt,
        wheel=dict(R=0.395, w=0.235, rim=0.205, style='steel', spokes=8, cap=False, lugs=15),
        top=[(xr, 1.20, 0.0), (xr + 0.03, 1.955, 0.06), (-0.7, 1.975, 0.0), (0.44, 1.955, 0.06), (0.58, belt + 0.01, 0.01),
             (0.63, 1.185, 0.0), (xf, 1.175, 0.02)],
        bot=[(xr, 0.62), (xr + 0.08, 0.60), (xf - 0.08, 0.60), (xf, 0.62)],
        plan=[(xr, 0.79), (xf, 0.79)], plan_r=(0.03, 0.03),
        tuck=0.0, barrel=0.0, r_rocker=0.02, r_sh=0.012, shelf=0.05, tumble=4, r_roof=0.11, r_hood=0.02,
        crown_hood=0.004, crown_roof=0.012,
        x_cowl=0.58, x_head=0.44, z_floor=0.70,
        shell_mat=shell_mat,
        arch=dict(kind='trap', bot=0.50, top=0.43, z=0.93, rc=0.04, flare=dict(style='box', out=0.075, band=0.045, mat='trim')),
        interior=dict(dash_back=0.10, dash_d=0.26, seat_back=0.80),
        colors=dict(paint=(0.86, 0.58, 0.035), paint2=(0.88, 0.88, 0.85), rim=((0.82, 0.82, 0.78), 0.0, 0.45)),
        design=design_defender90,
    )


def design_wranglerTJ(c):
    """Jeep Wrangler TJ: seven-slot grille, round lamps, tapering bonnet between flat flared fenders, hard top."""
    S, b, G = c.S, c.b, c.G
    xr, xf, belt = b.xr, b.xf, S['belt']
    ez = b.edge_z(-0.6)
    c.windshield(side=0.06, top=0.05, bot=0.04, r=0.04)
    c.side_glass(-0.40, zb=0.04, zt=0.045, r=0.04)
    c.side_window([(-1.60, belt + 0.05), (-0.56, belt + 0.05), (-0.56, ez - 0.05), (-1.53, ez - 0.05)], r=0.06)
    c.window('YZ', fillet_closed([(-0.56, belt + 0.07), (0.56, belt + 0.07), (0.52, ez - 0.05), (-0.52, ez - 0.05)], 0.06), xr - 0.2, xr + 0.3)
    c.hatch(-0.86)
    zl, zd = 0.60, ez + 0.02
    c.door(-0.47, 0.50, zl, zd, follow=True)
    c.top_line([(0.64, -0.655), (xf - 0.03, -0.45), (xf - 0.03, 0.45), (0.64, 0.655)], 0.9, 1.4, closed=True, r=0.03)
    c.end_line(rect(-0.60, 0.62, 0.60, belt - 0.03), front=False, closed=True, r=0.03)
    # face: seven slots + round sealed beams in the grille panel
    for i in range(7):
        y = (i - 3) * 0.066
        c.end_patch(fillet_closed(rect(y - 0.021, 0.72, y + 0.021, 1.005), 0.02), True, 'grille', sym=False, recess=0.02, wall='trim')
    round_lamp(c, (xf, 0.345, 0.915), 0.085, bz=0.012)
    G.box((0.10, 1.48, 0.10), (xf + 0.075, 0, 0.555), 'trim', bev=0.02, segs=2)                # bumper bar
    tow_hooks(c, xf + 0.09, 0.62, ys=(0.30,))
    plate(c, xf + 0.125, 0.555, 1, frame=False)
    # flat front fenders with plastic flares, marker lamps under their tips
    fender(c, [(0.55, 0.60), (0.61, 0.885), (1.56, 0.885), (1.74, 0.80)], 0.735, t=0.03, r=[0, 0.05, 0.08, 0], flare=0.10)
    mk = G.mark()
    G.box((0.03, 0.12, 0.055), (1.725, 0.62, 0.765), 'lightAmber', bev=0.008)
    G.box((0.03, 0.02, 0.07), (1.42, b.halfw(1.42) + 0.006, 1.03), 'trim', bev=0.006)          # bonnet latch
    G.box((0.05, 0.02, 0.03), (0.62, 0.50, b.ztop(0.62) + 0.012), 'trim', bev=0.006)           # screen hinge
    G.mirror(mk)
    # tail: box lamps, bumper, spare on the tailgate
    rect_lamp(c, 0.645, 0.93, 0.09, 0.15, front=False, lens='lightRear', bezel='trim', d=0.05)
    G.box((0.09, 1.40, 0.09), (xr - 0.065, 0, 0.555), 'trim', bev=0.02, segs=2)
    W = S['wheel']
    spare_wheel(c, (xr - 0.07 - W['w'] / 2, -0.08, 0.99))
    G.box((0.08, 0.22, 0.22), (xr - 0.05, -0.08, 0.99), 'trim', bev=0.02)
    plate(c, xr, 0.74, -1, y=0.42)
    c.empties.update(lampFL=(xf, 0.345, 0.915), lampFR=(xf, -0.345, 0.915), lampRL=(xr, 0.645, 0.93), lampRR=(xr, -0.645, 0.93))
    # sides
    hinges(c, [(0.505, 0.80), (0.505, 1.07)])
    side_mirror(c, 0.47, belt + 0.12, 'round', 'trim')
    door_handle(c, -0.36, belt - 0.12, 'trim', 'push')
    c.side_line(rect(-1.30, 0.98, -1.18, 1.10), closed=True, r=0.03, sides=(1,))               # fuel filler
    wipers(c)
    antenna(c, 0.74, -0.60, h=0.75)


def spec_wranglerTJ():
    xr, xf, belt = -1.74, 1.70, 1.15

    def shell_mat(xc, seg, b):
        return 'paint2' if (seg in ('green', 'edge', 'top') and xc < 0.33) else 'paint'
    return dict(
        wb=2.373, track=1.47, belt=belt,
        wheel=dict(R=0.375, w=0.24, rim=0.19, style='alloy', spokes=5, spoke_w=0.05),
        top=[(xr, 1.13, 0.0), (xr + 0.07, 1.755, 0.07), (-0.6, 1.775, 3.0), (0.33, 1.745, 0.05), (0.60, 1.17, 0.02),
             (1.2, 1.15, 2.0), (xf, 1.09, 0.03)],
        bot=[(xr, 0.58), (xr + 0.15, 0.52), (0.50, 0.52), (0.66, 0.62), (xf, 0.62)],
        plan=[(xr, 0.735), (0.50, 0.735), (0.62, 0.70), (xf, 0.49)], plan_r=(0.05, 0.03),
        tuck=0.0, barrel=0.0, r_rocker=0.02, r_sh=0.012, shelf=0.02, tumble=8, r_roof=0.06, r_hood=0.03,
        crown_hood=0.012, crown_roof=0.015,
        x_cowl=0.60, x_head=0.33, z_floor=0.60,
        shell_mat=shell_mat,
        arch=dict(kind='trap', bot=0.50, top=0.40, z=0.87, rc=0.10, flare=dict(style='box', out=0.10, band=0.05, mat='trim')),
        arch_front=dict(cut=False),
        interior=dict(seat_back=0.86),
        colors=dict(paint=(0.035, 0.24, 0.085), paint2=((0.025, 0.025, 0.027), 0.0, 0.55, dict(coat=0.0))),
        design=design_wranglerTJ,
    )


def design_willys(c):
    """Willys / Jeep CJ-5: open tub with door cut-outs, round-nosed fenders, slotted grille, upright screen, roll bar."""
    S, b, G = c.S, c.b, c.G
    xr, xf = b.xr, b.xf
    rail, zf = S['rail'], S['z_floor']
    c.kind = 'open'
    c.open_top(xr + 0.035, 0.36, inset=0.035, r=0.04)
    c.hole('XZ', fillet_closed([(-0.44, 1.2), (-0.40, 0.74), (0.20, 0.70), (0.34, 1.2)], [0, 0.14, 0.12, 0]), -1.7, 1.7)
    c.empties['mount'] = (-0.84, 0.0, zf)
    c.top_line([(0.46, -0.60), (xf - 0.08, -0.42), (xf - 0.08, 0.42), (0.46, 0.60)], 0.8, 1.3, closed=True, r=0.03)
    c.end_line(rect(-0.50, 0.60, 0.50, rail - 0.10), front=False, closed=True, r=0.03)
    # windscreen frame hinged on the cowl, single pane
    x0, z0, x1, z1, hw = 0.44, b.ztop(0.44) + 0.012, 0.33, 1.60, 0.56
    L = math.hypot(x1 - x0, z1 - z0)
    P = lambda y, s_: (lerp(x0, x1, s_ / L), y, lerp(z0, z1, s_ / L))
    G.tube([P(y, s_) for y, s_ in fillet_closed([(-hw, 0.0), (hw, 0.0), (hw, L), (-hw, L)], 0.05, 3)], 0.021, 'paint', sides=6, closed=True, caps=False)
    glass_pane(c, [P(-hw + 0.01, 0.015), P(hw - 0.01, 0.015), P(hw - 0.01, L - 0.015), P(-hw + 0.01, L - 0.015)])
    mk = G.mark()
    G.box((0.05, 0.03, 0.05), (x0 + 0.01, hw + 0.01, z0 + 0.01), 'trim', bev=0.008)            # frame pivots
    G.tube([P(0.22, L - 0.02), P(0.38, L * 0.45)], 0.006, 'trim', sides=4)                     # wipers hang from the top rail
    G.mirror(mk)
    # face
    for i in range(7):
        y = (i - 3) * 0.058
        c.end_patch(fillet_closed(rect(y - 0.017, 0.63, y + 0.017, 0.885), 0.016), True, 'grille', sym=False, recess=0.02, wall='trim')
    round_lamp(c, (xf, 0.30, 0.795), 0.078, bz=0.011)
    round_lamp(c, (xf, 0.30, 0.662), 0.028, lens='lightAmber', bz=0.006, dome=0.01, segs=10)
    G.box((0.07, 1.36, 0.09), (xf + 0.085, 0, 0.535), 'trim', bev=0.008)                       # bumper
    mk = G.mark()
    G.box((0.12, 0.05, 0.07), (xf + 0.01, 0.33, 0.535), 'under')
    G.box((0.03, 0.02, 0.06), (1.20, b.halfw(1.20) + 0.006, 0.96), 'trim', bev=0.006)          # bonnet catch
    G.mirror(mk)
    plate(c, xf + 0.12, 0.535, 1, y=-0.30, frame=False)
    fender(c, [(0.36, 0.62), (0.44, 0.865), (1.28, 0.865), (1.56, 0.66)], 0.72, t=0.025, r=[0, 0.06, 0.24, 0])
    # tail: spare, jerry can, small round lamps
    W = S['wheel']
    spare_wheel(c, (xr - 0.04 - W['w'] / 2, -0.16, 0.90))
    G.box((0.05, 0.18, 0.18), (xr - 0.03, -0.16, 0.90), 'trim', bev=0.02)
    G.box((0.14, 0.33, 0.45), (xr - 0.085, 0.40, 0.88), 'paint', bev=0.035, segs=2)            # jerry can
    G.box((0.05, 0.10, 0.04), (xr - 0.085, 0.40, 1.12), 'paint', bev=0.012)
    G.box((0.02, 0.37, 0.03), (xr - 0.16, 0.40, 0.90), 'trim')
    round_lamp(c, (xr, 0.625, 0.84), 0.04, axis='-X', lens='lightRear', bezel='trim', bz=0.008, dome=0.012, segs=10)
    mk = G.mark()
    G.box((0.06, 0.20, 0.07), (xr - 0.035, 0.50, 0.56), 'trim', bev=0.01)                      # bumperettes
    G.mirror(mk)
    c.empties.update(lampFL=(xf, 0.30, 0.795), lampFR=(xf, -0.30, 0.795), lampRL=(xr, 0.625, 0.84), lampRR=(xr, -0.625, 0.84))
    # roll bar, mirror, grab handles
    roll_bar(c, -0.40, 0.585, zf, 1.56, r=0.028, braces=(-1.18, 0.87))
    G.tube([(x0, hw + 0.02, z0 + 0.25), (x0 + 0.02, hw + 0.16, z0 + 0.30), (x0 + 0.02, hw + 0.18, z0 + 0.36)], 0.007, 'trim', sides=5, fillet=0.03)
    G.lathe([(0.065, 0.0), (0.06, 0.02), (0.0, 0.024)], 'trim', loc=(x0 + 0.02, hw + 0.18, z0 + 0.42), axis='X', segs=10)
    G.poly([(x0 + 0.018, hw + 0.18 + 0.055 * math.cos(a), z0 + 0.42 + 0.055 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 10, endpoint=False)],
           'chrome', facing=(-1, 0, 0))


def spec_willys():
    xr, xf, rail = -1.50, 1.52, 0.98
    return dict(
        wb=2.057, track=1.25, belt=0.96, rail=rail,
        wheel=dict(R=0.355, w=0.17, rim=0.205, style='steel', spokes=5, cap=False, lugs=13),
        top=[(xr, 0.86, 0.0), (xr + 0.03, rail, 0.02), (0.38, rail, 0.0), (0.44, 1.03, 0.03), (1.30, 1.00, 0.8), (xf, 0.93, 0.07)],
        bot=[(xr, 0.56), (xr + 0.12, 0.50), (0.40, 0.50), (0.52, 0.58), (xf, 0.58)],
        plan=[(xr, 0.70), (0.38, 0.70), (0.50, 0.63), (xf, 0.45)], plan_r=(0.06, 0.03),
        tuck=0.0, barrel=0.0, r_rocker=0.02, r_sh=0.01, shelf=0.0, tumble=0, r_roof=0.03, r_hood=0.035,
        crown_hood=0.012, crown_roof=0.012,
        x_cowl=0.42, x_head=0.32, z_floor=0.58,
        inner_mat=lambda x, z: 'paint',
        arch=dict(kind='round', r=0.42, zc=0.40, squash=0.95, flare=dict(style='lip', mat='paint')),
        arch_front=dict(cut=False),
        interior=dict(seat_mat='canvas', headrest=False, back_h=0.44, console=False, dash_mat='paint', dash_back=0.10,
                      dash_d=0.16, dash_h=0.20, seat_back=0.62, wheel_r=0.20, floor_mat='paint'),
        colors=dict(paint=((0.115, 0.125, 0.055), 0.0, 0.55, dict(coat=0.15, coat_rough=0.3)),
                    rim=((0.10, 0.11, 0.05), 0.0, 0.55), canvas=(0.34, 0.29, 0.19)),
        design=design_willys,
    )


def design_bronco21(c):
    """2021 Ford Bronco Badlands (four-door): round lamps in a full-width grille bar, black flares and top, rear spare."""
    S, b, G = c.S, c.b, c.G
    xr, xf, belt = b.xr, b.xf, S['belt']
    ez = b.edge_z(-0.5)
    xB, xC = -0.04, -1.04
    c.windshield(side=0.065, top=0.05, bot=0.04, r=0.05)
    c.side_glass(xB + 0.045, r=0.035)
    c.side_glass(xC + 0.045, xB - 0.045, r=0.035)
    c.side_glass(-2.08, xC - 0.05, r=0.05, rear_top=0.06)
    c.window('YZ', fillet_closed(rect(-0.64, belt + 0.14, 0.64, ez - 0.05), 0.05), xr - 0.2, xr + 0.3)
    c.hatch(-0.92)
    zl, zd = 0.62, ez + 0.02
    c.door(xB, 0.80, zl, zd, follow=True)
    c.door(xC, xB, zl, zd, notch=arch_notch(c, xC, zl), skip_front=True)
    c.top_line([(0.90, -0.84), (xf - 0.06, -0.80), (xf - 0.06, 0.80), (0.90, 0.84)], 1.0, 1.5, closed=True, r=0.05)
    c.end_line(rect(-0.72, 0.72, 0.72, 1.17), front=False, closed=True, r=0.04)
    c.side_line(rect(-2.16, 0.98, -2.04, 1.10), closed=True, r=0.03, sides=(1,))
    # face: one wide black grille, round lamps at its ends joined by a bar
    c.end_patch(fillet_closed(rect(-0.79, 0.87, 0.79, 1.115), 0.07), True, 'grille', sym=False, recess=0.022, wall='trim')
    round_lamp(c, (xf - 0.016, 0.62, 0.9925), 0.098, bezel='trim', bz=0.016)
    G.box((0.03, 0.98, 0.06), (xf - 0.012, 0, 0.9925), 'trim', bev=0.012)
    mk = G.mark()
    G.box((0.012, 0.15, 0.016), (xf + 0.004, 0.415, 0.9925), 'lightFront')                      # daytime-running bars
    G.box((0.012, 0.05, 0.016), (xf + 0.004, 0.745, 0.9925), 'lightAmber')
    G.mirror(mk)
    for z in (0.915, 0.945, 1.04, 1.07):
        G.box((0.014, 0.98, 0.01), (xf - 0.017, 0, z), 'trim')
    xb = bumper(c, True, 0.665, 0.17, 0.12, 'trim', 0.90, wrap=0.12, r=0.05)
    mk = G.mark()
    G.box((0.02, 0.12, 0.05), (xb + 0.002, 0.66, 0.675), 'lightFront', bev=0.008)                # fog lamps
    G.box((0.11, 0.035, 0.04), (xf - 0.16, b.top_halfw(xf - 0.2) - 0.02, b.ztop(xf - 0.16) + 0.014), 'trim', bev=0.01)   # trail sights
    G.mirror(mk)
    tow_hooks(c, xb - 0.03, 0.775, ys=(0.36,))
    G.box((0.20, 0.90, 0.03), (xf + 0.02, 0, 0.55), 'under', R=rot(0, -18, 0))
    plate(c, xb, 0.665, 1, frame=False)
    # tail
    c.end_patch(fillet_closed(rect(0.745, 0.99, 0.865, 1.17), 0.015), False, 'lightRear', border='trim', bw=0.012, depth=0.08)
    xb = bumper(c, False, 0.665, 0.16, 0.09, 'trim', 0.90, wrap=0.10, r=0.05)
    W = S['wheel']
    spare_wheel(c, (xr - 0.06 - W['w'] / 2, 0.0, 1.08))
    G.box((0.07, 0.24, 0.24), (xr - 0.04, 0, 1.08), 'trim', bev=0.02)
    plate(c, xb, 0.665, -1, y=0.50, frame=False)
    c.empties.update(lampFL=(xf, 0.62, 0.99), lampFR=(xf, -0.62, 0.99), lampRL=(xr, 0.805, 1.08), lampRR=(xr, -0.805, 1.08))
    # sides
    side_mirror(c, 0.80, belt + 0.10, 'modern', 'trim')
    door_handle(c, xB + 0.13, belt - 0.10, 'trim')
    door_handle(c, xC + 0.13, belt - 0.10, 'trim')
    side_strip(c, -0.88, 0.86, 0.60, h=0.07, t=0.05, mat='trim')                                 # rock rails
    wipers(c)


def spec_bronco21():
    xr, xf, belt = -2.25, 2.17, 1.20

    def shell_mat(xc, seg, b):
        return 'paint2' if (seg in ('green', 'edge', 'top') and xc < 0.55) else 'paint'
    return dict(
        wb=2.95, track=1.65, belt=belt,
        wheel=dict(R=0.42, w=0.285, rim=0.215, style='alloy', spokes=8, spoke_w=0.028, nuts=6, lugs=16),
        top=[(xr, 1.19, 0.0), (xr + 0.05, 1.845, 0.07), (-0.9, 1.865, 0.0), (0.55, 1.845, 0.06), (0.85, 1.215, 0.02),
             (1.6, 1.205, 0.0), (xf, 1.17, 0.04)],
        bot=[(xr, 0.68), (xr + 0.2, 0.56), (xf - 0.25, 0.56), (xf, 0.66)],
        plan=[(xr, 0.88), (-1.7, 0.90), (0.9, 0.90), (xf, 0.885)], plan_r=(0.07, 0.08),
        tuck=0.03, barrel=0.008, r_rocker=0.04, r_sh=0.025, shelf=0.02, tumble=13, r_roof=0.06, r_hood=0.04,
        crown_hood=0.012, crown_roof=0.018,
        x_cowl=0.85, x_head=0.55, z_floor=0.66,
        shell_mat=shell_mat,
        arch=dict(kind='trap', bot=0.60, top=0.46, z=0.96, rc=0.15, flare=dict(style='box', out=0.065, band=0.07, mat='trim')),
        colors=dict(paint=(0.23, 0.28, 0.21), paint2=((0.022, 0.022, 0.024), 0.0, 0.5, dict(coat=0.0)),
                    rim=((0.05, 0.05, 0.055), 0.6, 0.38)),
        design=design_bronco21,
    )


SPECS = {
    "bronco96": spec_bronco96,
    "wranglerTJ": spec_wranglerTJ,
    "runner5g": spec_runner5g,
    "disco2": spec_disco2,
    "cherokeeXJ": spec_cherokeeXJ,
    "bronco21": spec_bronco21,
    "runner3g": spec_runner3g,
    "defender90": spec_defender90,
    "willys": spec_willys,
    "bronco66": spec_bronco66,
    "rangeclassic": spec_rangeclassic,
    "runner85": spec_runner85,
}


# =============================================================================
# finishing, export, validation, previews
# =============================================================================
def link(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob


def finish_mesh(G, name, ref=None, ao=None):
    """Triangulate, UV, compact the material slots, weighted normals (+ reference normals for the shell skin).
    ao: list of (wheel mesh, position) occluders -> bake ambient occlusion into a colour attribute."""
    bm = G.bm
    bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=bm.edges[:])
    bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method='BEAUTY', ngon_method='BEAUTY')
    bm.verts.index_update()
    seen, kill = set(), []
    for f in bm.faces:                                  # drop zero-area and doubled-up sliver triangles
        k = frozenset(v.index for v in f.verts)
        if k in seen or f.calc_area() < 1e-10:
            kill.append(f)
        seen.add(k)
    if kill:
        bmesh.ops.delete(bm, geom=kill, context='FACES_ONLY')
    bm.normal_update()
    for f in bm.faces:                                  # box-projected UVs, 1 unit per metre
        if f[G.flag] == 2:
            continue
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for l in f.loops:
            p = l.vert.co
            l[G.uv].uv = (p.x, p.y) if (az >= ax and az >= ay) else ((p.y, p.z) if ax >= ay else (p.x, p.z))
    used = sorted({f.material_index for f in bm.faces})
    remap = {o: i for i, o in enumerate(used)}
    for f in bm.faces:
        f.material_index = remap[f.material_index]
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    for o in used:
        me.materials.append(MATS[MAT_ORDER[o]])
    me.set_sharp_from_angle(angle=math.radians(50))
    ob = link(bpy.data.objects.new(name, me))
    mod = ob.modifiers.new("wn", 'WEIGHTED_NORMAL')
    mod.keep_sharp, mod.weight, mod.mode = True, 50, 'FACE_AREA'
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    me2 = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    ob.data = me2
    bpy.data.meshes.remove(me)
    me2.name = name
    if ref is not None:
        transfer_shell_normals(me2, ref)
    if ao is not None:
        bake_ao(me2, ao)
    if "flag" in me2.attributes:
        me2.attributes.remove(me2.attributes["flag"])
    return ob


def transfer_shell_normals(me, ref):
    """Give the cut-up body skin the smooth normals of the uncut loft, so panel gaps, window
    openings and boolean n-gons do not disturb the reflections."""
    ref.set_sharp_from_angle(angle=math.radians(50))
    rbm = bmesh.new()
    rbm.from_mesh(ref)
    bvh = BVHTree.FromBMesh(rbm)
    rcn = [Vector(n.vector) for n in ref.corner_normals]
    normals = [Vector(n.vector) for n in me.corner_normals]
    flags = me.attributes["flag"].data
    for p in me.polygons:
        if flags[p.index].value != 1:
            continue
        cen = Vector(p.center)
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            loc, nrm, fi, dist = bvh.find_nearest(co + (cen - co) * 0.03)
            if fi is None or dist > 0.004:
                continue
            rp = ref.polygons[fi]
            wts = poly_3d_calc([ref.vertices[v].co for v in rp.vertices], loc)
            n = Vector((0, 0, 0))
            for l, w in zip(rp.loop_indices, wts):
                n += rcn[l] * w
            if n.length > 1e-6:
                normals[li] = n.normalized()
    me.normals_split_custom_set([tuple(n) for n in normals])
    rbm.free()


AO_DMAX = 1.6          # occluders further away than this do not count; nearer ones count more
AO_FLOOR = 0.18        # darkest vertex colour
AO_RAYS = 32


def bake_ao(me, wheels, rays=AO_RAYS):
    """Ambient occlusion as a face-corner colour attribute (exported as COLOR_0, linear grey).

    One sample per smooth vertex fan: the sample point is pulled a little toward the fan's faces
    (so box corners buried in a neighbouring part do not go black) and `rays` cosine-weighted rays
    are cast against the body (glass is see-through), the four wheels and the ground plane.
    The lofted outer skin is sampled 5 cm off the surface and at half strength: its boolean-cut
    triangles are long, so it only receives the soft large-scale shading (ground, spare, rack) and
    stuck-on details cannot smear dark streaks across the paint.  Lenses and glass stay white."""
    names = [m.name for m in me.materials]
    white = {i for i, n in enumerate(names) if n in ('glass', 'lightFront', 'lightRear', 'lightAmber')}
    glass = names.index('glass') if 'glass' in names else -1
    V = [tuple(v.co) for v in me.vertices]
    P = [tuple(p.vertices) for p in me.polygons if p.material_index != glass]
    for wm, loc in wheels:
        n0 = len(V)
        V += [tuple(v.co + Vector(loc)) for v in wm.vertices]
        P += [tuple(n0 + i for i in p.vertices) for p in wm.polygons]
    n0 = len(V)
    V += [(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)]
    P.append((n0, n0 + 1, n0 + 2, n0 + 3))
    bvh = BVHTree.FromPolygons(V, P)
    cn = [Vector(n.vector) for n in me.corner_normals]
    flags = me.attributes["flag"].data
    fans = {}                                           # (vertex, normal) -> [sum of face centres, count, loops, normal, skin]
    for p in me.polygons:
        if p.material_index in white:
            continue
        cen, skin = Vector(p.center), flags[p.index].value == 1
        for li in p.loop_indices:
            n = cn[li]
            key = (me.loops[li].vertex_index, round(n.x, 2), round(n.y, 2), round(n.z, 2))
            f = fans.get(key)
            if f is None:
                f = fans[key] = [Vector((0, 0, 0)), 0, [], n, False]
            f[0] += cen
            f[1] += 1
            f[2].append(li)
            f[4] = f[4] or skin
    ga = math.pi * (3.0 - math.sqrt(5.0))               # sunflower pattern: fixed, so AO varies smoothly
    hemi = [(math.sqrt((i + 0.5) / rays) * math.cos(i * ga), math.sqrt((i + 0.5) / rays) * math.sin(i * ga),
             math.sqrt(1.0 - (i + 0.5) / rays)) for i in range(rays)]
    out = np.ones(len(me.loops), dtype=np.float32)
    for key, (csum, cnt, loops, n, skin) in fans.items():
        if n.length < 0.5:
            continue
        co = me.vertices[key[0]].co
        pos = co + (csum / cnt - co) * 0.22 + n * (0.05 if skin else 0.012)
        t = n.cross((0.0, 0.0, 1.0)) if abs(n.z) < 0.7 else n.cross((1.0, 0.0, 0.0))
        t.normalize()
        b = n.cross(t)
        occ = 0.0
        for hx, hy, hz in hemi:
            hit = bvh.ray_cast(pos, t * hx + b * hy + n * hz, AO_DMAX)
            if hit[0] is not None:
                occ += 1.0 - (hit[3] / AO_DMAX) ** 2
        a = 1.0 - occ / rays
        if skin:
            a = 1.0 - 0.5 * (1.0 - a)
        out[loops] = AO_FLOOR + (1.0 - AO_FLOOR) * a
    attr = me.color_attributes.new("ao", 'FLOAT_COLOR', 'CORNER')
    col = np.ones((len(me.loops), 4), dtype=np.float32)
    col[:, :3] = out[:, None]
    attr.data.foreach_set("color", col.ravel())
    me.color_attributes.active_color = attr
    me.color_attributes.render_color_index = me.color_attributes.active_color_index


def read_glb_json(path):
    import struct, json
    with open(path, 'rb') as f:
        data = f.read()
    clen = struct.unpack('<I', data[12:16])[0]
    return json.loads(data[20:20 + clen]), len(data)


def validate_glb(path):
    """Check the export contract straight from the GLB: names, hierarchy, materials, triangles, bounds."""
    js, size = read_glb_json(path)
    nodes = js['nodes']
    tris, lo, hi, problems = 0, [1e9] * 3, [-1e9] * 3, []
    pos = {}

    def walk(i, T, parent):
        nonlocal tris
        n = nodes[i]
        t = n.get('translation', [0, 0, 0])
        T2 = [T[k] + t[k] for k in range(3)]
        pos[n.get('name')] = (T2, parent)
        if 'mesh' in n:
            if 'rotation' in n or 'scale' in n:
                problems.append("transform on " + n['name'])
            for pr in js['meshes'][n['mesh']]['primitives']:
                tris += js['accessors'][pr['indices']]['count'] // 3
                a = js['accessors'][pr['attributes']['POSITION']]
                for k in range(3):
                    lo[k] = min(lo[k], a['min'][k] + T2[k])
                    hi[k] = max(hi[k], a['max'][k] + T2[k])
        for ch in n.get('children', []):
            walk(ch, T2, n.get('name'))
    roots = js['scenes'][0]['nodes']
    for r in roots:
        walk(r, [0, 0, 0], None)
    if len(roots) != 1 or nodes[roots[0]].get('name') != 'rig':
        problems.append("root is not a single 'rig' node")
    need = ['body', 'wheel_frontLeft', 'wheel_frontRight', 'wheel_backLeft', 'wheel_backRight', 'mount',
            'lampFL', 'lampFR', 'lampRL', 'lampRR', 'exhaust']
    for nme in need:
        if nme not in pos:
            problems.append("missing node " + nme)
        elif pos[nme][1] != 'rig':
            problems.append(nme + " is not a child of rig")
    mats = [m['name'] for m in js.get('materials', [])]
    for m in mats:
        if m not in MAT_ORDER:
            problems.append("unexpected material " + m)
    if len(set(mats)) != len(mats):
        problems.append("duplicate materials")
    if 'wheel_frontLeft' in pos and 'wheel_frontRight' in pos:
        fl, fr = pos['wheel_frontLeft'][0], pos['wheel_frontRight'][0]
        if not (fl[0] > 0 and fl[2] < 0 and fr[2] > 0):
            problems.append("wheel orientation wrong: FL %s FR %s" % (fl, fr))
        wm = {nodes[i]['mesh'] for i in range(len(nodes)) if nodes[i].get('name', '').startswith('wheel_')}
        if len(wm) != 1:
            problems.append("wheels do not share one mesh")
    if abs(lo[1]) > 0.01:
        problems.append("tyres not on Y=0 (min y %.3f)" % lo[1])
    if js.get('extensionsUsed') and any('draco' in e.lower() or 'meshopt' in e.lower() for e in js['extensionsUsed']):
        problems.append("compressed")
    if js.get('images') or js.get('textures'):
        problems.append("has textures")
    has_col = any('COLOR_0' in pr['attributes'] for m in js['meshes'] for pr in m['primitives'])
    return dict(tris=tris, size=size, lo=lo, hi=hi, dims=[hi[0] - lo[0], hi[2] - lo[2], hi[1] - lo[1]],
                mount=pos.get('mount', [None])[0], materials=mats, color0=has_col, problems=problems)


def export_glb(path, ao=True):
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_yup=True, export_apply=False,
                              export_texcoords=True, export_normals=True, export_materials='EXPORT',
                              export_animations=False, export_cameras=False, export_lights=False,
                              export_draco_mesh_compression_enable=False,
                              export_vertex_color='ACTIVE' if ao else 'NONE',
                              export_all_vertex_colors=False, export_active_vertex_color_when_no_material=True,
                              export_extras=False)


def render_previews(vid, out_dir, samples=48, debug=False):
    """Cycles (CPU) beauty shots under the HDRI: front 3/4, rear 3/4 and side."""
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.03
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    sc.cycles.max_bounces, sc.cycles.transparent_max_bounces = 6, 12
    sc.cycles.caustics_reflective = sc.cycles.caustics_refractive = False
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 960, 540, 100
    sc.render.image_settings.file_format = 'PNG'
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Medium High Contrast'
    w = bpy.data.worlds.new("hdri")
    w.use_nodes = True
    sc.world = w
    nt = w.node_tree
    env = nt.nodes.new('ShaderNodeTexEnvironment')
    env.image = bpy.data.images.load(HDRI)
    mp, tc = nt.nodes.new('ShaderNodeMapping'), nt.nodes.new('ShaderNodeTexCoord')
    mp.inputs['Rotation'].default_value = (0, 0, math.radians(200))
    nt.links.new(tc.outputs['Generated'], mp.inputs['Vector'])
    nt.links.new(mp.outputs['Vector'], env.inputs['Vector'])
    nt.links.new(env.outputs['Color'], nt.nodes['Background'].inputs['Color'])
    nt.nodes['Background'].inputs['Strength'].default_value = 1.0
    # ground
    gm = bpy.data.materials.new("ground")
    gm.use_nodes = True
    gb = gm.node_tree.nodes["Principled BSDF"]
    gb.inputs["Base Color"].default_value = (0.22, 0.22, 0.21, 1)
    gb.inputs["Roughness"].default_value = 0.85
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=60.0)
    me = bpy.data.meshes.new("ground")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(gm)
    link(bpy.data.objects.new("ground", me))
    # nicer glass for the previews only (the GLB keeps the plain alpha-blended Principled)
    g = MATS['glass']
    nt = g.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    mix = nt.nodes.new('ShaderNodeMixShader')
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    gl = nt.nodes.new('ShaderNodeBsdfGlossy')
    fr = nt.nodes.new('ShaderNodeFresnel')
    tr.inputs['Color'].default_value = (0.72, 0.80, 0.80, 1)
    gl.inputs['Roughness'].default_value = 0.02
    fr.inputs['IOR'].default_value = 1.6
    nt.links.new(fr.outputs['Fac'], mix.inputs['Fac'])
    nt.links.new(tr.outputs['BSDF'], mix.inputs[1])
    nt.links.new(gl.outputs['BSDF'], mix.inputs[2])
    nt.links.new(mix.outputs['Shader'], out.inputs['Surface'])
    if debug:                                           # paint back faces magenta to spot flipped normals
        for m in bpy.data.materials:
            nt = m.node_tree
            out = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None)
            if not out or not out.inputs['Surface'].links:
                continue
            src = out.inputs['Surface'].links[0].from_socket
            mix, geo, em = nt.nodes.new('ShaderNodeMixShader'), nt.nodes.new('ShaderNodeNewGeometry'), nt.nodes.new('ShaderNodeEmission')
            em.inputs['Color'].default_value = (1, 0, 1, 1)
            nt.links.new(geo.outputs['Backfacing'], mix.inputs['Fac'])
            nt.links.new(src, mix.inputs[1])
            nt.links.new(em.outputs['Emission'], mix.inputs[2])
            nt.links.new(mix.outputs['Shader'], out.inputs['Surface'])
    cam = bpy.data.cameras.new("cam")
    cam.lens = 70
    co = link(bpy.data.objects.new("cam", cam))
    sc.camera = co
    xs = [v.co.x for v in bpy.data.objects['body'].data.vertices]
    L = max(xs) - min(xs)
    cx = 0.5 * (max(xs) + min(xs))
    d = (L / 2 + 0.45) / math.tan(math.atan(18 / 70))
    os.makedirs(os.path.join(out_dir, "preview"), exist_ok=True)
    for tag, az, el, k in (("front", 33, 9, 0.96), ("rear", 147, 11, 0.96), ("side", -90, 2.5, 1.0)):
        a, e = math.radians(az), math.radians(el)
        mp.inputs['Rotation'].default_value = (0, 0, math.radians(320 - az))   # keep the sun just off the camera axis
        tgt = Vector((cx, 0, 0.88))
        co.location = tgt + Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))) * d * k
        co.rotation_euler = (tgt - co.location).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = os.path.join(out_dir, "preview", "%s_%s%s.png" % (vid, tag, "_dbg" if debug else ""))
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print("  rendered %s (%.0fs)" % (os.path.basename(sc.render.filepath), time.time() - t0))


def build(vid, out_dir, preview=False, debug=False, samples=48, ao=True):
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = SPECS[vid]()
    make_materials(S.get('colors', {}))
    c = Ctx(vid, S)
    c.wheel = build_wheel(S['wheel'])
    add_arches(c)
    S['design'](c)
    c.build_shell()
    add_chassis(c)
    add_interior(c)
    # --- scene graph: rig -> body, wheels, empties
    rig = link(bpy.data.objects.new("rig", None))
    wheel = finish_mesh(c.wheel, "wheel")
    wm = wheel.data
    bpy.data.objects.remove(wheel)
    R, yw, wb = S['wheel']['R'], S['track'] / 2, S['wb']
    corners = (("wheel_frontLeft", wb / 2, yw), ("wheel_frontRight", wb / 2, -yw),
               ("wheel_backLeft", -wb / 2, yw), ("wheel_backRight", -wb / 2, -yw))
    body = finish_mesh(c.G, "body", ref=c.ref, ao=[(wm, (x, y, R)) for _, x, y in corners] if ao else None)
    body.parent = rig
    for name, x, y in corners:
        o = link(bpy.data.objects.new(name, wm))
        o.location = (x, y, R)
        o.parent = rig
    for name in ("mount", "lampFL", "lampFR", "lampRL", "lampRR", "exhaust"):
        e = link(bpy.data.objects.new(name, None))
        e.empty_display_size = 0.1
        e.location = c.empties[name]
        e.parent = rig
    for o in list(bpy.data.objects):                    # drop temporary boolean / reference data
        if o.name not in bpy.context.scene.collection.objects:
            bpy.data.objects.remove(o)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, vid + ".glb")
    export_glb(path, ao)
    info = validate_glb(path)
    info['kind'] = c.kind
    print("%-13s %6d tris  %5.0f kB  L %.2f W %.2f H %.2f  mount (%.2f, %.2f, %.2f)  %.1fs %s" % (
        vid, info['tris'], info['size'] / 1024, *info['dims'], *info['mount'], time.time() - t0,
        ("PROBLEMS: " + "; ".join(info['problems'])) if info['problems'] else "ok"))
    if preview:
        render_previews(vid, out_dir, samples, debug)
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--only", default="")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--samples", type=int, default=48)
    ap.add_argument("--debug-normals", action="store_true", help="previews with back faces painted magenta")
    ap.add_argument("--no-ao", action="store_true", help="skip the vertex-colour ambient occlusion (no COLOR_0)")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
    only = [s for s in args.only.split(",") if s]
    for vid in only:
        if vid not in SPECS:
            sys.exit("unknown vehicle id: " + vid)
    report = {}
    for vid in SPECS:
        if only and vid not in only:
            continue
        report[vid] = build(vid, args.out, args.preview, args.debug_normals, args.samples, not args.no_ao)
    import json
    with open(os.path.join(args.out, "report.json" if not only else "report_partial.json"), "w") as f:
        json.dump(report, f, indent=1)


if __name__ == "__main__":
    main()
