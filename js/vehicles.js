'use strict';
/* ================================================================
   LAXFOO RACING — rigs and crosse-players
   Twelve SUVs and one articulated lacrosse player, modelled in
   Blender (tools/blender_vehicles.py, tools/blender_lax.py). Here
   they get physically based paint, glass, chrome and rubber, a
   jersey with a name and number, and a stick in their gloves.
   ================================================================ */
const UNITS_PER_M=11.3;                       // rig scale: plan units per metre (the house is 10x that, so the rigs are 1:10 RC size)
const _hex=(h,fb=0x888888)=>new THREE.Color(h===undefined||h===null?fb:h);
const BALL_MAT={};
function ballMat(kind){
  if(!BALL_MAT[kind]){
    const c=kind==="ground"?0xf4d21f:(kind==="orange"?0xff7a1a:0xf3f3ee);
    BALL_MAT[kind]=new THREE.MeshStandardMaterial({color:c,roughness:0.5,emissive:c,emissiveIntensity:kind==="ground"?0.22:0.12});
  }
  return BALL_MAT[kind];
}
// a lacrosse ball. ground=true: a loose ball waiting to be scooped (yellow, so it reads on turf)
function ballMesh(r,ground){
  const m=new THREE.Mesh(GEO("ball",()=>new THREE.SphereGeometry(1,20,14)),ballMat(ground?"ground":"white"));
  m.scale.setScalar(ground?4.4:Math.min(5.4,r*0.62)); m.castShadow=true; return m;      // a real ball is 3.6 units across the rigs' scale; these are a touch bigger so they read
}

/* ---------------- THE CROSSE-PLAYER ---------------- */
const NUMBER_TEX=new Map();
function numberTexture(P,num,jersey,ink){
  const key=P.name+"|"+num+"|"+jersey+"|"+ink; let t=NUMBER_TEX.get(key);
  if(!t){
    t=canvasTex(256,256,(c,w,h)=>{
      c.fillStyle=jersey; c.fillRect(0,0,w,h); c.fillStyle=ink; c.textAlign="center"; c.textBaseline="middle";
      const last=P.name.split(" ").slice(-1)[0].toUpperCase();
      let size=46; c.font=`800 ${size}px 'Arial Narrow','Helvetica Neue',Arial,sans-serif`; while(c.measureText(last).width>w*0.74&&size>14){ size-=2; c.font=`800 ${size}px 'Arial Narrow','Helvetica Neue',Arial,sans-serif`; }
      c.fillText(last,w/2,40);
      c.font="900 176px 'Arial Narrow','Helvetica Neue',Arial,sans-serif"; c.fillText(String(num),w/2,160);
    });
    t.flipY=false; t.needsUpdate=true;          // the model's patches use glTF texture coordinates
    NUMBER_TEX.set(key,t);
  }
  return t;
}
const _lum=c=>c.r*0.3+c.g*0.6+c.b*0.1;
// swap a named material on a model for a clear-coated one (helmet shells, car paint). Skipped on the low tier.
function clearCoat(root,name,coat=1,coatRough=0.06){
  if(LOWFX)return;
  const done=new Map();
  root.traverse(o=>{
    if(!o.isMesh)return;
    const sw=m=>{ if(m.name!==name||m.isMeshPhysicalMaterial)return m; let n=done.get(m);
      if(!n){ n=new THREE.MeshPhysicalMaterial({color:m.color,roughness:m.roughness,metalness:m.metalness,side:m.side,vertexColors:m.vertexColors,clearcoat:coat,clearcoatRoughness:coatRough}); n.name=m.name; n.userData=m.userData; done.set(m,n); }
      return n; };
    o.material=Array.isArray(o.material)?o.material.map(sw):sw(o.material);
  });
}
const D2R=Math.PI/180;
/* The ready stance, solved in Blender so both gloves close round the shaft (tools/blender_lax.py):
   knees bent, top hand (right) under the head of the stick, bottom hand at the butt end. Degrees, XYZ order. */
const POSE_READY={torso:[0,0,-8],head:[0,6,6],legL_upper:[7,0,18],legL_lower:[0,0,-36],footL:[-7,0,18],legR_upper:[-7,0,18],legR_lower:[0,0,-36],footR:[7,0,18],
  armR_upper:[0.8,-25.6,6.6],armR_lower:[0,0,125.8],handR:[1.5,-49.7,-40.6],armL_upper:[70.0,-49.5,68.4],armL_lower:[0,0,41.1],handL:[-27.2,9.8,15.8]};
const POSE_Y=-0.0476;
// build one player. Returns {root, n:{joint nodes}, stick, ball, mats}; root is in metres, feet at y=0, facing +X.
function buildPlayer(P,idx=0){
  const out={root:new THREE.Group(),n:{},torso:null,head:null,stick:null,ball:null,mats:[],t:Math.random()*10,throwT:0,hitT:0,cheerT:0};
  const src=MODEL.player;
  if(!src){        // the model failed to load: a plain stand-in so the race still runs
    const j=new THREE.MeshStandardMaterial({color:_hex(P.jersey),roughness:0.8}), h=new THREE.MeshStandardMaterial({color:_hex(P.color),roughness:0.3});
    const body=new THREE.Mesh(new THREE.CapsuleGeometry(0.2,0.9,4,10),j); body.position.y=1.0; const head=new THREE.Mesh(new THREE.SphereGeometry(0.15,14,10),h); head.position.y=1.72;
    out.root.add(body,head); out.mats=[j,h]; return out;
  }
  const g=cloneWithMats(src); out.root.add(g);
  clearCoat(g,"helmet",1,0.05);
  const jersey=_hex(P.jersey), helmet=_hex(P.color), light=_lum(jersey)>0.45, white=new THREE.Color(0xf2f2ee), dark=new THREE.Color(0x15171c);
  const ink=light?"#15171c":"#f2f2ee", trim=light?dark:white;
  const COL={jersey:jersey,jerseyTrim:trim,shorts:light?dark:jersey.clone().multiplyScalar(0.55),helmet:helmet,helmetTrim:trim,gloves:white,glovesTrim:jersey,socks:white,cleats:dark,pads:dark,skin:_hex(P.skin,0xe0a87e)};
  const numTex=numberTexture(P,P.num||idx+1,"#"+jersey.getHexString(),ink);
  eachMat(g,(m,o)=>{
    if(COL[m.name])m.color.copy(COL[m.name]);
    if(m.name==="number"){ m.map=numTex; m.color.setHex(0xffffff); m.roughness=0.8; }
    if(m.name==="jersey"||m.name==="shorts"||m.name==="socks"){ m.roughness=0.82; }
    if(m.name==="helmet"){ m.roughness=0.14; m.metalness=0; m.userData.envK=1.25; }
    if(m.name==="facemask"){ m.metalness=1; m.roughness=0.25; m.color.setHex(0xd8dadd); }
    if(m.name==="faceShadow"){ m.color.setHex(0x050505); m.roughness=1; }
    if(m.name==="skin"){ m.roughness=0.55; }
    out.mats.push(m);
  });
  const N=out.n;
  g.traverse(o=>{ if(o.name)N[o.name]=o; });
  out.torso=N.torso||null; out.head=N.head||null;
  for(const k in POSE_READY){ const o=N[k], r=POSE_READY[k]; if(o){ o.rotation.order="XYZ"; o.rotation.set(r[0]*D2R,r[1]*D2R,r[2]*D2R); } }
  if(N.player)N.player.position.y=POSE_Y;
  // the stick sits in the top hand's grip; the pose brings the bottom hand onto the butt end
  if(MODEL.stick&&N.gripR){
    const stick=cloneWithMats(MODEL.stick), hold=new THREE.Group(); hold.position.set(0,-0.60,0); hold.add(stick); N.gripR.add(hold);
    eachMat(stick,m=>{
      if(m.name==="head"){ m.color.copy(_lum(helmet)<0.08?white:helmet); m.roughness=0.35; }
      if(m.name==="shaft"){ m.metalness=1; m.roughness=0.3; }
      if(m.name==="ball"){ m.color.setHex(0xf3f3ee); }
      if(m.name==="pocket"){ meshMat(m,1,true,0.16); m.color.setHex(0xf4f4f0); } else if(m.name==="strings")m.side=THREE.DoubleSide;
      out.mats.push(m);
    });
    out.stick=stick; out.ball=stick.getObjectByName("ball")||null;
  }
  return out;
}
const _pr=(pl,k,x,y,z)=>{ const o=pl.n[k], r=POSE_READY[k]; if(o)o.rotation.set((r[0]+x)*D2R,(r[1]+y)*D2R,(r[2]+z)*D2R); };
// per-frame pose, layered on the ready stance. o: {dt, steer (-1..1), hasBall, legs (false: hidden inside a rig)}
function animPlayer(pl,o){
  const dt=o.dt||0.016; pl.t+=dt;
  if(pl.throwT>0)pl.throwT=Math.max(0,pl.throwT-dt/0.46);
  if(pl.hitT>0)pl.hitT=Math.max(0,pl.hitT-dt/0.9);
  if(pl.cheerT>0)pl.cheerT=Math.max(0,pl.cheerT-dt/1.3);
  if(!pl.n.torso)return;
  const st=o.steer||0, u=1-pl.throwT;
  // breathing and the cradle keep the figure alive
  let yaw=3*Math.sin(pl.t*2.1), lean=1.2*Math.sin(pl.t*1.3), roll=st*8, arms=0, whip=0, headPitch=0;
  if(pl.throwT>0){          // wind up to the stick side, whip across the body, follow through
    if(u<0.32){ const e=u/0.32, k=e*e*(3-2*e); yaw+=-46*k; lean+=9*k; arms=26*k; whip=-22*k; }
    else if(u<0.52){ const e=(u-0.32)/0.2; yaw+=-46+92*e; lean+=9-33*e; arms=26-8*e; whip=-22+60*e; }
    else { const e=(u-0.52)/0.48, k=1-e*e*(3-2*e); yaw+=46*k; lean+=-24*k; arms=18*k; whip=38*k; }
  }
  if(pl.hitT>0){ const k=Math.sin(pl.hitT*Math.PI); lean+=26*k; yaw+=24*Math.sin(pl.hitT*14)*k; headPitch=18*k; }
  let cheer=0; if(pl.cheerT>0){ cheer=Math.sin(Math.min(1,pl.cheerT*1.6)*Math.PI/2)*Math.min(1,(1-pl.cheerT)*6); lean+=7*cheer; }
  _pr(pl,"torso",roll,yaw,lean);
  _pr(pl,"head",0,-yaw*0.55-st*14,headPitch+(cheer?8*cheer:0));
  // both arms lift together so the gloves stay on the shaft; a cheer punches the stick overhead
  _pr(pl,"armR_upper",0,0,arms+cheer*62); _pr(pl,"armL_upper",0,0,arms*0.9+cheer*48);
  _pr(pl,"armR_lower",0,0,-cheer*30+whip*0.25); _pr(pl,"armL_lower",0,0,cheer*18);
  if(pl.stick){
    pl.stick.rotation.y=0.6*Math.sin(pl.t*7.5)*(o.hasBall===false?0.25:1);       // the cradle: rolling the shaft in the gloves
    pl.stick.rotation.z=whip*D2R*0.5;
  }
  if(pl.ball)pl.ball.visible=o.hasBall!==false&&!(pl.throwT>0&&u>0.45);
}
// a player standing on the ground with a stick (pick screen, the hop-out-and-swing figure), `u` plan units per metre
function buildStandingDriver(P,u,opt={}){
  const pl=buildPlayer(P,PLAYERS.indexOf(P)), g=new THREE.Group();
  pl.root.scale.setScalar(u); pl.root.rotation.y=0; g.add(pl.root); g.userData.player=pl;
  for(const m of pl.mats){ if(opt.env!==undefined){ m.envMap=opt.env; m.envMapIntensity=(opt.envK||1)*(m.userData.envK||1); } }
  g.traverse(o=>{ if(o.isMesh){ o.castShadow=true; o.receiveShadow=true; } });
  return g;
}

/* ---------------- THE RIGS ---------------- */
// physically based finishes by material name (colours not listed here come from the model)
function finishRig(root,def,mats){
  const body=_hex(def.body), bodyL=_lum(body), metallic=/silver|grey|gray/i.test(def.finish||"")||def.id==="runner5g";
  eachMat(root,(m,o)=>{
    const n=m.name;
    if(n==="paint"){ m.color.copy(body); m.roughness=metallic?0.34:0.3; m.metalness=metallic?0.7:0.0; if(m.clearcoat!==undefined){ m.clearcoat=1; m.clearcoatRoughness=0.05; } m.userData.envK=1.15; }
    else if(n==="paint2"){ if(def.roof)m.color.copy(_hex(def.roof)); m.roughness=0.4; if(m.clearcoat!==undefined){ m.clearcoat=0.6; m.clearcoatRoughness=0.12; } }
    else if(n==="chrome"){ m.color.setHex(0xe4e6e8); m.metalness=1; m.roughness=0.07; m.userData.envK=1.3; if(m.clearcoat!==undefined)m.clearcoat=0; }
    else if(n==="rim"){ m.metalness=1; m.roughness=0.26; if(m.clearcoat!==undefined)m.clearcoat=0; }
    else if(n==="tire"){ m.color.setHex(0x0d0d0e); m.roughness=0.92; m.metalness=0; if(m.clearcoat!==undefined)m.clearcoat=0; }
    else if(n==="glass"){ m.color.setHex(0x0a1114); m.transparent=true; m.opacity=0.5; m.roughness=0.03; m.metalness=0; m.depthWrite=false; m.side=THREE.DoubleSide; m.userData.envK=1.6; if(m.clearcoat!==undefined)m.clearcoat=0; o.renderOrder=4; o.castShadow=false; }
    else if(n==="lightFront"){ m.emissive=new THREE.Color(1,0.96,0.86); m.emissiveIntensity=1.6; m.roughness=0.1; }
    else if(n==="lightRear"){ m.emissive=new THREE.Color(1,0.05,0.03); m.emissiveIntensity=0.55; m.roughness=0.15; }
    else if(n==="lightAmber"){ m.emissive=new THREE.Color(1,0.45,0.05); m.emissiveIntensity=0.25; }
    else if(n==="trim"||n==="grille"||n==="under"||n==="interior"){ if(m.clearcoat!==undefined)m.clearcoat=0; }
    else if(n==="canvas"){ m.roughness=0.95; if(m.clearcoat!==undefined)m.clearcoat=0; }
    if(LOWFX&&m.clearcoat)m.clearcoat=0;          // phones: plain gloss, no second specular lobe
    mats.push(m);
  });
}
function fallbackRig(def){
  const g=new THREE.Group(); g.name="rig"; const b=new THREE.Group(); b.name="body"; g.add(b);
  const paint=new THREE.MeshStandardMaterial({color:_hex(def.body),roughness:0.35}); paint.name="paint"; const tire=new THREE.MeshStandardMaterial({color:0x101010,roughness:0.9}); tire.name="tire";
  const m1=new THREE.Mesh(new THREE.BoxGeometry(4.3,0.8,1.8),paint); m1.position.y=0.95; const m2=new THREE.Mesh(new THREE.BoxGeometry(2.4,0.7,1.7),paint); m2.position.set(-0.4,1.7,0); b.add(m1,m2);
  for(const [n,x,z] of [["wheel_frontLeft",1.35,-0.85],["wheel_frontRight",1.35,0.85],["wheel_backLeft",-1.35,-0.85],["wheel_backRight",-1.35,0.85]]){
    const w=new THREE.Mesh(new THREE.CylinderGeometry(0.4,0.4,0.28,18),tire); w.geometry.rotateX(Math.PI/2); w.name=n; w.position.set(x,0.4,z); g.add(w); }
  const mt=new THREE.Object3D(); mt.name="mount"; mt.position.set(-0.4,1.0,0); g.add(mt);
  g.traverse(o=>{ if(o.isMesh){ o.castShadow=true; o.receiveShadow=true; } });
  return g;
}
/* buildVehicle(def, playerDef, opt) -> {group, body, wheels, driver, mats, sunU, blob, light(x,z), brake(on)}
   group: nose along +X, wheels on y=0, in plan units.  opt.env: use this environment map (the pick-screen renderer has its own). */
function buildVehicle(def,playerDef,opt={}){
  const group=new THREE.Group(), src=MODEL[def.asset||def.id], rig=src?cloneWithMats(src):fallbackRig(def), mats=[];
  const scaleG=new THREE.Group(); scaleG.scale.setScalar(UNITS_PER_M); group.add(scaleG);
  const bodyG=new THREE.Group(); scaleG.add(bodyG);
  clearCoat(rig,"paint",1,0.05); clearCoat(rig,"paint2",0.6,0.12);
  finishRig(rig,def,mats);
  // split the model: wheels stay on the ground, everything else leans with the body
  const root=rig.getObjectByName("rig")||rig, wheels=[], mount=rig.getObjectByName("mount");
  rig.updateMatrixWorld(true);
  const mountPos=new THREE.Vector3(-0.4,1.0,0); if(mount)mount.getWorldPosition(mountPos);
  for(const k of [...root.children]){
    if(/^wheel_/.test(k.name)){
      const pivot=new THREE.Group(); pivot.position.copy(k.position); pivot.quaternion.copy(k.quaternion); k.position.set(0,0,0); k.quaternion.identity(); pivot.add(k); scaleG.add(pivot);
      const front=/front/i.test(k.name);
      wheels.push({front,spin(r){ k.rotation.z-=r/ (UNITS_PER_M*0.38)*7.4; },steer(v){ pivot.rotation.y=-v; }});
    }
  }
  bodyG.add(rig);
  // the crosse-player stands in the roof hatch
  const pl=buildPlayer(playerDef,PLAYERS.indexOf(playerDef)); pl.root.position.copy(mountPos); bodyG.add(pl.root);
  for(const m of pl.mats)mats.push(m);
  group.traverse(o=>{ if(o.isMesh){ o.castShadow=o.castShadow!==false&&!(o.material&&o.material.name==="glass"); o.receiveShadow=true; } });
  const sunU={value:1};
  for(const m of mats){
    if(m.userData.envK===undefined)m.userData.envK=1;
    if(opt.env!==undefined){ m.envMap=opt.env; m.envMapIntensity=(opt.envK||1)*m.userData.envK; }
    else { m.envMap=ENV.out; sunOutside(m,sunU); }
  }
  const rear=mats.filter(m=>m.name==="lightRear");
  const v={group,body:bodyG,wheels,driver:pl,mats,sunU,stick:pl.stick,
    blob:blobShadow(64,36,0.55),
    // take on the light of wherever the rig is: the baked level sets how bright its reflections are, and whether the sun reaches it
    light(x,z){
      const L=probeLight(x,z), indoor=!!roomAt(x,z), env=indoor?(ENV.room||ENV.out):ENV.out, k=clamp(L/(indoor?ENV.avgRoom:ENV.avgOut),0.1,2.2);
      sunU.value=probeSun(x,z);
      for(const m of mats){ m.envMap=env; m.envMapIntensity=k*m.userData.envK; }
    },
    brake(on){ for(const m of rear)m.emissiveIntensity=on?2.6:0.55; }};
  return v;
}
