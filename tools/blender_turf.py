#!/usr/bin/env python3
"""LaxFoo Racing: a seamless tile of field turf. Blades are modelled, lit from the sky only and looked at from straight above.

    python3 tools/blender_turf.py <out dir> [--size 1024] [--pack assets/surfaces.js]

Writes turf_color.jpg (blade colour with its own shading), turf_normal.jpg (tangent space, OpenGL) and turf_height.jpg.
"""
import math, os, sys, time
import numpy as np
import bpy
OUT = os.path.abspath(sys.argv[1]); SIZE = int(sys.argv[sys.argv.index("--size") + 1]) if "--size" in sys.argv else 1024
os.makedirs(OUT, exist_ok=True); T0 = time.time(); rng = np.random.default_rng(11)
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene

# ---- blades: tufts stitched in rows, each a few curved ribbons leaning their own way. The tile is 1 x 1; blades near an edge are copied across it
ROWS, PER = 46, 46; SEG = 4
tx, ty = np.meshgrid((np.arange(PER) + .5) / PER, (np.arange(ROWS) + .5) / ROWS); tuft = np.stack([tx.ravel(), ty.ravel()], 1) + rng.normal(0, 0.0055, (ROWS * PER, 2))
NB = 34; c = np.repeat(tuft, NB, 0) + rng.normal(0, 0.0085, (len(tuft) * NB, 2)); n = len(c)
nap = 0.55 + 0.35 * np.sin(2 * math.pi * (c[:, 0] + 2 * c[:, 1])) + 0.3 * np.sin(2 * math.pi * (3 * c[:, 0] - c[:, 1]) + 1)      # gentle, tiling drift in which way the pile lies
yaw = nap + rng.normal(0, 1.15, n); lean = np.clip(rng.gamma(4, 0.20, n), 0.2, 1.5); h = rng.uniform(0.022, 0.038, n); w = rng.uniform(0.0011, 0.0019, n)
shade = rng.uniform(0, 1, n); kind = rng.choice(3, n, p=[0.52, 0.36, 0.12])                                                  # field green, lime green, tan thatch
h[kind == 2] *= 0.55; lean[kind == 2] += 0.5
t = np.linspace(0, 1, SEG + 1); d = np.stack([np.cos(yaw), np.sin(yaw)], 1); s = np.stack([-np.sin(yaw), np.cos(yaw)], 1) ; twist = rng.normal(0, 0.5, n)
P = np.zeros((n, SEG + 1, 2, 3))
for i, a in enumerate(t):
    ang = lean * (0.35 + 0.65 * a) * a; r = h * a; x = c + d * (np.sin(ang) * r)[:, None]; z = np.cos(ang) * r; hw = w * (1 - 0.75 * a ** 2.2)
    for j, sg in enumerate((-1, 1)): P[:, i, j, :2] = x + s * (sg * hw)[:, None]; P[:, i, j, 2] = z + sg * hw * twist * 0.8
sets = [np.arange(n)]; shift = [np.zeros((n, 2))]
for dx in (-1, 0, 1):
    for dy in (-1, 0, 1):
        if dx or dy:
            q = c + [dx, dy]; m = np.where((q[:, 0] > -0.05) & (q[:, 0] < 1.05) & (q[:, 1] > -0.05) & (q[:, 1] < 1.05))[0]; sets.append(m); shift.append(np.tile([[dx, dy]], (len(m), 1)))
idx = np.concatenate(sets); V = P[idx].copy(); V[..., :2] += np.concatenate(shift)[:, None, None, :]; m = len(idx); V = V.reshape(-1, 3)
b = np.arange(m)[:, None] * (SEG + 1) * 2 + np.arange(SEG)[None] * 2; F = np.stack([b, b + 1, b + 3, b + 2], -1).reshape(-1, 4)
GREEN = np.array([[0.115, 0.235, 0.040], [0.215, 0.340, 0.075], [0.380, 0.320, 0.170]]); col = GREEN[kind] * (0.72 + 0.56 * shade)[:, None]
tip = (0.45 + 0.62 * t)[None, :, None, None]; C = np.broadcast_to(col[idx][:, None, None, :], (m, SEG + 1, 2, 3)) * tip; C = np.concatenate([C, np.ones((m, SEG + 1, 2, 1))], -1).reshape(-1, 4)
me = bpy.data.meshes.new("blades"); me.vertices.add(len(V)); me.vertices.foreach_set("co", V.astype(np.float32).ravel()); me.loops.add(F.size); me.loops.foreach_set("vertex_index", F.ravel().astype(np.int32))
me.polygons.add(len(F)); me.polygons.foreach_set("loop_start", np.arange(0, F.size, 4, dtype=np.int32)); me.update(calc_edges=True); me.polygons.foreach_set("use_smooth", np.ones(len(F), bool))
a = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT"); a.data.foreach_set("color", C.astype(np.float32).ravel()); ob = bpy.data.objects.new("blades", me); sc.collection.objects.link(ob)
print("blades", m, "quads", len(F), round(time.time() - T0, 1), flush=True)

def mat(name):
    x = bpy.data.materials.new(name); x.use_nodes = True; nt = x.node_tree; nt.nodes.clear(); o = nt.nodes.new("ShaderNodeOutputMaterial"); return x, nt, o
blade, nt, o = mat("blade"); at = nt.nodes.new("ShaderNodeVertexColor"); at.layer_name = "Col"; bs = nt.nodes.new("ShaderNodeBsdfDiffuse"); tr = nt.nodes.new("ShaderNodeBsdfTranslucent"); mx = nt.nodes.new("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.3
for k in (bs, tr): nt.links.new(at.outputs[0], k.inputs[0])
nt.links.new(bs.outputs[0], mx.inputs[1]); nt.links.new(tr.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], o.inputs[0])
soil, nt, o = mat("soil"); bs = nt.nodes.new("ShaderNodeBsdfDiffuse"); bs.inputs[0].default_value = (0.045, 0.060, 0.022, 1); nt.links.new(bs.outputs[0], o.inputs[0])
def emit(name, build): x, nt, o = mat(name); e = nt.nodes.new("ShaderNodeEmission"); nt.links.new(build(nt), e.inputs[0]); nt.links.new(e.outputs[0], o.inputs[0]); return x
def normal(nt):                                              # the visible side's normal, 0..1
    g = nt.nodes.new("ShaderNodeNewGeometry"); a = nt.nodes.new("ShaderNodeVectorMath"); a.operation = "MULTIPLY_ADD"; a.inputs[1].default_value = a.inputs[2].default_value = (.5, .5, .5); nt.links.new(g.outputs["Normal"], a.inputs[0]); return a.outputs[0]
def height(nt):
    g = nt.nodes.new("ShaderNodeNewGeometry"); sp = nt.nodes.new("ShaderNodeSeparateXYZ"); k = nt.nodes.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = 1 / 0.034; nt.links.new(g.outputs["Position"], sp.inputs[0]); nt.links.new(sp.outputs[2], k.inputs[0]); return k.outputs[0]
bpy.ops.mesh.primitive_plane_add(size=3, location=(0.5, 0.5, 0)); gr = bpy.context.object
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); cam.data.type = "ORTHO"; cam.data.ortho_scale = 1.0; cam.location = (0.5, 0.5, 1); sc.collection.objects.link(cam); sc.camera = cam
wd = bpy.data.worlds.new("w"); sc.world = wd; wd.use_nodes = True; wd.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
sc.render.engine = "CYCLES"; sc.cycles.use_denoising = False; sc.cycles.max_bounces = 4; sc.render.resolution_x = sc.render.resolution_y = SIZE; sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_depth = "8"; sc.render.filter_size = 1.2
def shoot(name, mb, mg, samples, view):
    ob.data.materials.clear(); ob.data.materials.append(mb); gr.data.materials.clear(); gr.data.materials.append(mg); sc.cycles.samples = samples; sc.view_settings.view_transform = view; p = os.path.join(OUT, name + ".png"); sc.render.filepath = p; bpy.ops.render.render(write_still=True); print(name, round(time.time() - T0, 1), flush=True); return p
from PIL import Image
g = lambda p: np.asarray(Image.open(p).convert("RGB")).astype(np.float32) / 255
c = g(shoot("c", blade, soil, 28, "Standard")); nm = emit("n", normal); hm = emit("h", height)
n = g(shoot("n", nm, nm, 12, "Raw")); hh = g(shoot("h", hm, hm, 12, "Raw"))
v = n * 2 - 1; v[..., 2] = np.maximum(v[..., 2], 0.15) + 0.35; v /= np.linalg.norm(v, axis=2, keepdims=True)      # soften: whole blades, not just their steepest sides
save = lambda a, f, q: Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)).save(os.path.join(OUT, f), quality=q, optimize=True)
save(c, "turf_color.jpg", 84); save(v * .5 + .5, "turf_normal.jpg", 80); save(hh[..., 0], "turf_height.jpg", 80)
for f in ("c.png", "n.png", "h.png"): os.remove(os.path.join(OUT, f))
print("mean colour", (c.reshape(-1, 3).mean(0) * 255).round(), {f: os.path.getsize(os.path.join(OUT, f)) // 1024 for f in os.listdir(OUT)}, "KB", round(time.time() - T0, 1), "s")
if "--pack" in sys.argv:                                     # swap the tile into assets/surfaces.js
    import base64, json
    dst = sys.argv[sys.argv.index("--pack") + 1]; s = open(dst).read(); i = s.index("{", s.index("window.")); j = s.rindex("}") + 1; d = json.loads(s[i:j])
    b64 = lambda f: "data:image/jpeg;base64," + base64.b64encode(open(os.path.join(OUT, f), "rb").read()).decode()
    d["sets"]["turf"] = {"map": b64("turf_color.jpg"), "normal": b64("turf_normal.jpg")}
    open(dst, "w").write(s[:i] + json.dumps(d) + s[j:]); print("packed into", dst)
