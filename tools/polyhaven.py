#!/usr/bin/env python3
"""LaxFoo Racing: fetch and pack the CC0 Poly Haven assets (polyhaven.com, all CC0).

  python3 tools/polyhaven.py --cache <dir> --gt <path to gltf-transform> [--only models|textures|sky]

Writes  assets/props.js     furniture + props as small GLBs (WebP textures, quantized), data URIs
        assets/surfaces.js  tiling PBR sets for floors, walls and the yard
        assets/sky.js       sky / room lighting (Radiance HDR) + the backdrop photo
Everything is embedded as data URIs so the game still runs from file:// and from a single folder.
"""
import os, sys, json, base64, subprocess, argparse, glob, shutil, concurrent.futures as cf
import numpy as np
from PIL import Image
ap = argparse.ArgumentParser(); ap.add_argument('--cache', required=True); ap.add_argument('--gt', default='gltf-transform')
ap.add_argument('--only', default=''); ap.add_argument('--house', default='', help='dir with sky_nosun.hdr from blender_house.py')
A = ap.parse_args()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = os.path.abspath(A.cache); os.makedirs(C, exist_ok=True)
API, UA = 'https://api.polyhaven.com', 'laxfoo-asset-fetch'

def curl(url, out=None):
    if out:
        if not (os.path.exists(out) and os.path.getsize(out) > 0):
            os.makedirs(os.path.dirname(out), exist_ok=True); subprocess.check_call(['curl', '-sf', '-A', UA, '-o', out, url])
        return out
    return subprocess.check_output(['curl', '-sf', '-A', UA, url])
def uri(path, mime): return 'data:%s;base64,%s' % (mime, base64.b64encode(open(path, 'rb').read()).decode())

# ---------------------------------------------------------------- models
# id: (texture class, simplify ratio).  class = (base colour px, normal/ARM px)
CLS = dict(L=(1024, 512), M=(512, 256), S=(256, 256), T=(256, 128))
MODELS = {
 # living room
 'sofa_03': ('L', 1), 'sofa_02': ('L', 1), 'mid_century_lounge_chair': ('M', 1), 'modern_arm_chair_01': ('M', 1), 'ArmChair_01': ('M', 1),
 'CoffeeTable_01': ('M', 0.6), 'modern_coffee_table_01': ('M', 1), 'Television_01': ('M', 1), 'ClassicConsole_01': ('M', 1), 'wooden_bookshelf_worn': ('L', 0.7),
 'potted_plant_02': ('M', 0.12), 'throw_pillows_01': ('S', 1), 'gamepad': ('S', 0.5), 'boombox': ('S', 0.6), 'hanging_picture_frame_01': ('S', 1),
 'hanging_picture_frame_02': ('S', 1), 'modern_ceiling_lamp_01': ('S', 1), 'Ottoman_01': ('M', 1), 'side_table_01': ('S', 1),
 # kitchen
 'electric_stove': ('M', 0.6), 'vintage_microwave': ('S', 1), 'round_wooden_table_01': ('M', 1), 'painted_wooden_chair_01': ('S', 1), 'painted_wooden_cabinet': ('M', 1),
 'food_apple_01': ('T', 0.3), 'bananas': ('S', 0.12), 'jug_01': ('T', 1), 'pot_enamel_01': ('S', 0.4), 'vintage_electric_kettle': ('S', 0.3),
 'plastic_bottle_gallon': ('S', 0.3),
 # garage
 'covered_car': ('L', 1), 'metal_tool_chest': ('M', 0.5), 'tool_cart': ('M', 0.35), 'steel_frame_shelves_03': ('M', 1), 'cardboard_box_01': ('M', 0.2),
 'metal_jerrycan': ('S', 0.25), 'old_tyre': ('M', 1), 'Barrel_01': ('M', 1), 'ladder_sectioned_01': ('S', 0.3), 'hand_truck': ('S', 0.4), 'propane_tank': ('S', 1),
 'WetFloorSign_01': ('S', 1), 'plastic_crate_02': ('S', 1), 'cement_bag': ('S', 1), 'sledgehammer_01': ('T', 1), 'tire_pump': ('T', 1),
 # bedroom
 'vintage_day_bed': ('L', 1), 'ClassicNightstand_01': ('S', 1), 'alarm_clock_01': ('T', 0.4), 'desk_lamp_arm_01': ('S', 0.25), 'SchoolDesk_01': ('M', 1),
 'SchoolChair_01': ('M', 1), 'classic_laptop': ('S', 0.4), 'painted_wooden_shelves': ('S', 1), 'football': ('S', 1), 'american_football': ('S', 1),
 'baseball_01': ('T', 0.3), 'baseball_bat': ('T', 1), 'rubber_duck_toy': ('S', 1), 'Ukulele_01': ('S', 0.6), 'dartboard': ('S', 1), 'wall_clock': ('S', 1),
 # hallway
 'painted_wooden_bench': ('M', 1), 'vintage_grandfather_clock_01': ('M', 1), 'ornate_mirror_01': ('S', 0.4), 'rubber_boots': ('S', 0.15), 'side_table_tall_01': ('S', 1),
 'wicker_basket_01': ('S', 0.3), 'GreenChair_01': ('M', 1),
 # yard
 'outdoor_table_chair_set_01': ('M', 1), 'plastic_monobloc_chair_01': ('S', 1), 'garden_gnome': ('S', 0.3), 'planter_box_01': ('M', 1), 'potted_plant_01': ('M', 0.05),
 'watering_can_metal_01': ('S', 0.4), 'stone_fire_pit': ('M', 1), 'tree_stump_01': ('M', 0.2), 'rusted_spade_01': ('S', 0.4), 'garden_hose_wall_mounted_01': ('S', 0.5),
}
def fetch_model(mid):
    d = os.path.join(C, 'models', mid); g = glob.glob(d + '/*.gltf')
    if g: return g[0]
    e = json.loads(curl('%s/files/%s' % (API, mid)))['gltf']['1k']['gltf']
    main = curl(e['url'], os.path.join(d, os.path.basename(e['url'])))
    for k, v in e['include'].items(): curl(v['url'], os.path.join(d, k))
    return main
def pack_model(mid):
    cls, ratio = MODELS[mid]; base, aux = CLS[cls]; src = fetch_model(mid)
    od = os.path.join(C, 'opt'); os.makedirs(od, exist_ok=True); out = os.path.join(od, mid + '.glb'); t = os.path.join(od, mid + '.t%d.glb')
    if os.path.exists(out): return mid, os.path.getsize(out)
    run = lambda *a: subprocess.check_call([A.gt, *a], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    run('copy', src, t % 0)
    run('resize', t % 0, t % 1, '--width', str(base), '--height', str(base))
    for i, pat in enumerate(('*nor*', '*arm*', '*rough*', '*metal*')):
        run('resize', t % (1+i), t % (2+i), '--width', str(aux), '--height', str(aux), '--pattern', pat)
    opt = ['optimize', t % 5, out, '--compress', 'quantize', '--texture-compress', 'webp', '--palette', 'false', '--instance', 'false',
           '--simplify', 'true' if ratio < 1 else 'false']
    if ratio < 1: opt += ['--simplify-ratio', str(ratio), '--simplify-error', '0.004']
    run(*opt)
    for i in range(6):
        if os.path.exists(t % i): os.remove(t % i)
    return mid, os.path.getsize(out)
def do_models():
    with cf.ThreadPoolExecutor(3) as ex: sizes = dict(ex.map(pack_model, MODELS))
    tot = sum(sizes.values()); print('models: %d, %.1f MB' % (len(sizes), tot/1e6))
    print(' '.join('%s:%dK' % (k, v//1024) for k, v in sorted(sizes.items(), key=lambda kv: -kv[1])[:14]))
    with open(os.path.join(ROOT, 'assets', 'props.js'), 'w') as f:
        f.write('// CC0 furniture and props from polyhaven.com, packed by tools/polyhaven.py (WebP textures, quantized GLB).\n')
        f.write('window.LAXFOO_PROPS = ' + json.dumps({m: uri(os.path.join(C, 'opt', m + '.glb'), 'model/gltf-binary') for m in MODELS}) + ';\n')

# ---------------------------------------------------------------- tiling surfaces
# name: (polyhaven id, colour px, normal px, rough px or 0, recolour fn name or None)
SURF = {
 'wood':     ('laminate_floor_02', 1024, 1024, 512, None),
 'parquet':  ('herringbone_parquet', 1024, 1024, 512, None),
 'tile':     ('interior_tiles', 1024, 1024, 512, None),
 'concrete': ('concrete_floor_02', 1024, 1024, 512, None),
 'carpet':   ('dirty_carpet', 512, 512, 0, 'carpet'),
 'turf':     ('dirty_carpet', 512, 512, 0, 'turf'),
 'lawn':     ('leafy_grass', 1024, 1024, 0, 'lawn'),
 'plaster':  ('painted_plaster_wall', 512, 512, 0, 'plaster'),
 'brick':    ('red_brick', 1024, 512, 0, None),
 'patio':    ('large_floor_tiles_02', 1024, 512, 512, None),
 'planks':   ('wood_planks', 512, 512, 0, None),
 'marble':   ('marble_01', 512, 256, 0, None),
 'cabinet':  ('kitchen_wood', 512, 256, 0, None),
}
def lum(a): return a[:, :, 0]*0.299 + a[:, :, 1]*0.587 + a[:, :, 2]*0.114
def blur_box(L, r):
    """cheap wide blur (summed-area box, wrapped so the texture still tiles)"""
    for ax in (0, 1):
        c = np.cumsum(np.concatenate([L.take(range(-r, 0), axis=ax), L, L.take(range(0, r+1), axis=ax)], axis=ax), axis=ax)
        L = (c.take(range(2*r+1, 2*r+1+L.shape[ax]), axis=ax) - c.take(range(0, L.shape[ax]), axis=ax))/(2*r+1)
    return L
def recolour(kind, im):
    a = np.asarray(im.convert('RGB')).astype(np.float32)/255.0; L = lum(a)
    fine = L - blur_box(L, max(4, L.shape[0]//40))            # the weave / blades, without the scan's stains and blotches
    fine = fine/(fine.std() + 1e-6); L = (L - L.mean())/(L.std() + 1e-6)
    if kind == 'carpet': base, k, d = np.array([0.66, 0.67, 0.70]), 0.06, fine      # soft grey-blue loop pile
    elif kind == 'turf': base, k, d = np.array([0.27, 0.49, 0.24]), 0.075, fine     # practice turf: even green, fine fibre grain
    elif kind == 'plaster': base, k, d = np.array([0.90, 0.90, 0.90]), 0.010, fine  # neutral so rooms can tint it
    elif kind == 'lawn':                                                           # keep the scan's blades, pull every hue to sunlit lawn green
        g = np.array([0.45, 0.55, 0.24]); dk = np.array([0.23, 0.33, 0.12]); t = np.clip(0.5 + (0.75*fine + 0.25*L)*0.26, 0, 1)[:, :, None]
        return Image.fromarray((np.clip(dk*(1-t) + g*t, 0, 1)*255).astype(np.uint8))
    out = base[None, None, :]*(1 + k*np.clip(d, -3, 3))[:, :, None]
    return Image.fromarray((np.clip(out, 0, 1)*255).astype(np.uint8))
def do_textures():
    sets = {}; tot = 0; td = os.path.join(C, 'tex'); os.makedirs(td, exist_ok=True)
    for name, (tid, cpx, npx, rpx, fn) in SURF.items():
        info = json.loads(curl('%s/files/%s' % (API, tid))); s = {}
        def get(m):
            for res in ('2k', '1k'):
                try: return Image.open(curl(info[m][res]['jpg']['url'], os.path.join(td, '%s_%s_%s.jpg' % (tid, m, res))))
                except KeyError: pass
            raise KeyError(m)
        def put(key, im, px, q, mode='RGB'):
            nonlocal tot
            p = os.path.join(td, 'out_%s_%s.jpg' % (name, key)); im.convert(mode).resize((px, px), Image.LANCZOS).save(p, quality=q, optimize=True)
            s[key] = uri(p, 'image/jpeg'); tot += os.path.getsize(p)
        d = get('Diffuse'); put('map', recolour(fn, d) if fn else d, cpx, 80)
        put('normal', get('nor_gl'), npx, 78)
        if rpx: put('rough', get('Rough'), rpx, 75, 'L')
        sets[name] = s
    print('surfaces: %d sets, %.1f MB' % (len(sets), tot/1e6))
    with open(os.path.join(ROOT, 'assets', 'surfaces.js'), 'w') as f:
        f.write('// CC0 scanned PBR surfaces from polyhaven.com, packed by tools/polyhaven.py. sets[name] = {map, normal, rough?}\n')
        f.write('window.LAXFOO_TEX = ' + json.dumps({'sets': sets}) + ';\n')

# ---------------------------------------------------------------- sky + room light
def do_sky():
    import bpy
    def load(p):
        im = bpy.data.images.load(p); w, h = im.size; a = np.empty(w*h*4, dtype=np.float32); im.pixels.foreach_get(a); bpy.data.images.remove(im)
        return a.reshape(h, w, 4)
    def save_hdr(a, p):
        h, w = a.shape[:2]; im = bpy.data.images.new('o', w, h, alpha=False, float_buffer=True); im.colorspace_settings.name = 'Linear Rec.709'
        im.pixels.foreach_set(np.ascontiguousarray(a.ravel())); im.update(); im.filepath_raw = p; im.file_format = 'HDR'; im.save(); bpy.data.images.remove(im)
    def shrink(a, f):
        h, w = a.shape[:2]; return a.reshape(h//f, f, w//f, f, 4).mean((1, 3))
    sd = os.path.join(C, 'sky'); os.makedirs(sd, exist_ok=True); out = {}
    # outdoor image-based light: the 1k sky with the sun disc clamped out (the game adds the sun as a real light)
    out['env'] = uri(os.path.join(A.house, 'sky_nosun.hdr'), 'image/vnd.radiance')
    # one neutral daylit room for indoor reflections + fill, normalised to mean radiance 1
    room = shrink(load(curl('https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/lebombo_1k.hdr', os.path.join(sd, 'lebombo_1k.hdr'))), 2)
    room[:, :, :3] = np.minimum(room[:, :, :3], 40.0); room[:, :, :3] /= room[:, :, :3].mean(); p = os.path.join(sd, 'room.hdr'); save_hdr(room, p)
    out['room'] = uri(p, 'image/vnd.radiance')
    # backdrop: the 4k sky, top 62% (the yard hides the rest), Reinhard + gamma encoded so highlights survive 8 bits
    sky = load(curl('https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/4k/suburban_garden_4k.hdr', os.path.join(sd, 'suburban_garden_4k.hdr')))[::-1, :, :3]
    keep = int(sky.shape[0]*0.62); sky = np.minimum(sky[:keep], 60.0); enc = (sky/(1.0 + sky))**(1/2.2)
    p = os.path.join(sd, 'backdrop.jpg'); Image.fromarray((np.clip(enc, 0, 1)*255 + 0.5).astype(np.uint8)).save(p, quality=86, optimize=True)
    out['backdrop'] = uri(p, 'image/jpeg'); out['backdropKeep'] = 0.62
    print('sky: env %.1f MB, room %.2f MB, backdrop %.1f MB' % (os.path.getsize(os.path.join(A.house, 'sky_nosun.hdr'))/1e6, os.path.getsize(os.path.join(sd, 'room.hdr'))/1e6, os.path.getsize(p)/1e6))
    with open(os.path.join(ROOT, 'assets', 'sky.js'), 'w') as f:
        f.write('// Sky + room lighting from polyhaven.com HDRIs (suburban_garden, lebombo; CC0), packed by tools/polyhaven.py.\n')
        f.write('window.LAXFOO_SKY = ' + json.dumps(out) + ';\n')

if A.only in ('', 'models'): do_models()
if A.only in ('', 'textures'): do_textures()
if A.only in ('', 'sky'): do_sky()
