'use strict';
/* ================================================================
   LAXFOO RACING — effects
   Soft instanced sprites (dust, tyre smoke, sparks), confetti and shock rings.
   Everything is pooled: nothing is allocated while racing.
   ================================================================ */
const FX=(()=>{
  const dummy=new THREE.Object3D(), col=new THREE.Color();

  /* ---- puffs & sparks ---- */
  const N=FAST?140:(MOBILE?280:560);
  // soft round sprites that always face the camera: dust, tyre smoke, chips of light
  const SOFT=canvasTex(64,64,(c,w,h)=>{ c.clearRect(0,0,w,h); const g=c.createRadialGradient(w/2,h/2,0,w/2,h/2,w/2); g.addColorStop(0,"rgba(255,255,255,1)"); g.addColorStop(0.35,"rgba(255,255,255,0.72)"); g.addColorStop(1,"rgba(255,255,255,0)"); c.fillStyle=g; c.fillRect(0,0,w,h); });
  const mesh=new THREE.InstancedMesh(new THREE.PlaneGeometry(2.6,2.6),unlit(new THREE.MeshBasicMaterial({map:SOFT,transparent:true,opacity:0.42,depthWrite:false}),1.0),N);
  mesh.frustumCulled=false; mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage); mesh.renderOrder=5;
  for(let i=0;i<N;i++)mesh.setColorAt(i,col.set(0xffffff));
  mesh.count=0; scene.add(mesh);
  const P=[];
  function puff(x,y,z,o={}){
    const n=o.n||1, sp=o.speed||0, up=o.up||0;
    for(let i=0;i<n;i++){
      if(P.length>=N)P.shift();
      const a=Math.random()*TAU, s=sp*(0.35+Math.random()*0.65);
      P.push({x:x+(o.jit?rnd(-o.jit,o.jit):0),y,z:z+(o.jit?rnd(-o.jit,o.jit):0),
        vx:Math.cos(a)*s+(o.vx||0),vy:up*(0.4+Math.random()*0.6),vz:Math.sin(a)*s+(o.vz||0),
        t:0,max:(o.life||0.5)*(0.7+Math.random()*0.6),size:(o.size||3)*(0.7+Math.random()*0.6),
        grow:o.grow||0,grav:o.grav===undefined?500:o.grav,drag:o.drag||0,color:o.color===undefined?0xffffff:o.color,floor:o.floor!==false});
    }
  }
  const burst=(x,z,color,n=24)=>{ puff(x,16,z,{n,color,speed:230,up:190,size:1.5,life:0.5}); };
  const dust=(x,z,n=1,color=0xb9b09c)=>puff(x,3,z,{n,color,speed:22,up:22,size:3,life:0.55,grav:-20,grow:10,drag:2,jit:5});
  const smoke=(x,z,color=0xbdbdb8)=>puff(x,3,z,{n:1,color,speed:10,up:12,size:2.6,life:0.5,grav:-16,grow:9,drag:2.4,jit:3});
  const sparkle=(x,y,z,color=0xffe45c,n=1)=>puff(x,y,z,{n,color,speed:40,up:50,size:1.3,life:0.5,grav:60,jit:16,floor:false});

  /* ---- confetti ---- */
  const CN=FAST?60:(MOBILE?140:260);
  const conf=new THREE.InstancedMesh(new THREE.PlaneGeometry(5,8),unlit(new THREE.MeshBasicMaterial({side:THREE.DoubleSide}),1.0),CN);
  conf.frustumCulled=false; conf.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  for(let i=0;i<CN;i++)conf.setColorAt(i,col.set(0xffffff));
  conf.count=0; scene.add(conf);
  const C=[], CCOL=[0xff4d6d,0xffd23f,0x35b8ff,0x3ddc6f,0xb56cff,0xff8a1f,0xffffff];
  function confetti(x,y,z,n=80,spread=120){
    for(let i=0;i<n;i++){
      if(C.length>=CN)C.shift();
      const a=Math.random()*TAU, s=Math.random()*spread;
      C.push({x,y,z,vx:Math.cos(a)*s,vy:rnd(120,330),vz:Math.sin(a)*s,t:0,max:rnd(2.2,3.8),rx:rnd(0,TAU),ry:rnd(0,TAU),wx:rnd(-9,9),wy:rnd(-9,9),color:pick(CCOL),ph:rnd(0,TAU)});
    }
  }

  /* ---- shock rings ---- */
  const rings=[];
  for(let i=0;i<8;i++){
    const m=new THREE.Mesh(new THREE.RingGeometry(0.9,1,56),unlit(new THREE.MeshBasicMaterial({transparent:true,side:THREE.DoubleSide,depthWrite:false}),1.1));
    m.rotation.x=-Math.PI/2; m.visible=false; m.renderOrder=4; scene.add(m); rings.push({m,t:0,max:1,r0:10,r1:100});
  }
  let ri=0;
  function ring(x,z,color=0xffffff,r1=110,life=0.45,y=3){
    const r=rings[ri=(ri+1)%rings.length]; r.t=0; r.max=life; r.r0=14; r.r1=r1; setUnlit(r.m.material,color); r.m.position.set(x,y,z); r.m.visible=true;
  }

  function update(dt){
    let k=0;
    for(let i=P.length-1;i>=0;i--){
      const p=P[i]; p.t+=dt;
      if(p.t>=p.max){ P.splice(i,1); continue; }
      p.vy-=p.grav*dt; if(p.drag){ const d=Math.max(0,1-p.drag*dt); p.vx*=d; p.vz*=d; }
      p.x+=p.vx*dt; p.y+=p.vy*dt; p.z+=p.vz*dt;
      if(p.floor&&p.y<2){ p.y=2; p.vy*=-0.35; }
    }
    for(const p of P){
      const u=p.t/p.max, s=Math.max(0.01,(p.size+p.grow*p.t)*(u<0.15?u/0.15:1-Math.pow((u-0.15)/0.85,2)));
      dummy.position.set(p.x,p.y,p.z); dummy.quaternion.copy(camera.quaternion); dummy.scale.setScalar(s); dummy.updateMatrix();
      mesh.setMatrixAt(k,dummy.matrix); mesh.setColorAt(k,col.set(p.color)); k++;
    }
    mesh.count=k; mesh.instanceMatrix.needsUpdate=true; if(mesh.instanceColor)mesh.instanceColor.needsUpdate=true;

    k=0;
    for(let i=C.length-1;i>=0;i--){
      const c=C[i]; c.t+=dt;
      if(c.t>=c.max){ C.splice(i,1); continue; }
      c.vy-=260*dt; const d=Math.max(0,1-1.6*dt); c.vx*=d; c.vz*=d; if(c.vy<-70)c.vy=-70;
      c.x+=(c.vx+Math.sin(c.t*5+c.ph)*26)*dt; c.y+=c.vy*dt; c.z+=(c.vz+Math.cos(c.t*4+c.ph)*26)*dt;
      if(c.y<1.5){ c.y=1.5; c.vy=0; c.vx=c.vz=0; c.wx=c.wy=0; }
      c.rx+=c.wx*dt; c.ry+=c.wy*dt;
    }
    for(const c of C){
      dummy.position.set(c.x,c.y,c.z); dummy.rotation.set(c.rx,c.ry,0); dummy.scale.setScalar(c.max-c.t<0.4?(c.max-c.t)/0.4:1); dummy.updateMatrix();
      conf.setMatrixAt(k,dummy.matrix); conf.setColorAt(k,col.set(c.color)); k++;
    }
    conf.count=k; conf.instanceMatrix.needsUpdate=true; if(conf.instanceColor)conf.instanceColor.needsUpdate=true;

    for(const r of rings){
      if(!r.m.visible)continue; r.t+=dt;
      if(r.t>=r.max){ r.m.visible=false; continue; }
      const u=r.t/r.max; r.m.scale.setScalar(lerp(r.r0,r.r1,1-Math.pow(1-u,2))); r.m.material.opacity=0.6*(1-u);
    }
  }
  function clear(){ P.length=0; C.length=0; for(const r of rings)r.m.visible=false; mesh.count=0; conf.count=0; }
  return {puff,burst,dust,smoke,sparkle,confetti,ring,update,clear};
})();
