// 4D BATTLE — headless capture-the-flag simulation: tanks vs space fire ants on a long 4D field.
// Runs in the browser (window.Battle4D) and in Node (require('./battle-sim.js')) so matches can be bred fast.
//
// Field: x ∈ [-500, 500] (5× the tank arena), z, w ∈ [-100, 100]. Height y is just where a body sits on the ground.
// Ground vectors are [x, z, w]. Tanks' base is at x = -460, the ants' nest at x = +460, both at z = w = 0.
// CROSSROADS (makeMap(seed,{cross:true})): a second arm of the same size crosses the middle along z (x ∈ [-100,100], z ∈ [-500,500]),
//   with its own two ridges, hills and obstacles. Tanks (team 0) sit on the EAST arm (+x), ants (team 1) on the WEST arm, and
//   two human player tanks (teams 2 and 3) start on the NORTH (−z) and SOUTH (+z) arms, hunting each other for points.
// FOUR CORNERS (makeMap(seed,{square:true})): one big square, x and z ∈ [-500,500], with a base in each corner — tanks NE,
//   ants SW (they still play capture the flag across the diagonal), player 1 NW, player 2 SE — and ridges along both axes
//   (open in the middle, passes along each arm) so every corner sits in its own walled quarter.
// Each unit has GENES (0..1) that set its personality; ROLES are starting presets for those genes.
(function(root){
'use strict';
const FIELD={X:500,Z:100,W:100}, BASE_X=460, BASE_R=12, FLAG_R=5, CAPS_TO_WIN=3, TIME_LIMIT=300;
const GENES=['agg','flag','defend','range','dodge','coh','caution','spread'];
const GENE_INFO={
  agg:'how keen it is to attack the nearest enemy', flag:'how keen it is to go for the enemy flag', defend:'how much it stays near its own flag',
  range:'preferred fighting distance (tanks: 0 close … 1 far)', dodge:'how much it jinks sideways — often into W, out of enemy slices',
  coh:'how much it sticks with teammates', caution:'how readily it pulls back when hurt',
  spread:'how far out into Z and W it routes on errands (0 straight down the middle … 1 the outer lanes of the stack)'};
const ROLES={
  tank:{
    sniper:  {agg:.6, flag:.1, defend:.35,range:.95,dodge:.25,coh:.2, caution:.7, spread:0.3, n:2, col:'#ffe14a', name:'SNIPER'},
    flanker: {agg:.85,flag:.3, defend:.1, range:.45,dodge:.95,coh:.15,caution:.3, spread:0.85, n:2, col:'#a8f03c', name:'FLANKER'},
    defender:{agg:.5, flag:0,  defend:1,  range:.6, dodge:.3, coh:.3, caution:.4, spread:.4, n:2, col:'#2fc456', name:'DEFENDER'},
    runner:  {agg:.15,flag:1,  defend:0,  range:.4, dodge:.75,coh:.1, caution:.85, spread:.7, n:2, col:'#e6ff8a', name:'FLAG RUNNER'}},
  ant:{
    swarmer: {agg:1,  flag:.2, defend:.1, range:0,  dodge:.4, coh:.85,caution:0,  spread:.45, n:14,col:'#ff3a1c', name:'SWARMER'},
    raider:  {agg:.3, flag:1,  defend:0,  range:0,  dodge:.85,coh:.3, caution:.2, spread:0.8, n:6, col:'#ff8a1c', name:'RAIDER'},
    guard:   {agg:.6, flag:0,  defend:1,  range:0,  dodge:.3, coh:.5, caution:0,  spread:.45, n:4, col:'#c4122e', name:'NEST GUARD'}}};
const KIND={
  tank:{hp:3, speed:17, turn:1.6, sensor:220, range:130, cool:2, acc:.42, antHit:.3, splash:3.5, flame:28, flameCool:.7, y:2, r:2.6, respawn:6},
  ant: {hp:1, speed:22, turn:5,   sensor:90,  bite:3.6, cool:.75, y:.7, r:1.1, respawn:3}};

function mulberry(a){ return ()=>{ a|=0; a=a+0x6D2B79F5|0; let t=Math.imul(a^a>>>15,1|a); t=t+Math.imul(t^t>>>7,61|t)^t; return ((t^t>>>14)>>>0)/4294967296; }; }
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]], add=(a,b)=>[a[0]+b[0],a[1]+b[1],a[2]+b[2]], scl=(a,s)=>[a[0]*s,a[1]*s,a[2]*s];
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2], len=a=>Math.hypot(a[0],a[1],a[2]);
const norm=a=>{ const l=len(a); return l>1e-9?scl(a,1/l):[1,0,0]; };

// default rosters (role + genes); breeding replaces these
function defaultRoster(kind){ const out=[]; for(const [role,R] of Object.entries(ROLES[kind])) for(let i=0;i<R.n;i++){ const g={}; for(const k of GENES) g[k]=R[k]; out.push({role,genes:g}); } return out; }

// ── TERRAIN: hills (4D gaussian bumps of the ground), one long RIDGE across the middle of the field with three passes,
//    and obstacles (rocks and bunkers: 4D boxes standing on the ground). Built from a seed so a recording can rebuild it.
function makeMap(seed,mo={}){
  const cross=!!mo.cross, R=mulberry(seed^0x5eed), RR=(a,b)=>a+(b-a)*R(), hills=[], boxes=[];
  if(mo.square) return makeSquare(seed,R,RR,hills,boxes);
  const nearBase=(x,z,w,r)=>Math.hypot(Math.abs(x)-BASE_X,z,w)<r;
  // the ridge: a curtain of hills along a wavy sheet x ≈ 25 sin(z/45) + 20 cos(w/55), with three passes cut through it
  const passes=[[RR(-60,60),RR(-60,60)],[RR(-60,60),RR(-60,60)],[RR(-60,60),RR(-60,60)]];
  for(let z=-100;z<=100;z+=18) for(let w=-100;w<=100;w+=18){
    if(passes.some(p=>Math.hypot(z-p[0],w-p[1])<26)) continue;
    hills.push({c:[25*Math.sin(z/45)+20*Math.cos(w/55)+RR(-4,4),z+RR(-4,4),w+RR(-4,4)],r:RR(15,20),a:RR(10,14),ridge:1}); }
  // rolling hills elsewhere
  for(let i=0;i<70;i++){ const c=[RR(-480,480),RR(-100,100),RR(-100,100)]; if(nearBase(c[0],c[1],c[2],70)||Math.abs(c[0])<40) continue;
    hills.push({c,r:RR(14,38),a:RR(2.5,8)}); }
  // obstacles: rocks scattered everywhere, bunkers in front of each base
  for(let i=0;i<480;i++){ const c=[RR(-470,470),RR(-95,95),RR(-95,95)]; if(nearBase(c[0],c[1],c[2],45)) continue;
    const hs=[RR(2.5,8),RR(2.5,8),RR(4,15)];   /* deep in W, so each rock shows in more slices */ boxes.push({lo:c.map((x,i)=>x-hs[i]),hi:c.map((x,i)=>x+hs[i]),h:RR(3.5,10),kind:'rock'}); }
  // ruins: clusters of thin wall slabs, each slab thin along one ground axis and long along the other two
  for(let k=0;k<80;k++){ const c=[RR(-400,400),RR(-85,85),RR(-85,85)]; if(nearBase(c[0],c[1],c[2],60)) continue;
    const n=3+Math.floor(R()*4);
    for(let j=0;j<n;j++){ const p=[c[0]+RR(-16,16),c[1]+RR(-16,16),c[2]+RR(-16,16)], ax=Math.floor(R()*3), hs=[RR(5,11),RR(5,11),RR(7,16)]; hs[ax]=RR(.8,1.6);
      boxes.push({lo:p.map((x,i)=>x-hs[i]),hi:p.map((x,i)=>x+hs[i]),h:RR(4,8),kind:'ruin'}); } }
  for(const sd of [-1,1]) for(let i=0;i<7;i++){ const x=sd*(BASE_X-RR(55,85)), z=RR(-70,70), w=RR(-70,70), hs=[RR(1.5,2.5),RR(6,12),RR(6,12)];
    boxes.push({lo:[x-hs[0],z-hs[1],w-hs[2]],hi:[x+hs[0],z+hs[1],w+hs[2]],h:RR(5,7),kind:'bunker',team:cross?(sd<0?1:0):(sd<0?0:1)}); }
  if(cross){
    // THE NORTH–SOUTH ARM: two wavy ridges across it (one each side of the crossroads, three passes each), rolling hills,
    //   rocks, ruins, and bunkers in front of each player's start pad
    const nearPad=(x,z,w,r)=>Math.hypot(x,Math.abs(z)-BASE_X,w)<r;
    for(const sd of [-1,1]){ const z0=sd*250, ps=[[RR(-60,60),RR(-60,60)],[RR(-60,60),RR(-60,60)],[RR(-60,60),RR(-60,60)]];
      for(let x=-100;x<=100;x+=18) for(let w=-100;w<=100;w+=18){ if(ps.some(q=>Math.hypot(x-q[0],w-q[1])<26)) continue;
        hills.push({c:[x+RR(-4,4),z0+25*Math.sin(x/45+sd)+20*Math.cos(w/55)+RR(-4,4),w+RR(-4,4)],r:RR(15,20),a:RR(10,14),ridge:1}); } }
    for(let i=0;i<70;i++){ const c=[RR(-100,100),RR(-480,480),RR(-100,100)]; if(Math.abs(c[1])<130||nearPad(c[0],c[1],c[2],70)) continue;
      hills.push({c,r:RR(14,38),a:RR(2.5,8)}); }
    for(let i=0;i<440;i++){ const c=[RR(-95,95),RR(-470,470),RR(-95,95)]; if(Math.abs(c[1])<110||nearPad(c[0],c[1],c[2],45)) continue;
      const hs=[RR(2.5,8),RR(2.5,8),RR(4,15)]; boxes.push({lo:c.map((x,i)=>x-hs[i]),hi:c.map((x,i)=>x+hs[i]),h:RR(3.5,10),kind:'rock'}); }
    for(let k=0;k<70;k++){ const c=[RR(-85,85),RR(-400,400),RR(-85,85)]; if(Math.abs(c[1])<120||nearPad(c[0],c[1],c[2],60)) continue;
      const n=3+Math.floor(R()*4);
      for(let j=0;j<n;j++){ const q=[c[0]+RR(-16,16),c[1]+RR(-16,16),c[2]+RR(-16,16)], ax=Math.floor(R()*3), hs=[RR(5,11),RR(5,11),RR(7,16)]; hs[ax]=RR(.8,1.6);
        boxes.push({lo:q.map((x,i)=>x-hs[i]),hi:q.map((x,i)=>x+hs[i]),h:RR(4,8),kind:'ruin'}); } }
    for(const sd of [-1,1]) for(let i=0;i<6;i++){ const z=sd*(BASE_X-RR(55,85)), x=RR(-70,70), w=RR(-70,70), hs=[RR(6,12),RR(1.5,2.5),RR(6,12)];
      boxes.push({lo:[x-hs[0],z-hs[1],w-hs[2]],hi:[x+hs[0],z+hs[1],w+hs[2]],h:RR(5,7),kind:'bunker',team:sd<0?2:3}); } }
  for(const b of boxes) b.base=groundH({hills},[(b.lo[0]+b.hi[0])/2,(b.lo[1]+b.hi[1])/2,(b.lo[2]+b.hi[2])/2])-.5;   // sits on the ground
  // where each side lives: [tanks, ants] — and on the crossroads, the two players' start pads (north is −z)
  const homes=cross?[[BASE_X,0,0],[-BASE_X,0,0],[0,-BASE_X,0],[0,BASE_X,0]]:[[-BASE_X,0,0],[BASE_X,0,0]];
  return cross?{seed,hills,boxes,cross:true,homes}:{seed,hills,boxes,homes};
}
function makeSquare(seed,R,RR,hills,boxes){
  const HC=440, homes=[[HC,-HC,0],[-HC,HC,0],[-HC,-HC,0],[HC,HC,0]];   // tanks NE, ants SW, P1 NW, P2 SE (north is −z)
  const nearHome=(x,z,w,r)=>homes.some(h=>Math.hypot(x-h[0],z-h[1],w)<r);
  // ridges along both axes, from 130 out to the edge, two passes through each half
  for(const ax of [0,1]) for(const sd of [-1,1]){ const ps=[[RR(170,300),RR(-60,60)],[RR(330,470),RR(-60,60)]];
    for(let t=130;t<=500;t+=19) for(let w=-100;w<=100;w+=19){ if(ps.some(q=>Math.hypot(t-q[0],w-q[1])<26)) continue;
      const along=sd*t, off=25*Math.sin(t/45+ax*2+sd)+20*Math.cos(w/55)+RR(-4,4), c=ax?[off,along,w]:[along,off,w];
      hills.push({c:[c[0]+RR(-4,4),c[1]+RR(-4,4),c[2]+RR(-4,4)],r:RR(15,20),a:RR(10,14),ridge:1}); } }
  for(let i=0;i<260;i++){ const c=[RR(-480,480),RR(-480,480),RR(-100,100)]; if(nearHome(c[0],c[1],c[2],80)) continue; hills.push({c,r:RR(14,38),a:RR(2.5,8)}); }
  for(let i=0;i<1300;i++){ const c=[RR(-470,470),RR(-470,470),RR(-95,95)]; if(nearHome(c[0],c[1],c[2],50)) continue;
    const hs=[RR(2.5,8),RR(2.5,8),RR(4,15)]; boxes.push({lo:c.map((x,i)=>x-hs[i]),hi:c.map((x,i)=>x+hs[i]),h:RR(3.5,10),kind:'rock'}); }
  for(let k=0;k<180;k++){ const c=[RR(-420,420),RR(-420,420),RR(-85,85)]; if(nearHome(c[0],c[1],c[2],70)) continue;
    const n=3+Math.floor(R()*4);
    for(let j=0;j<n;j++){ const q=[c[0]+RR(-16,16),c[1]+RR(-16,16),c[2]+RR(-16,16)], ax=Math.floor(R()*3), hs=[RR(5,11),RR(5,11),RR(7,16)]; hs[ax]=RR(.8,1.6);
      boxes.push({lo:q.map((x,i)=>x-hs[i]),hi:q.map((x,i)=>x+hs[i]),h:RR(4,8),kind:'ruin'}); } }
  // bunkers out in front of each corner base
  homes.forEach((h,team)=>{ const c=norm([-h[0],-h[1],0]), pp=[-c[1],c[0]];
    for(let i=0;i<6;i++){ const out=RR(55,85), sd=RR(-70,70), x=h[0]+c[0]*out+pp[0]*sd, z=h[1]+c[1]*out+pp[1]*sd, w=RR(-70,70), thinX=R()<.5;
      const hs=[thinX?RR(1.5,2.5):RR(6,12),thinX?RR(6,12):RR(1.5,2.5),RR(6,12)];
      boxes.push({lo:[x-hs[0],z-hs[1],w-hs[2]],hi:[x+hs[0],z+hs[1],w+hs[2]],h:RR(5,7),kind:'bunker',team}); } });
  for(const b of boxes) b.base=groundH({hills},[(b.lo[0]+b.hi[0])/2,(b.lo[1]+b.hi[1])/2,(b.lo[2]+b.hi[2])/2])-.5;
  return {seed,hills,boxes,square:true,homes};
}
// the playing field: the long arm, plus (on the crossroads) the arm across it
function inField(map,g){ if(Math.abs(g[2])>FIELD.W) return false; if(map.square) return Math.abs(g[0])<=FIELD.X&&Math.abs(g[1])<=FIELD.X; if(Math.abs(g[0])<=FIELD.X&&Math.abs(g[1])<=FIELD.Z) return true;
  return !!(map.cross&&Math.abs(g[0])<=FIELD.Z&&Math.abs(g[1])<=FIELD.X); }
function clampField(map,g){ g[2]=clamp(g[2],-FIELD.W,FIELD.W); if(map.square){ g[0]=clamp(g[0],-FIELD.X,FIELD.X); g[1]=clamp(g[1],-FIELD.X,FIELD.X); return g; } const ax=clamp(g[0],-FIELD.X,FIELD.X), az=clamp(g[1],-FIELD.Z,FIELD.Z);
  if(!map.cross){ g[0]=ax; g[1]=az; return g; }
  const bx=clamp(g[0],-FIELD.Z,FIELD.Z), bz=clamp(g[1],-FIELD.X,FIELD.X);
  if((ax-g[0])**2+(az-g[1])**2<=(bx-g[0])**2+(bz-g[1])**2){ g[0]=ax; g[1]=az; } else { g[0]=bx; g[1]=bz; } return g; }
// hills and boxes are bucketed on a 40 × 40 grid in x and z, so a lookup only visits the few that can reach it
const BI=v=>clamp(Math.floor((v+520)/40),0,25);
function hillBuckets(map){ if(map._bx) return map._bx; const bx=[]; for(let i=0;i<676;i++) bx.push([]);
  for(const H of map.hills){ const r=H.r*2.6; for(let i=BI(H.c[0]-r);i<=BI(H.c[0]+r);i++) for(let j=BI(H.c[1]-r);j<=BI(H.c[1]+r);j++) bx[i*26+j].push(H); }
  Object.defineProperty(map,'_bx',{value:bx,enumerable:false}); return bx; }
function groundH(map,g){ let h=0; const bx=hillBuckets(map)[BI(g[0])*26+BI(g[1])]; for(const H of bx){ const dx=g[0]-H.c[0]; if(dx>H.r*2.6||dx<-H.r*2.6) continue;
    const d2=dx*dx+(g[1]-H.c[1])**2+(g[2]-H.c[2])**2; if(d2<H.r*H.r*6.8) h+=H.a*Math.exp(-d2/(H.r*H.r)); } return h; }
function boxBuckets(map){ if(map._bb) return map._bb; const bb=[]; for(let i=0;i<676;i++) bb.push([]);
  for(const B of map.boxes) for(let i=BI(B.lo[0]-6);i<=BI(B.hi[0]+6);i++) for(let j=BI(B.lo[1]-6);j<=BI(B.hi[1]+6);j++) bb[i*26+j].push(B);
  Object.defineProperty(map,'_bb',{value:bb,enumerable:false}); return bb; }
const boxesNear=(map,g)=>boxBuckets(map)[BI(g[0])*26+BI(g[1])];
// can a unit of radius r drive straight from ground point a to b ([x,z,w]) without touching a box?
function pathFree(map,a,b,r){
  const xa=Math.min(a[0],b[0])-r, xb=Math.max(a[0],b[0])+r, za=Math.min(a[1],b[1])-r, zb=Math.max(a[1],b[1])+r;
  for(const B of map.boxes){ if(B.hi[0]<xa||B.lo[0]>xb||B.hi[1]<za||B.lo[1]>zb) continue; let t0=0,t1=1, ok=true;
    for(let i=0;i<3&&ok;i++){ const lo=B.lo[i]-r, hi=B.hi[i]+r, d=b[i]-a[i]; if(Math.abs(d)<1e-9){ if(a[i]<=lo||a[i]>=hi) ok=false; continue; }
      let u0=(lo-a[i])/d, u1=(hi-a[i])/d; if(u0>u1) [u0,u1]=[u1,u0]; t0=Math.max(t0,u0); t1=Math.min(t1,u1); if(t0>=t1) ok=false; }
    if(ok) return false; }
  return true;
}
// does the straight 4D line from a to b (points [x,y,z,w]) pass through a box or under the ground?
function blocked(map,a,b){
  const xa=Math.min(a[0],b[0]), xb=Math.max(a[0],b[0]), za=Math.min(a[2],b[2]), zb=Math.max(a[2],b[2]);
  for(const B of map.boxes){ if(B.hi[0]<xa||B.lo[0]>xb||B.hi[1]<za||B.lo[1]>zb) continue; let t0=0,t1=1; const lo=[B.lo[0],B.base,B.lo[1],B.lo[2]], hi=[B.hi[0],B.base+B.h,B.hi[1],B.hi[2]]; let ok=true;
    for(let i=0;i<4&&ok;i++){ const d=b[i]-a[i]; if(Math.abs(d)<1e-9){ if(a[i]<lo[i]||a[i]>hi[i]) ok=false; continue; }
      let u0=(lo[i]-a[i])/d, u1=(hi[i]-a[i])/d; if(u0>u1) [u0,u1]=[u1,u0]; t0=Math.max(t0,u0); t1=Math.min(t1,u1); if(t0>t1) ok=false; }
    if(ok) return 'box'; }
  for(let k=1;k<12;k++){ const t=k/12, p=a.map((x,i)=>x+(b[i]-x)*t); if(p[1]<groundH(map,[p[0],p[2],p[3]])-.2) return 'ground'; }
  return null;
}
function makeMatch(opts={}){
  const R=mulberry(opts.seed??((Math.random()*2**31)>>>0)), RR=(a,b)=>a+(b-a)*R();
  const randPerp=d=>{ for(;;){ const v=[RR(-1,1),RR(-1,1),RR(-1,1)], p=sub(v,scl(d,dot(v,d))); if(len(p)>.2) return norm(p); } };
  const map=opts.map||makeMap(opts.mapSeed??((opts.seed??1)*7919+13),{cross:!!opts.cross,square:!!opts.square});
  const home=map.homes||[[-BASE_X,0,0],[BASE_X,0,0]];
  const M={map,t:0,units:[],flags:[],fires:[],score:[0,0],kills:[0,0],killPts:[0,0],over:false,winner:null,why:'',events:[],seed:opts.seed,timeLimit:opts.timeLimit??TIME_LIMIT,capsToWin:opts.caps??CAPS_TO_WIN,climb:opts.climb??true,
    FIELD,BASE_X,BASE_R,home,ROLES,KIND,GENES,cross:!!map.cross,square:!!map.square};
  // crossroads: four sides on the field (tanks, ants, player 1, player 2); the bots' captures don't end it, the players' points do
  const duel=!!(map.cross||map.square);
  if(duel){ M.score=[0,0,0,0]; M.kills=[0,0,0,0]; M.killPts=[0,0,0,0]; M.pts=[0,0]; M.winPts=opts.winPts??50; M.capsToWin=Infinity; }
  const ev=(type,data)=>{ M.events.push([+M.t.toFixed(2),type,data]); if(M.events.length>5000) M.events.shift(); };
  const spawnPos=team=>{ const h=home[team];
    if(map.square){ const c=norm([-h[0],-h[1],0]), out=team>=2?RR(4,22):RR(4,26), sd=team>=2?RR(-30,30):RR(-70,70);   // out of the corner toward the middle
      return [h[0]+c[0]*out-c[1]*sd,h[1]+c[1]*out+c[0]*sd,team>=2?RR(-40,40):RR(-70,70)]; }
    if(team>=2) return add(h,[RR(-30,30),-Math.sign(h[1])*RR(4,22),RR(-40,40)]);   // a player's start pad, out toward the crossroads
    return add(h,[-Math.sign(h[0])*RR(4,26),RR(-70,70),RR(-70,70)]); };          // out of the base across the whole stack
  let nid=0;
  const addUnit=(team,kind,r,src,g)=>{ const K=KIND[kind]; g=g||spawnPos(team); const u={id:++nid,team,kind,role:r.role,genes:{...r.genes},K,g,y:K.y+groundH(map,g),v:[0,0,0],f:map.square?norm([-home[team][0],-home[team][1],0]):team>=2?[0,-Math.sign(home[team][1]),0]:[-Math.sign(home[team][0]),0,0],hp:K.hp,dead:false,respawnT:0,cool:RR(0,1),
        think:RR(0,.3),goal:'idle',target:null,side:randPerp([1,0,0]),sideT:RR(1,2),sideS:1,phase:RR(0,6.28),carry:null,src,
        stats:{lines:0,flames:0,burns:0,kills:0,killPts:0,carrierKills:0,defKills:0,deaths:0,dmg:0,taken:0,picks:0,caps:0,returns:0,shots:0,hits:0,bites:0}};
    M.units.push(u); return u; };
  for(const [team,kind] of [[0,'tank'],[1,'ant']]){
    const ros=(team?opts.ants:opts.tanks)||defaultRoster(kind);
    ros.forEach((r,i)=>addUnit(team,kind,r,i)); }
  // THE TWO PLAYERS (crossroads): better tanks than the bots — 5 health, faster, longer laser, quicker to fire and back sooner
  M.players=[];
  if(duel&&opts.players!==0) for(const team of [2,3]){ const g={}; for(const k of GENES) g[k]=ROLES.tank.flanker[k];
    const u=addUnit(team,'tank',{role:team===2?'P1':'P2',genes:g},-1);
    u.K={...KIND.tank,hp:5,speed:21,range:165,cool:1.5,flameCool:.6,respawn:5}; u.hp=u.K.hp; u.y=u.K.y+groundH(map,u.g); u.player=team-2; M.players.push(u); }
  // AN INDEPENDENT TANK (opts.indep): the player's own tank on no side, starting in the open middle. Neither side
  //   targets it until it hits one of them; then that side hunts it (until it is wrecked and comes back).
  const indepSpawn=()=>[RR(-12,12),RR(-50,50),RR(-50,50)];
  M.indep=null;
  if(opts.indep&&!duel){ const g={}; for(const k of GENES) g[k]=ROLES.tank.flanker[k];
    const u=addUnit(0,'tank',{role:'free',genes:g},-1,indepSpawn()); u.team=4; u.indep=true; u.angry={};
    u.K={...KIND.tank,hp:5,speed:21,range:165,cool:1.5,flameCool:.6,respawn:5}; u.hp=u.K.hp; u.y=u.K.y+groundH(map,u.g); M.indep=u; }
  const PTS={player:10,tank:2,ant:1,flag:10};
  function addPts(u,n,why,who){ if(!M.pts||u.player==null) return; M.pts[u.player]+=n; u.stats.pts=(u.stats.pts||0)+n; ev('points',{p:u.player,n,why,who});
    if(!M.over&&M.pts[u.player]>=M.winPts){ M.over=true; M.winner=u.team; M.why=M.winPts+' points'; } }
  // REINFORCEMENTS: every tank the ants kill brings 5 more ants out of the nest, hatched from the killer
  //   (same genes and role, so tank-killing ants spread). Capped so a long match can't flood the field.
  const REIN=opts.reinforce??5, ANT_CAP=opts.antCap??96; M.reinforced=0;
  function reinforce(killer){ const n=Math.min(REIN,ANT_CAP-M.units.filter(o=>o.team===killer.team).length); if(n<=0) return;
    const ids=[]; for(let k=0;k<n;k++){ const u=addUnit(killer.team,killer.kind,killer,killer.src,null); u.rein=true; ids.push(u.id); }
    M.reinforced+=n; ev('reinforce',{team:killer.team,by:killer.id,ids}); }
  for(const team of [0,1]) M.flags.push({team,p:home[team].slice(),home:home[team],atHome:true,carrier:null,dropT:0});

  const alive=u=>!u.dead;
  const peace=(u,o)=>(o.indep&&!o.angry[u.team])||(u.indep&&!u.angry[o.team]&&!u.pc);   // true: u leaves o alone
  function flame(u,at,r,life,pw,kind){ const F={g:at,y:groundH(map,at),r,life,age:0,tick:0,team:u.team,by:u}; M.fires.push(F);
    ev('fire',{by:u.id,kind,p:[at[0],F.y,at[1],at[2]],from:[u.g[0],u.y+.7,u.g[1],u.g[2]],r:+r.toFixed(2),life:+life.toFixed(2),pw:+pw.toFixed(2)}); }
  // FIRE LINE: when a pack of ants is rushing in, a tank lays a burning wall across their path. On a 3D ground (x, z, w)
  //   a wall has to be a SHEET — a line alone could be walked around through the other direction — so it's a 5 × 3 grid of fires.
  function fireLine(u,dt){ u.lineCool=(u.lineCool??RR(0,2))-dt; if(u.lineCool>0) return;
    const th=M.units.filter(o=>{ if(o.dead||o.team===u.team||peace(u,o)) return false; const r=sub(u.g,o.g), dl=len(r); return dl>15&&dl<70&&dot(o.v,r)>dl*4; });   // closing in at > 4 /s
    const myFlag=M.flags[u.team], guard=myFlag.atHome&&len(sub(u.g,home[u.team]))<80;
    if(th.length<(guard?2:3)){ u.lineCool=.4; return; }
    const c=scl(th.reduce((a,o)=>add(a,o.g),[0,0,0]),1/th.length), d=sub(c,u.g), dl=len(d), dir=norm(d);
    const s1=randPerp(dir), s2=norm([dir[1]*s1[2]-dir[2]*s1[1],dir[2]*s1[0]-dir[0]*s1[2],dir[0]*s1[1]-dir[1]*s1[0]]);
    const mid=add(u.g,scl(dir,Math.min(20,dl*.5)));
    for(let i=-2;i<=2;i++) for(let j=-1;j<=1;j++){ const at=add(mid,add(scl(s1,i*6.5),scl(s2,j*6.5)));
      clampField(map,at); flame(u,at,4.6,2,.9,'line'); }
    u.stats.lines++; u.lineCool=4+R()*1.5; }
  function damage(src,u,n){ if(u.dead) return;
    if(src.indep&&!u.indep&&!src.angry[u.team]){ src.angry[u.team]=true; ev('provoke',{by:src.id,team:u.team}); }   // you hit them first: now that side hunts you
    u.hp-=n; u.stats.taken+=n; src.stats.dmg+=n;
    if(u.hp<=0){
      // defending credit: stopping a carrier of your own flag, or killing an enemy close to your flag's home
      if(u.carry&&u.carry.team===src.team) src.stats.carrierKills++;
      else if(len(sub(u.g,home[src.team]))<90) src.stats.defKills++;
      u.dead=true; u.respawnT=u.K.respawn; u.stats.deaths++; src.stats.kills++; src.stats.killPts+=u.K.hp; if(!src.indep){ M.kills[src.team]++; M.killPts[src.team]+=u.K.hp; }
      ev('kill',{by:src.id,who:u.id,p:[u.g[0],u.y,u.g[1],u.g[2]]});
      if(src.player!=null) addPts(src,u.player!=null?PTS.player:PTS[u.kind],u.player!=null?'player':u.kind,u.id);
      if(u.kind==='tank'&&src.kind==='ant') reinforce(src);
      if(u.carry){ const fl=u.carry; fl.carrier=null; fl.p=u.g.slice(); fl.dropT=20; u.carry=null; ev('flag_drop',{team:fl.team,p:[fl.p[0],0,fl.p[1],fl.p[2]]}); } } }

  // SIGHT: like you in the games, a unit sees what's in its own 3D slice (a slab about ±10 thick along its hidden direction),
  //   plus anything right next to it; once seen, it remembers a foe for 3 s. So coming in from another W layer is an ambush.
  const SLAB=10, NEAR=24;
  function sees(u,e){ const d=sub(e.g,u.g); if(len(d)<NEAR) return true; return Math.abs(dot(d,frameOf(u.f).n))<SLAB+e.K.r; }
  function known(u,e){ u.mem=u.mem||{}; if(sees(u,e)){ u.mem[e.id]=M.t; return true; } const t=u.mem[e.id]; return t!=null&&M.t-t<3; }
  function choose(u){
    const G=u.genes, me=u.g, allFoes=M.units.filter(e=>e.team!==u.team&&alive(e)&&!peace(u,e)), foes=allFoes.filter(e=>known(u,e)), mates=M.units.filter(e=>e.team===u.team&&e!==u&&alive(e));
    const myFlag=M.flags[u.team], theirFlag=M.flags[1-u.team];
    let near=null, nd=1e9; for(const e of foes){ const d=len(sub(e.g,me)); if(d<nd){ nd=d; near=e; } }
    u.target=null;
    // ANTS TAKE COVER: if a tank out of flame reach has a clear laser line to this ant, pick the far side of a
    //   nearby rock or ruin (as seen from that tank) and duck behind it on the way. How much it bothers depends on its genes.
    if(u.kind==='ant'){ u.cover=null; const hide=clamp(G.caution*.8+G.dodge*.6+(1-G.agg)*.3,0,1.2);
      let tk=null, td=1e9; for(const e of foes) if(e.kind==='tank'){ const d=len(sub(e.g,me)); if(d<td){ td=d; tk=e; } }
      if(tk&&td<145&&td>30&&hide>.15&&!blocked(map,[tk.g[0],tk.y+.6,tk.g[1],tk.g[2]],[me[0],u.y,me[1],me[2]])){
        const away=norm(sub(me,tk.g)); let best=null, bs=1e9;
        for(const B of boxesNear(map,me)){ const c=[(B.lo[0]+B.hi[0])/2,(B.lo[1]+B.hi[1])/2,(B.lo[2]+B.hi[2])/2]; const dc=len(sub(c,me)); if(dc>32) continue;
          const ext=Math.max(B.hi[0]-B.lo[0],B.hi[1]-B.lo[1],B.hi[2]-B.lo[2])*.5, spot=add(c,scl(norm(sub(c,tk.g)),ext*.6+2.5));
          const cost=len(sub(spot,me))-dot(sub(spot,me),away)*.3; if(cost<bs){ bs=cost; best=spot; } }
        if(best){ u.cover=best; u.hide=hide; } } }
    if(u.carry){ u.goal='home'; return; }
    const seen=near&&nd<u.K.sensor;
    const threat=allFoes.some(e=>len(sub(e.g,myFlag.home))<70);   // the base alarm hears everything
    const sc={attack:seen?G.agg*(1.15-nd/u.K.sensor):0,
      flag:G.flag*(theirFlag.carrier?(theirFlag.carrier.team===u.team?.15:0):1),
      defend:G.defend*(threat?1.2:.45),
      chase:myFlag.carrier?(G.defend*.8+G.agg*.6+.3):0,
      recover:!myFlag.atHome&&!myFlag.carrier?(G.defend*.7+.25):0,
      retreat:u.kind==='tank'&&u.hp===1&&seen&&nd<90?G.caution*1.1:0};
    for(const k in sc) sc[k]+=R()*.08;
    let best='attack'; for(const k in sc) if(sc[k]>sc[best]) best=k;
    u.goal=best;
    if(best==='attack') u.target=near;
    else if(best==='chase') u.target=myFlag.carrier;
    else if(best==='defend'){ let dn=null, dd=1e9; for(const e of allFoes){ const d=len(sub(e.g,myFlag.home)); if(d<85&&d<dd){ dd=d; dn=e; } } u.target=dn; }
    else if(best==='flag'||best==='recover'){ if(seen&&nd<(u.kind==='tank'?60:12)) u.target=near; }   // fight back only if close
  }

  // move a body by its velocity: slopes slow it, the field edge and obstacles stop it (an AI unit remembers the face to slide along)
  function moveBody(u,dir,dt){ const K=u.K;
      { const h0=groundH(map,u.g), step=add(u.g,scl(u.v,dt)), rise=groundH(map,step)-h0, sl=rise/Math.max(len(u.v)*dt,1e-3);
      const slow=u.kind==='tank'?1/(1+Math.max(0,sl)*2.2):1/(1+Math.max(0,sl)*.8);   // tanks crawl up the ridge, ants scramble over
      u.g=add(u.g,scl(u.v,dt*slow)); }
    clampField(map,u.g);
    if(u.kind==='ant'&&M.climb){ climb(u,dt); return; }
    for(const B of boxesNear(map,u.g)){ const r=u.K.r, q=u.g; if(q[0]>B.lo[0]-r&&q[0]<B.hi[0]+r&&q[1]>B.lo[1]-r&&q[1]<B.hi[1]+r&&q[2]>B.lo[2]-r&&q[2]<B.hi[2]+r){
        let bi=0,bs=1,bd=1e9; for(let i=0;i<3;i++){ const a=u.g[i]-(B.lo[i]-r), b=(B.hi[i]+r)-u.g[i]; if(a<bd){bd=a;bi=i;bs=-1;} if(b<bd){bd=b;bi=i;bs=1;} }
        u.g[bi]=bs<0?B.lo[bi]-r:B.hi[bi]+r; u.v[bi]=0; u.sideT=0;
        const n=[0,0,0]; n[bi]=bs;
        if(!u.wall||u.wall.B!==B||Math.abs(dot(u.wall.tan,n))>.5){
          // the way round: along one of the face's two other axes, toward whichever edge is closest, leaning toward the goal
          const gd=len(dir)>.1?norm(dir):u.f; let tan=null, ts=1e9;
          for(let j=0;j<3;j++){ if(j===bi) continue; for(const sg of [-1,1]){ const esc=sg>0?B.hi[j]+r-u.g[j]:u.g[j]-(B.lo[j]-r);
            const sc=esc-gd[j]*sg*8+R()*2; if(sc<ts){ ts=sc; tan=[0,0,0]; tan[j]=sg; } } }
          u.wall={B,n,tan,t:.5+ts/Math.max(K.speed,1)}; }
        else { u.wall.n=n; u.wall.t=Math.max(u.wall.t,.3); } } }
    u.y=u.K.y+groundH(map,u.g);
  }

  // ANTS CLIMB: an ant that runs into a rock, ruin wall or bunker scales its face (about 8 /s up — a second or so), walks across
  //   the top and drops off the far side. Tanks have to go round. Up top an ant is out in the open: tanks can see and shoot it.
  //   u.cy = height of its feet.
  function climb(u,dt){ const r=u.K.r, gh=groundH(map,u.g); if(u.cy==null||u.cy<gh) u.cy=gh;
    let stand=gh, up=null;
    for(const B of boxesNear(map,u.g)){ const q=u.g; if(!(q[0]>B.lo[0]-r&&q[0]<B.hi[0]+r&&q[1]>B.lo[1]-r&&q[1]<B.hi[1]+r&&q[2]>B.lo[2]-r&&q[2]<B.hi[2]+r)) continue;
      const top=B.base+B.h;
      if(top<=u.cy+.35){ stand=Math.max(stand,top); continue; }
      // still on the face: hold at the face (no slipping in under the top) and keep climbing
      let bi=0,bs=1,bd=1e9; for(let i=0;i<3;i++){ const a=q[i]-(B.lo[i]-r), b=(B.hi[i]+r)-q[i]; if(a<bd){bd=a;bi=i;bs=-1;} if(b<bd){bd=b;bi=i;bs=1;} }
      q[bi]=bs<0?B.lo[bi]-r:B.hi[bi]+r; u.v[bi]*=.2; up=Math.max(up??-1e9,top); }
    if(up!=null){ u.cy=Math.min(up,u.cy+8*dt); u.climbing=true; }
    else { u.climbing=false; u.cy=stand>=u.cy?stand:Math.max(stand,u.cy-30*dt); }   // drop off an edge
    u.y=u.K.y+u.cy; u.wall=null; }
  // ═══ A PLAYER-DRIVEN UNIT (u.pc, set by the viewer each frame) ═══
  //   pc = {drive -1..1, turn -1..1 (in its 3D slice), wlook -1..1 (tilt forward into W), fire, flame, line (bools, held), lock (unit id or null)}
  //   Its slice is set by its facing alone (the hidden axis is W made perpendicular to it), exactly as the viewer draws it.
  const frameOf=f=>{ let n=[-f[2]*f[0],-f[2]*f[1],1-f[2]*f[2]]; if(len(n)<.2) n=[0,1,0]; n=norm(n);
    const s=norm([n[1]*f[2]-n[2]*f[1],n[2]*f[0]-n[0]*f[2],n[0]*f[1]-n[1]*f[0]]); return {s,n}; };
  const rot=(f,o,a)=>norm(add(scl(f,Math.cos(a)),scl(o,Math.sin(a))));
  function playerStep(u,dt){ const K=u.K, pc=u.pc;
    u.goal='player'; u.target=null;
    const L=pc.lock!=null?M.units.find(o=>o.id===pc.lock&&!o.dead):null; if(pc.lock!=null&&!L) pc.lock=null;
    if(L){ const want=norm(sub(L.g,u.g)), c=clamp(dot(u.f,want),-1,1), ang=Math.acos(c);   // locked: the whole frame swings to keep it dead ahead
      if(ang>1e-4){ const st=Math.min(ang,K.turn*1.6*dt), p=norm(sub(want,scl(u.f,c))); u.f=rot(u.f,p,st); } }
    else { const tr=(u.kind==='tank'?1.5:3)*dt; let fr=frameOf(u.f);
      if(pc.turn) u.f=rot(u.f,fr.s,pc.turn*tr);
      if(pc.wlook){ fr=frameOf(u.f); u.f=rot(u.f,fr.n,pc.wlook*tr*.8); } }
    const sp=u.kind==='tank'?K.speed*(u.carry?.85:1):K.speed*.8*(u.carry?.85:1);
    const want=scl(u.f,clamp(pc.drive||0,-1,1)*sp*(pc.drive<0?.6:1));
    const acc=u.kind==='ant'?10:4; u.v=add(u.v,scl(sub(want,u.v),Math.min(1,acc*dt)));
    moveBody(u,u.f,dt);
    u.cool-=dt; u.flameCool=(u.flameCool||0)-dt; u.lineCool=(u.lineCool??0)-dt;
    const foes=M.units.filter(o=>!o.dead&&o.team!==u.team&&!(o.indep&&!o.angry[u.team]&&!u.indep));
    const ahead=(maxD,cone)=>{ let best=null, bd=1e9; for(const o of foes){ const d=sub(o.g,u.g), dl=len(d); if(dl>maxD||dl<1e-3) continue;
      const a=Math.acos(clamp(dot(u.f,scl(d,1/dl)),-1,1)); if(a<cone(dl,o)&&dl<bd){ bd=dl; best=o; } } return best; };
    const mz=[u.g[0],u.y+.7,u.g[1],u.g[2]];
    if(u.kind==='tank'){
      if(pc.fire&&u.cool<=0){ u.cool=K.cool*.75; u.stats.shots++;
        const T=ahead(K.range,(dl,o)=>Math.max(.035,Math.atan((o.K.r+.6)/dl)));
        const tp=T?[T.g[0],T.y,T.g[1],T.g[2]]:null, clear=T&&!blocked(map,mz,tp);
        const end=clear?T.g:add(u.g,scl(u.f,K.range)), ey=clear?T.y:groundH(map,end);
        ev('laser',{who:u.id,from:[u.g[0],u.y+.6,u.g[1],u.g[2]],to:[end[0],ey,end[1],end[2]],hit:!!clear});
        if(clear){ u.stats.hits++; damage(u,T,1); for(const o of foes) if(o!==T&&!o.dead&&o.kind==='ant'&&len(sub(o.g,T.g))<K.splash) damage(u,o,1); }
        else ev('scorch',{p:[end[0],groundH(map,end),end[1],end[2]]}); }
      if(pc.flame&&u.flameCool<=0){ u.flameCool=K.flameCool; u.stats.flames++;
        const T=ahead(K.flame,()=>.5), d=T?Math.max(5,len(sub(T.g,u.g))):18, at=add(u.g,scl(u.f,d));
        clampField(map,at); flame(u,at,6,1.6,.6,'pour'); }
      if(pc.line&&u.lineCool<=0){ u.lineCool=4; u.stats.lines++; const fr=frameOf(u.f), mid=add(u.g,scl(u.f,20));
        for(let i=-2;i<=2;i++) for(let j=-1;j<=1;j++){ const at=add(mid,add(scl(fr.s,i*6.5),scl(fr.n,j*6.5)));
          clampField(map,at); flame(u,at,4.6,2,.9,'line'); } } }
    else if(pc.fire&&u.cool<=0){ const T=ahead(K.bite+3,(dl,o)=>1.1);   // ant: bite whatever is right in front
      if(T&&len(sub(T.g,u.g))<K.bite+(T.kind==='tank'?T.K.r:0)+.6){ u.cool=K.cool; u.stats.bites++; ev('bite',{who:u.id,p:[T.g[0],T.y,T.g[1],T.g[2]]}); damage(u,T,1); }
      else u.cool=.15; }
  }
  function step(dt){
    if(M.over) return; M.t+=dt;
    for(const u of M.units){
      if(u.dead){ u.respawnT-=dt; if(u.respawnT<=0){ u.dead=false; u.hp=u.K.hp; u.g=u.indep?indepSpawn():spawnPos(u.team); if(u.indep) u.angry={}; u.cy=null; u.y=u.K.y+groundH(map,u.g); u.v=[0,0,0]; u.cool=1; ev('respawn',{who:u.id}); } continue; }
      if(u.pc){ playerStep(u,dt); continue; }
      u.think-=dt; if(u.think<=0){ u.think=.3+R()*.15; choose(u); }
      const G=u.genes, K=u.K, myFlag=M.flags[u.team], theirFlag=M.flags[1-u.team];
      // where to go
      let goal=null, engage=false;
      const T=u.target&&!u.target.dead?u.target:null;
      if(u.goal==='home') goal=home[u.team];
      else if(u.goal==='flag') goal=theirFlag.p;
      else if(u.goal==='recover') goal=myFlag.p;
      else if(u.goal==='retreat') goal=home[u.team];
      else if(u.goal==='defend'&&!T){   // guard post: a ring round the flag out through Z and W, slowly patrolled, so guards watch every layer
        const a=(u.laneA??(u.laneA=R()*6.2832))+M.t*.06, r=22+(G.spread??.5)*60;
        if(map.square){ const h=myFlag.home, c=norm([-h[0],-h[1],0]), d=15+(u.id%5)*5, q=Math.cos(a)*r;
          goal=clampField(map,[h[0]+c[0]*d-c[1]*q,h[1]+c[1]*d+c[0]*q,clamp(h[2]+Math.sin(a)*r,-95,95)]); }
        else goal=[myFlag.home[0]-Math.sign(myFlag.home[0])*(15+(u.id%5)*5),clamp(myFlag.home[1]+Math.cos(a)*r,-95,95),clamp(myFlag.home[2]+Math.sin(a)*r,-95,95)]; }
      // LANES: on an errand far from its goal a unit runs down its own lane out in Z and W (its spread gene sets how far out),
      //   and only closes in on the goal for the last stretch, so the two sides use the whole stack instead of the middle
      if(goal&&map.square&&(u.goal==='flag'||u.goal==='home'||u.goal==='recover')){ const sp=G.spread??.5, a=u.laneA??(u.laneA=R()*6.2832),
          dx=goal[0]-u.g[0], dz=goal[1]-u.g[1], dl=Math.hypot(dx,dz)||1, far=clamp((dl-60)/120,0,1);
        if(far>0&&sp>.05){ const ux=dx/dl, uz=dz/dl, off=Math.cos(a)*sp*88*far;   // the square: lanes run beside the straight line, out in its side direction and W
          goal=clampField(map,[goal[0]-ux*40*far-uz*off,goal[1]-uz*40*far+ux*off,clamp(goal[2]+Math.sin(a)*sp*88*far,-95,95)]); } }
      else if(goal&&(u.goal==='flag'||u.goal==='home'||u.goal==='recover')){ const sp=G.spread??.5, a=u.laneA??(u.laneA=R()*6.2832), far=clamp((Math.abs(goal[0]-u.g[0])-60)/120,0,1);
        if(far>0&&sp>.05){ goal=[goal[0]-Math.sign(goal[0]-u.g[0])*40*far,clamp(goal[1]+Math.cos(a)*sp*88*far,-95,95),clamp(goal[2]+Math.sin(a)*sp*88*far,-95,95)]; } }
      let dir=[0,0,0];
      if(T&&u.goal!=='home'&&u.goal!=='retreat'){
        const d=sub(T.g,u.g), dl=len(d), dn=scl(d,1/Math.max(dl,1e-6)); engage=dl<K.sensor;
        if(u.kind==='tank'){ const want=30+G.range*110;
          if(goal) dir=norm(sub(goal,u.g));               // on an errand: keep going, shoot on the way
          else dir=scl(dn,dl>want+12?1:dl<want-12?-.8:0); }
        else dir=dn;
      } else if(goal){ const d=sub(goal,u.g); dir=len(d)>2?norm(d):[0,0,0]; }
      // STUCK in a pocket between obstacles (sliding along one face just runs it into the next): once a second it checks its
      //   progress; after ~2 s of wanting to move but going nowhere it picks a detour point it can drive straight to, ahead if it can
      u.progT=(u.progT??1)-dt;
      if(u.progT<=0){ u.progT=1; const moved=u.lastG?len(sub(u.g,u.lastG)):9; u.lastG=u.g.slice();
        u.stuckN=len(dir)>.1&&moved<K.speed*.2?(u.stuckN||0)+1:0;
        if(u.stuckN>=2&&!u.detour){ let best=null, bs=1e9; const gd=norm(dir);
          for(let k=0;k<40;k++){ const dv=norm([R()-.5,R()-.5,R()-.5]), dist=RR(8,30)+u.stuckN*3, p=add(u.g,scl(dv,dist));
            if(!inField(map,p)) continue;
            if(!pathFree(map,u.g,p,u.K.r*.9)||!pathFree(map,p,p,u.K.r+1)) continue;   // it starts flush against a face, so a slightly thinner test for the way out
            const sc=-dot(dv,gd)*dist+R()*6; if(sc<bs){ bs=sc; best=p; } }
          if(best){ u.detour={p:best,t:2+len(sub(best,u.g))/Math.max(K.speed,1)}; u.wall=null; } } }
      if(u.detour){ u.detour.t-=dt; const d=sub(u.detour.p,u.g); if(u.detour.t<=0||len(d)<2.5){ u.detour=null; u.stuckN=0; } else dir=norm(d); }
      // jink sideways, perpendicular to travel — in 4D there are two such directions, so this often slips out of enemy slices
      u.sideT-=dt; if(u.sideT<=0){ const base=len(dir)>.1?norm(dir):u.f; u.side=randPerp(base); u.sideS=R()<.5?1:-1; u.sideT=u.kind==='ant'?RR(.25,.7):RR(1,2.4); }
      const jink=G.dodge*(engage?1:.35)*(u.kind==='ant'?1.1:.9);
      let v=add(dir,scl(u.side,jink*u.sideS));
      if(u.cover){ const dc=sub(u.cover,u.g), l=len(dc); if(l>1.5) v=add(v,scl(dc,1.4*u.hide/l)); else v=scl(v,.4); }   // dash to cover, pause there a moment
      // keep apart from teammates, drift toward the group
      let sep=[0,0,0], cen=[0,0,0], nc=0;
      for(const o of M.units){ if(o===u||o.dead||o.team!==u.team) continue; const dx=u.g[0]-o.g[0]; if(dx>70||dx<-70) continue; const d=sub(u.g,o.g), dl=len(d);
        if(dl<6&&dl>1e-3) sep=add(sep,scl(d,(6-dl)/(6*dl))); if(dl<70){ cen=add(cen,o.g); nc++; } }
      // on an errand (flag run, carrying home, retreat): steer around enemies — careful units give them a wide berth
      if(u.goal==='flag'||u.goal==='home'||u.goal==='retreat'){ let away=[0,0,0];
        for(const o of M.units){ if(o.dead||o.team===u.team||peace(u,o)) continue; const d=sub(u.g,o.g), dl=len(d); if(dl<40&&dl>1e-3) away=add(away,scl(d,(40-dl)/(40*dl))); }
        const commit=goal?clamp((len(sub(goal,u.g))-25)/110,0,1):1;   // close to the flag: stop dodging and grab it
        v=add(v,scl(away,(.2+G.caution*.9)*commit)); }
      v=add(v,scl(sep,1.4)); if(nc&&u.goal!=='home'){ const c=sub(scl(cen,1/nc),u.g); if(len(c)>8) v=add(v,scl(norm(c),G.coh*.45)); }
      if(u.detour) v=add(dir,scl(sep,.8));   // on a detour: just drive to the detour point
      // sliding round an obstacle it bumped into: no pushing into the face, and keep moving along it toward the nearest way past
      if(u.wall&&!u.detour){ u.wall.t-=dt; if(u.wall.t<=0) u.wall=null; else { const n=u.wall.n, vn=dot(v,n); if(vn<0) v=sub(v,scl(n,vn)); v=add(v,scl(u.wall.tan,1)); } }
      let sp=K.speed*(u.carry?.85:1);
      if(u.kind==='ant'){ u.phase+=dt*(9+3*Math.sin(u.id)); sp*=.35+1.1*Math.max(0,Math.sin(u.phase)); }   // ants scurry in bursts: about 15 on average, lunges near 30
      const vl=len(v); const want=vl>1e-3?scl(v,sp*Math.min(1,vl)/vl):[0,0,0];
      const acc=u.kind==='ant'?10:3; u.v=add(u.v,scl(sub(want,u.v),Math.min(1,acc*dt)));
      moveBody(u,dir,dt);
      // facing: tanks turn their whole frame toward the target (to bring it into their slice); ants face where they run
      let face=T&&engage?norm(sub(T.g,u.g)):len(u.v)>1?norm(u.v):u.f;
      if(u.kind==='tank'&&!(T&&engage)){ const fr=frameOf(face); face=norm(add(face,scl(fr.n,.7*Math.sin(M.t*.8+u.id*1.7)))); }   // nothing in sight: sweep the look through W
      const c=clamp(dot(u.f,face),-1,1), ang=Math.acos(c);
      if(ang>1e-4){ const s=Math.min(ang,K.turn*dt), p=norm(sub(face,scl(u.f,c))); u.f=norm(add(scl(u.f,Math.cos(s)),scl(p,Math.sin(s)))); }
      // attack
      if(u.kind==='tank') fireLine(u,dt);
      u.cool-=dt;
      if(T&&u.cool<=0){ const d=sub(T.g,u.g), dl=len(d);
        // FLAMETHROWER up close: it throws a fire onto the target that burns for 1–2 s (stronger fires burn longer and wider)
        //   and hurts every enemy inside it, in all directions through 4D
        const fa=u.kind==='tank'?Math.acos(clamp(dot(u.f,scl(d,1/Math.max(dl,1e-6))),-1,1)):9;
        if(u.kind==='tank'&&dl<K.flame&&fa<.6&&!blocked(map,[u.g[0],u.y+.7,u.g[1],u.g[2]],[T.g[0],T.y,T.g[1],T.g[2]])){
          // POUR: find the tightest bunch of enemies in reach and drench its middle; the bigger the bunch, the bigger and longer the fire
          let best=[T], bc=T.g;
          for(const e of M.units){ if(e.dead||e.team===u.team||peace(u,e)||len(sub(e.g,u.g))>K.flame+4) continue;
            const grp=M.units.filter(o=>!o.dead&&o.team===e.team&&len(sub(o.g,e.g))<7); if(grp.length>best.length){ best=grp; } }
          if(best.length>1) bc=scl(best.reduce((a,o)=>add(a,o.g),[0,0,0]),1/best.length);
          const n=best.length, pw=clamp(.2+.16*n+.25*R(),0,1);
          u.cool=n>=3?K.flameCool*.6:K.flameCool; u.stats.flames++;
          flame(u,add(bc,scl(randPerp([1,0,0]),RR(0,1.5))),4+4*pw,1+pw,pw,'pour'); }
        else if(u.kind==='tank'){ const a=fa;
          const mz=[u.g[0],u.y+.7,u.g[1],u.g[2]], tp=[T.g[0],T.y,T.g[1],T.g[2]], los=a<.07&&dl<K.range?blocked(map,mz,tp):'far';
          if(los==='box'||los==='ground') u.cool=.25;     // no clear shot: hold fire a moment and keep manoeuvring
          else if(dl<K.range&&a<.07){ u.cool=K.cool; u.stats.shots++;
            const lat=len(sub(T.v,scl(norm(d),dot(T.v,norm(d)))));
            const p=K.acc*(1-.55*dl/K.range)*(T.kind==='ant'?K.antHit:1)*(1-.45*Math.min(1,lat/22));
            const hit=R()<p, to=hit?T.g:add(T.g,scl(randPerp(norm(d)),RR(2,6)));
            ev('laser',{who:u.id,from:[u.g[0],u.y+.6,u.g[1],u.g[2]],to:[to[0],T.y,to[1],to[2]],hit});
            if(!hit) ev('scorch',{p:[to[0],groundH(map,to),to[1],to[2]]});
            if(hit){ u.stats.hits++; damage(u,T,1);
              // the blast also catches ants bunched up right next to the target
              for(const o of M.units) if(o!==T&&!o.dead&&o.team===T.team&&o.kind==='ant'&&len(sub(o.g,T.g))<K.splash) damage(u,o,1); } } }
        else if(dl<K.bite+(T.kind==='tank'?T.K.r:0)){ u.cool=K.cool; u.stats.bites++; ev('bite',{who:u.id,p:[T.g[0],T.y,T.g[1],T.g[2]]}); damage(u,T,1); } }
    }
    // fires burn: every 0.3 s each enemy inside one takes a hit
    for(const F of M.fires){ F.age+=dt; F.tick-=dt; if(F.tick>0) continue; F.tick=.3;
      const r=F.r*Math.min(1,F.age/.15);
      for(const o of M.units) if(!o.dead&&o.team!==F.team&&!(o.indep&&!o.angry[F.team])&&len(sub(o.g,F.g))<r+o.K.r*.5){ if(o.hp<=1) F.by.stats.burns++; damage(F.by,o,1); } }
    M.fires=M.fires.filter(F=>F.age<F.life);
    // flags
    for(const fl of M.flags){
      if(fl.carrier){ if(fl.carrier.dead){ fl.carrier=null; } else { fl.p=fl.carrier.g.slice(); continue; } }
      if(!fl.atHome){ fl.dropT-=dt; if(fl.dropT<=0){ fl.p=fl.home.slice(); fl.atHome=true; ev('flag_return',{team:fl.team,by:null}); continue; } }
      for(const u of M.units){ if(u.dead||u.indep||len(sub(u.g,fl.p))>FLAG_R+u.K.r) continue;
        if(u.team===fl.team){ if(!fl.atHome){ fl.p=fl.home.slice(); fl.atHome=true; u.stats.returns++; ev('flag_return',{team:fl.team,by:u.id}); break; } }
        else if(!u.carry){ fl.carrier=u; fl.atHome=false; u.carry=fl; u.stats.picks++; ev('flag_take',{team:fl.team,by:u.id}); break; } }
    }
    for(const u of M.units){ if(u.dead||!u.carry) continue;
      // a player brings a flag (either one) back to its own start pad: points, and the flag goes home
      if(u.player!=null){ if(len(sub(u.g,home[u.team]))<BASE_R*1.6){ const fl=u.carry; u.carry=null; fl.carrier=null; fl.p=fl.home.slice(); fl.atHome=true; u.stats.caps++;
          ev('capture',{team:u.team,by:u.id,flag:fl.team,pts:M.pts.slice()}); addPts(u,PTS.flag,'flag',fl.team); } continue; }
      const myFlag=M.flags[u.team];
      if(myFlag.atHome&&len(sub(u.g,home[u.team]))<BASE_R){ const fl=u.carry; u.carry=null; fl.carrier=null; fl.p=fl.home.slice(); fl.atHome=true;
        M.score[u.team]++; u.stats.caps++; ev('capture',{team:u.team,by:u.id,score:M.score.slice()});
        if(M.score[u.team]>=M.capsToWin){ M.over=true; M.winner=u.team; M.why=M.capsToWin+' captures'; } } }
    if(!M.over&&M.t>=M.timeLimit&&M.pts){ M.over=true; M.why='time'; M.winner=M.pts[0]!==M.pts[1]?(M.pts[0]>M.pts[1]?2:3):-1; }
    if(!M.over&&M.t>=M.timeLimit){ M.over=true; M.why='time';
      M.winner=M.score[0]!==M.score[1]?(M.score[0]>M.score[1]?0:1):M.killPts[0]!==M.killPts[1]?(M.killPts[0]>M.killPts[1]?0:1):-1; }   // no captures to split them: kill points (a tank is worth 3, an ant 1)
    if(M.over) ev('match_over',{winner:M.winner,why:M.why,score:M.score,kills:M.kills,killPts:M.killPts,pts:M.pts});
  }
  const r2=v=>Math.round(v*100)/100;
  // one recording frame (same file format family as the games; see 4d-viewer.html)
  M.snapshot=()=>({pts:M.pts?M.pts.slice():undefined,score:M.score.slice(),kills:M.kills.slice(),killPts:M.killPts.slice(),
    units:M.units.map(u=>[u.id,u.team,u.kind[0],u.role,r2(u.g[0]),u.y,r2(u.g[1]),r2(u.g[2]),u.hp,u.dead?1:0,u.carry?1:0,r2(u.f[0]),r2(u.f[1]),r2(u.f[2]),u.goal]),
    flags:M.flags.map(f=>[f.team,r2(f.p[0]),r2(f.p[1]),r2(f.p[2]),f.carrier?f.carrier.id:-1,f.atHome?1:0])});
  M.step=step;
  // run to the end headless, recording at hz (for breeding / batch runs)
  M.runAll=(hz=10,dt=1/30)=>{ const frames=[]; let next=0; while(!M.over){ if(M.t>=next){ frames.push([r2(M.t),M.snapshot()]); next+=1/hz; } step(dt); } frames.push([r2(M.t),M.snapshot()]); return frames; };
  return M;
}
const API={makeMap,groundH,blocked,inField,clampField,makeMatch,defaultRoster,ROLES,KIND,GENES,GENE_INFO,FIELD,BASE_X};
if(typeof module!=='undefined'&&module.exports) module.exports=API; else root.Battle4D=API;
})(typeof window!=='undefined'?window:globalThis);
