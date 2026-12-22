#!/usr/bin/env python3
"""
LaxFoo Racing: the crosse-player.

A real human figure (the MakeHuman base mesh, CC0) posed in a two-handed lacrosse ready stance, dressed with
cloth-simulated jersey and shorts over shoulder pads, then given our own helmet, gloves, arm guards, socks and
cleats, and bound to a small skeleton the game animates.

    python3 tools/blender_player.py --mh <mpfb2 data dir> --skins <texture dir> --out <dir> [--stage body|all]

  --mh     MakeHuman/MPFB2 data (3dobjs/base.obj, targets/, rigs/standard/). It ships inside the `anny` package on PyPI.
  --skins  MakeHuman skin and eye textures (skin_young_caucasian_male.jpg, eyes_brown.png). They ship inside the
           `ara3d-data` package on npm. Both sets are CC0 1.0.

Writes player.glb and player_lo.glb (skinned, no textures inside), jersey_normal.jpg, shorts_normal.jpg, skin.jpg and eyes.jpg.
The cloth simulation takes a few minutes the first time; its result is cached in --out.

Space: Blender, metres, front = +X, the player's left = +Y, up = +Z. Every bone rests with its axes on the world axes,
so in glTF (Y up, front +X) a bone rotation is simply a rotation about the player's own axes.
"""
import argparse, gzip, json, math, os, sys, time
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blender_lax as L

ap = argparse.ArgumentParser()
ap.add_argument("--mh", required=True); ap.add_argument("--skins", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--stage", default="all"); ap.add_argument("--frames", type=int, default=46); ap.add_argument("--nobake", action="store_true"); ap.add_argument("--recloth", action="store_true", help="simulate again instead of reusing the cached drape")
A = ap.parse_args(sys.argv[1:] if "--" not in sys.argv else sys.argv[sys.argv.index("--") + 1:])
os.makedirs(A.out, exist_ok=True)
T0 = time.time()
def log(*a): print(f"[{time.time()-T0:6.1f}s]", *a, flush=True)
def nrm(v): v = np.asarray(v, float); return v / (np.linalg.norm(v) + 1e-12)
def rot(axis, deg): return np.array(Matrix.Rotation(math.radians(deg), 3, Vector(axis)))
def sstep(e0, e1, x): t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)

# =============================================================================================
# 1. the human: base mesh + shape targets, in our axes
# =============================================================================================
def load_human():
    V, VT, faces, uvi, grp, g = [], [], [], [], [], None
    for ln in open(os.path.join(A.mh, "3dobjs/base.obj")):
        if ln.startswith("v "): V.append([float(x) for x in ln.split()[1:4]])
        elif ln.startswith("vt "): VT.append([float(x) for x in ln.split()[1:3]])
        elif ln.startswith("g "): g = ln.split()[1]
        elif ln.startswith("f "):
            c = [t.split("/") for t in ln.split()[1:]]
            faces.append([int(t[0]) - 1 for t in c]); uvi.append([int(t[1]) - 1 for t in c]); grp.append(g)
    V = np.array(V)
    def target(name, k):
        p = os.path.join(A.mh, "targets", name + ".target.gz")
        for ln in gzip.open(p, "rt"):
            if ln.strip() and ln[0] != "#":
                i, x, y, z = ln.split(); V[int(i)] += k * np.array([float(x), float(y), float(z)])
    m = "macrodetails/"
    target(m + "caucasian-male-young", 1.0)
    target(m + "universal-male-young-maxmuscle-averageweight", 0.62); target(m + "universal-male-young-averagemuscle-averageweight", 0.38)
    target(m + "height/male-young-maxmuscle-averageweight-maxheight", 0.30)
    V = V[:, [2, 0, 1]] * 0.1                               # MakeHuman: decimetres, faces +Z, Y up -> ours
    return V, np.array(VT), faces, uvi, np.array(grp)

V, VT, FACES, UVI, GRP = load_human()
used = np.array(sorted({i for f, g in zip(FACES, GRP) if g == "body" for i in f}))
V[:, 2] -= V[used][:, 2].min(); V *= 1.84 / V[used][:, 2].max()           # stand on the floor, 1.84 m tall
log("human", len(used), "body verts, height", round(V[used][:, 2].max(), 3))

def gverts(name): return sorted({i for f, g in zip(FACES, GRP) if g == name for i in f})
RIG = json.load(open(os.path.join(A.mh, "rigs/standard/rig.game_engine.json")))
WTS = json.load(open(os.path.join(A.mh, "rigs/standard/weights.game_engine.json")))["weights"]
def cube(n): return V[gverts(n)].mean(0)
HEAD, PARENT = {}, {}
for b, d in RIG.items():
    h = d["head"]; PARENT[b] = d.get("parent") or None
    HEAD[b] = cube(h["cube_name"]) if h.get("strategy") == "CUBE" else V[h["vertex_index"]] if h.get("strategy") == "VERTEX" else V[h["vertex_indices"]].mean(0) if h.get("strategy") == "MEAN" else V[used].mean(0)
BN = list(RIG.keys()); BI = {b: i for i, b in enumerate(BN)}
W = np.zeros((len(V), len(BN)))
for b, l in WTS.items():
    for i, w in l: W[i, BI[b]] = w
W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
# loose helper geometry (eyes) rides the head
for n in ("helper-l-eye", "helper-r-eye"):
    ids = gverts(n); W[ids] = 0; W[ids, BI["head"]] = 1

# =============================================================================================
# 2. the ready stance: solve the arms and legs, then skin
# =============================================================================================
ORDER = []
def walk(b):
    ORDER.append(b)
    for c in BN:
        if PARENT[c] == b: walk(c)
for b in BN:
    if PARENT[b] is None or PARENT[b] == "": walk(b)
R = {b: np.eye(3) for b in BN}; P = {b: HEAD[b].copy() for b in BN}            # global rotation and joint position, posed
ROOT_SHIFT = np.zeros(3)
SPINE = {"pelvis": rot((0, 1, 0), 6), "spine_01": rot((0, 1, 0), 4), "spine_02": rot((0, 1, 0), 5), "spine_03": rot((0, 1, 0), 2) @ rot((0, 0, 1), -5),
         "neck_01": rot((0, 1, 0), -5), "head": rot((0, 1, 0), -9) @ rot((0, 0, 1), 4),
         "clavicle_l": rot((0, 0, 1), -8), "clavicle_r": rot((0, 0, 1), 9)}
def fk(over):
    """over: {bone: ('global', R) or ('local', R)}"""
    for b in ORDER:
        p = PARENT[b]
        if not p: R[b] = np.eye(3); P[b] = HEAD[b] + ROOT_SHIFT; k = over.get(b)
        else: P[b] = P[p] + R[p] @ (HEAD[b] - HEAD[p]); R[b] = R[p].copy(); k = over.get(b)
        if k is not None: R[b] = k[1] if k[0] == "global" else R[b] @ k[1]
def frame(a, b):                                             # orthonormal frame: x along a, z off the a/b plane
    x = nrm(a); z = nrm(np.cross(x, b)); return np.stack([x, np.cross(z, x), z], 1)
def two_bone(sh, l1, l2, tgt, pole):
    d = tgt - sh; D = min(np.linalg.norm(d), (l1 + l2) * 0.995); u = nrm(d)
    c = (l1 * l1 + D * D - l2 * l2) / (2 * l1 * D); s = math.sqrt(max(0, 1 - c * c))
    side = nrm(pole - u * np.dot(pole, u)); return sh + u * l1 * c + side * l1 * s, sh + u * D

# the stick: butt end by the left hip, head up over the right shoulder
SHAFT_R = 0.0127
GRIP_L = np.array([0.315, 0.150, 1.015]); GRIP_R = np.array([0.285, -0.150, 1.375])
SD = nrm(GRIP_R - GRIP_L); GAP = np.linalg.norm(GRIP_R - GRIP_L)
over = {b: ("local", r) for b, r in SPINE.items()}
ROOT_SHIFT = np.array([-0.02, 0, -0.055]); fk(over)
def hand_rest(s):
    f = nrm(HEAD["middle_01_" + s] - HEAD["hand_" + s]); a = HEAD["index_01_" + s] - HEAD["pinky_01_" + s]; a = nrm(a - f * np.dot(a, f))
    n = np.cross(a, f) if s == "r" else np.cross(f, a); return np.stack([f, a, n], 1)
GF, GN = 0.090, 0.032                                         # where the shaft crosses the palm: along the hand, and out from the wrist bone
def wrap_fingers(s, H0):
    """Close the hand: search for the knuckle angles that lay every finger joint on the glove's radius round the shaft."""
    f, a, n = H0.T; w = HEAD["hand_" + s]; g = f * GF + n * GN; rng = np.random.default_rng(3); out = {}
    rad = lambda p: np.linalg.norm((p - g) - a * np.dot(p - g, a)); sgn = 1 if s == "r" else -1
    def chain(fg, rots):
        J = [HEAD[f"{fg}_0{i}_{s}"] - w for i in (1, 2, 3)]; J.append(J[2] + (J[2] - J[1]) * 0.85); M = np.eye(3); q = [J[0]]
        for i, r in enumerate(rots): M = M @ r; q.append(q[-1] + M @ (J[i + 1] - J[i]))
        return q
    def search(cost, x, sd):
        c = cost(x)
        for k in range(2600):
            y = x + rng.normal(0, sd * (1 - k / 2700), len(x)); d = cost(y)
            if d < c: x, c = y, d
        return x, c
    for fg in ("index", "middle", "ring", "pinky"):
        rots = lambda x: [rot(a, sgn * v) for v in x]
        def cost(x):
            q = chain(fg, rots(x)); return sum((rad(p) - r) ** 2 for p, r in zip(q[1:], (0.0275, 0.0245, 0.0235))) * 1e4 + sum(max(0, 15 - v) ** 2 + max(0, v - 95) ** 2 for v in x) * 1e-2 + 0.0002 * np.var(x)
        x, c = min((search(cost, np.array(x0), 14) for x0 in ([55., 60., 45.], [25., 60., 50.])), key=lambda r: r[1])
        for i, r in enumerate(rots(x)): out[f"{fg}_0{i+1}_{s}"] = ("local", r)
        log("  finger", s, fg, x.round(), "misfit", round(float(c), 2))
    T = [g - f * 0.030 + n * 0.004 + a * 0.040, g - f * 0.021 + n * 0.018 + a * 0.044, g + f * 0.004 + n * 0.028 + a * 0.046]  # the thumb closes from the other side
    rots = lambda x: [rot(f, x[0]) @ rot(a, x[1]) @ rot(n, x[2]), rot(a, x[3]) @ rot(n, x[4]), rot(a, x[5]) @ rot(n, x[6])]
    x, c = search(lambda x: sum(np.sum((p - t) ** 2) for p, t in zip(chain("thumb", rots(x))[1:], T)) * 1e4 + 6e-4 * np.sum(x ** 2), np.zeros(7), 12)
    for i, r in enumerate(rots(x)): out[f"thumb_0{i+1}_{s}"] = ("local", r)
    log("  thumb", s, x.round(), "misfit", round(float(c), 2)); return out
POLE = {"l": np.array([-0.25, 0.75, -0.75]), "r": np.array([-0.45, -0.85, -0.35])}
GRIP = {"l": GRIP_L, "r": GRIP_R}
for s in "lr":
    up, lo, ha = "upperarm_" + s, "lowerarm_" + s, "hand_" + s
    l1 = np.linalg.norm(HEAD[lo] - HEAD[up]); l2 = np.linalg.norm(HEAD[ha] - HEAD[lo]); H0 = hand_rest(s)
    wrist = GRIP[s].copy()
    for _ in range(14):
        el, wr = two_bone(P[up], l1, l2, wrist, POLE[s])
        f = wr - el; f = nrm(f - SD * np.dot(f, SD)); n = np.cross(SD, f) if s == "r" else np.cross(f, SD)
        wrist = wrist * 0.4 + 0.6 * (GRIP[s] - f * GF - n * GN)
    H = np.stack([f, SD, n], 1)
    Rh = H @ H0.T
    u0, f0 = HEAD[lo] - HEAD[up], HEAD[ha] - HEAD[lo]
    ref = np.cross(el - P[up], wr - el); ref0 = R["clavicle_" + s] @ np.cross(u0, f0)
    def aim(v0, v1, base):                                   # smallest rotation taking base*v0 onto v1
        q = Vector(base @ v0).rotation_difference(Vector(v1)); return np.array(q.to_matrix()) @ base
    Ru = aim(u0, el - P[up], R["clavicle_" + s]); Rl = aim(f0, wr - el, Ru)
    # half of the wrist's twist is taken by the forearm, the way a radius and ulna do it
    q = Quaternion(Matrix(Rh @ Rl.T).to_quaternion()); ax = nrm(wr - el); tw = 2 * math.atan2(np.dot((q.x, q.y, q.z), ax), q.w); tw = (tw + math.pi) % (2 * math.pi) - math.pi
    Rl = rot(ax, math.degrees(tw) * 0.55) @ Rl
    over[up] = ("global", Ru); over[lo] = ("global", Rl); over[ha] = ("global", Rh)
    log("arm", s, "reach", round(float(np.linalg.norm(wrist - P[up]) / (l1 + l2)), 3), "twist", round(math.degrees(tw)), "elbow", el.round(3))
    over.update(wrap_fingers(s, H0))
# legs: feet planted shoulder width apart, toes out, knees soft
FOOT = {"l": (np.array([0.075, 0.165]), 14), "r": (np.array([-0.085, -0.165]), -20)}
for s in "lr":
    th, ca, fo = "thigh_" + s, "calf_" + s, "foot_" + s
    xy, toe = FOOT[s]; tgt = np.array([xy[0], xy[1], HEAD[fo][2]])
    l1 = np.linalg.norm(HEAD[ca] - HEAD[th]); l2 = np.linalg.norm(HEAD[fo] - HEAD[ca])
    kn, an = two_bone(P[th], l1, l2, tgt, np.array([1, 0.25 if s == "l" else -0.35, 0]))
    q = lambda v0, v1: np.array(Vector(v0).rotation_difference(Vector(v1)).to_matrix())
    Z0 = rot((0, 0, 1), toe * 0.8)
    Rt = q(Z0 @ (HEAD[ca] - HEAD[th]), kn - P[th]) @ Z0; Rc = q(Rt @ (HEAD[fo] - HEAD[ca]), an - kn) @ Rt
    foot_dir = HEAD["ball_" + s] - HEAD[fo]; yaw0 = math.degrees(math.atan2(foot_dir[1], foot_dir[0]))
    over[th] = ("global", Rt); over[ca] = ("global", Rc); over[fo] = ("global", rot((0, 0, 1), toe - yaw0))
fk(over)
def lbs(v, w):
    out = np.zeros_like(v)
    for b in BN:
        k = w[:, BI[b]]; m = k > 1e-6
        if m.any(): out[m] += k[m, None] * ((v[m] - HEAD[b]) @ R[b].T + P[b])
    return out
PV = lbs(V, W)
log("posed; wrists", P["hand_l"].round(3), P["hand_r"].round(3), "head", P["head"].round(3))

# =============================================================================================
# 3. mesh helpers
# =============================================================================================
L.reset_scene()
def link(o): bpy.context.collection.objects.link(o); return o
def mesh_obj(name, verts, faces, uvs=None, mat=None):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in verts], [], faces); me.update()
    if uvs is not None:
        l = me.uv_layers.new(name="UVMap")
        for i, uv in enumerate(uvs): l.data[i].uv = uv
    if mat: me.materials.append(material(mat))
    for p in me.polygons: p.use_smooth = True
    return link(bpy.data.objects.new(name, me))
MATS = {}
def material(n):
    if n not in MATS: MATS[n] = L.material(n) if n in L.MATDEF else bpy.data.materials.get(n) or bpy.data.materials.new(n); MATS[n].use_nodes = True
    return MATS[n]
def region(face_mask, inflate=None, name="part", mat=None, uvfn=None, pv=None):
    """Cut a patch out of the body. face_mask: bool per FACES. inflate: metres per vertex along the posed normal."""
    fs = [FACES[i] for i in np.where(face_mask)[0]]; ids = np.array(sorted({v for f in fs for v in f})); mp = {v: i for i, v in enumerate(ids)}
    v = (PV if pv is None else pv)[ids] + (NRM[ids] * inflate[ids, None] if inflate is not None else 0)
    uv = [c for i in np.where(face_mask)[0] for c in (uvfn(FACES[i]) if uvfn else [VT[j] for j in UVI[i]])]
    o = mesh_obj(name, v, [[mp[a] for a in f] for f in fs], uv, mat); o["ids"] = 1
    return o, ids
def apply_mods(o):
    bpy.context.view_layer.objects.active = o
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); o.modifiers.clear(); o.data = me
    for p in me.polygons: p.use_smooth = True
    return o
def co(o): a = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", a); return a.reshape(-1, 3)
def set_co(o, a): o.data.vertices.foreach_set("co", np.asarray(a, dtype=np.float32).ravel()); o.data.update()
def tris(o): return sum(len(p.vertices) - 2 for p in o.data.polygons)

BODY = GRP == "body"
def vertex_normals(vv):
    n = np.zeros_like(vv)
    for f, g in zip(FACES, GRP):
        if g != "body": continue
        a = np.cross(vv[f[1]] - vv[f[0]], vv[f[2]] - vv[f[0]]) + (np.cross(vv[f[2]] - vv[f[0]], vv[f[3]] - vv[f[0]]) if len(f) > 3 else 0)
        for i in f: n[i] += a
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
NRM = vertex_normals(PV); NRM0 = vertex_normals(V)
def wsum(*names): return W[:, [BI[n] for n in names]].sum(1)
def along(a, b, vv=None):                                    # 0..1 position of rest vertices along bone a -> b
    vv = V if vv is None else vv; d = HEAD[b] - HEAD[a]; return ((vv - HEAD[a]) @ d) / (d @ d)
W_ARM = {s: wsum("upperarm_" + s, "lowerarm_" + s, "hand_" + s, *[f"{f}_0{i}_{s}" for f in ("index", "middle", "ring", "pinky", "thumb") for i in (1, 2, 3)]) for s in "lr"}
W_LEG = {s: wsum("thigh_" + s, "calf_" + s, "foot_" + s, "ball_" + s) for s in "lr"}
T_ARM = {s: along("upperarm_" + s, "lowerarm_" + s) for s in "lr"}; T_FORE = {s: along("lowerarm_" + s, "hand_" + s) for s in "lr"}
T_THIGH = {s: along("thigh_" + s, "calf_" + s) for s in "lr"}; T_CALF = {s: along("calf_" + s, "foot_" + s) for s in "lr"}
def square(face_mask, rules):
    """Give a patch clean edges: slide its border vertices along an axis until each border lies in a plane.
    rules: (which vertices, a point, unit axis, distance along it). Returns the adjusted rest and posed vertices."""
    n = {}
    for i in np.where(face_mask)[0]:
        f = FACES[i]
        for a, b in zip(f, f[1:] + f[:1]): k = (min(a, b), max(a, b)); n[k] = n.get(k, 0) + 1
    rim = np.zeros(len(V), bool)
    for k, c in n.items():
        if c == 1: rim[list(k)] = True
    V2 = V.copy()
    for sel, p, ax, d in rules: m = rim & sel; V2[m] += (d - (V2[m] - p) @ ax)[:, None] * ax
    return V2, lbs(V2, W)
def fmask(vm): return np.array([g == "body" and all(vm[i] for i in f) for f, g in zip(FACES, GRP)])
CROTCH = HEAD["thigh_l"][2] - 0.075; NECK = HEAD["neck_01"][2]


# ---- the game's sixteen bones, in terms of the MakeHuman ones
JOINTS = [("pelvis", None, "pelvis"), ("torso", "pelvis", "spine_01"), ("chest", "torso", "spine_03"), ("head", "chest", "neck_01")]
for S in "LR":
    q = S.lower()
    JOINTS += [("arm%s_upper" % S, "chest", "upperarm_" + q), ("arm%s_lower" % S, "arm%s_upper" % S, "lowerarm_" + q), ("hand" + S, "arm%s_lower" % S, "hand_" + q)]
for S in "LR":
    q = S.lower()
    JOINTS += [("leg%s_upper" % S, "pelvis", "thigh_" + q), ("leg%s_lower" % S, "leg%s_upper" % S, "calf_" + q), ("foot" + S, "leg%s_lower" % S, "foot_" + q)]
JN = [j[0] for j in JOINTS]; JI = {n: i for i, n in enumerate(JN)}
FING = lambda q: [f"{f}_0{i}_{q}" for f in ("index", "middle", "ring", "pinky", "thumb") for i in (1, 2, 3)]
WG = np.zeros((len(V), len(JN)))
def take(j, k, *names): WG[:, JI[j]] += k * wsum(*names)
take("pelvis", 1, "Root", "pelvis"); take("torso", 1, "spine_01", "spine_02"); take("chest", 1, "spine_03", "clavicle_l", "clavicle_r"); take("chest", 0.45, "neck_01"); take("head", 0.55, "neck_01"); take("head", 1, "head")
for S in "LR":
    q = S.lower(); take("arm%s_upper" % S, 1, "upperarm_" + q); take("arm%s_lower" % S, 1, "lowerarm_" + q); take("hand" + S, 1, "hand_" + q, *FING(q))
    take("leg%s_upper" % S, 1, "thigh_" + q); take("leg%s_lower" % S, 1, "calf_" + q); take("foot" + S, 1, "foot_" + q, "ball_" + q)
WG /= np.maximum(WG.sum(1, keepdims=True), 1e-9)
def weigh(o, ids):                                           # hand the body's bone weights to a patch cut from it
    for j, n in enumerate(JN):
        w = WG[ids, j]; k = np.where(w > 0.002)[0]
        if len(k):
            vg = o.vertex_groups.new(name=n)
            for i in k: vg.add([int(i)], float(w[i]), "REPLACE")

# ---- collision body with shoulder pads and chest plate built in
pad = np.zeros(len(V))
for sh in (HEAD["upperarm_l"], HEAD["upperarm_r"]):
    pad = np.maximum(pad, 0.046 * np.exp(-(np.linalg.norm((V - (sh + np.array([0, 0, 0.018]))) * [1, 1, 1.05], axis=1) / 0.120) ** 2))
chest = sstep(HEAD["spine_02"][2] - 0.02, HEAD["spine_03"][2] + 0.05, V[:, 2]) * (1 - sstep(NECK - 0.045, NECK + 0.005, V[:, 2]))
pad = np.maximum(pad, 0.020 * chest)
armw = np.maximum(sstep(0.45, 0.8, T_ARM["l"]) * (W_ARM["l"] > .5), sstep(0.45, 0.8, T_ARM["r"]) * (W_ARM["r"] > .5)); pad = np.where(armw > 0, np.maximum(pad * (1 - armw), 0.011 * armw), pad)
collB, _ = region(BODY, pad + 0.003, "collider")
PAD = pad
if A.stage == "body":
    region(BODY, None, "bodyonly", "skin"); bpy.data.objects.remove(collB)
    bpy.ops.export_scene.gltf(filepath=os.path.join(A.out, "body.glb")); log("wrote body.glb"); sys.exit()

# =============================================================================================
# 4. cloth
# =============================================================================================
def cloth(o, frames, grow, pin=None, mass=0.22, bend=0.35, tension=18, dist=0.004):
    cache = os.path.join(A.out, "cloth_" + o.name + ".npy")
    if not A.recloth and os.path.exists(cache):
        c = np.load(cache)
        if len(c) == len(o.data.vertices): set_co(o, c); log(o.name, "from cache"); return
    md = o.modifiers.new("cloth", "CLOTH"); c = md.settings
    c.quality = 7; c.mass = mass; c.tension_stiffness = tension; c.compression_stiffness = tension; c.shear_stiffness = 6; c.bending_stiffness = bend
    c.tension_damping = 6; c.compression_damping = 6; c.shear_damping = 5; c.air_damping = 2.0; c.shrink_min = -grow
    if pin is not None:
        vg = o.vertex_groups.new(name="pin")
        for i, w in enumerate(pin):
            if w > 0.001: vg.add([i], float(w), "REPLACE")
        c.vertex_group_mass = "pin"; c.pin_stiffness = 1.0
    k = md.collision_settings; k.distance_min = dist; k.collision_quality = 3; k.use_self_collision = False; k.friction = 12
    sc = bpy.context.scene; sc.frame_start = 1; sc.frame_end = frames; md.point_cache.frame_start = 1; md.point_cache.frame_end = frames
    for f in range(1, frames + 1): sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get(); me = o.evaluated_get(dg).to_mesh(); a = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", a)
    o.modifiers.clear(); set_co(o, a.reshape(-1, 3)); np.save(cache, a.reshape(-1, 3)); log(o.name, "simulated")
collB.modifiers.new("col", "COLLISION"); collB.collision.thickness_outer = 0.004; collB.collision.cloth_friction = 8; collB.collision.damping = 0.6

class Pattern:
    """Garment UVs are a flat pattern of the rest pose: front on the left half of the sheet, back on the right, the sides
    unrolled a little so cloth under the arms is not smeared. u and v are metres scaled to fill the sheet."""
    def __init__(s, ids, x0, V2):
        s.x0 = x0; s.V = V2; v = V2[ids]; a = np.abs(s.flat(v, 1.0)); b = np.abs(s.flat(v, -1.0))
        s.hw = max(a.max(), b.max()) * 1.02; s.z0 = v[:, 2].min() - 0.008; s.z1 = v[:, 2].max() + 0.008
    def flat(s, v, side): return v[:, 1] + np.sign(v[:, 1]) * sstep(0.03, 0.15, np.abs(v[:, 1])) * 0.55 * np.clip((s.x0 - v[:, 0]) * side + 0.10, 0, 0.3)
    def __call__(s, f):
        v = s.V[f]; side = 1.0 if NRM0[f].mean(0)[0] >= 0 else -1.0
        u = s.flat(v, side) / s.hw * 0.25                     # the player's left (+Y) is on the viewer's right from the front, on the left from behind
        return [((0.25 + a) if side > 0 else (0.75 - a), (b - s.z0) / (s.z1 - s.z0)) for a, b in zip(u, v[:, 2])]
    def info(s): return {"halfWidth": round(s.hw, 4), "z0": round(s.z0, 4), "z1": round(s.z1, 4)}
def subdiv(o, n):
    if n:
        m = o.modifiers.new("s", "SUBSURF"); m.levels = m.render_levels = n; m.boundary_smooth = "PRESERVE_CORNERS"; m.uv_smooth = "NONE"; apply_mods(o)
    return o
def garment(name, mask, infl, x0, rules):
    """Three densities of the same patch: the simulated one, the game's, and a light one for tablets."""
    ids = np.array(sorted({v for i in np.where(mask)[0] for v in FACES[i]})); V2, P2 = square(mask, rules); pat = Pattern(ids, x0, V2); out = []
    for lv, nm in ((2, "_sim"), (1, "_hi"), (0, "_lo")):
        o, _ = region(mask, infl, name + nm, name, pat, P2); weigh(o, ids); subdiv(o, lv); out.append(o)
    return out, pat
def loop_uv(o): a = np.empty(len(o.data.loops) * 2); o.data.uv_layers[0].data.foreach_get("uv", a); return a.reshape(-1, 2)
def loop_vi(o): a = np.empty(len(o.data.loops), int); o.data.loops.foreach_get("vertex_index", a); return a
def drape(lo, hi):                                           # the lighter copies share the pattern, so each vertex finds itself on the simulated cloth
    uh, vh, ch = loop_uv(hi), loop_vi(hi), co(hi); kd = KDTree(len(uh))
    for i, u in enumerate(uh): kd.insert((u[0], u[1], 0), i)
    kd.balance(); c = co(lo); worst = 0
    for u, i in zip(loop_uv(lo), loop_vi(lo)): _, k, d = kd.find((u[0], u[1], 0)); c[i] = ch[vh[k]]; worst = max(worst, d)
    set_co(lo, c); log(lo.name, "verts", len(c), "tris", tris(lo), "worst uv miss", round(worst, 5))

# ---- jersey: hips to collar, sleeves to mid upper arm, over the pads
HEM = CROTCH + 0.030; torso_v = (V[:, 2] > HEM - 0.012) & (W_LEG["l"] + W_LEG["r"] < 0.995)
collar = (V[:, 2] < NECK + 0.012 - 0.055 * np.clip(V[:, 0] - HEAD["neck_01"][0], 0, 0.09) / 0.09) & (wsum("head") < 0.02)
arm_ok = np.ones(len(V), bool)
for s in "lr": arm_ok &= ~((W_ARM[s] > 0.5) & (T_ARM[s] > 0.74))
infl = PAD + 0.012 + 0.012 * (1 - sstep(CROTCH + 0.02, CROTCH + 0.22, V[:, 2]))
for s in "lr": infl += 0.012 * (W_ARM[s] > 0.5) * sstep(0.1, 0.6, T_ARM[s])
(jersey, jhi, jlo), JP = garment("jersey", fmask(torso_v & collar & arm_ok), infl, HEAD["spine_03"][0] + 0.05,
    [(V[:, 2] < HEM + 0.06, np.zeros(3), np.array([0, 0, 1.0]), HEM)] + [((W_ARM[s] > 0.5) & (T_ARM[s] > 0.5), HEAD["upperarm_" + s], nrm(HEAD["lowerarm_" + s] - HEAD["upperarm_" + s]), 0.72 * np.linalg.norm(HEAD["lowerarm_" + s] - HEAD["upperarm_" + s])) for s in "lr"])
cloth(jersey, A.frames, 0.07, bend=0.25)
# ---- shorts: waist to just above the knee
sm = np.zeros(len(V), bool)
for s in "lr": sm |= (W_LEG[s] > 0.35) & (T_THIGH[s] < 0.82) & (W[:, BI["calf_" + s]] < 0.6)
sm |= (wsum("pelvis", "spine_01") > 0.3) & (V[:, 2] < HEAD["spine_01"][2] + 0.035)
sm &= (V[:, 2] < HEAD["spine_01"][2] + 0.035)
hem = np.maximum(T_THIGH["l"] * (W_LEG["l"] > .35), T_THIGH["r"] * (W_LEG["r"] > .35))
(shorts, shi, slo), SP = garment("shorts", fmask(sm), 0.010 + 0.034 * sstep(0.05, 0.8, hem), HEAD["pelvis"][0] + 0.03,
    [((T_THIGH[s] > 0.6) & (W_LEG[s] > 0.35), np.zeros(3), np.array([0, 0, 1.0]), HEAD["thigh_" + s][2] + (HEAD["calf_" + s][2] - HEAD["thigh_" + s][2]) * 0.80) for s in "lr"])
zr = co(shorts)[:, 2]; top = zr.max()
cloth(shorts, A.frames, 0.05, pin=sstep(top - 0.075, top - 0.035, zr), bend=0.4)
# the jersey hangs outside the shorts: push it clear of them, then relax the seam that leaves
bv = BVHTree.FromObject(shorts, bpy.context.evaluated_depsgraph_get()); J = co(jersey); moved = np.zeros(len(J))
for i, p in enumerate(J):
    if p[2] < top + 0.03:
        h, nn, _, d = bv.find_nearest(Vector(p))
        if h is not None:
            s = (Vector(p) - h).dot(nn)
            if s < 0.007 and d < 0.05: J[i] = np.array(h + nn * 0.007); moved[i] = 1
E = np.array([e.vertices[:] for e in jersey.data.edges]); deg = np.bincount(E.ravel(), minlength=len(J))
def spread(a):
    t = np.zeros_like(a); np.add.at(t, E[:, 0], a[E[:, 1]]); np.add.at(t, E[:, 1], a[E[:, 0]]); return t / (deg[:, None] if a.ndim > 1 else deg)
for _ in range(4): moved = np.maximum(moved, spread(moved) * 0.9)
for _ in range(10): J = J + (spread(J) - J) * (0.5 * moved)[:, None]
set_co(jersey, J); bpy.data.objects.remove(collB)
for a, b in ((jhi, jersey), (jlo, jersey), (shi, shorts), (slo, shorts)): drape(a, b)

# =============================================================================================
# 5. skin: head and neck, forearms, shins; a repacked texture with eyebrows painted in
# =============================================================================================
from PIL import Image, ImageDraw, ImageFilter
SK = Image.open(os.path.join(A.skins, "skin_young_caucasian_male.jpg")).convert("RGB"); SZ = SK.size[0]
BOX = {"head": (0.640, 0.180, 1.0, 0.864), "body": (0.0, 0.02, 0.665, 0.875)}              # source boxes, y down
DST = {"head": (0.0, 0.0, 0.526, 1.0), "body": (0.536, 0.0, 1.0, 0.597)}
def face_box(f_uv): u = f_uv[:, 0].mean(); v = 1 - f_uv[:, 1].mean(); b = BOX["head"]; return "head" if u > b[0] and b[1] < v < b[3] and not (u < 0.665 and v > 0.80) else "body"
def atlas(uv, k): b, d = BOX[k], DST[k]; return np.stack([d[0] + (uv[:, 0] - b[0]) / (b[2] - b[0]) * (d[2] - d[0]), 1 - (d[1] + ((1 - uv[:, 1]) - b[1]) / (b[3] - b[1]) * (d[3] - d[1]))], 1)
VUV = np.zeros((len(V), 2))
for f, u, g in zip(FACES, UVI, GRP):
    if g == "body":
        for i, j in zip(f, u): VUV[i] = VT[j]
EYE = {}
for s in "lr":
    e = V[gverts(f"helper-{s}-eye")]; c = (e.max(0) + e.min(0)) / 2; EYE[s] = (c, (e.max(0) - e.min(0)).max() / 2)
log("eyes", {k: (v[0].round(3), round(v[1], 4)) for k, v in EYE.items()})
# brows: short hairs along an arc above each eye, found on the face by looking straight at it
hv = [i for i in used if V[i][2] > EYE["l"][0][2] - 0.03 and V[i][0] > EYE["l"][0][0] - 0.03 and abs(V[i][1]) < 0.075]; kd = KDTree(len(hv))
for k, i in enumerate(hv): kd.insert((V[i][1], V[i][2], 0), k)
kd.balance()
def face_uv(y, z):
    r = kd.find_n((y, z, 0), 5); w = np.array([1 / (d + 1e-4) ** 2 for _, _, d in r]); return (np.array([VUV[hv[k]] for _, k, _ in r]) * w[:, None]).sum(0) / w.sum()
SS = 2; big = SK.resize((SZ * SS, SZ * SS), Image.LANCZOS) if SS > 1 else SK
ov = Image.new("RGBA", big.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(ov); rng = np.random.default_rng(7)
for s, sg in (("l", 1), ("r", -1)):
    ec = EYE[s][0]
    for _ in range(620):
        t = rng.uniform(0, 1); y = ec[1] + sg * (-0.019 + 0.049 * t); z = ec[2] + 0.0195 + 0.0085 * math.sin(min(1, t / 0.68) * math.pi / 2) - 0.011 * max(0, t - 0.62) / 0.38 + rng.normal(0, 0.0021 * (1 - 0.65 * t))
        ln = rng.uniform(0.004, 0.0085); a = math.radians(64 - 66 * min(1, t * 1.7) + rng.normal(0, 9))
        p0, p1 = face_uv(y, z), face_uv(y + sg * ln * math.cos(a), z + ln * math.sin(a)); k = SZ * SS
        dr.line([p0[0] * k, (1 - p0[1]) * k, p1[0] * k, (1 - p1[1]) * k], fill=(58, 38, 26, int(rng.uniform(70, 165))), width=int(rng.choice([1, 2])))
big = Image.alpha_composite(big.convert("RGBA"), ov.filter(ImageFilter.GaussianBlur(0.6))).convert("RGB")
sheet = Image.new("RGB", (1024, 1024), (222, 170, 140))
for k in ("body", "head"):
    b, d = BOX[k], DST[k]; n = SZ * SS; im = big.crop((int(b[0] * n), int(b[1] * n), int(b[2] * n), int(b[3] * n))).resize((round((d[2] - d[0]) * 1024), round((d[3] - d[1]) * 1024)), Image.LANCZOS); sheet.paste(im, (round(d[0] * 1024), round(d[1] * 1024)))
sheet.save(os.path.join(A.out, "skin.jpg"), quality=88)
# an eye seen straight on
n = 128; yy, xx = np.mgrid[0:n, 0:n]; r = np.hypot(xx - n / 2 + .5, yy - n / 2 + .5) / (n / 2); th = np.arctan2(yy - n / 2, xx - n / 2)
im = np.ones((n, n, 3)) * np.array([226, 220, 214]) * (1 - 0.35 * sstep(0.55, 1, r))[..., None]
fib = 0.78 + 0.22 * np.sin(th * 37) * np.sin(th * 13 + 1.3); iris = np.array([88, 104, 112]) * fib[..., None] * (1.12 - 0.5 * sstep(0.36, 0.46, r))[..., None]
im = np.where((r < 0.46)[..., None], iris, im); im = np.where((r < 0.19)[..., None], 8, im); im[int(n * .36):int(n * .42), int(n * .56):int(n * .62)] = 245
Image.fromarray(im.clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)).save(os.path.join(A.out, "eyes.jpg"), quality=90)

def skin_uv(f_i): uv = VT[UVI[f_i]]; return [tuple(c) for c in atlas(uv, face_box(uv))]
SKUV = {tuple(f): i for i, f in enumerate(FACES)}
hd = wsum("head", "neck_01")
skin_v = (V[:, 2] > NECK - 0.13) & (W_ARM["l"] + W_ARM["r"] < 0.3)
for s in "lr": skin_v |= (W_ARM[s] > 0.6) & (T_ARM[s] > 0.55) & (T_FORE[s] < 1.02); skin_v |= (W_LEG[s] > 0.6) & (T_THIGH[s] > 0.62) & (T_CALF[s] < 0.55)
scalp = (V[:, 2] > EYE["l"][0][2] + 0.055) & (V[:, 0] < EYE["l"][0][0] - 0.02)                    # under the helmet: never seen
tuck = np.zeros(len(V))                                                                            # skin that runs on under a sock or an arm guard is drawn in, so no polygon count lets it poke through
for s in "lr": tuck -= 0.007 * ((W_LEG[s] > 0.6) & (T_CALF[s] > 0.43)) + 0.005 * ((W_ARM[s] > 0.6) & (T_ARM[s] > 0.70) & (T_FORE[s] < 0.49))
body_skin, bids = region(fmask(skin_v & ~scalp), tuck, "skin", "skin", lambda f: skin_uv(SKUV[tuple(f)])); weigh(body_skin, bids)

# =============================================================================================
# 6. gear
# =============================================================================================
body_skin.name = "skin"
PARTS = [(jhi, jlo, None), (shi, slo, None), (body_skin, None, 0.30)]                              # (object, lighter object or None, decimate ratio for the light one)
def add(o, bone=None, lo=0.4):
    if bone:
        vg = o.vertex_groups.new(name=bone); vg.add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
    PARTS.append((o, None, lo)); return o
def from_geo(name, geos, M, bone, lo=0.4):
    o = L.make_node(name, geos); o.matrix_world = M; bpy.context.view_layer.update(); apply_mods(o); o.data.transform(M); o.matrix_world = Matrix.Identity(4)
    return add(o, bone, lo)
def M4(R3, t): m = np.eye(4); m[:3, :3] = R3; m[:3, 3] = t; return Matrix(m)
def sq(c, ax, h, mat, n=12, m=7, p=3.2):                     # soft-cornered pad: a superellipsoid with half sizes h along the axes ax
    e = 2 / p; pw = lambda v: math.copysign(abs(v) ** e, v); rings = []
    for i in range(1, m):
        la = -math.pi / 2 + math.pi * i / m
        rings.append([Vector((pw(math.cos(la)) * pw(math.cos(2 * math.pi * j / n)) * h[0], pw(math.cos(la)) * pw(math.sin(2 * math.pi * j / n)) * h[1], pw(math.sin(la)) * h[2])) for j in range(n)])
    return L.skin(rings, mat, cap0=Vector((0, 0, -h[2])), cap1=Vector((0, 0, h[2])), sharp=None).xf(M4(ax, c))

# ---- helmet, sized and hung on the head, with a pair of eyes looking out of it
topz = V[used][:, 2].max(); fx = max(V[i][0] for i in used if abs(V[i][2] - (EYE["l"][0][2] + 0.03)) < 0.01 and abs(V[i][1]) < 0.02)
hc = np.array([fx - 0.112, 0, topz - 0.121]); Rh, ph = R["head"], P["head"]
toH = lambda v: Rh @ (v - HEAD["head"]) + ph
from_geo("helmet", L.helmet_geos(hollow=True), M4(Rh, toH(hc)), "head", 0.38)
for s in "lr":
    c, r = EYE[s]; o = L.make_node("eye" + s, [L.ball((0, 0, 0), r * 0.985, "eyes", n=14, m=9, axis="X")]); me = o.data
    for lp in me.loops: q = me.vertices[lp.vertex_index].co; me.uv_layers[0].data[lp.index].uv = (0.5 + q.y / r * 0.5, 0.5 + q.z / r * 0.5)
    apply_mods(o); me = o.data; toe = rot((0, 0, 1), -2 if s == "l" else 2); me.transform(M4(Rh @ toe, toH(c))); o.location = (0, 0, 0); add(o, "head", 0.6)

# ---- gloves: padded fingers, plated back of the hand, flared cuff
def limb_patch(name, vm, infl, mat, lv=0, lo=0.5, rules=()):
    fm = fmask(vm); o, ids = region(fm, infl, name, mat, pv=square(fm, rules)[1]); weigh(o, ids); subdiv(o, lv); PARTS.append((o, None, lo)); return o
for S in "LR":
    q = S.lower(); H0 = hand_rest(q); G = []; hb = "hand_" + q
    f, a, d = R[hb] @ H0[:, 0], R[hb] @ H0[:, 1], -(R[hb] @ H0[:, 2]); wr = P[hb]              # along the hand, towards the thumb, out of the back
    limb_patch("palm" + S, (wsum(hb, *FING(q)) > 0.5), np.full(len(V), 0.0035), "palm", 0, 0.35)
    for fi, fg in enumerate(("index", "middle", "ring", "pinky")):
        k = (1.0, 1.04, 1.0, 0.86)[fi]
        for i in (1, 2, 3):
            b = f"{fg}_0{i}_{q}"; nx = HEAD.get(f"{fg}_0{i+1}_{q}"); v = (nx - HEAD[b]) if nx is not None else (HEAD[b] - HEAD[f"{fg}_0{i-1}_{q}"]) * 0.82
            ln = np.linalg.norm(v); x = R[b] @ nrm(v); z = nrm(R[b] @ -H0[:, 2] - x * np.dot(R[b] @ -H0[:, 2], x)); y = np.cross(z, x)
            G.append(sq(P[b] + x * ln * (0.5 if i > 1 else 0.60) + z * 0.0075 * k, np.stack([x, y, z], 1), (ln * (0.52 if i > 1 else 0.44) + 0.002, 0.0128 * k, 0.0125 * k), "glovesTrim" if i == 2 else "gloves", 10, 6, 2.9))
    for i, (kl, kw) in enumerate(((0.55, 0.0135), (0.62, 0.0135))):
        b = f"thumb_0{i+2}_{q}"; v = (HEAD[f"thumb_03_{q}"] - HEAD[f"thumb_02_{q}"]) * (1 if i == 0 else 0.85); ln = np.linalg.norm(v); x = R[b] @ nrm(v); z = nrm(d - x * np.dot(d, x) + a * 0.4 - x * np.dot(a * 0.4, x)); y = np.cross(z, x)
        G.append(sq(P[b] + x * ln * 0.5 + z * 0.006, np.stack([x, y, z], 1), (ln * kl, kw, 0.0135), "gloves", 10, 6, 2.8))
    for fg in ("index", "pinky"):
        b = f"{fg}_02_{q}"; g0 = GRIP[q]; rel = P[b] - g0; rad = rel - SD * np.dot(rel, SD); log("pad check", S, fg, "bone to shaft", round(float(np.linalg.norm(rad)), 4), "dorsal away from shaft", round(float(np.dot(nrm(rad), R[b] @ -H0[:, 2])), 2))
    A3 = np.stack([f, np.cross(d, f), d], 1); kn = np.dot(P["middle_01_" + q] - wr, f); mid = (P["index_01_" + q] + P["pinky_01_" + q]) / 2 - wr; off = mid - f * np.dot(mid, f)
    for i, (t, w, h, mt) in enumerate(((0.20, 0.036, 0.0150, "gloves"), (0.50, 0.041, 0.0165, "glovesTrim"), (0.80, 0.044, 0.0150, "gloves"))):
        G.append(sq(wr + f * kn * t + off * t + d * (0.0135 + 0.002 * (i == 1)), A3, (kn * 0.165, w, h), mt, 14, 7, 3.6))
    el = P["lowerarm_" + q]; fa = nrm(wr - el); cd = nrm(d - fa * np.dot(d, fa)); C3 = np.stack([np.cross(fa, cd), cd, fa], 1)      # cuff: rings down the forearm
    prof = [(0.012, 0.030, 0.026), (0.004, 0.036, 0.032), (-0.020, 0.040, 0.036), (-0.050, 0.044, 0.041), (-0.080, 0.049, 0.046), (-0.086, 0.047, 0.044), (-0.080, 0.043, 0.040), (-0.030, 0.034, 0.031)]
    G.append(L.skin([[Vector(wr + fa * t + C3[:, 0] * rx * math.cos(2 * math.pi * j / 18) + cd * ry * math.sin(2 * math.pi * j / 18)) for j in range(18)] for t, rx, ry in prof], "gloves", sharp=50, orient=None))
    L.orient_faces(G[-1].bm, "auto")
    G.append(L.skin([[Vector(wr + fa * t + C3[:, 0] * (rx + 0.0014) * math.cos(2 * math.pi * j / 18) + cd * (ry + 0.0014) * math.sin(2 * math.pi * j / 18)) for j in range(18)] for t, rx, ry in ((-0.054, 0.0446, 0.0416), (-0.074, 0.0480, 0.0450))], "glovesTrim", sharp=None))
    for t in (-0.008, -0.034): G.append(sq(wr + fa * t + cd * 0.034, np.stack([fa, np.cross(cd, fa), cd], 1), (0.0125, 0.034, 0.0125), "gloves", 12, 6, 3.4))
    from_geo("glove" + S, G, Matrix.Identity(4), "hand" + S, 0.34)

    # ---- arm guard: a snug sleeve with a cap over the elbow and plates down the forearm
    limb_patch("guard" + S, (W_ARM[q] > 0.6) & (T_ARM[q] > 0.66) & (T_FORE[q] < 0.52) & (wsum(hb) < 0.2), np.full(len(V), 0.0085), "pads", 1, 0.3,
               [(T_ARM[q] < 0.8, HEAD["upperarm_" + q], nrm(HEAD["lowerarm_" + q] - HEAD["upperarm_" + q]), 0.66 * np.linalg.norm(HEAD["lowerarm_" + q] - HEAD["upperarm_" + q])),
                (T_FORE[q] > 0.3, HEAD["lowerarm_" + q], nrm(HEAD["hand_" + q] - HEAD["lowerarm_" + q]), 0.56 * np.linalg.norm(HEAD["hand_" + q] - HEAD["lowerarm_" + q]))])
    up = P["upperarm_" + q]; u = nrm(el - up); out = nrm(u - fa); sd = np.cross(out, fa); G = [sq(el + out * 0.010, np.stack([nrm(np.cross(sd, out)), sd, out], 1), (0.044, 0.042, 0.027), "pads", 14, 7, 2.4)]
    for t in (0.26, 0.42): p = el + (wr - el) * t; o2 = nrm(out - fa * np.dot(out, fa)); G.append(sq(p + o2 * 0.036, np.stack([fa, np.cross(o2, fa), o2], 1), (0.021, 0.034, 0.012), "pads", 12, 6, 3.4))
    from_geo("cap" + S, G, Matrix.Identity(4), "arm%s_lower" % S, 0.75)

    # ---- socks and cleats
    zc = P["calf_" + q]; an = P["foot_" + q]; tc = T_CALF[q]
    limb_patch("sock" + S, (W_LEG[q] > 0.6) & (tc > 0.40) & (V[:, 2] > 0.055) & (W[:, BI["ball_" + q]] < 0.3), 0.0035 + 0.002 * (np.abs(tc - 0.42) < 0.04), "socks", 1, 0.3,
               [(np.abs(tc - 0.40) < 0.2, zc * 0 + HEAD["calf_" + q], nrm(HEAD["foot_" + q] - HEAD["calf_" + q]), 0.40 * np.linalg.norm(HEAD["foot_" + q] - HEAD["calf_" + q]))])
    toe = FOOT[q][1]; sg = 1 if S == "L" else -1
    from_geo("cleat" + S, [g.moved((0, -0.100, -0.095)) if sg > 0 else g.moved((0, -0.100, -0.095)).mirrored() for i, g in enumerate(L.foot_geos()) if i != 1], M4(rot((0, 0, 1), toe) * 1.06, (an[0], an[1], 0.095 * 1.06)), "foot" + S, 0.35)
log("gear built")

# =============================================================================================
# 7. fold detail for the light meshes: bake the simulated cloth's normals onto them
# =============================================================================================
def bake_normals(hi, lo, path, size):
    sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.samples = 4; sc.cycles.device = "CPU"
    m = bpy.data.materials.new("bake"); m.use_nodes = True; img = bpy.data.images.new("n" + lo.name, *size, alpha=False, float_buffer=False); img.colorspace_settings.name = "Non-Color"
    t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = img; m.node_tree.nodes.active = t; keep = lo.data.materials[0]; lo.data.materials[0] = m
    for o in bpy.context.view_layer.objects: o.select_set(False); o.hide_render = o not in (hi, lo)
    hi.select_set(True); lo.select_set(True); bpy.context.view_layer.objects.active = lo
    bpy.ops.object.bake(type="NORMAL", use_selected_to_active=True, cage_extrusion=0.02, max_ray_distance=0.05, margin=12, normal_space="TANGENT")
    px = np.empty(size[0] * size[1] * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(size[1], size[0], 4)[::-1, :, :3]
    Image.fromarray((px * 255 + .5).clip(0, 255).astype(np.uint8)).save(path, quality=90); lo.data.materials[0] = keep; log("baked", os.path.basename(path), size)
if not A.nobake:
    bake_normals(jersey, jhi, os.path.join(A.out, "jersey_normal.jpg"), (2048, 1024)); bake_normals(shorts, shi, os.path.join(A.out, "shorts_normal.jpg"), (1024, 512))

# =============================================================================================
# 8. ambient occlusion per vertex, then write the two GLBs
# =============================================================================================
def arrays(o, ratio=None):
    """Per-corner data of an object, merged where everything matches: positions, normals, uvs, bone weights, triangles per material."""
    if ratio and ratio < 1:
        m = o.modifiers.new("d", "DECIMATE"); m.ratio = ratio; m.use_collapse_triangulate = True
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); o.modifiers.clear(); me.calc_loop_triangles()
    nl = len(me.loops); vi = np.empty(nl, int); me.loops.foreach_get("vertex_index", vi); n = np.empty(nl * 3, np.float32); me.corner_normals.foreach_get("vector", n); n = n.reshape(-1, 3)
    p = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", p); p = p.reshape(-1, 3)
    uv = np.zeros((nl, 2), np.float32)
    if me.uv_layers: a = np.empty(nl * 2, np.float32); me.uv_layers[0].data.foreach_get("uv", a); uv = a.reshape(-1, 2)
    gn = [g.name for g in o.vertex_groups]; w = np.zeros((len(p), len(JN)), np.float32)
    for i, v in enumerate(me.vertices):
        for g in v.groups:
            if gn[g.group] in JI: w[i, JI[gn[g.group]]] = g.weight
    w /= np.maximum(w.sum(1, keepdims=True), 1e-9)
    key = np.concatenate([vi[:, None], np.round(n * 200).astype(int), np.round(uv * 8192).astype(int)], 1); _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True); inv = inv.ravel()
    tl = np.empty(len(me.loop_triangles) * 3, int); me.loop_triangles.foreach_get("loops", tl); tl = inv[tl].reshape(-1, 3); mi = np.empty(len(me.loop_triangles), int); me.loop_triangles.foreach_get("material_index", mi)
    out = []
    for k, mt in enumerate(me.materials):
        t = tl[mi == k]
        if len(t): u, t2 = np.unique(t, return_inverse=True); f = first[u]; out.append((mt.name, p[vi[f]], n[f], uv[f], w[vi[f]], t2.reshape(-1, 3)))
    return out
HI = {"skin": 0.62, "palm": 0.42, "guard": 0.6, "sock": 0.6}                                          # what the full-detail figure can spare
def assemble(light):
    by = {}
    for o, lo, ratio in PARTS:
        for mt, *a in (arrays(lo) if light and lo else arrays(o, ratio if light else HI.get(o.name.rstrip("LR")))): by.setdefault(mt, []).append(a)
    out = {}
    for mt, l in by.items():
        off = np.cumsum([0] + [len(x[0]) for x in l]); out[mt] = [np.concatenate([x[i] for x in l]) for i in range(4)] + [np.concatenate([x[4] + o for x, o in zip(l, off)])]
    return out
DIRS = []
for i in range(40):
    z = (i + 0.5) / 40; r = math.sqrt(1 - z * z); t = i * 2.399963; DIRS.append((r * math.cos(t), r * math.sin(t), math.sqrt(z)))
def occlusion(M):
    vs = np.concatenate([m[0] for m in M.values()]); off = np.cumsum([0] + [len(m[0]) for m in M.values()]); fs = np.concatenate([m[4] + o for m, o in zip(M.values(), off)])
    bv = BVHTree.FromPolygons([tuple(v) for v in vs], [tuple(int(i) for i in f) for f in fs]); res = {}
    for mt, m in M.items():
        ao = np.empty(len(m[0]))
        for i, (p, n) in enumerate(zip(m[0], m[2 - 1])):
            n = Vector(n).normalized(); t = n.orthogonal(); b = n.cross(t); o = Vector(p) + n * 0.004; hit = 0
            for d in DIRS:
                h = bv.ray_cast(o, t * d[0] + b * d[1] + n * d[2], 0.35)
                if h[0] is not None: hit += 1 - 0.55 * h[3] / 0.35
            ao[i] = 1 - hit / len(DIRS)
        res[mt] = np.clip(0.16 + 0.98 * ao, 0, 1) ** 1.15
    return res
def write_glb(path, M, AO):
    """Plain glTF: one skinned primitive per material, sixteen joints whose rest rotations are all identity."""
    Y = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1)                                         # Blender (x, y, z) -> glTF (x, z, -y)
    js = {"asset": {"version": "2.0", "generator": "LaxFoo tools/blender_player.py"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "buffers": [{}], "skins": []}; buf = bytearray()
    def acc(a, typ, ct, target=None, norm=False, mm=False):
        while len(buf) % 4: buf.append(0)
        a = np.ascontiguousarray(a); bvw = {"buffer": 0, "byteOffset": len(buf), "byteLength": a.nbytes}
        if target: bvw["target"] = target
        buf.extend(a.tobytes()); js["bufferViews"].append(bvw); d = {"bufferView": len(js["bufferViews"]) - 1, "componentType": ct, "count": len(a), "type": typ}
        if norm: d["normalized"] = True
        if mm: d["min"] = a.min(0).tolist(); d["max"] = a.max(0).tolist()
        js["accessors"].append(d); return len(js["accessors"]) - 1
    jp = {j: Y(P[b][None])[0] for j, _, b in JOINTS}
    N = js["nodes"]; N.append({"name": "player", "children": []}); idx = {}
    for j, par, _ in JOINTS: idx[j] = len(N); N.append({"name": j, "translation": [float(x) for x in jp[j] - (jp[par] if par else 0)]}); N[idx[par] if par else 0].setdefault("children", []).append(idx[j])
    # the crosse: a frame at the butt end, +Y up the shaft, the open face of the head turned forward
    y = SD; x = nrm(np.array([1.0, 0, 0]) - y * y[0]); z = np.cross(x, y); q = Quaternion(Matrix(np.stack([Y(x[None])[0], Y(y[None])[0], Y(z[None])[0]], 1)).to_quaternion()); org = Y((GRIP_L - SD * 0.125)[None])[0]
    idx["crosse"] = len(N); N.append({"name": "crosse", "translation": [float(v) for v in org - jp["chest"]], "rotation": [q.x, q.y, q.z, q.w]}); N[idx["chest"]].setdefault("children", []).append(idx["crosse"])
    ib = np.stack([np.eye(4) for _ in JN]); ib[:, 3, :3] = [-jp[j] for j in JN]                       # column-major: translation in the last row
    js["skins"].append({"joints": [idx[j] for j in JN], "skeleton": idx["pelvis"], "inverseBindMatrices": acc(ib.astype("<f4"), "MAT4", 5126)})
    prims = []
    for mt, (p, n, uv, w, t) in M.items():
        top = np.argsort(-w, axis=1)[:, :4]; tw = np.take_along_axis(w, top, 1); tw /= tw.sum(1, keepdims=True); bw = np.round(tw * 255).astype(int); bw[:, 0] += 255 - bw.sum(1); top = np.where(bw > 0, top, 0)
        c = np.round(AO[mt][:, None] * 255).astype(np.uint8); col = np.concatenate([c, c, c, np.full_like(c, 255)], 1); js["materials"].append({"name": mt, "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 0.7}})
        at = {"POSITION": acc(Y(p).astype("<f4"), "VEC3", 5126, 34962, mm=True), "NORMAL": acc(Y(n).astype("<f4"), "VEC3", 5126, 34962), "COLOR_0": acc(col, "VEC4", 5121, 34962, True), "JOINTS_0": acc(top.astype(np.uint8), "VEC4", 5121, 34962), "WEIGHTS_0": acc(bw.astype(np.uint8), "VEC4", 5121, 34962, True)}
        if mt in ("jersey", "shorts", "skin", "eyes"): at["TEXCOORD_0"] = acc(np.stack([uv[:, 0], 1 - uv[:, 1]], 1).astype("<f4"), "VEC2", 5126, 34962)
        prims.append({"attributes": at, "indices": acc(t.astype("<u2" if len(p) < 65536 else "<u4").ravel(), "SCALAR", 5123 if len(p) < 65536 else 5125, 34963), "material": len(js["materials"]) - 1})
    js["meshes"].append({"name": "body", "primitives": prims}); N.append({"name": "body", "mesh": 0, "skin": 0}); N[0]["children"].append(len(N) - 1)
    while len(buf) % 4: buf.append(0)
    js["buffers"][0]["byteLength"] = len(buf); j = json.dumps(js, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4)
    import struct
    with open(path, "wb") as f: f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(buf)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf))
    log("wrote", os.path.basename(path), {k: len(v[4]) for k, v in M.items()}, "total tris", sum(len(v[4]) for v in M.values()), "KB", (len(buf) + len(j)) // 1024)
for light, nm in ((False, "player.glb"), (True, "player_lo.glb")):
    M = assemble(light); write_glb(os.path.join(A.out, nm), M, occlusion(M))
yz = lambda b: [round(float(HEAD[b][1]), 4), round(float(HEAD[b][2]), 4)]
def rims(o):                                                 # the garment's open edges on its own pattern, for piping
    me = o.data; bm = bmesh.new(); bm.from_mesh(me); uv = bm.loops.layers.uv.active; out = []
    for e in bm.edges:
        if len(e.link_loops) == 1: l = e.link_loops[0]; a, b = l[uv].uv, l.link_loop_next[uv].uv; out.append([round(float(x), 4) for x in (a.x, 1 - a.y, b.x, 1 - b.y)])
    bm.free(); return out
arm = float(np.linalg.norm((HEAD["lowerarm_l"] - HEAD["upperarm_l"])[1:])); pit = HEAD["upperarm_l"][2] - 0.10
json.dump({"jersey": {**JP.info(), "rims": rims(jlo)}, "shorts": {**SP.info(), "rims": rims(slo)}, "butt": 0.125, "gap": round(float(GAP), 5), "shoulder": yz("upperarm_l"), "elbow": yz("lowerarm_l"), "cuff": round(arm * 0.72, 4),
           "neckZ": round(float(NECK), 4), "armpitZ": round(float(pit), 4), "sideY": round(float(HEAD["upperarm_l"][1]) + 0.012, 4), "chestZ": round(float(pit) - 0.125, 4), "backZ": round(float(pit) - 0.215, 4), "nameZ": round(float(pit) + 0.055, 4)},
          open(os.path.join(A.out, "player.json"), "w"), indent=1); log("done")
