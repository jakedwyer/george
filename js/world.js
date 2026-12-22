'use strict';
/* ================================================================
   LAXFOO RACING — the house, the yard and the track
   A real-size house (Cycles-baked light, scanned floors and
   furniture) with a turf practice lane taped through it. The rigs
   are 1:10 scale, so every doorway is a tunnel and the sofa is a hill.
   ================================================================ */
const ANIM=[];                                  // per-frame animators: fn(t,dt)
const S_REAL=HINFO.sReal||113, CEIL=HINFO.ceil||305;   // units per real metre for the house and all real-size gear
const world=new THREE.Group(); world.name="world"; scene.add(world);
const GOALS=[];                                 // {x,y,fx,fy,w,h,r,s,mesh}: the three nets you can shoot on
const PROP_SRC=window.LAXFOO_PROPS||{}, MODEL_SRC=window.LAXFOO_MODELS||{};
const PROP={}, MODEL={};                        // loaded scenes: scanned furniture, and our own vehicles / lacrosse gear

/* ---------------- LOADING ---------------- */
// phones get half-size colour maps and no detail maps: same look at arm's length, a fifth of the memory
function slimTexture(t,max){
  const im=t&&t.image; if(!im||!im.width||Math.max(im.width,im.height)<=max)return t;
  const k=max/Math.max(im.width,im.height), c=document.createElement("canvas"); c.width=Math.max(1,Math.round(im.width*k)); c.height=Math.max(1,Math.round(im.height*k));
  c.getContext("2d").drawImage(im,0,0,c.width,c.height); t.image=c; t.needsUpdate=true; return t;
}
// before the roughness/metalness texture is dropped, keep its average; without it "metalness 1" turns wood and cloth into black metal
const _fold=(()=>{ const c=document.createElement("canvas"); c.width=c.height=8; return c.getContext("2d",{willReadFrequently:true}); })();
function foldRoughMetal(m){
  const t=m.metalnessMap||m.roughnessMap; if(!t||!t.image)return;
  try{
    _fold.clearRect(0,0,8,8); _fold.drawImage(t.image,0,0,8,8); const d=_fold.getImageData(0,0,8,8).data; let g=0,b=0; for(let i=0;i<256;i+=4){ g+=d[i+1]; b+=d[i+2]; }
    if(m.roughnessMap)m.roughness*=g/64/255; if(m.metalnessMap)m.metalness*=b/64/255;
  }catch(e){ m.metalness=0; }
}
function prepModel(root,{slim=LOWFX}={}){
  root.traverse(o=>{
    if(!o.isMesh)return;
    o.castShadow=true; o.receiveShadow=true;
    const ms=Array.isArray(o.material)?o.material:[o.material];
    for(const m of ms){
      if(m.map)m.map.anisotropy=ANISO;
      if(m.transmission>0){ m.transmission=0; m.transparent=true; m.opacity=Math.min(m.opacity,0.35); m.depthWrite=false; }      // glass without a second scene pass
      if(slim){
        foldRoughMetal(m);
        for(const k of ["normalMap","roughnessMap","metalnessMap","aoMap"])if(m[k]){ m[k].dispose(); m[k]=null; }
        if(m.map)slimTexture(m.map,FAST?256:512);
        m.needsUpdate=true;
      }
    }
  });
  return root;
}
for(const [id,uri] of Object.entries(PROP_SRC))assetTask("prop "+id,loadGLB(uri).then(g=>{ PROP[id]=prepModel(g); }));
for(const [id,uri] of Object.entries(MODEL_SRC))assetTask("model "+id,loadGLB(uri).then(g=>{ MODEL[id]=prepModel(g,{slim:false}); }));
let houseRoot=null;
if(HOUSE.glb)assetTask("house",loadGLB(HOUSE.glb).then(g=>{ houseRoot=g; }));

/* ---------------- HELPERS ---------------- */
// second UV set for anything lying on the ground: look straight down into the floor lightmap
function planarUV1(geo){
  const p=geo.attributes.position, a=HINFO.lmA, uv=new Float32Array(p.count*2);
  for(let i=0;i<p.count;i++){ uv[i*2]=(p.getX(i)-a.x0)/a.w; uv[i*2+1]=(p.getZ(i)-a.y0)/a.h; }
  geo.setAttribute("uv1",new THREE.BufferAttribute(uv,2)); return geo;
}
// bake a mesh's transform into its geometry (so planarUV1 sees world positions)
function worldGeo(geo,x,y,z,ry=0){ const g=geo.clone(); if(ry)g.rotateY(ry); g.translate(x,y,z); return g; }
function mergeGeos(list){
  let n=0, ni=0; for(const g of list){ n+=g.attributes.position.count; ni+=g.index?g.index.count:g.attributes.position.count; }
  const pos=new Float32Array(n*3), nor=new Float32Array(n*3), uv=new Float32Array(n*2), idx=new Uint32Array(ni); let o=0, oi=0;
  for(const g of list){
    const c=g.attributes.position.count; pos.set(g.attributes.position.array,o*3);
    if(g.attributes.normal)nor.set(g.attributes.normal.array,o*3); if(g.attributes.uv)uv.set(g.attributes.uv.array,o*2);
    if(g.index){ for(let i=0;i<g.index.count;i++)idx[oi++]=g.index.array[i]+o; } else { for(let i=0;i<c;i++)idx[oi++]=o+i; }
    o+=c;
  }
  const m=new THREE.BufferGeometry(); m.setAttribute("position",new THREE.BufferAttribute(pos,3)); m.setAttribute("normal",new THREE.BufferAttribute(nor,3));
  m.setAttribute("uv",new THREE.BufferAttribute(uv,2)); m.setIndex(new THREE.BufferAttribute(idx,1)); return m;
}
// a strip of ground that follows the centreline between two lateral offsets. uv = (across, along) in `tile` units.
function ribbonGeo(lat0,lat1,y,{tile=100,from=0,to=TRACK.N,bands=0}={}){
  const P=TRACK.pts, N=TRACK.N, segLen=TRACK.len/N, pos=[], uv=[], col=[], idx=[];
  for(let i=from;i<to;i++){
    const a=P[i%N], b=P[(i+1)%N], k=pos.length/3, d0=i*segLen/tile, d1=(i+1)*segLen/tile;
    pos.push(a.x+a.nx*lat0,y,a.y+a.ny*lat0, a.x+a.nx*lat1,y,a.y+a.ny*lat1, b.x+b.nx*lat0,y,b.y+b.ny*lat0, b.x+b.nx*lat1,y,b.y+b.ny*lat1);
    uv.push(lat0/tile,d0, lat1/tile,d0, lat0/tile,d1, lat1/tile,d1);
    if(bands){ const c=Math.floor(i/bands)%2?0.86:1; for(let j=0;j<4;j++)col.push(c,c,c); }
    idx.push(k,k+2,k+1, k+1,k+2,k+3);
  }
  const g=new THREE.BufferGeometry(); g.setAttribute("position",new THREE.Float32BufferAttribute(pos,3)); g.setAttribute("uv",new THREE.Float32BufferAttribute(uv,2));
  if(bands)g.setAttribute("color",new THREE.Float32BufferAttribute(col,3));
  g.setIndex(idx); g.computeVertexNormals();
  if(g.attributes.normal.getY(0)<0){ const ix=g.index.array; for(let i=0;i<ix.length;i+=3){ const t=ix[i+1]; ix[i+1]=ix[i+2]; ix[i+2]=t; } g.computeVertexNormals(); }
  return planarUV1(g);
}
// a flat quad on the ground centred at (x,z), `len` along heading `ang`, `w` across it
function groundQuad(x,z,ang,len,w,y){
  const c=Math.cos(ang), s=Math.sin(ang), hx=c*len/2, hz=s*len/2, wx=-s*w/2, wz=c*w/2;
  const g=new THREE.BufferGeometry();
  g.setAttribute("position",new THREE.Float32BufferAttribute([x-hx-wx,y,z-hz-wz, x+hx-wx,y,z+hz-wz, x-hx+wx,y,z-hz+wz, x+hx+wx,y,z+hz+wz],3));
  g.setAttribute("uv",new THREE.Float32BufferAttribute([0,0, 1,0, 0,1, 1,1],2)); g.setIndex([0,2,1, 1,2,3]); g.computeVertexNormals();
  if(g.attributes.normal.getY(0)<0){ g.setIndex([0,1,2, 1,3,2]); g.computeVertexNormals(); }
  return planarUV1(g);
}
// paint on the ground: sits a hair above whatever it is painted on and never z-fights with it
function decalMat(m,level=1){ m.polygonOffset=true; m.polygonOffsetFactor=-2*level; m.polygonOffsetUnits=-2*level; return m; }
function ground(geo,mat,order=0){ const m=new THREE.Mesh(geo,mat); m.receiveShadow=true; m.renderOrder=order; world.add(m); return m; }
const paintWhite=()=>decalMat(baked(new THREE.MeshStandardMaterial({color:0xe9e9e4,roughness:0.82}),"A"),2);

// the lawn seen from above: mown stripes, lighter and darker patches. 128 = no change (the shader doubles it).
function lawnMacro(){
  const a=HINFO.lmA, W=1024, H=Math.round(W*a.h/a.w);
  const t=canvasTex(W,H,(c)=>{
    c.fillStyle="rgb(128,128,128)"; c.fillRect(0,0,W,H);
    const sw=150/a.w*W;                                     // mower stripes, on the diagonal
    c.save(); c.translate(W/2,H/2); c.rotate(0.5); c.fillStyle="rgba(255,255,236,0.10)";
    for(let x=-W*1.5;x<W*1.5;x+=sw*2)c.fillRect(x,-H*1.5,sw,H*3);
    c.restore();
    let seed=7; const rnd=()=>{ seed=(seed*16807)%2147483647; return seed/2147483647; };
    for(let i=0;i<260;i++){
      const x=rnd()*W, y=rnd()*H, r=12+rnd()*60, g=c.createRadialGradient(x,y,0,x,y,r), dark=rnd()<0.55;
      g.addColorStop(0,dark?"rgba(70,80,40,0.16)":"rgba(255,246,170,0.14)"); g.addColorStop(1,dark?"rgba(70,80,40,0)":"rgba(255,246,170,0)");
      c.fillStyle=g; c.fillRect(x-r,y-r,r*2,r*2);
    }
  },{srgb:false});
  t.flipY=false; t.channel=1; t.wrapS=t.wrapT=THREE.ClampToEdgeWrapping; t.needsUpdate=true; return t;
}

/* ---------------- THE HOUSE SHELL ---------------- */
const ROOM_L={};          // mean baked light level per room (and "yard")
function measureRooms(){
  for(const r of ROOM_LIST){ let s=0,n=0; for(let i=0;i<60;i++){ s+=probeLight(lerp(r.x0+30,r.x1-30,Math.random()),lerp(r.y0+30,r.y1-30,Math.random())); n++; } ROOM_L[r.name]=s/n; }
  ROOM_L.yard=ENV.avgOut;
}
function buildHouse(){
  if(!houseRoot)return;
  const roomEnv=(m,room,k=1)=>envFor(m,true,ROOM_L[room]||0.2,k), meanIn=(ROOM_L.garage+ROOM_L.living+ROOM_L.kitchen+ROOM_L.hall+ROOM_L.bedroom)/5||0.2;
  const inEnv=(m,k=1)=>envFor(m,true,meanIn,k);
  const MATS={
    lawn:        ()=>surf("lawn",{lm:"A",rough:1,ns:0.9,env:0.6,rep:2.6,macro:lawnMacro()}),
    floorWood:   ()=>inEnv(surf("wood",{lm:"A",rough:0.9,ns:0.6}),1.0),
    floorParquet:()=>inEnv(surf("parquet",{lm:"A",rough:0.9,ns:0.6}),1.0),
    floorTile:   ()=>inEnv(surf("tile",{lm:"A",rough:0.85,ns:0.7}),1.0),
    floorConcrete:()=>inEnv(surf("concrete",{lm:"A",rough:1,ns:0.8}),0.7),
    floorCarpet: ()=>inEnv(surf("carpet",{lm:"A",rough:1,ns:1}),0.3),
    patio:       ()=>surf("patio",{lm:"A",rough:1,ns:0.8,env:0.6}),
    wallPaint:   ()=>inEnv(surf("plaster",{lm:"B",rough:0.92,ns:0.5,vcol:true}),0.4),
    brick:       ()=>surf("brick",{lm:"B",rough:1,ns:1,env:0.5}),
    trim:        ()=>inEnv(baked(new THREE.MeshStandardMaterial({color:0xefeee8,roughness:0.42}),"B"),0.7),
    ceiling:     ()=>inEnv(surf("plaster",{lm:"C",rough:0.95,ns:0.3,color:0xf3f2ee}),0.3),
    frame:       ()=>sunOutside(inEnv(new THREE.MeshStandardMaterial({color:0xe9e8e3,roughness:0.4}),1.6),0),
    roof:        ()=>new THREE.MeshStandardMaterial({color:0x2c2d31,roughness:0.92}),
    fascia:      ()=>new THREE.MeshStandardMaterial({color:0xe6e5df,roughness:0.6}),
    coping:      ()=>surf("patio",{color:0xd8d4c8,rough:1,ns:0.6}),
    poolTile:    ()=>surf("tile",{color:0x8fd0e6,rough:0.5,ns:0.5}),
    glass:       ()=>new THREE.MeshStandardMaterial({color:0xbfd4dc,roughness:0.04,metalness:0,transparent:true,opacity:0.14,depthWrite:false,envMapIntensity:1.2,side:THREE.DoubleSide}),
    cabinet:     ()=>sunOutside(roomEnv(surf("cabinet",{color:0xb9c7b6,rough:0.75,ns:0.5}),"kitchen",1.25),0),
    kick:        ()=>sunOutside(new THREE.MeshStandardMaterial({color:0x0b0b0c,roughness:0.7,envMapIntensity:0.05}),0),
    counterTop:  ()=>sunOutside(roomEnv(surf("marble",{rough:0.5,ns:0.3}),"kitchen",1.25),0),
    fridge:      ()=>sunOutside(roomEnv(new THREE.MeshStandardMaterial({color:0xc4c7cb,roughness:0.34,metalness:1}),"kitchen",1.6),0),
    fridgeTrim:  ()=>sunOutside(roomEnv(new THREE.MeshStandardMaterial({color:0x2a2b2e,roughness:0.35,metalness:1}),"kitchen",1.6),0),
  };
  const meshes=[]; houseRoot.traverse(o=>{ if(o.isMesh)meshes.push(o); });
  for(const o of meshes){
    const name=(o.material&&o.material.name)||o.name, base=name.replace(/[._]\d+$/,"");
    o.castShadow=false; o.receiveShadow=false;
    if(base.startsWith("lamp_")){
      const L=HINFO.lamps[base.slice(5)], r=L?L.rad:[18,17,15];
      o.material=new THREE.MeshBasicMaterial({color:new THREE.Color(r[0]*0.55,r[1]*0.55,r[2]*0.55)});       // the fixture itself: bright enough to bloom
      continue;
    }
    const make=MATS[base]; if(!make){ console.warn("house: no material for",name); continue; }
    o.material=make(); o.material.name=base;
    if(o.geometry.attributes.color&&base!=="wallPaint")o.geometry.deleteAttribute("color");
    if(/^(floor|lawn|patio|poolTile|coping|counterTop)/.test(base))o.receiveShadow=true;
    if(/^(wallPaint|brick|roof|fascia|cabinet|fridge|counterTop)$/.test(base)){ o.castShadow=true; o.material.shadowSide=THREE.DoubleSide; }
    if(base==="glass")o.renderOrder=6;
  }
  world.add(houseRoot);
}

/* ---------------- THE YARD ---------------- */
function rippleNormals(){
  // tileable water ripples as a normal map: a few sine sets, differentiated analytically
  const n=128, c=document.createElement("canvas"); c.width=c.height=n; const g=c.getContext("2d"), im=g.createImageData(n,n), W=[[1,2,0.9],[3,-1,0.6],[-2,3,0.5],[4,1,0.3],[-1,-4,0.3]];
  for(let y=0;y<n;y++)for(let x=0;x<n;x++){
    let dx=0,dy=0; for(const [a,b,k] of W){ const ph=(a*x+b*y)/n*TAU, cs=Math.cos(ph)*k; dx+=cs*a; dy+=cs*b; }
    const i=(y*n+x)*4, l=Math.hypot(dx*0.16,dy*0.16,1); im.data[i]=(dx*0.16/l*0.5+0.5)*255; im.data[i+1]=(dy*0.16/l*0.5+0.5)*255; im.data[i+2]=(1/l*0.5+0.5)*255; im.data[i+3]=255;
  }
  g.putImageData(im,0,0); const t=new THREE.CanvasTexture(c); t.wrapS=t.wrapT=THREE.RepeatWrapping; t.repeat.set(3,2.3); return t;
}
function buildYard(){
  // the fence around the lot: cedar boards with posts and a cap rail (it also hides where the lawn ends)
  const H=1.83*S_REAL, fence=surf("planks",{rough:0.82,ns:1.6}), cap=new THREE.MeshStandardMaterial({color:0x8a6b4c,roughness:0.8});
  fence.color.setRGB(1.25,1.18,1.08); fence.envMapIntensity=1.5; cap.envMapIntensity=1.5;
  const geos=[], caps=[];
  const side=(x0,z0,x1,z1)=>{
    const len=Math.hypot(x1-x0,z1-z0), ang=Math.atan2(z1-z0,x1-x0), g=new THREE.BoxGeometry(len,H,5);
    const uv=g.attributes.uv; for(let i=0;i<uv.count;i++){ uv.setXY(i,uv.getY(i)*H/250,uv.getX(i)*len/250); }        // boards run up and down
    g.rotateY(-ang); g.translate((x0+x1)/2,H/2,(z0+z1)/2); geos.push(g);
    const c=new THREE.BoxGeometry(len+10,4,10); c.rotateY(-ang); c.translate((x0+x1)/2,H+2,(z0+z1)/2); caps.push(c);
    for(let d=0;d<=len+1;d+=len/Math.max(1,Math.round(len/270))){ const p=new THREE.BoxGeometry(10,H+6,10); p.translate(x0+(x1-x0)*d/len,(H+6)/2,z0+(z1-z0)*d/len); caps.push(p); }
  };
  const x0=LOT.x0+4,x1=LOT.x1-4,z0=LOT.y0+4,z1=LOT.y1-4;
  side(x0,z0,x1,z0); side(x1,z0,x1,z1); side(x1,z1,x0,z1); side(x0,z1,x0,z0);
  const f=new THREE.Mesh(mergeGeos(geos),fence); f.castShadow=true; f.receiveShadow=true; world.add(f);
  const c=new THREE.Mesh(mergeGeos(caps),cap); c.castShadow=true; world.add(c);
  // pool water
  const pr=HINFO.pool||[2130,930,2460,1180], wn=rippleNormals();
  const water=new THREE.Mesh(new THREE.PlaneGeometry(pr[2]-pr[0],pr[3]-pr[1]),new THREE.MeshPhysicalMaterial({color:0x2a93b4,roughness:0.05,metalness:0,transparent:true,opacity:0.82,normalMap:wn,normalScale:new THREE.Vector2(0.35,0.35),envMapIntensity:1.3}));
  water.rotation.x=-Math.PI/2; water.position.set((pr[0]+pr[2])/2,-7,(pr[1]+pr[3])/2); water.receiveShadow=true; world.add(water);
  ANIM.push(t=>{ wn.offset.set(t*0.021,t*0.013); });
}

/* ---------------- THE TRACK ---------------- */
function buildTrack(){
  const half=TRACK_W/2;
  // turf: a roll of practice turf laid through the house and across the lawn, mown-stripe banding along it
  const turf=decalMat(surf("turf",{lm:"A",rough:0.86,ns:1.1,vcol:true,env:0.45,color:0xffffff}),1);
  ground(ribbonGeo(-half,half,0.7,{tile:74,bands:12}),turf,1);
  // rubber edging under the sidelines so the roll has a visible edge on wood and tile
  const edge=decalMat(baked(new THREE.MeshStandardMaterial({color:0x121412,roughness:0.9}),"A"),1);
  ground(ribbonGeo(-half-5,-half,0.75),edge,1); ground(ribbonGeo(half,half+5,0.75),edge,1);
  // painted lines: sidelines, plus short hash marks every few yards for a sense of speed
  const white=paintWhite(), lines=[ribbonGeo(-half+5,-half+13,0.95),ribbonGeo(half-13,half-5,0.95)];
  const N=TRACK.N;
  for(let i=0;i<N;i+=12){ const p=TRACK.pts[i], a=Math.atan2(p.dy,p.dx); for(const sgn of [-1,1])lines.push(groundQuad(p.x+p.nx*sgn*(half-24),p.y+p.ny*sgn*(half-24),a,5,22,0.95)); }
  // start / finish: the midfield line with a face-off X, and wing lines either side
  { const p=TRACK.pts[0], a=Math.atan2(p.dy,p.dx);
    lines.push(groundQuad(p.x,p.y,a,14,TRACK_W-10,0.95));
    for(const r of [Math.PI/4,-Math.PI/4])lines.push(groundQuad(p.x+p.dx*46,p.y+p.dy*46,a+r,44,7,0.96));
    for(const sgn of [-1,1])lines.push(groundQuad(p.x+p.nx*sgn*70,p.y+p.ny*sgn*70,a,120,6,0.95)); }
  ground(mergeWithUV1(lines),white,2);
  // goal-pipe rails: orange steel tube either side, on little feet
  const rail=baked(new THREE.MeshStandardMaterial({color:0xe2530b,roughness:0.36,metalness:0.05,envMapIntensity:0.7}),"A");
  for(const sgn of [-1,1]){ const m=new THREE.Mesh(tubeGeo(sgn*WALL_OFF,9,3.6),rail); m.castShadow=true; m.receiveShadow=true; world.add(m); }
  const feet=[]; for(let i=0;i<N;i+=10){ const p=TRACK.pts[i]; for(const sgn of [-1,1]){ const g=new THREE.CylinderGeometry(2.4,2.4,9,8); g.translate(p.x+p.nx*sgn*WALL_OFF,4.5,p.y+p.ny*sgn*WALL_OFF); feet.push(g);
      const b=new THREE.CylinderGeometry(6.5,7.5,1.6,10); b.translate(p.x+p.nx*sgn*WALL_OFF,0.8,p.y+p.ny*sgn*WALL_OFF); feet.push(b); } }
  const fm=new THREE.Mesh(planarUV1(mergeGeos(feet)),rail); fm.castShadow=true; world.add(fm);
  // boost pads: fast-break arrows painted on the turf
  const chev=canvasTex(256,256,(c,w,h)=>{ c.clearRect(0,0,w,h); c.lineJoin="miter"; c.lineCap="butt";
    for(let i=0;i<3;i++){ const x=30+i*74; c.beginPath(); c.moveTo(x,34); c.lineTo(x+70,128); c.lineTo(x,222); c.lineWidth=30; c.strokeStyle=i===2?"#d9a520":"#c8540f"; c.stroke(); } });
  const padMats=[];
  for(const p of PADS){
    const m=decalMat(baked(new THREE.MeshStandardMaterial({map:chev,transparent:true,roughness:0.7,emissive:0xff8a1f,emissiveMap:chev,emissiveIntensity:0.1,alphaTest:0.02}),"A"),3);
    padMats.push(m); ground(groundQuad(p.x,p.y,p.ang,150,170,1.0),m,3);
  }
  ANIM.push(t=>{ const k=0.10+0.09*Math.sin(t*6); for(const m of padMats)m.emissiveIntensity=k; });
  // jump ramps: plywood kickers on a 2x4 frame
  const ply=surf("planks",{rough:1,ns:0.6,color:0xd9bb8c}), dark=new THREE.MeshStandardMaterial({color:0x5b4631,roughness:0.9});
  for(const r of RAMPS){
    const g=new THREE.BufferGeometry(), L=r.len/2, W=r.w/2, h=r.h;
    // wedge: low edge at -L, lip at +L
    g.setAttribute("position",new THREE.Float32BufferAttribute([-L,0.6,-W, L,h,-W, -L,0.6,W, L,h,W,   L,h,-W, L,0,-W, L,h,W, L,0,W,   -L,0.6,-W, L,0,-W, L,h,-W,   -L,0.6,W, L,h,W, L,0,W],3));
    g.setAttribute("uv",new THREE.Float32BufferAttribute([0,0, 1,0, 0,1.3, 1,1.3,  0,0, 0,0.3, 1.3,0, 1.3,0.3,  0,0, 1,0, 1,0.3,  0,0, 1,0.3, 1,0],2));
    g.setIndex([0,2,1, 1,2,3,  4,6,5, 5,6,7,  8,10,9,  11,13,12]); g.computeVertexNormals();
    const ramp=new THREE.Group(); ramp.position.set(r.x,0,r.y); ramp.rotation.y=-r.ang; world.add(ramp);
    const m=new THREE.Mesh(g,ply); m.castShadow=true; m.receiveShadow=true; ramp.add(m);
    ramp.add(box(3,3,r.w+4,dark,L,h+0.5,0));
    // a painted take-off stripe just before the lip
    const sg=new THREE.BufferGeometry(), sy=x=>0.6+(h-0.6)*(x+L)/(2*L)+0.35;
    sg.setAttribute("position",new THREE.Float32BufferAttribute([L-22,sy(L-22),-W+6, L-8,sy(L-8),-W+6, L-22,sy(L-22),W-6, L-8,sy(L-8),W-6],3));
    sg.setIndex([0,2,1, 1,2,3]); sg.computeVertexNormals();
    const st=new THREE.Mesh(sg,decalMat(new THREE.MeshStandardMaterial({color:0xff7a1a,roughness:0.7}),2)); st.receiveShadow=true; ramp.add(st);
  }
}
// merge ground pieces that already carry uv1
function mergeWithUV1(list){ const g=mergeGeos(list); return planarUV1(g); }
// a tube that follows the centreline at a lateral offset
function tubeGeo(lat,y,r,sides=7,step=2){
  const P=TRACK.pts, N=TRACK.N, rings=N/step, pos=[], nor=[], uv=[], idx=[];
  for(let k=0;k<=rings;k++){
    const p=P[(k*step)%N];
    for(let j=0;j<sides;j++){
      const a=j/sides*TAU, cx=Math.cos(a), cy=Math.sin(a);
      pos.push(p.x+p.nx*(lat+cx*r),y+cy*r,p.y+p.ny*(lat+cx*r)); nor.push(p.nx*cx,cy,p.ny*cx); uv.push(j/sides,k);
    }
  }
  for(let k=0;k<rings;k++)for(let j=0;j<sides;j++){ const a=k*sides+j, b=k*sides+(j+1)%sides, c=a+sides, d=b+sides; idx.push(a,c,b, b,c,d); }
  const g=new THREE.BufferGeometry(); g.setAttribute("position",new THREE.Float32BufferAttribute(pos,3)); g.setAttribute("normal",new THREE.Float32BufferAttribute(nor,3));
  g.setAttribute("uv",new THREE.Float32BufferAttribute(uv,2)); g.setIndex(idx);
  // make sure the faces look outward whichever way the loop winds
  { const ix=idx, A=new THREE.Vector3().fromArray(pos,ix[0]*3), B=new THREE.Vector3().fromArray(pos,ix[1]*3), C=new THREE.Vector3().fromArray(pos,ix[2]*3);
    const fn=B.sub(A).cross(C.sub(A)), n0=new THREE.Vector3().fromArray(nor,ix[0]*3);
    if(fn.dot(n0)<0){ const arr=g.index.array; for(let i=0;i<arr.length;i+=3){ const t=arr[i+1]; arr[i+1]=arr[i+2]; arr[i+2]=t; } } }
  return planarUV1(g);
}

/* ---------------- FURNITURE AND GEAR ---------------- */
const _box=new THREE.Box3(), _size=new THREE.Vector3();
function cloneWithMats(src){ const g=src.clone(true); g.traverse(o=>{ if(o.isMesh)o.material=Array.isArray(o.material)?o.material.map(m=>m.clone()):o.material.clone(); }); return g; }
/* netting: goal nets, the rebounder and stick pockets are solid sheets in the models; a tiling alpha map cuts them into mesh.
   n = diamonds per texture-coordinate unit. Blended rather than alpha-tested, so a far net fades to a haze instead of vanishing. */
const MESH_TEX={};
function meshTex(n,thick=0.1){
  const key=n+"|"+thick;
  if(!MESH_TEX[key]){
    const t=canvasTex(128,128,(c,w,h)=>{
      c.fillStyle="#000"; c.fillRect(0,0,w,h); c.strokeStyle="#fff"; c.lineWidth=w*thick; c.lineCap="square"; c.beginPath();
      for(let i=-1;i<=1;i++){ c.moveTo(i*w,0); c.lineTo((i+1)*w,h); c.moveTo((i+1)*w,0); c.lineTo(i*w,h); }
      c.stroke();
    },{srgb:false});
    t.wrapS=t.wrapT=THREE.RepeatWrapping; t.repeat.set(n,n); t.needsUpdate=true; MESH_TEX[key]=t;
  }
  return MESH_TEX[key];
}
function meshMat(m,n,cut=true,thick){
  m.side=THREE.DoubleSide; m.shadowSide=THREE.DoubleSide; m.roughness=0.92; m.metalness=0;
  if(cut){ m.alphaMap=meshTex(n,thick); m.transparent=true; m.depthWrite=false; m.alphaTest=0; m.needsUpdate=true; }
  return m;
}
const eachMat=(root,fn)=>root.traverse(o=>{ if(o.isMesh){ if(Array.isArray(o.material))o.material.forEach(m=>fn(m,o)); else fn(o.material,o); } });
// light a placed object like the spot it stands on
function lightLike(root,x,z,rad,k=1){
  const pr=probeAround(x,z,rad), indoor=!!roomAt(x,z), sunQ=Math.round(pr.sun*2)/2;
  eachMat(root,m=>{ envFor(m,indoor,pr.L,k); sunOutside(m,sunQ); });
  return pr;
}
const TEAM_COLORS=[[0xc8102e,0xffffff],[0x0d2a6b,0xf2c230],[0x101214,0xe2530b],[0xf4f4f2,0x14306b],[0x1f6a3a,0xffffff]];
function placeProp(p,i){
  const lax=p.m.startsWith("lax:"), id=lax?p.m.slice(4):p.m, src=lax?MODEL[id]:PROP[id];
  if(!src)return null;
  const g=new THREE.Group(), tilt=new THREE.Group(), inner=cloneWithMats(src), sc=S_REAL*(p.s||1);
  inner.scale.setScalar(sc); tilt.add(inner); g.add(tilt);
  g.position.set(p.x,p.z||0,p.y); g.rotation.y=p.r||0;
  _box.setFromObject(inner); _box.getSize(_size);
  const foot=Math.max(_size.x,_size.z)/2, tall=_size.y;
  if(p.lean){            // stood against the wall behind it: top tips back, foot slides out
    tilt.rotation.x=-p.lean; const out=tall*Math.sin(p.lean)+2;
    g.position.x+=Math.sin(p.r||0)*out; g.position.z+=Math.cos(p.r||0)*out;
    if(id==="stick")inner.rotation.y=-Math.PI/2;                // pocket faces the room
  } else if(p.flat&&id==="stick"){ tilt.rotation.z=Math.PI/2; g.position.y+=2.2; }
  lightLike(g,p.x,p.y,foot+34,lax?1.15:1);
  if(lax){
    // team colours on the loose gear so it is not all one kit
    const tc=TEAM_COLORS[i%TEAM_COLORS.length];
    eachMat(inner,(m,o)=>{
      if(/^(helmet|bagBody|bag)$/.test(m.name))m.color.setHex(tc[0]); else if(/^(helmetTrim|bagTrim|glovesTrim)$/.test(m.name))m.color.setHex(tc[1]);
      if(m.name==="net"){ meshMat(m,id==="rebounder"?8:6,true,id==="rebounder"?0.16:0.1); m.color.setHex(0xf4f4f0); o.castShadow=false; o.renderOrder=3; }
      else if(m.name==="pocket"){ meshMat(m,1,true,0.16); m.color.setHex(0xf4f4f0); }
      else if(m.name==="bucket"||m.name==="cone"){ m.side=THREE.DoubleSide; }
      else if(m.name==="metal"||m.name==="shaft"){ m.metalness=1; m.roughness=0.3; }
    });
    if(!p.lean&&!p.goal&&(p.z||0)<1&&id!=="ball"){ const b=blobShadow(foot*2.5,foot*2.5,0.42); b.position.set(p.x,0.9,p.y); world.add(b); }
  }
  world.add(g);
  if(p.goal)addGoal(p,g);
  return g;
}
function addGoal(p,g){
  const sc=p.s||1, r=p.r||0, fx=Math.cos(r), fy=-Math.sin(r), w=1.83*S_REAL*sc;
  GOALS.push({x:p.x,y:p.y,fx,fy,w,h:w,mesh:g,pulse:0,room:roomAt(p.x,p.y)});
  eachMat(g,m=>{
    if(m.name==="goalPipe"){ m.color.setHex(0xe2530b); m.roughness=0.38; m.metalness=0.1; }
  });
  // the crease: a painted circle round the goal mouth (clipped to the room it is in)
  const R=2.74*S_REAL*sc, rect=ROOM_LIST.find(q=>q.name===roomAt(p.x,p.y)), segs=[], n=72;
  const inside=(x,z)=>rect?(x>rect.x0+8&&x<rect.x1-8&&z>rect.y0+8&&z<rect.y1-8):(x>LOT.x0+12&&x<LOT.x1-12&&z>LOT.y0+12&&z<LOT.y1-12&&!roomAt(x,z));
  for(let i=0;i<n;i++){
    const a0=i/n*TAU, a1=(i+1)/n*TAU, am=(a0+a1)/2, mx=p.x+Math.cos(am)*R, mz=p.y+Math.sin(am)*R;
    if(inside(mx,mz))segs.push(groundQuad(mx,mz,am+Math.PI/2,R*TAU/n+1.5,6,0.95));
  }
  segs.push(groundQuad(p.x,p.y,Math.atan2(fy,fx)+Math.PI/2,w,5,0.95));           // goal line
  ground(mergeWithUV1(segs),paintWhite(),2);
}
function buildProps(){
  (HINFO.props||[]).forEach((p,i)=>{ try{ placeProp(p,i); }catch(e){ console.warn("prop",p.m,e); } });
  ANIM.push((t,dt)=>{ for(const g of GOALS){ if(g.pulse>0){ g.pulse=Math.max(0,g.pulse-dt*2.2); const k=1+0.07*Math.sin(g.pulse*18)*g.pulse; g.mesh.scale.set(k,1+0.04*g.pulse,k); } } });
}

/* ---------------- PICK-UPS: team water bottles on the turf ---------------- */
function buildPickups(){
  const ringTex=canvasTex(128,128,(c,w,h)=>{ c.clearRect(0,0,w,h); c.strokeStyle="#fff"; c.lineWidth=9; c.beginPath(); c.arc(w/2,h/2,50,0,TAU); c.stroke(); c.lineWidth=3; c.beginPath(); c.arc(w/2,h/2,36,0,TAU); c.stroke(); });
  const bottles=[];
  ITEM_SPOTS.forEach((b,i)=>{
    const g=new THREE.Group(); g.position.set(b.x,0,b.y);
    let bottle;
    if(MODEL.bottle){ bottle=cloneWithMats(MODEL.bottle); bottle.scale.setScalar(S_REAL*1.05); }
    else { bottle=new THREE.Group(); bottle.add(cyl(4,4.6,22,new THREE.MeshStandardMaterial({color:0x2e9e4f,roughness:0.4}),0,11,0),cyl(2.2,3.4,6,new THREE.MeshStandardMaterial({color:0xff7a1a,roughness:0.4}),0,25,0)); }
    const pr=lightLike(bottle,b.x,b.y,30,1.3);
    eachMat(bottle,m=>{ if(m.emissive){ m.emissive.copy(m.color); m.emissiveIntensity=0.12; } });       // a little lift so they read in the dimmer rooms
    const tip=new THREE.Group(); tip.rotation.z=0.3; tip.add(bottle); const spin=new THREE.Group(); spin.add(tip); g.add(spin);
    const ring=new THREE.Mesh(GEO("puRing",()=>{const q=new THREE.PlaneGeometry(58,58);q.rotateX(-Math.PI/2);return q;}),
      unlit(new THREE.MeshBasicMaterial({map:ringTex,color:0x8fe0ff,transparent:true,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-6,polygonOffsetUnits:-6}),0.95));
    ring.position.y=1.1; ring.renderOrder=3; g.add(ring);
    const bl=blobShadow(26,26,0.4); bl.position.y=1.0; g.add(bl);
    world.add(g); b.mesh=g; bottles.push({spin,ring,ph:i*1.7});
  });
  ANIM.push((t,dt)=>{ for(const b of bottles){ b.spin.rotation.y=t*2.1+b.ph; b.spin.position.y=12+3.2*Math.sin(t*2.3+b.ph); const k=1+0.08*Math.sin(t*4+b.ph); b.ring.scale.set(k,1,k); } });
}

/* ---------------- START / FINISH GANTRY ---------------- */
const startLamps=[];
function setStartLights(n){
  startLamps.forEach((m,i)=>{ const on=n>=4||i<n; setUnlit(m,on?(n>=4?0x2bff62:0xff2a1c):0x2a1210,on?2.6:0.5); });
}
function signTexture(lines,{w=1024,h=256,bg="#0f2242",fg="#ffffff",accent="#e2530b",font="800 110px 'Arial Narrow','Helvetica Neue',Arial,sans-serif"}={}){
  return canvasTex(w,h,(c)=>{
    c.fillStyle=bg; c.fillRect(0,0,w,h); c.fillStyle=accent; c.fillRect(0,0,w,h*0.07); c.fillRect(0,h*0.93,w,h*0.07);
    c.fillStyle=fg; c.textAlign="center"; c.textBaseline="middle"; c.font=font;
    const n=lines.length; lines.forEach((t,i)=>{ let size=parseInt(font.match(/(\d+)px/)[1],10)/(n>1?1.5:1); c.font=font.replace(/\d+px/,size+"px"); while(c.measureText(t).width>w*0.9&&size>20){ size-=4; c.font=font.replace(/\d+px/,size+"px"); } c.fillText(t,w/2,h*(i+1)/(n+1)+ (n>1?(i-(n-1)/2)*h*0.06:0)); });
  });
}
function buildGantry(){
  const p=TRACK.pts[0], ang=Math.atan2(p.dy,p.dx), span=WALL_OFF*2+50, H=150;
  const g=new THREE.Group(); g.position.set(p.x,0,p.y); g.rotation.y=-ang; world.add(g);       // local +x = direction of travel, local z = across
  const alu=new THREE.MeshStandardMaterial({color:0xc2c5c9,roughness:0.36,metalness:1}), black=new THREE.MeshStandardMaterial({color:0x15171a,roughness:0.6});
  for(const s of [-1,1]){
    for(const dx of [-7,7])g.add(cyl(2.2,2.2,H,alu,dx,H/2,s*span/2,10));
    g.add(box(34,3,34,black,0,1.5,s*span/2));
    for(let y=22;y<H-10;y+=26){ const b=cyl(1,1,22,alu,0,y+11,s*span/2,6); b.rotation.z=Math.PI/2*0+0.6*(Math.round(y/26)%2?1:-1); g.add(b); }
  }
  for(const y of [H-2,H-20]){ const t=cyl(2.2,2.2,span+14,alu,0,y,0,10); t.rotation.x=Math.PI/2; g.add(t); }
  for(let z=-span/2+14;z<span/2-8;z+=26){ const b=cyl(1,1,24,alu,0,H-11,z+13,6); b.rotation.x=0.82*(Math.round(z/26)%2?1:-1); g.add(b); }
  const tex=signTexture(["LAXFOO RACING","FACE-OFF  ·  START / FINISH"],{w:1024,h:200});
  for(const s of [-1,1]){ const b=new THREE.Mesh(new THREE.PlaneGeometry(span-70,44),new THREE.MeshStandardMaterial({map:tex,roughness:0.75})); b.position.set(s*2.6,H-42,0); b.rotation.y=s*Math.PI/2; b.castShadow=true; g.add(b); }
  // the start lights: four lamps in a housing that faces the grid
  const housing=box(8,20,104,black,-6,H-80,0); g.add(housing);
  for(let i=0;i<4;i++){ const m=unlit(new THREE.MeshBasicMaterial({color:0x2a1210}),0.5); const l=new THREE.Mesh(GEO("lampDisc",()=>new THREE.CircleGeometry(7.5,24)),m); l.position.set(-10.2,H-80,(i-1.5)*25); l.rotation.y=-Math.PI/2; g.add(l); startLamps.push(m); }
  g.traverse(o=>{ if(o.isMesh){ if(o.material.isMeshBasicMaterial)o.castShadow=false; else { const pr=probeAround(p.x,p.y,60); envFor(o.material,true,pr.L,1.2); sunOutside(o.material,0); } } });
}

/* ---------------- SIGNS: the house belongs to a lacrosse family ---------------- */
function buildSigns(){
  const hang=(lines,x,y,z,ry,w,h,opt)=>{
    const m=new THREE.Mesh(new THREE.PlaneGeometry(w,h),new THREE.MeshStandardMaterial({map:signTexture(lines,opt),roughness:0.8}));
    m.position.set(x,y,z); m.rotation.y=ry; lightLike(m,x,z,90,1.1); world.add(m); return m;
  };
  hang(["HOME OF THE LAXFOO 500"],1215,222,1508.2,0,330,62,{bg:"#101214",accent:"#e2530b"});                       // garage, north wall
  hang(["GROUND BALLS","WIN GAMES"],592.2,214,1602,-Math.PI/2,150,84,{w:512,h:288,bg:"#f4f4f2",fg:"#0f2242",accent:"#0f2242"});   // mudroom
  hang(["WALL BALL","EVERY DAY"],1552.2,224,2050,-Math.PI/2,150,84,{w:512,h:288,bg:"#0f2242",accent:"#f2c230"});                // garage, east wall
  hang(["LAXFOO BACKYARD CLASSIC"],LOT.x1-9,150,1725,-Math.PI/2,520,84,{bg:"#f4f4f2",fg:"#101214",accent:"#e2530b"});           // fence behind the big goal
  hang(["STICKS DOWN  ·  HELMETS ON  ·  HAVE FUN"],2965,150,LOT.y0+9,0,560,70,{bg:"#101214",accent:"#2e9e4f"});                 // fence behind the north goal
}

/* ---------------- BUILD ---------------- */
function buildWorld(){
  const step=(name,fn)=>{ try{ fn(); }catch(e){ console.error("world: "+name+" failed",e); } };
  step("rooms",measureRooms); step("house",buildHouse); step("yard",buildYard); step("track",buildTrack);
  step("props",buildProps); step("pickups",buildPickups); step("gantry",buildGantry); step("signs",buildSigns);
  for(const b of ITEM_SPOTS)if(!b.mesh){ b.mesh=new THREE.Group(); world.add(b.mesh); }
}
onAssetsReady(buildWorld);
