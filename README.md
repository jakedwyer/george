# LaxFoo Racing

**A lacrosse kart racer for kids.** Six RC rigs race five laps of the **Home Circuit**, a toy
race track laid through a real house and its backyard. Scoop lacrosse balls, plunk the racer
ahead, win better sticks, smash mystery boxes for power-ups, and be first across the line.

## Play it

**Live site:** https://jakedwyer.github.io/george/ (published from `main` by the GitHub Pages
workflow in `.github/workflows/pages.yml`).

Or open `index.html` in any modern browser. Everything is client-side and three.js is
vendored, so it also runs from `file://`.

```sh
python3 -m http.server 8000   # then visit http://localhost:8000
```

Add `?fast` to the URL for a lighter graphics mode on weak hardware.

## Built for a nine-year-old

**Kid Mode** is on by default. Toggle it on the title screen or in the pause menu.

- **The truck drives itself.** Auto-gas keeps you rolling, so you only steer and throw.
- **Smart steering** eases you toward the road ahead, firmly near the walls. Your own
  steering always wins when you push.
- **Auto-rescue.** Stuck on something or facing the wrong way? You are lifted back onto the
  track in a couple of seconds. Press `R` to ask for it yourself.
- **Lock-on throws.** A ring shows who your throw will hit, and balls curve toward them.
- **Fair racing.** The computer racers slow down when they get ahead and go easy on you
  right after you have been plunked, so the pack stays together.
- **Coaching bubbles** explain steering, throwing, power-ups and ramps the first few races,
  then get out of the way.
- **Three how-to cards** before the first race, and every button has a picture on it.

**Pro Mode** turns the helpers off: manual gas, no steering help, faster rivals.

## How a race works

- **Five laps, six racers.** Your place, lap, time, a minimap and the running order are
  always on screen.
- **Scoop and throw.** Drive over the glowing yellow balls to scoop them. Throw to plunk
  the racer ahead. Every hit gives you the next stick of **50**: faster throws, longer
  range, bigger balls, more balls in the pocket. Get plunked and you drop a stick.
- **Mystery boxes** come in rows of three across the road. Smash one and a roulette picks
  a power-up. Racers further back get the stronger ones.
- **Boost pads** fire you forward. **Jump ramps** send you flying.
- **Drift** through a bend and let go for a mini-turbo. Blue sparks are good, orange are
  better.
- Finish on the podium for stars, confetti and a results table. Your wins, best race and
  best lap are saved on the device.

### Power-ups

| Power-up | What it does |
|---|---|
| **Star Power** | Nobody can plunk you for 8 seconds, and bumping a rival spins them out. |
| **Rocket Boost** | Way faster for 5 seconds, with flames. |
| **Sticky Tires** | Turn on a dime and never slow down on the edges, 10 seconds. |
| **Hop Out & Swing** | Park, hop out and whack every rig near you. |
| **Ball Storm** | Six balls at once. |

## Controls

| | Keyboard | Touch | Gamepad |
|---|---|---|---|
| Steer | `A` `D` or arrows | Big arrow buttons, or drag anywhere on the road | Left stick or D-pad |
| Gas / brake | `W` / `S` (Kid Mode has auto-gas) | GAS / BRAKE | Right / left trigger |
| Throw | `Space` or `X`, or click the road | THROW, or tap the road | **A** |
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

The **Home Circuit** is a closed loop through six rooms: **Garage** (start and finish under
a gantry with working start lights), **Bedroom**, **Backyard**, **Kitchen**, **Living Room**
and **Hallway**. You are the size of an RC car, so everything around you is giant: a bed, a
couch, a fridge, a swing set, a pool with a rubber duck. The road dives under the kitchen
table and through a cardboard-box speed tunnel. Doorways carry the room name, the walls are
toy bricks, and every corner has chevron boards.

## The garage

Every rig is a 4WD SUV, rarity-tiered from Common to Legendary:

| Rarity | Rigs |
|---|---|
| Common | '96 Ford Bronco XLT · Jeep Wrangler TJ · Toyota 4Runner TRD Pro · Land Rover Discovery II |
| Uncommon | Jeep Cherokee XJ · '21 Bronco Badlands · '97 4Runner Limited |
| Rare | Land Rover Defender 90 · Willys CJ-5 |
| Epic | '66 Bronco Half-Cab · Range Rover Classic |
| **Legendary** | **'85 Toyota 4Runner SR5 Soft Top**: tan, open-top, and the only one in existence. Starts at Stick 3. |

Rarer rigs run hotter stats. The computer never takes the '85. If you don't drive it,
nobody does.

## The crosse-players

Two rosters: the **Cannons** (Marcus Holman, Asher Nolting, Matt Campbell, Colin Kirst,
Owen Grant) and **Carnegie Mellon** (Colin Schallenberg, Xander Dixon and a walk-on). Each
has one perk, such as faster throws, a ball vacuum or quicker reloads. The roster is the
`PLAYERS` list in `js/data.js`. The perks are game bonuses, not statements about the real
players.

## How it is built

Plain script files, no build step. They load in this order:

| File | What it holds |
|---|---|
| `vendor/three-bundle.js` | three.js r152 with the glTF loader and post-processing passes |
| `assets/models.js`, `assets/textures.js` | Blender-built models and Cycles-baked PBR textures as data URIs |
| `js/data.js` | Sticks, players, rigs, the track spline, pads, ramps, item rows, power-ups |
| `js/audio.js` | Procedural WebAudio music and sound effects (no audio files) |
| `js/engine.js` | Renderer, tone mapping, sky shader, lights, post chain, mesh toolkit |
| `js/world.js` | The house and backyard: road, curbs, brick walls, rooms and every prop |
| `js/vehicles.js` | Rigs, drivers and sticks from the Blender assets, with tinting |
| `js/fx.js` | Instanced particles, confetti and shock rings |
| `js/game.js` | Menus, input, race logic, computer racers, camera and HUD |

Graphics: a stylized sky shader with drifting clouds and far mountains, soft sun shadows,
image-based lighting, a filmic tone curve, MSAA and bloom on desktop. The static world is
merged into about 120 draw batches so it stays quick on phones.

### Blender asset pipeline

The rigs, drivers and crosse are generated by `tools/blender_build.py`, a parametric
Blender script that runs headless through the `bpy` pip module. `tools/blender_textures.py`
bakes seamless albedo, normal and roughness sets with Cycles, and `tools/embed_textures.py`
embeds the sets the game uses.

```sh
pip install bpy
./tools/optimize_models.sh     # models -> assets/models.js ; bakes -> assets/textures.js
```
