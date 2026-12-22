#!/usr/bin/env python3
"""LaxFoo Racing: where everything stands in the house.

Writes tools/house_layout.json, read by tools/blender_house.py (so the furniture shades the light bake)
and shipped to the game inside assets/house.js.  Furniture ids are Poly Haven model ids; ids starting
with "lax:" are the lacrosse props built by tools/blender_lax.py (the bake skips those).

  python3 tools/house_layout.py track.json       # track.json: centreline dump, used to check clearances
Plan coords: x right, y down.  r = yaw; at r=0 a model's front faces +y (south), r=pi/2 east, pi north, -pi/2 west.
"""
import json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
B = json.load(open(os.path.join(HERE, 'polyhaven_bounds.json')))
S = 113.0; T = 7.0; PI = math.pi
ROOMS = dict(garage=(600, 1500, 1560, 2300), bedroom=(1560, 1500, 2080, 2300), kitchen=(1500, 80, 2080, 800), living=(600, 380, 1500, 1500), hall=(60, 900, 600, 2300))
# rough real-world bounds (metres, Blender axes: x right, y back, z up) for the lacrosse props
B.update({'lax:goal': dict(min=[-2.15, -0.95, 0], max=[0.05, 0.95, 1.88]), 'lax:bucket': dict(min=[-0.16, -0.16, 0], max=[0.16, 0.16, 0.45]),
          'lax:helmet': dict(min=[-0.15, -0.11, 0], max=[0.15, 0.11, 0.26]), 'lax:glove': dict(min=[-0.17, -0.08, 0], max=[0.17, 0.08, 0.09]),
          'lax:bag': dict(min=[-0.47, -0.2, 0], max=[0.47, 0.2, 0.33]), 'lax:rebounder': dict(min=[-0.5, -0.62, 0], max=[0.5, 0.62, 1.25]),
          'lax:cone': dict(min=[-0.1, -0.1, 0], max=[0.1, 0.1, 0.23]), 'lax:disc': dict(min=[-0.1, -0.1, 0], max=[0.1, 0.1, 0.05]),
          'lax:stick': dict(min=[-0.09, -0.03, 0], max=[0.09, 0.03, 1.02]), 'lax:ball': dict(min=[-0.032, -0.032, 0], max=[0.032, 0.032, 0.064]),
          'lax:bottle': dict(min=[-0.04, -0.04, 0], max=[0.04, 0.04, 0.27]), 'lax:trophy': dict(min=[-0.1, -0.1, 0], max=[0.1, 0.1, 0.45])})
OUT = []
def foot(m, r, s=1.0):
    """footprint of model m in plan space relative to its origin after yaw r: (minx, miny, maxx, maxy)"""
    b = B[m]; xs = []; ys = []
    for lx in (b['min'][0], b['max'][0]):
        for ly in (b['min'][1], b['max'][1]):
            X = lx*math.cos(r) - ly*math.sin(r); Y = lx*math.sin(r) + ly*math.cos(r)      # Blender world
            xs.append(X*S*s); ys.append(-Y*S*s)                                            # plan
    return min(xs), min(ys), max(xs), max(ys)
def put(m, x, y, r=0.0, s=1.0, z=0.0, **kw):
    OUT.append(dict(m=m, x=round(x, 1), y=round(y, 1), r=round(r, 4), s=s, z=round(z, 1), **kw)); return OUT[-1]
def top(m, s=1.0): return B[m]['max'][2]*S*s
def wall(m, room, side, t, gap=2.0, s=1.0, z=0.0, face=None, **kw):
    """stand model m with its back against a wall of `room` (side N/S/E/W), centred at coordinate t along it"""
    x0, y0, x1, y1 = ROOMS[room]
    r = dict(N=0.0, S=PI, W=PI/2, E=-PI/2)[side] if face is None else face
    fx0, fy0, fx1, fy1 = foot(m, r, s)
    if side == 'N': x = t - (fx0+fx1)/2; y = y0 + T + gap - fy0
    elif side == 'S': x = t - (fx0+fx1)/2; y = y1 - T - gap - fy1
    elif side == 'W': y = t - (fy0+fy1)/2; x = x0 + T + gap - fx0
    else: y = t - (fy0+fy1)/2; x = x1 - T - gap - fx1
    return put(m, x, y, r, s, z, **kw)
def hang(m, room, side, t, zc, s=1.0):
    """wall-mounted: centre height zc"""
    b = B[m]; return wall(m, room, side, t, gap=0.5, s=s, z=zc - (b['min'][2]+b['max'][2])/2*S*s)

# ---------------------------------------------------------------- garage
wall('covered_car', 'garage', 'N', 1000, gap=22, face=PI/2)
wall('steel_frame_shelves_03', 'garage', 'N', 1400)
put('cardboard_box_01', 650, 1548, 0.2); put('cardboard_box_01', 652, 1550, -0.5, z=top('cardboard_box_01')); put('cardboard_box_01', 706, 1566, 1.2)
put('cement_bag', 700, 1650, 0.4)
wall('old_tyre', 'garage', 'S', 642); wall('old_tyre', 'garage', 'S', 668, gap=22, face=PI+0.25)
wall('hand_truck', 'garage', 'S', 728)
wall('Barrel_01', 'garage', 'S', 1195, gap=6); wall('propane_tank', 'garage', 'S', 1250, gap=8)
c = wall('tool_cart', 'garage', 'S', 1382, gap=4); put('metal_tool_chest', c['x'], c['y'], PI, z=top('tool_cart'))
wall('ladder_sectioned_01', 'garage', 'S', 1505, gap=1)
put('WetFloorSign_01', 905, 2176, PI+0.3); put('plastic_crate_02', 1292, 1655, 0.3); put('metal_jerrycan', 1350, 1650, -0.6)
put('lax:bag', 690, 2205, 0.5); put('lax:bucket', 1255, 2165, 0); put('lax:stick', 1553, 2190, -PI/2, lean=0.24); put('lax:stick', 1553, 2215, -PI/2, lean=0.3)
# ---------------------------------------------------------------- bedroom
wall('vintage_day_bed', 'bedroom', 'N', 1830, gap=3)
n = wall('ClassicNightstand_01', 'bedroom', 'N', 1662); put('alarm_clock_01', n['x']-12, n['y'], 0.3, z=top('ClassicNightstand_01')); put('lax:trophy', n['x']+14, n['y']-4, 0, z=top('ClassicNightstand_01'))
wall('painted_wooden_shelves', 'bedroom', 'N', 2018)
d = wall('SchoolDesk_01', 'bedroom', 'S', 1830, gap=3); put('classic_laptop', d['x']-6, d['y']+4, PI, s=0.9, z=top('SchoolDesk_01')*0.86)
put('SchoolChair_01', 1836, 2168, 0.25)
wall('painted_wooden_cabinet', 'bedroom', 'S', 1650)
put('football', 1690, 2150, 0.6); put('american_football', 1990, 1668, 0.8); put('rubber_duck_toy', 1622, 1705, 2.2); put('baseball_bat', 2010, 2170, 0.9, flat=True); put('baseball_01', 2040, 2148)
put('Ukulele_01', 1975, 2215, 0.7, flat=True)
hang('dartboard', 'bedroom', 'W', 1610, 175); hang('wall_clock', 'bedroom', 'N', 2018, 205)
put('lax:helmet', 1715, 1696, 0.9); put('lax:glove', 1760, 1706, 2.0); put('lax:glove', 1790, 1694, 0.4); put('lax:stick', 2072, 1560, -PI/2, lean=0.22); put('lax:ball', 1960, 1688); put('lax:ball', 1650, 2130)
# ---------------------------------------------------------------- kitchen
wall('electric_stove', 'kitchen', 'N', 1780, gap=1)
put('vintage_microwave', 1960, 122, 0, s=0.8, z=102); put('vintage_electric_kettle', 1700, 120, 0.5, z=102); put('pot_enamel_01', 1640, 126, 0, z=102); put('jug_01', 2030, 120, -0.4, z=102)
put('round_wooden_table_01', 1900, 702, 0); put('painted_wooden_chair_01', 1800, 702, PI/2); put('painted_wooden_chair_01', 2000, 706, -PI/2); put('painted_wooden_chair_01', 1905, 640, 0.3)
wall('painted_wooden_cabinet', 'kitchen', 'E', 718)
put('food_apple_01', 1548, 250, 0, z=102); put('bananas', 1545, 205, 0.7, z=102); put('plastic_bottle_gallon', 2052, 640, 0.3)
put('lax:bottle', 1870, 118, 0, z=102); put('lax:bottle', 1890, 126, 0, z=102); put('lax:stick', 1598, 100, 0, lean=0.2); put('lax:ball', 1700, 700)
# ---------------------------------------------------------------- living room
wall('sofa_02', 'living', 'N', 840, gap=3)
put('modern_coffee_table_01', 840, 570, PI/2)
wall('ArmChair_01', 'living', 'W', 650, gap=6, face=PI/2+0.25)
wall('side_table_01', 'living', 'N', 1030, gap=3)
wall('sofa_03', 'living', 'E', 1198, gap=6)
put('CoffeeTable_01', 1338, 1272, PI/2)
c = wall('ClassicConsole_01', 'living', 'S', 1000, gap=1); put('Television_01', c['x'], c['y']+6, PI, s=1.25, z=top('ClassicConsole_01'))
hang('hanging_picture_frame_02', 'living', 'S', 1000, 232)
wall('wooden_bookshelf_worn', 'living', 'S', 740, gap=1)
put('potted_plant_02', 648, 428, 0.5); put('mid_century_lounge_chair', 1290, 1410, PI+0.5); put('Ottoman_01', 1170, 1385, 0.2)
put('gamepad', 1010, 1375, 0.4); put('throw_pillows_01', 910, 1442, 0.3); put('boombox', 1420, 1470, PI)
hang('hanging_picture_frame_01', 'living', 'N', 1030, 180)
put('modern_ceiling_lamp_01', 1338, 1272, 0, z=305 - top('modern_ceiling_lamp_01')); put('modern_ceiling_lamp_01', 840, 570, 0, z=305 - top('modern_ceiling_lamp_01'))
put('lax:stick', 700, 520, 0.9, flat=True); put('lax:ball', 760, 600); put('lax:helmet', 1230, 1445, 2.4); put('lax:bucket', 852, 1462, 0)
# ---------------------------------------------------------------- hallway / mudroom
wall('vintage_grandfather_clock_01', 'hall', 'W', 1380, gap=2)
bn = wall('painted_wooden_bench', 'hall', 'W', 1790, gap=2)
put('lax:helmet', bn['x']+4, bn['y']-26, PI/2+0.3, z=52); put('lax:glove', bn['x']+6, bn['y']+28, 1.2, z=52)
wall('rubber_boots', 'hall', 'W', 2000, gap=4)
wall('GreenChair_01', 'hall', 'N', 150, gap=6)
t = wall('side_table_tall_01', 'hall', 'N', 330, gap=3); put('jug_01', t['x'], t['y'], 0.6, z=top('side_table_tall_01'))
hang('ornate_mirror_01', 'hall', 'E', 952, 180)
put('wicker_basket_01', 132, 1180, 0.2, s=1.3); put('potted_plant_01', 112, 2238, 0, s=1.2)
hang('hanging_picture_frame_01', 'hall', 'W', 1790, 185)      # over the bench, between the windows
put('lax:goal', 430, 2112, PI/2, s=0.75, goal=True)
put('lax:stick', 72, 1700, PI/2, lean=0.2); put('lax:stick', 72, 1722, PI/2, lean=0.26); put('lax:stick', 72, 1880, PI/2, lean=0.22)
put('lax:bag', 128, 1640, PI/2); put('lax:bucket', 250, 2235, 0); put('lax:ball', 300, 2190); put('lax:ball', 560, 2240); put('lax:ball', 120, 1100)
# ---------------------------------------------------------------- yard
put('outdoor_table_chair_set_01', 2240, 150, PI/2)
put('plastic_monobloc_chair_01', 2110, 1222, PI); put('plastic_monobloc_chair_01', 2190, 1228, PI+0.2); put('plastic_monobloc_chair_01', 2440, 885, 0.3)
put('garden_gnome', 2320, 1310, 0.6, s=1.2); put('stone_fire_pit', 1800, 1180, 0); put('plastic_monobloc_chair_01', 1690, 1150, PI/2+0.3); put('plastic_monobloc_chair_01', 1830, 1290, PI+0.2)
put('planter_box_01', 1548, 1010, PI/2); put('planter_box_01', 1548, 1330, PI/2); put('potted_plant_01', 1560, 1170, 0, s=1.3)
put('tree_stump_01', 2760, 2260, 0.4); put('watering_can_metal_01', 2320, 1612, 0.8); put('garden_hose_wall_mounted_01', 2030, 808, 0, z=70)
put('rusted_spade_01', 1640, 1480, PI, lean=0.12)
put('lax:goal', 3130, 1725, PI, goal=True)                       # dead ahead as you leave the bedroom
put('lax:goal', 2965, 370, -PI/2, goal=True)                     # dead ahead up the back straight
put('lax:rebounder', 3000, 2010, PI-0.5); put('lax:bucket', 3085, 1855, 0); put('lax:bag', 3060, 1930, 0.3)
put('lax:bucket', 2800, 400, 0); put('lax:helmet', 2760, 330, 1.0)
for i, (x, y) in enumerate([(3040, 1660), (3010, 1880), (3020, 1600), (2880, 300), (3050, 470), (2700, 360), (2620, 1320), (1780, 1420), (2000, 1100)]): put('lax:ball', x, y)
for (x, y) in [(3030, 1590), (3030, 1870), (2830, 480), (3090, 480)]: put('lax:cone', x, y)

json.dump(OUT, open(os.path.join(HERE, 'house_layout.json'), 'w'), indent=0)
print(len(OUT), 'placements')
if len(sys.argv) > 1:      # clearance check against the centreline
    trk = json.load(open(sys.argv[1])); P = trk['pts']; WALL = trk['WALL']
    def dist(x, y): return min(math.hypot(p[0]-x, p[1]-y) for p in P)
    for p in OUT:
        if p['z'] > 60: continue
        fx0, fy0, fx1, fy1 = foot(p['m'], p['r'], p['s'])
        pts = [(p['x']+fx0, p['y']+fy0), (p['x']+fx1, p['y']+fy0), (p['x']+fx0, p['y']+fy1), (p['x']+fx1, p['y']+fy1), (p['x']+(fx0+fx1)/2, p['y']+(fy0+fy1)/2)]
        d = min(dist(*q) for q in pts)
        if d < WALL + 6: print('  TOO CLOSE: %-28s at (%d,%d) clears the centreline by %d (needs %d)' % (p['m'], p['x'], p['y'], d, WALL+6))
