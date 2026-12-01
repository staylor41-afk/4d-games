// Run recorder shared by the 4D games. Recordings are saved by serve.py into F:\4d-tanks\runs.
// Format: {meta, frames:[[t, snapshot], ...], events:[[t, type, data], ...]}
// t is seconds since the run began. Positions are 4D [x,y,z,w] (y up), rounded to 0.01.
(function(){
  const r2=v=>typeof v==='number'?Math.round(v*100)/100:Array.isArray(v)?v.map(r2):v&&typeof v==='object'?Object.fromEntries(Object.entries(v).map(([k,x])=>[k,r2(x)])):v;
  const stamp=()=>{ const d=new Date(), p=n=>String(n).padStart(2,'0'); return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())}_${p(d.getHours())}-${p(d.getMinutes())}-${p(d.getSeconds())}`; };
  window.Rec4D=function(game,opts={}){
    const HZ=opts.hz||10, AUTOSAVE=opts.autosave||30;
    let run=null, lastS=-1, lastSave=0, dirty=false;
    const R={
      ok:null,                        // true once a save reached F:, false if the server can't save
      get name(){ return run&&run.name; },
      get active(){ return !!run; },
      begin(meta={}){ if(run) R.end(); run={name:`${game}_${stamp()}.json`,t0:performance.now(),meta:{game,started:new Date().toISOString(),hz:HZ,...meta},frames:[],events:[]}; lastS=-1; lastSave=0; dirty=false; },
      now(){ return run?(performance.now()-run.t0)/1000:0; },
      // call every frame; snap() is only called at HZ
      tick(snap){ if(!run) return; const t=R.now(); if(t-lastS>=1/HZ){ lastS=t; run.frames.push([r2(t),r2(snap())]); dirty=true; }
        if(t-lastSave>=AUTOSAVE){ lastSave=t; R.save(); } },
      ev(type,data){ if(!run) return; run.events.push([r2(R.now()),type,r2(data??null)]); dirty=true; },
      body(extra){ return JSON.stringify({meta:{...run.meta,...extra,saved:new Date().toISOString(),length:r2(R.now())},frames:run.frames,events:run.events}); },
      async save(extra={}){ if(!run||!dirty) return; dirty=false;
        try{ const res=await fetch('/save-run?name='+run.name,{method:'POST',body:R.body(extra)}); R.ok=res.ok; }catch(e){ R.ok=false; } },
      end(extra={}){ if(!run) return; R.ev('end',extra); const b=R.body(extra), n=run.name; run=null;
        fetch('/save-run?name='+n,{method:'POST',body:b,keepalive:b.length<60000}).then(r=>R.ok=r.ok).catch(()=>R.ok=false); },
    };
    addEventListener('pagehide',()=>{ if(run){ R.ev('end',{why:'closed'}); navigator.sendBeacon('/save-run?name='+run.name,new Blob([R.body({why:'closed'})])); run=null; } });
    return R;
  };
  window.Rec4D.saveFile=async function(kind,name,obj){ try{ const r=await fetch(`/save-${kind}?name=${name}`,{method:'POST',body:JSON.stringify(obj)}); return r.ok; }catch(e){ return false; } };
  window.Rec4D.loadFile=async function(dir,name){ try{ const r=await fetch(`/${dir}/${name}`,{cache:'no-store'}); return r.ok?await r.json():null; }catch(e){ return null; } };
})();
