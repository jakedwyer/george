'use strict';
/* ================================================================
   LAXFOO RACING — rigs and crosse-players
   Twelve SUVs and one skinned lacrosse player, modelled in
   Blender (tools/blender_vehicles.py, tools/blender_player.py). Here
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

/* ---------------- THE CROSSE-PLAYER ----------------
   A skinned figure (tools/blender_player.py) standing in the ready stance, front along +X, feet on y=0, in metres. Every
   joint rests with no rotation, so a rotation is about the player's own axes: x roll, y turn, z lean back.
   The stick leads and the arms follow. Each pose says where the crosse is, and two-bone arms carry the gloves to it, so
   both hands stay on the shaft through a cradle, a throw or a cheer. */
const PINFO=window.LAXFOO_PLAYER||null;           // {hi, lo, jerseyN, shortsN, skin, eyes, info}
const PTEX={};
if(PINFO){
  for(const [id,uri] of [["player",PINFO.hi],["player_lo",PINFO.lo]])if(uri)assetTask("player "+id,loadGLB(uri).then(g=>{ MODEL[id]=prepModel(g,{slim:false}); }));
  for(const [k,srgb] of [["skin",true],["eyes",true],["jerseyN",false],["shortsN",false]])
    if(PINFO[k]&&!(FAST&&/N$/.test(k)))assetTask("player "+k,loadTex(PINFO[k],{srgb,repeat:false,flipY:false}).then(t=>{ PTEX[k]=t; }));
}
const JERSEY_FONT="'Barlow Condensed','Arial Narrow','Roboto Condensed','Helvetica Neue',Arial,sans-serif";
const _lum=c=>c.r*0.3+c.g*0.6+c.b*0.1;
const shadeHex=(hex,k)=>{ const c=new THREE.Color(hex); return "#"+(k<0?c.multiplyScalar(1+k):c.lerp(new THREE.Color(1,1,1),k)).getHexString(); };
/* Kits are painted on the garment's flat pattern: the front fills the left half of the sheet, the back the right. `at` turns
   metres (across the body, up from the floor) into canvas pixels on either half. */
const KIT_TEX=new Map();
function kitTexture(kind,key,w,h,info,paint){
  key=kind+"|"+key; let t=KIT_TEX.get(key); if(t)return t;
  t=canvasTex(w,h,(c)=>{
    const sx=w*0.25/info.halfWidth, sy=h/(info.z1-info.z0);
    const at=side=>(y,z)=>[(side>0?0.25*w+y*sx:0.75*w-y*sx),(info.z1-z)*sy];
    paint(c,{w,h,sx,sy,front:at(1),back:at(-1)});
  });
  t.flipY=false; t.anisotropy=ANISO; t.needsUpdate=true; KIT_TEX.set(key,t); return t;
}
function piping(c,rims,w,h,col,width,keep){       // a trim line that follows the garment's real edge
  c.strokeStyle=col; c.lineWidth=width*2; c.lineCap="round"; c.beginPath(); for(const r of rims)if(keep(r)){ c.moveTo(r[0]*w,r[1]*h); c.lineTo(r[2]*w,r[3]*h); } c.stroke(); c.lineCap="butt";
}
function jerseyTexture(P){
  const K=P.kit, I=PINFO.info, big=!LOWFX, W=big?2048:1024, H=big?1024:512;
  return kitTexture("jersey",P.name,W,H,I.jersey,(c,q)=>{
    c.fillStyle=K.jersey; c.fillRect(0,0,W,H);
    const ink=K.trim, dark=shadeHex(K.jersey,_lum(new THREE.Color(K.jersey))>0.4?-0.35:-0.45);
    for(const at of [q.front,q.back]){
      for(const s of [-1,1]){
        const top=at(0,I.armpitZ-0.10)[1], [x0]=at(s*I.sideY,1.2), [x1]=at(s*(I.sideY+0.2),1.2); c.fillStyle=dark; c.fillRect(Math.min(x0,x1),top,Math.abs(x1-x0),H);      // side panels under the arms
        c.strokeStyle=ink; c.lineWidth=0.009*q.sx; c.beginPath(); c.moveTo(x0,top); c.lineTo(x0,H); c.stroke();
        // two stripes round each sleeve, square to the arm
        const [sy,sz]=I.shoulder, [ey,ez]=I.elbow, L=Math.hypot(ey-sy,ez-sz), dy=(ey-sy)/L, dz=(ez-sz)/L;
        for(const [t,wd] of [[I.cuff-0.034,0.015],[I.cuff-0.058,0.006]]){
          const my=sy+dy*t, mz=sz+dz*t, [ax,ay]=at(s*(my-dz*0.15),mz+dy*0.15), [bx,by]=at(s*(my+dz*0.088),mz-dy*0.088);
          c.strokeStyle=ink; c.lineWidth=wd*q.sy; c.beginPath(); c.moveTo(ax,ay); c.lineTo(bx,by); c.stroke();
        }
      }
    }
    piping(c,I.jersey.rims,W,H,ink,0.0085*q.sy,r=>r[1]<0.35&&Math.min(Math.abs(r[0]-0.25),Math.abs(r[0]-0.75))<0.09);     // the collar
    // numbers and name
    const num=String(P.num), text=(t,x,y,hM,maxM,wt,narrow=1)=>{
      c.save(); c.translate(x,y); c.scale(q.sx/q.sy,1); let s=hM*q.sy/0.70; c.font=`${wt} ${s}px ${JERSEY_FONT}`;
      const mw=c.measureText(t).width/q.sy; if(mw>maxM){ const f=maxM/mw, n=Math.max(narrow,f); c.scale(n,1); s*=f/n; c.font=`${wt} ${s}px ${JERSEY_FONT}`; }      // a long name gets narrower letters before it gets smaller ones
      c.textAlign="center"; c.textBaseline="alphabetic"; c.lineJoin="round"; c.lineWidth=s*0.055; c.strokeStyle=dark; c.strokeText(t,0,0); c.fillStyle=ink; c.fillText(t,0,0); c.restore(); };
    text(num,...q.front(0,I.chestZ),0.175,0.27,"800"); text(num,...q.back(0,I.backZ),0.235,0.32,"800");
    text(P.name.split(" ").slice(-1)[0].toUpperCase(),...q.back(0,I.nameZ),0.054,0.335,"800",0.68);
  });
}
function shortsTexture(P){
  const K=P.kit, I=PINFO.info, W=LOWFX?512:1024, H=W/2;
  return kitTexture("shorts",P.team,W,H,I.shorts,(c,q)=>{
    c.fillStyle=K.shorts; c.fillRect(0,0,W,H);
    for(const at of [q.front,q.back])for(const s of [-1,1]){ const [x]=at(s*I.shorts.halfWidth*0.90,1); c.fillStyle=K.trim; c.fillRect(x-0.014*q.sx,0,0.028*q.sx,H); }
  });
}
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
// copies share geometry; each gets its own joints, and one skeleton between all of its parts
function cloneSkinned(src){
  const g=cloneWithMats(src), by={}; g.traverse(o=>{ if(o.name)by[o.name]=o; }); let sk=null;
  g.traverse(o=>{ if(!o.isSkinnedMesh)return;
    if(!sk)sk=new THREE.Skeleton(o.skeleton.bones.map(b=>by[b.name]),o.skeleton.boneInverses);
    o.bind(sk,o.bindMatrix); o.boundingSphere=new THREE.Sphere(new THREE.Vector3(0,1,0),1.7); });
  return {g,by};
}
/* Where the crosse is in each pose, in chest space: r = the top (right) glove, d = the way the shaft points. */
const POSES={
  ready: {r:[0,0,0],            d:null},                       // filled in from the model
  cock:  {r:[-0.06,1.55,0.36],  d:[-0.62,0.66,0.42]},          // wound up behind the ear
  snap:  {r:[0.47,1.55,0.10],   d:[0.42,0.90,0.10]},           // let go, high and out in front
  follow:{r:[0.46,1.12,-0.10],  d:[0.60,-0.30,-0.72]},         // carried across the body
  cheer: {r:[0.12,1.95,0.24],   d:[-0.05,0.20,0.98]},          // overhead in both hands
};
const _q1=new THREE.Quaternion(),_q2=new THREE.Quaternion(),_q3=new THREE.Quaternion(),_m1=new THREE.Matrix4();
const V3=(x=0,y=0,z=0)=>new THREE.Vector3(x,y,z);
const _S=V3(),_E=V3(),_W=V3(),_G=V3(),_D=V3(),_R=V3(),_u=V3(),_f=V3(),_n=V3(),_p=V3(),_x=V3(),_z=V3();
// the rotation whose x axis is `a` and whose z axis leans towards `n`
function frameQ(out,a,n){ _x.copy(a).normalize(); _z.copy(n).addScaledVector(_x,-n.dot(_x)).normalize(); _p.crossVectors(_z,_x); return out.setFromRotationMatrix(_m1.makeBasis(_x,_p,_z)); }
function setupArms(pl){
  const N=pl.n, C=N.chest, top=V3(), butt=V3(), dir=V3(0,1,0).applyQuaternion(N.crosse.quaternion), I=PINFO.info;
  butt.copy(N.crosse.position).addScaledVector(dir,I.butt); top.copy(butt).addScaledVector(dir,I.gap);
  pl.arm={}; pl.rest={r:top.clone(),d:dir.clone()}; pl.gap=I.gap; pl.buttAt=I.butt;
  // chest space: the chest joint sits at the origin of its own children
  const chestAt=V3(); for(let o=C;o&&o!==pl.fig;o=o.parent)chestAt.add(o.position); pl.chestAt=chestAt;
  for(const [s,grip,pole] of [["R",top,V3(-0.45,-0.35,0.85)],["L",butt,V3(-0.25,-0.75,-0.75)]]){
    const S=N["arm"+s+"_upper"].position.clone(), E=S.clone().add(N["arm"+s+"_lower"].position), W=E.clone().add(N["hand"+s].position);
    const u=E.clone().sub(S), f=W.clone().sub(E), n=V3().crossVectors(u,f), A={S,l1:u.length(),l2:f.length(),pole:pole.normalize(),off:W.clone().sub(grip)};
    A.iu=frameQ(new THREE.Quaternion(),u,n).invert(); A.il=frameQ(new THREE.Quaternion(),f,n).invert(); A.ih=frameQ(new THREE.Quaternion(),dir,S.clone().sub(grip)).invert();
    // bend towards where the elbow already is, so the ready pose comes out exactly as modelled
    const t=W.clone().sub(S).normalize(); A.pole=u.clone().addScaledVector(t,-u.dot(t)).normalize().multiplyScalar(0.75).add(A.pole.multiplyScalar(0.25)); A.pole0=u.clone().addScaledVector(t,-u.dot(t)).normalize();
    pl.arm[s]=A;
  }
}
// put the crosse at (top glove, shaft direction) and bring both arms to it
function holdCrosse(pl,top,dir,k){
  const N=pl.n; dir.normalize();
  N.crosse.position.copy(top).addScaledVector(dir,-(pl.gap+pl.buttAt));
  _x.set(1,0,0); _u.copy(_x).addScaledVector(dir,-dir.x).normalize(); _f.crossVectors(_u,dir); N.crosse.quaternion.setFromRotationMatrix(_m1.makeBasis(_u,dir,_f));
  for(const s of ["R","L"]){
    const A=pl.arm[s]; _G.copy(top); if(s==="L")_G.addScaledVector(dir,-pl.gap);
    // the glove turns round the shaft to face its own shoulder
    frameQ(_q3,dir,_R.copy(A.S).sub(_G)).multiply(A.ih);
    _W.copy(A.off).applyQuaternion(_q3).add(_G);
    _u.copy(_W).sub(A.S); let D=_u.length(); _u.divideScalar(D); D=Math.min(D,(A.l1+A.l2)*0.998);
    const c=(A.l1*A.l1+D*D-A.l2*A.l2)/(2*A.l1*D), sn=Math.sqrt(Math.max(0,1-c*c));
    _n.copy(A.pole0).lerp(A.pole,k); _n.addScaledVector(_u,-_n.dot(_u)).normalize();
    _E.copy(A.S).addScaledVector(_u,A.l1*c).addScaledVector(_n,A.l1*sn);
    _S.copy(_E).sub(A.S); _f.copy(A.S).addScaledVector(_u,D).sub(_E); _D.crossVectors(_S,_f);
    frameQ(_q1,_S,_D).multiply(A.iu); frameQ(_q2,_f,_D).multiply(A.il);
    N["arm"+s+"_upper"].quaternion.copy(_q1);
    N["arm"+s+"_lower"].quaternion.copy(_q1).invert().multiply(_q2);
    N["hand"+s].quaternion.copy(_q2).invert().multiply(_q3);
  }
}
// build one player. Returns {root, n:{joint nodes}, stick, ball, mats}; root is in metres, feet at y=0, facing +X.
function buildPlayer(P,idx=0,opt={}){
  const out={root:new THREE.Group(),n:{},torso:null,head:null,stick:null,ball:null,mats:[],t:Math.random()*10,throwT:0,hitT:0,cheerT:0};
  const src=(LOWFX&&!opt.hero&&MODEL.player_lo)||MODEL.player||MODEL.player_lo, K=P.kit;
  if(!src){        // the model failed to load: a plain stand-in so the race still runs
    const j=new THREE.MeshStandardMaterial({color:_hex(K.jersey),roughness:0.8}), h=new THREE.MeshStandardMaterial({color:_hex(K.helmet),roughness:0.3});
    const body=new THREE.Mesh(new THREE.CapsuleGeometry(0.2,0.9,4,10),j); body.position.y=1.0; const head=new THREE.Mesh(new THREE.SphereGeometry(0.15,14,10),h); head.position.y=1.72;
    out.root.add(body,head); out.mats=[j,h]; return out;
  }
  const {g,by}=cloneSkinned(src); out.root.add(g); out.fig=by.player||g; out.n=by;
  clearCoat(g,"helmet",1,0.05); clearCoat(g,"helmetTrim",0.7,0.1);
  const white=new THREE.Color(0xeceae4), dark=new THREE.Color(0x15171c), jersey=_hex(K.jersey), helmet=_hex(K.helmet);
  const trimOn=Math.abs(_lum(jersey)-_lum(helmet))>0.08?jersey:_hex(K.trim);                     // whatever stands out against the shell
  const COL={helmet,helmetTrim:trimOn,gloves:_lum(jersey)>0.5?dark:white,glovesTrim:_lum(jersey)>0.5?_hex(K.trim):jersey,socks:white,cleats:dark,sole:white,pads:dark,palm:dark,strap:white};
  const rough={jersey:0.86,shorts:0.84,socks:0.92,gloves:0.62,glovesTrim:0.6,palm:0.8,pads:0.6,cleats:0.42,sole:0.6,strap:0.8,skin:0.56,liner:1};
  eachMat(g,(m,o)=>{
    m.vertexColors=true;
    if(COL[m.name])m.color.copy(COL[m.name]);
    if(rough[m.name]!==undefined)m.roughness=rough[m.name];
    if(m.name==="jersey"){ m.color.setHex(0xffffff); m.map=jerseyTexture(P); if(PTEX.jerseyN){ m.normalMap=PTEX.jerseyN; m.normalScale.setScalar(1.5); } m.side=THREE.DoubleSide; }
    if(m.name==="shorts"){ m.color.setHex(0xffffff); m.map=shortsTexture(P); if(PTEX.shortsN){ m.normalMap=PTEX.shortsN; m.normalScale.setScalar(1.5); } m.side=THREE.DoubleSide; }
    if(m.name==="skin"){ m.color.setHex(0xffffff); m.map=PTEX.skin||null; if(!m.map)m.color.setHex(0xd9a583); }
    if(m.name==="eyes"){ m.color.setHex(0xffffff); m.map=PTEX.eyes||null; m.roughness=0.08; }
    if(m.name==="liner")m.color.setHex(0x0b0b0d);
    if(m.name==="helmet"){ m.roughness=0.16; m.metalness=0; m.userData.envK=1.2; }
    if(m.name==="helmetTrim")m.roughness=0.24;
    if(m.name==="facemask"){ m.metalness=1; m.roughness=0.22; m.color.setHex(0xd8dadd); m.userData.envK=1.2; }
    m.needsUpdate=true; out.mats.push(m);
  });
  out.torso=by.torso||null; out.head=by.head||null;
  if(by.crosse&&by.chest)setupArms(out);
  if(MODEL.stick&&by.crosse){
    const stick=cloneWithMats(MODEL.stick); by.crosse.add(stick);
    eachMat(stick,m=>{
      if(m.name==="head"){ m.color.copy(_lum(helmet)<0.06?white:helmet); m.roughness=0.35; }
      if(m.name==="shaft"){ m.metalness=1; m.roughness=0.3; }
      if(m.name==="ball"){ m.color.setHex(0xf3f3ee); }
      if(m.name==="strings"){ m.color.copy(_hex(K.trim)); m.side=THREE.DoubleSide; }
      if(m.name==="pocket"){ meshMat(m,1,true,0.16); m.color.setHex(0xf4f4f0); }
      out.mats.push(m);
    });
    out.stick=stick; out.ball=stick.getObjectByName("ball")||null;
  }
  return out;
}
const _ease=e=>e*e*(3-2*e), _top=V3(), _dir=V3(), _t2=V3(), _d2=V3();
const _pose=(pl,n,t,d)=>{ if(n==="ready"){ t.copy(pl.rest.r); d.copy(pl.rest.d); } else { const p=POSES[n]; t.set(...p.r).sub(pl.chestAt); d.set(...p.d).normalize(); } };
const _rot=(pl,k,x,y,z)=>{ const o=pl.n[k]; if(o)o.rotation.set(x*D2R,y*D2R,z*D2R); };
// per-frame pose. o: {dt, steer (-1..1), hasBall}
function animPlayer(pl,o){
  const dt=o.dt||0.016; pl.t+=dt;
  if(pl.throwT>0)pl.throwT=Math.max(0,pl.throwT-dt/0.62);
  if(pl.hitT>0)pl.hitT=Math.max(0,pl.hitT-dt/0.9);
  if(pl.cheerT>0)pl.cheerT=Math.max(0,pl.cheerT-dt/1.5);
  if(!pl.arm)return;
  const st=o.steer||0, u=1-pl.throwT, cr=Math.sin(pl.t*6.2)*(o.hasBall===false?0.2:1);
  // breathing, looking around and the cradle keep the figure alive
  let yaw=3*Math.sin(pl.t*1.7), lean=1.1*Math.sin(pl.t*1.3), roll=st*9, headPitch=0, k=0;
  _pose(pl,"ready",_top,_dir); _dir.x+=0.05*cr; _dir.z+=0.07*cr; _top.x+=0.012*cr; _top.y+=0.010*Math.sin(pl.t*1.3);
  if(pl.throwT>0){          // wind up over the stick side, snap over the top, follow through across the body
    const seg=(a,b,x)=>{ _pose(pl,a,_t2,_d2); const A=_t2.clone(),B=_d2.clone(); _pose(pl,b,_t2,_d2); _top.copy(A.lerp(_t2,x)); _dir.copy(B.lerp(_d2,x)); };
    if(u<0.30){ const e=_ease(u/0.30); seg("ready","cock",e); yaw+=-40*e; lean+=9*e; k=e; }
    else if(u<0.46){ const e=(u-0.30)/0.16; seg("cock","snap",e*e); yaw+=-40+66*e; lean+=9-19*e; k=1; }
    else if(u<0.62){ const e=(u-0.46)/0.16; seg("snap","follow",e); yaw+=26+16*e; lean+=-10-8*e; k=1; }
    else { const e=_ease((u-0.62)/0.38); seg("follow","ready",e); yaw+=42*(1-e); lean+=-18*(1-e); k=1-e; }
  }
  if(pl.hitT>0){ const h=Math.sin(pl.hitT*Math.PI); lean+=20*h; yaw+=26*Math.sin(pl.hitT*14)*h; headPitch=16*h; _top.y+=0.10*h; _dir.z+=0.3*h*Math.sin(pl.hitT*11); }
  if(pl.cheerT>0){ const c=_ease(clamp(Math.min(pl.cheerT*4,(1-pl.cheerT)*6),0,1)); _pose(pl,"cheer",_t2,_d2); _t2.y+=0.05*Math.sin(pl.t*17); _top.lerp(_t2,c); _dir.lerp(_d2,c); lean+=7*c; headPitch+=9*c; k=Math.max(k,c); }
  _rot(pl,"torso",roll*0.5,yaw*0.45,lean*0.5); _rot(pl,"chest",roll*0.5,yaw*0.55,lean*0.5);
  _rot(pl,"head",-roll*0.6,-yaw*0.7-st*16,headPitch-lean*0.6);
  holdCrosse(pl,_top,_dir,k);
  if(pl.stick)pl.stick.rotation.y=0.55*cr;                                                      // the cradle: rolling the shaft in the gloves
  if(pl.ball)pl.ball.visible=o.hasBall!==false&&!(pl.throwT>0&&u>0.42);
}
// a player standing on the ground with a stick (pick screen, the hop-out-and-swing figure), `u` plan units per metre
function buildStandingDriver(P,u,opt={}){
  const pl=buildPlayer(P,PLAYERS.indexOf(P),{hero:opt.env!==undefined}), g=new THREE.Group();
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
