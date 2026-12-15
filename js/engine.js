'use strict';
/* ================================================================
   LAXFOO RACING — rendering engine
   Renderer, tone mapping, sky + image-based lighting, post-processing,
   textures, materials and the small geometry toolkit the world uses.
   ================================================================ */

// A colour-keeping filmic curve, injected as three's "Custom" tone-mapping operator so every
// material (and the post chain) shares one look: rich saturation, soft highlights, a little punch.
THREE.ShaderChunk.tonemapping_pars_fragment = THREE.ShaderChunk.tonemapping_pars_fragment.replace(
  "vec3 CustomToneMapping( vec3 color ) { return color; }",
  `vec3 CustomToneMapping( vec3 color ) {
    color *= toneMappingExposure;
    float l = dot( color, vec3( 0.2126, 0.7152, 0.0722 ) );
    color = max( mix( vec3( l ), color, 1.2 ), 0.0 );
    color = color * ( 1.0 + color / 9.0 ) / ( 1.0 + color );
    color = mix( color, color * color * ( 3.0 - 2.0 * color ), 0.25 );
    return clamp( color, 0.0, 1.0 );
  }`);

const HIFI=!FAST&&!MOBILE&&!!window.POST;       // desktop tier: MSAA + bloom post chain, 4K shadows
const canvas=$("game");
const renderer=new THREE.WebGLRenderer({canvas,antialias:!FAST,powerPreference:"high-performance"});
renderer.setPixelRatio(FAST?0.6:Math.min(devicePixelRatio,MOBILE?1.5:2));
renderer.setSize(innerWidth,innerHeight);
renderer.shadowMap.enabled=!FAST;
renderer.shadowMap.type=THREE.PCFSoftShadowMap;
renderer.outputColorSpace=THREE.SRGBColorSpace;
renderer.toneMapping=THREE.CustomToneMapping;
renderer.toneMappingExposure=1.18;
renderer.useLegacyLights=false;

// Scene-linear colour that the tone curve above turns into exactly this on-screen colour,
// so the sky and fog can be art-directed in plain hex.
function screenColor(hex){
  const tone=x=>{ x*=renderer.toneMappingExposure; x=x*(1+x/9)/(1+x); return x+(x*x*(3-2*x)-x)*0.25; };
  const inv=y=>{ let a=0,b=3/renderer.toneMappingExposure; for(let i=0;i<40;i++){const m=(a+b)/2; if(tone(m)<y)a=m; else b=m;} return (a+b)/2; };
  const c=new THREE.Color(hex), o=new THREE.Color(inv(c.r),inv(c.g),inv(c.b));
  const l=0.2126*o.r+0.7152*o.g+0.0722*o.b; o.r=Math.max(0,l+(o.r-l)/1.2); o.g=Math.max(0,l+(o.g-l)/1.2); o.b=Math.max(0,l+(o.b-l)/1.2);   // undo the saturation lift
  return o;
}
const scene=new THREE.Scene();
const SKY={top:screenColor(0x1f6fff),mid:screenColor(0x63b8ff),bot:screenColor(0xe4f6ff),sun:new THREE.Color(1.0,0.93,0.76)};
scene.fog=new THREE.Fog(screenColor(0xd6efff),3000,10500);

const camera=new THREE.PerspectiveCamera(58,innerWidth/innerHeight,6,24000);
camera.position.set(1600,900,3600);
const camLook=new THREE.Vector3(1600,0,1150);

/* ---------------- LIGHTS ---------------- */
const SUN_DIR=new THREE.Vector3(0.50,0.80,0.34).normalize();   // high, from the south-east
const SUN_DIST=1500;
const sun=new THREE.DirectionalLight(0xfff2d9,2.75);
sun.castShadow=true;
const SHADOW_RES=MOBILE?1024:(HIFI?4096:2048);
sun.shadow.mapSize.set(SHADOW_RES,SHADOW_RES);
sun.shadow.camera.left=-640; sun.shadow.camera.right=640;
sun.shadow.camera.top=640; sun.shadow.camera.bottom=-640;
sun.shadow.camera.near=100; sun.shadow.camera.far=3200;
sun.shadow.bias=-0.0005; sun.shadow.normalBias=2.2;
scene.add(sun); scene.add(sun.target);
const hemi=new THREE.HemisphereLight(0xe6f1ff,0xd9e6b8,1.05); scene.add(hemi);
function placeSun(x,z){
  sun.position.set(x+SUN_DIR.x*SUN_DIST,SUN_DIR.y*SUN_DIST,z+SUN_DIR.z*SUN_DIST);
  sun.target.position.set(x,0,z);
}
placeSun(1600,1150);

/* ---------------- SKY ---------------- */
// gradient dome with a sun disc + glow; the same shader lights the scene through a PMREM capture
function skyMaterial(c=SKY){
  return new THREE.ShaderMaterial({
    side:THREE.BackSide, depthWrite:false, fog:false,
    uniforms:{top:{value:c.top},mid:{value:c.mid},bot:{value:c.bot},sunDir:{value:SUN_DIR},sunCol:{value:c.sun}},
    vertexShader:"varying vec3 vDir; void main(){ vDir=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
    fragmentShader:`uniform vec3 top; uniform vec3 mid; uniform vec3 bot; uniform vec3 sunDir; uniform vec3 sunCol; varying vec3 vDir;
      void main(){
        vec3 d=normalize(vDir);
        vec3 c=mix(mid,top,smoothstep(0.02,0.7,d.y));
        c=mix(c,bot,smoothstep(0.16,-0.04,d.y));
        float s=max(dot(d,sunDir),0.0);
        c+=sunCol*(pow(s,700.0)*7.0+pow(s,18.0)*0.28);
        gl_FragColor=vec4(c,1.0);
        #include <tonemapping_fragment>
        #include <encodings_fragment>
      }`,
  });
}
const skyDome=new THREE.Mesh(new THREE.SphereGeometry(11000,32,16),skyMaterial());
skyDome.frustumCulled=false; skyDome.renderOrder=-10; skyDome.name="sky";
scene.add(skyDome);
{
  const env=new THREE.Scene();
  // the light the sky gives is kept soft and close to white so colours stay true in the shade
  env.add(new THREE.Mesh(new THREE.SphereGeometry(100,32,16),skyMaterial({top:new THREE.Color(0.62,0.78,1.0),mid:new THREE.Color(0.95,0.98,1.05),bot:new THREE.Color(1.05,1.05,1.0),sun:SKY.sun})));
  const g=new THREE.Mesh(new THREE.CircleGeometry(100,24),new THREE.MeshBasicMaterial({color:0xb9d68f}));
  g.rotation.x=-Math.PI/2; g.position.y=-3; env.add(g);
  const pmrem=new THREE.PMREMGenerator(renderer);
  scene.environment=pmrem.fromScene(env,0.03).texture;
  pmrem.dispose();
}

/* ---------------- POST-PROCESSING (desktop) ---------------- */
// scene -> 4x MSAA half-float buffer -> bloom -> tone map + sRGB + vignette
let composer=null;
function makeComposer(){
  const pr=renderer.getPixelRatio();
  const rt=new THREE.WebGLRenderTarget(Math.floor(innerWidth*pr),Math.floor(innerHeight*pr),{type:THREE.HalfFloatType,samples:4,stencilBuffer:true});
  const cp=new POST.EffectComposer(renderer,rt);
  cp.addPass(new POST.RenderPass(scene,camera));
  cp.addPass(new POST.UnrealBloomPass(new THREE.Vector2(innerWidth,innerHeight),0.3,0.55,0.92));
  cp.addPass(new POST.ShaderPass({
    uniforms:{tDiffuse:{value:null},vig:{value:0.34}},
    vertexShader:"varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
    fragmentShader:"uniform sampler2D tDiffuse; uniform float vig; varying vec2 vUv; void main(){ gl_FragColor=texture2D(tDiffuse,vUv); vec2 d=vUv-0.5; gl_FragColor.rgb*=1.0-vig*smoothstep(0.18,0.62,dot(d,d));\n#include <tonemapping_fragment>\n#include <encodings_fragment>\n}",
  }));
  return cp;
}
if(HIFI){ try{composer=makeComposer();}catch(e){console.warn("post-processing unavailable:",e);composer=null;} }
document.body.classList.toggle("post",!!composer);
function renderFrame(){
  skyDome.position.copy(camera.position);
  if(composer)composer.render(); else renderer.render(scene,camera);
}
function onResize(){
  renderer.setSize(innerWidth,innerHeight);
  if(composer){ const pr=renderer.getPixelRatio(); composer.setSize(Math.floor(innerWidth*pr),Math.floor(innerHeight*pr)); }
  camera.aspect=innerWidth/innerHeight;
  camera.updateProjectionMatrix();
  document.body.classList.toggle("portrait",TOUCH&&innerHeight>innerWidth);
}
addEventListener("resize",onResize);
addEventListener("orientationchange",()=>{setTimeout(onResize,250);});
if(window.visualViewport)visualViewport.addEventListener("resize",onResize);
document.body.classList.toggle("portrait",TOUCH&&innerHeight>innerWidth);

/* ---------------- PROCEDURAL TEXTURES ---------------- */
function canvasTex(size,draw){
  const cv=document.createElement("canvas");cv.width=cv.height=size;
  const c=cv.getContext("2d"); draw(c,size);
  const t=new THREE.CanvasTexture(cv);
  t.wrapS=t.wrapT=THREE.RepeatWrapping;
  t.colorSpace=THREE.SRGBColorSpace;
  t.anisotropy=renderer.capabilities.getMaxAnisotropy();
  return t;
}
function noise(c,s,n,col,a0,a1){
  for(let i=0;i<n;i++){c.fillStyle=col;c.globalAlpha=rnd(a0,a1);
    c.fillRect(Math.random()*s,Math.random()*s,rnd(1,3),rnd(1,3));}
  c.globalAlpha=1;
}
const TEX={
  wood:canvasTex(256,(c,s)=>{
    c.fillStyle="#a97a4c";c.fillRect(0,0,s,s);
    for(let y=0;y<s;y+=32){
      c.fillStyle=`hsl(${rnd(26,32)},${rnd(38,48)}%,${rnd(44,54)}%)`;
      c.fillRect(0,y,s,32);
      c.fillStyle="rgba(60,35,15,.55)";c.fillRect(0,y,s,2);
      c.fillStyle="rgba(60,35,15,.5)";c.fillRect(rnd(0,s),y+2,2,30);
      for(let g=0;g<6;g++){c.strokeStyle=`rgba(80,50,25,${rnd(.08,.2)})`;c.lineWidth=1;
        c.beginPath();const yy=y+rnd(4,28);c.moveTo(0,yy);
        for(let x=0;x<=s;x+=32)c.lineTo(x,yy+rnd(-2,2));c.stroke();}
    }
  }),
  tile:canvasTex(256,(c,s)=>{
    for(let y=0;y<2;y++)for(let x=0;x<2;x++){
      c.fillStyle=(x+y)%2?"#d9d0be":"#e9e2d3";c.fillRect(x*128,y*128,128,128);}
    c.strokeStyle="#a29882";c.lineWidth=4;
    for(let i=0;i<=2;i++){c.beginPath();c.moveTo(i*128,0);c.lineTo(i*128,s);c.stroke();
      c.beginPath();c.moveTo(0,i*128);c.lineTo(s,i*128);c.stroke();}
    noise(c,s,300,"#00000022",0.05,0.15);
  }),
  bathTile:canvasTex(256,(c,s)=>{
    for(let y=0;y<4;y++)for(let x=0;x<4;x++){
      c.fillStyle=(x+y)%2?"#cfe3e8":"#e2eff2";c.fillRect(x*64,y*64,64,64);}
    c.strokeStyle="#9fb6bc";c.lineWidth=2;
    for(let i=0;i<=4;i++){c.beginPath();c.moveTo(i*64,0);c.lineTo(i*64,s);c.stroke();
      c.beginPath();c.moveTo(0,i*64);c.lineTo(s,i*64);c.stroke();}
  }),
  grass:canvasTex(256,(c,s)=>{
    c.fillStyle="#4d8040";c.fillRect(0,0,s,s);
    for(let i=0;i<2600;i++){
      c.fillStyle=`hsl(${rnd(90,130)},${rnd(30,52)}%,${rnd(26,44)}%)`;
      c.fillRect(Math.random()*s,Math.random()*s,2,rnd(2,5));}
  }),
  concrete:canvasTex(256,(c,s)=>{
    c.fillStyle="#9aa0a4";c.fillRect(0,0,s,s);
    noise(c,s,2200,"#ffffff",0.03,0.09);noise(c,s,2200,"#000000",0.03,0.10);
    c.strokeStyle="rgba(60,60,60,.25)";c.lineWidth=1.5;
    c.beginPath();c.moveTo(0,128);c.lineTo(s,128);c.stroke();
    c.beginPath();c.moveTo(128,0);c.lineTo(128,s);c.stroke();
  }),
  carpet:canvasTex(256,(c,s)=>{
    c.fillStyle="#b7a7cf";c.fillRect(0,0,s,s);
    noise(c,s,3600,"#ffffff",0.03,0.08);noise(c,s,3200,"#5d4a78",0.04,0.10);
  }),
  stone:canvasTex(256,(c,s)=>{
    c.fillStyle="#a89a88";c.fillRect(0,0,s,s);
    for(let y=0;y<2;y++)for(let x=0;x<2;x++){
      c.fillStyle=`hsl(${rnd(28,40)},${rnd(10,18)}%,${rnd(58,68)}%)`;
      c.fillRect(x*128+3,y*128+3,122,122);}
    noise(c,s,1200,"#00000033",0.05,0.12);
  }),
  water:canvasTex(256,(c,s)=>{
    c.fillStyle="#2f9fd8";c.fillRect(0,0,s,s);
    for(let i=0;i<26;i++){
      c.strokeStyle=`rgba(220,245,255,${rnd(.15,.4)})`;c.lineWidth=rnd(1.5,3.5);
      c.beginPath();
      const x=rnd(0,s),y=rnd(0,s),r=rnd(8,30);
      c.arc(x,y,r,rnd(0,TAU),rnd(0,TAU));c.stroke();}
  }),
  drywall:canvasTex(128,(c,s)=>{
    c.fillStyle="#ece6d8";c.fillRect(0,0,s,s);
    noise(c,s,500,"#00000011",0.04,0.09);
    c.fillStyle="#d8d0bd";c.fillRect(0,s-26,s,26);        // wainscot band
    c.fillStyle="#b8ad94";c.fillRect(0,s-26,s,3);
    c.fillStyle="#8a7c60";c.fillRect(0,s-7,s,7);          // baseboard
  }),
  fenceTex:canvasTex(128,(c,s)=>{
    c.fillStyle="#8c7150";c.fillRect(0,0,s,s);
    for(let x=0;x<s;x+=22){
      c.fillStyle=`hsl(28,${rnd(24,32)}%,${rnd(38,48)}%)`;
      c.fillRect(x,0,20,s);
      c.fillStyle="rgba(40,25,10,.5)";c.fillRect(x+20,0,2,s);
    }
    noise(c,s,700,"#00000022",0.05,0.12);
  }),
  rug:canvasTex(512,(c,s)=>{
    c.fillStyle="#7b3f22";c.fillRect(0,0,s,s);
    c.fillStyle="#a0522d";c.fillRect(30,30,s-60,s-60);
    c.fillStyle="#7b3f22";c.fillRect(60,60,s-120,s-120);
    c.fillStyle="#c17b4a";c.fillRect(72,72,s-144,s-144);
    c.save();c.translate(s/2,s/2);c.rotate(Math.PI/4);
    c.fillStyle="#7b3f22";c.fillRect(-70,-70,140,140);
    c.fillStyle="#e0b089";c.fillRect(-40,-40,80,80);c.restore();
    noise(c,s,3000,"#00000022",0.04,0.1);
  }),
  arrow:canvasTex(128,(c,s)=>{
    c.clearRect(0,0,s,s);
    c.fillStyle="#ffe082";
    for(let i=0;i<2;i++){
      c.beginPath();
      c.moveTo(20,20+i*10-6); c.lineTo(64,52+i*10); c.lineTo(108,20+i*10-6);
      c.lineTo(108,38+i*10-6); c.lineTo(64,70+i*10); c.lineTo(20,38+i*10-6);
      c.closePath();c.fill();
    }
  }),
  net:canvasTex(128,(c,s)=>{
    c.clearRect(0,0,s,s);
    c.strokeStyle="rgba(245,245,240,.95)";c.lineWidth=3;
    for(let i=-4;i<9;i++){
      c.beginPath();c.moveTo(i*24,0);c.lineTo(i*24+64,s);c.stroke();
      c.beginPath();c.moveTo(i*24,0);c.lineTo(i*24-64,s);c.stroke();
    }
  }),
};
TEX.arrow.colorSpace=THREE.SRGBColorSpace;
// a canvas texture that is not square (signs, banners)
function canvasTexWH(w,h,draw){
  const cv=document.createElement("canvas");cv.width=w;cv.height=h;
  const c=cv.getContext("2d"); draw(c,w,h);
  const t=new THREE.CanvasTexture(cv);
  t.colorSpace=THREE.SRGBColorSpace; t.anisotropy=renderer.capabilities.getMaxAnisotropy();
  return t;
}
const FONT_3D='900 %px "Arial Black","Arial Rounded MT Bold",Arial,sans-serif';
// chunky outlined lettering for in-world signs
function signTex(text,{w=512,h=128,bg="#10244d",fg="#ffffff",stroke="#0b1533",size=84}={}){
  return canvasTexWH(w,h,(c)=>{
    c.fillStyle=bg; c.fillRect(0,0,w,h);
    c.font=FONT_3D.replace("%",size); c.textAlign="center"; c.textBaseline="middle";
    let fs=size; while(c.measureText(text).width>w*0.9&&fs>20){fs-=4;c.font=FONT_3D.replace("%",fs);}
    c.lineJoin="round"; c.lineWidth=Math.max(6,fs*0.16); c.strokeStyle=stroke; c.strokeText(text,w/2,h/2+4);
    c.fillStyle=fg; c.fillText(text,w/2,h/2+4);
  });
}
Object.assign(TEX,{
  // two-tone kitchen tiles (2x2 per repeat)
  kitchen:canvasTex(128,(c,s)=>{
    for(let y=0;y<2;y++)for(let x=0;x<2;x++){c.fillStyle=(x+y)%2?"#8fd4ff":"#fffaf0";c.fillRect(x*64,y*64,64,64);}
    c.strokeStyle="rgba(40,70,110,.28)";c.lineWidth=3;c.strokeRect(0,0,64,64);c.strokeRect(64,0,64,64);c.strokeRect(0,64,64,64);c.strokeRect(64,64,64,64);
  }),
  // mown-lawn stripes
  lawn:canvasTex(256,(c,s)=>{
    c.fillStyle="#8ada5c";c.fillRect(0,0,s,s); c.fillStyle="#7ccf52";c.fillRect(0,0,s/2,s);
    for(let i=0;i<2600;i++){c.fillStyle=`rgba(${Math.random()<.5?"60,150,50":"215,255,170"},${rnd(.05,.14)})`;c.fillRect(Math.random()*s,Math.random()*s,2,rnd(3,7));}
  }),
  // boost-pad chevrons (scrolls)
  boost:canvasTex(128,(c,s)=>{
    c.fillStyle="#ff7a1a";c.fillRect(0,0,s,s);
    c.fillStyle="#ffe45c";
    for(let i=0;i<2;i++){const y=i*64; c.beginPath(); c.moveTo(8,y+50); c.lineTo(64,y+8); c.lineTo(120,y+50); c.lineTo(120,y+62); c.lineTo(64,y+30); c.lineTo(8,y+62); c.closePath(); c.fill();}
  }),
  // item-box faces: a bright panel with a rounded border (tinted by the box's cycling colour)
  itemFace:canvasTex(128,(c,s)=>{
    const g=c.createLinearGradient(0,0,s,s);g.addColorStop(0,"#ffffff");g.addColorStop(1,"#c9d4ea");c.fillStyle=g;c.fillRect(0,0,s,s);
    c.strokeStyle="#ffffff";c.lineWidth=12;c.strokeRect(6,6,s-12,s-12);
    c.fillStyle="rgba(255,255,255,.85)";for(const [x,y] of [[26,26],[102,26],[26,102],[102,102]]){c.beginPath();c.arc(x,y,5,0,TAU);c.fill();}
  }),
  // white "?" for the item boxes (emissive map)
  qmark:canvasTex(128,(c,s)=>{
    c.fillStyle="#000";c.fillRect(0,0,s,s);
    c.font=FONT_3D.replace("%",104);c.textAlign="center";c.textBaseline="middle";
    c.lineJoin="round";c.lineWidth=10;c.strokeStyle="#fff";c.fillStyle="#fff";c.fillText("?",s/2,s/2+8);
  }),
  // yellow chevron board
  chevron:canvasTex(128,(c,s)=>{
    c.fillStyle="#ffd23f";c.fillRect(0,0,s,s); c.fillStyle="#14181f";
    for(let i=0;i<2;i++){const x=i*58+6; c.beginPath(); c.moveTo(x,14); c.lineTo(x+26,14); c.lineTo(x+56,64); c.lineTo(x+26,114); c.lineTo(x,114); c.lineTo(x+30,64); c.closePath(); c.fill();}
    c.strokeStyle="#14181f";c.lineWidth=8;c.strokeRect(0,0,s,s);
  }),
  // start/finish chequers
  checker:canvasTex(64,(c,s)=>{for(let y=0;y<8;y++)for(let x=0;x<8;x++){c.fillStyle=(x+y)%2?"#14181f":"#ffffff";c.fillRect(x*8,y*8,8,8);}}),
  // pool caustics (two layers scroll against each other)
  caustics:canvasTex(256,(c,s)=>{
    c.fillStyle="#2fb6ff";c.fillRect(0,0,s,s);
    c.strokeStyle="rgba(255,255,255,.55)";c.lineWidth=3;c.lineCap="round";
    for(let i=0;i<70;i++){const x=Math.random()*s,y=Math.random()*s,r=rnd(10,26);c.beginPath();c.arc(x,y,r,rnd(0,TAU),rnd(0,TAU));c.stroke();}
  }),
  // cardboard
  cardboard:canvasTex(128,(c,s)=>{
    c.fillStyle="#c99a5b";c.fillRect(0,0,s,s);
    for(let x=0;x<s;x+=6){c.fillStyle=`rgba(90,55,20,${rnd(.04,.12)})`;c.fillRect(x,0,2,s);}
  }),
});
// wallpaper per room: v runs floor -> ceiling, with a baseboard and a chair rail
function wallpaper(base,accent,motif){
  const t=canvasTexWH(256,512,(c,w,h)=>{
    c.fillStyle=base;c.fillRect(0,0,w,h);
    c.fillStyle=accent;
    if(motif==="stripes"){ c.globalAlpha=.28; for(let x=0;x<w;x+=64)c.fillRect(x,0,32,h*0.62); c.globalAlpha=1; }
    else if(motif==="dots"){ c.globalAlpha=.5; for(let y=20;y<h*0.6;y+=56)for(let x=(y/56%2)*32+16;x<w;x+=64){c.beginPath();c.arc(x,y,7,0,TAU);c.fill();} c.globalAlpha=1; }
    else if(motif==="stars"){ c.globalAlpha=.85; for(let i=0;i<16;i++){const x=(i%4)*64+rnd(14,50),y=Math.floor(i/4)*72+rnd(14,54),r=rnd(7,12);c.beginPath();for(let k=0;k<10;k++){const a=k/10*TAU-Math.PI/2,rr=k%2?r*.45:r;c.lineTo(x+Math.cos(a)*rr,y+Math.sin(a)*rr);}c.closePath();c.fill();} c.globalAlpha=1; }
    else if(motif==="peg"){ c.globalAlpha=.35; for(let y=14;y<h*0.6;y+=28)for(let x=14;x<w;x+=28){c.beginPath();c.arc(x,y,3,0,TAU);c.fill();} c.globalAlpha=1; }
    else if(motif==="tiles"){ c.globalAlpha=.5; c.lineWidth=3; c.strokeStyle=accent; for(let y=0;y<h*0.62;y+=64)for(let x=0;x<w;x+=64)c.strokeRect(x,y,64,64); c.globalAlpha=1; }
    // wainscot + chair rail + baseboard (bottom of the wall = bottom of the canvas)
    c.fillStyle="rgba(255,255,255,.55)";c.fillRect(0,h*0.62,w,h*0.38);
    c.fillStyle="#ffffff";c.fillRect(0,h*0.62,w,10);
    c.fillStyle="#f3f5f8";c.fillRect(0,h-30,w,30);
    c.fillStyle="rgba(20,40,80,.18)";c.fillRect(0,h-32,w,3);
  });
  t.wrapS=THREE.RepeatWrapping; t.wrapT=THREE.ClampToEdgeWrapping;
  return t;
}

/* ---------------- BAKED PBR TEXTURE SETS (Blender/Cycles, see tools/blender_textures.py) ---------------- */
const TSET={};
const PENDING_CLONES=new Map();   // source texture uuid -> repeat-clones waiting for its image
(function loadTextureSets(){
  if(!window.LAXFOO_TEX||!window.LAXFOO_TEX.sets)return;
  const tl=new THREE.TextureLoader();
  const aniso=renderer.capabilities.getMaxAnisotropy();
  for(const [name,src] of Object.entries(window.LAXFOO_TEX.sets)){
    const set={};
    for(const k of ["albedo","normal","rough"]){
      if(!src[k])continue;
      const t=tl.load(src[k],tex=>{
        for(const c of PENDING_CLONES.get(tex.uuid)||[])c.needsUpdate=true;
        PENDING_CLONES.delete(tex.uuid);
      });
      t.wrapS=t.wrapT=THREE.RepeatWrapping; t.anisotropy=aniso;
      t.colorSpace=k==="albedo"?THREE.SRGBColorSpace:THREE.NoColorSpace;
      set[k]=t;
    }
    TSET[name]=set;
  }
})();
// a repeat-scaled copy of a set texture (shares the decoded image; uploads once it has arrived)
function texRepeat(t,rx,ry){
  const c=t.clone(); c.repeat.set(rx,ry);
  if(!t.image){
    c.version=0;
    if(!PENDING_CLONES.has(t.uuid))PENDING_CLONES.set(t.uuid,[]);
    PENDING_CLONES.get(t.uuid).push(c);
  }
  return c;
}
// MeshStandardMaterial from a baked set: albedo * color, tangent normal map, roughness map.
// Falls back to the procedural canvas texture (or flat colour) when the set is missing.
function pbr(name,rx,ry,o={},fallbackMap=null){
  const set=TSET[name];
  const ns=o.normalScale??1, mo=Object.assign({roughness:1,metalness:0},o); delete mo.normalScale;
  if(!set){
    if(fallbackMap){mo.map=fallbackMap.clone();mo.map.needsUpdate=true;mo.map.repeat.set(rx,ry);}
    if(mo.roughness===1)mo.roughness=.9;
    return new THREE.MeshStandardMaterial(mo);
  }
  if(set.albedo)mo.map=texRepeat(set.albedo,rx,ry);
  if(set.normal){mo.normalMap=texRepeat(set.normal,rx,ry);mo.normalScale=new THREE.Vector2(ns,ns);}
  if(set.rough)mo.roughnessMap=texRepeat(set.rough,rx,ry);
  return new THREE.MeshStandardMaterial(mo);
}
// dress an existing (glTF) material with a detail set, keeping its colour / metalness / clearcoat
function detail(m,name,rep,ns=0.6,withRough=true){
  const set=TSET[name]; if(!set)return;
  if(set.normal){m.normalMap=texRepeat(set.normal,rep,rep);m.normalScale=new THREE.Vector2(ns,ns);}
  if(withRough&&set.rough)m.roughnessMap=texRepeat(set.rough,rep,rep);
  m.needsUpdate=true;
}

/* ---------------- MATERIAL HELPERS ---------------- */
const MAT={
  paint:c=>new THREE.MeshStandardMaterial({color:c,metalness:.5,roughness:.32}),
  matte:c=>new THREE.MeshStandardMaterial({color:c,metalness:.05,roughness:.9}),
  metal:c=>new THREE.MeshStandardMaterial({color:c,metalness:.85,roughness:.3}),
  glass:()=>new THREE.MeshStandardMaterial({color:0x1c2b3a,metalness:.9,roughness:.08,transparent:true,opacity:.6}),
  tire:new THREE.MeshStandardMaterial({color:0x16181c,roughness:.95}),
  rim:new THREE.MeshStandardMaterial({color:0xc2c9d1,metalness:.85,roughness:.28}),
  chrome:new THREE.MeshStandardMaterial({color:0xdfe4e8,metalness:.95,roughness:.15}),
  emis:(c,i)=>new THREE.MeshStandardMaterial({color:c,emissive:c,emissiveIntensity:i??1.4,roughness:.5}),
};
function box(w,h,d,mat,x,y,z,cast=true){
  const m=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),mat);
  m.position.set(x,y,z);m.castShadow=cast;m.receiveShadow=true;return m;
}
function cyl(rt,rb,h,mat,x,y,z,seg=18){
  const m=new THREE.Mesh(new THREE.CylinderGeometry(rt,rb,h,seg),mat);
  m.position.set(x,y,z);m.castShadow=true;m.receiveShadow=true;return m;
}
function sph(r,mat,x,y,z,seg=18){
  const m=new THREE.Mesh(new THREE.SphereGeometry(r,seg,seg),mat);
  m.position.set(x,y,z);m.castShadow=true;return m;
}

/* ---------------- GEOMETRY + MATERIAL TOOLKIT ---------------- */
// cached flat-colour materials (shared so the static world can be merged per material)
const _mats=new Map();
function M(color,rough=0.62,metal=0,extra){
  const key=color+"|"+rough+"|"+metal+"|"+(extra?JSON.stringify(extra):"");
  let m=_mats.get(key);
  if(!m){ m=new THREE.MeshStandardMaterial(Object.assign({color,roughness:rough,metalness:metal},extra||{})); _mats.set(key,m); }
  return m;
}
const glow=(color,k=1.6)=>M(color,0.5,0,{emissive:color,emissiveIntensity:k});
const _geos=new Map();
function GEO(key,make){ let g=_geos.get(key); if(!g){g=make();_geos.set(key,g);} return g; }
// a box with rounded edges and corners: footprint w (x) by d (z), h tall, sitting on y=0
function rboxGeo(w,h,d,r){
  r=Math.max(0.2,Math.min(r,w/2-0.05,d/2-0.05,h/2-0.05));
  const iw=w-2*r, id=d-2*r, cr=Math.min(r,iw/2,id/2)*0.98, x=-iw/2, y=-id/2;
  const s=new THREE.Shape();
  s.moveTo(x+cr,y); s.lineTo(x+iw-cr,y); s.quadraticCurveTo(x+iw,y,x+iw,y+cr);
  s.lineTo(x+iw,y+id-cr); s.quadraticCurveTo(x+iw,y+id,x+iw-cr,y+id);
  s.lineTo(x+cr,y+id); s.quadraticCurveTo(x,y+id,x,y+id-cr);
  s.lineTo(x,y+cr); s.quadraticCurveTo(x,y,x+cr,y);
  const g=new THREE.ExtrudeGeometry(s,{depth:Math.max(0.01,h-2*r),bevelEnabled:true,bevelThickness:r,bevelSize:r,bevelSegments:3,curveSegments:3});
  g.rotateX(-Math.PI/2); g.translate(0,r,0);
  return g;
}
function mk(geo,mat,x=0,y=0,z=0){
  const m=new THREE.Mesh(geo,typeof mat==="number"?M(mat):mat);
  m.position.set(x,y,z); m.castShadow=true; m.receiveShadow=true; return m;
}
// y is always the BOTTOM of the shape for these helpers
const rbox=(w,h,d,mat,x=0,y=0,z=0,r)=>mk(GEO(`rb|${w}|${h}|${d}|${r}`,()=>rboxGeo(w,h,d,r===undefined?Math.min(w,h,d)*0.18:r)),mat,x,y,z);
const tube=(rt,rb,h,mat,x=0,y=0,z=0,seg=16)=>mk(GEO(`cy|${rt}|${rb}|${h}|${seg}`,()=>{const g=new THREE.CylinderGeometry(rt,rb,h,seg);g.translate(0,h/2,0);return g;}),mat,x,y,z);
const orb=(r,mat,x=0,y=0,z=0,seg=16)=>mk(GEO(`sp|${r}|${seg}`,()=>new THREE.SphereGeometry(r,seg,Math.max(8,Math.round(seg*0.75)))),mat,x,y+r,z);
const spike=(r,h,mat,x=0,y=0,z=0,seg=14)=>mk(GEO(`co|${r}|${h}|${seg}`,()=>{const g=new THREE.ConeGeometry(r,h,seg);g.translate(0,h/2,0);return g;}),mat,x,y,z);
const hoop=(R,r,mat,x=0,y=0,z=0)=>{const m=mk(GEO(`to|${R}|${r}`,()=>{const g=new THREE.TorusGeometry(R,r,10,28);g.rotateX(Math.PI/2);return g;}),mat,x,y,z);return m;};
function group(x,y,z,...kids){ const g=new THREE.Group(); g.position.set(x,y,z); for(const k of kids)if(k)g.add(k); return g; }

// Bake every static mesh under `root` into one mesh per material (few draw calls, cheap shadows).
// Anything under a node flagged userData.live stays as it is.
function mergeStatic(root){
  root.updateMatrixWorld(true);
  const buckets=new Map(), gone=[];
  const nm=new THREE.Matrix3(), v=new THREE.Vector3();
  root.traverse(o=>{
    if(!o.isMesh||o.isInstancedMesh||Array.isArray(o.material)||!o.visible)return;
    for(let p=o;p&&p!==root;p=p.parent){ if(p.userData.live)return; }
    const g=o.geometry, P=g.attributes.position, Nn=g.attributes.normal; if(!P||!Nn)return;
    const key=o.material.uuid+(o.castShadow?"c":"-")+(o.receiveShadow?"r":"-");
    let b=buckets.get(key); if(!b){b={mat:o.material,cast:o.castShadow,recv:o.receiveShadow,pos:[],nor:[],uv:[],col:[],idx:[],n:0};buckets.set(key,b);}
    nm.getNormalMatrix(o.matrixWorld);
    const U=g.attributes.uv, C=g.attributes.color, base=b.n;
    for(let i=0;i<P.count;i++){
      v.fromBufferAttribute(P,i).applyMatrix4(o.matrixWorld); b.pos.push(v.x,v.y,v.z);
      v.fromBufferAttribute(Nn,i).applyMatrix3(nm).normalize(); b.nor.push(v.x,v.y,v.z);
      if(U)b.uv.push(U.getX(i),U.getY(i)); else b.uv.push(0,0);
      if(C)b.col.push(C.getX(i),C.getY(i),C.getZ(i)); else b.col.push(1,1,1);
    }
    if(g.index){ const ix=g.index.array; for(let i=0;i<ix.length;i++)b.idx.push(base+ix[i]); }
    else for(let i=0;i<P.count;i++)b.idx.push(base+i);
    b.n+=P.count; gone.push(o);
  });
  for(const o of gone)o.parent.remove(o);
  for(const b of buckets.values()){
    const g=new THREE.BufferGeometry();
    g.setAttribute("position",new THREE.Float32BufferAttribute(b.pos,3));
    g.setAttribute("normal",new THREE.Float32BufferAttribute(b.nor,3));
    g.setAttribute("uv",new THREE.Float32BufferAttribute(b.uv,2));
    if(b.mat.vertexColors)g.setAttribute("color",new THREE.Float32BufferAttribute(b.col,3));
    g.setIndex(b.n>65535?new THREE.Uint32BufferAttribute(b.idx,1):new THREE.Uint16BufferAttribute(b.idx,1));
    const m=new THREE.Mesh(g,b.mat); m.castShadow=b.cast; m.receiveShadow=b.recv; m.matrixAutoUpdate=false;
    root.add(m);
  }
  return buckets.size;
}
