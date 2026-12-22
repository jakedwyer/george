'use strict';
/* ================================================================
   LAXFOO RACING — the game
   Menus, input, racing, items, AI, camera and HUD.
   ================================================================ */

/* ---------------- ICONS (inline SVG so they look the same everywhere) ---------------- */
const ICON={
  star:'<path d="M12 1.8l3.2 6.5 7.1 1-5.2 5 1.3 7.1L12 18l-6.4 3.4 1.3-7.1-5.2-5 7.1-1z"/>',
  rocket:'<path d="M12 1.5c3.4 2.6 5 6.3 5 10.2V16H7v-4.3C7 7.8 8.6 4.1 12 1.5z"/><path d="M7 11.500L3.5 15.800V20L7 17.600zM17 11.500l3.5 4.300V20L17 17.600z"/><path d="M9.3 17.200h5.400L12 23z"/><circle cx="12" cy="9" r="2.1" fill="#fff" fill-opacity=".85"/>',
  grip:'<circle cx="12" cy="12" r="8.6" fill="none" stroke="currentColor" stroke-width="4.4" stroke-dasharray="3.3 1.2"/><circle cx="12" cy="12" r="3.4"/>',
  swing:'<path d="M3.5 21.500L12.5 11" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linecap="round"/><ellipse cx="16.2" cy="7" rx="4.3" ry="5.8" transform="rotate(40 16.2 7)" fill="none" stroke="currentColor" stroke-width="2.6"/><path d="M13.2 5.200l5.5 4.600M15.8 3l4 3.400M12 8.200l4.4 3.7" fill="none" stroke="currentColor" stroke-width="1.1"/>',
  storm:'<circle cx="7" cy="8" r="4.2"/><circle cx="17.2" cy="7" r="3.4"/><circle cx="13" cy="17" r="4.8"/>',
  ball:'<circle cx="12" cy="12" r="9.5"/><circle cx="8.6" cy="8.4" r="2.6" fill="#fff" fill-opacity=".55"/>',
  flag:'<path d="M4 2h2.200v20H4z"/><path d="M7 3h13l-2.8 4.500L20 12H7z"/>',
  clock:'<path d="M12 2a10 10 0 100 20 10 10 0 000-20zm1.2 4v5.500l4 2.3-1.1 1.9-5.3-3V6z"/>',
  pause:'<rect x="5" y="3.5" width="5" height="17" rx="1.6"/><rect x="14" y="3.5" width="5" height="17" rx="1.6"/>',
  play:'<path d="M6 3.200v17.600c0 .9 1 1.5 1.8 1L21 13c.7-.5.7-1.5 0-2L7.8 2.200C7 1.7 6 2.3 6 3.200z"/>',
  home:'<path d="M12 2.500L1.8 11.300h2.700V21h5.800v-6h3.400v6h5.800v-9.700h2.700z"/>',
  back:'<path d="M10.5 3.500L2 12l8.5 8.500v-5.300H22V8.800H10.500z"/>',
  next:'<path d="M13.5 3.500L22 12l-8.5 8.500v-5.300H2V8.800h11.500z"/>',
  redo:'<path d="M12 4a8 8 0 107.7 10.200h-3.200A5 5 0 1112 7c1.3 0 2.5.5 3.4 1.300L13 10.700h8V2.700l-3.4 3.400A8 8 0 0012 4z"/>',
  music:'<path d="M9 3.500v11.200a3.6 3.6 0 102.6 3.500V8.300l7-1.600v6a3.6 3.6 0 102.6 3.500V1.500z" transform="translate(-1.6 0)"/>',
  sound:'<path d="M3 9v6h4.200l5.3 4.500v-15L7.2 9z"/><path d="M15.5 8.200a5.3 5.3 0 010 7.600M18.2 5.500a9.2 9.2 0 010 13" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>',
  trophy:'<path d="M6.5 2h11v2H21v3.500a4.5 4.5 0 01-4.3 4.5 5.5 5.5 0 01-3.5 2.800V18h3.300v3.500h-9V18h3.300v-3.200A5.5 5.5 0 017.3 12 4.5 4.5 0 013 7.500V4h3.500zM5 6v1.500c0 1 .6 1.9 1.5 2.300V6zm12.5 0v3.800c.9-.4 1.5-1.3 1.5-2.300V6z"/>',
  check:'<path d="M9.3 19.500L2.5 12.700l2.8-2.8 4 4 9.4-9.4 2.8 2.800z"/>',
  helmet:'<path d="M12 3a9.5 9.5 0 00-9.5 9.500V17h6v-4.200h6.300l1.2 4.200h5.500v-4.500A9.5 9.5 0 0012 3z"/><path d="M8.5 15h8M8.5 18.500h9.5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>',
  bolt:'<path d="M13.5 1.500L4 13.500h6L8.5 22.5 20 9.500h-6.500z"/>',
  bulb:'<path d="M12 2a7 7 0 00-4.2 12.600c.6.5 1 1.2 1 2V17h6.400v-.4c0-.8.4-1.5 1-2A7 7 0 0012 2z"/><rect x="9" y="18.3" width="6" height="1.8" rx=".9"/><rect x="10" y="20.7" width="4" height="1.8" rx=".9"/>',
  left:'<path d="M15.8 3.200L5 11c-.7.5-.7 1.5 0 2l10.8 7.800c.8.6 1.9 0 1.9-1V4.200c0-1-1.1-1.6-1.9-1z"/>',
  right:'<path d="M8.2 3.200L19 11c.7.5.7 1.5 0 2L8.2 20.800c-.8.6-1.9 0-1.9-1V4.200c0-1 1.1-1.6 1.9-1z"/>',
  up:'<path d="M3.2 15.800L11 5c.5-.7 1.5-.7 2 0l7.8 10.800c.6.8 0 1.9-1 1.900H4.200c-1 0-1.6-1.1-1-1.900z"/>',
  down:'<path d="M3.2 8.200L11 19c.5.7 1.5.700 2 0L20.8 8.200c.6-.8 0-1.9-1-1.900H4.200c-1 0-1.6 1.1-1 1.900z"/>',
  drift:'<path d="M4 18c0-7 4-12 12-12" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"/><path d="M14 1.500l6 4.5-6 4.500z"/><path d="M8 21l1.5-3M12.5 21l1.5-3M17 21l1.5-3" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
  qmark:'<path d="M12 2.500c-3.3 0-5.8 2.1-6.2 5.300l3.4.6c.2-1.6 1.2-2.6 2.7-2.6 1.4 0 2.4.9 2.4 2.1 0 1-.5 1.6-1.9 2.5-1.9 1.2-2.6 2.3-2.6 4.300v.8h3.500v-.5c0-1.1.4-1.7 1.8-2.6 1.9-1.2 2.8-2.6 2.8-4.7 0-3-2.4-5.2-5.9-5.200z"/><circle cx="11.6" cy="19.7" r="2.2"/>',
  truck:'<path d="M2 15V9.500C2 8.7 2.7 8 3.5 8H6l2-3.500h7.500L18 8h2.500c.8 0 1.5.7 1.5 1.500V15h-1.600a3.2 3.2 0 00-6.3 0H9.900a3.2 3.2 0 00-6.3 0z"/><circle cx="6.8" cy="16" r="2.5"/><circle cx="17.2" cy="16" r="2.5"/>',
  phone:'<rect x="6.5" y="1.5" width="11" height="21" rx="2.4"/><rect x="8.3" y="4" width="7.4" height="14" rx=".6" fill="#2456d6"/>',
  swap:'<path d="M7 3L2 8l5 5V9.800h9V6.200H7zM17 11l5 5-5 5v-3.200H8v-3.600h9z"/>',
};
ICON.goal='<path d="M2.500 4.500h19V20h-2.400V6.900H4.900V20H2.500z"/><path d="M4.900 10.300h14.200M4.900 13.700h14.200M4.900 17.100h14.200M8.500 6.900V20M12 6.900V20M15.500 6.900V20" fill="none" stroke="currentColor" stroke-width="1.100"/>';
ICON.bottle='<path d="M10 1.500h4v2.300h-.7v1.500c2 .8 2.900 2.300 2.900 4.200V20.500c0 1.100-.9 2-2 2H9.800c-1.100 0-2-.9-2-2V9.500c0-1.900.9-3.400 2.900-4.200V3.800H10z"/><rect x="7.800" y="11.500" width="8.400" height="5" fill="#fff" fill-opacity=".45"/>';
ICON.whistle='<path d="M2 8.500h11.500a6 6 0 11-5.700 7.800L2 13z"/><circle cx="13.800" cy="14.300" r="2.300" fill="#fff" fill-opacity=".6"/><path d="M15.500 6.500l2-3.500M19 8l3-2" fill="none" stroke="currentColor" stroke-width="1.700" stroke-linecap="round"/>';
ICON.stick=ICON.swing;
const icon=name=>`<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${ICON[name]||""}</svg>`;
document.querySelectorAll("[data-icon]").forEach(el=>{ el.outerHTML=icon(el.dataset.icon); });
const PU_ICON={star:"star",rocket:"rocket",grip:"grip",swing:"swing",storm:"storm"};

/* ---------------- GAME STATE ---------------- */
const game={
  phase:"load", paused:false, demo:false,
  cars:[], balls:[], groundBalls:[],
  shake:0, raceT:0, finishCount:0, countT:0, gbTimer:0, orbit:0, finishT:0, hitStop:0, t:0,
  selPlayer:Math.max(0,PLAYERS.findIndex(P=>P.name===store.get("racer",""))), selCar:+store.get("car",0)||0,
  easy:store.get("easy","1")!=="0", touchScheme:store.get("touchStyle","stick"), touch:TOUCH,
  music:"menu", result:null,
};
if(game.selCar>=CARS.length)game.selCar=0;
const stats={ wins:+store.get("wins",0)||0, races:+store.get("races",0)||0, best:+store.get("best",0)||0, bestLap:+store.get("bestLap",0)||0, goals:+store.get("goals",0)||0 };
const RIG_SCALE=1.14;                          // rigs are drawn a touch over scale so they read from the chase camera
const dynamic=new THREE.Group(); scene.add(dynamic);
const keys={};
const input={joyActive:false,steer:0,throttle:null,dragActive:false,dragSteer:0,gp:false,gpSteer:0,gpThrottle:null,gpDrift:false,gpThrowEdge:false,gpItemEdge:false};
const fmtT=t=>{ const m=Math.floor(t/60), s=t-m*60; return `${m}:${s<10?"0":""}${s.toFixed(1)}`; };
const SHORT=new Map(PLAYERS.map(P=>{ const w=P.name.split(" "), dup=PLAYERS.filter(Q=>Q.name.split(" ")[0]===w[0]).length>1; return [P,dup?w[0]+" "+w[1][0]+".":w[0]]; }));
const firstName=c=>SHORT.get(c.player)||c.player.name.split(" ")[0];
const sfx=n=>AUDIO.play(n);
function setMusic(mode){ game.music=mode; AUDIO.music(mode); }

/* ---------------- SCREENS + FOCUS NAVIGATION (mouse, touch, keyboard and gamepad) ---------------- */
const screens={load:$("loadScreen"),title:$("titleScreen"),how:$("howScreen"),players:$("playerScreen"),cars:$("carScreen"),over:$("overScreen"),pause:$("pauseScreen")};
let curScreen="load";
const NAV={cur:null,kbd:false};
function showScreen(name){
  curScreen=name;
  for(const [k,s] of Object.entries(screens))s.classList.toggle("active",k===name);
  const racing=!name||name==="pause";
  $("hud").classList.toggle("active",racing&&!game.demo);
  $("touchUI").classList.toggle("active",game.touch&&!name&&!game.demo);
  NAV.cur=null; document.querySelectorAll(".focus").forEach(e=>e.classList.remove("focus"));
  if(name&&name!=="load"){
    const s=screens[name]; setFocus(s.querySelector(".card.sel")||s.querySelector("[data-default]")||s.querySelector(".btn"));
  }
  if(name==="players"||name==="cars")requestAnimationFrame(sizePreviews);
}
function focusables(){ const s=screens[curScreen]; return s?[...s.querySelectorAll(".btn,.card")].filter(e=>e.offsetParent!==null):[]; }
function setFocus(el){
  if(NAV.cur)NAV.cur.classList.remove("focus");
  NAV.cur=el||null;
  if(el&&NAV.kbd){ el.classList.add("focus"); if(el.scrollIntoView)el.scrollIntoView({block:"nearest",inline:"nearest"}); }
}
function navMode(kbd){ if(NAV.kbd===kbd)return; NAV.kbd=kbd; document.body.classList.toggle("kbd",kbd); if(NAV.cur)NAV.cur.classList.toggle("focus",kbd); }
function navMove(dx,dy){
  navMode(true);
  const list=focusables(); if(!list.length)return;
  if(!NAV.cur||!list.includes(NAV.cur)){ setFocus(list[0]); return; }
  const r0=NAV.cur.getBoundingClientRect(), cx=r0.left+r0.width/2, cy=r0.top+r0.height/2;
  let best=null,bs=1e9;
  for(const el of list){
    if(el===NAV.cur)continue;
    const r=el.getBoundingClientRect(), ex=r.left+r.width/2-cx, ey=r.top+r.height/2-cy, along=ex*dx+ey*dy, across=Math.abs(ex*dy)+Math.abs(ey*dx);
    if(along<6)continue;
    const score=along+across*2.4; if(score<bs){bs=score;best=el;}
  }
  if(best){ setFocus(best); sfx("move"); if(best.classList.contains("card"))best.click(); }
}
function navActivate(){
  navMode(true);
  const el=NAV.cur; if(!el){ const l=focusables(); if(l[0])setFocus(l[0]); return; }
  el.classList.add("down"); setTimeout(()=>el.classList.remove("down"),120);
  if(el.classList.contains("card")){ el.click(); const d=screens[curScreen].querySelector("[data-default]"); if(d)d.click(); }
  else el.click();
}
function navBack(){ const s=screens[curScreen], b=s&&s.querySelector("[data-back]"); if(b)b.click(); }
addEventListener("pointermove",e=>{ if(e.pointerType==="mouse"&&(Math.abs(e.movementX)+Math.abs(e.movementY))>1)navMode(false); });

/* ---------------- MENUS ---------------- */
const CAR_SHORT={bronco96:"'96 Bronco",wranglerTJ:"Wrangler TJ",runner5g:"4Runner TRD",disco2:"Discovery II",cherokeeXJ:"Cherokee XJ",bronco21:"'21 Bronco",
  runner3g:"'97 4Runner",defender90:"Defender 90",willys:"Willys CJ-5",bronco66:"'66 Bronco",rangeclassic:"Range Rover",runner85:"'85 4Runner"};
const lightHex=h=>{ const n=parseInt(h.slice(1),16); return (n>>16)*0.3+(n>>8&255)*0.59+(n&255)*0.11>190; };
function buildMenus(){
  $("playerGrid").innerHTML=PLAYERS.map((p,i)=>`
    <div class="card" data-i="${i}">
      <div class="helm" style="background:${p.kit.jersey};color:${p.kit.trim};border-color:${p.kit.trim}">${p.num}</div>
      <div><div class="fn">${p.name.split(" ")[0]}</div><div class="nm${p.name.split(" ")[1].length>10?" long":""}">${p.name.split(" ").slice(1).join(" ")}</div><div class="sub">${p.kit.short||p.kit.name}</div></div>
      <div class="tick">${icon("check")}</div>
    </div>`).join("");
  $("carGrid").innerHTML=CARS.map((c,i)=>`
    <div class="card car ${c.rarity==="legendary"?"legend":""}" data-i="${i}">
      <div class="top"><div class="swatch" style="background:${c.body}"></div><div class="stars" style="color:${RARITY[c.rarity].color}">${icon("star").repeat(RARITY[c.rarity].stars)}</div></div>
      <div class="nm">${CAR_SHORT[c.id]||c.name}</div>
      <div class="tick">${icon("check")}</div>
    </div>`).join("");
  $("playerGrid").querySelectorAll(".card").forEach(el=>el.onclick=()=>{ if(game.selPlayer!==+el.dataset.i){game.selPlayer=+el.dataset.i;sfx("move");} refreshSel(); });
  $("carGrid").querySelectorAll(".card").forEach(el=>el.onclick=()=>{ if(game.selCar!==+el.dataset.i){game.selCar=+el.dataset.i;sfx("move");} refreshSel(); });
  $("puRow").innerHTML=POWERUP_IDS.map(id=>`<div class="pu"><span class="dot" style="background:${POWERUPS[id].color}">${icon(PU_ICON[id])}</span>${POWERUPS[id].name}</div>`).join("");
  $("lapTot").textContent=LAPS; document.querySelectorAll(".lapN").forEach(e=>e.textContent=LAPS);
  refreshSel();
}
function refreshSel(){
  $("playerGrid").querySelectorAll(".card").forEach(el=>el.classList.toggle("sel",+el.dataset.i===game.selPlayer));
  $("carGrid").querySelectorAll(".card").forEach(el=>el.classList.toggle("sel",+el.dataset.i===game.selCar));
  const P=PLAYERS[game.selPlayer], C=CARS[game.selCar], R=RARITY[C.rarity];
  $("pPrevName").textContent=P.name;
  $("pPrevTeam").textContent=[P.pos,P.kit.name].filter(Boolean).join(" · ");
  $("pPrevNum").textContent=P.num; $("playerScreen").style.setProperty("--kit",lightHex(P.kit.jersey)?P.kit.trim:P.kit.jersey); $("carScreen").style.setProperty("--kit",C.body);
  $("pPrevPerk").textContent=P.perk; $("pPrevTip").textContent=P.tip;
  $("cPrevName").textContent=C.name;
  $("cPrevRar").textContent=R.label; $("cPrevRar").style.background=R.color;
  $("cPrevSpec").textContent=C.onlyOne?"The only one in the world! Starts at Stick 3.":"";
  $("cPrevBars").innerHTML=[["SPEED",C.speed],["TURNING",C.handling],["TOUGH",C.tough]].map(([n,v])=>`<div>${n}</div><div class="bar"><i style="width:${Math.round(v*100)}%"></i></div>`).join("");
  store.set("racer",P.name); store.set("car",game.selCar);
  updatePreviews();
}
function refreshToggles(){
  const e=`${icon(game.easy?"check":"bolt")}${game.easy?"KID MODE: ON":"PRO MODE"}`;
  $("btnEasy").innerHTML=e; $("btnEasyTitle").innerHTML=e;
  for(const id of ["btnMusic","btnMusic2"])$(id).classList.toggle("off",!AUDIO.musicOn);
  for(const id of ["btnSfx","btnSfx2"])$(id).classList.toggle("off",!AUDIO.sfxOn);
  $("btnScheme").innerHTML=`${icon("swap")}${game.touchScheme==="dpad"?"BUTTONS":"JOYSTICK"}`;
  $("touchUI").classList.toggle("scheme-dpad",game.touchScheme==="dpad");
  $("touchUI").classList.toggle("scheme-stick",game.touchScheme==="stick");
  $("touchUI").classList.toggle("easy",game.easy);
  const bits=[];
  if(stats.wins)bits.push(`${icon("trophy")}<span>Wins <b>${stats.wins}</b></span>`);
  if(stats.goals)bits.push(`${icon("goal")}<span>Goals <b>${stats.goals}</b></span>`);
  if(stats.best)bits.push(`${icon("clock")}<span>Best race <b>${fmtT(stats.best)}</b></span>`);
  $("statLine").innerHTML=bits.join("");
}
function toggleEasy(){ game.easy=!game.easy; store.set("easy",game.easy?"1":"0"); refreshToggles(); sfx("ok"); }
function gotoTitle(){
  game.paused=false; setMusic("menu");
  if(!game.demo)startDemo();
  game.phase="title"; showScreen("title"); refreshToggles();
}
function gotoHow(){ showScreen("how"); }
function gotoPlayers(){ game.phase="players"; showScreen("players"); updatePreviews(); setMusic("menu"); }
function gotoCars(){ game.phase="cars"; showScreen("cars"); updatePreviews(); }
const click=(id,fn,snd="ok")=>{ $(id).onclick=()=>{ AUDIO.ensure(); if(snd)sfx(snd); fn(); }; };
click("btnPlay",()=>{ if(!+store.get("seenHow",0)){ store.set("seenHow",1); game.afterHow=gotoPlayers; gotoHow(); } else gotoPlayers(); });
click("btnHow",()=>{ game.afterHow=()=>showScreen("title"); gotoHow(); });
click("btnHowOk",()=>{ (game.afterHow||gotoPlayers)(); });
click("btnEasyTitle",toggleEasy,null); click("btnEasy",toggleEasy,null);
click("btnBackTitle",gotoTitle,"back"); click("btnToCars",gotoCars); click("btnBackPlayers",gotoPlayers,"back");
click("btnRace",()=>startMatch()); click("btnRematch",()=>startMatch()); click("btnRestart",()=>startMatch());
click("btnGarage",gotoPlayers); click("btnHome",gotoTitle,"back"); click("btnQuit",gotoTitle,"back");
click("btnResume",()=>togglePause(),"back"); click("btnPause",()=>togglePause());
for(const id of ["btnMusic","btnMusic2"])click(id,()=>{ AUDIO.setMusic(!AUDIO.musicOn); if(AUDIO.musicOn)AUDIO.music(game.music); refreshToggles(); });
for(const id of ["btnSfx","btnSfx2"])click(id,()=>{ AUDIO.setSfx(!AUDIO.sfxOn); refreshToggles(); });
click("btnScheme",()=>{ game.touchScheme=game.touchScheme==="dpad"?"stick":"dpad"; store.set("touchStyle",game.touchScheme); refreshToggles(); });
function togglePause(){
  if(game.demo||(game.phase!=="race"&&game.phase!=="countdown"))return;
  game.paused=!game.paused;
  showScreen(game.paused?"pause":null);
  if(game.paused)AUDIO.engine(0,false);
}
document.addEventListener("visibilitychange",()=>{ if(document.hidden&&!game.paused&&!game.demo&&(game.phase==="race"||game.phase==="countdown"))togglePause(); });
// the browser only lets sound start after a tap or key press
const firstGesture=()=>{ if(AUDIO.ensure())AUDIO.music(game.music); };
addEventListener("pointerdown",firstGesture); addEventListener("keydown",firstGesture);

/* ---------------- WHICH CONTROLS? ----------------
   Tablets and phones get the joystick, desktops get the arrow keys. A finger on the glass switches to the joystick and
   an arrow key switches back, so a touchscreen laptop or an iPad with a keyboard always shows what is being used. */
function setInputMode(touch){
  if(game.touch===touch)return;
  game.touch=touch; document.body.classList.toggle("touch",touch);
  $("touchUI").classList.toggle("active",touch&&!curScreen&&!game.demo);
  if(!touch){ input.joyActive=false; input.steer=0; input.throttle=null; }
}
addEventListener("pointerdown",e=>{ if(e.pointerType==="touch")setInputMode(true); },true);

/* ---------------- KEYBOARD ---------------- */
const DRIVE_KEYS=["arrowup","arrowdown","arrowleft","arrowright","w","a","s","d"];
addEventListener("keydown",e=>{
  const k=e.key.toLowerCase();
  if([" ","arrowup","arrowdown","arrowleft","arrowright"].includes(k))e.preventDefault();
  if(DRIVE_KEYS.includes(k))setInputMode(false);
  if(e.repeat)return;
  keys[k]=true;
  if(curScreen){                                    // a menu is up
    if(curScreen==="load")return;
    if(k==="arrowright"||k==="d")navMove(1,0); else if(k==="arrowleft"||k==="a")navMove(-1,0);
    else if(k==="arrowdown"||k==="s")navMove(0,1); else if(k==="arrowup"||k==="w")navMove(0,-1);
    else if(k==="enter"||k===" ")navActivate();
    else if(k==="escape"||k==="backspace"||(k==="p"&&curScreen==="pause"))navBack();
    return;
  }
  const p=game.cars[0];
  if(k==="escape"||k==="p")togglePause();
  else if((k==="e"||k==="f"||k==="enter")&&p)useItem(p);
  else if(k==="r"&&p&&game.phase==="race")rescue(p,true);
});
addEventListener("keyup",e=>{ keys[e.key.toLowerCase()]=false; });
addEventListener("blur",()=>{ for(const k in keys)keys[k]=false; });

/* ---------------- GAMEPAD ---------------- */
const gpPrev={};
function pollGamepad(dt){
  input.gp=false; input.gpThrowEdge=false; input.gpItemEdge=false;
  const pads=navigator.getGamepads?navigator.getGamepads():[]; let g=null;
  for(const q of pads){ if(q&&q.connected){g=q;break;} }
  if(!g)return;
  const b=i=>!!(g.buttons[i]&&(g.buttons[i].pressed||g.buttons[i].value>0.5));
  const edge=(name,v)=>{ const was=gpPrev[name]; gpPrev[name]=v; return v&&!was; };
  const ax=g.axes[0]||0, ay=g.axes[1]||0;
  const L=b(14)||ax<-0.55, R=b(15)||ax>0.55, U=b(12)||ay<-0.55, D=b(13)||ay>0.55;
  if(curScreen&&curScreen!=="load"){
    if(edge("L",L))navMove(-1,0); if(edge("R",R))navMove(1,0); if(edge("U",U))navMove(0,-1); if(edge("D",D))navMove(0,1);
    if(edge("A",b(0)))navActivate(); if(edge("B",b(1)))navBack(); if(edge("S",b(9))&&curScreen==="pause")navBack();
    return;
  }
  input.gp=true;
  input.gpSteer=Math.abs(ax)<0.14?(b(14)?-1:b(15)?1:0):clamp((ax-Math.sign(ax)*0.14)/0.86,-1,1);
  const gas=(g.buttons[7]&&g.buttons[7].value)||0, brake=(g.buttons[6]&&g.buttons[6].value)||0;
  input.gpThrottle=brake>0.1?-0.6*brake:(gas>0.1?gas:null);
  input.gpDrift=b(5)||b(4);
  input.gpThrowEdge=edge("A",b(0)); input.gpItemEdge=edge("X",b(2)||b(1)||b(3));
  if(edge("S",b(9)))togglePause();
}

/* ---------------- 3D PREVIEWS (pick screens) ---------------- */
// a small photo studio: the room panorama for reflections, one soft key light, a satin floor
function makePreview(canvasEl,rimK=1){
  const r=new THREE.WebGLRenderer({canvas:canvasEl,antialias:true,alpha:true});
  r.setPixelRatio(Math.min(devicePixelRatio,MOBILE?1.5:2));
  r.outputColorSpace=THREE.SRGBColorSpace; r.toneMapping=THREE.ACESFilmicToneMapping; r.toneMappingExposure=0.58;
  r.shadowMap.enabled=!FAST; r.shadowMap.type=THREE.PCFSoftShadowMap; r.useLegacyLights=false;
  const s=new THREE.Scene();
  const cam=new THREE.PerspectiveCamera(26,1,1,900);
  let env=null;
  if(ENV.srcRoom){ try{ const pm=new THREE.PMREMGenerator(r); env=pm.fromEquirectangular(ENV.srcRoom).texture; pm.dispose(); }catch(e){ console.warn(e); } }
  // a photographer's three lights: a warm key high on one side, a cool edge light behind each shoulder
  const key=new THREE.DirectionalLight(0xfff1dc,3.4); key.position.set(95,130,34);
  key.castShadow=true; key.shadow.mapSize.set(MOBILE?1024:2048,MOBILE?1024:2048); key.shadow.normalBias=0.7; key.shadow.bias=-0.0004; key.shadow.radius=4;
  key.shadow.camera.left=-60;key.shadow.camera.right=60;key.shadow.camera.top=60;key.shadow.camera.bottom=-60;
  const rim=new THREE.DirectionalLight(0xbfd8ff,3.6*rimK); rim.position.set(-80,70,-90);
  const rim2=new THREE.DirectionalLight(0xffd2a8,2.0*rimK); rim2.position.set(-90,50,90);
  s.add(key,rim,rim2);
  if(!env)s.add(new THREE.HemisphereLight(0xffffff,0x8a8f98,1.8));
  // the floor is a pool of light that fades out before any edge can show
  const pool=canvasTex(256,256,(c,w,h)=>{ const g=c.createRadialGradient(w/2,h/2,0,w/2,h/2,w/2); g.addColorStop(0,"#fff"); g.addColorStop(0.35,"#a8a8a8"); g.addColorStop(1,"#000"); c.fillStyle=g; c.fillRect(0,0,w,h); },{srgb:false});
  const floor=new THREE.Mesh(new THREE.CircleGeometry(92,64),new THREE.MeshStandardMaterial({color:0x2a3039,roughness:0.5,metalness:0,envMap:env,envMapIntensity:0.25,alphaMap:pool,transparent:true}));
  floor.rotation.x=-Math.PI/2; floor.receiveShadow=true; s.add(floor);
  const holder=new THREE.Group(); s.add(holder);
  return {r,s,cam,holder,floor,env,canvas:canvasEl,anim:null};
}
let pPrev=null,cPrev=null;
// the canvas covers the screen; slide the picture so the hero stands in the clear side (upright screens: in the top half)
function sizePreviews(){
  for(const p of [pPrev,cPrev]){
    if(!p)continue; const w=p.canvas.parentElement.clientWidth, h=p.canvas.parentElement.clientHeight;
    if(w>0&&h>0){ p.r.setSize(w,h,false); p.cam.aspect=w/h;
      if(w>h)p.cam.setViewOffset(w,h,-w*0.275,h*0.085,w,h); else p.cam.setViewOffset(w,h,0,h*(p===cPrev?0.25:0.265),w,h);
      p.cam.zoom=w>h?0.93*Math.min(1,(w/h)/1.5):p===cPrev?Math.min(0.62,(w/h)*0.72):Math.min(0.54,(w/h)*0.63); p.cam.updateProjectionMatrix(); }
  }
}
function updatePreviews(){
  if(game.phase!=="players"&&game.phase!=="cars")return;
  if(!pPrev){ pPrev=makePreview($("playerPrev")); cPrev=makePreview($("carPrev"),0.3); }
  sizePreviews();
  const P=PLAYERS[game.selPlayer], C=CARS[game.selCar];
  if(game.phase==="players"){
    pPrev.holder.clear(); pPrev.t=0;
    const fig=buildStandingDriver(P,36,{env:pPrev.env,envK:0.8}), pl=fig.userData.player; pPrev.holder.add(fig);
    let next=1.8, cheer=1;
    pPrev.anim=dt=>{ next-=dt; if(next<=0){ next=3.6; if(cheer++%3===2)pl.cheerT=1; else pl.throwT=1; } animPlayer(pl,{dt,steer:0,hasBall:true}); };
    pPrev.cam.position.set(158,50,62); pPrev.cam.lookAt(0,34.5,0);
  } else {
    cPrev.holder.clear(); cPrev.t=0;
    const v=buildVehicle(C,P,{env:cPrev.env,envK:0.8}); v.group.scale.setScalar(1.42); cPrev.holder.add(v.group);
    cPrev.anim=dt=>animPlayer(v.driver,{dt,steer:0,hasBall:true});
    cPrev.cam.position.set(158,46,122); cPrev.cam.lookAt(0,21,0);
  }
}
addEventListener("resize",()=>setTimeout(sizePreviews,60));

/* ================================================================
   RACE SETUP
   ================================================================ */
const ME=()=>game.demo?null:game.cars[0];
function makeCar(playerIdx,carIdx,spawn,isAI){
  const P=PLAYERS[playerIdx], C=CARS[carIdx];
  const st=C.cab==="soft"?3:1;
  const v=buildVehicle(C,P);
  v.group.scale.setScalar(RIG_SCALE);
  v.group.position.set(spawn.x,0,spawn.y);
  v.group.rotation.order="YXZ";
  v.blob.position.set(spawn.x,0.8,spawn.y);
  dynamic.add(v.group,v.blob);
  v.light(spawn.x,spawn.y);
  return {
    player:P, car:C, isAI, auto:false, mesh:v.group, bodyG:v.body, wheels:v.wheels, veh:v, driver:v.driver, lightT:Math.random()*0.08,
    x:spawn.x,y:spawn.y,a:spawn.a, vx:0,vy:0, r:22,
    h:0, hv:0, airborne:false, jumped:false, airT:0, onRamp:false, pitch:0, steerVis:0, kSteer:0,
    stick:st, ammo:stickStats(st).carry, cool:0,
    stun:0, invuln:0, spin:0, boostGlow:0, grace:0, driftT:0,
    hits:0, goals:0, gbs:0, shotAt:[], topStick:st, ai:{unstick:0,rev:0,turn:0,thinkT:0,lane:rnd(-60,60),skill:rnd(0.9,1.03),stuck:0},
    ti:-1, s:0, dist:0, lapDone:-1, lapStart:0, bestLap:0, finished:false, place:0, finishT:0, onShoulder:false,
    item:null, roll:0, rollItem:null, itemUseT:0, fx:{star:0,rocket:0,grip:0}, swingT:0, swung:false, swingFig:null, fxRing:null, dizzy:null,
    wrongT:0, stuckT:0, rank:1,
  };
}
let GB_RING=null, DIZZY_MAT=null;
function makeGroundBall(x,y,vx,vy){
  const g={x,y,vx:vx||0,vy:vy||0,r:10,ti:-1,mesh:ballMesh(10,true),ring:null,ph:Math.random()*TAU};
  if(!GB_RING){ GB_RING=glow(0xffd23f,0.85); GB_RING.transparent=true; GB_RING.opacity=0.75; GB_RING.depthWrite=false; GB_RING.polygonOffset=true; GB_RING.polygonOffsetFactor=-6; GB_RING.polygonOffsetUnits=-6; }
  const ring=new THREE.Mesh(GEO("gbRing",()=>{ const q=new THREE.RingGeometry(12,13.6,40); q.rotateX(-Math.PI/2); return q; }),GB_RING);
  ring.position.set(x,1.3,y); ring.renderOrder=3; g.ring=ring; dynamic.add(ring);
  g.mesh.position.set(x,4.5,y); dynamic.add(g.mesh);
  return g;
}
const dropGroundBall=(x,y,vx,vy)=>{ if(game.groundBalls.length<26)game.groundBalls.push(makeGroundBall(x,y,vx||rnd(-60,60),vy||rnd(-60,60))); };
const removeMesh=o=>{ if(o.mesh)dynamic.remove(o.mesh); if(o.ring)dynamic.remove(o.ring); };
function clearMatch(){
  for(const c of game.cars){ if(c.fxRing)unlitFree(c.fxRing.material); }
  dynamic.clear(); FX.clear();
  game.cars=[]; game.balls=[]; game.groundBalls=[];
  $("tags").innerHTML=""; tagEls.length=0; $("msgs").innerHTML="";
  for(const b of ITEM_SPOTS){ b.t=0; b.mesh.visible=true; }
  game.raceT=0; game.finishCount=0; game.gbTimer=0; game.shake=0; game.hitStop=0; game.paused=false; game.orbit=0; game.result=null;
  hudCache={};
  for(const id of ["speedfx","reticle","coach"])$(id).classList.remove("on");
  for(const g of GOALS){ g.pulse=0; g.mesh.scale.set(1,1,1); }
  $("banner").className="ol"; $("countdown").classList.remove("active");
}
function fillGrid(first){
  const cars=first?[first]:[];
  const pPool=PLAYERS.map((_,i)=>i).filter(i=>!first||PLAYERS[i]!==first.player);
  const cPool=CARS.map((_,i)=>i).filter(i=>(!first||CARS[i]!==first.car)&&!CARS[i].onlyOne);
  while(cars.length<N_RACERS){
    const pi=pPool.splice(Math.floor(Math.random()*pPool.length),1)[0];
    const ci=cPool.splice(Math.floor(Math.random()*cPool.length),1)[0];
    cars.push(makeCar(pi,ci,SPAWNS[cars.length],true));
  }
  // the human starts on the back row (SPAWNS[0]); everyone else fills the grid ahead
  for(const c of cars){ c.ti=trackNearest(c.x,c.y); c.s=TRACK.pts[c.ti].s; c.dist=c.s-1; c.mesh.rotation.y=-c.a; }
  game.cars=cars;
  game.groundBalls=GB_SPOTS.map(([x,y])=>makeGroundBall(x,y,0,0));
}
function startMatch(){
  AUDIO.ensure();
  clearMatch(); game.demo=false;
  fillGrid(makeCar(game.selPlayer,game.selCar,SPAWNS[0],false));
  game.countT0=game.countT=3.7+Math.random()*0.5; game.phase="countdown"; cdShown="";
  showScreen(null);
  $("countdown").classList.add("active"); $("cdNum").textContent=""; $("cdNum").className="ol";
  setStartLights(0); setMusic("off");
  const p=game.cars[0];
  camera.position.set(p.x+Math.cos(p.a+Math.PI+1.5)*170,58,p.y+Math.sin(p.a+Math.PI+1.5)*170);
  camLook.set(p.x,15,p.y);
  buildTags();
  $("keysHint").classList.remove("hide"); setTimeout(()=>$("keysHint").classList.add("hide"),14000);
  coachReset();
}
// attract mode: six computer racers lap the circuit behind the title screen
function startDemo(){
  clearMatch(); game.demo=true;
  fillGrid(null);
  // a loose pack rolling toward the start line, not a bumper-to-bumper grid
  game.cars.forEach((c,i)=>{
    const q=trackPt(0.90+i*0.013), l=Math.hypot(q.dx,q.dy)||1, lat=(i%2?1:-1)*(38+i*5);
    c.x=q.x-q.dy/l*lat; c.y=q.y+q.dx/l*lat; c.a=Math.atan2(q.dy,q.dx);
    c.vx=Math.cos(c.a)*300; c.vy=Math.sin(c.a)*300;
    c.ti=trackNearest(c.x,c.y); c.s=TRACK.pts[c.ti].s; c.dist=c.s-1; c.mesh.rotation.y=-c.a; c.mesh.position.set(c.x,0,c.y);
  });
  game.phase="title"; setStartLights(0);
  const p=game.cars[2]; camera.position.set(p.x-Math.cos(p.a)*170,95,p.y-Math.sin(p.a)*170); camLook.set(p.x,15,p.y);
}

/* ================================================================
   THROWING, HITS AND POWER-UPS
   ================================================================ */
function effStats(c){
  const S=stickStats(c.stick), m=c.player.mod;
  return { throwSpeed:S.throwSpeed*(m.throw||1), cooldown:S.cooldown*(m.cool||1), ballR:S.ballR, range:S.range*(m.range||1),
           carry:S.carry, spread:S.spread, stun:S.stun*(m.bigHit||1) };
}
// the rival a throw from c (heading ang) would go for: closest one inside the aim cone
function findTarget(c,S,ang,cone){
  let best=null,bestD=1e9;
  for(const o of game.cars){
    if(o===c||o.invuln>0)continue;
    const d=dist(c.x,c.y,o.x,o.y); if(d>S.range*1.15)continue;
    const lead=d/S.throwSpeed, a=Math.atan2(o.y+o.vy*lead-c.y,o.x+o.vx*lead-c.x);
    if(Math.abs(angDiff(ang,a))<cone&&d<bestD){ bestD=d; best={o,a,d}; }
  }
  return best;
}
const aimCone=c=>(!c.isAI&&game.easy)?0.8:0.45;
function spawnBall(c,ang,S,o={}){
  const sp=S.throwSpeed*(o.speed||1);
  const b={x:c.x+Math.cos(c.a)*30,y:c.y+Math.sin(c.a)*30,vx:Math.cos(ang)*sp,vy:Math.sin(ang)*sp,owner:c,state:"out",travel:0,range:S.range*(o.range||1),
    r:S.ballR,ti:c.ti,retT:0,storm:!!o.storm,target:o.target||null,homing:o.homing||0,mesh:ballMesh(S.ballR,false),trail:0};
  b.mesh.position.set(b.x,34,b.y); dynamic.add(b.mesh); game.balls.push(b);
}
// the net a throw from c would go at: in reach, c out in front of the mouth, not behind the thrower, one shot per net per lap
function findGoal(c,S,ang){
  const maxD=Math.max(S.range*1.3,620); let best=null;
  for(let i=0;i<GOALS.length;i++){
    const g=GOALS[i]; if(c.shotAt[i]!==undefined&&c.dist-c.shotAt[i]<0.5)continue;
    const dx=c.x-g.x, dy=c.y-g.y, d=Math.hypot(dx,dy)||1; if(d>maxD||d<60)continue;
    const q=(dx*g.fx+dy*g.fy)/d; if(q<0.2)continue;
    const a=Math.atan2(g.y-c.y,g.x-c.x); if(Math.abs(angDiff(ang,a))>1.75)continue;
    if(!best||d<best.d)best={g,i,a,d,q,maxD};
  }
  return best;
}
// rip one at the net. Closer and more head-on is likelier to go in, a better stick helps, and Kid Mode nearly always scores
function shootGoal(c,t,S){
  const g=t.g, kid=!c.isAI&&game.easy;
  let p=clamp(0.3+0.55*t.q-0.35*(t.d/t.maxD)+c.stick*0.006,0.15,0.95);
  if(kid)p=Math.max(p,0.88); if(c.isAI)p*=0.75;
  const score=game.forceGoal!==undefined?game.forceGoal:Math.random()<p;
  const lx=-g.fy, ly=g.fx;                                                   // along the goal line
  const off=score?rnd(-0.3,0.3)*g.w:(Math.random()<0.5?-1:1)*g.w*0.5, tz=score?rnd(g.h*0.25,g.h*0.68):rnd(g.h*0.45,g.h*0.98);
  const tx=g.x+lx*off-g.fx*(score?26:0), ty=g.y+ly*off-g.fy*(score?26:0), d=dist(c.x,c.y,tx,ty)||1, sp=S.throwSpeed*1.2;
  const b={x:c.x,y:c.y,vx:(tx-c.x)/d*sp,vy:(ty-c.y)/d*sp,owner:c,state:"shot",t:0,T:d/sp,x0:c.x,y0:c.y,z0:c.h+36,tx,ty,tz,goal:g,score,
    r:S.ballR,ti:c.ti,mesh:ballMesh(S.ballR,false),trail:0};
  b.mesh.position.set(b.x,b.z0,b.y); dynamic.add(b.mesh); game.balls.push(b);
}
function goalScored(c,g){
  const me=ME(), mine=c===me;
  c.goals++; g.pulse=1;
  if(c.stick<MAX_STICK){ c.stick++; c.topStick=Math.max(c.topStick,c.stick); }
  c.ammo=Math.min(effStats(c).carry,c.ammo+1);                                // a fresh ball comes straight back out
  c.boostGlow=Math.max(c.boostGlow,1.1);
  if(c.driver)c.driver.cheerT=1;
  FX.confetti(g.x-g.fx*30,g.h*0.9,g.y-g.fy*30,FAST?14:(mine?70:30),120);
  FX.ring(g.x+g.fx*40,g.y+g.fy*40,0xffffff,170,0.5);
  if(mine){
    banner("GOAL!","gold"); sfx("horn"); setTimeout(()=>sfx("level"),260); flash("#ffd23f"); game.shake=Math.max(game.shake,6);
    addMsg(`Goal! Stick ${c.stick}`,"#ffd23f"); coachDone("goal");
    $("stickBadge").classList.remove("up"); void $("stickBadge").offsetWidth; $("stickBadge").classList.add("up");
  } else if(me&&!game.demo&&dist(me.x,me.y,g.x,g.y)<1100){ sfx("net"); addMsg(`${firstName(c)} scored`,"#c8d5e8"); }
}
// off the pipe: the ball kicks back out onto the turf as a ground ball
function goalMissed(c,g,b){
  const me=ME(), i=trackNearest(g.x,g.y), tp=TRACK.pts[i], lat=clamp(trackLat(g.x,g.y,i),-(WALL_OFF-50),WALL_OFF-50);
  const lx=tp.x+tp.nx*lat+rnd(-40,40), ly=tp.y+tp.ny*lat+rnd(-40,40);
  game.balls.push({state:"reb",x:b.x,y:b.y,x0:b.x,y0:b.y,z0:b.tz,tx:lx,ty:ly,t:0,T:0.75,owner:c,r:b.r,mesh:b.mesh,trail:0,vx:0,vy:0});
  FX.puff(b.x,b.tz,b.y,{n:6,color:0xffffff,speed:70,up:40,size:2.2,life:0.3,floor:false});
  if(c===me){ sfx("pipe"); addMsg("Off the pipe!","#ff6b78"); }
  else if(me&&!game.demo&&dist(me.x,me.y,g.x,g.y)<900)sfx("pipe");
}
function tryThrow(c,aimAng){
  const S=effStats(c);
  if(c.cool>0||c.ammo<=0||c.stun>0||c.swingT>0||game.phase==="countdown"||c.finished)return false;
  let ang=aimAng!==undefined?aimAng:c.a;
  const t=findTarget(c,S,ang,aimCone(c)), kid=!c.isAI&&game.easy, gl=findGoal(c,S,ang);
  // a net in reach comes first, unless the thrower pointed (tapped) closer to a rival
  const atGoal=!!gl&&(!t||aimAng===undefined||Math.abs(angDiff(ang,gl.a))<=Math.abs(angDiff(ang,t.a))+0.25);
  c.ammo--; c.cool=S.cooldown; if(c.driver)c.driver.throwT=1;
  if(atGoal){ c.shotAt[gl.i]=c.dist; shootGoal(c,gl,S); }
  else {
    if(t)ang=kid?t.a:lerp(ang,ang+angDiff(ang,t.a),0.8);
    const n=S.spread;
    for(let i=0;i<n;i++)spawnBall(c,ang+(n===1?0:(i-(n-1)/2)*0.16),S,{target:t&&t.o,homing:kid?2.4:(c.isAI?0:0.9)});
  }
  if(!c.isAI){ sfx("throw"); coachDone(atGoal?"goal":"throw"); }
  return true;
}
// somebody got got: stun + spin the victim, hand the attacker the next stick and a burst of speed
function spinOut(victim,th,kx,ky,stunMul=1){
  const S=effStats(th), me=ME(), mine=th===me, onMe=victim===me;
  victim.stun=S.stun*(victim.player.mod.stun||1)*(1.15-victim.car.tough*0.4)*stunMul*(onMe&&game.easy?0.7:1);
  victim.invuln=victim.stun+1.4; victim.grace=victim.stun+5;
  victim.spin=0; victim.swingT=0; victim.driftT=0; victim.roll=0;
  victim.vx+=kx; victim.vy+=ky; victim.hv=150; victim.airborne=true; victim.jumped=false;
  if(victim.driver)victim.driver.hitT=1;
  const lost=victim.stick>1;
  victim.stick=Math.max(1,victim.stick-1);
  if(victim.ammo>0){ victim.ammo--; dropGroundBall(victim.x,victim.y); }
  th.hits++;
  if(th.stick<MAX_STICK){
    th.stick++; th.topStick=Math.max(th.topStick,th.stick);
    th.ammo=Math.min(effStats(th).carry,th.ammo+1);
  }
  th.boostGlow=Math.max(th.boostGlow,0.55);
  FX.burst(victim.x,victim.y,0xffffff,mine||onMe?16:8); FX.dust(victim.x,victim.y,6); FX.ring(victim.x,victim.y,0xffffff,130,0.4);
  if(mine){
    addMsg(`Plunked ${firstName(victim)}! Stick ${th.stick}`,"#ffd23f"); sfx("hit"); setTimeout(()=>sfx("level"),140);
    flash("#ffd23f"); game.hitStop=0.07; game.shake=Math.max(game.shake,7); coachDone("hit");
    $("stickBadge").classList.remove("up"); void $("stickBadge").offsetWidth; $("stickBadge").classList.add("up");
    if(th.stick%10===0)banner(`STICK ${th.stick}!`,"blue");
  }
  if(onMe){
    addMsg(lost?`${firstName(th)} plunked you! Stick down`:`${firstName(th)} plunked you!`,"#ff6b78"); sfx("ouch");
    flash("#ff4d5e"); game.hitStop=0.06; game.shake=Math.max(game.shake,11);
  }
}
function landHit(ball,victim){
  spinOut(victim,ball.owner,ball.vx*0.4,ball.vy*0.4);
  dropGroundBall(ball.x,ball.y,ball.vx*0.1,ball.vy*0.1);
}
// which power-up a water bottle gives: racers at the back get the stronger catch-up items more often
function rollItem(c){
  const t=(c.rank-1)/Math.max(1,game.cars.length-1);
  const w={star:lerp(0.35,1.6,t),rocket:lerp(0.6,1.9,t),grip:lerp(1.4,0.6,t),swing:lerp(1.2,0.6,t),storm:lerp(1.4,1.0,t)};
  let r=Math.random()*Object.values(w).reduce((a,b)=>a+b,0);
  for(const id of POWERUP_IDS){ r-=w[id]; if(r<=0)return id; }
  return "storm";
}
function useItem(c){
  if(!c.item||game.phase==="countdown"||c.stun>0||c.swingT>0||c.finished)return;
  const id=c.item, P=POWERUPS[id], mine=c===ME(); c.item=null;
  if(mine){ addMsg(P.name+"!",P.color); coachDone("item"); }
  if(id==="star"){ c.fx.star=P.dur; c.invuln=Math.max(c.invuln,P.dur); if(mine)sfx("star"); FX.ring(c.x,c.y,0xffd23f,150,0.5); }
  else if(id==="rocket"){ c.fx.rocket=P.dur; if(mine)sfx("boost"); FX.ring(c.x,c.y,0xff6a3c,150,0.5); }
  else if(id==="grip"){ c.fx.grip=P.dur; if(mine)sfx("grip"); FX.ring(c.x,c.y,0x35b8ff,150,0.5); }
  else if(id==="swing"){ c.swingT=1.8; c.swung=false; if(mine)sfx("jump"); }
  else if(id==="storm"){
    const S=effStats(c);
    for(let i=0;i<6;i++)spawnBall(c,c.a+(i-2.5)*0.2,S,{speed:rnd(0.85,1.05),range:1.15,storm:true});
    if(c.driver)c.driver.throwT=1;
    if(mine){ sfx("throw"); setTimeout(()=>sfx("throw"),90); }
  }
}
// the swing lands: everyone close gets plunked
function doSwing(c){
  let n=0;
  for(const o of game.cars){
    if(o===c||o.invuln>0)continue;
    const d=dist(c.x,c.y,o.x,o.y);
    if(d<160){ spinOut(o,c,(o.x-c.x)/(d||1)*260,(o.y-c.y)/(d||1)*260,1.3); n++; }
  }
  FX.dust(c.x,c.y,10); FX.ring(c.x,c.y,0xffffff,180,0.5);
  if(c===ME()){ game.shake=Math.max(game.shake,8); sfx("swing"); addMsg(n?`Checked ${n}!`:"Swing and a miss","#3ddc6f"); }
}
function raceOrder(){
  return [...game.cars].sort((a,b)=>{
    if(a.finished&&b.finished)return a.place-b.place;
    if(a.finished!==b.finished)return a.finished?-1:1;
    return b.dist-a.dist;
  });
}
// lift a racer back onto the middle of the turf, facing the right way
function rescue(c,manual){
  if(c.finished||c.swingT>0)return;
  const i=trackNearest(c.x,c.y,c.ti), p=TRACK.pts[i];
  FX.puff(c.x,16,c.y,{n:10,color:0xffffff,speed:120,up:120,size:4,life:0.5});
  c.x=p.x; c.y=p.y; c.ti=i; c.a=Math.atan2(p.dy,p.dx); c.vx=p.dx*140; c.vy=p.dy*140;
  c.stun=0; c.spin=0; c.invuln=Math.max(c.invuln,1.6); c.stuckT=0; c.wrongT=0; c.h=34; c.hv=0; c.airborne=true; c.jumped=false; c.kSteer=0;
  FX.ring(c.x,c.y,0x7fd4ff,120,0.5);
  if(c===ME()){ addMsg("Back on track!","#7fd4ff"); sfx("rescue"); bannerOff(); }
}

/* ================================================================
   CAR PHYSICS
   ================================================================ */
function rampAt(c){
  for(const r of RAMPS){
    const dx=c.x-r.x, dy=c.y-r.y, ca=Math.cos(r.ang), sa=Math.sin(r.ang);
    const along=dx*ca+dy*sa, side=-dx*sa+dy*ca;
    if(Math.abs(side)<r.w/2+4&&along>-r.len/2&&along<r.len/2){ const v=c.vx*ca+c.vy*sa; if(v>40)return {r,along,v}; }
  }
  return null;
}
function updateCar(c,dt){
  const m=c.player.mod, me=c===ME(), human=me&&!c.auto, kid=human&&game.easy;
  const maxSpd=(330+c.car.speed*260)*(m.speed||1)*(1+(c.stick-1)*0.004);   // every stick level adds a little top end
  const turnRate=(2.0+c.car.handling*1.6)*(m.handling||1);
  const racing=game.phase!=="countdown";
  let throttle=0,steer=0,drift=false;
  if(c.stun>0){
    c.stun-=dt; c.spin+=dt*12;
  } else if(!racing){
    // on the grid: engines idle
  } else if(human){
    // keyboard: digital keys eased into an analog steer so it feels like a stick
    const kS=(keys["a"]||keys["arrowleft"]?-1:0)+(keys["d"]||keys["arrowright"]?1:0);
    c.kSteer=lerp(c.kSteer,kS,Math.min(1,(kS?9:16)*dt));
    let kThr=null;
    if(keys["w"]||keys["arrowup"])kThr=1;
    if(keys["s"]||keys["arrowdown"])kThr=-0.6;
    const jSteer=input.joyActive?input.steer:0, jThr=input.joyActive?input.throttle:null;
    const gSteer=input.gp?input.gpSteer:0, gThr=input.gp?input.gpThrottle:null;
    const dSteer=input.dragActive?input.dragSteer:0;                      // touch: drag anywhere to turn
    steer=clamp(c.kSteer+jSteer+gSteer+dSteer,-1,1);
    throttle=kThr!==null?kThr:(jThr!==null?jThr:(gThr!==null?gThr:0));
    if(game.easy&&throttle===0&&kThr===null&&gThr===null)throttle=1;                     // Kid Mode drives itself unless braking
    drift=!!(keys["shift"]||(input.gp&&input.gpDrift));
    if(keys[" "]||keys["x"]||(input.gp&&input.gpThrowEdge))tryThrow(c);
    if(input.gp&&input.gpItemEdge)useItem(c);
    const tp=TRACK.pts[c.ti<0?0:c.ti], lat=trackLat(c.x,c.y,c.ti<0?0:c.ti);
    const wrong=Math.abs(angDiff(c.a,Math.atan2(tp.dy,tp.dx)))>1.75;
    if(kid){
      // smart steering: ease toward a point ahead on the road, firmly near the walls or when facing
      // backwards, but always let the kid's own steering win when they push
      const aim=trackAt(c.s+0.025,lat*0.4);
      const want=clamp(angDiff(c.a,Math.atan2(aim.y-c.y,aim.x-c.x))*2.2,-1,1);
      const edge=clamp((Math.abs(lat)-60)/70,0,1);
      const w=0.22+0.5*edge+(wrong?0.45:0);
      steer=clamp(steer*(1-0.35*w)+want*w*(1-Math.abs(steer)*0.6),-1,1);
    }
    // wrong way + stuck helpers
    c.wrongT=wrong&&Math.hypot(c.vx,c.vy)>30?c.wrongT+dt:0;
    if(c.wrongT>0.9)banner("WRONG WAY","red hold"); else if(bannerIs("WRONG WAY"))bannerOff();
    if(c.wrongT>(game.easy?2.4:6))rescue(c);
    c.stuckT=(throttle>0.3&&Math.hypot(c.vx,c.vy)<28&&c.swingT<=0&&!c.airborne)?c.stuckT+dt:0;
    if(c.stuckT>(game.easy?1.6:3))rescue(c);
  } else {
    const o=aiDrive(c,dt); throttle=o.throttle; steer=o.steer;
  }
  // timers
  for(const k in c.fx)c.fx[k]=Math.max(0,c.fx[k]-dt);
  c.grace=Math.max(0,c.grace-dt);
  if(c.roll>0){                                         // rummaging in the cooler: the power-up roulette is spinning
    c.roll-=dt;
    if(c.roll<=0){ c.item=c.rollItem; c.rollItem=null; c.itemUseT=rnd(0.6,2.5); if(me){ sfx("item"); coach("item"); } }
  }
  if(c.swingT>0){                                       // hopped out: park it, then the swing lands
    const prev=c.swingT; c.swingT-=dt; throttle=0; steer=0;
    if(prev>0.9&&c.swingT<=0.9&&!c.swung){ c.swung=true; doSwing(c); }
  }
  const hx=Math.cos(c.a),hy=Math.sin(c.a),nx=-hy,ny=hx, air=c.airborne&&c.h>4;
  let fwd=c.vx*hx+c.vy*hy, lat=c.vx*nx+c.vy*ny;
  if(c.stun<=0&&c.swingT<=0){
    if(!air)fwd+=throttle*(throttle>0?620:480)*(c.fx.rocket>0?1.8:1)*dt;
    c.a+=steer*turnRate*(c.fx.grip>0?1.5:1)*(drift?1.18:1)*(air?0.3:1)*dt*clamp(Math.abs(fwd)/180,0,1)*(fwd<-20?-1:1);
  }
  fwd*=Math.pow(c.swingT>0?0.02:(air?0.97:0.72),dt);
  const grip=air?0.4:(c.fx.grip>0?14:(drift?2.2:9));
  lat*=Math.max(0,1-grip*dt);
  let cap=maxSpd; if(c.boostGlow>0)cap=maxSpd*1.55;
  if(c.fx.rocket>0){ cap=maxSpd*1.75; if(!air&&Math.random()<dt*22)FX.smoke(c.x-hx*30+nx*rnd(-10,10),c.y-hy*30+ny*rnd(-10,10)); }
  if(c.onShoulder&&c.fx.grip<=0&&!air){ cap*=game.easy?0.8:0.64; fwd*=Math.pow(game.easy?0.72:0.5,dt); }      // off the racing surface
  if(c.isAI){
    cap*=c.ai.skill;
    const p=ME();
    if(p){ const lead=c.dist-p.dist; cap*=game.easy?clamp(0.92-lead*0.75,0.6,1.06):clamp(1-lead*0.35,0.86,1.12); }   // rubber band around the human
    if(c.finished)cap*=0.6;
  } else if(c.auto)cap*=0.55;
  fwd=clamp(fwd,-maxSpd*0.5,cap);
  c.vx=hx*fwd+nx*lat; c.vy=hy*fwd+ny*lat;
  c.x+=c.vx*dt; c.y+=c.vy*dt;
  // boost pads
  for(const p of PADS){
    if(dist(c.x,c.y,p.x,p.y)<p.r&&c.boostGlow<=0.2&&!air){
      c.vx+=Math.cos(p.ang)*420; c.vy+=Math.sin(p.ang)*420; c.boostGlow=0.9;
      FX.ring(p.x,p.y,0xffd23f,120,0.35);
      if(me)sfx("boost");
    }
  }
  // drift: hold it through a bend, let go for a mini-boost
  if(drift&&Math.abs(steer)>0.3&&fwd>200&&!air&&c.stun<=0){
    c.driftT+=dt;
    const tier=c.driftT>1.7?2:(c.driftT>0.8?1:0);
    if(Math.random()<dt*(22+tier*10))FX.smoke(c.x-hx*22+nx*rnd(-12,12),c.y-hy*22+ny*rnd(-12,12));
    if(tier&&Math.random()<dt*22)FX.puff(c.x-hx*24+nx*rnd(-12,12),3,c.y-hy*24+ny*rnd(-12,12),{n:1,color:tier>1?0xffb060:0xfff0c8,speed:60,up:60,size:1.3,life:0.25,grav:300});
  } else {
    if(c.driftT>0.8&&c.stun<=0){ c.boostGlow=Math.max(c.boostGlow,c.driftT>1.7?0.95:0.5); if(me)sfx("drift"); }
    c.driftT=0;
  }
  c.boostGlow=Math.max(0,c.boostGlow-dt);
  if(c.boostGlow>0.55&&!air&&Math.random()<dt*20)FX.smoke(c.x-hx*28+nx*rnd(-10,10),c.y-hy*28+ny*rnd(-10,10));
  // ramps + air
  const ramp=c.airborne?null:rampAt(c);
  if(ramp){
    c.h=ramp.r.h*(ramp.along+ramp.r.len/2)/ramp.r.len; c.onRamp=ramp;
  } else if(c.onRamp&&!c.airborne){
    const r=c.onRamp; c.onRamp=null;
    if(r.v>150){ c.airborne=true; c.jumped=true; c.airT=0; c.hv=110+r.v*0.44; if(me)sfx("jump"); }
  }
  if(c.airborne){
    c.hv-=900*dt; c.h+=c.hv*dt; c.airT+=dt;
    if(c.h<=0&&c.hv<=0){
      c.h=0; c.airborne=false;
      if(c.jumped){
        FX.dust(c.x,c.y,8); FX.ring(c.x,c.y,0xffffff,90,0.3);
        if(c.airT>0.45){ c.boostGlow=Math.max(c.boostGlow,0.45); if(me){ addMsg("Air time!","#7fd4ff"); } }
        if(me){ sfx("land"); game.shake=Math.max(game.shake,5); }
      }
      c.jumped=false; c.hv=0;
    }
  } else if(!ramp){ c.h=lerp(c.h,0,Math.min(1,16*dt)); }
  // track walls, shoulders and lap progress
  {
    const hit=trackContain(c,c.r-4,1.4);
    if(hit&&hit.vn>140){ FX.dust(c.x+hit.nx*18,c.y+hit.ny*18,4,0xffffff); if(human){ game.shake=Math.max(game.shake,5); sfx("wall"); } }
    const tp=TRACK.pts[c.ti];
    c.onShoulder=Math.abs(trackLat(c.x,c.y,c.ti))>TRACK_W/2+6;
    let ds=tp.s-c.s; if(ds>0.5)ds-=1; else if(ds<-0.5)ds+=1; c.s=tp.s;
    if(racing&&!c.finished){
      c.dist+=ds;
      const lap=Math.floor(c.dist);
      if(lap>c.lapDone){
        c.lapDone=lap;
        if(lap>=1){ const lt=game.raceT-c.lapStart; if(!c.bestLap||lt<c.bestLap)c.bestLap=lt; }
        c.lapStart=game.raceT;
        if(lap>=LAPS&&!game.demo){
          c.finished=true; c.place=++game.finishCount; c.finishT=game.raceT;
          if(me)playerFinished(c);
          else if(!ME().finished)addMsg(`${firstName(c)} finished ${ORD[c.place]}`,"#c8d5e8");
        } else if(lap>=1&&me){
          if(lap===LAPS-1){ banner("FINAL LAP!","red"); sfx("finalLap"); setMusic("final"); } else { banner(`LAP ${lap+1}`,"blue"); sfx("lap"); }
        }
      }
    }
  }
  for(const o of game.cars){
    if(o===c)continue;
    const d=dist(c.x,c.y,o.x,o.y),min=c.r+o.r;
    if(d<min&&d>0&&Math.abs(c.h-o.h)<26){
      const px=(c.x-o.x)/d,py=(c.y-o.y)/d,ov=(min-d)/2;
      c.x+=px*ov;c.y+=py*ov;o.x-=px*ov;o.y-=py*ov;
      const rvx=c.vx-o.vx,rvy=c.vy-o.vy,vn=rvx*px+rvy*py;
      if(vn<0){c.vx-=vn*px*0.6;c.vy-=vn*py*0.6;o.vx+=vn*px*0.6;o.vy+=vn*py*0.6;}
      if(c.fx.star>0&&o.fx.star<=0&&o.invuln<=0)spinOut(o,c,-px*300,-py*300,1.2);   // star power: bumps spin rivals out
    }
  }
  c.cool=Math.max(0,c.cool-dt); c.invuln=Math.max(0,c.invuln-dt);
  // water bottles: grab one for a power-up (one held at a time)
  if(!c.item&&c.roll<=0&&c.stun<=0&&racing&&!c.finished){
    for(const b of ITEM_SPOTS){
      if(b.t>0||dist(c.x,c.y,b.x,b.y)>42)continue;
      c.rollItem=rollItem(c); c.roll=1.25; b.t=4; b.mesh.visible=false;
      FX.puff(b.x,14,b.y,{n:8,color:0xdff3ff,speed:90,up:120,size:1.6,life:0.4});
      if(me)sfx("scoop");
      break;
    }
  }
  // ground balls: the crosse pulls loose balls in from a long way off
  const scoopR=c.r+30*(m.scoop||1)+(m.scoop?10:0)+(kid?10:0), pullR=scoopR*2.6;
  const S=effStats(c);
  for(let i=game.groundBalls.length-1;i>=0;i--){
    const g=game.groundBalls[i];
    if(c.ammo>=S.carry||c.stun>0)break;
    const d=dist(c.x,c.y,g.x,g.y);
    if(d<pullR&&d>=scoopR){ const k=(1-d/pullR)*620*dt; g.vx+=(c.x-g.x)/d*k; g.vy+=(c.y-g.y)/d*k; }
    if(d<scoopR){
      removeMesh(g); game.groundBalls.splice(i,1); c.ammo++; c.gbs++;
      if(me){ sfx("scoop"); }
    }
  }
  if(me&&c.ammo===0&&racing&&!c.finished)coach("empty");
  // ---- visuals ----
  if(!c.fxRing){
    c.fxRing=new THREE.Mesh(GEO("fxRing",()=>new THREE.TorusGeometry(36,1.3,8,48)),glow(0xffd23f,1.3));
    c.fxRing.rotation.x=Math.PI/2; c.fxRing.visible=false; dynamic.add(c.fxRing);
  }
  const fxOn=c.fx.star>0?0xffd23f:(c.fx.grip>0?0x35b8ff:(c.fx.rocket>0?0xff6a3c:0));
  c.fxRing.visible=!!fxOn;
  if(fxOn){
    setUnlit(c.fxRing.material,fxOn);
    c.fxRing.position.set(c.x,c.h+2.2,c.y); c.fxRing.scale.setScalar(1+0.06*Math.sin(game.t*9));
    if(c.fx.star>0&&Math.random()<dt*14)FX.sparkle(c.x,c.h+26,c.y,pick([0xffd23f,0xffffff]),1);
  }
  if(c.swingT>0){                                        // out of the hatch and onto the floor for the big check
    if(!c.swingFig){
      c.swingFig=buildStandingDriver(c.player,UNITS_PER_M*RIG_SCALE); dynamic.add(c.swingFig);
      for(const mt of c.swingFig.userData.player.mats){ mt.userData.envK=1; sunOutside(mt,c.veh.sunU); c.veh.mats.push(mt); }
      c.lightT=0;
    }
    const u=clamp((1.8-c.swingT)/0.9,0,1), e=u*u*(3-2*u), pl=c.swingFig.userData.player;
    if(!c.swingFig.visible||pl.swingArmed!==true){ pl.throwT=1; pl.swingArmed=true; }
    c.swingFig.visible=true; c.swingFig.position.set(c.x+nx*38,0,c.y+ny*38); c.swingFig.rotation.y=-c.a-e*TAU;
    animPlayer(pl,{dt:dt*0.55,steer:0,hasBall:false});
  } else if(c.swingFig&&c.swingFig.visible){ c.swingFig.visible=false; c.swingFig.userData.player.swingArmed=false; }
  if(c.stun>0){
    if(!c.dizzy){
      if(!DIZZY_MAT)DIZZY_MAT=glow(0xffe9a8,1.2);
      c.dizzy=new THREE.Group();
      for(let i=0;i<3;i++){ const s=new THREE.Mesh(GEO("dz",()=>new THREE.OctahedronGeometry(2.6,0)),DIZZY_MAT); s.position.set(Math.cos(i/3*TAU)*13,0,Math.sin(i/3*TAU)*13); c.dizzy.add(s); }
      dynamic.add(c.dizzy);
    }
    c.dizzy.visible=true; c.dizzy.position.set(c.x,c.h+50,c.y); c.dizzy.rotation.y+=dt*7;
  } else if(c.dizzy)c.dizzy.visible=false;
  const pitchT=c.onRamp&&!c.airborne?0.27:(c.airborne&&c.jumped?clamp(c.hv/800,-0.3,0.34):0);
  c.pitch=lerp(c.pitch,pitchT,Math.min(1,10*dt));
  c.mesh.position.set(c.x,c.h,c.y);
  c.mesh.rotation.set(0,-(c.a+(c.stun>0?c.spin:0)),c.pitch);
  c.steerVis=lerp(c.steerVis,steer*0.42,Math.min(1,10*dt));
  const spinRate=fwd*dt/7.4;
  for(const w of c.wheels){ w.spin(spinRate); if(w.front)w.steer(c.steerVis); }
  // the body rolls on its springs in a bend and squats under power; the player rides it out
  c.bodyG.rotation.x=lerp(c.bodyG.rotation.x,c.steerVis*clamp(fwd/maxSpd,0,1)*(drift?0.2:0.11),Math.min(1,8*dt));
  c.bodyG.rotation.z=lerp(c.bodyG.rotation.z,-throttle*0.03,Math.min(1,6*dt));
  c.mesh.visible=!(c.invuln>0&&c.fx.star<=0&&Math.floor(game.t*11)%2===0);
  // take on the light of the room (or the yard) it is in, and sit on a soft contact shadow
  c.lightT-=dt; if(c.lightT<=0){ c.lightT=0.07; c.veh.light(c.x,c.y); }
  const bl=c.veh.blob; bl.visible=c.mesh.visible; bl.position.set(c.x,0.8,c.y); bl.rotation.y=-c.a;
  bl.material.opacity=(0.66-0.3*c.veh.sunU.value)*clamp(1-c.h/60,0,1); bl.scale.set(64+c.h*0.5,1,36+c.h*0.5);
  c.driver.root.visible=!(c.swingT>0);
  animPlayer(c.driver,{dt,steer:c.steerVis/0.42,hasBall:c.ammo>0});
  c.veh.brake(throttle<-0.1&&c.stun<=0&&racing);
  if(Math.abs(fwd)>300&&!air&&(c.onShoulder||Math.abs(fwd)>470)&&!roomAt(c.x,c.y)&&Math.random()<dt*(c.onShoulder?22:8))
    FX.dust(c.x-hx*24,c.y-hy*24,1,0xb7ab93);
  c.speed01=Math.abs(fwd)/maxSpd;
}

/* ---------------- AI ---------------- */
function aiDrive(c,dt){
  const ai=c.ai; ai.thinkT-=dt;
  const S=effStats(c);
  if(ai.thinkT<=0){ ai.thinkT=rnd(0.4,0.9); ai.lane=clamp(ai.lane+rnd(-45,45),-70,70); }
  const spd=Math.hypot(c.vx,c.vy);
  if(c.item&&!c.auto){
    c.itemUseT-=dt;
    if(c.itemUseT<=0){
      if(c.item==="swing"){ if(game.cars.some(o=>o!==c&&dist(c.x,c.y,o.x,o.y)<140))useItem(c); else if(c.itemUseT<-12)useItem(c); }
      else useItem(c);
    }
  }
  if(ai.rev>0){ ai.rev-=dt; return {throttle:-0.8,steer:ai.turn}; }
  if(spd<25&&c.swingT<=0){ ai.unstick+=dt; ai.stuck+=dt; if(ai.unstick>1.2){ai.unstick=0;ai.rev=0.6;ai.turn=Math.random()<0.5?-1:1;} if(ai.stuck>4){ai.stuck=0;rescue(c);} }
  else { ai.unstick=0; if(spd>120)ai.stuck=0; }
  // racing line: aim at a point further along the centreline (further when faster), in this car's lane
  const look=0.012+spd/700*0.03;
  let tgt=trackAt(c.s+look,ai.lane);
  if(c.ammo===0&&!c.auto){   // empty pocket: detour for a loose ball that's roughly ahead
    for(const g of game.groundBalls){
      const d=dist(c.x,c.y,g.x,g.y);
      if(d<260&&Math.abs(angDiff(c.a,Math.atan2(g.y-c.y,g.x-c.x)))<0.7){tgt={x:g.x,y:g.y};break;}
    }
  }
  const want=Math.atan2(tgt.y-c.y,tgt.x-c.x), da=angDiff(c.a,want);
  let steer=clamp(da*2.6,-1,1), throttle=1;
  if(ai.thinkT>0.35&&ai.shotT===undefined)ai.shotT=0;
  ai.shotT=(ai.shotT||0)-dt;
  if(ai.shotT<=0&&c.ammo>0&&c.cool<=0&&!c.auto&&!c.finished&&c.stun<=0&&game.phase!=="countdown"){      // a look at the net, now and then
    ai.shotT=0.5;
    const gl=findGoal(c,S,c.a);
    if(gl&&gl.d<gl.maxD*0.85&&gl.q>0.35&&Math.random()<(game.demo?0.5:0.22))tryThrow(c);
  }
  const p1=trackPt(c.s+0.02), p2=trackPt(c.s+0.07);
  const bend=Math.abs(angDiff(Math.atan2(p1.dy,p1.dx),Math.atan2(p2.dy,p2.dx)));
  if(bend>0.55&&spd>380)throttle=0.45;      // lift for the corner ahead
  if(Math.abs(da)>1.2)throttle=0.3;
  if(c.ammo>0&&c.cool<=0&&!c.auto&&!c.finished&&game.phase!=="countdown"){                   // plunk whoever is ahead and in range
    const me=ME();
    for(const o of game.cars){
      if(o===c||o.invuln>0)continue;
      const d=dist(c.x,c.y,o.x,o.y);
      if(d<S.range*0.9&&Math.abs(angDiff(c.a,Math.atan2(o.y-c.y,o.x-c.x)))<0.3){
        // go easy on the human: never right after a hit, and in kid mode only now and then
        if(o===me&&(o.grace>0||(game.easy&&Math.random()>0.3))){ c.cool=0.8; break; }
        if(game.demo&&Math.random()>0.2){ c.cool=1.6; break; }     // the title-screen race stays calm
        tryThrow(c); break;
      }
    }
  }
  return {throttle,steer};
}

/* ---------------- BALLS ---------------- */
function updateBall(b,i,dt){
  if(b.state==="shot"||b.state==="reb"){                 // on its way to a net, or kicking back out off the pipe
    b.t+=dt; const u=clamp(b.t/b.T,0,1), reb=b.state==="reb";
    b.x=lerp(b.x0,b.tx,u); b.y=lerp(b.y0,b.ty,u);
    const z=reb?lerp(b.z0,7,u*u)+60*Math.sin(Math.PI*u)*(1-u):lerp(b.z0,b.tz,u)+Math.min(46,b.T*40)*Math.sin(Math.PI*u);
    b.mesh.position.set(b.x,z,b.y);
    if(!reb){ b.trail+=dt; if(b.trail>0.025){ b.trail=0; FX.puff(b.x,z,b.y,{n:1,color:0xffffff,size:1.5,life:0.16,grav:0,floor:false}); } }
    if(u>=1){
      game.balls.splice(i,1);
      if(reb){ removeMesh(b); dropGroundBall(b.tx,b.ty,rnd(-30,30),rnd(-30,30)); }
      else if(b.score){ removeMesh(b); goalScored(b.owner,b.goal); }
      else goalMissed(b.owner,b.goal,b);
    }
    return;
  }
  if(b.state==="out"){
    b.travel+=Math.hypot(b.vx,b.vy)*dt;
    if(b.homing&&b.target&&b.target.invuln<=0){        // a gentle curve toward the racer it was thrown at
      const want=Math.atan2(b.target.y-b.y,b.target.x-b.x), cur=Math.atan2(b.vy,b.vx), sp=Math.hypot(b.vx,b.vy);
      const a=cur+clamp(angDiff(cur,want),-b.homing*dt,b.homing*dt); b.vx=Math.cos(a)*sp; b.vy=Math.sin(a)*sp;
    }
    if(b.travel>b.range){
      if(b.storm){ dropGroundBall(b.x,b.y,b.vx*0.05,b.vy*0.05); removeMesh(b); game.balls.splice(i,1); return; }
      b.state="ret";
    }
  } else {
    b.retT+=dt;
    const o=b.owner, d=dist(b.x,b.y,o.x,o.y)||1;
    const sp=Math.max(430,Math.hypot(b.vx,b.vy));
    const k=Math.min(1,(2.5+b.retT*4)*dt);
    b.vx=lerp(b.vx,(o.x-b.x)/d*sp,k); b.vy=lerp(b.vy,(o.y-b.y)/d*sp,k);
    if(b.retT>4){ dropGroundBall(b.x,b.y,b.vx*0.05,b.vy*0.05); removeMesh(b); game.balls.splice(i,1); return; }
    if(d<o.r+14&&o.stun<=0){
      if(o.ammo<effStats(o).carry)o.ammo++; else dropGroundBall(b.x,b.y);
      if(o===ME())sfx("catch");
      removeMesh(b); game.balls.splice(i,1); return;
    }
  }
  b.x+=b.vx*dt; b.y+=b.vy*dt;
  if(trackContain(b,b.r,2.0)&&b.state==="out")b.travel+=b.range*0.34;
  const arc=(b.state==="out"?10*Math.sin(Math.PI*clamp(b.travel/b.range,0,1)):2*Math.sin(b.retT*9))+18*Math.max(0,1-b.travel/150);
  b.mesh.position.set(b.x,16+arc,b.y);
  b.trail+=dt; if(b.trail>0.03){ b.trail=0; FX.puff(b.x,16+arc,b.y,{n:1,color:0xffffff,size:1.5,life:0.16,grav:0,floor:false}); }
  for(const o of game.cars){
    if(o===b.owner||o.invuln>0)continue;
    if(dist(b.x,b.y,o.x,o.y)<o.r+b.r+(b.owner===ME()&&game.easy?6:0)){ landHit(b,o); removeMesh(b); game.balls.splice(i,1); return; }
  }
}
function updateGroundBalls(dt){
  for(const g of game.groundBalls){
    g.x+=g.vx*dt; g.y+=g.vy*dt; g.vx*=Math.pow(0.05,dt); g.vy*=Math.pow(0.05,dt);
    trackContain(g,g.r,1.5);
    const sp=Math.hypot(g.vx,g.vy);
    g.mesh.position.set(g.x,4.5+(sp>30?Math.abs(Math.sin(game.t*9+g.ph))*Math.min(7,sp*0.03):0),g.y);
    g.ring.position.set(g.x,1.3,g.y); g.ring.scale.setScalar(1+0.12*Math.sin(game.t*5+g.ph));
  }
  game.gbTimer+=dt;
  if(game.gbTimer>2.4){
    game.gbTimer=0;
    if(game.groundBalls.length<11){
      const s=pick(GB_SPOTS);
      if(!game.groundBalls.some(g=>dist(g.x,g.y,s[0],s[1])<60))game.groundBalls.push(makeGroundBall(s[0],s[1],0,0));
    }
  }
  for(const b of ITEM_SPOTS){ if(b.t>0){ b.t-=dt; if(b.t<=0){ b.mesh.visible=true; FX.ring(b.x,b.y,0xdff3ff,50,0.3,2); } } }
}

/* ---------------- FINISH ---------------- */
function playerFinished(c){
  game.phase="finish"; game.finishT=3.8; c.auto=true; c.item=null; c.roll=0; coachS.cur=null; $("coach").classList.remove("on");
  bannerOff(); banner(c.place===1?"YOU WIN!":"FINISH!","hold");
  sfx(c.place===1?"win":"finish"); setMusic("results");
  const p=TRACK.pts[0];
  if(c.driver)c.driver.cheerT=1;
  for(let k=-1;k<=1;k++)FX.confetti(p.x+p.nx*k*120,150,p.y+p.ny*k*120,FAST?16:60,150);
  FX.confetti(c.x,60,c.y,FAST?12:50,110);
  $("reticle").classList.remove("on"); $("speedfx").classList.remove("on");
  AUDIO.engine(0,false);
}
function showResults(){
  if(game.phase==="over")return;
  game.phase="over";
  const order=raceOrder(), me=game.cars[0], pos=order.indexOf(me)+1, stars=pos===1?3:(pos<=3?2:1);
  bannerOff();
  stats.races++; store.set("races",stats.races);
  const news=[];
  if(pos===1){ stats.wins++; store.set("wins",stats.wins); }
  if(me.goals){ stats.goals+=me.goals; store.set("goals",stats.goals); }
  if(me.finished&&(!stats.best||me.finishT<stats.best)){ if(stats.best)news.push("NEW BEST RACE!"); stats.best=me.finishT; store.set("best",me.finishT.toFixed(2)); }
  if(me.bestLap&&(!stats.bestLap||me.bestLap<stats.bestLap)){ if(stats.bestLap)news.push("NEW BEST LAP!"); stats.bestLap=me.bestLap; store.set("bestLap",me.bestLap.toFixed(2)); }
  game.result={pos,stars};
  $("overTitle").textContent=pos===1?"YOU WIN!":`${ORD[pos]} PLACE!`;
  $("overStars").innerHTML=[0,1,2].map(i=>`<span class="${i<stars?"on":""}">${icon("star")}</span>`).join("");
  $("overSub").textContent=pos===1?"Champion of the Home Field!":(pos<=3?"On the podium! So close.":"Good race! Try again for the podium.");
  $("overRows").innerHTML=order.map((c,i)=>`
    <div class="row ${c===me?"you":""}"><div class="pl p${i+1}">${i+1}</div>
      <div class="who">${c.player.name}${c===me?" (YOU)":""}<small>${c.car.name}</small></div>
      <div class="t">${fmtT(c.finished?c.finishT:game.raceT+(LAPS-c.dist)*game.raceT/Math.max(1,c.dist))}</div></div>`).join("");
  $("overStats").innerHTML=news.map(n=>`<div class="chip new">${icon("star")}<b>${n}</b></div>`).join("")+
    `<div class="chip">${icon("clock")}Best lap <b>${me.bestLap?fmtT(me.bestLap):"--"}</b></div>
     <div class="chip">${icon("goal")}Goals <b>${me.goals}</b></div>
     <div class="chip">${icon("ball")}Ground balls <b>${me.gbs}</b></div>
     <div class="chip">${icon("bolt")}Hits <b>${me.hits}</b></div>
     <div class="chip">${icon("stick")}Top stick <b>${me.topStick}</b></div>`;
  showScreen("over");
  if(pos<=3)for(let k=0;k<3;k++)setTimeout(()=>{ if(game.phase==="over")FX.confetti(me.x+rnd(-80,80),120,me.y+rnd(-80,80),FAST?10:40,140); },k*500);
}

/* ================================================================
   CAMERA
   ================================================================ */
const camS={fov:58};
// the house has real walls now: keep the camera inside the corridor the track runs down
function camInside(x,z,hint,margin){
  const i=trackNearest(x,z,hint), p=TRACK.pts[i], lat=trackLat(x,z,i), lim=WALL_OFF-margin;
  if(Math.abs(lat)<=lim)return null;
  const k=(Math.abs(lat)-lim)*Math.sign(lat); return [x-p.nx*k,z-p.ny*k];
}
function updateCamera(dt){
  const p=game.demo?game.cars[2]:game.cars[0]; if(!p)return;
  const hx=Math.cos(p.a),hy=Math.sin(p.a);
  let dx,dy,dz,lx,ly,lz,k=4.5,fov=58;
  if(game.demo){
    // attract mode: a slow swinging chase of the pack
    const th=p.a+Math.PI+0.6*Math.sin(game.t*0.17);
    dx=p.x+Math.cos(th)*150; dz=p.y+Math.sin(th)*150; dy=62+12*Math.sin(game.t*0.11);
    lx=p.x+hx*50; ly=22; lz=p.y+hy*50; k=2.2; fov=48;
  } else if(game.phase==="countdown"){
    // sweep from beside the grid round to the driver's seat
    const u=clamp(1-game.countT/(game.countT0||3.9),0,1), e=u*u*(3-2*u), th=p.a+Math.PI+(1-e)*1.5;
    dx=p.x+Math.cos(th)*lerp(160,100,e); dz=p.y+Math.sin(th)*lerp(160,100,e); dy=lerp(44,54,e);
    lx=p.x+hx*40*e; ly=18; lz=p.y+hy*40*e; k=6;
  } else if(game.phase==="finish"||game.phase==="over"){
    game.orbit+=dt*(game.phase==="over"?0.25:0.8);
    const th=p.a+Math.PI*0.2+game.orbit;
    dx=p.x+Math.cos(th)*120; dz=p.y+Math.sin(th)*120; dy=46; lx=p.x; ly=24; lz=p.y; k=3; fov=46;
  } else {
    const boost=p.boostGlow>0.1||p.fx.rocket>0, back=(game.easy?90:82)+(boost?10:0), up=(game.easy?47:41)+p.h*0.5;
    // the camera eases after the rig, so at speed it trails by v/k; give most of that back or the rig shrinks into the distance
    dx=p.x-hx*back+p.vx/k*0.8; dz=p.y-hy*back+p.vy/k*0.8; dy=up;
    lx=p.x+hx*64; ly=23+p.h*0.6; lz=p.y+hy*64;
    fov=58+(boost?9:0)+clamp(p.speed01||0,0,1)*4;
  }
  const q=camInside(dx,dz,p.ti,26); if(q){ dx=q[0]; dz=q[1]; }
  const kk=Math.min(1,k*dt), kl=Math.min(1,(k+1.5)*dt);
  camera.position.x=lerp(camera.position.x,dx,kk); camera.position.y=lerp(camera.position.y,dy,kk); camera.position.z=lerp(camera.position.z,dz,kk);
  const q2=camInside(camera.position.x,camera.position.z,p.ti,18); if(q2){ camera.position.x=q2[0]; camera.position.z=q2[1]; }
  camLook.x=lerp(camLook.x,lx,kl); camLook.y=lerp(camLook.y,ly,kl); camLook.z=lerp(camLook.z,lz,kl);
  camS.fov=lerp(camS.fov,fov,Math.min(1,3.5*dt));
  if(Math.abs(camera.fov-camS.fov)>0.05){ camera.fov=camS.fov; camera.updateProjectionMatrix(); }
  camera.lookAt(camLook);
  if(game.shake>0){
    camera.position.x+=rnd(-game.shake,game.shake)*0.5; camera.position.y+=rnd(-game.shake,game.shake)*0.35; camera.position.z+=rnd(-game.shake,game.shake)*0.5;
  }
  placeSun(Math.round(camLook.x/16)*16,Math.round(camLook.z/16)*16);
  // the "camera" meters the light where the rig is and just ahead of it, so it opens up indoors and stops down in the yard
  let sum=0,n=0;
  for(const [f,sd,w] of [[0,0,1.4],[110,0,1],[220,0,0.7],[40,70,0.6],[40,-70,0.6],[-80,0,0.5]]){
    const x=p.x+hx*f-hy*sd, z=p.y+hy*f+hx*sd;
    sum+=Math.log(Math.max(0.03,probeLight(x,z)+probeSun(x,z)*1.45))*w; n+=w;
  }
  EXPO.target=clamp(EXPO.yard*Math.pow(1.7/Math.exp(sum/n),0.62),EXPO.yard*0.9,EXPO.room);
}

/* ================================================================
   HUD
   ================================================================ */
let hudCache={};
const tagEls=[], _placed=[];
function buildTags(){
  const host=$("tags"); host.innerHTML=""; tagEls.length=0;
  for(const c of game.cars){
    if(c===ME())continue;
    const d=document.createElement("div"); d.className="tagN";
    d.innerHTML=`<i style="background:${c.player.color}">1</i><span>${firstName(c)}</span>`;
    host.appendChild(d); tagEls.push({c,el:d,num:d.firstChild,shown:false,rank:0});
  }
}
const _v=new THREE.Vector3();
function project(x,y,z){ _v.set(x,y,z).project(camera); return _v.z<1&&_v.z>-1?{x:(_v.x*0.5+0.5)*innerWidth,y:(-_v.y*0.5+0.5)*innerHeight}:null; }
function banner(text,cls=""){
  const b=$("banner"); if(b.dataset.t===text&&b.classList.contains("on"))return;
  b.dataset.t=text; b.textContent=text; b.className="ol "+cls; void b.offsetWidth; b.classList.add("on");
}
function bannerOff(){ const b=$("banner"); b.className="ol"; b.dataset.t=""; }
const bannerIs=t=>$("banner").dataset.t===t&&$("banner").classList.contains("on");
$("banner").addEventListener("animationend",e=>{ const b=$("banner"); if(!b.classList.contains("hold"))bannerOff(); });
function flash(color){ const f=$("flash"); f.style.setProperty("--fc",color); f.classList.remove("on"); void f.offsetWidth; f.classList.add("on"); }
function addMsg(text,color){
  if(game.demo)return;
  const d=document.createElement("div"); d.className="msg"; d.textContent=text; d.style.setProperty("--mc",color||"#ffd23f");
  $("msgs").appendChild(d);
  while($("msgs").children.length>3)$("msgs").firstChild.remove();
  setTimeout(()=>d.remove(),2700);
}
/* coaching bubbles: each tip shows once a race, and only the first few races */
const COACH={
  steer:()=>{ const pad=game.touchScheme==="dpad";
    if(game.easy)return game.touch?(pad?"Hold the arrows to steer. Your rig drives itself!":"Slide the joystick to steer. Your rig drives itself!"):"Steer with the left and right arrow keys. Your rig drives itself!";
    return game.touch?(pad?"Hold GAS to go and the arrows to steer.":"Push the joystick up to go. Slide it to steer."):"Up arrow is gas. Left and right arrows steer."; },
  throw:()=>game.touch?"Tap THROW to hit the racer ahead!":"Press SPACE to hit the racer ahead!",
  item:()=>game.touch?"Tap your power-up to use it!":"Press E to use your power-up!",
  goal:()=>game.touch?"Tap THROW to shoot at the net!":"Press SPACE to shoot at the net!",
  empty:()=>"Out of balls! Drive over the yellow ground balls.",
};
const coachS={cur:null,until:0,seen:{}};
function coachReset(){ coachS.cur=null; coachS.seen={}; $("coach").classList.remove("on"); }
function coach(id){
  if(game.demo||game.phase!=="race"||coachS.cur||coachS.seen[id])return;
  const n=+store.get("tip."+id,0)||0; if(n>=3){ coachS.seen[id]=true; return; }
  store.set("tip."+id,n+1); coachS.seen[id]=true; coachS.cur=id; coachS.until=game.t+5;
  $("coachTxt").textContent=COACH[id](); $("coach").classList.add("on");
}
function coachDone(id){ coachS.seen[id]=true; if(coachS.cur===id){ coachS.cur=null; $("coach").classList.remove("on"); } }

/* minimap: the circuit is drawn once, racers every frame */
const mmC=$("minimap"), mm=mmC.getContext("2d"), MM={};
(function prepMinimap(){
  let x0=1e9,x1=-1e9,y0=1e9,y1=-1e9;
  for(const p of TRACK.pts){ x0=Math.min(x0,p.x);x1=Math.max(x1,p.x);y0=Math.min(y0,p.y);y1=Math.max(y1,p.y); }
  const pad=20, s=Math.min((mmC.width-pad*2)/(x1-x0),(mmC.height-pad*2)/(y1-y0));
  MM.s=s; MM.ox=(mmC.width-(x1-x0)*s)/2-x0*s; MM.oy=(mmC.height-(y1-y0)*s)/2-y0*s;
  const bg=document.createElement("canvas"); bg.width=mmC.width; bg.height=mmC.height; const c=bg.getContext("2d");
  c.lineJoin="round"; c.lineCap="round";
  c.beginPath(); TRACK.pts.forEach((q,i)=>{ if(i%3)return; const X=q.x*s+MM.ox,Y=q.y*s+MM.oy; if(i===0)c.moveTo(X,Y); else c.lineTo(X,Y); }); c.closePath();
  c.strokeStyle="rgba(8,12,20,.9)"; c.lineWidth=17; c.stroke(); c.strokeStyle="#3f8f52"; c.lineWidth=11; c.stroke(); c.strokeStyle="rgba(255,255,255,.85)"; c.lineWidth=1.5; c.stroke();
  const sp=TRACK.pts[0]; c.strokeStyle="#ffffff"; c.lineWidth=4;
  c.beginPath(); c.moveTo((sp.x-sp.nx*150)*s+MM.ox,(sp.y-sp.ny*150)*s+MM.oy); c.lineTo((sp.x+sp.nx*150)*s+MM.ox,(sp.y+sp.ny*150)*s+MM.oy); c.stroke();
  MM.bg=bg;
})();
function drawMinimap(order){
  mm.clearRect(0,0,mmC.width,mmC.height); mm.drawImage(MM.bg,0,0);
  const me0=ME();
  for(let i=0;i<GOALS.length;i++){ const g=GOALS[i], X=g.x*MM.s+MM.ox, Y=g.y*MM.s+MM.oy, open=!me0||me0.shotAt[i]===undefined||me0.dist-me0.shotAt[i]>=0.5;
    mm.fillStyle=open?"#ff7a1a":"rgba(255,255,255,.35)"; mm.fillRect(X-6,Y-6,12,12); mm.strokeStyle="#0a0e16"; mm.lineWidth=2; mm.strokeRect(X-6,Y-6,12,12); }
  for(let i=order.length-1;i>=0;i--){
    const c=order[i], me=c===ME(), X=c.x*MM.s+MM.ox, Y=c.y*MM.s+MM.oy;
    mm.beginPath(); mm.arc(X,Y,me?9:6,0,TAU); mm.fillStyle=c.player.color; mm.fill();
    mm.lineWidth=me?3.5:2; mm.strokeStyle=me?"#ffffff":"#0a0e16"; mm.stroke();
  }
}
function setItemIcon(id){ const h=id?icon(PU_ICON[id]):icon("bottle"); $("itemIco").innerHTML=h; $("tItemIco").innerHTML=h; }
function updateHUD(dt){
  const p=ME(); if(!p)return;
  const S=effStats(p), order=raceOrder(), pos=order.indexOf(p)+1;
  order.forEach((c,i)=>c.rank=i+1);
  if(hudCache.pos!==pos){
    if(hudCache.pos){ const e=$("pos"); e.classList.remove("bump"); void e.offsetWidth; e.classList.add("bump"); }
    hudCache.pos=pos; $("posNum").textContent=pos; $("posOrd").textContent=ORD[pos].slice(-2);
    $("pos").style.color=pos===1?"#ffd23f":(pos<=3?"#ffffff":"#b9d6ff");
  }
  const lap=p.finished?LAPS:clamp(Math.floor(p.dist)+1,1,LAPS);
  if(hudCache.lap!==lap){ hudCache.lap=lap; $("lapNum").textContent=lap; }
  const tt=fmtT(p.finished?p.finishT:game.raceT); if(hudCache.tt!==tt){ hudCache.tt=tt; $("timeTxt").textContent=tt; }
  if(hudCache.stick!==p.stick){
    hudCache.stick=p.stick; $("stickBadge").textContent=p.stick; $("stickName").textContent=STICKS[p.stick-1]; $("stickBar").style.width=(p.stick/MAX_STICK*100)+"%";
  }
  if(hudCache.goals!==p.goals){ hudCache.goals=p.goals; $("goalNum").textContent=p.goals; if(p.goals){ const e=$("goalPill"); e.classList.remove("bump"); void e.offsetWidth; e.classList.add("bump"); } }
  const ak=p.ammo+"/"+S.carry;
  if(hudCache.ammo!==ak){ hudCache.ammo=ak; $("ammoRow").innerHTML=Array.from({length:S.carry},(_,i)=>`<div class="pip ${i<p.ammo?"full":""}"></div>`).join(""); }
  // item slot: empty, spinning, or holding
  const slot=$("itemSlot"), tI=$("tItem");
  if(p.roll>0){
    const f=Math.floor(game.t*13)%POWERUP_IDS.length;
    if(hudCache.item!=="roll"+f){ hudCache.item="roll"+f; slot.className="roll"; tI.classList.remove("has"); setItemIcon(POWERUP_IDS[f]); $("itemNm").textContent=$("tItemNm").textContent=""; sfx("tick"); }
  } else {
    const ik=p.item||"";
    if(hudCache.item!==ik){
      hudCache.item=ik; slot.className=p.item?"has":""; tI.classList.toggle("has",!!p.item); setItemIcon(p.item);
      const col=p.item?POWERUPS[p.item].color:""; slot.style.setProperty("--ic",col); tI.style.setProperty("--ic",col);
      $("itemNm").textContent=$("tItemNm").textContent=p.item?POWERUPS[p.item].name:"";
    }
  }
  const rk=order.map(c=>c.player.name+(c.finished?"F":"")).join("|");
  if(hudCache.rk!==rk){
    hudCache.rk=rk;
    $("rankList").innerHTML=order.map((c,i)=>`<div class="rk ${c===p?"you":""}"><i style="background:${c.player.color}">${i+1}</i>${firstName(c)}${c.finished?" "+icon("flag"):""}</div>`).join("");
  }
  drawMinimap(order);
  // name tags over the rivals
  // nearest first, and a tag gives way when it would sit on top of a nearer one
  for(const t of tagEls)t.d=dist(t.c.x,t.c.y,p.x,p.y);
  tagEls.sort((a,b)=>a.d-b.d); _placed.length=0;
  for(const t of tagEls){
    const c=t.c, d=t.d; let q=d<1000?project(c.x,c.h+54,c.y):null;
    if(q&&_placed.some(o=>Math.abs(o.x-q.x)<innerWidth*0.085&&Math.abs(o.y-q.y)<innerHeight*0.05))q=null;
    if(q&&q.y>20&&q.x>-60&&q.x<innerWidth+60){
      _placed.push(q);
      const sc=clamp(1.25-d/900,0.62,1.15);
      t.el.style.transform=`translate(${q.x.toFixed(1)}px,${q.y.toFixed(1)}px) translate(-50%,-100%) scale(${sc.toFixed(2)})`; t.el.style.opacity=d>820?(1000-d)/180:1; t.shown=true;
      if(t.rank!==c.rank){ t.rank=c.rank; t.num.textContent=c.rank; }
    } else if(t.shown){ t.el.style.transform="translate(-999px,-999px)"; t.shown=false; }
  }
  // lock-on ring: shows what a throw right now would fly at, a net or a rival
  const ret=$("reticle"); let locked=null, net=null;
  if(game.phase==="race"&&p.ammo>0&&p.cool<=0.12&&p.stun<=0&&p.swingT<=0){
    net=findGoal(p,S,p.a);
    if(!net){ const t=findTarget(p,S,p.a,aimCone(p)); if(t)locked=t.o; }
  }
  const q=net?project(net.g.x,net.g.h*0.5,net.g.y):(locked&&project(locked.x,locked.h+24,locked.y));
  if(q){
    ret.classList.add("on"); ret.classList.toggle("net",!!net); ret.style.transform=`translate(${q.x.toFixed(1)}px,${q.y.toFixed(1)}px)`;
    const lab=net?"SHOOT!":"THROW!"; if(hudCache.ret!==lab){ hudCache.ret=lab; $("retTxt").textContent=lab; }
    coach(net?"goal":"throw");
  } else ret.classList.remove("on");
  $("speedfx").classList.toggle("on",game.phase==="race"&&(p.boostGlow>0.15||p.fx.rocket>0));
  if(coachS.cur&&game.t>coachS.until){ coachS.cur=null; $("coach").classList.remove("on"); }
}

/* ================================================================
   MAIN LOOP
   ================================================================ */
let last=performance.now();
var cdShown="";
// the start is a face-off: "Down", "Set", then the whistle (it never comes at quite the same moment twice)
function stepCountdown(dt){
  game.countT-=dt;
  const t=game.countT, T0=game.countT0||3.9, txt=t>T0-1.2?"":(t>T0-2.3?"DOWN":(t>0?"SET":"GO!"));
  if(txt!==cdShown){
    cdShown=txt; const e=$("cdNum"); e.textContent=txt; e.className=""; void e.offsetWidth; e.className=txt==="GO!"?"go":"word";
    if(txt==="GO!"){ sfx("whistle"); setStartLights(4); } else if(txt){ sfx("count"); setStartLights(txt==="DOWN"?1:3); }
  }
  if(game.countT<=0&&game.phase==="countdown"){
    game.phase="race"; setMusic("race"); coach("steer");
    setTimeout(()=>{ $("countdown").classList.remove("active"); cdShown=""; },900);
    setTimeout(()=>setStartLights(0),2200);
  }
}
function simStep(dt){
  let sdt=dt; if(game.hitStop>0){ game.hitStop-=dt; sdt=dt*0.12; }
  game.t+=sdt;
  if(game.phase==="countdown")stepCountdown(dt);
  if(game.phase==="race"){ game.raceT+=sdt; if(game.raceT>480)showResults(); }
  else if(game.phase==="finish")game.raceT+=sdt;          // the clock keeps running for racers still out there
  for(const c of game.cars)updateCar(c,sdt);
  for(let i=game.balls.length-1;i>=0;i--)updateBall(game.balls[i],i,sdt);
  updateGroundBalls(sdt);
  if(game.phase==="finish"){ game.finishT-=dt; if(game.finishT<=0)showResults(); }
  for(const f of ANIM)f(game.t,sdt);
  FX.update(sdt);
  game.shake=Math.max(0,game.shake-dt*30);
}
function tick(now){
  requestAnimationFrame(tick);
  const real=now-last, dt=Math.min(0.033,Math.max(0.001,real/1000)); last=now;
  pollGamepad(dt);
  const ph=game.phase;
  if(ph==="load")return;
  if(ph==="players"||ph==="cars"){
    const pv=ph==="players"?pPrev:cPrev;
    if(pv){
      pv.t=(pv.t||0)+dt;
      // players turn a little to show off the kit; rigs do a slow full turntable
      pv.holder.rotation.y=ph==="players"?-Math.PI/4+Math.sin(pv.t*0.7)*0.7:-0.35+pv.t*0.5;
      if(pv.anim)pv.anim(dt);
      pv.r.render(pv.s,pv.cam);
    }
    return;
  }
  if(!game.paused){
    simStep(dt);
    updateCamera(dt);
    const p=ME();
    if(p)AUDIO.engine(p.speed01||0,(game.phase==="race"||game.phase==="countdown")&&!p.finished);
    if(p&&(game.phase==="race"||game.phase==="countdown"||game.phase==="finish")){ updateHUD(dt); if(!game.touch)litArrows(); }
  }
  if(ph==="race"&&!game.paused)tuneRes(real);
  renderFrame();
}

/* ================================================================
   TOUCH + POINTER CONTROLS
   ================================================================ */
const _ray=new THREE.Raycaster(), _ground=new THREE.Plane(new THREE.Vector3(0,1,0),0), _hit=new THREE.Vector3();
// tap (or click) the road to throw that way
function aimThrowAt(cx,cy){
  const p=ME(); if(!p||game.phase!=="race"||game.paused)return;
  _ray.setFromCamera({x:cx/innerWidth*2-1,y:-(cy/innerHeight)*2+1},camera);
  if(_ray.ray.intersectPlane(_ground,_hit))tryThrow(p,Math.atan2(_hit.z-p.y,_hit.x-p.x)); else tryThrow(p);
}
canvas.addEventListener("pointerdown",e=>{ if(e.pointerType==="mouse"&&!curScreen)aimThrowAt(e.clientX,e.clientY); });
const useMyItem=e=>{ if(e){e.preventDefault();e.stopPropagation();} const p=ME(); if(p&&!game.paused)useItem(p); };
$("itemSlot").addEventListener("pointerdown",useMyItem);
// arrow keys drawn on screen for desktop: they light up with the real keys, and a mouse can hold them down too
document.querySelectorAll("#arrowPad [data-arrow]").forEach(el=>{
  const k=el.dataset.arrow, up=()=>{ if(el._held){ el._held=false; keys[k]=false; } };
  el.addEventListener("pointerdown",e=>{ if(e.pointerType==="touch")return; e.preventDefault(); e.stopPropagation(); el._held=true; keys[k]=true; try{el.setPointerCapture(e.pointerId);}catch(_){} });
  el.addEventListener("pointerup",up); el.addEventListener("pointercancel",up); el.addEventListener("lostpointercapture",up);
});
const ARROW_EL=[["arrowup","w"],["arrowdown","s"],["arrowleft","a"],["arrowright","d"]].map(k=>[document.querySelector(`#arrowPad [data-arrow=${k[0]}]`),...k]);
function litArrows(){ for(const [el,k,alt] of ARROW_EL){ const on=!!(keys[k]||keys[alt]); if(el._on!==on){ el._on=on; el.classList.toggle("on",on); } } }

(function setupTouchUI(){
  const bind=(el,down,up)=>{
    const active=new Set();
    const on=e=>{ e.preventDefault(); active.add(e.pointerId); el.classList.add("on"); down(e); try{el.setPointerCapture(e.pointerId);}catch(_){} };
    const off=e=>{ active.delete(e.pointerId); if(active.size===0){ el.classList.remove("on"); up(e); } };
    el.addEventListener("pointerdown",on); el.addEventListener("pointerup",off); el.addEventListener("pointercancel",off);
    el.addEventListener("lostpointercapture",off); el.addEventListener("contextmenu",e=>e.preventDefault());
  };
  document.querySelectorAll("#touchUI .tbtn[data-key]").forEach(el=>{ const k=el.dataset.key; bind(el,()=>{keys[k]=true;},()=>{keys[k]=false;}); });
  bind($("tThrow"),()=>{ const p=ME(); if(p&&game.phase==="race"&&!game.paused)tryThrow(p); },()=>{});
  bind($("tItem"),()=>useMyItem(),()=>{});

  /* THE JOYSTICK. It rests in the bottom left corner, always on show. Put a thumb down anywhere on the left half and it
     jumps there. Left and right steer, the further the sharper; up is gas; pulled back it brakes, then reverses. If the
     thumb slides past the rim the whole stick follows, so steering back the other way answers straight away. */
  const zone=$("joyZone"), base=$("joyBase"), knob=$("joyKnob");
  let jid=null, ox=0, oy=0, R=58;
  const place=()=>{ const z=zone.getBoundingClientRect(); base.style.left=(ox-z.left)+"px"; base.style.top=(oy-z.top)+"px"; };
  const read=(cx,cy)=>{
    let dx=cx-ox, dy=cy-oy, d=Math.hypot(dx,dy);
    if(d>R*1.12){ const k=(d-R*1.12)/d; ox+=dx*k; oy+=dy*k; place(); dx=cx-ox; dy=cy-oy; d=Math.hypot(dx,dy); }
    if(d>R){ dx*=R/d; dy*=R/d; }
    knob.style.transform=`translate(${dx.toFixed(1)}px,${dy.toFixed(1)}px)`;
    const nx=dx/R, ny=dy/R, ax=Math.abs(nx);
    input.steer=ax<0.08?0:Math.sign(nx)*Math.min(1,Math.pow((ax-0.08)/0.84,1.3));             // gentle near the middle, full lock at the rim
    const back=ny>0.5&&ny>ax*1.1;                                                               // a hard turn must never count as braking
    input.throttle=back?-0.6*Math.min(1,(ny-0.35)/0.5):(Math.hypot(nx,ny)>0.15?clamp(0.75-ny*0.4,0.6,1):null);
    base.classList.toggle("back",back); base.classList.toggle("l",nx<-0.3); base.classList.toggle("r",nx>0.3); base.classList.toggle("u",ny<-0.3);
  };
  zone.addEventListener("pointerdown",e=>{
    if(jid!==null)return; e.preventDefault();
    jid=e.pointerId; ox=e.clientX; oy=e.clientY; R=Math.max(40,base.offsetWidth*0.36);
    base.classList.add("on"); place(); input.joyActive=true; read(ox,oy);
    try{zone.setPointerCapture(e.pointerId);}catch(_){}
  });
  zone.addEventListener("pointermove",e=>{ if(e.pointerId===jid)read(e.clientX,e.clientY); });
  const joyEnd=e=>{
    if(e.pointerId!==jid)return; jid=null;
    base.className=""; base.style.left=base.style.top=""; knob.style.transform="";              // back to its resting corner
    input.joyActive=false; input.steer=0; input.throttle=null;
  };
  zone.addEventListener("pointerup",joyEnd); zone.addEventListener("pointercancel",joyEnd); zone.addEventListener("lostpointercapture",joyEnd);

  // tap the road to throw that way. With the button layout, dragging sideways on the road also steers.
  const dz=$("dragZone"); let did=null,dsx=0,dsy=0,dragging=false;
  dz.addEventListener("pointerdown",e=>{ if(did!==null||e.pointerType==="mouse")return; e.preventDefault(); did=e.pointerId; dsx=e.clientX; dsy=e.clientY; dragging=false; try{dz.setPointerCapture(e.pointerId);}catch(_){} });
  dz.addEventListener("pointermove",e=>{
    if(e.pointerId!==did)return;
    const dx=e.clientX-dsx;
    if(!dragging&&Math.hypot(dx,e.clientY-dsy)>14)dragging=true;
    if(dragging&&game.touchScheme==="dpad"){ input.dragActive=true; input.dragSteer=clamp(dx/90,-1,1); }
  });
  const dragEnd=e=>{
    if(e.pointerId!==did)return;
    if(!dragging&&e.type==="pointerup")aimThrowAt(e.clientX,e.clientY);
    did=null; dragging=false; input.dragActive=false; input.dragSteer=0;
  };
  dz.addEventListener("pointerup",dragEnd); dz.addEventListener("pointercancel",dragEnd); dz.addEventListener("lostpointercapture",dragEnd);
  // never let the page scroll or zoom under the game
  document.addEventListener("touchmove",e=>{ if(!curScreen||curScreen==="title"||curScreen==="pause")e.preventDefault(); },{passive:false});
  document.addEventListener("gesturestart",e=>e.preventDefault());
  let lastTap=0;
  document.addEventListener("touchend",e=>{ const t=Date.now(); if(t-lastTap<300&&!e.target.closest(".btn,.card"))e.preventDefault(); lastTap=t; },{passive:false});
})();

/* ================================================================
   BOOT
   ================================================================ */
buildMenus(); refreshToggles(); setItemIcon(null);
(function boot(){
  const TIPS=["Scoop the yellow ground balls to load your stick.","Shoot at a net for a GOAL, a better stick and a burst of speed.","Hit a rival with the ball and your stick levels up. There are 50!","Grab a water bottle for a power-up.","Orange arrows on the turf are speed pads.","Stuck? Press R and you pop back on the turf."];
  let tip=0; $("loadTip").textContent=TIPS[0];
  const tipT=setInterval(()=>{ tip=(tip+1)%TIPS.length; $("loadTip").textContent=TIPS[tip]; },2200);
  const barT=setInterval(()=>{ $("loadBar").style.width=(8+92*(ASSETS.total?ASSETS.done/ASSETS.total:1))+"%"; },80);
  const fonts=document.fonts&&document.fonts.ready?Promise.race([document.fonts.ready,new Promise(r=>setTimeout(r,2500))]):Promise.resolve();
  const assets=new Promise(r=>onAssetsReady(r));
  assetsGo();
  Promise.all([fonts,assets]).then(()=>{
    $("loadBar").style.width="100%";
    try{ startDemo(); updateCamera(1); renderer.compile(scene,camera); }catch(e){ console.error(e); }
    setTimeout(()=>{ clearInterval(tipT); clearInterval(barT); gotoTitle(); },FAST?0:350);
  });
  requestAnimationFrame(tick);
})();
window.__lax={game,stats,keys,startMatch,showResults,rescue,useItem,tryThrow,findGoal,effStats,GOALS,EXPO,ME,sim(sec){ for(let i=0,n=Math.round(sec*60);i<n&&!game.paused;i++){ simStep(1/60); updateCamera(1/60); } }};
