'use strict';
/* ================================================================
   LAXFOO RACING — rigs, drivers and sticks
   glTF models built in Blender (tools/), with procedural fallbacks.
   VEHICLES — CC0 glTF models (Kenney Car Kit) with procedural
   accessories; fully procedural builds as fallback / for the
   one-of-a-kind open-tops.
   ================================================================ */
const ASSET_TEMPLATES={};
const PROP_TEMPLATES={};          // driverSeated / driverStanding / stick (kept in meters)
const UNITS_PER_M=11.3;           // world units per meter for metric assets
const WHEEL_TAGS=["frontLeft","frontRight","backLeft","backRight"];
// detail texture per glTF material name (models are UV box-mapped at 1 tile / metre in Blender)
const DETAIL=[
  [/^carTire/,"rubber",5,0.7],[/^rubberTrim/,"rubber",6,0.4],[/^seatCloth/,"leather",3,0.6],
  [/^canvas/,"canvas",4,0.7],[/^rim/,"alloy",2,0.35,false],[/^(paint|roof)/,"paintFlake",3,0.12,false],
  [/^jersey|^shorts|^stripe/,"fabric",7,0.5],[/^skin/,"skin",4,0.35],[/^(gloves|pads)/,"leather",5,0.6],
  [/^helmet/,"paintFlake",4,0.1,false],[/^pocket/,"leather",6,0.4],[/^net/,"fabric",10,0.4],
];
function detailMaterials(root){
  const seen=new Set();
  root.traverse(o=>{
    if(!o.isMesh||!o.material||seen.has(o.material.uuid))return;
    seen.add(o.material.uuid);
    const n=o.material.name||"";
    for(const [re,set,rep,ns,rough] of DETAIL){ if(re.test(n)){detail(o.material,set,rep,ns,rough!==false);break;} }
  });
}
function normalizeProp(scene){
  scene.traverse(o=>{ if(o.isMesh){o.castShadow=true;o.receiveShadow=true;} });
  detailMaterials(scene);
  return scene;
}
// clone an asset and give it private, recolored materials for the names in `tints`
function tintClone(template,tints){
  const c=template.clone(true);
  c.traverse(o=>{
    if(!o.isMesh||!o.material)return;
    for(const [re,color] of tints){
      if(re.test(o.material.name||"")){
        o.material=o.material.clone(); o.material.color.set(color); break;
      }
    }
  });
  return c;
}
function driverTints(p){ return [[/^jersey/,p.jersey],[/^helmet/,p.color],[/^skin/,p.skin]]; }
function normalizeVehicleModel(model){
  model.updateMatrixWorld(true);
  // re-center wheel pivots (some kit meshes are baked at the model origin)
  const seenGeo=new Set();
  for(const tag of WHEEL_TAGS){
    let node=null;
    const re=new RegExp("^wheel_"+tag);   // loader strips dots: wheel_backLeft.009 -> wheel_backLeft009
    model.traverse(o=>{if(!node&&re.test(o.name)&&(o.parent===model||o.parent.type==="Scene"||o.parent===model.parent))node=o;});
    if(!node)continue;
    const box=new THREE.Box3().setFromObject(node);
    if(box.isEmpty())continue;
    const worldC=box.getCenter(new THREE.Vector3());
    const localC=node.worldToLocal(worldC.clone());
    node.traverse(m=>{
      if(m.isMesh){
        if(seenGeo.has(m.geometry.uuid))m.geometry=m.geometry.clone();
        seenGeo.add(m.geometry.uuid);
        m.geometry.translate(-localC.x,-localC.y,-localC.z);
        m.geometry.computeBoundingSphere();
        m.geometry.computeBoundingBox();
      }
    });
    const shift=localC.clone().applyQuaternion(node.quaternion).multiply(node.scale);
    node.position.add(shift);
    node.rotation.order="YXZ";
    // the kit hubcaps share the dark plastic material — swap them to bright alloy
    node.traverse(m=>{
      if(m.isMesh&&/^_defaultMat/.test(m.material.name||""))m.material=MAT.rim;
    });
  }
  // kit vehicles face -Z; rotate to face +X, verified via the headlight material
  model.rotation.y=-Math.PI/2;
  const wrap=new THREE.Group();
  wrap.add(model);
  wrap.updateMatrixWorld(true);
  let lightBox=null;
  model.traverse(o=>{
    if(o.isMesh){
      o.castShadow=true;o.receiveShadow=true;
      if(o.material&&/^lightFront/.test(o.material.name||"")){
        lightBox=lightBox||new THREE.Box3();
        lightBox.expandByObject(o);
      }
    }
  });
  if(lightBox&&lightBox.getCenter(new THREE.Vector3()).x<0){
    model.rotation.y+=Math.PI;
    wrap.updateMatrixWorld(true);
  }
  // scale: metric models (built in Blender, meters) use a fixed units-per-meter so a
  // Willys really is shorter than a Range Rover; anything else is normalized to length 52
  let bb=new THREE.Box3().setFromObject(wrap);
  const rawLen=bb.max.x-bb.min.x;
  const metric=rawLen<8;
  const s=metric?UNITS_PER_M:52/rawLen;
  model.scale.setScalar(s);
  model.position.set(0,0,0);
  wrap.updateMatrixWorld(true);
  bb=new THREE.Box3().setFromObject(wrap);
  const c=bb.getCenter(new THREE.Vector3());
  model.position.set(-c.x,-bb.min.y,-c.z);
  wrap.updateMatrixWorld(true);
  bb=new THREE.Box3().setFromObject(wrap);
  wrap.userData.dims={h:bb.max.y,w:bb.max.z-bb.min.z};
  wrap.userData.metric=metric;
  const seat=model.getObjectByName("seat"), mount=model.getObjectByName("stickMount");
  wrap.userData.seat=seat?seat.position.clone():null;
  wrap.userData.stickMount=mount?mount.position.clone():null;
  if(seat)seat.visible=false; if(mount)mount.visible=false;
  wrap.userData.model=model;
  // shared material prep (paint is cloned per instance later)
  model.traverse(o=>{
    if(!o.isMesh||!o.material)return;
    const n=o.material.name||"";
    if(/^window/.test(n)){
      o.material.transparent=true;o.material.opacity=0.5;
      o.material.color.set(0x2a3c4e);o.material.metalness=0.7;o.material.roughness=0.12;
      o.castShadow=false;
    } else if(/^lightFront/.test(n)){
      o.material.emissive=new THREE.Color(0xfff3d0);o.material.emissiveIntensity=0.8;
    } else if(/^lightBack/.test(n)){
      o.material.emissive=new THREE.Color(0xd32f2f);o.material.emissiveIntensity=0.7;
    } else if(/^carTire/.test(n)){
      o.material.roughness=0.95;o.material.color.set(0x16181c);
    }
  });
  detailMaterials(model);
  return wrap;
}
// model loading, tracked so the loading screen can show real progress
const ASSETS={total:0,done:0,ready:false,cbs:[]};
function onAssetsReady(fn){ if(ASSETS.ready)fn(); else ASSETS.cbs.push(fn); }
(function loadVehicleAssets(){
  const finish=()=>{ if(ASSETS.ready)return; ASSETS.ready=true; for(const f of ASSETS.cbs.splice(0)){ try{f();}catch(e){console.warn(e);} } };
  if(!window.LAXFOO_MODELS||!window.GLTFLoader){ setTimeout(finish,0); return; }
  const loader=new GLTFLoader(), entries=Object.entries(window.LAXFOO_MODELS);
  ASSETS.total=entries.length;
  const one=()=>{ if(++ASSETS.done>=ASSETS.total)finish(); };
  for(const [key,uri] of entries){
    loader.load(uri,gltf=>{
      try{
        if(/^(driver|stick)/.test(key))PROP_TEMPLATES[key]=normalizeProp(gltf.scene);
        else ASSET_TEMPLATES[key]=normalizeVehicleModel(gltf.scene);
      }catch(e){ console.warn("asset failed:",key,e); }
      one();
    },undefined,err=>{ console.warn("asset load error:",key,err); one(); });
  }
  setTimeout(finish,20000);       // never leave the loading screen stuck
})();
function buildVehicleFromAsset(def,playerDef){
  const T=ASSET_TEMPLATES[def.asset];
  if(!T)return null;
  const g=new THREE.Group();
  const body=new THREE.Group(); g.add(body);
  const wrapClone=T.clone(true);
  body.add(wrapClone);
  const model=wrapClone.children[0];
  const wheels=[];
  wrapClone.traverse(o=>{
    if(o.isMesh&&o.material){
      const n=o.material.name||"";
      if(/^paint/.test(n)){o.material=o.material.clone();o.material.color.set(def.body);o.material.metalness=0.55;o.material.roughness=0.3;}
      else if(/^roof/.test(n)&&def.roof){o.material=o.material.clone();o.material.color.set(def.roof);}
    }
    for(const tag of WHEEL_TAGS){
      if(new RegExp("^wheel_"+tag).test(o.name)&&o.parent===model){
        wheels.push({front:tag.startsWith("front"),
          spin:r=>{o.rotation.x-=r;},
          steer:v=>{o.rotation.y=-v;}});
        break;
      }
    }
    if(o.name==="wheel_back"&&!def.spare)o.visible=false;
  });
  const D=T.userData.dims;
  if(!T.userData.metric){
    // generic (non-Blender) asset: bolt on procedural accessories
    if(def.rack){
      body.add(box(18,1.5,2,MAT.metal(0x788088),-5,D.h+0.8,6.5));
      body.add(box(18,1.5,2,MAT.metal(0x788088),-5,D.h+0.8,-6.5));
    }
    if(def.snorkel){
      body.add(box(2,12,2,MAT.matte(0x23272c),9,D.h-9,D.w/2-0.6));
    }
  }
  // driver + crosse: Blender props placed at the rig's seat / stickMount markers (meters, inside the model)
  const seatP=T.userData.seat, mountP=T.userData.stickMount;
  if(PROP_TEMPLATES.driverSeated&&seatP){
    const d=tintClone(PROP_TEMPLATES.driverSeated,driverTints(playerDef));
    d.position.set(seatP.x,seatP.y-0.55,seatP.z);
    model.add(d);
  } else {
    const driver=buildFigure(playerDef,{seated:true});
    driver.position.set(0,D.h*0.30,-4.5); driver.scale.setScalar(0.92);
    body.add(driver);
  }
  if(PROP_TEMPLATES.stick&&mountP){
    const st=tintClone(PROP_TEMPLATES.stick,[[/^pocket/,playerDef.color]]);
    st.position.copy(mountP);
    st.rotation.order="YXZ"; st.rotation.set(-Math.PI/2+0.22,-0.38,0);
    model.add(st);
  } else {
    const stick=buildStick(playerDef);
    stick.position.set(2,D.h*0.60,D.w/2-1.5);
    stick.rotation.set(-0.28,0.42,-0.12);
    body.add(stick);
  }
  return {group:g,body,wheels};
}
function buildWheel(r){
  const g=new THREE.Group();
  const tireGeo=new THREE.CylinderGeometry(r,r,4.8,20); tireGeo.rotateX(Math.PI/2);
  const tire=new THREE.Mesh(tireGeo,MAT.tire); tire.castShadow=true;
  const rimGeo=new THREE.CylinderGeometry(r*0.55,r*0.55,5.2,14); rimGeo.rotateX(Math.PI/2);
  const rim=new THREE.Mesh(rimGeo,MAT.rim);
  const hubGeo=new THREE.CylinderGeometry(r*0.18,r*0.18,5.6,10); hubGeo.rotateX(Math.PI/2);
  const hub=new THREE.Mesh(hubGeo,MAT.metal(0x333a40));
  const spin=new THREE.Group(); spin.add(tire,rim,hub);
  for(let i=0;i<5;i++){
    const sp=box(r*0.42,1.6,1.2,MAT.rim,r*0.28,0,0);
    const holder=new THREE.Group(); holder.rotation.z=i/5*TAU; holder.add(sp);
    spin.add(holder);
  }
  g.add(spin);
  return {group:g,spin};
}
function buildVehicle(def,playerDef){
  if(def.asset){
    const fromAsset=buildVehicleFromAsset(def,playerDef);
    if(fromAsset)return fromAsset;
  }
  const g=new THREE.Group();
  const body=new THREE.Group(); g.add(body);      // gets cosmetic roll/pitch
  const paint=MAT.paint(def.body);
  const trim=MAT.matte(0x23272c);
  const wheelR=7.4;

  // wheels
  const wheels=[];
  [[16.5,13.4],[16.5,-13.4],[-15.5,13.4],[-15.5,-13.4]].forEach(([wx,wz],i)=>{
    const w=buildWheel(wheelR);
    w.group.position.set(wx,wheelR,wz);
    g.add(w.group);
    wheels.push({front:i<2,
      spin:r=>{w.spin.rotation.z-=r;},
      steer:v=>{w.group.rotation.y=-v;}});
  });

  // main tub
  body.add(box(46,9.5,25,paint,0,12,0));
  body.add(box(47,3.5,26,trim,0,7.6,0));                       // rocker/chassis line
  // fender flares
  [[16.5,13.8],[16.5,-13.8],[-15.5,13.8],[-15.5,-13.8]].forEach(([fx,fz])=>{
    body.add(box(11,3.4,3.4,MAT.matte(0x1d2126),fx,15.2,fz));
  });
  // hood
  body.add(box(15,4,23,paint,14.8,18.6,0));
  // bull bar + bumpers
  body.add(box(2.6,4.5,26,MAT.metal(0x9aa2aa),23.6,9.5,0));
  body.add(box(2.6,4.5,26,MAT.metal(0x9aa2aa),-23.6,9.5,0));
  // grille + lights
  body.add(box(1.6,5.5,20,def.jeepGrille?MAT.matte(0x30363c):trim,23.2,14.5,0));
  if(def.jeepGrille)for(let i=0;i<5;i++)body.add(box(1.2,4.2,1.6,trim,23.9,14.5,-6+i*3));
  const lightM=MAT.emis(0xfff3d0,0.9);
  if(def.round){
    const hlGeo=new THREE.CylinderGeometry(2.2,2.2,1.6,12); hlGeo.rotateZ(Math.PI/2);
    const hl1=new THREE.Mesh(hlGeo,lightM); hl1.position.set(23.9,15,8.2); body.add(hl1);
    const hl2=new THREE.Mesh(hlGeo,lightM); hl2.position.set(23.9,15,-8.2); body.add(hl2);
  } else {
    body.add(box(1.2,2.6,6,lightM,23.9,15.4,8.5));
    body.add(box(1.2,2.6,6,lightM,23.9,15.4,-8.5));
  }
  const tailM=MAT.emis(0xd32f2f,0.8);
  body.add(box(1.2,3.4,3.4,tailM,-23.8,14.6,10));
  body.add(box(1.2,3.4,3.4,tailM,-23.8,14.6,-10));

  const glass=MAT.glass();
  const roofM=def.roof?MAT.paint(def.roof):null;
  if(def.cab==="closed"||def.cab==="half"){
    const cabL=def.cab==="half"?16:27, cabX=def.cab==="half"?3:-5;
    // pillars
    const px=[cabX+cabL/2-1.4,cabX-cabL/2+1.4];
    for(const zx of px)for(const zz of [10.4,-10.4])
      body.add(box(2.2,10,2.2,paint,zx,22.5,zz));
    // glasshouse
    body.add(box(cabL-1,8.4,21.6,glass,cabX,23,0,false));
    // roof
    body.add(box(cabL+1,2.2,23,roofM||paint,cabX,28.4,0));
    if(def.rack){
      body.add(box(cabL-4,1.6,2,MAT.metal(0x788088),cabX,30.4,8));
      body.add(box(cabL-4,1.6,2,MAT.metal(0x788088),cabX,30.4,-8));
    }
    if(def.cab==="half"){
      body.add(box(2,5,25,paint,-9,19,0));                   // bed front rail
      body.add(box(28,4.5,2,paint,-9-14+14,18.7,11.5));
      body.add(box(28,4.5,2,paint,-9-14+14,18.7,-11.5));
    }
  } else {
    // open tops: windshield + roll bar
    const ws=new THREE.Group();
    ws.position.set(7.5,21.5,0); ws.rotation.z=-0.18;
    ws.add(box(1.4,8.6,22,paint,0,0,0));
    ws.add(box(0.8,6.6,19,glass,0.4,0,0,false));
    body.add(ws);
    body.add(box(2.4,10.5,2.4,MAT.matte(0x2f353b),-4,22,10));
    body.add(box(2.4,10.5,2.4,MAT.matte(0x2f353b),-4,22,-10));
    body.add(box(2.4,2.4,22,MAT.matte(0x2f353b),-4,27.5,0));
    if(def.cab==="soft"){
      // folded tan canvas at rear
      const can=MAT.matte(0xc9a76e);
      body.add(box(9,4.6,21,can,-17.5,19.6,0));
      body.add(box(9,1.6,21,MAT.matte(0xb8945c),-17.5,22,0));
      body.add(box(9,1.2,21,MAT.matte(0xd6b57e),-17.5,17.4,0));
    } else {
      body.add(box(10,2.5,20,MAT.matte(0x3a3f45),-17.5,17.8,0)); // tonneau
    }
  }
  if(def.snorkel){
    body.add(box(2,12,2,trim,10,22,12.4));
    body.add(box(4,2,2,trim,12,28,12.4));
  }
  // mirrors
  body.add(box(1,2.6,1.8,trim,9,20.5,13.2));
  body.add(box(1,2.6,1.8,trim,9,20.5,-13.2));
  // spare on the tailgate
  if(def.spare){
    const spGeo=new THREE.CylinderGeometry(5.6,5.6,3.4,16); spGeo.rotateZ(Math.PI/2);
    const sp=new THREE.Mesh(spGeo,MAT.tire); sp.position.set(-24.8,15.5,0); sp.castShadow=true;
    body.add(sp);
    const spr=new THREE.CylinderGeometry(3.1,3.1,3.8,12); spr.rotateZ(Math.PI/2);
    const sprm=new THREE.Mesh(spr,MAT.rim); sprm.position.set(-24.8,15.5,0); body.add(sprm);
  }
  // antenna + exhaust
  body.add(cyl(0.35,0.35,10,MAT.metal(0x222222),18,24,-11.5,6));
  const exGeo=new THREE.CylinderGeometry(1.1,1.1,4,8); exGeo.rotateZ(Math.PI/2);
  const ex=new THREE.Mesh(exGeo,MAT.metal(0x555e66)); ex.position.set(-23.5,6.5,8); body.add(ex);

  // seat + driver, actually down in the tub
  body.add(box(7,6,8,MAT.matte(0x2c3237),-6,17,-6));
  const driver=buildFigure(playerDef,{seated:true});
  driver.position.set(-2,11.5,-6);
  driver.scale.setScalar(1.05);
  body.add(driver);
  // crosse held out the passenger side, pocket forward like a jousting lance
  const stick=buildStick(playerDef);
  stick.position.set(2,19,9.5);
  stick.rotation.set(-0.28,0.42,-0.12);
  body.add(stick);

  return {group:g,body,wheels,stick};
}
function stickHead(color){
  const headG=new THREE.Group();
  const rim=new THREE.Mesh(new THREE.TorusGeometry(4.2,0.55,8,20),MAT.paint(color));
  rim.scale.set(1,1.28,1); headG.add(rim);
  const net=new THREE.Mesh(new THREE.CircleGeometry(3.9,16),
    new THREE.MeshStandardMaterial({map:TEX.net,transparent:true,side:THREE.DoubleSide,roughness:.9}));
  net.scale.set(1,1.28,1); headG.add(net);
  return headG;
}
function buildStick(playerDef,upright){
  const g=new THREE.Group();
  if(upright){
    g.add(cyl(0.8,0.8,34,MAT.metal(0xb8bec6),0,17,0,10));
    const h=stickHead(playerDef.color);
    h.position.set(0.8,38.5,0); h.rotation.z=-0.18;
    g.add(h);
    return g;
  }
  const shaft=cyl(0.8,0.8,26,MAT.metal(0xb8bec6),0,0,0,10);
  shaft.rotation.z=Math.PI/2-0.35; shaft.position.set(6,0,0);
  g.add(shaft);
  const headG=stickHead(playerDef.color);
  headG.position.set(17.5,4.2,0);
  headG.rotation.z=-0.35; g.add(headG);
  return g;
}
function buildFigure(p,{seated}){
  const g=new THREE.Group();
  const skin=MAT.matte(p.skin), jersey=MAT.matte(p.jersey);
  // torso + shoulder pads
  const torso=new THREE.Mesh(new THREE.CapsuleGeometry(3.4,4.5,6,12),jersey);
  torso.position.y=8; torso.castShadow=true; g.add(torso);
  g.add(box(8.6,2.8,7.2,jersey,0,11.4,0));
  // number patch on the chest (figure faces +X)
  const num=new THREE.Mesh(new THREE.PlaneGeometry(3.2,3.6),MAT.matte(0xffffff));
  num.position.set(3.5,8.6,0); num.rotation.y=Math.PI/2; g.add(num);
  // arms
  const armL=new THREE.Mesh(new THREE.CapsuleGeometry(1.25,5,4,8),jersey);
  armL.position.set(2,9.5,4.3); armL.rotation.x=seated?-1.0:-0.3; armL.castShadow=true; g.add(armL);
  const armR=new THREE.Mesh(new THREE.CapsuleGeometry(1.25,5,4,8),jersey);
  armR.position.set(2,9.5,-4.3); armR.rotation.x=seated?1.0:0.3; armR.castShadow=true; g.add(armR);
  g.add(sph(1.5,MAT.matte(0x30353b),3.4,7.6,4.9,10));  // gloves
  g.add(sph(1.5,MAT.matte(0x30353b),3.4,7.6,-4.9,10));
  // head + helmet + facemask
  g.add(sph(2.6,skin,0,15,0,14));
  const helmet=sph(3.15,MAT.paint(p.color),0,15.7,0,16);
  helmet.scale.set(1.12,0.95,1.05); g.add(helmet);
  g.add(box(3,0.9,5.6,MAT.paint(0xffffff),1.4,17.6,0));       // stripe/brim
  const maskM=MAT.metal(0xcfd6dd);
  for(let i=0;i<3;i++){
    const bar=new THREE.Mesh(new THREE.TorusGeometry(2.5-i*0.25,0.22,6,14,Math.PI),maskM);
    bar.position.set(2.1,14.4-i*0.4,0);
    bar.rotation.set(Math.PI/2,0,-0.5);
    g.add(bar);
  }
  if(!seated){
    const shorts=MAT.matte(0x2b3138);
    g.add(box(6.4,3.6,5.4,shorts,0,3.6,0));
    const legL=new THREE.Mesh(new THREE.CapsuleGeometry(1.35,4.6,4,8),skin);
    legL.position.set(0,-0.5,1.8); legL.castShadow=true; g.add(legL);
    const legR=legL.clone(); legR.position.z=-1.8; g.add(legR);
    g.add(box(3.4,1.5,2.2,MAT.matte(0xf0f0ec),0.6,-3.4,1.8));
    g.add(box(3.4,1.5,2.2,MAT.matte(0xf0f0ec),0.6,-3.4,-1.8));
  }
  return g;
}
// a standing crosse-player holding their stick (menus, the park-and-swing power-up, the podium)
function buildStandingDriver(P,unitsPerM){
  const g=new THREE.Group();
  if(PROP_TEMPLATES.driverStanding){
    const fig=tintClone(PROP_TEMPLATES.driverStanding,driverTints(P)); fig.scale.setScalar(unitsPerM); g.add(fig);
    if(PROP_TEMPLATES.stick){
      const st=tintClone(PROP_TEMPLATES.stick,[[/^pocket/,P.color]]);
      st.scale.setScalar(unitsPerM); st.position.set(-0.30*unitsPerM,0,0.16*unitsPerM); st.rotation.z=0.12; g.add(st); g.userData.stick=st;
    }
  } else {
    const k=unitsPerM/12.5, fig=buildFigure(P,{seated:false});
    fig.position.y=4*k; fig.scale.setScalar(k);
    const st=buildStick(P,true); st.position.set(3.4,-4.6,5.2); st.scale.setScalar(0.62); fig.add(st); g.add(fig); g.userData.stick=st;
  }
  return g;
}
function ballMesh(r,ground){
  const m=new THREE.Mesh(GEO("ball|"+Math.round(r*4),()=>new THREE.SphereGeometry(r,16,12)),
    M(ground?0xffd23f:0xff8a1f,0.4,0,{emissive:ground?0xffb300:0xff5a00,emissiveIntensity:0.25}));
  m.castShadow=true;
  return m;
}
