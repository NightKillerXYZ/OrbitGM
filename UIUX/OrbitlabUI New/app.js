/* ---- Pure result helpers (no DOM): unit-tested with node --test. ---- */
/* Body table mirrors orbitlab_core/bodies.json (radius + mu, the repo's
   single source of truth for central-body constants). Colours are UI-only. */
const BODY_TABLE={
 Earth:{radiusKm:6378.1363,muKm3S2:398600.4415,color:'#5b9dff',hi:'#bfe0ff'},
 Moon:{radiusKm:1737.4,muKm3S2:4902.800066,color:'#a9b6c9',hi:'#eef3fa'},
 Mars:{radiusKm:3389.5,muKm3S2:42828.375214,color:'#e06a4a',hi:'#ffc9a8'},
 Mercury:{radiusKm:2440.53,muKm3S2:22032.080486,color:'#b09a7e',hi:'#e8d9bd'},
 Venus:{radiusKm:6051.8,muKm3S2:324858.598827,color:'#e89a62',hi:'#ffe2b0'},
 Jupiter:{radiusKm:71492,muKm3S2:126712767.857614,color:'#d8a97a',hi:'#ffe9c4'},
 Saturn:{radiusKm:60268,muKm3S2:37940626.061276,color:'#e3cf9d',hi:'#fff3d6'},
 Uranus:{radiusKm:25559,muKm3S2:5794549.007112,color:'#9fd8dd',hi:'#e2f7f9'},
 Neptune:{radiusKm:24764,muKm3S2:6836534.063869,color:'#4d7dd1',hi:'#bcd4ff'},
 Sun:{radiusKm:695700,muKm3S2:132712440017.74652,color:'#ffae54',hi:'#fff2c9'}
};
function bodyInfo(name){try{const b=BODY_TABLE[name];if(b)return {name:name,radiusKm:b.radiusKm,muKm3S2:b.muKm3S2,color:b.color,hi:b.hi};}catch(e){}return {name:(typeof name==='string'&&name)?name:'unknown',radiusKm:null,muKm3S2:null,color:'#8fa6c8',hi:'#d5e4f7'};}
/* IAU north-pole RA/Dec (deg) in the MJ2000Eq scene frame — same numbers as
   view3d.js BODY_POLE_RADEC, duplicated because the viewer and the results
   panel are separate classic scripts. */
const BODY_POLE_RADEC={Earth:[0,90],Moon:[269.99,66.54],Mars:[317.68,52.89],
 Mercury:[281.010,61.414],Venus:[272.76,67.16],Jupiter:[268.057,64.495],
 Saturn:[40.589,83.537],Uranus:[257.311,-15.175],Neptune:[299.36,43.46],
 Sun:[286.13,63.87]};
/* Obliquity to the body's own orbit (deg; NASA fact sheets; Sun = to the
   ecliptic). Display only: explains the pole tilt seen in the scene. */
const BODY_OBLIQUITY_DEG={Mercury:0.03,Venus:177.36,Earth:23.44,Moon:6.68,Mars:25.19,Jupiter:3.13,Saturn:26.73,Uranus:97.77,Neptune:28.32,Sun:7.25};
function poleDirFromRaDec(raDeg,decDeg){try{const ra=+raDeg*Math.PI/180,de=+decDeg*Math.PI/180;if(!isFinite(ra)||!isFinite(de))return null;return [Math.cos(de)*Math.cos(ra),Math.cos(de)*Math.sin(ra),Math.sin(de)];}catch(e){return null;}}
/* Tilt of the body's equator to the frame (<Body>MJ2000Eq) equator = angle
   between the IAU pole and +Z, in degrees. Pure math for node tests. */
function frameTiltDeg(body){try{const rd=BODY_POLE_RADEC[body];if(!rd)return null;const p=poleDirFromRaDec(rd[0],rd[1]);if(!p)return null;const c=Math.max(-1,Math.min(1,p[2]));return Math.acos(c)*180/Math.PI;}catch(e){return null;}}
/* Inclination of an orbit to the CENTRAL BODY'S EQUATOR (0..180 deg) from
   the frame Keplerian angles and the IAU pole. The orbit normal in the
   frame is Rz(raan)Rx(inc) applied to +Z. Null when inputs are missing. */
function inclToEquatorDeg(incDeg,raanDeg,body){try{
 const i=+incDeg,o=+raanDeg;if(!isFinite(i)||!isFinite(o))return null;
 const rd=BODY_POLE_RADEC[body];if(!rd)return null;
 const p=poleDirFromRaDec(rd[0],rd[1]);if(!p)return null;
 const ir=i*Math.PI/180,or=o*Math.PI/180;
 const n=[Math.sin(ir)*Math.sin(or),-Math.sin(ir)*Math.cos(or),Math.cos(ir)];
 const c=Math.max(-1,Math.min(1,n[0]*p[0]+n[1]*p[1]+n[2]*p[2]));
 return Math.acos(c)*180/Math.PI;
}catch(e){return null;}}
function inclToEquatorText(body,incDeg,raanDeg){try{const d=inclToEquatorDeg(incDeg,raanDeg,body);if(d==null||!isFinite(d))return 'n/a';return d.toFixed(2)+'°';}catch(e){return 'n/a';}}
function frameEquatorTip(body,frame){try{
 const b=(typeof body==='string'&&body)?body:'this body';
 if(/fixed/i.test(String(frame||'')))return 'Inclination is measured in the Earth-fixed frame, which rotates with the planet — not against an inertial equator.';
 const t=frameTiltDeg(b);
 const ts=(t==null)?'?':(Math.round(t*10)/10);
 return 'Inclination is measured in '+frame+' (axes parallel to Earth\u2019s J2000 equator). '+b+'\u2019s own equator is tilted '+ts+'\u00B0 to it: an orbit with frame inclination 0\u00B0 has inclination '+ts+'\u00B0 to the body equator.';
}catch(e){return 'Frame equator vs body equator.';}}
/* P4 note: only text, no physics. Shown when the orbit sits in the frame
   equator plane but the body itself is strongly tilted. */
function frameEquatorNote(body,frameIncDeg){try{
 if(frameIncDeg==null||frameIncDeg==='')return null;
 const f=+frameIncDeg;if(!isFinite(f)||Math.abs(f)>=0.005)return null;
 const t=frameTiltDeg(body);if(!(t>10))return null;
 const b=(typeof body==='string'&&body)?body:'this body';
 return 'Orbit is in the frame equator plane, which is tilted '+(Math.round(t*10)/10)+' deg to '+b+'\u2019s equator.';
}catch(e){return null;}}
function inclCellsHTML(frameIncText,eqIncText,tipText){try{
 return '<div><small title="'+escapeHtml(tipText)+'">INCLINATION (TO FRAME EQUATOR)</small><b>'+escapeHtml(frameIncText)+'</b></div><div><small>INCLINATION TO BODY EQUATOR</small><b>'+escapeHtml(eqIncText)+'</b></div>';
}catch(e){return '';}}
function numOrNull(x){const n=Number(x);return isFinite(n)?n:null;}
function pointRadiusKm(p){try{const x=+p.x_km,y=+p.y_km,z=+p.z_km;const r=Math.sqrt(x*x+y*y+z*z);return (r>0&&isFinite(r))?r:null;}catch(e){return null;}}
function pointSpeedKms(p){try{const x=+p.vx_km_s,y=+p.vy_km_s,z=+p.vz_km_s;const v=Math.sqrt(x*x+y*y+z*z);return isFinite(v)?v:null;}catch(e){return null;}}
function pointAltKm(p,bodyRadiusKm){try{if(p&&p.altitude_km!=null&&p.altitude_km!==''){const a=+p.altitude_km;if(isFinite(a))return a;}}catch(e){}const r=pointRadiusKm(p);if(r==null||!(bodyRadiusKm>0))return null;return r-bodyRadiusKm;}
function keplerPeriodSecs(aKm,mu){const a=+aKm,m=+mu;if(!(a>0)||!(m>0))return null;const t=2*Math.PI*Math.sqrt(Math.pow(a,3)/m);return isFinite(t)?t:null;}
/* The result carries no period field, so the UI computes T = 2*pi*sqrt(a^3/mu)
   from the experiment echo's semi-major axis (or the telemetry mean when the
   echo is Cartesian) and this body's mu. */
function smaForDisplay(exp,pts){try{const els=exp&&exp.initialOrbit&&exp.initialOrbit.elements;const a=numOrNull(els&&els.semiMajorAxisKm);if(a!=null)return a;}catch(e){}try{const vs=(pts||[]).map(p=>numOrNull(p.semi_major_axis_km)).filter(v=>v!=null&&v>0);if(vs.length)return vs.reduce((x,y)=>x+y,0)/vs.length;}catch(e){}return null;}
function periodText(aKm,mu){const t=keplerPeriodSecs(aKm,mu);if(t==null)return 'n/a';if(t>=172800)return (t/86400).toFixed(2)+' days';if(t>=3600)return (t/3600).toFixed(2)+' hours';if(t>=120)return (t/60).toFixed(1)+' min';return Math.round(t)+' s';}
function fmtKm(x,dec){const n=Number(x);if(!isFinite(n))return 'n/a';const d=(dec==null?1:dec);return n.toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});}
function fmtSecs(s){const t=Number(s);if(!isFinite(t)||t<0)return 'n/a';if(t>=172800)return 'DAY '+(t/86400).toFixed(2);const h=Math.floor(t/3600),m=Math.floor((t%3600)/60),ss=Math.floor(t%60);const p=n=>(n<10?'0':'')+n;return 'T+'+p(h)+':'+p(m)+':'+p(ss);}
/* P5 events (pure helpers, unit-tested): eclipse intervals and contact
   passes from lastResult.events. All values escaped at render time. */
function resultEvents(){try{const e=lastResult&&lastResult.events;if(e&&typeof e==='object')return e;}catch(x){}return null;}
function eventSummary(){ try{
  const ev=resultEvents();if(!ev)return '';
  const ecl=Array.isArray(ev.eclipses)?ev.eclipses:[],con=Array.isArray(ev.contacts)?ev.contacts:[];
  if(!ecl.length&&!con.length)return '';
  let h='<div class="section-kicker">LOCATED EVENTS</div>';
  ecl.slice(0,6).forEach(v=>{h+='<div class="result-note"><span>◐</span> Eclipse ('+escapeHtml(String(v.eclipse_type||v.type||'umbra'))+' · '+escapeHtml(String(v.occulting_body||''))+'): '+escapeHtml(fmtSecs(v.start_elapsed_secs))+' – '+escapeHtml(fmtSecs(v.stop_elapsed_secs))+' ('+escapeHtml(fmtKm(v.duration_secs,0))+' s)</div>';});
  con.slice(0,6).forEach(v=>{h+='<div class="result-note"><span>◉</span> Contact '+escapeHtml(String(v.station||''))+': '+escapeHtml(fmtSecs(v.start_elapsed_secs))+' – '+escapeHtml(fmtSecs(v.stop_elapsed_secs))+' ('+escapeHtml(fmtKm(v.duration_secs,0))+' s)</div>';});
  const n=ecl.length+con.length;if(n>12)h+='<div class="result-note">+'+(n-12)+' more events</div>';
  return h;
 }catch(e){return '';}
}
function eventMarkerFractions(){
 try{
  const ev=resultEvents();if(!ev)return [];
  const span=trajSpan();if(!(span>0))return [];
  const out=[];
  (Array.isArray(ev.eclipses)?ev.eclipses:[]).forEach(v=>{const t=+v.start_elapsed_secs;if(isFinite(t))out.push({kind:'eclipse',frac:Math.max(0,Math.min(1,t/span)),label:'Eclipse '+fmtSecs(t)});});
  (Array.isArray(ev.contacts)?ev.contacts:[]).forEach(v=>{const t=+v.start_elapsed_secs;if(isFinite(t))out.push({kind:'contact',frac:Math.max(0,Math.min(1,t/span)),label:'Contact '+String(v.station||'')+' '+fmtSecs(t)});});
  return out;
 }catch(e){return [];}
}
function renderEventMarkers(){
 try{
  const knob=document.querySelector('#timelineKnob');if(!knob)return;
  const bar=knob.parentElement;if(!bar)return;
  bar.querySelectorAll('.event-marker').forEach(m=>{try{m.remove();}catch(e){}});
  eventMarkerFractions().forEach(ev=>{
   try{
    const d=document.createElement('div');d.className='event-marker event-'+ev.kind;
    d.style.cssText='position:absolute;top:-3px;width:7px;height:7px;border-radius:50%;background:'+(ev.kind==='eclipse'?'#8fa6c8':'#58d4b0')+';left:calc('+(ev.frac*100).toFixed(2)+'% - 3px);pointer-events:none;';
    d.setAttribute('title',ev.label);bar.appendChild(d);
   }catch(e){}
  });
 }catch(e){}
}
/* P6 export menu (pure helpers): entries next to CSV for GMAT-native files.
   The result carries file contents, so downloads work offline of the server
   round-trip; the same files are served by GET /api/experiments/{id}/export/{kind}. */
function exportEntries(){
 try{
  const ex=lastResult&&lastResult.exports;
  if(!ex||typeof ex!=='object')return [];
  const out=[];
  Object.keys(ex).forEach(k=>{
   const v=ex[k];if(!v||typeof v!=='object')return;
   if(v.kind==='ephemeris'&&v.format==='CCSDS-OEM')out.push({kind:'oem',label:'CCSDS-OEM ephemeris',file:k});
   else if(v.kind==='ephemeris'&&v.format==='STK')out.push({kind:'stk',label:'STK ephemeris',file:k});
   else if(v.kind==='ephemeris'&&v.format==='SPK')out.push({kind:'spk',label:'SPK ephemeris',file:k});
   else if(v.kind==='report')out.push({kind:'report',label:'Custom report',file:k});
  });
  return out;
 }catch(e){return [];}
}
function exportMenu(){
 try{
  const entries=exportEntries();if(!entries.length)return '';
  let h='<div class="section-kicker">EXPORT GMAT FILES</div>';
  entries.forEach(e=>{h+='<button class="panel-cta" data-export="'+e.kind+'">Export '+escapeHtml(e.label)+' <span>></span></button>';});
  return h;
 }catch(e){return '';}
}
function saveDesktopExport(kind){
 try{
  const isDesktop=typeof window!=='undefined'&&(!!window.pywebview||/(?:^|[?&])orbitlab_desktop=1(?:&|$)/.test((window.location&&window.location.search)||''));
  if(!isDesktop)return false;
  const api=window.pywebview&&window.pywebview.api;
  if(!api||typeof api.save_export!=='function'){showToast('Desktop save unavailable - reopen the app');return true;}
  if(!lastJobId){showToast('Save unavailable for this sample');return true;}
  Promise.resolve(api.save_export(lastJobId,kind)).then(result=>{
   const status=result&&result.status;
   showToast(status==='saved'?'Export saved':status==='cancelled'?'Save canceled':status==='unavailable'?'Export unavailable':'Export failed');
  }).catch(()=>showToast('Export failed'));
  return true;
 }catch(e){showToast('Export failed');return true;}
}
function downloadExport(kind){
 try{
  const entries=exportEntries();
  const e=entries.filter(x=>x.kind===kind)[0];
  if(!e){showToast('No '+kind+' export for this run');return;}
  if(saveDesktopExport(kind))return;
  const finish=text=>{
   try{
    if(kind==='spk'&&typeof text==='string')text=Uint8Array.from(text,c=>c.charCodeAt(0)&255);
    const blob=new Blob([text],{type:kind==='spk'?'application/octet-stream':'text/plain;charset=utf-8'});
    const url=URL.createObjectURL(blob);const a=document.createElement('a');
    a.href=url;a.download='orbitlab-'+kind+(kind==='oem'?'.oem':kind==='stk'?'.e':kind==='spk'?'.bsp':'.txt');
    document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(url);a.remove();},500);
    showToast('Download requested');
   }catch(x){showToast('Export failed');}
  };
  if(!useMock()&&lastJobId&&typeof fetch!=='undefined'){
   fetch('api/experiments/'+encodeURIComponent(lastJobId)+'/export/'+encodeURIComponent(kind))
    .then(r=>{if(!r.ok)throw new Error('export '+r.status);return kind==='spk'?r.arrayBuffer():r.text();})
    .then(t=>finish(kind==='spk'?new Uint8Array(t):t))
    .catch(()=>{const v=(lastResult.exports||{})[e.file];finish((v&&v.content)||'');});
  }else{
   const v=(lastResult.exports||{})[e.file];finish((v&&v.content)||'');
  }
 }catch(e){showToast('Export failed');}
}
/* Body-centred fit: the origin (central body) maps to the card centre and the
   whole path fits with a margin. Returns null when nothing drawable. */
function fitOrbit(pts,W,H,margin,scene){try{
 if(!Array.isArray(pts)||!pts.length)return null;
 let maxR=0;for(const p of pts){const r=pointRadiusKm(p);if(r!=null&&r>maxR)maxR=r;}
 if(scene)maxR=MissionView.extent(pts,scene,maxR);
 if(!(maxR>0))return null;
 const m=(margin==null?16:margin);
 const scale=Math.min((W-2*m)/(2*maxR),(H-2*m)/(2*maxR));
 const line=[];
 for(const p of pts){const x=+p.x_km,y=+p.y_km;if(!isFinite(x)||!isFinite(y))continue;line.push([W/2+x*scale,H/2-y*scale]);}
 if(!line.length)return null;
 return {cx:W/2,cy:H/2,scale:scale,line:line,maxR:maxR};
}catch(e){return null;}}
function trajectoryStats(pts,bodyRadiusKm){
 const out={n:0,minAlt:null,maxAlt:null,finalAlt:null,minSpeed:null,maxSpeed:null,finalSpeed:null,spanSecs:null};
 try{
  if(!Array.isArray(pts)||!pts.length)return out;
  out.n=pts.length;
  let mnA=Infinity,mxA=-Infinity,mnS=Infinity,mxS=-Infinity,mnt=Infinity,mxt=-Infinity;
  for(const p of pts){
   const a=pointAltKm(p,bodyRadiusKm);if(a!=null){if(a<mnA)mnA=a;if(a>mxA)mxA=a;}
   const v=pointSpeedKms(p);if(v!=null){if(v<mnS)mnS=v;if(v>mxS)mxS=v;}
   const t=+p.elapsed_secs;if(isFinite(t)){if(t<mnt)mnt=t;if(t>mxt)mxt=t;}
  }
  if(isFinite(mnA)){out.minAlt=mnA;out.maxAlt=mxA;}
  if(isFinite(mnS)){out.minSpeed=mnS;out.maxSpeed=mxS;}
  if(isFinite(mnt))out.spanSecs=Math.max(0,mxt-mnt);
  const lp=pts[pts.length-1];
  out.finalAlt=pointAltKm(lp,bodyRadiusKm);
  out.finalSpeed=pointSpeedKms(lp);
 }catch(e){}
 return out;
}
/* Eccentricity from apoapsis/periapsis ALTITUDES: e=(ra-rp)/(ra+rp) with
   ra/rp the radii (altitude + body radius). Null when inputs are missing. */
function apoapsisEccentricity(maxAltKm,minAltKm,bodyRadiusKm){try{
 var ma=+maxAltKm,mi=+minAltKm,R=+bodyRadiusKm;
 if(!isFinite(ma)||!isFinite(mi)||!(R>0))return null;
 var ra=ma+R,rp=mi+R;
 if(!(ra+rp>0)||ra<0||rp<0)return null;
 var e=(ra-rp)/(ra+rp);
 return (isFinite(e)&&e>=0)?e:null;
}catch(e){return null;}}
/* Mean inclination from samples: angle between (r x v) and the Z axis.
   Null when no sample has a finite position and velocity. */
function telemetryInclinationDeg(pts){try{
 if(!Array.isArray(pts)||!pts.length)return null;
 var s=0,n=0;
 for(var k=0;k<pts.length;k++){
  var p=pts[k];
  var rx=+p.x_km,ry=+p.y_km,rz=+p.z_km,vx=+p.vx_km_s,vy=+p.vy_km_s,vz=+p.vz_km_s;
  if(!isFinite(rx)||!isFinite(ry)||!isFinite(rz)||!isFinite(vx)||!isFinite(vy)||!isFinite(vz))continue;
  var hx=ry*vz-rz*vy,hy=rz*vx-rx*vz,hz=rx*vy-ry*vx;
  var h=Math.sqrt(hx*hx+hy*hy+hz*hz);
  if(!(h>0))continue;
  var c=hz/h;if(c>1)c=1;if(c<-1)c=-1;
  s+=Math.acos(c)*180/Math.PI;n++;
 }
 if(!n)return null;
 return s/n;
}catch(e){return null;}}
/* ---- End of pure helpers. Everything below touches the DOM. ---- */
const tabs = ['Chat','Understanding','Results','Graph','Physics','Details'];
const panel = document.querySelector('#panelContent');
const composer = document.querySelector('#chatComposer');
const promptInput = document.querySelector('#promptInput');
const toast = document.querySelector('#toast');
let simDay = 0, running = false, speed = 0.5, completed = false, lastScenario = null;
const SPEED_PRESETS = [0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20];
const DEFAULT_SPEED = 0.5, MIN_CUSTOM_SPEED = 0.01, MAX_CUSTOM_SPEED = 100, SPEED_STORE_KEY = 'orbitlab.speed';
let toastTimer;

/* Live backend wiring (same pattern as orbitlab-live.js). Mock mode keeps the
   original sample content exactly: no network calls when the adapter reports
   mock mode (?mock=1) or when the adapter script is absent. */
function useMock(){try{if(typeof globalThis!=='undefined'&&globalThis.OrbitLabAdapter&&globalThis.OrbitLabAdapter.isMockMode)return globalThis.OrbitLabAdapter.isMockMode();}catch(e){}return true;}
const BACKEND_STAGES=['extract','interpret','verify','validate','compile','simulate','parse','explain'];
let lastResult=null,lastError=null,runEvents=[],runActive=false,runFinished=false,runSlow=false,
lastRunMeta=null, /* {origin:'live'|'cache'|'sample'|'mock',elapsedSecs,jobId} for the provenance caption */
activeTab='Chat',runTimer=null,lastJobId=null,lastScript=null,openGmatOn=false,lastPrompt='';
/* Chat history for the session: one entry per sent prompt, newest last.
   {prompt, result, error, events, finished}. Entries keep their own outcome so
   earlier runs stay visible under their own user bubble. */
let chatLog=[];
function chatUserBubble(entry,idx){
  const fresh=!entry.bubbleRendered;
  entry.bubbleRendered=true;
  return '<div class="chat-user"><div class="chat-user-column"><div class="chat-user-bubble'+(fresh?' chat-user-new':'')+'"><div class="chat-user-text">'+escapeHtml(String(entry.prompt==null?'':entry.prompt))+'</div></div><button class="chat-echo-edit" data-echo-edit="'+idx+'">Edit and resend</button></div></div>';
}
function transferResultIssue(res){try{return !!(res&&Array.isArray(res.transferAssessments)&&res.transferAssessments.some(a=>a&&a.status!=='within_reference_tolerance'));}catch(e){return false;}}
function transferResultTitle(res){return transferResultIssue(res)?'Simulation complete - transfer target needs review':'Run complete';}
function chatWarnNotes(res){
  try{
    const all=Array.isArray(res&&res.warnings)?res.warnings:[];
    const human=all.filter(w=>typeof w==='string'&&w.trim()&&!/(_hint_parsed|^interpreter_name_overridden|^force_model_normalized|carried .* forward)/i.test(w));
    if(!human.length)return '';
    const shown=human.slice(0,3).map(w=>'<div class="result-note"><span>!</span> '+escapeHtml(w)+'</div>').join('');
    return shown+(human.length>3?'<div class="result-note">+'+(human.length-3)+' more warnings in Results</div>':'');
  }catch(e){return '';}
}
/* Sweep summary for the Latest-run card and the chat bubble: a sweep
   result carries no telemetry, so name the outcome instead of showing
   n/a everywhere. Null when this is not a telemetry-less sweep. */
function sweepSummary(){
  try{
    const sw=lastResult&&lastResult.sweepCompare;
    if(!sw||!Array.isArray(sw.rows)||!sw.rows.length)return null;
    if(trajPts().length>0)return null;
    const rows=sw.rows;
    const ok=rows.filter(r=>r&&r.status==='success').length;
    const vals=rows.map(r=>String(r.value)).join(' / ');
    const unit=(sw.unit||'').trim();
    const param=sw.parameter||'parameter';
    const failed=rows.filter(r=>r&&r.status!=='success');
    let head='Sweep finished: '+ok+' of '+rows.length+' cases succeeded';
    if(failed.length){
      const why=String(failed[0].error||failed[0].reason||'no reason given');
      head+=' ('+failed.length+' failed: '+why+')';
    }
    head+='. '+param+' '+vals+(unit?' '+unit:'')+'.';
    return {head:head,detail:'See Results > Parameter sweep.',ok:ok,total:rows.length};
  }catch(e){return null;}
}
function isCurrentFlyby(result){return chatLog.at(-1)?.result===result;}
function runSourceNote(result){
  if(!result)return '';
  let source='';
  if(result.interpretationRoute==='local_preset'||result.flyby||result.transfer)
    source='Reviewed local flyby preset · GMAT · No AI request used';
  else if(result.mode==='hosted') source='Hosted AI interpretation · Local GMAT';
  else if(result.mode==='demo'||result.beta) source='Local GMAT · No AI request used';
  if(result.fromHistory) source='Saved answer · No new AI request used';
  return source?'<div class="result-note" data-run-source>'+source+'</div>':'';
}
function chatOutcomeBody(){
  if(lastError && ['unsupported_setup','gmat_unverified'].includes(lastError.code))
    return '<div class="chat-result"><strong>'+(lastError.stage==='setup'?'Check the setup':'Simulation unavailable')+'</strong> '+escapeHtml(lastError.message)+'</div>';
  if(lastResult?.beta) return '<div class="chat-result" data-coast="true"><strong>'+escapeHtml(lastResult.beta.title)+'</strong><br>'+escapeHtml(lastResult.beta.details)+(MissionView.describe(lastResult)&&isCurrentFlyby(lastResult)?'<button class="page-button" data-closest>Show closest approach</button>':'')+'</div>';
  let h='';
  const swSum=sweepSummary();
  if(swSum){h+='<div class="chat-result"><strong>'+escapeHtml(swSum.head)+'</strong> '+escapeHtml(swSum.detail)+'</div>';}
  else if(lastResult){const els=expEls();const pts=trajPts();const sp=meanSpeed(pts);const span=teleSpan(pts);const bR=(bodyInfo(runBodyName())||{}).radiusKm;const pst=trajectoryStats(pts,bR);const ePost=null;const aPost=smaForDisplay(lastResult.experiment,pts);const hasTele=pts.length>0&&aPost!=null;const aShow=hasTele?aPost:els.semiMajorAxisKm;const eShow=hasTele?(ePost!=null?Math.round(ePost*10000)/10000:els.eccentricity):els.eccentricity;const fixed=isFixedFrame();const spI=fixed?meanInertialSpeed(pts):null;h+='<div class="chat-result"><strong>'+escapeHtml(transferResultTitle(lastResult))+'</strong> '+escapeHtml(((lastResult.experiment&&lastResult.experiment.centralBody)||'Orbit')+' orbit'+(aShow!=null?', a '+fmt1(aShow)+' km':'')+(eShow!=null?', initial e '+eShow:'')+(hasTele?'':' (initial orbit)'))+'.<div class="result-chips"><span>'+escapeHtml(speedChipText(sp,spI,fixed))+'</span><span>'+(span===null?'n/a':Math.round(span)+' s telemetry')+'</span></div>'+chatWarnNotes(lastResult)+'</div>';}
  else if(lastError){
    const errCode=lastError.code||'',errStage=lastError.stage||'';
    if(isClarErr(lastError)){const m=(Array.isArray(lastError.details&&lastError.details.missing)?lastError.details.missing:[]);let ask='To run this I still need: '+humanMissingList(m)+'. '+(m.length===1?'Add it':'Add them')+' to your message and send it again.';if(m.indexOf('deltaV')>=0)ask+=' Burns defined by a target altitude aren\'t supported yet.';h+='<div class="chat-result">'+escapeHtml(ask)+'</div>'+massDefaultCta(m);}
    else if(errCode==='extractor_unavailable'){h+='<div class="chat-result"><strong>The mission reader is unavailable right now.</strong> '+escapeHtml('I could not read your mission description, so nothing ran. Please try again in a minute \u2014 and make sure your message says which body it orbits, the spacecraft mass, and how long to run it.')+'</div>';}
    else if(errStage==='verify'||errCode==='interpreter_mismatch'){var _vm="the AI's answer was checked and did not match what you asked, so the run was stopped.";try{var _vx=lastError&&(lastError.explanation||(lastError.details&&lastError.details.explanation));if(typeof _vx==='string'&&_vx.trim())_vm+=' '+_vx.trim();}catch(_ve){}h+='<div class="chat-result"><strong>Run stopped:</strong> '+escapeHtml(_vm)+'</div>';}
    else if(errStage==='validate'){if(errCode==='schema_error'){h+='<div class="chat-result">'+escapeHtml("The AI's answer didn't fit the mission format, so the run was stopped. Please rephrase and try again.")+'</div>';}else{h+='<div class="chat-result"><strong>Run stopped by the physics check.</strong> '+escapeHtml(lastError.message||'The run failed validation.')+'</div>';}}
    else if(errCode==='internal_error'){h+='<div class="chat-result"><strong>Something went wrong.</strong> '+escapeHtml(lastError.message||'Please try again or rephrase the request.')+'</div>';}
    else{const ex=errExplanation(lastError);h+='<div class="chat-result"><strong>Run failed at '+escapeHtml(errStage||'unknown')+'</strong> '+escapeHtml(lastError.message||'The run did not finish.')+(ex?'<div class="result-note">'+escapeHtml(ex)+'</div>':'<div class="result-note">The run did not finish and the backend did not give a reason. Please try again.</div>');}
  }
  else if(runActive){h+='<div class="result-note">Contacting the backend and streaming stage events.</div>';}
  return h;
}
function chatEntryBody(entry,isLive){
  if(entry.finished&&!entry.result&&!entry.error)return '';
  const keepR=lastResult,keepE=lastError,keepEv=runEvents;
  lastResult=entry.result;lastError=entry.error;runEvents=entry.events||[];
  let h='';
  try{
    if(entry.result||entry.error)h+=runSourceNote(entry.result)+chatOutcomeBody();
    else if(isLive){h+=stageCard();h+='<div class="result-note">Contacting the backend and streaming stage events.</div>';}
    else h+=stageCard();
  }finally{lastResult=keepR;lastError=keepE;runEvents=keepEv;}
  return h;
}
function fillInputFromEntry(idx){
  try{
    const entry=chatLog[+idx];
    if(!entry)return false;
    const pi=document.querySelector('#promptInput');
    if(!pi)return false;
    pi.value=String(entry.prompt==null?'':entry.prompt);if(window.NaturalUnits?.active())pi.value=window.NaturalUnits.text(pi.value,true);
    try{pi.focus();}catch(e){}
    try{const L=pi.value.length;if(pi.setSelectionRange)pi.setSelectionRange(L,L);}catch(e){}
    return true;
  }catch(e){return false;}
}
/* Live trajectory replay state (real runs only). */
let animT=0,animPlaying=false,runFit=null,runBodyR=null,runStats=null,curAlt=null,curSpeed=null;function trajSpan(){try{if(runStats&&runStats.spanSecs!=null)return runStats.spanSecs;}catch(e){}const s=teleSpan(trajPts());return (s==null?0:s);}
/* Replay pacing: the ticker below reveals about 200 samples per second of wall time at 1x. */
const REPLAY_TICK_MS=100,REPLAY_FULL_RUN_SECONDS_AT_1X=60;
/* Progress per tick: speed/60 of the whole run per second, independent of sample count. */
function replayAdvance(spanSecs,speed){try{const span=+spanSecs;if(!(span>0))return 0;const sp=+speed;if(!(sp>0))return 0;return span*sp*(REPLAY_TICK_MS/1000)/REPLAY_FULL_RUN_SECONDS_AT_1X;}catch(e){return 0;}}
function clampSpeed(v){try{const n=Number(v);if(!isFinite(n)||n<MIN_CUSTOM_SPEED||n>MAX_CUSTOM_SPEED)return null;return n;}catch(e){return null;}}
function loadStoredSpeed(){try{if(typeof localStorage!=='undefined'&&localStorage){const n=clampSpeed(localStorage.getItem(SPEED_STORE_KEY));if(n!=null)return n;}}catch(e){}return null;}
function storeSpeed(v){try{if(typeof localStorage!=='undefined'&&localStorage)localStorage.setItem(SPEED_STORE_KEY,String(v));}catch(e){}}
function formatSimRate(spanSecs,spd){try{const span=+spanSecs,sp=+spd;if(!(span>0)||!(sp>0))return '';const per=span/REPLAY_FULL_RUN_SECONDS_AT_1X*sp;if(!(per>0))return '';if(window.NaturalUnits?.active())return '= '+window.NaturalUnits.scientific(per)+' eV⁰ (simulated / real time)';var v,u;if(per<60){v=per<10?per.toFixed(1):String(Math.round(per));u='s';}else if(per<3600){const m=per/60;v=m<10?m.toFixed(1):String(Math.round(m));u='min';}else if(per<86400){const h=per/3600;v=h<10?h.toFixed(1):String(Math.round(h));u='h';}else{const d=per/86400;v=d<10?d.toFixed(1):String(Math.round(d));u='d';}return '= '+v+' '+u+' of simulation per second';}catch(e){return '';}}
function syncSpeedUI(){try{const sel=document.querySelector('#speedSelect'),inp=document.querySelector('#speedCustom');if(sel){const known=SPEED_PRESETS.indexOf(speed)>=0;sel.value=known?String(speed):'custom';}if(inp){inp.value=String(speed);try{inp.hidden=!(document.querySelector('#speedSelect')&&(document.querySelector('#speedSelect').value==='custom'));}catch(e){inp.hidden=true;}}updateSpeedReadout();}catch(e){}}
function updateSpeedReadout(){try{const ro=document.querySelector('#speedReadout');if(!ro)return;ro.textContent=formatSimRate(typeof trajSpan==='function'?trajSpan():0,speed);}catch(e){}}
function applySpeed(v){try{const n=clampSpeed(v);const sel=document.querySelector('#speedSelect'),inp=document.querySelector('#speedCustom');if(n==null){try{if(inp)inp.value=String(speed);}catch(e){}try{syncSpeedUI();}catch(e){}return false;}speed=n;storeSpeed(n);try{syncSpeedUI();}catch(e){}return true;}catch(e){return false;}}
function applyCustomSpeed(){try{const inp=document.querySelector('#speedCustom');if(!inp)return false;const n=clampSpeed(inp.value);if(n==null){try{inp.value=String(speed);}catch(e){}try{syncSpeedUI();}catch(e){}try{showToast('Speed must be between 0.01 and 100');}catch(e){}return false;}return applySpeed(n);}catch(e){return false;}}
function initSpeedControl(){try{const stored=loadStoredSpeed();if(stored!=null)speed=stored;const sel=document.querySelector('#speedSelect');if(sel){try{sel.addEventListener('change',function(){try{if(sel.value==='custom'){const inp=document.querySelector('#speedCustom');if(inp){inp.hidden=false;try{inp.focus();inp.select();}catch(e){}}updateSpeedReadout();}else applySpeed(sel.value);}catch(e){}});}catch(e){}}const inp=document.querySelector('#speedCustom');if(inp){const go=function(){try{applyCustomSpeed();}catch(e){}};try{inp.addEventListener('change',go);}catch(e){}try{inp.addEventListener('keydown',function(ev){try{if(ev&&(ev.key==='Enter'||ev.keyCode===13)){ev.preventDefault();go();}}catch(e){}});}catch(e){}}try{syncSpeedUI();}catch(e){}}catch(e){}}
/* 3D view state. The 2D/3D toggle only flips the view-3d class; view3dOn
   mirrors it so playback code can drive the 3D scene. */
let view3d=null,view3dOn=false,missionScene=null;
function is3D(){try{const v=document.querySelector('#orbitVisual');return !!(v&&v.classList&&v.classList.contains('view-3d'));}catch(e){return view3dOn;}}
/* Provenance caption under the Orbital view: which kind of result this is. */
function metaFromResult(res){try{if(!res||typeof res!=='object')return {origin:'sample',elapsedSecs:null,jobId:null};if(res.mock)return {origin:'sample',elapsedSecs:null,jobId:null};if(res.fromHistory)return {origin:'history',elapsedSecs:null,jobId:null};if(res.fromCache)return {origin:'cache',elapsedSecs:(isFinite(+res.elapsedSeconds)?+res.elapsedSeconds:null),jobId:(res.jobId||null)};return {origin:'live',elapsedSecs:(isFinite(+res.elapsedSeconds)?+res.elapsedSeconds:null),jobId:(res.jobId||null)};}catch(e){return {origin:'sample',elapsedSecs:null,jobId:null};}}
function provenanceText(){try{const m=lastRunMeta||{};if(m.origin==='history')return 'Saved history (no new simulation or AI request)';if(lastResult?.mode==='demo')return 'Demo result';if(m.origin==='mock'||m.origin==='sample')return 'Sample data (not a run)';if(m.origin==='cache')return 'Result from cache (same input as an earlier run)';if(m.origin==='live')return 'Live GMAT run'+((m.elapsedSecs==null)?'':' - '+Number(m.elapsedSecs).toFixed(1)+' s');return 'Sample data (not a run)';}catch(e){return 'Sample data (not a run)';}}
function ensureProvenanceCaption(){try{let el=null;try{el=document.querySelector('#runProvenance');if(!el||!el.getAttribute||el.getAttribute('id')!=='runProvenance')el=null;}catch(e){el=null;}if(!el){el=document.createElement('div');el.id='runProvenance';el.style.cssText='font:400 10px sans-serif;color:#8fa6c8;margin:6px 2px 0;text-align:left;';}const vis=visEl();if(vis){const vp=vis.parentElement||vis.parentNode;const ep=el.parentElement||el.parentNode;if(vp&&ep!==vp){try{if(vis.after)vis.after(el);else vp.appendChild(el);}catch(e){try{vp.appendChild(el);}catch(ee){}}}}return el;}catch(e){return null;}}
function updateProvenanceCaption(){try{const el=ensureProvenanceCaption();if(!el)return;el.textContent=provenanceText();el.style.display='';}catch(e){}}
/* Ground track (Graph tab, Earth runs only). Canvas is drawn after the tab
   HTML lands in the panel; without telemetry the tab keeps its message. */
function paintGroundTrack(){
 try{
  const cv=document.querySelector('#groundTrack');
  if(!cv||!lastResult||typeof GroundTrack==='undefined')return;
  const body=runBodyName();
  if(body!=='Earth')return;
  const exp=lastResult.experiment||{};
  let jd0=GroundTrack.parseGmatEpoch(exp&&exp.epoch&&exp.epoch.value);
  if(jd0==null)jd0=GroundTrack.parseGmatEpoch(DEFAULT_EPOCH_STR);
  if(jd0==null)return;
  const pts=trajPts();
  if(!pts.length)return;
  const idx=GroundTrack.decimateIndices(pts.length,3000);
  const lats=[],lons=[];
  for(const k of idx){
   const p=pts[k];
   const ll=GroundTrack.eciToLatLon(+p.x_km,+p.y_km,+p.z_km,jd0+(+p.elapsed_secs||0)/86400);
   if(!ll)continue;
   lats.push(ll.lat);lons.push(ll.lon);
  }
  GroundTrack.drawGroundTrack(cv,lats,lons,{imageUrl:'assets/textures/earth.jpg'});
 }catch(e){}
}
function ensureView3D(){
 try{
  if(!lastResult||!trajPts().length)return Promise.resolve(null);
  if(typeof createView3D!=='function')return Promise.resolve(null);
  if(!view3d){
   try{view3d=createView3D(document.querySelector('#orbitVisual'),{
     pause(){animPlaying=false;syncPlayBtn();},
     clock:epochTextAt,closest:showEncounter,markerOnly:true
   });}catch(e){view3d=null;return Promise.resolve(null);}
  }
  try{view3d.setResult(trajPts(),runBodyName(),missionScene);}catch(e){}
  try{const svg=document.querySelector('#runOrbit');if(svg)svg.style.display='none';}catch(e){}
  const h=view3d;
  return Promise.resolve(h&&h.ready?h.ready:null).then(function(){return h;}).catch(function(){return h;});
 }catch(e){return Promise.resolve(null);}
}
function showView3D(){
 ensureView3D().then(function(h){
  try{
   if(!is3D())return;
   if(!h||!document.querySelector('#view3dCanvas')){
     document.querySelector('.view-toggle [data-view="2D"]')?.click();
     showToast('3D unavailable. Showing the 2D trajectory.');return;
   }
   const c=document.querySelector('#view3dCanvas');if(c)c.style.display='';
   try{const box=document.querySelector('#view3dUI');if(box)box.style.display='';}catch(e){}
   const svg=document.querySelector('#runOrbit');if(svg)svg.style.display='none';
   driveView3D();
  }catch(e){}
 });
}
function showEncounter(){
 if(!Number.isFinite(missionScene?.at))return;
 animPlaying=false;animT=missionScene.at;
 syncPlayBtn();drawCraft();updateTelemetry();
 if(is3D())view3d?.encounter();
}
function hideView3D(){
 view3d?.overview();
 try{const c=document.querySelector('#view3dCanvas');if(c)c.style.display='none';}catch(e){}
 try{const box=document.querySelector('#view3dUI');if(box)box.style.display='none';}catch(e){}
 try{const svg=document.querySelector('#runOrbit');if(svg)svg.style.display='';}catch(e){}
}
function driveView3D(){
 try{
  if(!view3d||!is3D())return;
  const span=trajSpan();
  view3d.setProgress(span>0?(Math.max(0,Math.min(span,animT))/span):0);
  try{view3d.setFrameName(frameName());}catch(e2f){}
 }catch(e){}
}
function fmt1(x){const n=Number(x);return isFinite(n)?n.toFixed(1):'n/a';}
function trajPts(){try{const ps=lastResult&&lastResult.trajectory&&lastResult.trajectory.points;return Array.isArray(ps)?ps:[];}catch(e){return[];}}
function meanSpeed(pts){const v=pts.map(p=>{const vx=+p.vx_km_s||0,vy=+p.vy_km_s||0,vz=+p.vz_km_s||0;return Math.sqrt(vx*vx+vy*vy+vz*vz);}).filter(Number.isFinite);if(!v.length)return null;return v.reduce((a,b)=>a+b,0)/v.length;}
/* Earth rotation rate: in an Earth-fixed frame the telemetry velocity is
   relative to the rotating Earth; inertial speed adds omega x r. */
var EARTH_OMEGA_RAD_S=7.2921159e-5;
function isFixedFrame(){try{return /fixed/i.test(String(frameName()||''));}catch(e){return false;}}
function inertialSpeedPt(p){try{const x=+p.x_km||0,y=+p.y_km||0,vx=+p.vx_km_s||0,vy=+p.vy_km_s||0,vz=+p.vz_km_s||0;const ox=-EARTH_OMEGA_RAD_S*y,oy=EARTH_OMEGA_RAD_S*x;const ix=vx+ox,iy=vy+oy;return Math.sqrt(ix*ix+iy*iy+vz*vz);}catch(e){return null;}}
function meanInertialSpeed(pts){const v=pts.map(inertialSpeedPt).filter(x=>typeof x==='number'&&isFinite(x));if(!v.length)return null;return v.reduce((a,b)=>a+b,0)/v.length;}
/* Headline speed text: rotating-frame value labeled, inertial alongside. */
function speedChipText(sp,spInertial,fixed){
  if(sp===null||sp===undefined)return 'n/a';
  if(!fixed)return fmt1(sp)+' km/s';
  return fmt1(sp)+' km/s (relative to rotating Earth'+(spInertial===null||spInertial===undefined?'':'; '+fmt1(spInertial)+' inertial')+')';
}
function meanRadiusKm(pts){const r=pts.map(p=>Math.sqrt(Math.pow(+p.x_km||0,2)+Math.pow(+p.y_km||0,2)+Math.pow(+p.z_km||0,2))).filter(x=>x>0&&isFinite(x));if(!r.length)return null;return r.reduce((a,b)=>a+b,0)/r.length;}
function teleSpan(pts){if(!pts.length)return null;let mn=Infinity,mx=-Infinity;pts.forEach(p=>{const e=+p.elapsed_secs;if(isFinite(e)){if(e<mn)mn=e;if(e>mx)mx=e;}});if(!isFinite(mn))return null;return mx-mn;}
function expEls(){try{return (lastResult.experiment.initialOrbit&&lastResult.experiment.initialOrbit.elements)||{};}catch(e){return{};}}
function stageStates(){const s={};BACKEND_STAGES.forEach(k=>{s[k]='pending';});(runEvents||[]).forEach(ev=>{if(!ev||!ev.stage||BACKEND_STAGES.indexOf(ev.stage)<0)return;if(ev.type==='stage_started')s[ev.stage]='active';else if(ev.type==='stage_completed')s[ev.stage]='done';else if(ev.type==='stage_failed')s[ev.stage]='fail';});return s;}
function isClarErr(e){return !!(e&&(e.code==='needs_clarification'||(e.details&&e.details.missing)));}
function errExplanation(e){if(!e)return null;if(e.details&&e.details.explanation)return e.details.explanation;if(e.explanation)return e.explanation;return null;}
function stopUnitText(t){try{const s=String(t||'');if(/hour/i.test(s))return 'hours';if(/day/i.test(s))return 'days';if(/second/i.test(s))return 'seconds';if(/orbit/i.test(s))return 'orbits';if(/period/i.test(s))return 'periods';return '';}catch(e){return '';}}
function stageCard(){const st=stageStates();const done=BACKEND_STAGES.filter(k=>st[k]==='done').length;const cur=BACKEND_STAGES.find(k=>st[k]==='active'||st[k]==='fail');let h='<div class="chat-result"><strong>'+(runFinished?'Run finished':'Running: step '+done+' of '+BACKEND_STAGES.length+(cur?' - '+cur:''))+'</strong><div class="result-chips">'+BACKEND_STAGES.map(k=>'<span data-state="'+st[k]+'">'+k+(st[k]==='done'?' [ok]':st[k]==='fail'?' [fail]':st[k]==='active'?' [...]':'')+'</span>').join('')+'</div>';h+='<div class="stage-track'+(!runFinished?' running':'')+'" role="progressbar" aria-label="Completed stages" aria-valuemin="0" aria-valuemax="'+BACKEND_STAGES.length+'" aria-valuenow="'+done+'"><div class="stage-fill" style="width:'+(done/BACKEND_STAGES.length*100)+'%"><span class="stage-highlight"></span></div></div>' ;if(runSlow&&!runFinished)h+='<div class="result-note">Still simulating - this can take a few minutes.</div>';return h+'</div>';}
function setBusy(on){
 const badge=document.querySelector('#runBadge');
 if(on&&badge){
   if(running)setRunning(false);
   if(activeTab==='Chat')renderTab('Chat');
   const previous=document.querySelector('#runProvenance');
   if(previous)previous.textContent='Previous result · new request pending';
   badge.dataset.stale='true';
   badge.textContent=(document.querySelector('#venusStudy')?'Sample':'Previous view')+' · request pending';
 }
 if(!on&&badge&&badge.dataset.stale){
   delete badge.dataset.stale;
   badge.textContent=document.querySelector('#venusStudy')?'SAMPLE':'No new trajectory';
 }
 const inp=document.querySelector('#promptInput');const btn=document.querySelector('#chatForm .send-btn');[inp,btn,...document.querySelectorAll('.mission-examples button')].forEach(el=>{if(el){try{el.disabled=!!on;}catch(e){}}});}
function setLiveStatus(text){const el=document.querySelector('.live-status');if(el)el.innerHTML='<i></i> '+escapeHtml(text);}
function updateDemoBadge(show){try{let bar=null;try{bar=document.querySelector('.topbar .top-actions')||document.querySelector('.topbar');}catch(e){}if(!bar)return;let has=false;try{has=document.querySelectorAll('#demoBadge').length>0;}catch(e){}if(show){if(!has){const b=document.createElement('span');b.id='demoBadge';b.className='result-badge';b.textContent='DEMO MODE';let ls=null;try{ls=bar.querySelector('.live-status');}catch(e){}if(ls&&ls.after)ls.after(b);else bar.appendChild(b);}}else if(has){try{const olds=document.querySelectorAll('#demoBadge');for(let i=0;i<olds.length;i++){if(olds[i]&&olds[i].remove)olds[i].remove();}}catch(e){}}}catch(e){}}
function openInGmat(){
 try{
  if(!lastJobId){showToast('No run to open yet.');return Promise.resolve(null);}
  if(typeof fetch==='undefined'){showToast('Cannot reach the server.');return Promise.resolve(null);}
  return fetch('/api/experiments/'+encodeURIComponent(lastJobId)+'/open-in-gmat',{method:'POST'}).then(async r=>{
   let body=null;try{body=await r.json();}catch(e){}
   if(r.ok&&body&&body.status==='started'){showToast('GMAT is opening…');return true;}
   const msg=(body&&(body.detail||body.message))||('Request failed ('+r.status+')');
   showToast(String(msg));
   return false;
  }).catch(function(){showToast('Cannot reach the server.');return null;});
 }catch(e){return Promise.resolve(null);}
}
function loadScript(jobId){
 try{
  if(!jobId)return Promise.resolve(null);
  if(lastScript&&lastScript.jobId===jobId)return Promise.resolve(lastScript.text!=null?lastScript.text:null);
  if(typeof fetch==='undefined')return Promise.resolve(null);
  return fetch('/api/experiments/'+encodeURIComponent(jobId)+'/script').then(r=>{
    if(!r.ok)throw new Error('script '+r.status);
    return r.text();
  }).then(t=>{
    lastScript={jobId:jobId,text:t};
    try{if(activeTab==='Details')renderTab('Details');}catch(e){}
    return t;
  }).catch(err=>{
    lastScript={jobId:jobId,text:null};
    try{if(activeTab==='Details')renderTab('Details');}catch(e){}
    return null;
  });
 }catch(e){return Promise.resolve(null);}
}
function fallbackCopy(text){
 try{
  const ta=document.createElement('textarea');
  ta.value=String(text);ta.setAttribute('readonly','');
  ta.style.cssText='position:fixed;opacity:0;';
  document.body.appendChild(ta);ta.select();
  try{document.execCommand('copy');showToast('Copied to clipboard');}
  catch(e){showToast('Copy failed — select the text manually.');}
  ta.remove();
 }catch(e){try{showToast('Copy failed — select the text manually.');}catch(e2){}}
}
function copyToClipboard(text){
 try{
  if(typeof navigator!=='undefined'&&navigator.clipboard&&navigator.clipboard.writeText){
   return navigator.clipboard.writeText(String(text)).then(function(){showToast('Copied to clipboard');}).catch(function(){fallbackCopy(text);});
  }
 }catch(e){}
 fallbackCopy(text);
 return Promise.resolve();
}
function handleCopyClick(e){
 try{
  const b=e&&e.target&&e.target.closest?e.target.closest('[data-copy]'):null;
  if(!b)return false;
  const kind=b.getAttribute('data-copy');
  let txt=null;
  if(kind==='experiment'&&lastResult&&lastResult.experiment)txt=JSON.stringify(lastResult.experiment,null,2);
  else if(kind==='script'&&lastScript&&lastScript.text!=null)txt=lastScript.text;
  if(txt==null){showToast('Nothing to copy yet.');return true;}
  copyToClipboard(txt);
  return true;
 }catch(err){return false;}
}
/* Top-bar Export menu: CSV (telemetry, always after a run) plus the
   GMAT ephemeris formats the run produced. Missing formats stay visible
   but disabled, with a hint on how to enable them. */
function refreshExportState(){const has=trajPts().length>0;const tip=has?'Download run telemetry as CSV':'Run a scenario first - no telemetry yet';const top=document.querySelector('#exportBtn');if(top){try{top.disabled=!has;}catch(e){}top.setAttribute('title',tip);}const re=document.querySelector('#resultsExport');if(re){try{re.disabled=!has;}catch(e){}re.setAttribute('title',tip);}try{toggleTopExportMenu(false);}catch(e){}}
function topExportMenu(){
 try{
  const hasTele=trajPts().length>0;
  const kinds={};
  exportEntries().forEach(e=>{kinds[e.kind]=e;});
  const item=(kind,label,hint)=>{
   const ok=kind==='csv'?hasTele:!!kinds[kind];
   return '<button class="export-item'+(ok?'':' is-disabled')+'" data-export-kind="'+kind+'"'+(ok?'':' disabled title="'+escapeHtml(hint)+'"')+'>'+escapeHtml(label)+'</button>';
  };
  let h='';
  h+=item('csv','Telemetry CSV (.csv)','Run a scenario first - no telemetry yet');
  h+=item('oem','CCSDS-OEM ephemeris (.oem)',"Add 'export an ephemeris in CCSDS-OEM format' to the request");
  h+=item('stk','STK ephemeris (.e)',"Add 'export an ephemeris in STK format' to the request");
  h+=item('spk','SPK ephemeris (.bsp)',"Add 'export an ephemeris in SPK format' to the request");
  return h;
 }catch(e){return '';}
}
function toggleTopExportMenu(force){
  const m=document.querySelector('#exportMenu');if(!m)return;
  const show=typeof force==='boolean'?force:!!m.hidden;
  if(show){m.innerHTML=topExportMenu();m.hidden=false;const b=document.querySelector('#exportBtn');if(b)b.setAttribute('aria-expanded','true');}
  else{m.hidden=true;const b=document.querySelector('#exportBtn');if(b)b.setAttribute('aria-expanded','false');}
}

function showToast(message){toast.textContent=message;toast.classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>toast.classList.remove('show'),2400)}
function renderTime(){
  const value=`DAY ${simDay.toFixed(2)}`;
  document.querySelector('#simTime').textContent=value;
  const progress=Math.min(simDay/224.7,1)*100;document.querySelector('#timelineFill').style.width=`${Math.max(progress,2)}%`;document.querySelector('#timelineKnob').style.left=`${Math.max(progress,2)}%`;
  window.venusSample?.update(simDay);
  const angle=(simDay/224.7)*360;document.querySelector('#venusPlanet').style.transform=`translate(-50%,-50%) rotate(${angle}deg) translateX(130px)`;
}
function setRunning(value){running=value;document.querySelector('#runText').textContent=value?'RUNNING':'PAUSED';document.querySelector('#runIndicator').parentElement.classList.toggle('running',value);document.querySelector('#venusPlanet').classList.toggle('playing',value);document.querySelector('#playBtn').textContent=value?'Ⅱ':'▶';document.querySelector('#playBtn').setAttribute('aria-label',value?'Pause simulation':'Play simulation')}
function completeObjective(){}
setInterval(()=>{if(running){simDay+=speed*0.12;if(simDay>=224.7){simDay=0;completeObjective()}renderTime();}if(animPlaying&&lastResult){const span=trajSpan();if(span>0){animT+=replayAdvance(span,speed);if(animT>=span){animT=span;animPlaying=false;syncPlayBtn();}drawCraft();updateTelemetry();}}},REPLAY_TICK_MS);

const content={
 Physics:`<div class="section-kicker">THE PHYSICS</div><h3 class="physics-title">A balance of motion</h3><p class="panel-copy">Gravity supplies the inward acceleration that continually turns Venus’s velocity toward the Sun.</p><div class="equation-card"><small>NEWTON’S LAW OF GRAVITATION</small><div class="equation">F <span>=</span> G <span class="fraction"><i>m₁m₂</i><b>r²</b></span></div><p>Force grows with mass and decreases with the square of distance.</p></div><div class="physics-values"><div><span>Sun’s mass</span><b>1.989 × 10³⁰ kg</b></div><div><span>Mean orbital radius</span><b>108.2 million km</b></div><div><span>Orbital velocity</span><b>35.0 km/s</b></div></div><div class="result-note"><span>✧</span> If Venus moved faster at the same distance, its path would stretch outward.</div>`,
 Understanding:`<div class="understanding-card"><div class="assistant-avatar">✦</div><div><div class="section-kicker">THE BIG IDEA</div><h3>Falling around the Sun</h3></div></div><p class="panel-copy">An orbit is a continuous fall. Venus moves forward while the Sun’s gravity pulls it inward, so its path bends into a loop instead of a straight line.</p><div class="mini-diagram"><div class="mini-sun"></div><div class="mini-orbit"></div><div class="mini-venus"></div><span>forward motion</span><span>gravity</span></div><div class="fact-block"><span class="fact-number">01</span><p><b>Inertia</b><br>Venus keeps moving forward through space.</p></div><div class="fact-block"><span class="fact-number">02</span><p><b>Gravity</b><br>The Sun continuously changes Venus’s direction.</p></div><button class="panel-cta" data-tab="Chat">Ask a follow-up <span>↗</span></button>`,
 Chat:`<div class="assistant-message"><p><b>Venus sample</b> — the viewport is an illustration, not a simulation result.</p></div><div class="suggestion-label">LOCAL GMAT · TRY A COAST</div><button class="suggestion" data-prompt="Fall from 100 km above the Moon with periapsis -5 km">Will this path hit the Moon?</button><button class="suggestion" data-prompt="Mars entry from 500 km">Stop at the Mars entry boundary</button><button class="suggestion" data-prompt="Earth at 500 km with 101% of escape speed">Try 101% of escape speed</button><div class="suggestion-label">EXAMPLE MISSIONS</div><button class="suggestion" data-example-prompt="Propagate a 500 kg satellite in a circular Earth orbit at 550 km altitude for 2 hours.">500 kg Earth satellite at 550 km for 2 hours</button><button class="suggestion" data-example-prompt="Propagate a 700 kg satellite in a circular Mars orbit at 400 km altitude with 30 degrees inclination for 2 hours.">700 kg Mars orbiter at 400 km for 2 hours</button><button class="catalog-open" type="button" data-example-catalog aria-haspopup="dialog">More examples <span aria-hidden="true">›</span></button>`,
 Results:`<div class="result-header"><div class="assistant-avatar">✦</div><div><div class="section-kicker">LATEST RUN</div><h3>${lastScenario?'Scenario complete':'Baseline orbit'}</h3></div><span class="result-badge">${lastScenario?'SIMULATED':'READY'}</span></div><p class="panel-copy">${lastScenario?escapeHtml(lastScenario.prompt):'Venus is following a stable, nearly circular orbit around the Sun.'}</p><div class="result-metrics"><div><small>ORBITAL PERIOD</small><b>${lastScenario?lastScenario.period:'224.7'} <i>days</i></b></div><div><small>ORBIT SHAPE</small><b>${lastScenario?lastScenario.shape:'Near circular'}</b></div><div><small>ORBITAL SPEED</small><b>${lastScenario?lastScenario.velocity:'35.0'} <i>km/s</i></b></div><div><small>OUTCOME</small><b class="outcome">${lastScenario?lastScenario.outcome:'Stable orbit'}</b></div></div><div class="result-note"><span>✧</span> ${lastScenario?'Try changing one variable at a time to compare outcomes.':'Run a scenario in Chat to see how changing speed or gravity affects the orbit.'}</div><button class="panel-cta" id="resultsExport">Export run data <span>↧</span></button>`,
 Graph:`<div class="graph-heading"><div class="section-kicker">ORBITAL DATA</div><h3>Distance from the Sun</h3><p>Distance (AU) across one Venus year</p></div><div class="chart-wrap"><div class="chart-y"><span>0.74</span><span>0.72</span><span>0.70</span></div><svg class="chart" viewBox="0 0 260 150" role="img" aria-label="Distance from the Sun remains nearly constant throughout Venus's orbit"><defs><linearGradient id="chartFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#579bff" stop-opacity=".25"/><stop offset="1" stop-color="#579bff" stop-opacity="0"/></linearGradient></defs><path d="M0 29H260M0 75H260M0 121H260" stroke="#25344d" stroke-dasharray="3 4"/><path d="M0 72 C22 63 42 69 62 74 S102 84 124 75 S166 65 188 72 S230 82 260 68 L260 130 L0 130Z" fill="url(#chartFill)"/><path d="M0 72 C22 63 42 69 62 74 S102 84 124 75 S166 65 188 72 S230 82 260 68" fill="none" stroke="#6faaff" stroke-width="2"/><circle cx="124" cy="75" r="3" fill="#d8e9ff"/></svg></div><div class="chart-x"><span>DAY 0</span><span>DAY 56</span><span>DAY 112</span><span>DAY 169</span><span>DAY 225</span></div><div class="chart-legend"><i></i> Venus · Sun distance <b>0.72 AU avg.</b></div><div class="result-note"><span>✧</span> Venus’s low eccentricity means its distance changes very little.</div>`,
  Details:`<div class="result-header"><div class="assistant-avatar">✦</div><div><div class="section-kicker">LATEST RUN</div><h3>Run details</h3></div><span class="result-badge">READY</span></div><p class="panel-copy">Run a scenario in Chat to inspect the generated experiment and GMAT script here.</p>`
};
function escapeHtml(s){return s.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function scenarioMarkup(run){return `<div class="chat-result"><strong>Scenario simulated</strong>Changing Venus’s orbital speed gives a ${run.outcome.toLowerCase()}.<div class="result-chips"><span>${run.velocity} km/s</span><span>${run.period} day period</span></div></div>`}
function upcomingPanel(name){
  const preview=name==='Learn'
    ? `<div class="page-intro"><div><div class="section-kicker">LEARN</div><h1>${pageData.learn.title}</h1><p>${pageData.learn.lead}</p></div></div>${pageData.learn.body}`
    : content[name];
  return `<section class="deferred" aria-label="${name}">
    <div class="deferred-preview" inert aria-hidden="true">${preview}</div>
    <span class="deferred-status">Coming soon</span>
  </section>`;
}
function renderTab(tab){activeTab=tab;document.querySelectorAll('.tab').forEach(b=>b.classList.toggle('active',b.dataset.tab===tab));let html=null;if(tab==='Physics'||tab==='Understanding')html=upcomingPanel(tab);else if(!useMock())html=liveBody(tab);panel.innerHTML=(html===null||html===undefined)?((tab==='Chat'?content[tab]:'<p class="result-note">Venus sample illustration. Run a mission to see '+escapeHtml(tab)+' for your results.</p>')):html;composer.style.display=tab==='Chat'?'block':'none';if(tab==='Chat'){try{panel.scrollTop=panel.scrollHeight;}catch(e){}}else{try{panel.scrollTop=0;}catch(e){}}refreshExportState();if(tab==='Graph'){try{paintGroundTrack();}catch(e){}}}
function axisTickT(t,span){if(window.NaturalUnits?.active())return window.NaturalUnits.scientific(t*window.NaturalUnits.T)+' eV⁻¹';if(span>=172800)return (t/86400).toFixed(1)+'d';if(span>=7200)return (t/3600).toFixed(1)+'h';return Math.round(t)+'s';}
function chartSVG(title,unit,times,vals,color){
 const W=260,H=150,L=44,R=8,T=12,B=22;
 try{
  const n=Math.min(times.length,vals.length);
  if(!n)return '<div class="result-note">No data.</div>';
  let mn=Infinity,mx=-Infinity,any=false;
  for(let i=0;i<n;i++){const raw=vals[i];if(raw==null||raw==='')continue;const v=+raw;if(isFinite(v)){any=true;if(v<mn)mn=v;if(v>mx)mx=v;}}
  if(!any)return '<div class="result-note">No data.</div>';
  if(mx===mn){mn-=1;mx+=1;}
  const t0=+times[0]||0,t1=+times[n-1]||0;const span=Math.max(t1-t0,1e-9);
  const X=t=>L+(+t-t0)/span*(W-L-R);
  const Y=v=>T+(1-(+v-mn)/(mx-mn))*(H-T-B);
  let line='';
  for(let i=0;i<n;i++){const raw=vals[i];if(raw==null||raw==='')continue;const t=+times[i],v=+raw;if(!isFinite(t)||!isFinite(v))continue;line+=X(t).toFixed(1)+','+Y(v).toFixed(1)+' ';}
  if(!line.trim())return '<div class="result-note">No data.</div>';
  const mid=(mn+mx)/2,yl=v=>fmtKm(v,1)+' '+unit;
  return '<svg class="chart" viewBox="0 0 260 150" role="img" aria-label="'+escapeHtml(title)+'">'
   +'<path d="M'+L+' '+T+'H'+(W-R)+'M'+L+' '+T+'V'+(H-B)+'M'+L+' '+(H-B)+'H'+(W-R)+'" stroke="#25344d" fill="none"/>'
   +'<text x="'+(L-3)+'" y="'+(T+8)+'" text-anchor="end" font-size="7" fill="#8296b6">'+escapeHtml(yl(mx))+'</text>'
   +'<text x="'+(L-3)+'" y="'+(Y(mid)+3).toFixed(1)+'" text-anchor="end" font-size="7" fill="#8296b6">'+escapeHtml(yl(mid))+'</text>'
   +'<text x="'+(L-3)+'" y="'+(H-B)+'" text-anchor="end" font-size="7" fill="#8296b6">'+escapeHtml(yl(mn))+'</text>'
   +'<text x="'+L+'" y="'+(H-6)+'" font-size="7" fill="#8296b6">'+escapeHtml(axisTickT(t0,span))+'</text>'
   +'<text x="'+(W-R)+'" y="'+(H-6)+'" text-anchor="end" font-size="7" fill="#8296b6">'+escapeHtml(axisTickT(t1,span))+'</text>'
   +'<text x="'+((L+W-R)/2).toFixed(1)+'" y="'+(H-6)+'" text-anchor="middle" font-size="6" fill="#5d6c87">elapsed time</text>'
   +'<polyline points="'+line.trim()+'" fill="none" stroke="'+color+'" stroke-width="1.5"/></svg>';
 }catch(e){return '<div class="result-note">No data.</div>';}
}
/* Plain-language names for fields the user must supply (chat failures). */
function humanMissingList(missing){try{var names={'centralBody':'which body it orbits','dryMassKg':'the spacecraft mass','duration':'how long to run it','orbit':'the orbit shape or size','deltaV':'the burn size (delta-V in m/s and direction)'};var list=(Array.isArray(missing)?missing:[]).map(function(m){var k=String(m==null?'':m);return names[k]||k;});var seen=[];list.forEach(function(x){if(seen.indexOf(x)<0)seen.push(x);});return seen.length?seen.join(', '):'a few more mission details';}catch(e){return 'a few more mission details';}}
/* Mass-default UX: most examples use a 500 kg spacecraft, so when the mass
   is the (or a) missing field the clarification offers it one tap away.
   The backend still refuses first (needs_clarification stays green); this
   only resends the user's own prompt with an explicit mass. */
var MASS_DEFAULT_KG=500;
function offersMassDefault(missing){try{var m=Array.isArray(missing)?missing:[];for(var i=0;i<m.length;i++){if(String(m[i])==='dryMassKg')return true;}return false;}catch(e){return false;}}
function massDefaultPrompt(text){try{var t=String(text==null?'':text);if(!t.trim())return MASS_DEFAULT_KG+' kg';if(/(\d+\.?\d*)\s*kg/i.test(t))return t;return t.replace(/\s+$/,'')+' with dry mass '+MASS_DEFAULT_KG+' kg';}catch(e){return String(text==null?'':text);}}
function massDefaultCta(missing){try{if(!offersMassDefault(missing))return '';return '<div class="result-note">No mass in mind? Most examples use a '+MASS_DEFAULT_KG+' kg spacecraft. <button class="chat-echo-edit" data-mass-default="1">Use '+MASS_DEFAULT_KG+' kg</button></div>';}catch(e){return '';}}
function applyMassDefault(){try{var p='';try{for(var i=chatLog.length-1;i>=0;i--){var e=chatLog[i];if(e&&typeof e.prompt==='string'&&e.prompt.trim()){p=e.prompt;break;}}}catch(e){}if(!p){try{var pi=document.querySelector('#promptInput');if(pi&&pi.value)p=pi.value;}catch(e){}}runScenario(massDefaultPrompt(p||(MASS_DEFAULT_KG+' kg')));return true;}catch(e){return false;}}
function resultLabel(){
  if(lastResult?.fromHistory)return 'SAVED HISTORY';
  if(lastResult?.beta)return 'LOCAL GMAT';
 if(runActive)return 'PREVIOUS RUN';
 if(lastResult?.mode==='demo')return 'DEMO RESULT';
 return ({cache:'CACHED RESULT',live:'RUN RESULT'})[lastRunMeta?.origin]||'SAMPLE';
}
function liveBody(tab){
  if(!lastResult&&!lastError&&!runActive&&!chatLog.length)return null;
  if(tab==='Details'){
    let h='<div class="result-header"><div class="assistant-avatar">✦</div><div><div class="section-kicker">LATEST RUN</div><h3>Run details</h3></div><span class="result-badge">'+(lastResult?resultLabel():'READY')+'</span></div>';
    h+='<div class="section-kicker">'+(window.NaturalUnits?.active()?'EXPERIMENT · NATURAL UNIT VIEW (DISPLAY ONLY)':'EXPERIMENT JSON')+'</div>';
    if(lastResult&&lastResult.experiment){
      h+='<pre class="json-block">'+escapeHtml(JSON.stringify(window.NaturalUnits?.active()?window.NaturalUnits.projection(lastResult.experiment):lastResult.experiment,null,2))+'</pre>';
      h+='<button class="panel-cta" data-copy="experiment">Copy experiment JSON <span>⧉</span></button>';
    }else{
      h+='<div class="result-note">No experiment yet — run a scenario first.</div>';
    }
    h+='<div class="section-kicker">GMAT SCRIPT</div>';
    if(window.NaturalUnits?.active())h+='<div class="result-note">Switch Natural Units off to inspect the original executable GMAT script. Standard-format export remains available.</div>';
    else if(lastResult?.beta){
      h+='<pre class="json-block">'+escapeHtml(lastResult.script)+'</pre>';
      if(lastResult.control)h+='<div class="section-kicker">CONTROL • NO MOON</div><pre class="json-block">'+escapeHtml(lastResult.control.script)+'</pre>';
    }else if(lastResult&&lastJobId){
      if(lastScript&&lastScript.jobId===lastJobId){
        if(lastScript.text!=null){
          h+='<pre class="json-block">'+escapeHtml(lastScript.text)+'</pre>';
          h+='<button class="panel-cta" data-copy="script">Copy GMAT script <span>⧉</span></button>';
        }else{
          h+='<div class="result-note">No script available for this run.</div>';
        }
      }else{
        h+='<div class="result-note">Loading GMAT script…</div>';
        loadScript(lastJobId);
      }
    }else{
      h+='<div class="result-note">No script available for this run.</div>';
    }
    if(lastResult?.transfer)return h+runSourceNote(lastResult)+'<div class="result-note">Reviewed GMAT encounter. Track starts immediately after injection. Target range is calculated in three dimensions.</div>';
    if(lastResult?.flyby)return h+runSourceNote(lastResult)+'<div class="result-note">Fixed GMAT flyby. The first telemetry point is immediately after the impulse. The script includes the pre-burn state.</div>';
    if(lastResult?.beta)return h+'<div class="result-note">Local deterministic GMAT coast. The boundary stop uses the script above. No AI inference.</div>';
    if(lastResult?.mode==='demo')return h+runSourceNote(lastResult);
    h+='<div class="result-note"><span>o </span>Generated by an AI model, then checked by the verify step and the validator. Review before relying on it.</div>';
    return h;
  }
  if(tab==='Chat'){
    if(!chatLog.length){
      // Legacy direct-set path (tests and any non-run updates): render the
      // current result/error exactly as before, with no user bubble.
      if(!lastResult&&!lastError&&!runActive)return null;
      let h=stageCard();
      h+=chatOutcomeBody();
      return h;
    }
    let h='';
    for(let ci=0;ci<chatLog.length;ci++){
      const entry=chatLog[ci];
      h+=chatUserBubble(entry,ci);
      h+=chatEntryBody(entry,ci===chatLog.length-1);
      if(ci===chatLog.length-1 && entry.result){
        h+=document.querySelector('.below-grid .deferred')?.outerHTML || '';
      }
    }
    return h;
  }
  if(tab==='Results'){
    if(!lastResult&&!lastError)return null;
    if(lastError){return '<div class="result-header"><div class="assistant-avatar">i</div><div><div class="section-kicker">LATEST RUN</div><h3>Run failed</h3></div><span class="result-badge">FAILED</span></div><p class="panel-copy">'+escapeHtml((lastError.stage||'unknown')+': '+(lastError.message||'The run did not finish.'))+'</p>';}
    const els=expEls();const sp=meanSpeed(trajPts());const warns=lastResult.warnings||[];
    const fixed=isFixedFrame();const spI=fixed?meanInertialSpeed(trajPts()):null;
    const frameNote='<div class="result-note"><span>o </span>'+escapeHtml('Elements and speeds refer to the '+frameName()+' frame'+(fixed?' (rotating with the Earth)':'')+'.')+'</div>';
    const rBody=runBodyName(),rInfo=bodyInfo(rBody);
    const rStats=trajectoryStats(trajPts(),rInfo.radiusKm);
    const spdUnit=fixed?'km/s (rot. Earth)':'km/s';
    const finTxt=(rStats.finalAlt==null&&rStats.finalSpeed==null)?'n/a':('alt '+fmtKm(rStats.finalAlt,1)+' km, '+fmt1(rStats.finalSpeed)+' km/s');
    const swSum2=sweepSummary();
    const runCopy=swSum2?(swSum2.head+' '+swSum2.detail):('Backend run finished. Telemetry points: '+trajPts().length+'.');
    const finLine=swSum2?('Final state: sweep complete ('+swSum2.ok+' of '+swSum2.total+' cases succeeded).'):('Final state: '+finTxt+'. Telemetry points: '+trajPts().length+'.');
    const warnList=(warns.length?warns.slice(0,8).map(w=>'<div class="result-note"><span>!</span> '+escapeHtml(String(w))+'</div>').join('')+(warns.length>8?'<div class="result-note">+'+(warns.length-8)+' more</div>':''):'<div class="result-note">No warnings.</div>');
    return '<div class="result-header"><div class="assistant-avatar">i</div><div><div class="section-kicker">LATEST RUN</div><h3>'+escapeHtml(transferResultTitle(lastResult))+'</h3></div><span class="result-badge">' + resultLabel() + '</span></div><p class="panel-copy">'+escapeHtml(runCopy)+'</p><div class="result-metrics"><div><small>ORBITAL PERIOD</small><b>'+escapeHtml(periodText(smaForDisplay(lastResult.experiment,trajPts()),rInfo.muKm3S2))+'</b></div><div><small>ORBIT SHAPE</small><b>'+escapeHtml(els.eccentricity==null?'n/a':(+els.eccentricity<0.05?'Near circular':'Elliptical'))+'</b></div><div><small>ORBITAL SPEED</small><b>'+escapeHtml(speedChipText(sp,spI,fixed))+'</b></div><div><small>OUTCOME</small><b class="outcome">'+escapeHtml(transferResultIssue(lastResult)?'Transfer target needs review':'Stable orbit - run complete')+'</b></div></div><div class="result-metrics"><div><small>MIN ALTITUDE</small><b>'+escapeHtml(rStats.minAlt==null?'n/a':fmtKm(rStats.minAlt,1)+' km')+'</b></div><div><small>MAX ALTITUDE</small><b>'+escapeHtml(rStats.maxAlt==null?'n/a':fmtKm(rStats.maxAlt,1)+' km')+'</b></div><div><small>MIN SPEED</small><b>'+escapeHtml(rStats.minSpeed==null?'n/a':fmt1(rStats.minSpeed)+' '+spdUnit)+'</b></div><div><small>MAX SPEED</small><b>'+escapeHtml(rStats.maxSpeed==null?'n/a':fmt1(rStats.maxSpeed)+' '+spdUnit)+'</b></div></div>'+frameNote+'<div class="result-note"><span>o </span>'+escapeHtml(finLine)+'</div>'+warnList+maneuverSummary()+eventSummary()+exportMenu()+budgetRow()+sweepCompareBlock()+sweepLauncher()+followupCompareBlock()+followupLauncher()+'<button class="panel-cta" id="resultsExport">Export run data <span>></span></button>'+(openGmatOn&&lastJobId?'<button class="panel-cta" data-open-gmat="1">Open in GMAT <span>↗</span></button>':'');
  }
  if(tab==='Graph'){
    if(!lastResult)return null;
    const pts=trajPts();
    if(!pts.length)return '<div class="graph-heading"><div class="section-kicker">ORBITAL DATA</div><h3>Run trajectory</h3><p>no trajectory returned</p></div><div class="result-note">The backend returned no telemetry points.</div>';
    const gBody=runBodyName(),gInfo=bodyInfo(gBody);
    const hasPlots=(typeof Plots!=='undefined'&&Plots&&Plots.lineChartSVG);
    const gMu=hasPlots?Plots.bodyMu(gBody):null;
    const gT=pts.map(p=>+p.elapsed_secs||0);
    const gA=pts.map(p=>pointAltKm(p,gInfo.radiusKm));
    const gS=pts.map(p=>pointSpeedKms(p));
    const gSma=[],gEcc=[];
    for(const p of pts){
      let el=null;
      try{if(hasPlots&&gMu!=null)el=Plots.orbitalElementsKm(+p.x_km,+p.y_km,+p.z_km,+p.vx_km_s,+p.vy_km_s,+p.vz_km_s,gMu);}catch(e){el=null;}
      gSma.push(el?el.a:null);gEcc.push(el?el.e:null);
    }
    const chart=(title,unit,vals,color)=>hasPlots?Plots.lineChartSVG({title:title,unit:unit,times:gT,vals:vals,color:color}):'<div class="result-note">No data.</div>';
    return '<div class="graph-heading"><div class="section-kicker">ORBITAL DATA</div><h3>Run trajectory · '+escapeHtml(gBody)+'</h3><p>'+escapeHtml(pts.length+' telemetry points')+'</p></div>'
     +'<div class="section-kicker">ALTITUDE vs TIME</div>'+chart('Altitude vs time','km',gA,'var(--blue,#6faaff)')
     +'<div class="section-kicker">SPEED vs TIME</div>'+chart('Speed vs time','km/s',gS,'var(--cyan,#58d4b0)')
     +'<div class="section-kicker">SEMI-MAJOR AXIS vs TIME (computed from telemetry)</div>'+chart('Semi-major axis vs time','km',gSma,'var(--gold,#ffbd70)')
     +'<div class="section-kicker">ECCENTRICITY vs TIME (computed from telemetry)</div>'+chart('Eccentricity vs time','',gEcc,'var(--green,#58d4b0)')
     +'<div class="section-kicker">GROUND TRACK (APPROXIMATE)</div>'
     +(gBody==='Earth'
       ?'<canvas id="groundTrack" width="520" height="260" style="width:100%;border:1px solid var(--line,rgba(143,170,220,.12));border-radius:7px;background:#0a1324"></canvas><div class="result-note"><span>o </span>Approximate: spherical Earth, no precession, nutation or polar motion (up to ~0.2° error).</div>'
       :'<div class="result-note">Ground track is available for Earth runs.</div>')
     +'<div class="chart-legend"><i></i> '+resultLabel()+' <b>'+escapeHtml(pts.length+' points')+'</b></div>';
  }
  return null;
}
/* ---- Real-run rendering (main card, drawing, replay, titles). ---- */
function visEl(){try{return document.querySelector('#orbitVisual');}catch(e){return null;}}
function sampleDecoHidden(hide){const vis=visEl();if(!vis)return;vis.querySelectorAll('.orbit-path,.orbit-label,.distance-line,.distance-label,.earth-planet,.mars-planet,.sun-glow,.sun-core,.orbit-axis,.scale-label,#venusPlanet').forEach(el=>{try{el.style.display=hide?'none':'';}catch(e){}});}
function clearRunDrawing(){try{if(view3d){view3d.dispose();}view3d=null;}catch(e){view3d=null;}try{const vis=visEl();if(!vis)return;['runOrbit','noTraj'].forEach(id=>{const el=vis.querySelector('#'+id);if(el)el.remove();});}catch(e){}}
function stopText(prop){try{const s=prop&&prop.stopCondition;if(!s||!s.type)return 'n/a';return s.value==null?String(s.type):(s.type+' '+s.value);}catch(e){return 'n/a';}}
function manText(mans){try{if(!Array.isArray(mans)||!mans.length)return 'none';return mans.slice(0,4).map(m=>{const t=m&&(m.type||'maneuver');const tr=m&&(m.trigger&&m.trigger.condition);let d=String(t);if(tr)d+=' @'+tr;try{const tgt=m&&(m.targetObjectives&&m.targetObjectives.targetOrbitRadiusKm);if(tgt!=null)d+=' to '+fmtKm(tgt,1)+' km';}catch(e){}try{const v=m&&(m.burnVector&&m.burnVector.deltaVVectorKmS);if(Array.isArray(v)&&v.length===3){const n=v.map(Number);if(n.every(isFinite))d+=' dv '+Math.sqrt(n[0]*n[0]+n[1]*n[1]+n[2]*n[2]).toFixed(3)+' km/s';}}catch(e){}return d;}).join('; ');}catch(e){return 'n/a';}}
function forceText(fm){try{if(!fm||typeof fm!=='object')return 'n/a';const p=[];if(fm.gravityDegree!=null&&fm.gravityOrder!=null)p.push(fm.gravityDegree+'x'+fm.gravityOrder);if(Array.isArray(fm.pointMasses)&&fm.pointMasses.length)p.push(fm.pointMasses.slice(0,4).join('+'));try{if(fm.atmosphericDrag)p.push('drag '+(fm.atmosphericDrag.enabled?'on':'off'));}catch(e){}if(fm.solarRadiationPressure===true)p.push('SRP on');else if(fm.solarRadiationPressure===false)p.push('SRP off');return p.length?p.join(', '):'n/a';}catch(e){return 'n/a';}}
/* Executed delta-v actually present in telemetry points (none in current
   data): shown labelled "from simulation". Null otherwise. */
function simDeltaVText(pts){try{
 if(!Array.isArray(pts))return null;
 for(const p of pts){
  if(!p||typeof p!=='object')continue;
  for(const k of Object.keys(p)){
   if(!/delta|_dv\b|burn/i.test(k))continue;
   const v=p[k];
   if(typeof v==='number'&&isFinite(v))return fmt1(Math.abs(v))+' km/s';
   if(Array.isArray(v)&&v.length===3){
    const n=v.map(Number);
    if(n.every(isFinite))return fmt1(Math.sqrt(n[0]*n[0]+n[1]*n[1]+n[2]*n[2]))+' km/s';
   }
  }
 }
 return null;
}catch(e){return null;}}
/* Maneuver summary table rows from experiment.maneuvers (validator-shaped,
   tolerant of converter-shaped entries). Hohmann rows add analytic estimates
   (task: from initial orbit radius, target radius, mu); r1 is the initial
   semi-major axis when the start is near-circular, else the initial
   periapsis radius. Omitted entirely when there are no maneuvers. */
function maneuverSummary(){
 try{
  const mans=(lastResult&&lastResult.experiment&&lastResult.experiment.maneuvers)||[];
  if(!mans.length)return '';
  const els=expEls();
  const a0=numOrNull(els.semiMajorAxisKm),e0=numOrNull(els.eccentricity);
  const r1=(a0!=null)?((e0!=null&&e0>=0.05)?a0*(1-e0):a0):null;
  const mu=(typeof Plots!=='undefined'&&Plots&&Plots.bodyMu)?Plots.bodyMu(runBodyName()):null;
  const simDv=simDeltaVText(trajPts());
  let h='<div class="section-kicker">MANEUVERS</div>';
  mans.forEach(function(m,idx){
   const id=(m&&m.id)||('M'+(idx+1));
   const rawType=m&&(m.type||'');
   const isHoh=(rawType==='TargetedHohmannTransfer'||rawType==='Hohmann');
   const isImp=(rawType==='ImpulsiveBurn');
   const typeTxt=isHoh?'Hohmann transfer':(isImp?'Impulsive burn':String(rawType||'maneuver'));
   const trig=(m&&(m.trigger&&m.trigger.condition))||(m&&(m.trigger||m.apsis))||'n/a';
   let tgt=null;
   try{tgt=(m&&(m.targetObjectives&&m.targetObjectives.targetOrbitRadiusKm));}catch(e){}
   if(tgt==null){try{tgt=m.targetOrbitRadiusKm;}catch(e){}}
   tgt=numOrNull(tgt);
   let dv=null;
   try{
    const bv=m&&(m.burnVector&&m.burnVector.deltaVVectorKmS);
    if(Array.isArray(bv)&&bv.length===3){const n=bv.map(Number);if(n.every(isFinite))dv=Math.sqrt(n[0]*n[0]+n[1]*n[1]+n[2]*n[2]);}
   }catch(e){}
   if(dv==null){try{const d=m&&m.deltaV;if(Array.isArray(d)&&d.length===3){const n=d.map(Number);if(n.every(isFinite))dv=Math.sqrt(n[0]*n[0]+n[1]*n[1]+n[2]*n[2]);}}catch(e){}}
   let rows='<div><span>Type</span><b>'+escapeHtml(typeTxt)+'</b></div>';
   rows+='<div><span>Trigger</span><b>'+escapeHtml(String(trig))+'</b></div>';
   if(tgt!=null)rows+='<div><span>Target radius</span><b>'+escapeHtml(fmtKm(tgt,1)+' km')+'</b></div>';
   if(dv!=null)rows+='<div><span>Delta-v magnitude</span><b>'+escapeHtml(fmt1(dv)+' km/s')+'</b></div>';
   if(isHoh&&r1!=null&&tgt!=null&&mu!=null&&typeof Plots!=='undefined'&&Plots&&Plots.hohmannEstimate){
    let est=null;
    try{est=Plots.hohmannEstimate(r1,tgt,mu);}catch(e){est=null;}
    if(est){
     rows+='<div><span>Delta-v 1 (analytic estimate)</span><b>'+escapeHtml(fmt1(est.dv1)+' km/s')+'</b></div>';
     rows+='<div><span>Delta-v 2 (analytic estimate)</span><b>'+escapeHtml(fmt1(est.dv2)+' km/s')+'</b></div>';
     rows+='<div><span>Total delta-v (analytic estimate)</span><b>'+escapeHtml(fmt1(est.total)+' km/s')+'</b></div>';
     const th=est.transferSecs/3600;
     rows+='<div><span>Transfer time (analytic estimate)</span><b>'+escapeHtml(th>=48?(th/24).toFixed(2)+' days':th.toFixed(2)+' h')+'</b></div>';
    }
   }
   if(isHoh&&simDv!=null)rows+='<div><span>Delta-v (from simulation)</span><b>'+escapeHtml(simDv)+'</b></div>';
   h+='<div class="result-note"><span>o </span>'+escapeHtml(id)+'</div><div class="physics-values">'+rows+'</div>';
  });
  return h;
 }catch(e){return '';}
}
function runBodyName(){try{const b=lastResult&&lastResult.experiment&&lastResult.experiment.centralBody;return (typeof b==='string'&&b)?b:'unknown';}catch(e){return 'unknown';}}
function spacecraftName(){try{const n=lastResult&&lastResult.experiment&&lastResult.experiment.spacecraft&&lastResult.experiment.spacecraft.name;return (typeof n==='string'&&n)?n:'Spacecraft';}catch(e){return 'Spacecraft';}}
function frameName(){try{const io=lastResult&&lastResult.experiment&&lastResult.experiment.initialOrbit;const c=io&&io.coordinateSystem;if(typeof c==='string'&&c)return c;}catch(e){}try{const b=runBodyName();if(b&&b!=='unknown')return b+'MJ2000Eq';}catch(e){}return 'MJ2000Eq';}
/* Julian date -> "01 Jan 2026 12:00:00.000" (inverse of GroundTrack.parseGmatEpoch). */
function formatGmatEpoch(jd){try{jd=+jd;if(!isFinite(jd))return null;const ms=Math.round((jd-2440587.5)*86400000);if(!isFinite(ms))return null;const d=new Date(ms);const MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];const p2=n=>{n=Math.floor(n);return (n<10?'0':'')+n;};const p3=n=>{n=Math.floor(n);return (n<100?(n<10?'00':'0'):'')+n;};return p2(d.getUTCDate())+' '+MON[d.getUTCMonth()]+' '+d.getUTCFullYear()+' '+p2(d.getUTCHours())+':'+p2(d.getUTCMinutes())+':'+p2(d.getUTCSeconds())+'.'+p3(d.getUTCMilliseconds());}catch(e){return null;}}
/* GMAT-style epoch line at replay time tSecs: start epoch + elapsed telemetry time. */
/* Schema default epoch (mirrors EpochConfig.value in orbitlab_core/ast/models.py). */
const DEFAULT_EPOCH_STR="01 Jan 2026 12:00:00.000";
function epochParts(tSecs){try{const exp=(lastResult&&lastResult.experiment)||{};const raw=exp&&exp.epoch&&exp.epoch.value;let jd=null;try{if(typeof GroundTrack!=='undefined'&&GroundTrack&&GroundTrack.parseGmatEpoch)jd=GroundTrack.parseGmatEpoch(raw);}catch(e){jd=null;}const tt=Math.max(0,+tSecs||0);let isDefault=false;if(jd==null){try{if(typeof GroundTrack!=='undefined'&&GroundTrack&&GroundTrack.parseGmatEpoch)jd=GroundTrack.parseGmatEpoch(DEFAULT_EPOCH_STR);}catch(e){jd=null;}if(jd!=null)isDefault=true;}if(jd==null)return {text:'Epoch: '+(raw||'n/a'),isDefault:false};const s=formatGmatEpoch(jd+tt/86400);return {text:'Epoch: '+(s||raw||'n/a'),isDefault:isDefault};}catch(e){return {text:'Epoch: n/a',isDefault:false};}}
function epochTextAt(tSecs){try{return epochParts(tSecs).text;}catch(e){return 'Epoch: n/a';}}
function ensureEpochOverlay(){try{const vis=visEl();if(!vis)return null;let el=null;try{el=vis.querySelector('#epochOverlay');}catch(e){el=null;}if(el)return el;el=document.createElement('div');el.id='epochOverlay';el.style.cssText='position:absolute;left:8px;top:8px;z-index:4;pointer-events:none;font:400 11px ui-monospace,Menlo,Consolas,monospace;color:#ffe14d;text-shadow:0 0 2px #000,0 0 4px #000;white-space:pre;text-align:left;';vis.appendChild(el);return el;}catch(e){return null;}}
function updateEpochOverlay(tSecs){try{const el=ensureEpochOverlay();if(!el)return;const p=epochParts(tSecs);el.textContent=frameName()+'\n'+p.text+(p.isDefault?' (default epoch)':'');el.style.display=is3D()?'':'none';}catch(e){}}
function applyRunTitles(body){
 const title=MissionView.title(body,missionScene,lastResult);
 try{document.querySelectorAll('.breadcrumbs b').forEach(el=>{el.textContent=title;});}catch(e){}
 try{const h=document.querySelector('.welcome-row h1');if(h)h.innerHTML=(missionScene||lastResult?.transfer||lastResult?.flyby)?escapeHtml(title):escapeHtml(body)+' in <span>Motion</span>';const lead=document.querySelector('.welcome-row p');if(lead)lead.textContent=(missionScene||lastResult?.transfer||lastResult?.flyby)?title:'Live results: a spacecraft path around '+body+'.';}catch(e){}
 try{const sub=document.querySelector('.card-subtitle');if(sub)sub.textContent=(missionScene||lastResult?.transfer||lastResult?.flyby)?title+' · '+frameName():(lastResult?.mode==='demo'?'Demo result':'Trajectory')+' · spacecraft around '+body;}catch(e){}
 try{
  const chips=document.querySelectorAll('.suggestion');
  const defs=[['What keeps the spacecraft in orbit around '+body+'?','What keeps the spacecraft in orbit around '+body+'?'],['What if the spacecraft moved twice as fast?','What would happen if the spacecraft around '+body+' moved twice as fast?'],['How does eccentricity change the orbit?','How does orbital eccentricity change the path around '+body+'?']];
  chips.forEach((c,i)=>{if(i<defs.length){c.setAttribute('data-prompt',defs[i][1]);const tx=c.childNodes;c.innerHTML='<span>'+(i===0?'✧':i===1?'↗':'◎')+'</span> '+escapeHtml(defs[i][0]);}});
 }catch(e){}
 try{const tl=document.querySelector('.card-topline');if(tl){let b=tl.querySelector('#runBadge');if(!b){b=document.createElement('span');b.id='runBadge';b.className='result-badge';const tg=tl.querySelector('.view-toggle');if(tg)tg.before(b);else tl.appendChild(b);}const m=metaFromResult(lastResult);
 b.textContent=lastResult?.mode==='demo'?'DEMO RESULT':m.origin==='cache'?'CACHED RESULT':m.origin==='live'?'RUN RESULT':'SAMPLE';
 delete b.dataset.stale;}}catch(e){}
}
function renderStatCards(body,info,els,stats,aKm){
 try{
  const row=document.querySelector('.telemetry-row');if(!row)return;
  row.style.gridTemplateColumns='repeat(6,1fr)';
  const eTele=null;
  const ecc=(eTele==null)?((els&&els.eccentricity==null)?'n/a':String(els.eccentricity)):eTele.toFixed(3);
  const teleInc=telemetryInclinationDeg(trajPts());
  const inc=(teleInc==null)?((els&&els.inclinationDeg==null)?'n/a':('initial '+Number(els.inclinationDeg).toFixed(2)+'°')):(teleInc.toFixed(2)+'°');
  const frameIncNum=(teleInc==null)?numOrNull(els&&els.inclinationDeg):teleInc;
  const eqInc=inclToEquatorText(body,els&&els.inclinationDeg,els&&els.raanDeg);
  const tip=frameEquatorTip(body,frameName());
  const note=frameEquatorNote(body,frameIncNum);
  row.innerHTML='<div><small>ORBITAL PERIOD</small><b>'+escapeHtml(periodText(aKm,info.muKm3S2))+'</b></div><div><small>MIN SAMPLED ALT</small><b>'+escapeHtml(stats.minAlt==null?'n/a':fmtKm(stats.minAlt,1)+' km')+'</b></div><div><small>MAX SAMPLED ALT</small><b>'+escapeHtml(stats.maxAlt==null?'n/a':fmtKm(stats.maxAlt,1)+' km')+'</b></div><div><small>INITIAL ECCENTRICITY</small><b>'+escapeHtml(ecc)+'</b></div>'+inclCellsHTML(inc,eqInc,tip);
  try{var oldN2=document.getElementById('inclNote');if(oldN2){if(oldN2.remove)oldN2.remove();else if(oldN2.parentNode&&oldN2.parentNode.removeChild)oldN2.parentNode.removeChild(oldN2);}}catch(e){}
  if(note){try{row.insertAdjacentHTML('afterend','<div class="result-note" id="inclNote">'+escapeHtml(note)+'</div>');}catch(e){}}
 }catch(e){}
}
/* Clear every trace of a previous run after a failure: 3D view, stat
   cards, live numbers, epoch overlay text and the provenance caption. Tabs
   render from lastResult/lastError, so they follow automatically. */
function clearRunDisplay(){
 try{clearRunDrawing();}catch(e){}
 try{const row=document.querySelector('.telemetry-row');if(row){row.style.gridTemplateColumns='repeat(6,1fr)';row.innerHTML='<div><small>ORBITAL PERIOD</small><b>n/a</b></div><div><small>MIN SAMPLED ALT</small><b>n/a</b></div><div><small>MAX SAMPLED ALT</small><b>n/a</b></div><div><small>ECCENTRICITY</small><b>n/a</b></div><div><small>INCLINATION (TO FRAME EQUATOR)</small><b>n/a</b></div><div><small>INCLINATION TO BODY EQUATOR</small><b>n/a</b></div>';}}catch(e){}
  try{var oldN2=document.getElementById('inclNote');if(oldN2){if(oldN2.remove)oldN2.remove();else if(oldN2.parentNode&&oldN2.parentNode.removeChild)oldN2.parentNode.removeChild(oldN2);}}catch(e){}
 try{const cap=document.querySelector('#captionSpeed');if(cap)cap.textContent='n/a';}catch(e){}
 try{const st=document.querySelector('#simTime');if(st)st.textContent='n/a';}catch(e){}
 try{const sm=document.querySelector('#speedMetric');if(sm)sm.innerHTML='n/a';}catch(e){}
 try{const ov=document.querySelector('#epochOverlay');if(ov)ov.textContent='';}catch(e){}
 try{const pc=document.querySelector('#runProvenance');if(pc)pc.style.display='none';}catch(e){}
}
function renderRealRun(){
 const vis=visEl();if(!vis||!lastResult)return;
 clearRunDrawing();
 window.venusSample?.dispose();
 sampleDecoHidden(true);
 const body=runBodyName(),info=bodyInfo(body),pts=trajPts();
 const exp=lastResult.experiment||{},els=(exp.initialOrbit&&exp.initialOrbit.elements)||{};
 const aKm=smaForDisplay(exp,pts);
 runBodyR=info.radiusKm;runStats=trajectoryStats(pts,runBodyR);
 missionScene=MissionView.describe(lastResult);
 runFit=fitOrbit(pts,300,200,16,missionScene);
 applyRunTitles(body);
 try{lastRunMeta=metaFromResult(lastResult);}catch(e){lastRunMeta=null;}
 try{vis.dataset.spacecraftName=spacecraftName();vis.dataset.bodyName=body;vis.dataset.epochValue=(((lastResult.experiment||{}).epoch||{}).value||'');}catch(e){}
 renderStatCards(body,info,els,runStats,aKm);
 animT=0;animPlaying=pts.length>0;curAlt=null;curSpeed=null;syncPlayBtn();
 if(!runFit){
  const d=document.createElement('div');d.id='noTraj';d.className='result-note';d.style.cssText='position:absolute;inset:auto 9px 30px 9px;text-align:center;';d.textContent='no trajectory returned';
  vis.appendChild(d);
 }else{
  const NS='http://www.w3.org/2000/svg';
  const svg=document.createElementNS(NS,'svg');
  svg.id='runOrbit';svg.setAttribute('viewBox','0 0 300 200');svg.setAttribute('preserveAspectRatio','xMidYMid meet');
  svg.setAttribute('role','img');svg.setAttribute('aria-label',MissionView.title(body,missionScene,lastResult)+' · XY projection');
  svg.style.cssText='position:absolute;inset:0;width:100%;height:100%;';
  const discR=MissionView.discRadius(info.radiusKm,runFit.scale);
  const disc=document.createElementNS(NS,'circle');
  disc.setAttribute('cx',runFit.cx);disc.setAttribute('cy',runFit.cy);disc.setAttribute('r',discR);disc.setAttribute('fill',info.color);disc.setAttribute('fill-opacity','0.9');
  svg.appendChild(disc);
  const note=document.createElementNS(NS,'text');
  note.setAttribute('x','10');note.setAttribute('y','12');note.setAttribute('fill','#b5d8ef');
  note.setAttribute('font-size','5');
  note.textContent='XY projection · '+(missionScene?'Body markers enlarged':'Disc to scale')+' · Craft enlarged';
  svg.appendChild(note);
  if(runFit.line.length>1){
   const pl=document.createElementNS(NS,'polyline');
   pl.setAttribute('points',runFit.line.map(q=>q[0].toFixed(1)+','+q[1].toFixed(1)).join(' '));
   pl.setAttribute('fill','none');pl.setAttribute('stroke','#6faaff');pl.setAttribute('stroke-width','1.5');
   svg.appendChild(pl);
   if(missionScene){
     // Keep the original dashed lunar track. Never infer a track from
     // a nominal distance or from ephemerides for a different mission.
     if(missionScene.name==='Moon'){
       const path=document.createElementNS(NS,'polyline');
       path.id='moonTrack';
       path.setAttribute('points',pts.map(p=>{
         const [x,y]=p[missionScene.key];
         return [runFit.cx+x*runFit.scale,runFit.cy-y*runFit.scale].join(',');
       }).join(' '));
       path.setAttribute('fill','none');path.setAttribute('stroke','#efcd88');
       path.setAttribute('stroke-width','1');path.setAttribute('stroke-dasharray','3 3');
       svg.appendChild(path);
     }
     function marker(id,name,colour,dy){
       const group=document.createElementNS(NS,'g');group.id=id;
       const dot=document.createElementNS(NS,'circle');
       dot.setAttribute('r','2.5');dot.setAttribute('fill',colour);
       const label=document.createElementNS(NS,'text');
       label.setAttribute('y',dy);label.setAttribute('fill',colour);
       label.setAttribute('font-size','6');label.textContent=name;
       group.append(dot,label);svg.appendChild(group);
     }
     marker('movingTarget',missionScene.name,'#ffda8e',-5);
     marker('movingEarth','Earth','#91d8ff',-5);
     if(body==='Sun')marker('movingSun','Sun','#ffb95f',8);

   }
   if(lastResult.control?.trajectory?.points){
     const ref=document.createElementNS(NS,'polyline');
     ref.setAttribute('points',lastResult.control.trajectory.points.map(p=>
       [runFit.cx+p.x_km*runFit.scale,runFit.cy-p.y_km*runFit.scale].join(',')).join(' '));
     ref.setAttribute('fill','none');ref.setAttribute('stroke','#ffab50');
     ref.setAttribute('stroke-width','1.3');ref.setAttribute('stroke-dasharray','4 4');
     ref.setAttribute('aria-label','GMAT without lunar gravity');
     svg.appendChild(ref);
   }
  }else{
   const dot=document.createElementNS(NS,'circle');
   dot.setAttribute('cx',runFit.line[0][0]);dot.setAttribute('cy',runFit.line[0][1]);dot.setAttribute('r','2.5');dot.setAttribute('fill','#6faaff');
   svg.appendChild(dot);
  }
  const craft=document.createElementNS(NS,'circle');
  craft.id='runCraft';craft.setAttribute('r','3');craft.setAttribute('fill','#ffffff');craft.setAttribute('stroke','#6faaff');craft.setAttribute('stroke-width','1.5');
  svg.appendChild(craft);
  const craftName=document.createElementNS(NS,'text');
  craftName.id='craftName';craftName.setAttribute('fill','#e0f6ff');
  craftName.setAttribute('font-size','5');craftName.setAttribute('text-anchor','middle');
  craftName.textContent=spacecraftName().slice(0,24);svg.appendChild(craftName);
  vis.appendChild(svg);
 }
 try{const cap=document.querySelector('.visual-caption span:not(.caption-dot)');if(cap)cap.textContent=body.toUpperCase();}catch(e){}
 drawCraft();updateTelemetry();
 try{renderEventMarkers();}catch(e){}
 try{updateProvenanceCaption();}catch(e){}
 try{updateSpeedReadout();}catch(e){}
 if(is3D())showView3D();
}
function drawCraft(){
 try{
  const svg=document.querySelector('#runOrbit');const pts=trajPts();
  if(!svg||!runFit||!pts.length){curAlt=null;curSpeed=null;return;}
  const span=trajSpan();const t=Math.max(0,Math.min(span,animT));
  let i=0;while(i<pts.length-1){const nt=+pts[i+1].elapsed_secs;if(!(nt<=t))break;i++;}
  const a=pts[i],b=pts[Math.min(i+1,pts.length-1)];
  const t0=(+a.elapsed_secs)||0,t1=(+b.elapsed_secs)||0;
  const f=(t1>t0)?Math.max(0,Math.min(1,(t-t0)/(t1-t0))):0;
  const sample=missionScene&&MissionView.sample(missionScene,a,b,f);
  const [x,y,z]=sample?sample.craft:['x_km','y_km','z_km'].map(k=>(+a[k]||0)+((+b[k]||0)-(+a[k]||0))*f);
  const vx=(+a.vx_km_s||0)+(((+b.vx_km_s||0)-(+a.vx_km_s||0))*f),vy=(+a.vy_km_s||0)+(((+b.vy_km_s||0)-(+a.vy_km_s||0))*f),vz=(+a.vz_km_s||0)+(((+b.vz_km_s||0)-(+a.vz_km_s||0))*f);
  const craft=svg.querySelector('#runCraft');
  if(craft){craft.setAttribute('cx',(runFit.cx+x*runFit.scale).toFixed(1));craft.setAttribute('cy',(runFit.cy-y*runFit.scale).toFixed(1));}
  svg.querySelector('#craftName')?.setAttribute('transform','translate('+(runFit.cx+x*runFit.scale)+' '+(runFit.cy-y*runFit.scale+10)+')');
  if(sample){
    if(missionScene.center==='Sun'){
      svg.querySelector('#movingEarth text').setAttribute('y',sample.earth[1]<0?9:-5);
      svg.querySelector('#movingSun text').setAttribute('y',sample.earth[1]<0?-5:9);
    }
    for(const key of ['Target','Earth','Sun']){
      const pos=sample[key.toLowerCase()];
      svg.querySelector('#moving'+key)?.setAttribute('transform','translate('+(runFit.cx+pos[0]*runFit.scale)+' '+(runFit.cy-pos[1]*runFit.scale)+')');
    }
  }
  const r=Math.hypot(x,y,z);
  curAlt=(r>0&&runBodyR>0)?(r-runBodyR):(pointAltKm(a,runBodyR));
  const v=Math.sqrt(vx*vx+vy*vy+vz*vz);curSpeed=isFinite(v)?v:pointSpeedKms(a);
  const cap=document.querySelector('#captionSpeed');if(cap)cap.textContent=(curSpeed==null?'n/a':fmt1(curSpeed)+' km/s');
  const st=document.querySelector('#simTime');if(st)st.textContent=fmtSecs(t);
  try{const fr=span>0?(t/span):0;const tf=document.querySelector('#timelineFill'),tk=document.querySelector('#timelineKnob');if(tf)tf.style.width=Math.max(fr*100,2)+'%';if(tk)tk.style.left=Math.max(fr*100,2)+'%';}catch(e2){}
  try{updateEpochOverlay(t);}catch(e2c){}
  try{if(view3d&&is3D())driveView3D();}catch(e2b){}
 }catch(e){}
}
function syncPlayBtn(){try{const b=document.querySelector('#playBtn');if(b){b.textContent=animPlaying?'Ⅱ':'▶';b.setAttribute('aria-label',animPlaying?'Pause trajectory replay':'Play trajectory replay');}const rt=document.querySelector('#runText');if(rt)rt.textContent=animPlaying?'RUNNING':'PAUSED';}catch(e){}}
function runScenarioMock(prompt){const lower=String(prompt).toLowerCase();let velocity='35.0',period='224.7',shape='Near circular',outcome='Stable orbit';if(/twice|double|faster|speed up|2x/.test(lower)){velocity='70.0';period='112.4';shape='Highly elliptical';outcome='Wider orbit';if(/escape|escape velocity/.test(lower))outcome='Escape trajectory'}else if(/slower|half|reduce|less speed/.test(lower)){velocity='17.5';period='449.4';shape='Tight spiral';outcome='Falls toward Sun'}else if(/gravity|stronger|increase/.test(lower)){velocity='35.0';period='158.9';shape='Tighter orbit';outcome='Stable, closer orbit'}else if(/earth|compare/.test(lower)){velocity='29.8';period='365.3';shape='Near circular';outcome='Earth: stable orbit'}lastScenario={prompt,velocity,period,shape,outcome};renderTab('Chat');completeObjective();panel.scrollTop=panel.scrollHeight;try{lastRunMeta={origin:'mock',elapsedSecs:null,jobId:null};updateProvenanceCaption();}catch(e){}showToast('Scenario simulated · Results updated')}
document.querySelectorAll('.tab').forEach(btn=>btn.addEventListener('click',()=>renderTab(btn.dataset.tab)));
function setLiveStatusSafe(t){try{setLiveStatus(t);}catch(e){}}
/* P7 analysis display: fuel-budget cards + sweep compare table with
   overlaid altitude plots. Pure helpers, unit-tested with node --test. */
function budgetRow(){
 try{
  const a=lastResult&&lastResult.analysis;
  if(!a||a.totalDeltaVKmS==null)return '';
  const ispTxt=(a.ispAssumed?'assumed Isp '+a.ispSecs+' s':'Isp '+a.ispSecs+' s');
  return '<div class="result-metrics"><div><small>TOTAL DELTA-V</small><b>'+escapeHtml(fmtKm(a.totalDeltaVKmS,3)+' km/s')+'</b></div><div><small>PROPELLANT</small>'+((a.propellantKg==null||!isFinite(+a.propellantKg))?'<b title="no burns">0 kg</b>':'<b>'+escapeHtml(fmtKm(a.propellantKg,2)+' kg')+'</b>')+'</div><div><small>ISP</small><b>'+escapeHtml(ispTxt)+'</b></div><div><small>BURNS</small><b>'+escapeHtml(String((a.maneuvers||[]).length))+'</b></div></div>';
 }catch(e){return '';}
}
var SWEEP_COLORS=['#6faaff','#58d4b0','#ffbd70','#e08fff','#ffd166','#7dd3fc'];
/* Propellant cell: burn-less runs show 0 kg with a "no burns" tooltip
   instead of a bare n/a. */
function propKgHTML(kg,tag){
 try{
  const t=(tag==='td'||tag==='th')?tag:'b';
  if(kg==null||!isFinite(+kg))return '<'+t+' title="no burns">0 kg</'+t+'>';
  return '<'+t+'>'+escapeHtml(globalThis.NaturalUnits?.active()?globalThis.NaturalUnits.format(kg,'kg'):fmtKm(kg,2))+'</'+t+'>';
 }catch(e){return '<td>n/a</td>';}
}
function sweepCompareBlock(){
 try{
  const c=lastResult&&lastResult.sweepCompare;
  if(!c||!Array.isArray(c.rows)||!c.rows.length)return '';
  let h='<div class="result-header"><div class="assistant-avatar">~</div><div><div class="section-kicker">PARAMETER SWEEP</div><h3>Compare '+escapeHtml(String(c.parameter||''))+' ('+escapeHtml(String(c.unit||''))+')</h3></div><span class="result-badge">' + resultLabel() + '</span></div>';
  h+='<div class="sweep-table"><table><tr><th>Value</th><th>Status</th><th>Propellant</th><th>Min alt</th><th>Max alt</th><th>Note</th></tr>';
  c.rows.forEach(r=>{
   const note=(r&&r.status==='failed')?String(r.error||r.reason||'failed'):'—';
   h+='<tr><td>'+escapeHtml(window.NaturalUnits?.active()&&window.NaturalUnits.get(c.unit)?window.NaturalUnits.format(r.value,c.unit):String(r.value))+'</td><td>'+escapeHtml(String(r.status||''))+'</td>'+propKgHTML(r.propellantKg,'td')+'<td>'+escapeHtml(r.minAltKm==null?'n/a':fmtKm(r.minAltKm,1)+' km')+'</td><td>'+escapeHtml(r.maxAltKm==null?'n/a':fmtKm(r.maxAltKm,1)+' km')+'</td><td>'+escapeHtml(note)+'</td></tr>';
  });
  h+='</table></div>';
  try{
   const hasPlots=(typeof Plots!=='undefined'&&Plots&&Plots.multiLineChartSVG);
   if(hasPlots&&Array.isArray(c.series)&&c.series.length){
    const series=c.series.map((s,i)=>({label:window.NaturalUnits?.active()&&window.NaturalUnits.get(c.unit)?window.NaturalUnits.format(s.value,c.unit):String(s.value),times:s.times,vals:s.alts,color:SWEEP_COLORS[i%SWEEP_COLORS.length]}));
    h+='<div class="section-kicker">ALTITUDE vs TIME (OVERLAID)</div>'+Plots.multiLineChartSVG({title:'Sweep compare',unit:'km',series:series});
   }
  }catch(e){}
  return h;
 }catch(e){return '';}
}
function sweepLauncher(){
 try{
  if(!lastResult||!lastResult.experiment)return '';
  return '<div class="section-kicker">PARAMETER SWEEP</div><div class="sweep-form"><select id="sweepParam"><option value="altitude">Altitude (km)</option><option value="inclination">Inclination (deg)</option><option value="burn_size">Burn size (m/s)</option><option value="mass">Mass (kg)</option></select><input id="sweepValues" placeholder="values, e.g. 400,500,600" /><button class="panel-cta" data-sweep-run="1">Run sweep <span>></span></button></div><div class="result-note"><span>o </span>Up to 10 values, runs sequentially.</div>';
 }catch(e){return '';}
}
/* P8 follow-ups: changed-fields side-by-side + launcher. */
function followupCompareBlock(){
 try{
  const f=lastResult&&lastResult.followup;
  if(!f||!Array.isArray(f.changed)||!f.changed.length)return '';
  let h='<div class="section-kicker">FOLLOW-UP CHANGES</div>';
  h+='<div class="sweep-table"><table><tr><th>Field</th><th>Before</th><th>After</th></tr>';
  f.changed.forEach(c=>{
   h+='<tr><td>'+escapeHtml(String(c.field||''))+'</td><td>'+escapeHtml(String(c.old==null?'n/a':c.old))+'</td><td>'+escapeHtml(String(c.new==null?'n/a':c.new))+'</td></tr>';
  });
  h+='</table></div>';
  return h;
 }catch(e){return '';}
}
function followupLauncher(){
 try{
  if(!lastResult||!lastResult.experiment)return '';
  return '<div class="section-kicker">FOLLOW UP</div><div class="sweep-form"><input id="followupText" placeholder="e.g. make the burn 250 m/s" /><button class="panel-cta" data-followup-run="1">Apply change <span>></span></button></div><div class="result-note"><span>o </span>Only the stated fields change; every check runs again.</div>';
 }catch(e){return '';}
}
function runFollowupFromForm(){
 try{
  if(useMock()){showToast('Follow-ups need the backend - demo mode is offline');return;}
  const inp=document.querySelector('#followupText');
  let text=inp&&inp.value?String(inp.value).trim():'';
  const original=text;
  if(window.NaturalUnits?.active())text=window.NaturalUnits.standardPrompt(text);
  if(!text){showToast('Describe the change first');return;}
  if(!lastResult||!lastResult.experiment){showToast('Run a scenario first');return;}
  const adapter=globalThis.OrbitLabAdapter;
  showToast('Follow-up running - patched run');
  adapter.runFollowup({parentExperiment:lastResult.experiment,text:text},original)
   .then(out=>{
    const fr=out&&(out.followup||out.result);
    if(fr&&fr.status==='success'&&fr.result){
     lastResult=fr.result;renderTab('Results');updateTelemetry();showToast('Follow-up complete - before/after ready');
    }else{showToast('Follow-up failed: '+((fr&&fr.error)||'no reason was given - please try again'));}
   })
   .catch(err=>{showToast(rejectionOrReach(err,'Follow-up').slice(0,160));});
 }catch(e){showToast('Follow-up failed');}
}
function updateTelemetry(){
 if(!lastResult)return;
 const cap=document.querySelector('#captionSpeed');
 if(cap)cap.textContent=(curSpeed==null?'n/a':fmt1(curSpeed)+' km/s');
 const st=document.querySelector('#simTime');
 if(st)st.textContent=(trajPts().length?fmtSecs(animT):'n/a');
 const sm=document.querySelector('#speedMetric');
 if(sm)sm.innerHTML=(curSpeed==null?'n/a':fmt1(curSpeed)+' <span>km/s</span>');
}
/* Chat follow-up routing: after a completed run, a short change request
   ("make the burn 250 m/s", "change altitude to 600 km", ...) patches the
   parent run via /api/followups instead of starting a brand-new request.
   Full new requests (body/orbit words present) always start fresh. */
function looksLikeFollowup(text){
  const t=String(text||'');
  if(!t.trim())return false;
  if(/\b(mercury|venus|earth|moon|luna|mars|jupiter|saturn|uranus|neptune|sun|solar)\b/i.test(t))return false;
  if(/\b(orbit|circular|elliptical|keplerian|equinoctial|cartesian|apoapsis|periapsis|hohmann|eclipse|contact|station|export|sweep|compare|frame|epoch|gravity|drag|srp|radiation)\b/i.test(t))return false;
  if(/(\d+\.?\d*\s*(m\/s|km\/s)\b)/i.test(t))return true;
  if(/(\baltitude\b|\bsma\b|semi-major axis|\bradius\b)[^.]{0,60}?\d/i.test(t))return true;
  if(/\binclin/i.test(t))return true;
  if(/(\bmass\b|\bkg\b)/i.test(t))return true;
  if(/(\bhours?\b|\bdays?\b|\bseconds?\b|\borbits?\b)/i.test(t))return true;
  return false;
}
function rejectionDetail(err){
  // Backend 422s arrive as "sweep rejected: 422 {\"detail\": \"...\"}".
  // Surface the plain detail instead of a wrong "is the backend running".
  try{
    const m=/(?:sweep|follow-up) rejected: (\d+)\s*([\s\S]*)/.exec(String((err&&err.message)||err||''));
    if(!m)return null;
    let body=String(m[2]||'').trim();
    try{const j=JSON.parse(body);if(j&&typeof j.detail==='string')body=j.detail;}catch(e2){}
    body=body.replace(/^"|"$/g,'').trim();
    if(!body)return {status:m[1],detail:''};
    return {status:m[1],detail:body.slice(0,200)};
  }catch(e){return null;}
}
function rejectionOrReach(err,what){
  const rej=rejectionDetail(err);
  if(rej&&rej.detail)return what+' rejected: '+rej.detail;
  const adapter=globalThis.OrbitLabAdapter;
  const base=(adapter&&adapter.getApiBase)?adapter.getApiBase():'the configured address';
  return 'Cannot reach the server at '+base+' - is the backend running?';
}
function finishRun(ok){runFinished=true;runActive=false;clearTimeout(runTimer);setBusy(false);setLiveStatusSafe(ok?(transferResultIssue(lastResult)?'TRANSFER TARGET NEEDS REVIEW':'SIMULATION COMPLETE'):'RUN FAILED');const cur=chatLog[chatLog.length-1];if(cur&&!cur.finished){cur.result=lastResult;cur.error=lastError;cur.finished=true;cur.events=runEvents.slice();window.OrbitHistory?.save({...cur,result:ok?cur.result:null,error:ok?null:(cur.error||{code:'run_failed',stage:'unknown',message:'The run did not complete.'})});}if(lastResult?.mode)updateDemoBadge(lastResult.mode==='demo');if(ok&&lastResult)renderRealRun();renderTab(activeTab);updateTelemetry();refreshExportState();if(ok&&!transferResultIssue(lastResult))completeObjective();}
function runChatFollowup(text,parentExperiment,original){
  chatLog.push({prompt:text,result:null,error:null,events:[],finished:false});
  runEvents=[];runActive=true;runFinished=false;runSlow=false;
  lastJobId=null;lastScript=null;
  runFit=null;runStats=null;animT=0;animPlaying=false;curAlt=null;curSpeed=null;syncPlayBtn();clearRunDrawing();
  setBusy(true);setLiveStatusSafe('SIMULATION RUNNING');
  clearTimeout(runTimer);
  runTimer=setTimeout(()=>{if(!runFinished){runSlow=true;if(activeTab==='Chat')renderTab('Chat');showToast('Still simulating - this can take a few minutes');}},60000);
  const adapter=globalThis.OrbitLabAdapter;
  showToast('Follow-up running - patched run');
  adapter.runFollowup({parentExperiment:parentExperiment,text:text},original||text,true)
   .then(out=>{
     const fr=out&&(out.followup||out.result);
     if(fr&&fr.status==='success'&&fr.result){
      lastResult=fr.result;renderTab('Results');updateTelemetry();showToast('Follow-up complete - before/after ready');finishRun(true);
     }else{lastError={stage:'verify',code:'followup_failed',message:'Follow-up failed: '+((fr&&fr.error)||'no reason was given - please try again')};try{clearRunDrawing();}catch(e){}showToast('Follow-up failed: '+((fr&&fr.error)||'no reason was given - please try again'));finishRun(false);}
    })
   .catch(err=>{
     const msg=String((err&&err.message)||err||'');
     if(/follow-up rejected: 422/.test(msg)){runBrandNew(text,original);return;}
     const rej=rejectionDetail(err);
     if(rej&&rej.detail){lastError={stage:'verify',code:'followup_rejected',message:'Follow-up rejected: '+rej.detail,explanation:rej.detail};showToast(('Follow-up rejected: '+rej.detail).slice(0,160));try{clearRunDrawing();}catch(e){}finishRun(false);return;}
     const base=(adapter&&adapter.getApiBase)?adapter.getApiBase():'the configured address';lastError={stage:'unknown',code:'cannot_reach',message:'Cannot reach the server at '+base+' - is the backend running?'};showToast('Follow-up failed - is the backend running?');try{clearRunDrawing();}catch(e){}finishRun(false);
    });
}
/* Sweep chat route: "Sweep the altitude of ... over 400, 500 and 600 km"
   or "compare ... from 400 to 600 step 100" starts a parameter sweep
   through /api/sweeps with progress and the compare view. */
function looksLikeSweep(text){
  return /^\s*(sweep|vary|compare)\b/i.test(String(text||''));
}
function sweepHasDuration(t){
  return /(\d+(?:\.\d+)?)\s*(seconds?|minutes?|hours?|days?|weeks?|orbits?|orbital periods?)/i.test(String(t||''));
}
function looksLikeBareDuration(t){
  return /^\s*(for\s+)?\d+(?:\.\d+)?\s*(seconds?|minutes?|hours?|days?|weeks?|orbital periods?|orbits?)\s*[.?!]?\s*$/i.test(String(t||''));
}
let pendingSweep=null;
function parseSweepRequest(text){
  const t=String(text||'');
  if(!/^\s*(sweep|vary|compare)\b/i.test(t))return null;
  const low=t.toLowerCase();
  const cands=[['altitude',/\baltitude\b/],['inclination',/\binclination\b/],
    ['burn_size',/(\bburn\b|delta-?v|\bimpulse\b|m\/s|km\/s)/],['mass',/(\bmass\b|\bkg\b)/]];
  let parameter=null,best=Infinity;
  cands.forEach(([name,rx])=>{const m=rx.exec(low);if(m&&m.index<best){best=m.index;parameter=name;}});
  if(!parameter)return null;
  let values=null,start=null,stop=null,step=null;
  const overIdx=t.search(/\bover\b/i);
  if(overIdx>=0){
    const after=t.slice(overIdx);
    const um=/(km|degrees?|deg|m\/s|km\/s|kg)\b/i.exec(after);
    if(!um)return null;
    values=(after.slice(4,um.index).match(/(\d+(?:\.\d+)?)/g)||[]).map(Number).filter(isFinite);
    if(!values.length)return null;
    if(values.length>10)return {error:'max10'};
    if(parameter==='burn_size'&&/km\/s/i.test(after)){values=values.map(v=>Math.round(v*1000*1e9)/1e9);}
  }else{
    // Range forms: "from X to Y step/by Z", "X to Y in N steps",
    // "X to Y in steps of Z". Units ride the value clause.
    let m=/\bfrom\b\s*(\d+(?:\.\d+)?)\s*\bto\b\s*(\d+(?:\.\d+)?)\s*(?:\bstep\b|\bby\b)\s*(\d+(?:\.\d+)?)/i.exec(t);
    if(m){start=Number(m[1]);stop=Number(m[2]);step=Number(m[3]);}
    else{
      m=/(\d+(?:\.\d+)?)\s*\bto\b\s*(\d+(?:\.\d+)?)\s*(?:km\/s|m\/s|km|degrees?|deg|kg)?\s*\bin\b\s*(\d+)\s*\bsteps?\b/i.exec(t);
      if(m){start=Number(m[1]);stop=Number(m[2]);const n=Math.round(Number(m[3]));if(!(n>=2))return null;step=(stop-start)/(n-1);}
      else{
        m=/(\d+(?:\.\d+)?)\s*\bto\b\s*(\d+(?:\.\d+)?)\s*(?:km\/s|m\/s|km|degrees?|deg|kg)?\s*\bin\s+steps?\s+of\s*(\d+(?:\.\d+)?)/i.exec(t);
        if(m){start=Number(m[1]);stop=Number(m[2]);step=Number(m[3]);}
        else return null;
      }
    }
    if(!(step>0))return null;
    const count=Math.floor((stop-start)/step+1e-9)+1;
    if(count>10)return {error:'max10'};
    if(parameter==='burn_size'&&/km\/s/i.test(t)){start*=1000;stop*=1000;step*=1000;}
    // Keep sweep grids exact (0.3-0.1 in floats is 199.999...): millisecond/
    // meter grids never need more than 9 decimals.
    start=Math.round(start*1e9)/1e9;stop=Math.round(stop*1e9)/1e9;step=Math.round(step*1e9)/1e9;
  }
  const first=values?values[0]:start;
  const explicit={altitude:' at '+first+' km altitude',inclination:' at '+first+' degrees inclination',
    mass:' with dry mass '+first+' kg',burn_size:' with a '+first+' m/s burn'}[parameter];
  let base=t.replace(/^\s*(sweep|vary|compare)\b\s*(the\s+)?(altitude|inclination|burn size|burn|mass)\b\s*(of|for)?\s*/i,'');
  if(overIdx>=0){
    base=base.replace(/\bover\b\s*[\d\s,.;andor]+\s*(?:km|degrees?|deg|m\/s|km\/s|kg)\b/i,explicit);
  }else{
    base=base.replace(/\bfrom\b\s*\d+(?:\.\d+)?\s*\bto\b\s*\d+(?:\.\d+)?\s*(?:\bstep\b|\bby\b)\s*\d+(?:\.\d+)?/i,explicit)
      .replace(/\d+(?:\.\d+)?\s*\bto\b\s*\d+(?:\.\d+)?\s*(?:km\/s|m\/s|km|degrees?|deg|kg)?\s*\bin\b\s*\d+\s*\bsteps?\b/i,explicit)
      .replace(/\d+(?:\.\d+)?\s*\bto\b\s*\d+(?:\.\d+)?\s*(?:km\/s|m\/s|km|degrees?|deg|kg)?\s*\bin\s+steps?\s+of\s*\d+(?:\.\d+)?/i,explicit);
  }
  base=base.replace(/\s+/g,' ').trim();
  if(!base)return null;
  const out={parameter:parameter,baseText:base,originalText:t,hasDuration:sweepHasDuration(t)};
  if(values)out.values=values;
  else{out.start=start;out.stop=stop;out.step=step;}
  return out;
}
function runChatSweep(parsed,original){
  chatLog.push({prompt:parsed.originalText,result:null,error:null,events:[],finished:false});
  runEvents=[];runActive=true;runFinished=false;runSlow=false;
  lastJobId=null;lastScript=null;
  runFit=null;runStats=null;animT=0;animPlaying=false;curAlt=null;curSpeed=null;syncPlayBtn();clearRunDrawing();
  setBusy(true);setLiveStatusSafe('SIMULATION RUNNING');
  clearTimeout(runTimer);
  runTimer=setTimeout(()=>{if(!runFinished){runSlow=true;if(activeTab==='Chat')renderTab('Chat');showToast('Still simulating - this can take a few minutes');}},60000);
  const adapter=globalThis.OrbitLabAdapter;
  const payload={text:parsed.baseText,parameter:parsed.parameter};
  if(parsed.values)payload.values=parsed.values;
  else{payload.start=parsed.start;payload.stop=parsed.stop;payload.step=parsed.step;}
  const n=parsed.values?parsed.values.length:(parsed.start+'-'+parsed.stop+'/'+parsed.step);
  showToast('Sweep running - '+n+' sequential runs');
  adapter.createSweep(payload,original||parsed.originalText).then(created=>{
    let polls=0, timer=null;
    const pollOnce=()=>{
      polls+=1;
      if(polls>900){if(timer)clearInterval(timer);showToast('Sweep timed out');finishRun(false);return;}
      adapter.getSweep(created.id).then(sw=>{
        if(sw&&(sw.status==='success'||sw.status==='failed')){
          if(timer)clearInterval(timer);
          if(sw&&sw.compare){
            const rows=Array.isArray(sw.compare.rows)?sw.compare.rows:[];
            const failed=rows.filter(r=>r&&r.status==='failed');
            if(rows.length&&failed.length===rows.length){
              const firstReason=String((failed[0]&&(failed[0].error||failed[0].reason))||sw.error||'every case failed without a reason');
              lastError={stage:'simulate',code:'sweep_failed',message:firstReason,explanation:firstReason};
              lastResult={sweepCompare:sw.compare,experiment:(lastResult&&lastResult.experiment)||{}};
              try{clearRunDrawing();}catch(e){}
              showToast(('Sweep failed: '+firstReason).slice(0,160));
              finishRun(false);
            }else{
              lastResult={sweepCompare:sw.compare,experiment:(lastResult&&lastResult.experiment)||{}};
              renderTab('Results');updateTelemetry();showToast('Sweep complete - compare ready');finishRun(true);
            }
          }
          else{const reason=String((sw&&sw.error)||'Sweep finished with no compare data');lastError={stage:'simulate',code:'sweep_failed',message:reason,explanation:reason};try{clearRunDrawing();}catch(e){}showToast(('Sweep failed: '+reason).slice(0,160));finishRun(false);}
        }else if(sw&&typeof sw.done==='number'){
          setLiveStatusSafe('SWEEP '+sw.done+'/'+(sw.total||'?'));
          const cur=chatLog[chatLog.length-1];if(cur&&!cur.finished){cur.events.push({type:'progress',done:sw.done,total:sw.total});if(activeTab==='Chat')renderTab('Chat');}
        }
      }).catch(()=>{});
    };
    pollOnce();
    try{timer=setInterval(pollOnce,2000);}catch(e){timer=null;}
  }).catch(err=>{const msg=rejectionOrReach(err,'Sweep');lastError={stage:'unknown',code:(/rejected/.test(msg)?'sweep_rejected':'cannot_reach'),message:msg,explanation:msg};showToast(msg.slice(0,160));try{clearRunDrawing();}catch(e){}finishRun(false);});
}
function parseSweepValues(text,parameter){
  // Form values: "400, 500, 600" or "400 to 600 step 100" /
  // "400 to 600 in 3 steps" / "400 to 600 in steps of 100".
  const t=String(text==null?'':text).trim();
  if(!t)return {error:'empty'};
  let values=null,start=null,stop=null,step=null;
  const isRange=/\d+(?:\.\d+)?\s*\bto\b\s*\d+(?:\.\d+)?/i.test(t);
  if(!isRange){
    const noUnit=t.replace(/\s*(km\/s|m\/s|km|degrees?|deg|kg)\s*[.?!]?\s*$/i,'');
    values=noUnit.split(/[;,]/).map(s=>Number(String(s).trim())).filter(v=>isFinite(v));
    if(!values.length)return {error:'empty'};
    if(values.length>10)return {error:'max10'};
  }else{
    const m=/(\d+(?:\.\d+)?)\s*\bto\b\s*(\d+(?:\.\d+)?)\s*(?:km\/s|m\/s|km|degrees?|deg|kg)?\s*(?:\bin\b\s*(\d+)\s*\bsteps?\b|\bin\s+steps?\s+of\s*(\d+(?:\.\d+)?)|(?:\bstep\b|\bby\b)\s*(\d+(?:\.\d+)?))?/i.exec(t);
    if(!m)return {error:'need-step'};
    start=Number(m[1]);stop=Number(m[2]);
    if(m[3]!==undefined&&m[3]!==null&&String(m[3])!==''){const n=Math.round(Number(m[3]));if(!(n>=2))return {error:'need-step'};step=(stop-start)/(n-1);}
    else if(m[4]!==undefined&&m[4]!==null&&String(m[4])!==''){step=Number(m[4]);}
    else if(m[5]!==undefined&&m[5]!==null&&String(m[5])!==''){step=Number(m[5]);}
    else return {error:'need-step'};
    if(!(step>0))return {error:'need-step'};
    const count=Math.floor((stop-start)/step+1e-9)+1;
    if(count>10)return {error:'max10'};
  }
  if(parameter==='burn_size'&&/km\/s/i.test(t)){
    if(values)values=values.map(v=>Math.round(v*1000*1e9)/1e9);
    else{start*=1000;stop*=1000;step*=1000;}
  }
  if(values)return {values:values};
  start=Math.round(start*1e9)/1e9;stop=Math.round(stop*1e9)/1e9;step=Math.round(step*1e9)/1e9;
  return {start:start,stop:stop,step:step};
}
function sweepFormHTML(){
  const lastMission=(typeof lastPrompt==='string'&&lastPrompt.trim())?lastPrompt:'';
  return '<div class="sweep-form" id="sweepForm"><div class="sweep-form-row"><label>Parameter <select id="sweepFormParam"><option value="altitude">Altitude (km)</option><option value="inclination">Inclination (deg)</option><option value="burn_size">Burn size (m/s or km/s)</option><option value="mass">Mass (kg)</option></select></label><label>Values <input id="sweepFormValues" placeholder="400, 500, 600  or  400 to 600 in 3 steps"></label></div><div class="sweep-form-row"><label>Duration <input id="sweepFormDur" placeholder="2 hours"></label></div><div class="sweep-form-row"><label>Base mission <textarea id="sweepFormBase" rows="2" placeholder="500 kg satellite in a circular Earth orbit">'+escapeHtml(lastMission)+'</textarea></label></div><div class="sweep-form-row"><button type="button" data-sweep-start="1">Start sweep</button></div></div>';
}
function toggleSweepForm(){
  try{
    const composer=document.querySelector('#chatComposer');if(!composer)return false;
    let f=null;try{f=document.querySelector('#sweepForm');}catch(e){f=null;}
    if(f){f.hidden=!f.hidden;document.querySelector('.sweep-template-btn')?.setAttribute('aria-expanded',String(!f.hidden));if(!f.hidden){try{const b=document.querySelector('#sweepFormBase');if(b&&!b.value&&lastPrompt)b.value=lastPrompt;}catch(e){}}return true;}
    const holder=document.createElement('div');holder.innerHTML=sweepFormHTML();
    let node=null;try{node=holder.querySelector('#sweepForm');}catch(e){node=null;}
    if(!node)node=holder;
    const chatForm=document.querySelector('#chatForm');
    if(chatForm&&chatForm.before)chatForm.before(node);else composer.appendChild(node);
    document.querySelector('.sweep-template-btn')?.setAttribute('aria-expanded','true');
    return true;
  }catch(e){return false;}
}
function runSweepFormValues(parameter,valuesText,durationText,baseText){
  const original=['Sweep',parameter,valuesText,durationText,baseText].filter(Boolean).join(' ');
  if(window.NaturalUnits?.active()){
    const nu=window.NaturalUnits,unit={altitude:'km',inclination:'°',burn_size:'m/s',mass:'kg'}[parameter];
    if(unit){
      const parts=String(valuesText).split(/[;,]/);const n=parts.map(t=>Number(t.trim()));
      if(parts.every(t=>t.trim())&&n.every(Number.isFinite))valuesText=n.map(t=>String(Number(nu.inverse(t,unit).toPrecision(12)))).join(', ');
      else valuesText=nu.standardPrompt(valuesText);
    }
    durationText=nu.standardPrompt(durationText||'');baseText=nu.standardPrompt(baseText||'');
  }
  // The Compare/Sweep form's Start button: same route as chat sweeps.
  try{
    const ps=parseSweepValues(valuesText,parameter);
    if(ps.error==='empty'){showToast('Enter sweep values, e.g. "400, 500, 600"');return false;}
    if(ps.error==='max10'){showToast('Sweeps allow at most 10 values');return false;}
    if(ps.error==='need-step'){showToast('Give a step, e.g. "400 to 600 step 100" or "400 to 600 in 3 steps"');return false;}
    const base=String(baseText==null?'':baseText).trim();
    if(!base){showToast('Describe the base mission first');return false;}
    let dur=String(durationText==null?'':durationText).trim();
    if(!dur&&!sweepHasDuration(base)){showToast('Sweep needs a duration - e.g. "2 hours"');return false;}
    let full=base.replace(/\s*[.?!]?\s*$/,'');
    if(!sweepHasDuration(full)&&dur)full+=' for '+dur.replace(/^[Ff]or\s+/,'').replace(/[.?!]?\s*$/,'');
    full+='.';
    const parsed={parameter:parameter,baseText:full,originalText:'Sweep '+parameter+' '+String(valuesText).trim()+' - '+base,hasDuration:true};
    if(ps.values)parsed.values=ps.values;
    else{parsed.start=ps.start;parsed.stop=ps.stop;parsed.step=ps.step;}
    runChatSweep(parsed,original);
    return true;
  }catch(e){showToast('Sweep failed to start');return false;}
}
function recordChatStop(original, reason){
  if(window.orbitDiagnosticsEnabled){
    window.pywebview.api.diagnostic_ticket(original,reason).catch(()=>{});
  }
}
function runScenario(prompt){
  const original=prompt;
  if(window.NaturalUnits?.active()) prompt=window.NaturalUnits.standardPrompt(prompt);
  if(window.loadedMissionDraft){window.loadedMissionDraft=null; const crumb=document.querySelector('.breadcrumbs b');if(crumb)crumb.textContent='Mission run';}
  const rawText=String(prompt==null?'':prompt);
  if(useMock()){if(rawText.trim())chatLog.push({prompt:rawText.trim(),result:null,error:null,events:[],finished:true});runScenarioMock(prompt);return;}
  if(runActive)return;
  const text=String(prompt==null?'':prompt).trim();
  if(!text){showToast('Please describe a mission first');const pi=document.querySelector('#promptInput');if(pi)pi.focus();return;}
  const parentExp=(lastResult&&lastResult.experiment)||null;
  if(lastResult?.beta && !lastResult.transfer && !lastResult.flyby && !lastResult.experiment.boundaryCoast &&
     /^(?:add|remove|disable|include) (?:the )?(?:moon(?:'s)?|lunar|sun|solar) gravity[.!]?$/i.test(text)){
    const q=lastResult.beta.settings;
    const enabled=/^(add|include)/i.test(text);
    const moon=/moon|lunar/i.test(text)?enabled:q.moon;
    const sun=/sun|solar/i.test(text)?enabled:q.sun;
    runBrandNew(q.mass+' kg satellite at '+q.height+' km Earth orbit '+q.inclination+' degrees inclination '+
      (moon?'with':'without')+' lunar gravity'+(sun?', include Sun gravity':'')+' for '+q.duration+' seconds',original);
    return;
  }
  if(lastResult?.beta && looksLikeFollowup(text)){
    recordChatStop(original,'full_coast');
    showToast('Please send the full coast including the new settings.');return;
  }
  if(pendingSweep&&looksLikeBareDuration(text)){
    const p=pendingSweep;pendingSweep=null;
    const dur=text.replace(/^[Ff]or\s+/,'').replace(/[.?!]?\s*$/,'');
    p.baseText=p.baseText.replace(/\s*[.?!]?\s*$/,'')+' for '+dur+'.';
    p.hasDuration=true;
    runChatSweep(p,original);return;
  }
  const parsedSweep=looksLikeSweep(text)?parseSweepRequest(text):null;
  pendingSweep=null;
  if(parsedSweep&&parsedSweep.error==='max10'){recordChatStop(original,'sweep_limit');showToast('Sweeps allow at most 10 values');return;}
  if(parsedSweep){
    if(!parsedSweep.hasDuration){
      recordChatStop(original,'duration');
      pendingSweep=parsedSweep;
      chatLog.push({prompt:text,result:null,error:{code:'needs_clarification',details:{missing:['duration']}},finished:true});window.OrbitHistory?.save(chatLog.at(-1));
      setLiveStatusSafe('INPUT NEEDED');renderTab('Chat');
      showToast('Sweep needs a duration - reply e.g. "2 hours"');
      return;
    }
    runChatSweep(parsedSweep,original);return;
  }
  if(parentExp&&looksLikeFollowup(text)){runChatFollowup(text,parentExp,original);return;}
  runBrandNew(text,original);
}
function openHistoryAnswer(entry){
  if(runActive||!entry||(!entry.result&&!entry.error))return false;
  showAppPage('missions');
  lastResult=entry.result?{...entry.result,fromHistory:true}:null;
  lastError=entry.error||null;runEvents=[];runFinished=true;runSlow=false;
  lastJobId=null;lastScript=null;lastPrompt=entry.prompt;
  runFit=null;runStats=null;animT=0;animPlaying=false;curAlt=null;curSpeed=null;
  chatLog.push({prompt:entry.prompt,result:lastResult,error:lastError,events:[],finished:true});
  if(lastResult){
    if(lastResult.mode)updateDemoBadge(lastResult.mode==='demo');
    renderRealRun();
  }else clearRunDisplay();
  setLiveStatusSafe('SAVED HISTORY');
  const crumb=document.querySelector('.breadcrumbs b');if(crumb)crumb.textContent='Saved history';
  renderTab('Chat');updateTelemetry();refreshExportState();
  showToast('Opened from local history - no AI credit used');
  return true;
}
function runBrandNew(text,original){
  lastPrompt=text;
  chatLog.push({prompt:text,result:null,error:null,events:[],finished:false});
  lastResult=null;lastError=null;runEvents=[];runActive=true;runFinished=false;runSlow=false;
  lastJobId=null;lastScript=null;
  runFit=null;runStats=null;animT=0;animPlaying=false;curAlt=null;curSpeed=null;syncPlayBtn();clearRunDrawing();
  setBusy(true);setLiveStatusSafe('SIMULATION RUNNING');
  clearTimeout(runTimer);
  runTimer=setTimeout(()=>{if(!runFinished){runSlow=true;if(activeTab==='Chat')renderTab('Chat');showToast('Still simulating - this can take a few minutes');}},60000);
  const adapter=globalThis.OrbitLabAdapter;
  const checkBalance=!!window.OrbitAccount?.hosted;
  adapter.runExperiment(text,ev=>{runEvents.push(ev);const cur=chatLog[chatLog.length-1];if(cur&&!cur.finished)cur.events.push(ev);if(activeTab==='Chat')renderTab('Chat');},original)
    .then(out=>{if(out&&out.id)lastJobId=out.id;if(out&&out.error){lastError=out.error;lastJobId=null;lastScript=null;try{clearRunDisplay();}catch(e){}showToast(out.error.code==='schema_error'?'Run failed: the AI\'s answer didn\'t fit the mission format':('Run failed: '+(out.error.message||'unknown error')));}else if(out&&out.result){lastResult=out.result;showToast(transferResultIssue(lastResult)?'Simulation complete - transfer target needs review':'Run complete - Results updated');}finishRun(!!(out&&out.result));})
    .catch(()=>{const base=(adapter&&adapter.getApiBase)?adapter.getApiBase():'the configured address';lastError={stage:'unknown',code:'cannot_reach',message:'Cannot reach the server at '+base+' - is the backend running?'};showToast('Cannot reach the server');try{clearRunDrawing();}catch(e){}finishRun(false);})
    .finally(()=>{if(checkBalance)window.OrbitAccount?.refreshAllowance?.();});
}
function runSweepFromForm(){
 try{
  if(useMock()){showToast('Sweeps need the backend - demo mode is offline');return;}
  const ps=document.querySelector('#sweepParam'),vs=document.querySelector('#sweepValues');
  const parameter=ps&&ps.value?String(ps.value):'altitude';
  const raw=vs&&vs.value?String(vs.value):'';
  let values=raw.split(/[;,]/).filter(s=>s.trim()).map(s=>Number(String(s).trim())).filter(v=>isFinite(v));
  if(window.NaturalUnits?.active()){const u={altitude:'km',inclination:'°',burn_size:'m/s',mass:'kg'}[parameter];if(u)values=values.map(v=>Number(window.NaturalUnits.inverse(v,u).toPrecision(12)));}
  if(!values.length||values.length>10){showToast('Enter 1 to 10 numeric values');return;}
  if(!lastPrompt){showToast('Run a scenario first');return;}
  const adapter=globalThis.OrbitLabAdapter;
  showToast('Sweep running - '+values.length+' sequential runs');
  adapter.runSweep({text:lastPrompt,parameter:parameter,values:values})
   .then(out=>{
    const sw=out&&(out.sweep||out.result);
    if(sw&&sw.compare){
     lastResult={sweepCompare:sw.compare,experiment:(lastResult&&lastResult.experiment)||{}};
     renderTab('Results');updateTelemetry();showToast('Sweep complete - compare ready');
    }else{const reason=String((sw&&sw.error)||'Sweep finished with no compare data');showToast(('Sweep failed: '+reason).slice(0,160));}
   })
   .catch(()=>{showToast('Sweep failed - is the backend running?');});
 }catch(e){showToast('Sweep failed');}
}
document.querySelectorAll('.mission-examples button').forEach(btn=>btn.addEventListener('click',()=>{
  pendingSweep=null;
  promptInput.value=window.NaturalUnits?.active()?window.NaturalUnits.text(btn.dataset.fill,true):btn.dataset.fill;
  promptInput.dispatchEvent(new Event('input',{bubbles:true}));
  promptInput.focus();
  promptInput.setSelectionRange(0,0);
}));
document.querySelector('#chatForm').addEventListener('submit',e=>{e.preventDefault();const prompt=promptInput.value.trim();if(!prompt){runScenario('');return;}runScenario(prompt);promptInput.value=''});
document.querySelectorAll('.suggestion').forEach(btn=>btn.addEventListener('click',()=>runScenario(btn.dataset.prompt)));
document.querySelector('#playBtn').addEventListener('click',()=>{if(lastResult&&trajPts().length){animPlaying=!animPlaying;if(animPlaying)completeObjective();syncPlayBtn();showToast(animPlaying?'Trajectory replay running':'Trajectory replay paused');return;}setRunning(!running);if(running)completeObjective()});
document.querySelector('#resetBtn').addEventListener('click',()=>{if(lastResult&&trajPts().length){animT=0;animPlaying=false;syncPlayBtn();drawCraft();updateTelemetry();showToast('Trajectory replay reset');return;}simDay=0;renderTime();setRunning(false);showToast('Simulation reset')});
try{initSpeedControl();}catch(e){}
document.querySelector('#timelineKnob').parentElement.addEventListener('click',e=>{const rect=e.currentTarget.getBoundingClientRect();const f=Math.max(0,Math.min(1,((e.clientX-rect.left)/rect.width)));if(lastResult&&trajSpan()>0){animT=f*trajSpan();drawCraft();updateTelemetry();return;}simDay=Math.max(0,Math.min(224.7,f*224.7));renderTime()});
document.querySelectorAll('.view-toggle button').forEach(btn=>btn.addEventListener('click',()=>{document.querySelectorAll('.view-toggle button').forEach(b=>b.classList.toggle('active',b===btn));const on3d=btn.dataset.view==='3D';view3dOn=on3d;document.querySelector('#orbitVisual').classList.toggle('view-3d',on3d);if(on3d){showView3D();}else{hideView3D();}}));
function exportSampleCSV(){const rows=[['day','venus_distance_au','orbital_speed_km_s','simulation_speed','mission'],...Array.from({length:16},(_,i)=>{const day=+(i*224.7/15).toFixed(2);const distance=+(0.723*(1-0.007*Math.cos(i/15*Math.PI*2))).toFixed(4);return[day,distance,35.0,speed,'Venus in Motion']})];const csv=rows.map(row=>row.map(v=>`"${String(v).replaceAll('"','""')}"`).join(',')).join('\r\n');const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='orbitlab-venus-telemetry.csv';a.click();URL.revokeObjectURL(url);showToast('Download requested')}
function downloadCsv(text,name){try{const url=URL.createObjectURL(new Blob([text],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download=name;document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(url);a.remove();},500);}catch(e){}}
function exportCSV(){
  if(saveDesktopExport('csv'))return;
  if(useMock()){exportSampleCSV();return;}
  const pts=trajPts();
  if(!pts.length){showToast('Run a scenario first - no telemetry yet');return;}
  const rows=[['elapsed_secs','x_km','y_km','z_km','vx_km_s','vy_km_s','vz_km_s','altitude_km']];
  pts.forEach(q=>{rows.push([q.elapsed_secs,q.x_km,q.y_km,q.z_km,q.vx_km_s,q.vy_km_s,q.vz_km_s,q.altitude_km].map(v=>v==null?'':v).join(','));});
  downloadCsv(rows.join('\r\n'),'orbitlab-telemetry.csv');showToast('Download requested');
}
document.querySelector('#exportBtn').addEventListener('click',()=>toggleTopExportMenu());
function handleExportMenuClick(e){
  const t=e&&e.target;
  const b=t&&t.closest?t.closest('[data-export-kind]'):null;
  const kind=b&&(b.getAttribute('data-export-kind')||b.getAttribute('data-kind'));
  if(!kind||b.disabled)return false;
  toggleTopExportMenu(false);
  if(kind==='csv')exportCSV();else downloadExport(kind);
  return kind;
}
document.querySelector('#exportMenu').addEventListener('click',handleExportMenuClick);
const appShell=document.querySelector('.app-shell');
const sidebarToggle=document.querySelector('#toggleSidebar');
const panelCollapseToggle=document.querySelector('#panelCollapseBtn');
const maxViewToggle=document.querySelector('#toggleMaxView');
function setSidebarCollapsed(collapsed){appShell.classList.toggle('sidebar-collapsed',collapsed);sidebarToggle.setAttribute('aria-expanded',String(!collapsed));sidebarToggle.setAttribute('aria-label',collapsed?'Expand navigation':'Collapse navigation');sidebarToggle.title=collapsed?'Expand navigation':'Collapse navigation';sidebarToggle.textContent=collapsed?'›':'‹'}
function setAssistantCollapsed(collapsed){appShell.classList.toggle('chat-collapsed',collapsed);panelCollapseToggle.textContent=collapsed?'‹':'›';panelCollapseToggle.setAttribute('aria-label',collapsed?'Expand assistant panel':'Collapse assistant panel');panelCollapseToggle.title=collapsed?'Expand assistant panel':'Collapse assistant panel'}
sidebarToggle.addEventListener('click',()=>setSidebarCollapsed(!appShell.classList.contains('sidebar-collapsed')));
panelCollapseToggle.addEventListener('click',()=>setAssistantCollapsed(!appShell.classList.contains('chat-collapsed')));
maxViewToggle.addEventListener('click',()=>{const active=appShell.classList.toggle('simulation-maximized');maxViewToggle.setAttribute('aria-pressed',String(active));maxViewToggle.innerHTML=active?'<span>×</span> Exit Max View':'<span>⛶</span> Max View';maxViewToggle.title=active?'Return to mission workspace':'Expand orbital simulation'});
document.querySelector('#tryScenario').addEventListener('click',()=>{renderTab('Chat');promptInput.value='Propagate a 500 kg satellite in a circular Earth orbit at 550 km altitude for 2 hours.';if(window.NaturalUnits?.active())promptInput.value=window.NaturalUnits.text(promptInput.value,true);promptInput.dispatchEvent(new Event('input'));promptInput.focus()});
document.querySelectorAll('[data-tab-link]').forEach(btn=>btn.addEventListener('click',()=>renderTab(btn.dataset.tabLink)));
const secondaryPage=document.querySelector('#secondaryPage');
const pageData={
 home:{kicker:'HOME',title:'Explore a mission',lead:'Open the workspace or review a saved mission.',body:`<div class="page-grid two-col"><article class="content-card"><h3>Venus in Motion</h3><p>Explore the illustrative Venus orbit in the workspace.</p><button class="page-button" data-action="missions">${lastResult?'Open workspace':'Open Venus sample'}</button></article><article class="content-card"><h3>Mars Flyby</h3><p>Explore a verified Earth-to-Mars flyby in your Library.</p><button class="page-button" data-action="mars">Preview mission</button></article></div>`},
 learn:{kicker:'LEARN',title:'Orbital mechanics',lead:'Explore a short lesson about orbits.',body:`<article class="content-card"><h3>Why do planets stay in orbit?</h3><p>A planet moves forward while gravity pulls it toward the Sun. Together these create a curved path.</p><button class="page-button" data-action="lesson">Open lesson</button></article>`}
};
function showAppPage(page){const isMission=page==='missions',config=pageData[page]||pageData.home;appShell.classList.toggle('alt-page',!isMission);appShell.classList.remove('simulation-maximized');document.querySelectorAll('.nav-item').forEach(a=>a.classList.toggle('active',a.getAttribute('href')===`#${page}`));const crumb=page==='home'?'Home':page==='missions'?'Workspace':config.title;document.querySelector('.breadcrumbs span:first-child').textContent=crumb;document.querySelector('.breadcrumbs .crumb-slash').style.display=isMission?'':'none';document.querySelector('.breadcrumbs b').textContent=isMission?(window.loadedMissionDraft ? window.loadedMissionDraft.name+' · Draft':'Venus in Motion'):'';if(page==='profile'||page==='settings'){
    displayPreferences(page);
    return;
  }
  if(page==='learn'){secondaryPage.innerHTML=upcomingPanel('Learn');secondaryPage.scrollTop=0;return;}
  if(page==='library'){
    secondaryPage.replaceChildren(missionLibrary);
    missionLibrary.hidden=false;
    document.querySelector('.breadcrumbs span:first-child').textContent='My workspace';
    secondaryPage.scrollTop=0;
    return;
  }
  if(page==='home')pageData.home.body=pageData.home.body.replace(/>Open (?:workspace|Venus sample)</,lastResult?'>Open workspace<':'>Open Venus sample<');
  if(!isMission)secondaryPage.innerHTML=`<div class="page-intro"><div><div class="section-kicker">${config.kicker}</div><h1>${config.title}</h1><p>${config.lead}</p></div><div class="page-date"><span class="live-dot"></span> YOUR ORBIT IS LOOKING GOOD</div></div>${config.body}`;secondaryPage.scrollTop=0}
document.querySelectorAll('.nav-item').forEach(a=>a.addEventListener('click',e=>{e.preventDefault();showAppPage(a.getAttribute('href').slice(1))}));
secondaryPage.addEventListener('click',e=>{const action=e.target.closest('[data-action]')?.dataset.action;if(action==='missions')showAppPage('missions');else if(action==='mars'){if(window.openLibraryMission)window.openLibraryMission('Mars Flyby');else showToast('Library is not available yet');}else if(action==='learn')showAppPage('learn')});
panel.addEventListener('click',e=>{
  if(e.target.closest('[data-closest]') && missionScene){
    showEncounter();return;
  }
  if(handleCopyClick(e))return;if(e.target.closest&&e.target.closest('[data-echo-edit]')){const b=e.target.closest('[data-echo-edit]');if(fillInputFromEntry(b.getAttribute('data-echo-edit')))return;}if(e.target.closest&&e.target.closest('[data-mass-default]')){applyMassDefault();return;}if(e.target.closest&&e.target.closest('[data-open-gmat]')){openInGmat();return;}const sug=e.target.closest('.suggestion');if(sug&&sug.dataset.prompt){renderTab('Chat');runScenario(sug.dataset.prompt);return;}const tab=e.target.closest('[data-tab]');if(tab)renderTab(tab.dataset.tab);if(e.target.closest('#resultsExport'))exportCSV();if(e.target.closest('[data-export]')){const b=e.target.closest('[data-export]');downloadExport(b.getAttribute('data-export'));return;}if(e.target.closest('[data-sweep-template]')){toggleSweepForm();return;}if(e.target.closest('[data-sweep-run]')){runSweepFromForm();return;}if(e.target.closest('[data-sweep-start]')){try{const pv=(document.querySelector('#sweepFormParam')||{}).value||'altitude';const vv=(document.querySelector('#sweepFormValues')||{}).value||'';const dv=(document.querySelector('#sweepFormDur')||{}).value||'';const bv=(document.querySelector('#sweepFormBase')||{}).value||'';runSweepFormValues(pv,vv,dv,bv);}catch(e2){}return;}if(e.target.closest('[data-followup-run]')){runFollowupFromForm();return;}});
function sweepFormValuesFromDom(){try{return {parameter:(document.querySelector('#sweepFormParam')||{}).value||'altitude',values:(document.querySelector('#sweepFormValues')||{}).value||'',duration:(document.querySelector('#sweepFormDur')||{}).value||'',base:(document.querySelector('#sweepFormBase')||{}).value||''};}catch(e){return {parameter:'altitude',values:'',duration:'',base:''};}}
function handleComposerClicks(e){
  try{
    const t=e&&e.target;if(!t||!t.closest)return false;
    if(t.closest('[data-sweep-template]')){toggleSweepForm();return true;}
    if(t.closest('[data-sweep-start]')){try{const v=sweepFormValuesFromDom();runSweepFormValues(v.parameter,v.values,v.duration,v.base);}catch(e2){}return true;}
  }catch(_){}
  return false;
}
try{const composer=document.querySelector('#chatComposer');if(composer)composer.addEventListener('click',handleComposerClicks);}catch(e){}
function syncSavePrompt(){const b=document.querySelector('#saveMission');if(b)b.disabled=!(promptInput.value.trim() || chatLog.at(-1)?.prompt);}
promptInput.addEventListener('input',syncSavePrompt);
setInterval(syncSavePrompt,500);
syncSavePrompt();
document.querySelector('#exportBtn').setAttribute('title','Download sample Venus orbit telemetry as CSV');
const globalDate=document.querySelector('#globalDate');
function renderGlobalDate(){const now=new Date();globalDate.children[0].textContent=new Intl.DateTimeFormat(undefined,{weekday:'short',day:'2-digit',month:'short',year:'numeric'}).format(now);globalDate.children[1].textContent=new Intl.DateTimeFormat(undefined,{hour:'2-digit',minute:'2-digit',hourCycle:document.body.dataset.clock==='24'?'h23':'h12'}).format(now);}
try{(function(){const tl=document.querySelector('.card-topline');if(!tl||tl.querySelector('#runBadge'))return;const b=document.createElement('span');b.id='runBadge';b.className='result-badge';b.textContent='SAMPLE';const tg=tl.querySelector('.view-toggle');if(tg)tg.before(b);else tl.appendChild(b);})();}catch(e){}
try{(function(){let q='';try{q=(typeof location!=='undefined'&&location.search)||'';}catch(e){}if(/(^|[?&])fixture=1(&|$)/.test(q)&&!useMock()){fetch('/sample-result').then(r=>{if(!r.ok)throw new Error('sample '+r.status);return r.json();}).then(job=>{const res=job&&(job.result||job);if(!res||!res.experiment)throw new Error('bad sample');lastResult=res;runFinished=true;setLiveStatusSafe('SIMULATION COMPLETE');renderRealRun();try{lastRunMeta={origin:'sample',elapsedSecs:null,jobId:null};document.querySelector('#runBadge').textContent='SAMPLE';updateProvenanceCaption();}catch(e){}renderTab(activeTab);updateTelemetry();refreshExportState();showToast('Sample run loaded - Results updated');}).catch(err=>{showToast('Could not load sample result');});}})();}catch(e){}
renderTab('Chat');setRunning(false);renderTime();renderGlobalDate();showAppPage('missions');
try{if(!useMock()&&typeof fetch!=='undefined'){fetch('/api/health').then(r=>r.json()).then(h=>{updateDemoBadge(!!(h&&h.mode==='demo'));openGmatOn=!!(h&&h.openInGmat);}).catch(()=>{});}}catch(e){}
setInterval(renderGlobalDate,60000);
/* Node test hook (browser ignores this: no `module` global). */
try{if(typeof module!=='undefined'&&module.exports){module.exports={BODY_TABLE: BODY_TABLE,bodyInfo:bodyInfo,numOrNull:numOrNull,pointRadiusKm:pointRadiusKm,pointSpeedKms:pointSpeedKms,pointAltKm:pointAltKm,keplerPeriodSecs:keplerPeriodSecs,smaForDisplay:smaForDisplay,periodText:periodText,fmtKm:fmtKm,fmtSecs:fmtSecs,fitOrbit:fitOrbit,trajectoryStats:trajectoryStats,axisTickT:axisTickT,chartSVG:chartSVG,stopText:stopText,manText:manText,forceText:forceText,apoapsisEccentricity:apoapsisEccentricity,telemetryInclinationDeg:telemetryInclinationDeg,escapeHtml:escapeHtml,liveBody:liveBody,updateDemoBadge:updateDemoBadge,copyToClipboard:copyToClipboard,handleCopyClick:handleCopyClick,loadScript:loadScript,REPLAY_TICK_MS:REPLAY_TICK_MS,REPLAY_FULL_RUN_SECONDS_AT_1X:REPLAY_FULL_RUN_SECONDS_AT_1X,replayAdvance:replayAdvance,SPEED_PRESETS:SPEED_PRESETS,DEFAULT_SPEED:DEFAULT_SPEED,clampSpeed:clampSpeed,applySpeed:applySpeed,loadStoredSpeed:loadStoredSpeed,formatSimRate:formatSimRate,updateSpeedReadout:updateSpeedReadout,formatGmatEpoch:formatGmatEpoch,frameName:frameName,epochTextAt:epochTextAt,spacecraftName:spacecraftName,eventSummary:eventSummary,eventMarkerFractions:eventMarkerFractions,renderEventMarkers:renderEventMarkers,exportEntries:exportEntries,exportMenu:exportMenu,topExportMenu:topExportMenu,toggleTopExportMenu:toggleTopExportMenu,downloadExport:downloadExport,budgetRow:budgetRow,sweepCompareBlock:sweepCompareBlock,sweepLauncher:sweepLauncher,runSweepFromForm:runSweepFromForm,followupCompareBlock:followupCompareBlock,followupLauncher:followupLauncher,runFollowupFromForm:runFollowupFromForm,looksLikeFollowup:looksLikeFollowup,runChatFollowup:runChatFollowup,runScenario:runScenario,runBrandNew:runBrandNew,parseSweepValues:parseSweepValues,runSweepFormValues:runSweepFormValues,sweepHasDuration:sweepHasDuration,looksLikeSweep:looksLikeSweep,parseSweepRequest:parseSweepRequest,runChatSweep:runChatSweep,toggleSweepForm:toggleSweepForm,handleComposerClicks:handleComposerClicks,handleExportMenuClick:handleExportMenuClick,paintGroundTrack:paintGroundTrack,openInGmat:openInGmat,__test__:{setResult:function(r){lastResult=r;},setError:function(e){lastError=e;},chat:function(){return chatLog;},clearChat:function(){chatLog=[];},echoEdit:fillInputFromEntry,setJob:function(j){lastJobId=j;},setOpenGmat:function(v){openGmatOn=!!v;},setScript:function(j,t){lastScript={jobId:j,text:t};},getResult:function(){return lastResult;},render:renderRealRun,draw:drawCraft,clear:clearRunDrawing,update:updateTelemetry,anim:function(t){animT=t;},demo:updateDemoBadge,paint:paintGroundTrack,epochParts:epochParts,provText:provenanceText,prov:updateProvenanceCaption,meta:function(m){lastRunMeta=m;},missingText:humanMissingList,offersMassDefault:offersMassDefault,massDefaultPrompt:massDefaultPrompt,applyMassDefault:applyMassDefault,run:function(p){runScenario(p);},metaFrom:metaFromResult,hide:hideView3D,show:showView3D,epoch:function(tt){updateEpochOverlay(tt);},frame:frameName,epochText:epochTextAt,fmtEpoch:formatGmatEpoch,craftName:spacecraftName,replay:replayAdvance,speed:function(){return speed;},applySpeed:applySpeed},BODY_POLE_RADEC:BODY_POLE_RADEC,BODY_OBLIQUITY_DEG:BODY_OBLIQUITY_DEG,poleDirFromRaDec:poleDirFromRaDec,frameTiltDeg:frameTiltDeg,inclToEquatorDeg:inclToEquatorDeg,inclToEquatorText:inclToEquatorText,frameEquatorTip:frameEquatorTip,frameEquatorNote:frameEquatorNote,inclCellsHTML:inclCellsHTML};}}catch(e){}
