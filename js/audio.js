'use strict';
/* ================================================================
   LAXFOO RACING — sound
   Everything is synthesized with WebAudio: sound effects, the engine
   hum and an original looping tune. No audio files.
   ================================================================ */
const AUDIO=(()=>{
  let ctx=null, master=null, sfxBus=null, musicBus=null, noiseBuf=null;
  const S={music:store.get("music","1")!=="0", sfx:store.get("sfx","1")!=="0"};
  function ensure(){
    if(!ctx){
      const AC=window.AudioContext||window.webkitAudioContext; if(!AC)return null;
      try{ ctx=new AC(); }catch(_){ return null; }
      const comp=ctx.createDynamicsCompressor(); comp.threshold.value=-14; comp.ratio.value=5; comp.attack.value=0.004; comp.release.value=0.2;
      master=ctx.createGain(); master.gain.value=0.9; master.connect(comp); comp.connect(ctx.destination);
      sfxBus=ctx.createGain(); sfxBus.gain.value=S.sfx?0.65:0; sfxBus.connect(master);
      musicBus=ctx.createGain(); musicBus.gain.value=S.music?0.2:0; musicBus.connect(master);
      noiseBuf=ctx.createBuffer(1,ctx.sampleRate,ctx.sampleRate);
      const d=noiseBuf.getChannelData(0); for(let i=0;i<d.length;i++)d[i]=Math.random()*2-1;
    }
    if(ctx.state==="suspended")ctx.resume().catch(()=>{});
    return ctx;
  }
  // one enveloped oscillator note
  function tone(f,dur,o={}){
    if(!ctx)return; const t=(o.at||ctx.currentTime)+(o.delay||0), osc=ctx.createOscillator(), g=ctx.createGain();
    osc.type=o.type||"square"; osc.frequency.setValueAtTime(f,t);
    if(o.to)osc.frequency.exponentialRampToValueAtTime(Math.max(20,o.to),t+dur);
    const v=o.vol===undefined?0.12:o.vol, a=o.attack||0.005;
    g.gain.setValueAtTime(0.0001,t); g.gain.linearRampToValueAtTime(v,t+a); g.gain.exponentialRampToValueAtTime(0.0001,t+dur);
    osc.connect(g); g.connect(o.bus||sfxBus); osc.start(t); osc.stop(t+dur+0.03);
  }
  // filtered noise burst
  function noise(dur,o={}){
    if(!ctx)return; const t=(o.at||ctx.currentTime)+(o.delay||0), src=ctx.createBufferSource(), f=ctx.createBiquadFilter(), g=ctx.createGain();
    src.buffer=noiseBuf; src.loop=true; f.type=o.filter||"bandpass"; f.frequency.setValueAtTime(o.f||1200,t);
    if(o.fTo)f.frequency.exponentialRampToValueAtTime(o.fTo,t+dur); f.Q.value=o.q||0.8;
    const v=o.vol===undefined?0.12:o.vol;
    g.gain.setValueAtTime(0.0001,t); g.gain.linearRampToValueAtTime(v,t+(o.attack||0.004)); g.gain.exponentialRampToValueAtTime(0.0001,t+dur);
    src.connect(f); f.connect(g); g.connect(o.bus||sfxBus); src.start(t,Math.random()*0.5); src.stop(t+dur+0.03);
  }
  const hz=m=>440*Math.pow(2,(m-69)/12);
  const arp=(notes,step,o={})=>notes.forEach((m,i)=>tone(hz(m),o.len||step*1.6,{type:o.type||"square",vol:o.vol||0.1,delay:i*step}));

  const SFX={
    move:()=>tone(740,0.05,{type:"triangle",vol:0.12}),
    ok:()=>arp([76,83],0.06,{type:"triangle",vol:0.14}),
    back:()=>arp([72,67],0.06,{type:"triangle",vol:0.12}),
    count:()=>{ tone(520,0.12,{type:"triangle",vol:0.16}); noise(0.05,{f:1800,vol:0.06}); },
    go:()=>{ tone(880,0.5,{type:"square",vol:0.12}); tone(1320,0.5,{type:"triangle",vol:0.1}); },
    throw:()=>{ noise(0.16,{f:900,fTo:3200,vol:0.16,q:1.4}); tone(520,0.12,{type:"triangle",to:260,vol:0.08}); },
    hit:()=>{ noise(0.14,{f:500,fTo:120,vol:0.3,filter:"lowpass"}); arp([72,76,79,84],0.05,{vol:0.1}); },
    thud:()=>{ noise(0.12,{f:320,fTo:90,vol:0.2,filter:"lowpass"}); },
    ouch:()=>{ tone(330,0.34,{type:"sawtooth",to:110,vol:0.11}); noise(0.16,{f:400,fTo:100,vol:0.22,filter:"lowpass"}); },
    scoop:()=>tone(520,0.1,{type:"triangle",to:1040,vol:0.14}),
    catch:()=>tone(880,0.07,{type:"triangle",to:1320,vol:0.1}),
    boost:()=>{ tone(180,0.5,{type:"sawtooth",to:900,vol:0.09}); noise(0.5,{f:600,fTo:4200,vol:0.12,q:0.7}); },
    level:()=>arp([72,76,79,84,88],0.055,{vol:0.1}),
    tick:()=>tone(1500,0.03,{type:"square",vol:0.05}),
    item:()=>arp([79,84,91],0.07,{type:"triangle",vol:0.15}),
    star:()=>arp([84,88,91,96,91,96,100],0.06,{type:"triangle",vol:0.11}),
    grip:()=>arp([67,74,79],0.05,{type:"triangle",vol:0.13}),
    jump:()=>tone(300,0.22,{type:"triangle",to:900,vol:0.12}),
    land:()=>{ noise(0.14,{f:260,fTo:70,vol:0.24,filter:"lowpass"}); tone(120,0.12,{type:"sine",to:60,vol:0.16}); },
    wall:()=>{ noise(0.1,{f:240,fTo:80,vol:0.2,filter:"lowpass"}); tone(150,0.08,{type:"square",to:80,vol:0.06}); },
    swing:()=>{ noise(0.22,{f:500,fTo:2600,vol:0.2,q:1.2}); tone(1200,0.2,{type:"triangle",to:700,vol:0.08,delay:0.16}); },
    lap:()=>arp([79,84],0.1,{type:"triangle",vol:0.16,len:0.22}),
    finalLap:()=>arp([79,79,79,84,88],0.09,{vol:0.11,len:0.16}),
    rescue:()=>arp([84,79,84,91],0.06,{type:"triangle",vol:0.1}),
    drift:()=>tone(900,0.1,{type:"triangle",to:1500,vol:0.08}),
    win:()=>{ [[72,0],[76,0.12],[79,0.24],[84,0.36],[79,0.52],[84,0.64],[88,0.8]].forEach(([m,d])=>tone(hz(m),m===88?0.6:0.18,{vol:0.12,delay:d}));
              [[48,0],[55,0.36],[60,0.8]].forEach(([m,d])=>tone(hz(m),0.4,{type:"triangle",vol:0.16,delay:d})); },
    finish:()=>arp([72,76,79,76,79,84],0.1,{type:"triangle",vol:0.14,len:0.2}),
    // a referee's pea whistle: two close high tones with a fast warble
    whistle:()=>{ for(const f of [2850,3080]){ if(!ctx)return; const t=ctx.currentTime, o=ctx.createOscillator(), l=ctx.createOscillator(), lg=ctx.createGain(), g=ctx.createGain();
        o.type="sine"; o.frequency.value=f; l.type="sine"; l.frequency.value=38; lg.gain.value=110; l.connect(lg); lg.connect(o.frequency);
        g.gain.setValueAtTime(0.0001,t); g.gain.linearRampToValueAtTime(0.16,t+0.02); g.gain.setValueAtTime(0.16,t+0.5); g.gain.exponentialRampToValueAtTime(0.0001,t+0.68);
        o.connect(g); g.connect(sfxBus); o.start(t); l.start(t); o.stop(t+0.72); l.stop(t+0.72); }
      noise(0.6,{f:3000,q:3,vol:0.05}); },
    // the goal horn: a stack of low saws, long and loud
    horn:()=>{ for(const [f,v] of [[116,0.16],[174,0.13],[233,0.11],[349,0.06]])tone(f,1.15,{type:"sawtooth",vol:v,attack:0.03}); noise(0.9,{f:500,q:0.5,vol:0.05}); },
    // ball on the pipe
    pipe:()=>{ tone(1480,0.5,{type:"sine",vol:0.2}); tone(2230,0.35,{type:"sine",vol:0.1}); tone(3340,0.2,{type:"triangle",vol:0.05}); noise(0.05,{f:2500,vol:0.2}); },
    // ball into the net (somebody else's goal)
    net:()=>{ noise(0.22,{f:1400,fTo:500,vol:0.16,q:0.8}); tone(196,0.4,{type:"sawtooth",vol:0.05}); },
  };
  const play=name=>{ if(!S.sfx||!ensure())return; const f=SFX[name]; if(f){ try{f();}catch(_){ } } };

  /* ---- engine hum: follows the player's speed ---- */
  let eng=null;
  function engine(speed01,on){
    if(!ctx||!S.sfx){ if(eng)eng.g.gain.value=0; return; }
    if(!eng){
      const o1=ctx.createOscillator(), o2=ctx.createOscillator(), f=ctx.createBiquadFilter(), g=ctx.createGain();
      o1.type="sawtooth"; o2.type="square"; f.type="lowpass"; f.Q.value=1.2; g.gain.value=0;
      o1.connect(f); o2.connect(f); f.connect(g); g.connect(sfxBus); o1.start(); o2.start(); eng={o1,o2,f,g};
    }
    const t=ctx.currentTime, s=clamp(speed01,0,1.6);
    eng.o1.frequency.setTargetAtTime(52+s*92,t,0.08); eng.o2.frequency.setTargetAtTime(26+s*46,t,0.08);
    eng.f.frequency.setTargetAtTime(240+s*900,t,0.1); eng.g.gain.setTargetAtTime(on?0.028+s*0.03:0,t,0.12);
  }

  /* ---- music: a 16-step sequencer with an original eight-bar tune ---- */
  const CH=[[48,64,67,72],[43,62,67,71],[45,64,69,72],[41,65,69,72],[48,64,67,72],[43,62,67,71],[41,65,69,74],[48,64,67,72]];   // bass root + triad, per bar
  const TUNE=[
    [[0,76,2],[2,79,2],[4,84,4],[8,79,2],[10,76,2],[12,79,4]],
    [[0,74,2],[2,79,2],[4,83,4],[8,81,2],[10,79,2],[12,74,4]],
    [[0,72,2],[2,76,2],[4,81,4],[8,79,2],[10,76,2],[12,72,2],[14,76,2]],
    [[0,77,6],[6,81,2],[8,79,2],[10,77,2],[12,76,2],[14,74,2]],
    [[0,76,2],[2,79,2],[4,84,2],[6,88,2],[8,86,2],[10,84,2],[12,79,4]],
    [[0,83,2],[2,86,2],[4,83,2],[6,79,2],[8,81,2],[10,83,2],[12,86,4]],
    [[0,81,2],[2,84,2],[4,81,2],[6,77,2],[8,79,2],[10,83,2],[12,86,2],[14,91,2]],
    [[0,84,6],[6,79,2],[8,76,2],[10,79,2],[12,84,4]],
  ];
  const M={mode:"off",step:0,next:0,timer:null,bpm:126};
  const MODES={menu:{bpm:104,drums:false,lead:"triangle"},race:{bpm:128,drums:true,lead:"square"},final:{bpm:146,drums:true,lead:"square"},results:{bpm:112,drums:true,lead:"triangle"}};
  function schedule(){
    if(!ctx||M.mode==="off")return;
    const cfg=MODES[M.mode], spb=60/cfg.bpm/4;
    while(M.next<ctx.currentTime+0.14){
      const t=Math.max(M.next,ctx.currentTime+0.01), bar=Math.floor(M.step/16)%8, st=M.step%16, ch=CH[bar], B=musicBus;
      if(st%4===0)tone(hz(ch[0]-(st===8?0:0)),spb*3.2,{type:"triangle",vol:0.5,at:t,bus:B});                    // bass on the beat
      if(st%4===2)tone(hz(ch[0]+12),spb*1.6,{type:"triangle",vol:0.3,at:t,bus:B});                                 // and its octave on the off-beat
      if(st%2===0){ const n=ch[1+((st/2)%3)]; tone(hz(n),spb*1.7,{type:"triangle",vol:0.17,at:t,bus:B}); }         // rolling chord
      for(const [s,m,l] of TUNE[bar]) if(s===st)tone(hz(m),spb*l*0.92,{type:cfg.lead,vol:cfg.lead==="square"?0.13:0.24,at:t,bus:B,attack:0.01});
      if(cfg.drums){
        if(st===0||st===8||(st===10&&bar%2===1)){ tone(150,0.13,{type:"sine",to:45,vol:0.75,at:t,bus:B}); }
        if(st===4||st===12){ noise(0.11,{f:1900,vol:0.32,at:t,bus:B,q:0.7}); tone(190,0.07,{type:"triangle",to:120,vol:0.2,at:t,bus:B}); }
        if(st%2===0)noise(0.03,{f:7500,filter:"highpass",vol:st%4===2?0.16:0.08,at:t,bus:B});
        if(st===14&&bar===7){ for(let k=0;k<4;k++)noise(0.05,{f:1900,vol:0.22,at:t+k*spb*0.5,bus:B}); }
      }
      M.next=t+spb; M.step++;
    }
  }
  function music(mode){
    if(mode===M.mode)return;
    const was=M.mode; M.mode=mode;
    if(mode==="off"||!S.music){ if(M.timer){clearInterval(M.timer);M.timer=null;} return; }
    if(!ensure()){ return; }
    if(was==="off"||!M.timer||(was!=="race"||mode!=="final")){ M.step=0; }        // the final lap keeps its place in the tune, just faster
    M.next=ctx.currentTime+0.08;
    if(!M.timer)M.timer=setInterval(schedule,30);
  }
  function setMusic(on){
    S.music=on; store.set("music",on?"1":"0");
    if(ctx)musicBus.gain.setTargetAtTime(on?0.2:0,ctx.currentTime,0.05);
    if(on){ const m=M.mode; M.mode="off"; music(m==="off"?"menu":m); } else if(M.timer){ clearInterval(M.timer); M.timer=null; }
  }
  function setSfx(on){ S.sfx=on; store.set("sfx",on?"1":"0"); if(ctx)sfxBus.gain.setTargetAtTime(on?0.65:0,ctx.currentTime,0.05); }
  document.addEventListener("visibilitychange",()=>{ if(!ctx)return; if(document.hidden)ctx.suspend().catch(()=>{}); else ctx.resume().catch(()=>{}); });
  return {ensure,play,engine,music,setMusic,setSfx,get musicOn(){return S.music;},get sfxOn(){return S.sfx;},get mode(){return M.mode;}};
})();
