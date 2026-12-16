# LaxFoo Racing

**A lacrosse racing game.** Six 1:10 scale radio-control SUVs race five laps of the **Home
Circuit**, a strip of practice turf rolled through a real house and its backyard. A lacrosse
player rides in the roof hatch of every rig. Scoop ground balls, shoot on the three goals,
plunk the rig ahead, and work your way up through 50 sticks.

## Play it

**Live site:** https://jakedwyer.github.io/george/ (published from `main` by the GitHub Pages
workflow in `.github/workflows/pages.yml`).

Or open `index.html` in any modern browser. Everything is client-side, three.js is vendored
and every asset is embedded, so it also runs from `file://`.

```sh
python3 -m http.server 8000   # then visit http://localhost:8000
```

Add `?fast` to the URL for a lighter graphics mode on weak hardware. The full download is
about 35 MB, most of it scanned furniture.

## The lacrosse

- **Face-off start.** "Down", "Set", whistle.
- **Ground balls.** Yellow balls lie on the turf. Drive over one to scoop it into your
  pocket. Out of balls means out of shots.
- **Three goals.** One in the hallway and two in the backyard, each with a painted crease.
  When your aim ring jumps to a net and says **SHOOT!**, throw. A **goal** gives you the
  next stick, a fresh ball and a burst of speed. Hit the pipe and the ball kicks back out
  as a ground ball. One shot per net per lap.
- **Plunk a rival.** Throw at the rig ahead. A hit gives you the next stick and costs them
  one.
- **50 sticks.** Every stick throws faster, farther and holds more balls, from the
  Splintered Loaner up.
- **Water bottles** sit in rows of three across the turf. Grab one for a power-up.

| Power-up | What it does |
|---|---|
| **Full Pads** | Nobody can hit you for 8 seconds, and bumping a rival spins them out. |
| **Fast Break** | Way faster for 5 seconds. |
| **Fresh Cleats** | Turn on a dime and never slow down off the turf, 10 seconds. |
| **Stick Check** | Park, hop out and check every rig near you. |
| **Bucket of Balls** | Six balls at once. |

The results screen counts goals, ground balls, hits and your top stick.

## Built for a nine-year-old

**Kid Mode** is on by default. Toggle it on the title screen or in the pause menu.

- **The rig drives itself.** Auto-gas keeps you rolling, so you only steer and throw.
- **Smart steering** eases you toward the turf ahead. Your own steering always wins.
- **Auto-rescue.** Stuck or facing the wrong way? You are lifted back onto the track in a
  couple of seconds. Press `R` to ask for it yourself.
- **Lock-on throws.** A ring shows what your throw will hit, and balls curve toward it.
  Shots on goal almost always go in.
- **Fair racing.** The computer racers slow down when they get ahead.
- **Coaching tips** explain steering, throwing, shooting and power-ups the first few races.
- **Four how-to cards** before the first race, and every button has a picture on it.

**Pro Mode** turns the helpers off: manual gas, no steering help, faster rivals.

## Controls

| | Keyboard | Touch | Gamepad |
|---|---|---|---|
| Steer | `A` `D` or arrows | Big arrow buttons, or drag anywhere on the road | Left stick or D-pad |
| Gas / brake | `W` / `S` (Kid Mode has auto-gas) | GAS / BRAKE | Right / left trigger |
| Throw or shoot | `Space` or `X`, or click the road | THROW, or tap the road | **A** |
| Use power-up | `E`, `F` or `Enter` | Tap the power-up box | **X**, **B** or **Y** |
| Drift | `Shift` | DRIFT | Either bumper |
| Rescue | `R` | | |
| Pause | `Esc` or `P` | Pause button | **Start** |

Menus work with the mouse, touch, arrow keys and `Enter`, or a gamepad. On phones the pause
menu can swap the arrow buttons for a virtual joystick.

### iPhone and iPad

Works in Safari and can be added to the home screen as a full-screen app. Play in
landscape. The HUD respects the notch and home-indicator safe areas, and the renderer uses a
lighter tier on mobile GPUs.

## The track

The **Home Circuit** is a closed loop: **Garage** (face-off and finish under a gantry),
**Bedroom**, out over a ramp into the **Backyard**, back in through the **Kitchen**, the
**Living Room** and the **Hallway**. The house is real size and the rigs are 1:10, so a
sofa is a grandstand and a lacrosse ball is the size of a wheel. Lacrosse gear is lying
everywhere: sticks against the walls, helmets, gloves, ball buckets, cones, a rebounder.

## The garage

Every rig is a 4WD SUV, rarity-tiered from Common to Legendary:

| Rarity | Rigs |
|---|---|
| Common | '96 Ford Bronco XLT · Jeep Wrangler TJ · Toyota 4Runner TRD Pro · Land Rover Discovery II |
| Uncommon | Jeep Cherokee XJ · '21 Bronco Badlands · '97 4Runner Limited |
| Rare | Land Rover Defender 90 · Willys CJ-5 |
| Epic | '66 Bronco Half-Cab · Range Rover Classic |
| **Legendary** | **'85 Toyota 4Runner SR5 Soft Top**: tan, top off, and the only one in existence. Starts at Stick 3. |

Rarer rigs run hotter stats. The computer never takes the '85. If you don't drive it,
nobody does.

## The crosse-players

Two rosters: the **Cannons** (Marcus Holman, Asher Nolting, Matt Campbell, Colin Kirst,
Owen Grant) and **Carnegie Mellon** (Colin Schallenberg, Xander Dixon and a walk-on). Each
has one perk, such as faster throws, a ball vacuum or quicker reloads. The roster is the
`PLAYERS` list in `js/data.js`. The perks are game bonuses, not statements about the real
players, and the figures are generic helmeted players, not likenesses.

## How it is built

Plain script files, no build step. They load in this order:

| File | What it holds |
|---|---|
| `vendor/three-bundle.js` | three.js r152 with the glTF loader, HDR loader and post-processing passes |
| `assets/models.js` | The twelve rigs, the player, the stick and the lacrosse gear, built in Blender |
| `assets/props.js` | Scanned furniture and household props from Poly Haven |
| `assets/surfaces.js` | Scanned floor, wall, brick, wood and grass materials from Poly Haven |
| `assets/sky.js` | A real photographed sky and a daylit room for reflections |
| `assets/house.js` | The house shell with its Cycles-baked lightmaps and sun masks |
| `js/data.js` | Sticks, players, rigs, the track spline, pads, ramps, pick-ups, power-ups |
| `js/audio.js` | Procedural WebAudio music and sound effects (no audio files) |
| `js/engine.js` | Renderer, exposure, sky, sun, lightmap shading, post chain, mesh toolkit |
| `js/world.js` | The house and yard, the turf track, goals, props and pick-ups |
| `js/vehicles.js` | Rigs and players: paint, glass, chrome, jerseys, the stick pose and animation |
| `js/fx.js` | Particles, confetti and rings |
| `js/game.js` | Menus, input, race and lacrosse rules, computer racers, camera and HUD |

### How the picture is made

- **Scanned materials and furniture.** Floors, walls, brick, the fence, the lawn and 79
  pieces of furniture are photogrammetry assets from [Poly Haven](https://polyhaven.com),
  all CC0.
- **Baked global illumination.** Blender's Cycles path tracer bakes the bounced light, sky
  light and lamps into three lightmaps. The sun stays live so the rigs cast real shadows,
  and baked sun masks keep it out of the rooms it cannot reach.
- **A photographed sky** lights the yard and shows in every reflection. Rigs pick up the
  light level of wherever they are standing.
- **A camera model.** Exposure adapts between the dim hallway and the sunny yard, with a
  filmic curve, bloom, a little vignette and grain on desktop.
- **Limits.** The rigs and the player are procedural Blender models with physically based
  paint, glass and chrome but no scanned detail, so up close they read as good scale
  models, not photographs.

### Asset pipeline

```sh
pip install bpy pillow numpy          # Blender as a Python module
npm i @gltf-transform/cli             # mesh quantization and texture packing

python3 tools/polyhaven.py --cache <dir> --gt <gltf-transform>   # props.js, surfaces.js, sky.js
python3 tools/house_layout.py tools/track.json                   # where the furniture stands
python3 tools/blender_house.py --track tools/track.json --models <dir> --hdri <sky.hdr> --out build/house --bake
python3 tools/embed_house.py build/house                         # house.js
python3 tools/blender_vehicles.py --out build/vehicles           # twelve SUVs
python3 tools/blender_lax.py --out build/lax                     # player, stick, goal, gear
python3 tools/embed_models.py build/vehicles build/lax --gltf-transform <gltf-transform>   # models.js
```

## Credits

- Furniture, surface scans and HDR skies: [Poly Haven](https://polyhaven.com), CC0.
- three.js, MIT licence.
- Vehicle names are used descriptively. This is a fan project with no affiliation to any
  manufacturer, league, team or school.
