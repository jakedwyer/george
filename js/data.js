'use strict';
/* ================================================================
   LAXFOO RACING — shared data
   Sticks, crosse-players, rigs, the Home Field circuit and its power-ups.
   Loaded first; every other script reads these globals.
   ================================================================ */

const TAU = Math.PI*2;
const clamp = (v,a,b)=>Math.max(a,Math.min(b,v));
const lerp = (a,b,t)=>a+(b-a)*t;
const dist = (x1,y1,x2,y2)=>Math.hypot(x2-x1,y2-y1);
const angDiff = (a,b)=>{let d=(b-a)%TAU; if(d>Math.PI)d-=TAU; if(d<-Math.PI)d+=TAU; return d;};
const rnd = (a,b)=>a+Math.random()*(b-a);
const pick = arr=>arr[Math.floor(Math.random()*arr.length)];
const $ = id=>document.getElementById(id);
// tiny localStorage wrapper (private windows and file:// can throw)
const store = {
  get(k,d){ try{ const v=localStorage.getItem("laxfoo."+k); return v===null?d:v; }catch(_){ return d; } },
  set(k,v){ try{ localStorage.setItem("laxfoo."+k,String(v)); }catch(_){} },
};

/* ---------------- PLATFORM ---------------- */
// What is the main pointer? A finger (phone, iPad) starts on the joystick. A mouse starts on the arrow keys, even on
// a laptop whose screen also happens to take touch. Whatever gets used next wins: see setInputMode() in game.js.
const IPAD=/iPad/.test(navigator.userAgent)||(navigator.platform==="MacIntel"&&navigator.maxTouchPoints>1);     // iPadOS says it is a Mac
const TOUCH=IPAD||!!(window.matchMedia&&matchMedia("(pointer: coarse)").matches);
const MOBILE=TOUCH&&Math.min(screen.width,screen.height)<=1100;   // phones + iPads: lighter render tier
const FAST=/[?&]fast/.test(location.search);                      // low-fx mode for weak hardware / CI
if(TOUCH)document.body.classList.add("touch");

/* ---------------- THE 50 STICKS ---------------- */
const STICKS = [
  "Splintered Loaner","Backyard Shorty","Garage Sale Special","Duct-Tape Twig","Hand-Me-Down Hickory",
  "Rusty Screamer","Driveway Dangler","Wooden Wonder","Old Faithful","The Fence Post",
  "Alley Whip","Curbside Cannon","Thrift Store Thunder","The Yard Stick","Suburban Slinger",
  "Cul-de-Sac Cradle","The Mailbox Menace","Two-Car Garage Gale","Minivan Missile","The Carpool Cannon",
  "Varsity Viper","Wing-Dodger Whistler","The Highway Hurler","Interstate Interceptor","Overpass Overlord",
  "The Speed Bump","Torque Wrench","The Gear Shifter","Clutch Cradler","Turbo Twig",
  "The Supercharger","Nitro Netter","The Redline Rocket","Burnout Bringer","The Drift King",
  "Four-Wheel Fury","Mudslinger Supreme","The Trailblazer","Summit Slinger","The Avalanche",
  "Thunderhead","The Hurricane Hurler","Cyclone Sidewall","The Earthquake","Meteor Mesher",
  "The Supernova","Galaxy Gouger","The Singularity","Mythic Crosse of Foo","THE GOLDEN CROSSE"
];
const MAX_STICK = 50;
function stickStats(lv){
  return {
    throwSpeed: 560 + lv*13,
    cooldown: Math.max(0.22, 0.62 - lv*0.008),
    ballR: 7 + lv*0.10,
    range: 480 + lv*9,
    carry: 2 + Math.floor(lv/12),
    spread: lv>=45 ? 3 : (lv>=28 ? 2 : 1),
    stun: 1.1 + lv*0.008
  };
}


/* ---------------- CROSSE-PLAYERS ---------------- */
// Kits by team: jersey, its trim, shorts and helmet shell. Colours only, no logos.
const TEAMS = {
  atlas:    {name:"New York Atlas", short:"Atlas",          jersey:"#1c4db3", trim:"#f4f6f8", shorts:"#122a63", helmet:"#f1f3f5"},
  cannons:  {name:"Boston Cannons", short:"Cannons",          jersey:"#16264d", trim:"#c8102e", shorts:"#16264d", helmet:"#f1f3f5"},
  waterdogs:{name:"Philadelphia Waterdogs", short:"Waterdogs",  jersey:"#4c2a91", trim:"#f4f6f8", shorts:"#17131f", helmet:"#17131f"},
  outlaws:  {name:"Denver Outlaws", short:"Outlaws",          jersey:"#18191c", trim:"#f26a21", shorts:"#18191c", helmet:"#f26a21"},
  archers:  {name:"Utah Archers", short:"Archers",            jersey:"#e2602a", trim:"#f4f6f8", shorts:"#1a2740", helmet:"#1a2740"},
  redwoods: {name:"California Redwoods", short:"Redwoods",     jersey:"#1e5a3b", trim:"#d9b45b", shorts:"#1e5a3b", helmet:"#1e5a3b"},
  chaos:    {name:"Carolina Chaos", short:"Chaos",          jersey:"#e9ebee", trim:"#c01f2d", shorts:"#16171a", helmet:"#16171a"},
  whipsnakes:{name:"Maryland Whipsnakes", short:"Whipsnakes",    jersey:"#bf1e2c", trim:"#f3c333", shorts:"#17181b", helmet:"#17181b"},
  free:     {name:"Free agent",              jersey:"#7c8796", trim:"#f4f6f8", shorts:"#30363f", helmet:"#f1f3f5"},
  cmu:      {name:"Carnegie Mellon",         jersey:"#a6192e", trim:"#d6d8db", shorts:"#2a2c30", helmet:"#f1f3f5"},
};
// One entry per crosse-player: name, team, position, jersey number. Teams are as of the end of the 2026 PLL season.
// `color` is the racer's own colour on the map and name tag. Perks are game bonuses only, written so a kid can
// read them: `perk` is the nickname, `tip` says what it does.
const PLAYERS = [
  {name:"Connor Shellenberger",team:"atlas",     num:1,  pos:"Attack",  color:"#3aa0ff", perk:"Quick Stick", tip:"Reloads faster",               mod:{cool:0.85}},
  {name:"Xander Dickson",      team:"atlas",     num:10, pos:"Attack",  color:"#19d3c5", perk:"Late Apex",   tip:"Turns sharper",                mod:{handling:1.10}},
  {name:"Marcus Holman",       team:"cannons",   num:1,  pos:"Attack",  color:"#ff4d4d", perk:"Rifle Arm",   tip:"Throws fly faster",            mod:{throw:1.12}},
  {name:"Matt Campbell",       team:"cannons",   num:20, pos:"Midfield",color:"#8fd3ff", perk:"Motor",       tip:"Higher top speed",             mod:{speed:1.08}},
  {name:"Colin Kirst",         team:"cannons",   num:5,  pos:"Goalie",  color:"#3ddc6f", perk:"Vacuum",      tip:"Scoops balls from far away",   mod:{scoop:1.6}},
  {name:"Owen Grant",          team:"cannons",   num:81, pos:"Defense", color:"#c98a4b", perk:"Lumber",      tip:"Hits stun rivals longer",      mod:{bigHit:1.35}},
  {name:"CJ Kirst",            team:"waterdogs", num:15, pos:"Attack",  color:"#b56cff", perk:"Record Book", tip:"Throws faster and farther",    mod:{throw:1.07,range:1.08}},
  {name:"Michael Sowers",      team:"waterdogs", num:22, pos:"Attack",  color:"#e08cff", perk:"Ankle Breaker",tip:"Turns sharper, reloads faster",mod:{handling:1.06,cool:0.93}},
  {name:"Brennan O'Neill",     team:"outlaws",   num:42, pos:"Attack",  color:"#ff8a1f", perk:"Heavy Shot",  tip:"Hard throws that stun longer", mod:{throw:1.06,bigHit:1.18}},
  {name:"Brett Dobson",        team:"archers",   num:45, pos:"Goalie",  color:"#ffb24d", perk:"Big Saves",   tip:"Shakes off hits quicker",      mod:{stun:0.7}},
  {name:"Dylan Molloy",        team:"redwoods",  num:4,  pos:"Attack",  color:"#7ddc3d", perk:"Freight Train",tip:"Fast, and hits hard",         mod:{speed:1.05,bigHit:1.15}},
  {name:"Blaze Riorden",       team:"chaos",     num:0,  pos:"Goalie",  color:"#ff6fa8", perk:"Clear Artist",tip:"Throws fly farther",           mod:{range:1.15}},
  {name:"TJ Malone",           team:"whipsnakes",num:7,  pos:"Attack",  color:"#ffd23f", perk:"Dodger",      tip:"Fast, and turns sharp",        mod:{speed:1.04,handling:1.06}},
  {name:"Asher Nolting",       team:"free",      num:32, pos:"Attack",  color:"#dfe6ee", perk:"Power Feed",  tip:"Scoops from far, throws far",  mod:{scoop:1.3,range:1.08}},
  {name:"Tartan Walk-On",      team:"cmu",       num:67, pos:"",        color:"#ff9e9e", perk:"Iron Ribs",   tip:"Recovers and scoops quicker",  mod:{stun:0.85,scoop:1.25}},
];
for(const P of PLAYERS)P.kit=TEAMS[P.team];

/* ---------------- THE GARAGE ---------------- */
const RARITY = {
  common:   {label:"COMMON",    color:"#9fb0c4", stars:1},
  uncommon: {label:"UNCOMMON",  color:"#35d07f", stars:2},
  rare:     {label:"RARE",      color:"#2aa9ff", stars:3},
  epic:     {label:"EPIC",      color:"#b56cff", stars:4},
  legendary:{label:"LEGENDARY", color:"#ffc61a", stars:5},
};
const CARS = [
  {id:"bronco96",  name:"'96 Ford Bronco XLT",     rarity:"common",  body:"#b71c1c", roof:"#eceff1", speed:.62,handling:.55,tough:.70, spare:true,  cab:"closed", round:false, asset:"bronco96"},
  {id:"wranglerTJ",name:"Jeep Wrangler TJ",        rarity:"common",  body:"#2e7d32", roof:"#20262b", speed:.55,handling:.70,tough:.60, spare:true,  cab:"closed", round:true,  jeepGrille:true, asset:"wranglerTJ"},
  {id:"runner5g",  name:"Toyota 4Runner TRD Pro",  rarity:"common",  body:"#b0bec5", roof:"#aeb8bf", speed:.66,handling:.60,tough:.62, spare:false, cab:"closed", round:false, rack:true, asset:"runner5g"},
  {id:"disco2",    name:"Land Rover Discovery II", rarity:"common",  body:"#1565c0", roof:"#e8eef5", speed:.60,handling:.58,tough:.72, spare:false, cab:"closed", round:false, rack:true, asset:"disco2"},
  {id:"cherokeeXJ",name:"Jeep Cherokee XJ",        rarity:"uncommon",body:"#6d1b2d", roof:"#5a1626", speed:.72,handling:.68,tough:.68, spare:false, cab:"closed", round:false, asset:"cherokeeXJ"},
  {id:"bronco21",  name:"'21 Bronco Badlands",     rarity:"uncommon",body:"#7c8f7a", roof:"#22282e", speed:.76,handling:.66,tough:.70, spare:true,  cab:"closed", round:true, asset:"bronco21"},
  {id:"runner3g",  name:"'97 4Runner Limited",     rarity:"uncommon",body:"#33691e", roof:"#2c5a1a", speed:.70,handling:.74,tough:.66, spare:false, cab:"closed", round:false, rack:true, asset:"runner3g"},
  {id:"defender90",name:"Land Rover Defender 90",  rarity:"rare",    body:"#f9a825", roof:"#f2f4f5", speed:.74,handling:.72,tough:.86, spare:true,  cab:"closed", round:true,  rack:true, snorkel:true, asset:"defender90"},
  {id:"willys",    name:"Willys CJ-5",             rarity:"rare",    body:"#556b2f", roof:null,      speed:.68,handling:.88,tough:.62, spare:true,  cab:"open",   round:true,  jeepGrille:true, asset:"willys"},
  {id:"bronco66",  name:"'66 Bronco Half-Cab",     rarity:"epic",    body:"#81d4fa", roof:"#f4f6f7", speed:.86,handling:.82,tough:.75, spare:true,  cab:"half",   round:true, asset:"bronco66"},
  {id:"rangeclassic",name:"Range Rover Classic",   rarity:"epic",    body:"#1b4332", roof:"#25543f", speed:.90,handling:.76,tough:.85, spare:false, cab:"closed", round:false, rack:true, asset:"rangeclassic"},
  {id:"runner85",  name:"'85 4Runner SR5 Soft Top",rarity:"legendary",body:"#d2b48c",roof:null,      speed:.95,handling:.92,tough:.90, spare:true,  cab:"soft",   round:false,
    special:"Sunset Special — starts the match at Stick 3", onlyOne:true, asset:"runner85"},
];

/* ---------------- THE TRACK: "HOME CIRCUIT" (plan units) ---------------- */
const N_RACERS = 6;
const LAPS = 5;
const WORLD = {w:3200, h:2300};
const LOT = {x0:-260, y0:-180, x1:3460, y1:2480};      // the yard the circuit sits in (hedge around it)
const TRACK_W = 250, SHOULDER = 55, WALL_OFF = TRACK_W/2 + SHOULDER;   // road ±125, barriers at ±180
// centreline of the loop (closed Catmull-Rom spline). A lap runs garage -> bedroom -> backyard
// (around the pool) -> kitchen -> living-room S-bend -> hallway -> finish line.
const TRACK_CTRL = [[1000,1950],[1600,1930],[2100,1880],[2600,1750],[2900,1350],[2850,900],[2550,600],[2100,400],
                    [1650,470],[1380,700],[1180,980],[850,1120],[540,1260],[370,1520],[450,1820],[700,1950]];
// Zones: which stretch of the lap runs through which part of the house (control-point ranges).
const ZONES = [
  {name:"Garage",      from:0,  to:1,  room:true},
  {name:"Bedroom",     from:1,  to:2,  room:true},
  {name:"Backyard",    from:2,  to:7,  room:false},
  {name:"Kitchen",     from:7,  to:9,  room:true},
  {name:"Living Room", from:9,  to:12, room:true},
  {name:"Mudroom",     from:12, to:16, room:true},
];
const TRACK = {pts:[], N:0, len:0, ctrlS:[]};
(function buildTrackSamples(){
  const P=TRACK_CTRL, n=P.length, raw=[], cs=[];
  const cr=(p0,p1,p2,p3,t)=>{const t2=t*t,t3=t2*t;return [0,1].map(i=>0.5*((2*p1[i])+(-p0[i]+p2[i])*t+(2*p0[i]-5*p1[i]+4*p2[i]-p3[i])*t2+(-p0[i]+3*p1[i]-3*p2[i]+p3[i])*t3));};
  for(let k=0;k<n;k++){
    const p0=P[(k-1+n)%n],p1=P[k],p2=P[(k+1)%n],p3=P[(k+2)%n];
    cs.push(raw.length);
    for(let j=0;j<24;j++)raw.push(cr(p0,p1,p2,p3,j/24));
  }
  const L=[0]; for(let i=1;i<=raw.length;i++){const a=raw[i-1],b=raw[i%raw.length];L.push(L[i-1]+Math.hypot(b[0]-a[0],b[1]-a[1]));}
  const total=L[raw.length], N=600; let j=0;
  for(let i=0;i<N;i++){
    const d=total*i/N; while(L[j+1]<d)j++;
    const a=raw[j],b=raw[(j+1)%raw.length],t=(d-L[j])/(L[j+1]-L[j]);
    TRACK.pts.push({x:a[0]+(b[0]-a[0])*t,y:a[1]+(b[1]-a[1])*t,s:i/N});
  }
  for(let i=0;i<N;i++){
    const p=TRACK.pts[i],q=TRACK.pts[(i+1)%N],o=TRACK.pts[(i-1+N)%N];
    let dx=q.x-o.x,dy=q.y-o.y; const l=Math.hypot(dx,dy)||1; dx/=l;dy/=l;
    p.dx=dx;p.dy=dy;p.nx=-dy;p.ny=dx;          // nx,ny = right-hand side of the direction of travel
  }
  TRACK.len=total; TRACK.N=N; TRACK.ctrlS=cs.map(ci=>L[ci]/total);
})();
// per-sample curvature (signed turn per unit length, + = turning right) and zone lookup
(function annotateTrack(){
  const N=TRACK.N, P=TRACK.pts, span=6, arc=TRACK.len/N*span*2;
  for(let i=0;i<N;i++){
    const a=P[(i-span+N)%N], b=P[(i+span)%N];
    P[i].k=angDiff(Math.atan2(a.dy,a.dx),Math.atan2(b.dy,b.dx))/arc;
  }
  for(const z of ZONES){
    z.s0=TRACK.ctrlS[z.from]; z.s1=z.to>=TRACK_CTRL.length?1:TRACK.ctrlS[z.to];
    z.i0=Math.floor(z.s0*N)%N; z.i1=z.to>=TRACK_CTRL.length?N:Math.floor(z.s1*N)%N;
  }
  for(let i=0;i<N;i++){ const s=i/N; P[i].zone=ZONES.findIndex(z=>s>=z.s0&&s<z.s1); if(P[i].zone<0)P[i].zone=ZONES.length-1; }
})();
function zoneAt(s){ return ZONES[trackPt(s).zone]; }
// a point at fraction t (0..1) through a zone, `lat` units right of the centreline
function zonePoint(z,t,lat){ return trackAt(z.s0+(z.s1-z.s0)*t,lat); }
function trackPt(s){ const N=TRACK.N; return TRACK.pts[Math.floor((((s%1)+1)%1)*N)%N]; }
function trackAt(s,lat){ const p=trackPt(s); return {x:p.x+p.nx*lat,y:p.y+p.ny*lat,a:Math.atan2(p.dy,p.dx)}; }
// nearest centreline sample to (x,y); searches near `hint` when given, everywhere otherwise
function trackNearest(x,y,hint){
  const N=TRACK.N,pts=TRACK.pts; let best=0,bd=1e18;
  const scan=(i0,i1)=>{for(let k=i0;k<=i1;k++){const i=((k%N)+N)%N,p=pts[i],d=(p.x-x)*(p.x-x)+(p.y-y)*(p.y-y);if(d<bd){bd=d;best=i;}}};
  if(hint===undefined||hint<0)scan(0,N-1); else {scan(hint-40,hint+40); if(bd>300*300)scan(0,N-1);}
  return best;
}
function trackLat(x,y,i){ const p=TRACK.pts[i]; return (x-p.x)*p.nx+(y-p.y)*p.ny; }   // signed: right of travel = +
// keep a circle of radius r inside the track walls; returns the wall normal it hit (or null)
function trackContain(o,r,bounce){
  o.ti=trackNearest(o.x,o.y,o.ti);
  const tp=TRACK.pts[o.ti], lat=trackLat(o.x,o.y,o.ti), lim=WALL_OFF-r+2;
  if(Math.abs(lat)<=lim)return null;
  const sg=Math.sign(lat), over=Math.abs(lat)-lim, nx=tp.nx*sg, ny=tp.ny*sg;
  o.x-=nx*over; o.y-=ny*over;
  const vn=o.vx*nx+o.vy*ny;
  if(vn>0){o.vx-=vn*nx*bounce;o.vy-=vn*ny*bounce;}
  return {nx,ny,vn};
}
// true when a disc of radius r at (x,y) sits clear of every stretch of track (for placing scenery)
function clearOfTrack(x,y,r){
  const i=trackNearest(x,y), p=TRACK.pts[i];
  return Math.hypot(x-p.x,y-p.y) > WALL_OFF+16+r;
}

/* ---------------- TRACK FURNITURE ---------------- */
// boost pads
const PADS = [{s:0.12,lat:0},{s:0.30,lat:0},{s:0.64,lat:-30},{s:0.775,lat:0}].map(p=>{const t=trackAt(p.s,p.lat);return {x:t.x,y:t.y,ang:t.a,r:62,s:p.s};});
// jump ramps: drive up the wedge and fly. len along the track, w across it, h tall at the lip.
const RAMPS = [{s:0.185,lat:0},{s:0.475,lat:0}].map(r=>{const t=trackAt(r.s,r.lat);return {x:t.x,y:t.y,ang:t.a,len:100,w:130,h:28,s:r.s};});
// power-ups: five of them, held one at a time, picked up from the water bottles on the turf
const POWERUPS={
  star:  {name:"FULL PADS",       tip:"Nobody can hit you. Bump rivals to spin them out!", dur:8,  color:"#ffd23f"},
  rocket:{name:"FAST BREAK",      tip:"Zoom! Way faster for a few seconds.",               dur:5,  color:"#ff6a3c"},
  grip:  {name:"FRESH CLEATS",    tip:"Turn on a dime and never slow down off the turf.",  dur:10, color:"#35b8ff"},
  swing: {name:"STICK CHECK",     tip:"Park, hop out and check every rig near you.",       dur:0,  color:"#3ddc6f"},
  storm: {name:"BUCKET OF BALLS", tip:"Six balls at once!",                                dur:0,  color:"#b56cff"},
};
const POWERUP_IDS=Object.keys(POWERUPS);
// water bottles sit in rows of three across the turf
const ITEM_ROWS=[0.065,0.25,0.555,0.835];
const ITEM_SPOTS=[]; for(const s of ITEM_ROWS)for(const lat of [-72,0,72]){const t=trackAt(s,lat);ITEM_SPOTS.push({x:t.x,y:t.y,mesh:null,t:0});}
// loose ground balls sit at these spots and respawn
const GB_SPOTS = [0.095,0.15,0.215,0.34,0.40,0.51,0.615,0.70,0.80,0.89,0.94].map((s,i)=>{const t=trackAt(s,[-60,10,60][i%3]);return [t.x,t.y];});
// starting grid: three rows of two, staggered, just behind the line. Index 0 is the human (back row).
const SPAWNS = [0.955,0.962,0.969,0.976,0.983,0.990].map((s,i)=>trackAt(s,i%2?48:-48));
const ORD = ["","1st","2nd","3rd","4th","5th","6th","7th","8th"];
