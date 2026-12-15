'use strict';
/* ================================================================
   LAXFOO RACING — the Home Circuit
   An RC-scale race track laid through a real house and its backyard:
   one unit is roughly a centimetre, so the furniture towers over the rigs.
   ================================================================ */

const worldGroup=new THREE.Group(); scene.add(worldGroup);
const staticGroup=new THREE.Group(); worldGroup.add(staticGroup);   // merged into one mesh per material after the build
const liveGroup=new THREE.Group(); worldGroup.add(liveGroup);       // anything that animates
const ANIM=[];                                                     // per-frame world animation: fn(t,dt)
const WALL_H=240, WALL_FAR=430, APRON=340;

/* ---------------- TRACK-SHAPED GEOMETRY ---------------- */
const latOf=(v,i)=>typeof v==="function"?v(i):v;
// the room wall sits WALL_FAR right of the centreline, pulled in where a right-hand bend would fold it
const wallLat=i=>{const k=TRACK.pts[((i%TRACK.N)+TRACK.N)%TRACK.N].k; return k>0?Math.min(WALL_FAR,0.8/k):WALL_FAR;};
// the indoor floor reaches APRON left of the centreline, pulled in on tight left-hand bends
const apronLat=i=>{const k=TRACK.pts[((i%TRACK.N)+TRACK.N)%TRACK.N].k; return -(k<0?Math.min(APRON,0.8/-k):APRON);};
// a flat strip along the track between lateral offsets latA..latB (right = +), samples i0..i1
function trackStrip(i0,i1,latA,latB,y,tile,colorFn){
  const N=TRACK.N, count=(((i1-i0)%N)+N)%N||N, pos=[],uv=[],col=[],idx=[];
  for(let k=0;k<=count;k++){
    const i=(i0+k)%N, p=TRACK.pts[i], arc=(i0+k)*TRACK.len/N, a=latOf(latA,i), b=latOf(latB,i);
    pos.push(p.x+p.nx*a,y,p.y+p.ny*a, p.x+p.nx*b,y,p.y+p.ny*b);
    uv.push(arc/tile,a/tile, arc/tile,b/tile);
    if(colorFn){const c=colorFn(i0+k);col.push(c.r,c.g,c.b,c.r,c.g,c.b);}
    if(k<count){const q=k*2;idx.push(q,q+1,q+2, q+1,q+3,q+2);}
  }
  const g=new THREE.BufferGeometry();
  g.setAttribute("position",new THREE.Float32BufferAttribute(pos,3));
  g.setAttribute("uv",new THREE.Float32BufferAttribute(uv,2));
  if(colorFn)g.setAttribute("color",new THREE.Float32BufferAttribute(col,3));
  g.setIndex(idx); g.computeVertexNormals();
  if(g.attributes.normal.getY(0)<0){ const ix=g.index.array; for(let k=0;k<ix.length;k+=3){const t=ix[k+1];ix[k+1]=ix[k+2];ix[k+2]=t;} g.computeVertexNormals(); }
  return g;
}
// a wall ribbon standing at lateral offset `lat`, `thick` deep away from the road, `h` tall
function trackRibbon(i0,i1,lat,thick,h,o={}){
  const N=TRACK.N, count=(((i1-i0)%N)+N)%N||N, pos=[],uv=[],col=[], tile=o.tile||100, y0=o.y0||0;
  const P=(i,l,y)=>{const p=TRACK.pts[((i%N)+N)%N];return [p.x+p.nx*l,y,p.y+p.ny*l];};
  const quad=(a,b,c,d,u0,u1,v0,v1,cc)=>{
    pos.push(...a,...b,...c,...a,...c,...d); uv.push(u0,v0,u1,v0,u1,v1,u0,v0,u1,v1,u0,v1);
    if(cc)for(let k=0;k<6;k++)col.push(cc.r,cc.g,cc.b);
  };
  for(let k=0;k<count;k++){
    const i=i0+k, la=latOf(lat,i), lb=latOf(lat,i+1), sa=Math.sign(la)||1, sb=Math.sign(lb)||1;
    const u0=i*TRACK.len/N/tile, u1=(i+1)*TRACK.len/N/tile;
    const cc=o.colorFn?o.colorFn(i):null, ct=o.topFn?o.topFn(i):cc;
    quad(P(i,la,y0),P(i+1,lb,y0),P(i+1,lb,y0+h),P(i,la,y0+h),u0,u1,0,1,cc);
    quad(P(i,la,y0+h),P(i+1,lb,y0+h),P(i+1,lb+sb*thick,y0+h),P(i,la+sa*thick,y0+h),u0,u1,0.985,1,ct);
    quad(P(i,la+sa*thick,y0),P(i+1,lb+sb*thick,y0),P(i+1,lb+sb*thick,y0+h),P(i,la+sa*thick,y0+h),u0,u1,0,1,cc);
  }
  const g=new THREE.BufferGeometry();
  g.setAttribute("position",new THREE.Float32BufferAttribute(pos,3));
  g.setAttribute("uv",new THREE.Float32BufferAttribute(uv,2));
  if(o.colorFn)g.setAttribute("color",new THREE.Float32BufferAttribute(col,3));
  g.computeVertexNormals();
  return g;
}
// a frame riding the track at lap fraction s: local +X runs forward, +Z to the right (outer) side
function trackFrame(s,lat=0,parent=staticGroup){
  const t=trackAt(s,lat), g=new THREE.Group();
  g.position.set(t.x,0,t.y); g.rotation.y=-t.a; parent.add(g); return g;
}
// drop a prop beside the track, turned to face the road (props are built facing +Z)
function place(obj,s,lat,yaw=0,parent=staticGroup){
  const t=trackAt(s,lat);
  obj.position.set(t.x,obj.position.y,t.y); obj.rotation.y=-t.a+(lat>0?Math.PI:0)+yaw;
  parent.add(obj); return obj;
}
// same, addressed by distance (units) into a zone
const zs=(z,arc)=>z.s0+arc/TRACK.len;
function flat(geo,mat,y,recv=true){ const m=new THREE.Mesh(geo,mat); m.position.y=y||0; m.receiveShadow=recv; return m; }

/* ---------------- SKY DRESSING ---------------- */
function buildFarWorld(){
  const cx=1600, cz=1150;
  // rolling hills ring the neighbourhood, blue mountains behind them
  const greens=[0x74cf62,0x62c058,0x86d96e,0x6cc75e];
  for(let i=0;i<18;i++){
    const a=i/18*TAU+rnd(-0.1,0.1), R=rnd(5200,7000), r=rnd(1100,1900);
    const m=new THREE.Mesh(GEO("hill",()=>new THREE.SphereGeometry(1,22,12)),M(greens[i%4],1));
    m.scale.set(r,r*rnd(0.34,0.5),r); m.position.set(cx+Math.cos(a)*R,-r*0.12,cz+Math.sin(a)*R);
    staticGroup.add(m);
  }
  const rock=new THREE.MeshLambertMaterial({color:0x8fb4f0,fog:false,flatShading:true}), snow=new THREE.MeshLambertMaterial({color:0xffffff,fog:false,flatShading:true});
  const crag=(seed)=>GEO("crag"+seed,()=>{ const g=new THREE.ConeGeometry(1,1,9,4), p=g.attributes.position; let q=seed*7919+13;
    const r=()=>{q=(q*16807)%2147483647;return q/2147483647;};
    for(let k=0;k<p.count;k++){ const y=p.getY(k); if(y>0.49)continue; const j=0.82+r()*0.36; p.setX(k,p.getX(k)*j); p.setZ(k,p.getZ(k)*j); p.setY(k,y+(r()-0.5)*0.06); }
    g.computeVertexNormals(); return g; });
  for(let i=0;i<13;i++){
    const a=i/13*TAU+0.3+rnd(-0.1,0.1), R=rnd(10200,12500), r=rnd(2000,3100), h=rnd(2300,4200);
    const m=new THREE.Mesh(crag(i%4),rock); m.scale.set(r,h,r); m.rotation.y=rnd(0,TAU); m.position.set(cx+Math.cos(a)*R,h/2-260,cz+Math.sin(a)*R); staticGroup.add(m);
    const cap=new THREE.Mesh(crag(i%4),snow); cap.scale.set(r*0.4,h*0.4,r*0.4); cap.rotation.y=m.rotation.y; cap.position.set(m.position.x,h-260-h*0.2+10,m.position.z); staticGroup.add(cap);
  }
  // puffy clouds that drift
  const cloudMat=new THREE.MeshStandardMaterial({color:0xffffff,roughness:1,emissive:0xbcd9ff,emissiveIntensity:0.32,fog:false});
  const clouds=[];
  for(let i=0;i<16;i++){
    const g=new THREE.Group(), n=5+Math.floor(Math.random()*3), big=rnd(260,460);
    for(let k=0;k<n;k++){
      const b=new THREE.Mesh(GEO("puff",()=>new THREE.SphereGeometry(1,14,10)),cloudMat);
      const r=big*rnd(0.5,1)*(1-Math.abs(k-(n-1)/2)/n);
      b.scale.set(r,r*0.62,r*0.8); b.position.set((k-(n-1)/2)*big*0.62,rnd(-0.1,0.2)*big,rnd(-0.3,0.3)*big); g.add(b);
    }
    const a=i/16*TAU+rnd(-0.15,0.15), R=rnd(3200,9000);
    g.position.set(cx+Math.cos(a)*R,rnd(1900,3300),cz+Math.sin(a)*R); g.userData.live=true; g.userData.v=rnd(9,22);
    liveGroup.add(g); clouds.push(g);
  }
  ANIM.push((t,dt)=>{ for(const c of clouds){ c.position.x+=c.userData.v*dt; if(c.position.x>cx+9500)c.position.x=cx-9500; } });
}

/* ---------------- GROUND ---------------- */
function buildGround(){
  const lw=LOT.x1-LOT.x0, lh=LOT.y1-LOT.y0, cx=(LOT.x0+LOT.x1)/2, cz=(LOT.y0+LOT.y1)/2;
  TEX.lawn.repeat.set(lw/300,lh/300);
  const lawnMat=new THREE.MeshStandardMaterial({map:TEX.lawn,roughness:0.95});
  if(TSET.grass&&TSET.grass.normal){ lawnMat.normalMap=texRepeat(TSET.grass.normal,lw/110,lh/110); lawnMat.normalScale=new THREE.Vector2(0.7,0.7); }
  const lawn=flat(new THREE.PlaneGeometry(lw,lh),lawnMat,-0.6); lawn.rotation.x=-Math.PI/2; lawn.position.set(cx,-0.6,cz); staticGroup.add(lawn);
  const far=flat(new THREE.CircleGeometry(15000,48),M(0x6fc552,1),-2); far.rotation.x=-Math.PI/2; far.position.set(cx,-2,cz); staticGroup.add(far);
  // a hedge closes the yard
  const hedge=M(0x4aa843,0.9), T=90, H=150;
  staticGroup.add(rbox(lw+T*2,H,T,hedge,cx,0,LOT.y0-T/2,30), rbox(lw+T*2,H,T,hedge,cx,0,LOT.y1+T/2,30),
                  rbox(T,H,lh,hedge,LOT.x0-T/2,0,cz,30), rbox(T,H,lh,hedge,LOT.x1+T/2,0,cz,30));
}

/* ---------------- THE TRACK ---------------- */
const roomFloor={};      // zone name -> floor material (also used under the furniture)
let START_LIGHTS=[];     // the three bulbs on the start gantry
function buildTrack(){
  const N=TRACK.N, arcOf=i=>i*TRACK.len/N;
  // the race mat: one continuous ribbon of dark track with a dashed centre line
  const roadMat=pbr("concrete",1,1,{color:0x3f4d6b,normalScale:0.45},TEX.concrete);
  staticGroup.add(flat(trackStrip(0,N,-TRACK_W/2,TRACK_W/2,0.9,170),roadMat));
  { // centre dashes
    const pos=[],hw=4;
    for(let i=0;i<N;i+=8){
      for(let k=0;k<4;k++){
        const a=TRACK.pts[(i+k)%N], b=TRACK.pts[(i+k+1)%N];
        const q=[[a.x-a.nx*hw,a.y-a.ny*hw],[a.x+a.nx*hw,a.y+a.ny*hw],[b.x+b.nx*hw,b.y+b.ny*hw],[b.x-b.nx*hw,b.y-b.ny*hw]];
        for(const j of [0,1,2,0,2,3])pos.push(q[j][0],1.2,q[j][1]);
      }
    }
    const g=new THREE.BufferGeometry(); g.setAttribute("position",new THREE.Float32BufferAttribute(pos,3)); g.computeVertexNormals();
    staticGroup.add(flat(g,M(0xffffff,0.55,0,{side:THREE.DoubleSide})));
  }
  // red-and-white curbs
  const curbMat=new THREE.MeshStandardMaterial({vertexColors:true,roughness:0.5});
  const red=new THREE.Color(0xf5362f), white=new THREE.Color(0xffffff);
  const curbCol=i=>Math.floor(i/6)%2?red:white;
  for(const sg of [-1,1])staticGroup.add(flat(trackStrip(0,N,sg*TRACK_W/2,sg*(TRACK_W/2+15),1.5,60,curbCol),curbMat));
  // start / finish chequers
  TEX.checker.repeat.set(1,1);
  staticGroup.add(flat(trackStrip(N-2,2,-TRACK_W/2,TRACK_W/2,1.3,88),new THREE.MeshStandardMaterial({map:TEX.checker,roughness:0.6})));

  // per zone: the room it runs through
  roomFloor.Garage=pbr("concrete",1,1,{color:0xc9ced6,normalScale:0.6},TEX.concrete);
  roomFloor.Bedroom=pbr("carpet",1,1,{color:0xa493ff,normalScale:0.8},TEX.carpet);
  roomFloor.Kitchen=new THREE.MeshStandardMaterial({map:TEX.kitchen,roughness:0.28});
  roomFloor["Living Room"]=pbr("wood",1,1,{color:0xf7c088},TEX.wood);
  roomFloor.Hallway=pbr("wood",1,1,{color:0xdc9c5e},TEX.wood);
  const brickMat=new THREE.MeshStandardMaterial({vertexColors:true,roughness:0.38,side:THREE.DoubleSide});
  const studs=[];
  for(const z of ZONES){
    if(z.room){
      staticGroup.add(flat(trackStrip(z.i0,z.i1,apronLat,i=>wallLat(i)+2,0.3,z.tile),roomFloor[z.name]));
      // the back wall, papered per room
      const paper={Garage:["#cfd8e3","#5b6b80","peg"],Bedroom:["#8fd0ff","#ffffff","stars"],Kitchen:["#fff3cf","#ff6b8f","tiles"],
                   "Living Room":["#ffcfa8","#ff9a5c","stripes"],Hallway:["#bfe6c4","#5fb878","dots"]}[z.name];
      const wm=new THREE.MeshStandardMaterial({map:wallpaper(...paper),roughness:0.92,side:THREE.DoubleSide});
      const wall=flat(trackRibbon(z.i0,z.i1,wallLat,18,WALL_H,{tile:230}),wm); wall.castShadow=true; staticGroup.add(wall);
    }
    // toy-brick barriers with studs on top
    const A=new THREE.Color(z.bar[0]), B=new THREE.Color(z.bar[1]), W=new THREE.Color(0xffffff);
    const col=i=>Math.floor(i/6)%2?A:B, top=i=>col(i).clone().lerp(W,0.28);
    for(const sg of [-1,1]){
      const b=flat(trackRibbon(z.i0,z.i1,sg*WALL_OFF,16,18,{colorFn:col,topFn:top}),brickMat); b.castShadow=true; staticGroup.add(b);
      for(let i=z.i0;i<z.i1;i+=2){ const t=TRACK.pts[i%N], l=sg*(WALL_OFF+8); studs.push([t.x+t.nx*l,t.y+t.ny*l,top(i)]); }
    }
  }
  { // brick studs
    const im=new THREE.InstancedMesh(new THREE.CylinderGeometry(4.6,4.6,4,10),new THREE.MeshStandardMaterial({roughness:0.38}),studs.length);
    const mtx=new THREE.Matrix4();
    studs.forEach((s,k)=>{ mtx.makeTranslation(s[0],20,s[1]); im.setMatrixAt(k,mtx); im.setColorAt(k,s[2]); });
    im.receiveShadow=true; liveGroup.add(im);
  }
  { // chevron boards around the outside of every bend
    const pos=[],uv=[];
    for(let i=0;i<N;i+=7){
      const k=TRACK.pts[i].k; if(Math.abs(k)<1/720)continue;
      const sg=k<0?1:-1, l=sg*(WALL_OFF+17), a=TRACK.pts[(i-2+N)%N], b=TRACK.pts[(i+2)%N];
      const A=[a.x+a.nx*l,a.y+a.ny*l], B=[b.x+b.nx*l,b.y+b.ny*l];
      pos.push(A[0],22,A[1], B[0],22,B[1], B[0],58,B[1],  A[0],22,A[1], B[0],58,B[1], A[0],58,A[1]);
      uv.push(0,0,1,0,1,1, 0,0,1,1,0,1);
      const mid=TRACK.pts[i]; staticGroup.add(tube(2.5,2.5,24,0x2b3038,mid.x+mid.nx*l,0,mid.y+mid.ny*l,6));
    }
    const g=new THREE.BufferGeometry();
    g.setAttribute("position",new THREE.Float32BufferAttribute(pos,3)); g.setAttribute("uv",new THREE.Float32BufferAttribute(uv,2)); g.computeVertexNormals();
    const m=flat(g,new THREE.MeshStandardMaterial({map:TEX.chevron,roughness:0.5,side:THREE.DoubleSide,emissive:0xffffff,emissiveMap:TEX.chevron,emissiveIntensity:0.22})); m.castShadow=true; staticGroup.add(m);
  }
}

/* ---------------- DOORWAYS BETWEEN ROOMS ---------------- */
function buildDoorways(){
  const N=TRACK.N, OPEN=214, TOP=196;
  ZONES.forEach((z,zi)=>{
    if(zi===0)return;                                   // the start gantry stands at the garage door
    const prev=ZONES[zi-1], outside=!z.room||!prev.room;
    const f=trackFrame(z.s0), wl=wallLat(z.i0)+9, col=outside?0xfafcff:z.wall, trim=outside?0x35b8ff:z.trim;
    f.add(rbox(24,WALL_H,APRON+30-OPEN,col,0,0,-(OPEN+APRON+30)/2,5));             // inner pier
    f.add(rbox(24,WALL_H,wl-OPEN,col,0,0,(OPEN+wl)/2,5));                           // outer pier
    f.add(rbox(24,WALL_H-TOP,APRON+30+wl,col,0,TOP,(wl-APRON-30)/2,5));             // lintel
    f.add(rbox(30,TOP,12,trim,0,0,-OPEN+4,4), rbox(30,TOP,12,trim,0,0,OPEN-4,4), rbox(30,12,OPEN*2,trim,0,TOP-10,0,4));
    const sign=new THREE.Mesh(new THREE.PlaneGeometry(300,34),new THREE.MeshStandardMaterial({map:signTex(z.name.toUpperCase(),{w:1024,h:116,bg:"#10244d",fg:"#ffd23f",size:92}),roughness:0.6}));
    sign.rotation.y=-Math.PI/2; sign.position.set(-12.6,TOP+8+13,0); f.add(sign);
    f.add(rbox(4,40,308,0xffd23f,-10,TOP+5,0,3));
  });
}

/* ---------------- START GANTRY ---------------- */
function buildGantry(){
  const f=trackFrame(0), Z=228;
  for(const sg of [-1,1]){
    f.add(rbox(30,176,30,0xff3b4e,0,0,sg*Z,6), rbox(40,12,40,0xffd23f,0,176,sg*Z,4), rbox(44,10,44,0x10244d,0,0,sg*Z,3));
  }
  f.add(rbox(26,30,Z*2+30,0x2a6dff,0,146,0,8));
  f.add(rbox(8,58,400,0x10244d,0,176,0,6));
  const banner=canvasTexWH(1024,148,(c,w,h)=>{
    c.fillStyle="#ffffff";c.fillRect(0,0,w,h);
    for(let x=0;x<w;x+=37)for(let y=0;y<h;y+=37){ if((x/37+y/37)%2&&(x<148||x>w-185)){c.fillStyle="#14181f";c.fillRect(x,y,37,37);} }
    c.font=FONT_3D.replace("%",96);c.textAlign="center";c.textBaseline="middle";c.lineJoin="round";
    c.lineWidth=16;c.strokeStyle="#10244d";c.strokeText("LAXFOO RACING",w/2,h/2+6);c.fillStyle="#ff8a1f";c.fillText("LAXFOO RACING",w/2,h/2+6);
  });
  for(const dir of [-1,1]){
    const b=new THREE.Mesh(new THREE.PlaneGeometry(392,52),new THREE.MeshStandardMaterial({map:banner,roughness:0.55}));
    b.rotation.y=dir*Math.PI/2; b.position.set(dir*4.4,205,0); f.add(b);
  }
  // traffic lights (live: the countdown drives them)
  const lf=trackFrame(0,0,liveGroup);
  lf.add(rbox(18,30,126,0x14181f,0,112,0,6));
  START_LIGHTS=[-40,0,40].map(z=>{
    const m=new THREE.Mesh(new THREE.SphereGeometry(10,16,12),new THREE.MeshStandardMaterial({color:0x30343c,roughness:0.35,emissive:0x000000}));
    m.position.set(-9,127,z); lf.add(m); return m;
  });
  // balloons on the towers
  const cols=[0xff4d6d,0xffd23f,0x35b8ff,0x3ddc6f,0xb56cff,0xff8a1f], bl=[];
  for(const sg of [-1,1])for(let k=0;k<3;k++){
    const g=new THREE.Group(), c=cols[(k+(sg>0?3:0))%6];
    const b=new THREE.Mesh(GEO("balloon",()=>new THREE.SphereGeometry(18,16,14)),M(c,0.25,0,{emissive:c,emissiveIntensity:0.12}));
    b.scale.y=1.22; b.position.y=70+k*14; g.add(b, tube(0.7,0.7,52+k*14,0xffffff,0,0,0,4));
    g.position.set(0,188,sg*Z+(k-1)*14); g.userData.ph=Math.random()*TAU; lf.add(g); bl.push(g);
  }
  ANIM.push(t=>{ for(const g of bl){ g.rotation.z=0.12*Math.sin(t*1.3+g.userData.ph); g.rotation.x=0.1*Math.sin(t*1.7+g.userData.ph*2); } });
}
// 0 = dark, 1..3 = that many reds, 4 = all green
function setStartLights(n){
  START_LIGHTS.forEach((m,i)=>{
    const on=n===4||i<n, c=n===4?0x2bff6a:0xff2b3d;
    m.material.emissive.setHex(on?c:0x000000); m.material.emissiveIntensity=on?2.4:0; m.material.color.setHex(on?c:0x30343c);
  });
}

/* ---------------- BOOST PADS, RAMPS, ITEM BOXES ---------------- */
const padMats=[];
function buildPads(){
  for(const p of PADS){
    const tex=TEX.boost.clone(); tex.needsUpdate=true; tex.repeat.set(1,1);
    const mat=new THREE.MeshStandardMaterial({map:tex,emissiveMap:tex,emissive:0xffffff,emissiveIntensity:0.75,roughness:0.4});
    const m=new THREE.Mesh(new THREE.PlaneGeometry(116,116),mat);
    m.rotation.set(-Math.PI/2,0,-Math.PI/2); m.position.y=1.7; m.receiveShadow=true;
    const f=trackFrame(p.s,0,liveGroup); f.position.set(p.x,0,p.y); f.add(m);
    f.add(rbox(124,3,8,0xffffff,0,0.6,-62,1.4), rbox(124,3,8,0xffffff,0,0.6,62,1.4));
    padMats.push(mat);
  }
  ANIM.push((t,dt)=>{ for(const m of padMats){ m.map.offset.y=-(t*1.6%1); m.emissiveIntensity=0.7+0.35*Math.sin(t*9); } });
}
function buildRamps(){
  for(const r of RAMPS){
    const f=trackFrame(r.s), L=r.len/2, W=r.w/2, H=r.h;
    // sloped deck with chevrons
    const g=new THREE.BufferGeometry();
    g.setAttribute("position",new THREE.Float32BufferAttribute([-L,1,-W, L,H,-W, L,H,W,  -L,1,-W, L,H,W, -L,1,W],3));
    g.setAttribute("uv",new THREE.Float32BufferAttribute([0,0,1.5,0,1.5,2, 0,0,1.5,2,0,2],2)); g.computeVertexNormals();
    const tex=TEX.chevron.clone(); tex.needsUpdate=true;
    const deck=new THREE.Mesh(g,new THREE.MeshStandardMaterial({map:tex,roughness:0.5,side:THREE.DoubleSide})); deck.receiveShadow=true; deck.castShadow=true; f.add(deck);
    // sides + lip
    const s=new THREE.BufferGeometry();
    s.setAttribute("position",new THREE.Float32BufferAttribute([-L,0,-W, L,0,-W, L,H,-W,  -L,0,W, L,H,W, L,0,W,  L,0,-W, L,0,W, L,H,W,  L,0,-W, L,H,W, L,H,-W],3));
    s.computeVertexNormals();
    const side=new THREE.Mesh(s,M(0x2a6dff,0.5,0,{side:THREE.DoubleSide})); side.castShadow=true; f.add(side);
    f.add(rbox(8,6,r.w+8,0xffffff,L-2,H-3,0,2));
  }
}
// rainbow glass cubes with a white "?" on every face
const qmarkMat=new THREE.MeshBasicMaterial({map:canvasTex(128,(c,s)=>{
  c.clearRect(0,0,s,s); c.strokeStyle="rgba(255,255,255,.95)"; c.lineWidth=9; c.lineJoin="round"; c.strokeRect(8,8,s-16,s-16);
  c.font=FONT_3D.replace("%",96); c.textAlign="center"; c.textBaseline="middle";
  c.lineWidth=14; c.strokeStyle="rgba(16,36,77,.9)"; c.strokeText("?",s/2,s/2+8); c.fillStyle="#fff"; c.fillText("?",s/2,s/2+8);
}),transparent:true,depthWrite:false});
function buildItemBoxes(){
  const geo=new THREE.BoxGeometry(32,32,32), face=new THREE.BoxGeometry(32.6,32.6,32.6);
  ITEM_SPOTS.forEach((b,k)=>{
    const glass=new THREE.MeshStandardMaterial({color:0xffffff,roughness:0.08,metalness:0.1,transparent:true,opacity:0.82,emissive:0xffffff,emissiveIntensity:0.5});
    const m=new THREE.Mesh(geo,glass); m.castShadow=true; m.add(new THREE.Mesh(face,qmarkMat));
    m.position.set(b.x,26,b.y); m.userData.ph=k*0.9; liveGroup.add(m); b.mesh=m; b.glass=glass;
  });
  ANIM.push((t,dt)=>{
    for(const b of ITEM_SPOTS){ const m=b.mesh; if(!m.visible)continue; const ph=m.userData.ph;
      b.glass.color.setHSL((t*0.18+ph*0.13)%1,0.95,0.6); b.glass.emissive.copy(b.glass.color);
      m.rotation.y=t*1.5+ph; m.rotation.x=0.35*Math.sin(t*1.1+ph); m.position.y=26+4*Math.sin(t*2.6+ph); }
  });
}

/* ================================================================
   PROPS — everything is built at RC scale (1 unit is about 1 cm), facing +Z,
   standing on y=0. Rounded shapes, bright toy colours.
   ================================================================ */
const C={wood:0xc7823f,woodD:0x8a5630,woodL:0xe6ab68,white:0xffffff,cream:0xfff3d6,red:0xff4d4d,blue:0x35b8ff,navy:0x23408f,yellow:0xffd23f,
  orange:0xff8a1f,green:0x3ddc6f,leaf:0x5cc24a,leafD:0x3f9f3c,leafL:0x86d95a,purple:0xb56cff,pink:0xff7eb6,teal:0x19d3c5,mint:0x7fe0c8,
  grey:0x9aa6b5,dark:0x2b3038,black:0x16181d,terra:0xd9703f,skin:0xf1c7a0,brown:0xa9703f,sand:0xf4dca6,bark:0x8f5f33};
const STEEL=M(0xd5dbe2,0.3,0.8), RUBBER=M(0x1b1d22,0.92);
const CARD=new THREE.MeshStandardMaterial({map:TEX.cardboard,roughness:0.9});
// deterministic layout so the house looks the same every visit
let _seed=20260915;
const wr=(a=0,b=1)=>{ _seed|=0; _seed=_seed+0x6D2B79F5|0; let t=Math.imul(_seed^_seed>>>15,1|_seed); t=t+Math.imul(t^t>>>7,61|t)^t; return a+(((t^t>>>14)>>>0)/4294967296)*(b-a); };
const wpick=a=>a[Math.floor(wr(0,a.length))];
const tilt=(m,rx=0,ry=0,rz=0)=>{m.rotation.set(rx,ry,rz);return m;};
const deep=(g,d)=>{g.userData.depth=d;return g;};
// plain box (cheap) and squashed sphere, both sitting on y
const bx=(w,h,d,mat,x=0,y=0,z=0)=>mk(GEO(`bx|${w}|${h}|${d}`,()=>{const g=new THREE.BoxGeometry(w,h,d);g.translate(0,h/2,0);return g;}),mat,x,y,z);
const blob=(rx,ry,rz,mat,x=0,y=0,z=0,seg=14)=>{const m=mk(GEO("sp1|"+seg,()=>new THREE.SphereGeometry(1,seg,Math.max(8,Math.round(seg*0.75)))),mat,x,y+ry,z);m.scale.set(rx,ry,rz);return m;};
// a round bar between two points
function bar(a,b,r,mat){
  const A=new THREE.Vector3(...a),B=new THREE.Vector3(...b),len=A.distanceTo(B);
  const m=mk(GEO(`bar|${r}|${Math.round(len*10)}`,()=>new THREE.CylinderGeometry(r,r,len,8)),mat);
  m.position.copy(A).add(B).multiplyScalar(0.5); m.quaternion.setFromUnitVectors(new THREE.Vector3(0,1,0),B.sub(A).normalize()); return m;
}
// a picture on a plane facing +Z
const card=(w,h,mat,x=0,y=0,z=0)=>{const m=mk(GEO(`pl|${w}|${h}`,()=>new THREE.PlaneGeometry(w,h)),mat,x,y,z);m.castShadow=false;return m;};
const _letters=new Map();
function letterMat(ch,col){
  const key=ch+col; let m=_letters.get(key);
  if(!m){ m=new THREE.MeshStandardMaterial({roughness:0.45,map:canvasTex(128,(c,s)=>{
      c.fillStyle=col;c.fillRect(0,0,s,s); c.strokeStyle="rgba(255,255,255,.85)";c.lineWidth=10;c.strokeRect(9,9,s-18,s-18);
      c.font=FONT_3D.replace("%",88);c.textAlign="center";c.textBaseline="middle";c.fillStyle="#fff";c.fillText(ch,s/2,s/2+6);})}); _letters.set(key,m); }
  return m;
}
Object.assign(TEX,{
  beach:canvasTex(128,(c,s)=>{["#ff4d4d","#ffffff","#35b8ff","#ffd23f","#ffffff","#3ddc6f"].forEach((k,i)=>{c.fillStyle=k;c.fillRect(i*s/6,0,s/6+1,s);});}),
  tv:canvasTexWH(256,140,(c,w,h)=>{
    const g=c.createLinearGradient(0,0,0,h*0.6);g.addColorStop(0,"#2a8cff");g.addColorStop(1,"#bfe8ff");c.fillStyle=g;c.fillRect(0,0,w,h);
    c.fillStyle="#4fc45a";c.fillRect(0,h*0.58,w,h); c.fillStyle="#4a5670";c.beginPath();c.moveTo(w*0.42,h*0.58);c.lineTo(w*0.58,h*0.58);c.lineTo(w*0.95,h);c.lineTo(w*0.05,h);c.fill();
    c.fillStyle="#ff4d4d";c.fillRect(w*0.44,h*0.7,w*0.12,h*0.14); c.fillStyle="#ffd23f";c.fillRect(w*0.6,h*0.62,w*0.06,h*0.07);
    c.font=FONT_3D.replace("%",26);c.fillStyle="#fff";c.textAlign="left";c.fillText("LAXFOO TV",10,30);
  }),
  art:[["#ffd23f","#ff8a1f"],["#35b8ff","#3ddc6f"],["#ff7eb6","#b56cff"]].map(([a,b])=>canvasTex(128,(c,s)=>{
    c.fillStyle=a;c.fillRect(0,0,s,s); c.fillStyle=b;c.beginPath();c.moveTo(0,s);c.lineTo(s*0.4,s*0.35);c.lineTo(s*0.7,s*0.7);c.lineTo(s*0.85,s*0.5);c.lineTo(s,s*0.8);c.lineTo(s,s);c.fill();
    c.fillStyle="#fff";c.beginPath();c.arc(s*0.76,s*0.24,s*0.11,0,TAU);c.fill(); })),
});

const P={
  cone:()=>group(0,0,0, rbox(32,4,32,C.orange,0,0,0,2), spike(12,44,C.orange,0,3,0), tube(7.5,9.6,8,C.white,0,13,0)),
  tires:(n=3)=>{const g=group(0,0,0); for(let i=0;i<n;i++)g.add(hoop(25,11,RUBBER,wr(-2,2),11+i*21,wr(-2,2))); return g;},
  drum:(c=C.blue)=>group(0,0,0, tube(22,22,62,c,0,0,0,18), hoop(22.6,1.7,STEEL,0,20,0), hoop(22.6,1.7,STEEL,0,42,0), tube(19,19,2,M(c,0.4,0.3),0,61,0)),
  toolChest:()=>{ const g=group(0,0,0, rbox(96,84,50,C.red,0,10,0,5), rbox(100,12,54,0xd93636,0,94,0,4));
    for(let i=0;i<4;i++)g.add(bx(84,3,3,STEEL,0,26+i*18,25));
    for(const x of [-38,38])for(const z of [-18,18])g.add(orb(6,RUBBER,x,0,z,10)); return deep(g,54); },
  workbench:()=>{ const g=group(0,0,0, rbox(230,9,74,C.woodL,0,96,0,3), rbox(210,5,60,C.wood,0,30,0,2), rbox(230,60,5,C.wood,0,105,-34,2));
    for(const x of [-104,104])for(const z of [-28,28])g.add(rbox(11,96,11,C.woodD,x,0,z,2));
    g.add(rbox(54,24,26,C.blue,-66,105,0,4), bx(30,3,4,STEEL,-66,129,0));
    [C.red,C.yellow,C.green].forEach((c,i)=>g.add(tube(11,11,22,C.white,30+i*27,105,6,12), tube(11.4,11.4,3,c,30+i*27,126,6,12)));
    g.add(P.box(50,40,44).translateX(-50).translateY(35), P.box(40,30,36).translateX(40).translateY(35)); return deep(g,74); },
  box:(w=60,h=50,d=50)=>{ const g=group(0,0,0, mk(GEO(`cb|${w}|${h}|${d}`,()=>{const q=new THREE.BoxGeometry(w,h,d);q.translate(0,h/2,0);return q;}),CARD)); g.add(bx(w*0.16,h+0.6,d+0.6,0xe8d2a6,0,0,0)); return deep(g,d); },
  ball:(kind="basket")=>{ const col={basket:C.orange,soccer:C.white,play:C.red,lax:C.yellow}[kind], r={basket:15,soccer:13.5,play:18,lax:7.5}[kind];
    const g=group(0,0,0, orb(r,M(col,0.55),0,0,0,18)); if(kind==="basket")g.add(tilt(hoop(r+0.2,0.7,C.black,0,r,0),0,0,0), tilt(hoop(r+0.2,0.7,C.black,0,r,0),Math.PI/2,0,0)); return g; },
  skateboard:(c=C.purple)=>{ const g=group(0,0,0, rbox(92,3.5,26,c,0,9,0,1.7)); for(const x of [-30,30])for(const z of [-10,10])g.add(orb(4.6,C.white,x,0,z,10)); for(const x of [-30,30])g.add(bx(6,4,22,STEEL,x,5,0)); return g; },
  laxGoal:()=>{ const o=M(C.orange,0.45), g=group(0,0,0, bar([-92,0,0],[-92,184,0],4,o), bar([92,0,0],[92,184,0],4,o), bar([-94,184,0],[94,184,0],4,o), bar([-92,0,0],[0,0,-170],4,o), bar([92,0,0],[0,0,-170],4,o));
    const net=new THREE.BufferGeometry();
    net.setAttribute("position",new THREE.Float32BufferAttribute([-92,0,0,-92,184,0,0,0,-170,  92,0,0,0,0,-170,92,184,0,  -92,184,0,92,184,0,0,0,-170],3));
    net.setAttribute("uv",new THREE.Float32BufferAttribute([0,0,0,6,6,0, 0,0,6,0,0,6, 0,6,6,6,3,0],2)); net.computeVertexNormals();
    const nt=TEX.net.clone(); nt.needsUpdate=true;
    const m=new THREE.Mesh(net,new THREE.MeshStandardMaterial({map:nt,transparent:true,side:THREE.DoubleSide,roughness:0.9,alphaTest:0.25})); g.add(m); return g; },
  ballBucket:()=>{ const g=group(0,0,0, tube(24,19,32,C.blue,0,0,0,16), hoop(24,1.6,C.white,0,31,0));
    for(let i=0;i<9;i++){const a=i/9*TAU; g.add(orb(7.5,wpick([C.white,C.yellow,C.orange,C.green]),Math.cos(a)*(i%2?13:5),26+(i%3)*3,Math.sin(a)*(i%2?13:5),10));} return g; },
  laxStick:(c=C.red)=>group(0,0,0, tube(1.7,1.7,104,STEEL,0,0,0,6), blob(10,14,3.2,c,0,102,0,10), blob(7,10.5,3.6,C.white,0,105,0,10)),
  bed:()=>{ const g=group(0,0,0, rbox(250,30,196,C.woodL,0,14,0,6), rbox(240,26,186,C.white,0,44,0,12), rbox(246,12,124,C.blue,0,64,32,6), rbox(246,6,26,C.white,0,70,-28,3),
      rbox(86,16,44,C.white,-58,68,-66,8), rbox(86,16,44,0xffe9a8,58,68,-66,8), rbox(256,128,14,C.woodD,0,0,-101,6));
    for(const x of [-112,112])for(const z of [-86,86])g.add(rbox(12,14,12,C.woodD,x,0,z,2));
    for(let i=0;i<5;i++)g.add(blob(7,7,1,C.yellow,-90+i*45,76,wr(0,60),8)); return deep(g,200); },
  nightstand:()=>deep(group(0,0,0, rbox(58,62,52,C.woodL,0,0,0,5), bx(44,3,2,C.woodD,0,40,26), orb(3,C.yellow,0,26,27,8),
      tube(11,13,6,C.dark,0,62,0,12), tube(2.2,2.2,30,STEEL,0,68,0,6), tube(13,24,26,glow(0xffe6a8,1.1),0,94,0,16)),52),
  block:(ch,col)=>{ const m=mk(GEO("blk",()=>{const g=new THREE.BoxGeometry(38,38,38);g.translate(0,19,0);return g;}),letterMat(ch,col)); return group(0,0,0,m); },
  teddy:()=>group(0,0,0, blob(21,23,18,C.brown,0,0,0), orb(15.5,C.brown,0,37,2), orb(5.6,C.brown,-12,60,0,10), orb(5.6,C.brown,12,60,0,10),
      blob(7.5,6,5.5,C.cream,0,41,13,10), orb(2.2,C.black,0,49,17.5,8), orb(1.9,C.black,-6.5,55,13,8), orb(1.9,C.black,6.5,55,13,8),
      blob(7.5,7.5,12,C.brown,-13,0,15,10), blob(7.5,7.5,12,C.brown,13,0,15,10), blob(6.5,12,6.5,C.brown,-22,21,4,10), blob(6.5,12,6.5,C.brown,22,21,4,10),
      blob(12,13,3,C.cream,0,8,16.5,10), tilt(rbox(22,7,5,C.red,0,35,13,2.4),0,0,0.2)),
  beachBall:()=>{ const m=mk(GEO("beach",()=>new THREE.SphereGeometry(28,22,16)),new THREE.MeshStandardMaterial({map:TEX.beach,roughness:0.3}),0,28,0); m.rotation.set(0.5,0.3,0.4); return group(0,0,0,m); },
  rocket:()=>{ const g=group(0,0,0, tube(13,13,46,C.white,0,16,0), spike(13,26,C.red,0,62,0), tube(13.5,13.5,6,C.red,0,24,0), orb(5.2,C.blue,0,38,9.6,10), spike(8,14,C.orange,0,2,0,10));
    for(let i=0;i<3;i++){const a=i/3*TAU+0.5, f=rbox(4,26,18,C.red,Math.cos(a)*16,0,Math.sin(a)*16,2); f.rotation.y=Math.PI/2-a; g.add(f);} return g; },
  books:(n=4)=>{ const g=group(0,0,0); for(let i=0;i<n;i++)g.add(tilt(rbox(40-i*2,8,30,wpick([C.red,C.blue,C.yellow,C.green,C.purple,C.orange]),wr(-2,2),i*8,wr(-2,2),1.6),0,wr(-0.3,0.3),0)); return g; },
  chair:(c=C.woodL)=>{ const g=group(0,0,0, rbox(48,6,46,c,0,52,0,3), rbox(48,64,6,c,0,58,-20,3)); for(const x of [-20,20])for(const z of [-18,18])g.add(rbox(6,54,6,C.woodD,x,0,z,2)); return deep(g,46); },
  table:(w=200,d=110,h=92,c=C.woodL)=>{ const g=group(0,0,0, rbox(w,10,d,c,0,h-10,0,4)); for(const x of [-1,1])for(const z of [-1,1])g.add(rbox(16,h-10,16,C.woodD,x*(w/2-20),0,z*(d/2-18),3)); return deep(g,d); },
  fridge:()=>{ const g=group(0,0,0, rbox(98,216,86,M(0xeef2f6,0.35,0.3),0,0,0,8), bx(94,2.5,2,C.grey,0,138,43), rbox(5,44,5,STEEL,-36,150,44,2), rbox(5,60,5,STEEL,-36,62,44,2));
    const mg=[C.red,C.yellow,C.blue,C.green,C.pink,C.orange]; for(let i=0;i<9;i++)g.add(rbox(10,10,2,mg[i%6],wr(-18,38),wr(40,128),43.4,1)); return deep(g,86); },
  counter:(len=200,kind="sink")=>{ const g=group(0,0,0, rbox(len,100,70,C.mint,0,0,0,4), rbox(len+8,8,78,C.white,0,100,0,3)), n=Math.round(len/50), dw=len/n;
    for(let i=0;i<n;i++){const x=-len/2+dw*(i+0.5); g.add(rbox(dw-8,72,3,0xa5efdd,x,16,34.5,2), orb(2.6,C.yellow,x+dw*0.3,62,36.5,8));}
    if(kind==="sink")g.add(rbox(64,3,42,STEEL,0,106.4,2,2), tube(2.6,2.6,26,STEEL,0,108,-24,8), bx(3.5,3.5,20,STEEL,0,131,-15), rbox(34,24,22,C.red,-len/2+34,108,0,5), tube(15,15,18,STEEL,len/2-30,108,0,14));
    if(kind==="stove"){ g.add(rbox(len-8,3,70,C.dark,0,107,0,1.4)); for(const x of [-22,22])for(const z of [-17,17])g.add(tube(11,11,1.6,x<0&&z>0?glow(0xff5a2a,1.2):C.black,x,110,z,16)); g.add(rbox(len-24,54,3,C.dark,0,20,34.8,2), tube(17,17,20,M(0xff6a4d,0.4),-22,111.6,17,16)); }
    return deep(g,78); },
  trash:()=>deep(group(0,0,0, tube(25,21,72,STEEL,0,0,0,18), tube(26,26,5,C.dark,0,72,0,18), bx(14,4,10,C.dark,0,0,23)),52),
  dogBowl:()=>group(0,0,0, tube(21,26,12,C.red,0,0,0,18), tube(18,18,2,C.brown,0,11,0,16)),
  bone:()=>group(0,0,0, rbox(30,7,7,C.white,0,1,0,3), orb(5,C.white,-16,0,4,8), orb(5,C.white,-16,0,-4,8), orb(5,C.white,16,0,4,8), orb(5,C.white,16,0,-4,8)),
  apple:(c=C.red)=>group(0,0,0, blob(10,9.5,10,c,0,0,0,12), tube(0.9,0.9,6,C.bark,0,17,0,5), blob(4,1.5,2.4,C.leaf,4,20,0,6)),
  cereal:()=>{ const g=group(0,0,0, rbox(28,40,11,C.yellow,0,0,0,1.6)); g.add(card(24,16,new THREE.MeshStandardMaterial({map:signTex("FOO-Os",{w:256,h:170,bg:"#ff4d4d",fg:"#fff",size:70}),roughness:0.6}),0,24,5.7)); g.add(orb(6,C.orange,0,5,5.4,10)); return g; },
  couch:(w=250,c=C.teal,c2=0x5ae6da)=>{ const g=group(0,0,0, rbox(w,34,100,c,0,8,0,10), rbox(w,84,28,c,0,8,-36,12), rbox(34,62,100,c,-(w/2-17),8,0,12), rbox(34,62,100,c,(w/2-17),8,0,12));
    const n=Math.max(1,Math.round((w-68)/92)), cw=(w-68)/n; for(let i=0;i<n;i++)g.add(rbox(cw-4,16,66,c2,-(w-68)/2+cw*(i+0.5),40,10,7));
    g.add(tilt(rbox(36,32,12,C.yellow,-(w/2-54),54,-14,6),-0.25,0,0.12)); if(n>1)g.add(tilt(rbox(36,32,12,C.pink,(w/2-54),54,-14,6),-0.25,0,-0.12));
    for(const x of [-(w/2-14),(w/2-14)])for(const z of [-40,40])g.add(tube(4,3,8,C.woodD,x,0,z,8)); return deep(g,100); },
  coffeeTable:()=>{ const g=P.table(130,70,44,C.wood); g.add(tube(7,6,11,C.white,-30,44,6,12), rbox(26,4,11,C.dark,24,44,-8,1.6), P.books(2).translateX(30).translateY(44).translateZ(14)); return g; },
  tv:()=>{ const g=group(0,0,0, rbox(196,52,46,C.woodD,0,0,0,5), rbox(64,4,26,C.black,0,52,0,2), bx(10,14,6,C.black,0,54,0), rbox(182,104,7,C.black,0,66,0,3));
    g.add(card(170,93,new THREE.MeshStandardMaterial({map:TEX.tv,emissive:0xffffff,emissiveMap:TEX.tv,emissiveIntensity:0.9,roughness:0.3}),0,118,3.8));
    for(const x of [-60,0,60])g.add(bx(52,34,2,C.wood,x,9,23.4)); return deep(g,46); },
  bookshelf:()=>{ const g=group(0,0,0, bx(124,224,6,C.woodD,0,0,-14), bx(6,224,34,C.wood,-59,0,0), bx(6,224,34,C.wood,59,0,0)), cols=[C.red,C.blue,C.yellow,C.green,C.purple,C.orange,C.pink,C.teal,C.white];
    for(let s=0;s<5;s++){ const y=s*54; g.add(bx(118,4,32,C.wood,0,y,1)); if(s===4)break; let x=-54; while(x<46){const w=wr(7,13),h=wr(30,44); g.add(bx(w,h,22,wpick(cols),x+w/2,y+4,3)); x+=w+0.8;} }
    g.add(P.rocket().translateY(220).translateX(-26), blob(12,12,12,C.blue,24,220,0,12)); return deep(g,34); },
  lamp:()=>deep(group(0,0,0, tube(20,22,5,C.dark,0,0,0,16), tube(2.6,2.6,170,STEEL,0,5,0,8), tube(22,38,42,glow(0xffe6a8,1.0),0,158,0,18)),76),
  plant:(k=1)=>{ const g=group(0,0,0, tube(25,18,36,C.terra,0,0,0,16), tube(27,27,6,C.terra,0,34,0,16), tube(23,23,2,0x5a3a22,0,38,0,14));
    for(let i=0;i<8;i++){ const piv=new THREE.Group(); piv.position.y=38; piv.rotation.y=-(i/8*TAU+wr(-0.2,0.2)); const lf=blob(9,36+wr(-6,16),3.5,wpick([C.leaf,C.leafD,C.leafL]),10,0,0,10); lf.rotation.z=-wr(0.3,0.75); piv.add(lf); g.add(piv); }
    g.add(blob(8,44,4,C.leaf,0,38,0,10)); g.scale.setScalar(k); return deep(g,60*k); },
  coatRack:()=>{ const g=group(0,0,0, tube(22,25,5,C.woodD,0,0,0,16), tube(3,3,190,C.woodD,0,5,0,8), orb(5,C.woodD,0,193,0,10));
    for(let i=0;i<4;i++){const a=i/4*TAU+0.4; g.add(bar([0,176,0],[Math.cos(a)*18,186,Math.sin(a)*18],1.8,M(C.woodD)));}
    g.add(rbox(44,74,14,C.blue,16,96,6,7), blob(15,9,15,C.red,-15,180,10,12), rbox(34,3,18,C.red,-15,180,22,1.4), rbox(12,90,5,C.yellow,-12,88,-12,2.4)); return deep(g,50); },
  shoe:(c=C.red)=>group(0,0,0, rbox(42,6,17,C.white,0,0,0,3), blob(16,9.5,8,c,-4,4,0,10), blob(9.5,6.5,8,c,11,4,0,10), bx(12,2,10,C.white,3,13,0)),
  backpack:(c=C.red)=>deep(group(0,0,0, rbox(48,60,28,c,0,0,0,11), rbox(36,26,9,M(c,0.8),0,6,15,5), bx(30,2,2,STEEL,0,34,19.6), rbox(8,50,6,C.dark,-14,6,-15,3), rbox(8,50,6,C.dark,14,6,-15,3)),28),
  stairs:(n=8)=>{ const g=group(0,0,0), x0=-n*17+17; for(let k=0;k<n;k++){ g.add(bx(34,(k+1)*24,130,C.cream,x0+k*34,0,0), rbox(38,5,134,C.wood,x0+k*34,(k+1)*24,0,2)); if(k%2===0)g.add(tube(2.6,2.6,62,C.white,x0+k*34,(k+1)*24+5,60,6)); }
    g.add(bar([x0-10,24+62,60],[x0+(n-1)*34+10,n*24+72,60],3.4,M(C.woodD))); return deep(g,134); },
  picnic:()=>{ const g=group(0,0,0, rbox(190,8,84,C.red,0,84,0,3), rbox(190,6,26,C.woodL,0,48,64,3), rbox(190,6,26,C.woodL,0,48,-64,3)), w=M(C.woodD);
    for(const x of [-74,74])g.add(bar([x,0,-72],[x,84,-22],4,w), bar([x,0,72],[x,84,22],4,w), bar([x,48,-76],[x,48,76],3.4,w));
    g.add(tube(13,10,16,C.white,-40,92,0,14), tube(6,6,20,C.yellow,30,92,10,10), tube(6,6,20,C.red,46,92,-6,10)); return g; },
  bbq:()=>{ const g=group(0,0,0, blob(37,24,37,C.black,0,70,0,18), blob(37,23,37,C.red,0,94,0,18), rbox(18,5,6,C.woodD,0,138,0,2), tube(40,40,3,STEEL,0,92,0,20)), s=M(0xb8c0c8,0.35,0.7);
    g.add(bar([-24,0,18],[-14,76,10],2.6,s), bar([24,0,18],[14,76,10],2.6,s), bar([0,0,-30],[0,76,-14],2.6,s), orb(7,RUBBER,-24,0,18,10), orb(7,RUBBER,24,0,18,10)); return g; },
  doghouse:()=>{ const g=group(0,0,0, rbox(112,78,126,C.red,0,0,0,7), rbox(134,34,142,C.woodD,0,74,0,16), rbox(86,28,136,C.woodD,0,100,0,13), rbox(46,54,3,C.black,0,0,62.2,20));
    g.add(card(44,14,new THREE.MeshStandardMaterial({map:signTex("FOO",{w:256,h:84,bg:"#fff3d6",fg:"#ff4d4d",stroke:"#8a5630",size:70}),roughness:0.7}),0,64,63.6)); return g; },
  trampoline:()=>{ const g=group(0,0,0, hoop(100,7,C.teal,0,46,0), tube(95,95,2,C.black,0,44,0,30), hoop(98,10,C.blue,0,50,0)); for(let i=0;i<6;i++){const a=i/6*TAU; g.add(tube(3,3,46,STEEL,Math.cos(a)*98,0,Math.sin(a)*98,6));} return g; },
  sandbox:()=>{ const g=group(0,0,0, rbox(200,10,200,C.sand,0,3,0,3), rbox(214,18,14,C.woodL,0,0,100,4), rbox(214,18,14,C.woodL,0,0,-100,4), rbox(14,18,214,C.woodL,100,0,0,4), rbox(14,18,214,C.woodL,-100,0,0,4));
    g.add(tube(16,12,24,C.red,46,13,36,14), hoop(16,1.3,C.white,46,37,36), tube(15,17,22,0xe9cd8f,-30,13,-20,14), spike(11,16,0xe9cd8f,-30,35,-20,12), tube(11,13,16,0xe9cd8f,-62,13,-4,12), spike(8,12,0xe9cd8f,-62,29,-4,10),
      tilt(rbox(8,34,3,C.blue,10,13,54,1.4),-1.1,0.4,0), blob(9,7,9,C.yellow,60,13,-50,10)); return g; },
  gnome:()=>group(0,0,0, tube(13,17,27,C.blue,0,0,0,14), orb(11,C.skin,0,24,0,12), spike(12.5,36,C.red,0,39,0,14), blob(9.5,11,5.5,C.white,0,15,9,10), orb(3.2,0xf0a58a,0,31,10.5,8), bx(22,5,14,C.dark,0,0,4)),
  mushroom:(k=1)=>{ const g=group(0,0,0, tube(6,7.6,17,C.cream,0,0,0,10), blob(18,11,18,C.red,0,12,0,14)); for(let i=0;i<5;i++){const a=i/5*TAU; g.add(blob(3.4,1.6,3.4,C.white,Math.cos(a)*10,29.5-(i%2)*1.5,Math.sin(a)*10,8));} g.add(blob(3.6,1.6,3.6,C.white,0,32.4,0,8)); g.scale.setScalar(k); return g; },
  bush:(k=1)=>{ const g=group(0,0,0, blob(34,28,30,C.leaf,0,0,0,12), blob(26,22,24,C.leafD,26,0,10,12), blob(24,20,24,C.leafL,-24,0,-6,12), blob(20,18,20,C.leaf,4,22,-4,10)); g.scale.setScalar(k); return g; },
  tree:(k=1)=>{ const g=group(0,0,0, tube(22,34,300,C.bark,0,0,0,10), bar([0,230,0],[90,300,20],9,M(C.bark)), bar([0,250,0],[-80,320,-30],8,M(C.bark)));
    const cs=[[0,330,0,190],[130,300,40,140],[-130,310,-30,150],[30,420,-90,150],[-40,440,80,150],[60,480,10,130]];
    cs.forEach(([x,y,z,r],i)=>g.add(blob(r,r*0.82,r,[C.leaf,C.leafD,C.leafL,C.leaf,C.leafD,C.leafL][i],x,y-r*0.3,z,14))); g.scale.setScalar(k); return g; },
  sunflower:()=>{ const g=group(0,0,0, tube(2.6,3,112,C.leafD,0,0,0,6), blob(12,3,5,C.leaf,10,40,0,8), blob(12,3,5,C.leaf,-10,64,0,8));
    const head=group(0,116,4, tilt(tube(15,15,5,0x6b4423,0,0,0,14),Math.PI/2,0,0)); for(let i=0;i<12;i++){const a=i/12*TAU; head.add(blob(6,10,2,C.yellow,Math.cos(a)*20,Math.sin(a)*20-10+2.5,0,8).rotateZ(a-Math.PI/2));} head.rotation.x=-0.25; g.add(head); return g; },
  flowerPot:()=>{ const g=group(0,0,0, tube(17,12,24,C.terra,0,0,0,14), tube(18.5,18.5,4,C.terra,0,22,0,14)); [[-6,C.pink],[6,C.yellow],[0,C.red]].forEach(([x,c],i)=>g.add(tube(1.3,1.3,20+i*5,C.leafD,x,24,i*3-3,5), orb(6.5,c,x,40+i*5,i*3-3,10), orb(2.6,C.yellow,x,47+i*5,i*3-3,8))); return g; },
  window:(accent)=>{ const g=group(0,0,0, rbox(156,122,7,C.white,0,92,0,3), card(140,106,glow(0x9fdcff,1.05),0,153,3.8), bx(4,106,2.4,C.white,0,100,3.2), bx(140,4,2.4,C.white,0,151,3.2), rbox(170,7,14,C.white,0,86,5,2));
    g.add(rbox(26,128,9,accent,-88,90,5,5), rbox(26,128,9,accent,88,90,5,5), tube(2.4,2.4,210,C.woodD,-105,224,6,6).rotateZ(-Math.PI/2)); return g; },
  picture:(i=0)=>group(0,0,0, rbox(74,60,5,C.woodD,0,116,0,2), card(62,48,new THREE.MeshStandardMaterial({map:TEX.art[i%3],roughness:0.7}),0,146,2.8)),
};

/* ---------------- LIVE PROPS (they move) ---------------- */
function buildPool(){
  const cx=POOL.x+POOL.w/2, cz=POOL.y+POOL.h/2, R=150;
  const g=group(cx,0,cz, hoop(R,26,C.blue,0,26,0), hoop(R,22,C.white,0,60,0), tube(R,R,4,0x2a8cff,0,0,0,40)); staticGroup.add(g);
  const t1=TEX.caustics.clone(); t1.needsUpdate=true; t1.repeat.set(2,2);
  const water=new THREE.Mesh(new THREE.CircleGeometry(R-6,44),new THREE.MeshStandardMaterial({map:t1,color:0xbfeaff,roughness:0.08,metalness:0.15,emissive:0x2a9cff,emissiveMap:t1,emissiveIntensity:0.35,transparent:true,opacity:0.9}));
  water.rotation.x=-Math.PI/2; water.position.set(cx,58,cz); water.receiveShadow=true; liveGroup.add(water);
  const duck=group(cx,56,cz, blob(22,15,28,C.yellow,0,0,0,14), orb(12.5,C.yellow,0,20,17,14), tilt(spike(5,11,C.orange,0,30,28,8),Math.PI/2,0,0), orb(1.8,C.black,-5,36,26,6), orb(1.8,C.black,5,36,26,6), tilt(blob(8,4,13,M(0xffc61a),0,11,-18,8),-0.5,0,0));
  const ring=group(cx,58,cz, hoop(34,11,C.pink,0,6,0));
  const ball=P.beachBall(); ball.scale.setScalar(0.8); ball.position.set(cx,54,cz);
  liveGroup.add(duck,ring,ball);
  ANIM.push((t,dt)=>{
    t1.offset.set(t*0.03,t*0.021);
    duck.position.set(cx+Math.cos(t*0.25)*70,56+1.8*Math.sin(t*2.2),cz+Math.sin(t*0.25)*70); duck.rotation.y=-t*0.25; duck.rotation.z=0.06*Math.sin(t*2.2);
    ring.position.set(cx+Math.cos(t*0.17+2.4)*84,58+1.4*Math.sin(t*1.9),cz+Math.sin(t*0.17+2.4)*84);
    ball.position.set(cx+Math.cos(-t*0.2+4)*40,54+1.6*Math.sin(t*2.5),cz+Math.sin(-t*0.2+4)*40); ball.rotation.y=t*0.3;
  });
}
function buildSwingSet(x,z,yaw){
  const s=M(0x35b8ff,0.4,0.2), g=group(x,0,z); g.rotation.y=yaw;
  for(const sx of [-150,150])g.add(bar([sx,0,-70],[sx,262,0],6,s), bar([sx,0,70],[sx,262,0],6,s), bar([sx,110,-41],[sx,110,41],4,s));
  g.add(bar([-164,262,0],[164,262,0],6.5,s)); staticGroup.add(g);
  const swings=[-62,62].map((sx,i)=>{ const p=new THREE.Group(); p.position.set(sx,262,0);
    p.add(tube(0.9,0.9,196,C.dark,-20,-196,0,4), tube(0.9,0.9,196,C.dark,20,-196,0,4), rbox(48,5,20,i?C.yellow:C.red,0,-200,0,2));
    const w=new THREE.Group(); w.position.set(x,0,z); w.rotation.y=yaw; w.add(p); liveGroup.add(w); return p; });
  ANIM.push(t=>{ swings[0].rotation.x=0.42*Math.sin(t*1.7); swings[1].rotation.x=0.3*Math.sin(t*1.7+1.9); });
}
function buildDog(x,z,yaw){
  const f=0xe9b36b, g=group(x,0,z, blob(23,30,21,f,0,0,0,14), orb(17,f,0,42,10,14), blob(9.5,7.5,11,C.cream,0,48,25,10), orb(3.4,C.black,0,55,34,8), orb(2.2,C.black,-7,62,22,8), orb(2.2,C.black,7,62,22,8),
    blob(5.5,13,8.5,C.brown,-16,50,8,10), blob(5.5,13,8.5,C.brown,16,50,8,10), tube(5.5,5.5,26,f,-10,0,17,10), tube(5.5,5.5,26,f,10,0,17,10), blob(9,6,13,f,-17,0,2,10), blob(9,6,13,f,17,0,2,10), rbox(26,5,4,C.red,0,38,14,2));
  g.rotation.y=yaw;
  const tail=new THREE.Group(); tail.position.set(0,10,-19); tail.add(blob(4,4,14,f,0,0,-12,8)); g.add(tail);
  const tongue=blob(3.4,1.4,5,C.pink,0,45,33,8); g.add(tongue);
  liveGroup.add(g);
  ANIM.push(t=>{ tail.rotation.y=0.7*Math.sin(t*9); g.children[1].position.y=59+0.8*Math.sin(t*3); });
}
function buildClock(z,arc){
  const i=Math.floor(zs(z,arc)*TRACK.N)%TRACK.N, g=group(0,0,0, rbox(58,232,38,C.woodD,0,0,0,6), rbox(68,68,44,C.wood,0,170,0,9), card(30,96,M(0x3a2414,0.6),0,104,19.4));
  const face=mk(new THREE.CircleGeometry(25,28),M(C.white,0.4),0,204,22.4); face.castShadow=false; g.add(face, bx(2.4,18,1,C.black,0,204,22.8), tilt(bx(2,13,1,C.black,0,204,22.9),0,0,-1.2));
  const pend=new THREE.Group(); pend.position.set(0,150,20.2); pend.add(bx(2,62,1.4,C.yellow,0,-62,0), mk(new THREE.CircleGeometry(10,18),M(C.yellow,0.3,0.6),0,-66,1)); g.add(pend);
  place(g,zs(z,arc),wallLat(i)-9-24,0,liveGroup);
  ANIM.push(t=>{ pend.rotation.z=0.32*Math.sin(t*3.1); });
}
function buildOak(x,z){
  const t=P.tree(1.05); t.position.set(x,0,z); staticGroup.add(t);
  const piv=new THREE.Group(); piv.position.set(x+92,300,z+20); piv.add(tube(1.3,1.3,196,C.cream,0,-196,0,4), tilt(hoop(27,10,RUBBER,0,-224,0),Math.PI/2,0,0)); liveGroup.add(piv);
  ANIM.push(tm=>{ piv.rotation.x=0.2*Math.sin(tm*1.3); piv.rotation.z=0.06*Math.sin(tm*0.9); });
}

/* ---------------- DRIVE-THROUGH SET PIECES ---------------- */
function buildUnderpasses(){
  // the kitchen table straddles the road: race between its legs
  const tb=trackFrame(UNDERPASS.table); tb.add(P.table(300,560,156,C.woodL));
  tb.add(rbox(120,4,300,0xff5a6e,0,156,0,2), tube(34,24,18,C.white,-30,160,-60,18), P.apple().translateX(-30).translateY(172).translateZ(-60), P.apple(C.green).translateX(-16).translateY(172).translateZ(-52),
         P.cereal().translateX(40).translateY(160).translateZ(70), tube(9,9,30,C.blue,20,160,-150,12), tube(22,22,3,C.white,60,160,170,18));
  for(const [x,z,ry] of [[-70,-328,0],[70,-328,0],[-70,328,Math.PI],[70,328,Math.PI]]){ const c=P.chair(); c.position.set(x,0,z); c.rotation.y=ry; tb.add(c); }
  // a cardboard box makes a tunnel through the living room
  const tn=trackFrame(UNDERPASS.tunnel), L=236, H=182, W=222;
  const cb=(w,h,d,x,y,z)=>mk(new THREE.BoxGeometry(w,h,d),CARD,x,y,z);
  tn.add(cb(L,H,10,0,H/2,-W), cb(L,H,10,0,H/2,W), cb(L,10,W*2+10,0,H+5,0));
  for(const sx of [-1,1]){
    tn.add(tilt(cb(10,H,74,sx*(L/2+28),H/2,-(W+22)),0,sx*0.7,0), tilt(cb(10,H,74,sx*(L/2+28),H/2,W+22),0,-sx*0.7,0));
    tn.add(tilt(cb(74,10,W*2+10,sx*(L/2+30),H+30,0),0,0,sx*0.72));
  }
  const sign=new THREE.Mesh(new THREE.PlaneGeometry(300,60),new THREE.MeshStandardMaterial({map:signTex("SPEED TUNNEL",{w:1024,h:205,bg:"#c99a5b",fg:"#ff3b4e",stroke:"#5a3a1c",size:128}),roughness:0.9}));
  sign.rotation.set(0,-Math.PI/2,0); sign.rotation.order="YXZ"; sign.rotation.x=-0.72; sign.position.set(-(L/2+36),H+36,0); tn.add(sign);
}

/* ---------------- DRESSING THE ROOMS ---------------- */
function buildScenery(){
  const N=TRACK.N, Z=Object.fromEntries(ZONES.map(z=>[z.name,z]));
  const iAt=(z,arc)=>Math.floor(zs(z,arc)*N)%N;
  const atWall=(z,arc,obj,gap=3,yaw=0)=>place(obj,zs(z,arc),wallLat(iAt(z,arc))-9-gap-(obj.userData.depth||40)/2,yaw);
  const at=(z,arc,lat,obj,yaw=0)=>place(obj,zs(z,arc),lat,yaw);
  const put=(obj,x,z,yaw=0)=>{ obj.position.set(x,obj.position.y,z); obj.rotation.y=yaw; staticGroup.add(obj); if(!clearOfTrack(x,z,20))console.warn("prop on the track at",x,z); return obj; };
  // windows and pictures along every room's back wall
  for(const z of ZONES){ if(!z.room)continue; const len=(z.s1-z.s0)*TRACK.len; let k=0;
    for(let arc=150;arc<len-130;arc+=250,k++){ const i=iAt(z,arc), o=k%3===1?P.picture(k):P.window(z.trim===0xffffff?z.bar[0]:z.trim); place(o,zs(z,arc),wallLat(i)-10,0); } }

  // GARAGE
  let z=Z.Garage;
  at(z,70,250,P.tires(3)); at(z,96,300,P.tires(2)); atWall(z,205,P.toolChest()); atWall(z,410,P.workbench()); at(z,520,330,P.ballBucket());
  [[-12,C.red],[0,C.blue],[12,C.yellow]].forEach(([dx,c],i)=>{ const s=P.laxStick(c); s.rotation.x=-0.16; at(z,548+dx*1.6,wallLat(iAt(z,548))-22,s,0); });
  for(const a of [90,170,250])at(z,a,-232,P.cone()); at(z,330,-262,P.drum(C.blue)); at(z,378,-250,P.drum(C.red)); at(z,470,-240,P.ball("basket")); at(z,540,-258,P.skateboard(),0.5);
  at(z,300,262,P.box(64,52,52),0.3); at(z,300,262,P.box(44,36,40).translateY(52),-0.2);
  // BEDROOM
  z=Z.Bedroom;
  atWall(z,150,P.bed()); atWall(z,318,P.nightstand()); at(z,372,262,P.rocket()); at(z,430,250,P.teddy(),-0.3); at(z,90,-250,P.beachBall());
  "LAX".split("").forEach((ch,i)=>at(z,196+i*46,-246,P.block(ch,["#ff4d4d","#35b8ff","#ffc61a"][i]),wr(-0.2,0.2)));
  "FOO".split("").forEach((ch,i)=>at(z,372+i*46,-246,P.block(ch,["#3ddc6f","#b56cff","#ff8a1f"][i]),wr(-0.2,0.2)));
  at(z,418,-250,P.block("!","#ff7eb6").translateY(38),0.5); at(z,312,-262,P.books(4));
  // KITCHEN
  z=Z.Kitchen;
  atWall(z,82,P.fridge()); atWall(z,236,P.counter(200,"sink")); atWall(z,720,P.counter(100,"stove")); at(z,770,252,P.trash());
  at(z,110,-250,P.dogBowl()); at(z,160,-236,P.bone(),0.6); at(z,230,-262,P.apple()); at(z,262,-244,P.apple(C.green)); at(z,720,-250,P.cereal(),0.4);
  // LIVING ROOM
  z=Z["Living Room"];
  atWall(z,150,P.couch(250)); at(z,150,-270,P.tv()); atWall(z,330,P.lamp()); atWall(z,404,P.bookshelf());
  atWall(z,800,P.plant(1.5)); atWall(z,930,P.couch(130,0xff8a5c,0xffb08a)); at(z,930,-262,P.coffeeTable()); at(z,60,-250,P.plant(1.1)); at(z,300,-240,P.ball("play"));
  // HALLWAY
  z=Z.Hallway;
  atWall(z,84,P.coatRack()); [C.red,C.blue,C.green].forEach((c,i)=>{ at(z,190+i*62,wallLat(iAt(z,190+i*62))-40,P.shoe(c),1.3); at(z,208+i*62,wallLat(iAt(z,208+i*62))-36,P.shoe(c),1.5); });
  atWall(z,400,P.backpack()); buildClock(z,500); atWall(z,770,P.stairs(8),2); atWall(z,1010,P.table(120,46,96,C.wood)); atWall(z,1010,P.plant(0.8).translateY(96)); atWall(z,1130,P.plant(1.3));
  at(z,560,-230,P.ball("soccer")); at(z,820,-236,P.skateboard(C.teal),-0.4); at(z,1060,-236,P.cone()); at(z,1130,-236,P.cone());

  // BACKYARD: the infield lawn
  buildPool(); put(P.trampoline(),2230,1430); buildSwingSet(1560,1440,0.3); put(P.sandbox(),1290,1390,0.2); put(P.picnic(),1930,900,0.3); put(P.bbq(),2120,800,-0.4);
  put(P.doghouse(),1700,1530,-0.5); buildDog(1790,1470,0.9); put(P.bone(),1830,1420,0.4);
  put(P.laxGoal(),2040,1230,2.0); put(P.ballBucket(),1960,1150); put(P.ball("lax"),2010,1320); put(P.ball("lax"),1948,1262); put(P.ball("soccer"),1700,1150);
  buildOak(1880,1330);
  put(P.gnome(),2330,1620,-0.8); put(P.gnome(),1610,1010,2.2); put(P.mushroom(1.4),2500,1480); put(P.mushroom(1),2526,1500); put(P.mushroom(1.2),1640,1040);
  // trees behind the hedge line (north side only, so their shadows fall away from the road) and bushes everywhere else
  put(P.tree(1.05),2450,30); put(P.tree(0.9),1750,-70); put(P.tree(1.0),3200,150); put(P.tree(1.0),240,250); put(P.tree(0.85),2900,-60);
  z=Z.Backyard;
  { const len=(z.s1-z.s0)*TRACK.len; let k=0;
    for(let arc=80;arc<len-60;arc+=118,k++){
      const lat=250+wr(0,70), kind=k%5;
      if(kind===0)at(z,arc,lat,P.bush(wr(0.9,1.5)),wr(0,6)); else if(kind===1)at(z,arc,lat,P.sunflower(),wr(-0.3,0.3)); else if(kind===2)at(z,arc,lat-20,P.flowerPot()); else if(kind===3)at(z,arc,lat,P.bush(wr(0.7,1.1)),wr(0,6)); else at(z,arc,lat-10,P.mushroom(wr(0.9,1.5)));
      if(k%3===0)at(z,arc+40,-(240+wr(0,50)),P.bush(wr(0.7,1.2)),wr(0,6)); else if(k%3===1)at(z,arc+30,-(232+wr(0,30)),P.flowerPot());
    } }
  // lawn detail: grass tufts and flowers along the backyard stretch (instanced)
  const tufts=[],flowers=[];
  for(let n=0;n<1700;n++){ const i=z.i0+Math.floor(wr(0,z.i1-z.i0)), sg=wr()<0.5?-1:1, lat=sg*(212+wr(0,1)**1.6*240), p=TRACK.pts[i%N]; const x=p.x+p.nx*lat, y=p.y+p.ny*lat; if(clearOfTrack(x,y,2))tufts.push([x,y]); }
  for(let n=0;n<420;n++){ const x=wr(1100,2500), y=wr(780,1640); if(clearOfTrack(x,y,30)&&dist(x,y,POOL.x+POOL.w/2,POOL.y+POOL.h/2)>190)(n%3?tufts:flowers).push([x,y]); }
  for(let n=0;n<260;n++){ const i=z.i0+Math.floor(wr(0,z.i1-z.i0)), sg=wr()<0.5?-1:1, lat=sg*(214+wr(0,150)), p=TRACK.pts[i%N]; const x=p.x+p.nx*lat, y=p.y+p.ny*lat; if(clearOfTrack(x,y,4))flowers.push([x,y]); }
  const mtx=new THREE.Matrix4(), q=new THREE.Quaternion(), sc=new THREE.Vector3(), ps=new THREE.Vector3(), col=new THREE.Color();
  const tm=new THREE.InstancedMesh(new THREE.ConeGeometry(3.2,11,4),new THREE.MeshStandardMaterial({roughness:0.9}),tufts.length);
  tufts.forEach(([x,y],k)=>{ const s=wr(0.7,1.6); q.setFromEuler(new THREE.Euler(wr(-0.25,0.25),wr(0,TAU),wr(-0.25,0.25))); mtx.compose(ps.set(x,5*s-0.6,y),q,sc.set(s,s,s)); tm.setMatrixAt(k,mtx); tm.setColorAt(k,col.setHex(wpick([0x4cc94a,0x62d657,0x3fb543,0x7ee06a]))); });
  tm.receiveShadow=true; liveGroup.add(tm);
  const st=new THREE.InstancedMesh(new THREE.CylinderGeometry(0.9,0.9,14,5),M(C.leafD),flowers.length), hd=new THREE.InstancedMesh(new THREE.SphereGeometry(5,8,6),new THREE.MeshStandardMaterial({roughness:0.6}),flowers.length);
  flowers.forEach(([x,y],k)=>{ const h=wr(9,17); mtx.makeTranslation(x,h/2,y); mtx.scale(sc.set(1,h/14,1)); st.setMatrixAt(k,mtx); mtx.makeTranslation(x,h+3,y); hd.setMatrixAt(k,mtx); hd.setColorAt(k,col.setHex(wpick([0xff7eb6,0xffd23f,0xffffff,0xff4d4d,0xb56cff,0xff8a1f]))); });
  liveGroup.add(st,hd);
}

/* ---------------- BUILD ---------------- */
function buildWorld(){
  buildFarWorld(); buildGround(); buildTrack(); buildDoorways(); buildGantry(); buildRamps(); buildUnderpasses(); buildScenery();
  const n=mergeStatic(staticGroup);
  buildPads(); buildItemBoxes();
  setStartLights(0);
  return n;
}
const WORLD_BATCHES=buildWorld();
