'use strict';
/* ================================================================
   LAXFOO RACING — renderer
   Physically based: a real photographed sky lights the yard, a real
   photographed room lights the rigs indoors, Cycles-baked lightmaps
   light the house, and the sun is one real-time shadow-casting light.
   Filmic (ACES) output with exposure that adapts indoors/outdoors.
   ================================================================ */

/* ---------------- SHADER PATCHES ---------------- */
// Lightmaps are stored cube-root encoded (8 bits go a long way that way), and a lightmapped surface
// already has its sky light baked in, so it must not also get diffuse light from the environment map.
(function patchLightmaps(){
  const C=THREE.ShaderChunk, a="vec3 lightMapIrradiance = lightMapTexel.rgb * lightMapIntensity;",
        b="#if defined( USE_ENVMAP ) && defined( STANDARD ) && defined( ENVMAP_TYPE_CUBE_UV )";
  const s=C.lights_fragment_maps;
  if(s.includes(a)&&s.includes(b))
    C.lights_fragment_maps=s.replace(a,"vec3 lightMapIrradiance = lightMapTexel.rgb * lightMapTexel.rgb * lightMapTexel.rgb * lightMapIntensity;")
                            .replace(b,b+" && ! defined( USE_LIGHTMAP )");
  else console.warn("lightmap shader patch did not apply");
})();
// The sun is the one real-time light. Two things keep it honest:
//  * baked surfaces carry a "can I see the sun?" mask from the same Cycles bake, so sunlight never leaks
//    into a room, however far away it is and whatever the shadow map covers (USE_SUNMASK);
//  * everything else says what it gets where the shadow map does not reach: nothing (indoor furniture),
//    everything (the yard), or a per-rig value that follows it through the doors (SUN_OUTSIDE / USE_SUNOUT).
(function patchSun(){
  const C=THREE.ShaderChunk;
  // optional large-scale colour variation (mown stripes, worn patches) laid over a tiling surface, addressed like the floor lightmap
  C.map_pars_fragment+="\n#ifdef USE_MACRO\n\tuniform sampler2D macroMap;\n#endif\n";
  C.map_fragment+="\n#ifdef USE_MACRO\n\tdiffuseColor.rgb *= texture2D( macroMap, vLightMapUv ).rgb * 2.0;\n#endif\n";
  C.lightmap_pars_fragment+="\n#ifdef USE_SUNMASK\n\tuniform sampler2D sunMask;\n#endif\n";
  const a="getDirectionalLightInfo( directionalLight, geometry, directLight );";
  const add=a+`
		#ifdef USE_SUNMASK
		directLight.color *= texture2D( sunMask, vLightMapUv ).g;
		#endif
		#if ! ( defined( USE_SHADOWMAP ) && ( UNROLLED_LOOP_INDEX < NUM_DIR_LIGHT_SHADOWS ) )
		directLight.color *= SUN_OUTSIDE;
		#endif`;
  const g="float getShadow( sampler2D shadowMap, vec2 shadowMapSize, float shadowBias, float shadowRadius, vec4 shadowCoord ) {\n\t\tfloat shadow = 1.0;";
  if(C.lights_fragment_begin.includes(a)&&C.shadowmap_pars_fragment.includes(g)){
    C.lights_fragment_begin=C.lights_fragment_begin.replace(a,add);
    C.shadowmap_pars_fragment="#ifdef USE_SUNOUT\n\tuniform float sunOut;\n#endif\n#ifndef SUN_OUTSIDE\n\t#define SUN_OUTSIDE 1.0\n#endif\n"+
      C.shadowmap_pars_fragment.replace(g,g.replace("float shadow = 1.0;","float shadow = SUN_OUTSIDE;"));
  } else console.warn("sun shader patch did not apply");
})();

/* ---------------- ASSET QUEUE ---------------- */
// every module queues its downloads/decodes here; game.js starts the queue and waits for it.
const ASSETS={total:0,done:0,ready:false,cbs:[],tasks:[],failed:[]};
function onAssetsReady(fn){ if(ASSETS.ready)fn(); else ASSETS.cbs.push(fn); }
function assetTask(label,promise){
  ASSETS.total++;
  const p=Promise.resolve(promise).catch(e=>{ console.warn("asset failed:",label,e&&e.message||e); ASSETS.failed.push(label); return null; }).then(v=>{ ASSETS.done++; return v; });
  ASSETS.tasks.push(p); return p;
}
function assetsGo(){
  const finish=()=>{ if(ASSETS.ready)return; ASSETS.ready=true; for(const f of ASSETS.cbs.splice(0)){ try{f();}catch(e){console.error(e);} } };
  Promise.all(ASSETS.tasks).then(finish); setTimeout(finish,60000);       // never leave the loading screen stuck
}
const _texLoader=new THREE.TextureLoader();
function loadTex(uri,{srgb=false,repeat=true,flipY=true,mips=true}={}){
  return new Promise((res,rej)=>_texLoader.load(uri,t=>{
    t.colorSpace=srgb?THREE.SRGBColorSpace:THREE.NoColorSpace; t.flipY=flipY;
    if(repeat)t.wrapS=t.wrapT=THREE.RepeatWrapping;
    if(!mips){ t.generateMipmaps=false; t.minFilter=THREE.LinearFilter; }
    t.anisotropy=ANISO; t.needsUpdate=true; res(t);
  },undefined,rej));
}
const _gltfLoader=window.GLTFLoader?new GLTFLoader():null;
function loadGLB(uri){ return new Promise((res,rej)=>_gltfLoader?_gltfLoader.load(uri,g=>res(g.scene),undefined,rej):rej(new Error("no GLTFLoader"))); }
function loadHDR(uri){ return new Promise((res,rej)=>new RGBELoader().load(uri,res,undefined,rej)); }

/* ---------------- RENDERER ---------------- */
const HIFI=!FAST&&!MOBILE&&!!window.POST;       // desktop tier: MSAA HDR buffer + bloom + film pass, 4K shadows
const LOWFX=FAST||MOBILE;                       // skip normal maps on props, lighter shadows
const canvas=$("game");
const renderer=new THREE.WebGLRenderer({canvas,antialias:!HIFI&&!FAST,powerPreference:"high-performance"});
const RES=(()=>{ const top=Math.min(devicePixelRatio||1,2), cur=FAST?0.6:MOBILE?Math.min(top,1.5):top; return {cur,max:FAST?cur:top,min:FAST?cur:MOBILE?0.9:Math.max(0.7,top*0.5),cap:9,sum:0,n:0,bad:0,good:0,lock:FAST}; })();
renderer.setPixelRatio(RES.cur);
renderer.setSize(innerWidth,innerHeight);
renderer.shadowMap.enabled=!FAST;
renderer.shadowMap.type=THREE.PCFSoftShadowMap;
renderer.outputColorSpace=THREE.SRGBColorSpace;
renderer.toneMapping=HIFI?THREE.NoToneMapping:THREE.ACESFilmicToneMapping;      // the desktop tier grades in its film pass instead (doing both would crush the picture)
renderer.useLegacyLights=false;                 // lights in physical units: the sun's intensity is its irradiance
const ANISO=FAST?1:Math.min(MOBILE?4:8,renderer.capabilities.getMaxAnisotropy());
// exposure: the yard is ~8x brighter than the rooms, so the "camera" adapts like a real one
const EXPO={cur:0.7,target:0.7,yard:0.7,room:3.0};
renderer.toneMappingExposure=EXPO.cur;

const scene=new THREE.Scene();
const camera=new THREE.PerspectiveCamera(56,innerWidth/innerHeight,5,26000);
camera.position.set(1600,900,2500);
const camLook=new THREE.Vector3(1600,0,1150);
camera.lookAt(camLook);

/* ---------------- SKY, SUN, IMAGE-BASED LIGHT ---------------- */
const HOUSE=(window.LAXFOO_HOUSE||{});
const HINFO=HOUSE.info||{sun:{dir:[0.3522,0.9001,0.2563],E:[4.77,4.88,5.21]},ceil:305,sReal:113,rooms:{},zones:[],lamps:{},props:[],lmA:{x0:-260,y0:-180,w:3720,h:2660},lmMax:1.5,lmGamma:3,pool:[2130,930,2460,1180]};
const SUN_DIR=new THREE.Vector3().fromArray(HINFO.sun.dir).normalize();
const SUN_E=Math.max(...HINFO.sun.E);
const sun=new THREE.DirectionalLight(new THREE.Color(HINFO.sun.E[0]/SUN_E,HINFO.sun.E[1]/SUN_E,HINFO.sun.E[2]/SUN_E),SUN_E);
const SHADOW_RES=MOBILE?2048:(HIFI?4096:2048), SHADOW_HALF=MOBILE?520:640;      // tight: baked masks cover everything beyond it
if(!FAST){
  sun.castShadow=true; sun.shadow.mapSize.set(SHADOW_RES,SHADOW_RES);
  const c=sun.shadow.camera; c.left=-SHADOW_HALF;c.right=SHADOW_HALF;c.top=SHADOW_HALF;c.bottom=-SHADOW_HALF;c.near=100;c.far=3600;
  sun.shadow.bias=-0.0006; sun.shadow.normalBias=1.6; sun.shadow.radius=2.2;
}
scene.add(sun); scene.add(sun.target);
function placeSun(x,z){
  // snap to shadow texels so the shadow edges do not shimmer as the camera moves
  const step=SHADOW_HALF*2/SHADOW_RES*4; x=Math.round(x/step)*step; z=Math.round(z/step)*step;
  sun.target.position.set(x,0,z); sun.position.set(x+SUN_DIR.x*1900,SUN_DIR.y*1900,z+SUN_DIR.z*1900); sun.target.updateMatrixWorld();
}
placeSun(1600,1150);

const ENV={out:null,room:null,avgOut:0.18,avgRoom:0.5};       // prefiltered radiance maps (the yard sky, a daylit room) and their mean brightness
if(HINFO.sun.skyE)ENV.avgOut=(HINFO.sun.skyE[0]+HINFO.sun.skyE[1]+HINFO.sun.skyE[2])/3/Math.PI;
// mean radiance of an equirect HDR as a floor would see it (cosine-weighted upper hemisphere)
function hdrMean(t){
  const im=t.image, d=im.data, w=im.width, h=im.height, half=t.type===THREE.HalfFloatType, f=half?THREE.DataUtils.fromHalfFloat:(v=>v);
  let sum=0, wt=0;
  for(let y=0;y<h/2;y+=4){
    const el=(0.5-(y+0.5)/h)*Math.PI, k=Math.cos(el)*Math.sin(el);        // solid angle x cosine
    for(let x=0;x<w;x+=4){ const i=(y*w+x)*4; sum+=(Math.min(f(d[i]),40)+Math.min(f(d[i+1]),40)+Math.min(f(d[i+2]),40))/3*k; wt+=k; }
  }
  return wt?sum/wt:0.5;
}
const SKYSRC=window.LAXFOO_SKY||{};
const skyDome=new THREE.Mesh(new THREE.SphereGeometry(16000,48,24),new THREE.ShaderMaterial({
  side:THREE.BackSide,depthWrite:false,fog:false,
  uniforms:{map:{value:null},keep:{value:SKYSRC.backdropKeep||0.62},gain:{value:1}},
  vertexShader:`varying vec3 vDir; void main(){ vDir=normalize(position); gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); gl_Position.z=gl_Position.w*0.99999; }`,
  fragmentShader:`uniform sampler2D map; uniform float keep,gain; varying vec3 vDir;
    void main(){
      vec3 d=normalize(vDir);
      float u=atan(d.z,d.x)*0.15915494+0.5, v=asin(clamp(d.y,-1.0,1.0))*0.31830989+0.5;
      float t=clamp((1.0-v)/keep,0.0,0.999);
      vec3 c=pow(texture2D(map,vec2(u,1.0-t)).rgb,vec3(2.2)); c=c/max(1.0-c,vec3(0.012));      // undo the Reinhard + gamma packing
      gl_FragColor=vec4(c*gain,1.0);
      #include <tonemapping_fragment>
      #include <encodings_fragment>
    }`}));
skyDome.frustumCulled=false; skyDome.renderOrder=-10; scene.add(skyDome);
scene.background=new THREE.Color(0x9db9d6);
(function loadSky(){
  const pm=new THREE.PMREMGenerator(renderer);
  if(SKYSRC.env)assetTask("sky light",loadHDR(SKYSRC.env).then(t=>{ t.mapping=THREE.EquirectangularReflectionMapping; ENV.out=pm.fromEquirectangular(t).texture; t.dispose(); scene.environment=ENV.out; }));
  if(SKYSRC.room)assetTask("room light",loadHDR(SKYSRC.room).then(t=>{ try{ ENV.avgRoom=hdrMean(t)||0.5; }catch(e){ console.warn(e); } t.mapping=THREE.EquirectangularReflectionMapping; ENV.room=pm.fromEquirectangular(t).texture; ENV.srcRoom=t; }));
  if(SKYSRC.backdrop)assetTask("backdrop",loadTex(SKYSRC.backdrop,{repeat:false}).then(t=>{ t.wrapS=THREE.RepeatWrapping; t.minFilter=THREE.LinearFilter; t.generateMipmaps=false; t.needsUpdate=true; skyDome.material.uniforms.map.value=t; }));
})();

/* ---------------- LIGHTMAPS ---------------- */
const LM_GAIN=1.22;                              // a little extra bounce and sky fill, the way a camera's shadow recovery reads a sunny day
const LM={A:null,B:null,C:null,sunA:null,sunB:null,sunC:null,int:Math.PI*(HINFO.lmMax||1.5)*LM_GAIN,probe:null,sunProbe:null};
const BLACK_TEX=new THREE.DataTexture(new Uint8Array([0,0,0,255]),1,1); BLACK_TEX.needsUpdate=true;
const WHITE_TEX=new THREE.DataTexture(new Uint8Array([255,255,255,255]),1,1); WHITE_TEX.needsUpdate=true;
(function loadLightmaps(){
  const cpu=t=>{ const im=t.image, c=document.createElement("canvas"); c.width=im.width; c.height=im.height;
    const g=c.getContext("2d",{willReadFrequently:true}); g.drawImage(im,0,0); return {w:c.width,h:c.height,data:g.getImageData(0,0,c.width,c.height).data}; };
  for(const k of ["A","B","C"]){
    const uri=HOUSE["lm"+k], sm=HOUSE["sun"+k];
    if(uri)assetTask("lightmap "+k,loadTex(uri,{repeat:false,flipY:false,mips:false}).then(t=>{
      t.channel=1; t.anisotropy=1; LM[k]=t;
      if(k==="A")LM.probe=cpu(t);         // the floor map doubles as a light probe for anything that moves
    }));
    if(sm)assetTask("sun mask "+k,loadTex(sm,{repeat:false,flipY:false,mips:false}).then(t=>{
      t.channel=1; t.anisotropy=1; LM["sun"+k]=t;
      if(k==="A")LM.sunProbe=cpu(t);
    }));
  }
})();
const _lmUV=(x,z)=>{ const a=HINFO.lmA; return [clamp((x-a.x0)/a.w,0,0.9999),clamp((z-a.y0)/a.h,0,0.9999)]; };
// baked light arriving at floor point (x,z): radiance a white surface would show (same units as the sky)
function probeLight(x,z,out){
  const p=LM.probe; if(!p){ if(out)out.setScalar(0.25); return 0.25; }
  const [u,v]=_lmUV(x,z), i=(Math.floor(v*p.h)*p.w+Math.floor(u*p.w))*4, d=p.data, k=(HINFO.lmMax||1.5)*LM_GAIN;
  const r=(d[i]/255)**3*k, g=(d[i+1]/255)**3*k, b=(d[i+2]/255)**3*k;
  if(out)out.set(r,g,b);
  return (r+g+b)/3;
}
// can floor point (x,z) see the sun? 0..1 from the baked mask
function probeSun(x,z){
  const p=LM.sunProbe; if(!p)return roomAt(x,z)?0:1;
  const [u,v]=_lmUV(x,z); return p.data[(Math.floor(v*p.h)*p.w+Math.floor(u*p.w))*4+1]/255;
}
// the light level around a spot (its own footprint is dark in the bake, so look at a ring around it)
function probeAround(x,z,rad){
  const v=[]; let sun=0;
  for(let i=0;i<10;i++){ const a=i/10*TAU; v.push(probeLight(x+Math.cos(a)*rad,z+Math.sin(a)*rad)); sun+=probeSun(x+Math.cos(a)*rad,z+Math.sin(a)*rad)/10; }
  v.sort((a,b)=>a-b); return {L:v[7],sun};
}
// light a material with the bake: lightmap k ("A" floor, "B" walls, "C" ceilings) + its sun mask
function baked(m,k){
  if(!LM[k])return m;
  m.lightMap=LM[k]; m.lightMapIntensity=LM.int;
  const mask=LM["sun"+k]||(k!=="C"&&!HOUSE.sunA?WHITE_TEX:BLACK_TEX);      // ceilings never see the sun; no masks at all = old bake
  m.defines=Object.assign(m.defines||{},{USE_SUNMASK:""});
  const macro=m.userData.macro||null; if(macro)m.defines.USE_MACRO="";
  m.onBeforeCompile=sh=>{ sh.uniforms.sunMask={value:mask}; if(macro)sh.uniforms.macroMap={value:macro}; };
  m.customProgramCacheKey=()=>"sunmask";
  return m;
}
// what the sun gives a material where the shadow map does not reach: a number, or a {value} it shares with others
function sunOutside(m,v){
  if(typeof v==="number")m.defines=Object.assign(m.defines||{},{SUN_OUTSIDE:v.toFixed(3)});
  else { m.defines=Object.assign(m.defines||{},{USE_SUNOUT:"",SUN_OUTSIDE:"sunOut"}); m.onBeforeCompile=sh=>{ sh.uniforms.sunOut=v; }; m.customProgramCacheKey=()=>"sunout"; }
  return m;
}
// image-based light for something standing at a spot with baked light level L: the room panorama indoors, the sky outdoors
function envFor(m,indoor,L,k=1){
  m.envMap=indoor?(ENV.room||ENV.out):ENV.out;
  m.envMapIntensity=clamp(L/(indoor?ENV.avgRoom:ENV.avgOut),0.08,2.2)*k;
  return m;
}
// which room a plan point is in (null = the yard)
const ROOM_LIST=Object.entries(HINFO.rooms||{}).map(([name,r])=>({name,x0:r.rect[0],y0:r.rect[1],x1:r.rect[2],y1:r.rect[3]}));
function roomAt(x,z){ for(const r of ROOM_LIST)if(x>=r.x0&&x<r.x1&&z>=r.y0&&z<r.y1)return r.name; return null; }

/* ---------------- POST: HDR buffer -> bloom -> film ---------------- */
let composer=null, bloomPass=null, filmPass=null;
const FilmShader={
  uniforms:{tDiffuse:{value:null},exposure:{value:1},time:{value:0},grain:{value:0.016},vig:{value:0.15}},
  vertexShader:`varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`,
  fragmentShader:`uniform sampler2D tDiffuse; uniform float exposure,time,grain,vig; varying vec2 vUv;
    vec3 filmFit(vec3 v){ vec3 a=v*(v+0.0245786)-0.000090537; vec3 b=v*(0.983729*v+0.4329510)+0.238081; return a/b; }
    vec3 filmAces(vec3 c){
      const mat3 I=mat3(vec3(0.59719,0.07600,0.02840),vec3(0.35458,0.90834,0.13383),vec3(0.04823,0.01566,0.83777));
      const mat3 O=mat3(vec3(1.60475,-0.10208,-0.00327),vec3(-0.53108,1.10813,-0.07276),vec3(-0.07367,-0.00605,1.07602));
      c*=exposure/0.6; c=I*c; c=filmFit(c); c=O*c; return clamp(c,0.0,1.0);
    }
    void main(){
      vec2 q=vUv-0.5;
      vec3 c=texture2D(tDiffuse,vUv).rgb;
      c*=1.0-vig*pow(length(q)*1.35,2.4);                               // lens vignette, in linear light
      c=filmAces(c);
      c=mix(c*12.92,1.055*pow(max(c,vec3(1e-5)),vec3(1.0/2.4))-0.055,step(0.0031308,c));
      float n=fract(sin(dot(gl_FragCoord.xy+vec2(time*61.0,time*37.0),vec2(12.9898,78.233)))*43758.5453);
      c+=(n-0.5)*grain;                                                 // a breath of sensor grain hides banding
      gl_FragColor=vec4(c,1.0);
    }`};
function makeComposer(){
  if(!HIFI)return;
  const P=window.POST, pr=renderer.getPixelRatio(), w=Math.floor(innerWidth*pr), h=Math.floor(innerHeight*pr);
  const rt=new THREE.WebGLRenderTarget(w,h,{type:THREE.HalfFloatType,samples:4,stencilBuffer:true});
  composer=new P.EffectComposer(renderer,rt);
  composer.addPass(new P.RenderPass(scene,camera));
  bloomPass=new P.UnrealBloomPass(new THREE.Vector2(w/2,h/2),0.16,0.55,1.4); composer.addPass(bloomPass);
  filmPass=new P.ShaderPass(FilmShader); filmPass.material.toneMapped=false; composer.addPass(filmPass);
}
makeComposer();
let _lastT=performance.now();
function renderFrame(){
  const now=performance.now(), dt=Math.min(0.1,(now-_lastT)/1000); _lastT=now;
  EXPO.cur+= (EXPO.target-EXPO.cur)*(1-Math.exp(-dt*2.6));
  skyDome.position.copy(camera.position);
  { const inv=0.6/EXPO.cur; for(const m of UNLIT)m.color.copy(m.userData.base).multiplyScalar(m.userData.k*inv); }
  if(composer){
    filmPass.uniforms.exposure.value=EXPO.cur; filmPass.uniforms.time.value=(now/1000)%100;
    bloomPass.threshold=1.25/EXPO.cur;                    // bloom what will clip after exposure, wherever we are
    composer.render();
  } else { renderer.toneMappingExposure=EXPO.cur; renderer.render(scene,camera); }
}
/* Hold the frame rate by trading resolution: two slow seconds in a row drop it a notch, and six smooth ones win a notch
   back, but never again to a size that has already proved too heavy for this device. */
function tuneRes(ms){
  if(RES.lock||ms>250)return;                             // a tab switch or a loading hitch says nothing about speed
  RES.sum+=ms; RES.n++; if(RES.sum<1000)return;
  const avg=RES.sum/RES.n; RES.sum=RES.n=0;
  if(avg>21){ RES.good=0; if(++RES.bad>=2&&RES.cur>RES.min){ RES.bad=0; RES.cap=RES.cur; setRes(Math.max(RES.min,RES.cur*0.85)); } }
  else { RES.bad=0; if(++RES.good>=6){ RES.good=0; const up=Math.min(RES.max,RES.cur*1.17); if(up>RES.cur+0.02&&up<RES.cap-0.02)setRes(up); } }
}
function setRes(r){ RES.cur=r; renderer.setPixelRatio(r); if(composer)composer.setPixelRatio(r); onResize(); }
function onResize(){
  renderer.setSize(innerWidth,innerHeight);
  camera.aspect=innerWidth/innerHeight;
  camera.fov=camera.aspect<1?70:56;                       // portrait phones get a wider lens
  camera.updateProjectionMatrix();
  if(composer){ const pr=renderer.getPixelRatio(); composer.setSize(innerWidth,innerHeight); bloomPass.resolution.set(innerWidth*pr/2,innerHeight*pr/2); }
}
addEventListener("resize",onResize); addEventListener("orientationchange",()=>setTimeout(onResize,250));
onResize();

/* ---------------- SURFACES (scanned PBR sets) ---------------- */
const TSET={};
(function loadSurfaces(){
  const sets=(window.LAXFOO_TEX||{sets:{}}).sets;
  for(const [name,s] of Object.entries(sets)){
    TSET[name]={};
    if(s.map)assetTask("surface "+name,loadTex(s.map,{srgb:true}).then(t=>{TSET[name].map=t;}));
    if(s.normal&&!FAST)assetTask("surface "+name,loadTex(s.normal).then(t=>{TSET[name].normal=t;}));
    if(s.rough&&!FAST)assetTask("surface "+name,loadTex(s.rough).then(t=>{TSET[name].rough=t;}));
  }
})();
// repeat-clone of a loaded texture (call after assets are ready)
function texRep(t,rx,ry){ if(!t)return null; const c=t.clone(); c.repeat.set(rx,ry===undefined?rx:ry); c.needsUpdate=true; return c; }
// a material from a scanned set. o: color, rough, metal, ns (normal strength), rep ([x,y] repeat; omit when UVs are already in tiles),
// lm ("A"|"B"|"C" lightmap), room (true: light it with the room environment), vcol, side
function surf(name,o={}){
  const t=TSET[name]||{}, rp=o.rep?(Array.isArray(o.rep)?o.rep:[o.rep,o.rep]):null;
  const pick=x=>x?(rp?texRep(x,rp[0],rp[1]):x):null;
  const m=new THREE.MeshStandardMaterial({color:o.color===undefined?0xffffff:o.color,roughness:o.rough===undefined?1:o.rough,metalness:o.metal||0});
  m.map=pick(t.map); if(t.normal){ m.normalMap=pick(t.normal); m.normalScale.setScalar(o.ns===undefined?1:o.ns); }
  if(t.rough){ m.roughnessMap=pick(t.rough); }
  if(o.macro)m.userData.macro=o.macro;
  if(o.lm)baked(m,o.lm);
  if(o.room&&ENV.room){ m.envMap=ENV.room; m.envMapIntensity=o.env===undefined?0.5:o.env; } else if(o.env!==undefined)m.envMapIntensity=o.env;
  if(o.vcol)m.vertexColors=true; if(o.side)m.side=o.side;
  m.name=name; return m;
}

/* ---------------- SMALL TOOLKIT ---------------- */
function canvasTex(w,h,draw,{srgb=true}={}){
  const c=document.createElement("canvas"); c.width=w; c.height=h; draw(c.getContext("2d"),w,h);
  const t=new THREE.CanvasTexture(c); t.colorSpace=srgb?THREE.SRGBColorSpace:THREE.NoColorSpace; t.anisotropy=ANISO; return t;
}
const _mats=new Map();
function M(color,rough=0.6,metal=0,extra){
  const key=color+"|"+rough+"|"+metal+"|"+(extra?JSON.stringify(extra):"");
  let m=_mats.get(key); if(!m){ m=new THREE.MeshStandardMaterial(Object.assign({color,roughness:rough,metalness:metal},extra||{})); _mats.set(key,m); }
  return m;
}
// Unlit things (sparks, glow rings, lock-on markers) are authored in screen brightness. The scene is HDR and the
// exposure swings 4x between yard and rooms, so they are re-scaled every frame to stay where they were authored.
const UNLIT=new Set();
function unlit(m,k=1){ m.userData.base=m.color.clone(); m.userData.k=k; UNLIT.add(m); return m; }
function setUnlit(m,color,k){ if(color!==undefined&&color!==null)m.userData.base.set(color); if(k!==undefined)m.userData.k=k; }
const unlitFree=m=>{ UNLIT.delete(m); m.dispose(); };
const glow=(color,k=1.6)=>unlit(new THREE.MeshBasicMaterial({color}),k);
const _geos=new Map();
function GEO(key,make){ let g=_geos.get(key); if(!g){g=make();_geos.set(key,g);} return g; }
function mk(geo,mat,x=0,y=0,z=0){ const m=new THREE.Mesh(geo,mat); m.position.set(x,y,z); m.castShadow=true; m.receiveShadow=true; return m; }
function box(w,h,d,mat,x=0,y=0,z=0,cast=true){ const m=mk(GEO(`bx|${w}|${h}|${d}`,()=>new THREE.BoxGeometry(w,h,d)),mat,x,y,z); m.castShadow=cast; return m; }
function cyl(rt,rb,h,mat,x=0,y=0,z=0,seg=18){ return mk(GEO(`cy|${rt}|${rb}|${h}|${seg}`,()=>new THREE.CylinderGeometry(rt,rb,h,seg)),mat,x,y,z); }
function sph(r,mat,x=0,y=0,z=0,seg=20){ return mk(GEO(`sp|${r}|${seg}`,()=>new THREE.SphereGeometry(r,seg,Math.max(8,Math.round(seg*0.7)))),mat,x,y,z); }
function group(x,y,z,...kids){ const g=new THREE.Group(); g.position.set(x,y,z); for(const k of kids)if(k)g.add(k); return g; }
// soft dark blob that grounds an object on the floor (the baked light cannot know about things that move)
const BLOB_TEX=canvasTex(128,128,(c,w,h)=>{ const g=c.createRadialGradient(w/2,h/2,0,w/2,h/2,w/2); g.addColorStop(0,"rgba(0,0,0,1)"); g.addColorStop(0.45,"rgba(0,0,0,0.75)"); g.addColorStop(0.8,"rgba(0,0,0,0.18)"); g.addColorStop(1,"rgba(0,0,0,0)"); c.fillStyle=g; c.fillRect(0,0,w,h); },{srgb:false});
function blobShadow(w,d,opacity=0.5){
  const m=new THREE.Mesh(GEO("blob",()=>{const g=new THREE.PlaneGeometry(1,1);g.rotateX(-Math.PI/2);return g;}),
    new THREE.MeshBasicMaterial({map:BLOB_TEX,color:0x000000,transparent:true,opacity,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-2,polygonOffsetUnits:-2,toneMapped:false}));
  m.scale.set(w,1,d); m.renderOrder=2; return m;
}
