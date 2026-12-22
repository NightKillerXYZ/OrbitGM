// Coordinates in mission km. Apply the viewer's frame rotation only at the render boundary.
function createObserver(S,container,deps,render,material,R){
 const {THREE:T,camera:cam,world,canvasEl:canvas,controls,tele,lineTimes:times}=S;
 const vec=()=>new T.Vector3(), origin=vec(), craft=vec(), moon=vec();
 const lunar=S.rows.length===tele.length && S.rows.every(p=>Array.isArray(p.moon)&&p.moon.length>=3&&p.moon.slice(0,3).every(Number.isFinite));
 const toScene=p=>world.localToWorld(p.clone()), local=p=>world.worldToLocal(p.clone());
 const root=document.createElement('div');
 root.className='observer';
 root.innerHTML=`<div class="obBar"><button data-mode="overview">Overview</button><button data-mode="pick">Perspective</button><button data-mode="follow" title="Follow spacecraft">Follow</button>
 ${lunar&&deps.closest?'<button data-nearest title="Show closest approach">Closest approach</button>':''}<button data-options title="Overview options" aria-label="Overview options">⚙</button></div>
 <div class="obOrigins" role="group" aria-label="Perspective origin">
 <button data-from="follow">From spacecraft</button>
 <button data-from="chase">Chase spacecraft</button>
 <button data-from="body"></button>
 ${lunar?'<button data-from="luna">From Moon</button>':''}
 <button data-from="pick">From a point in space</button></div>
 <div class="obChase"></div><div class="obPick"><span>Click anywhere · 100% is the plane through the view centre</span>
 <div>Nearer <input aria-label="Observer depth" type="range" min="5" max="200" value="100"> Farther <output></output> <button data-enter disabled>Enter</button></div></div>
 <div class="obLook"><label>Look at <select><option value="planet"></option>${lunar?'<option value="moon">Moon</option>':''}<option value="craft">Spacecraft</option><option value="horizon">Forward horizon</option><option value="manual">Free look</option></select></label> · Drag to look around</div>
 <button class="obCustomise" aria-expanded="false" hidden>Customise spacecraft</button>
 <form class="obEditor" hidden>
 <fieldset><legend>Spacecraft appearance</legend>
 <label>Style <select name="style"><option value="satellite">Satellite</option><option value="probe">Probe</option><option value="capsule">Capsule</option></select></label>
 <label>Colour <input type="color" name="colour"></label>
 <label>Display name <input name="name" maxlength="24" placeholder="Optional" autocomplete="off"></label>
 <small>Appearance only — does not change the simulation.</small>
 <div class="obFeedback" role="status"></div>
 <div><button type="button" data-reset>Reset</button> <button type="button" data-cancel>Cancel</button> <button type="submit">Apply</button></div>
 </fieldset></form><div class="obName" hidden></div><div class="obTime"></div><div class="obMark"></div><div class="obBody"></div><div class="obMoon">Moon</div><div class="obCraft">Spacecraft</div>`;
 container.append(root);
 const $=s=>root.querySelector(s), look=$('select'), depth=$('input'), enter=$('[data-enter]');
 const bodyName=S.body==='Luna'?'Moon':S.body;
 $('[data-from="body"]').textContent='From '+bodyName;
 look.options[0].textContent=bodyName;
 $('.obBody').textContent=S.body;
 const tangent=vec();
 let mode='overview',t=0,point=null,ray=null,base=0,saved=null,down=null,dead=false;
 const hidden=new Map(), events=new AbortController();
 let globe;
 if(lunar){
   globe=new T.Mesh(new T.SphereGeometry(1737.4,64,40),new T.MeshStandardMaterial({color:0xbdbbbc}));
   world.add(globe);
   material(T,'Moon').then(m=>{
     if(!m)return;
     if(dead){m.map?.dispose();m.dispose();return;}
     globe.material.dispose();globe.material=m;render();
   });
 }
 const isOrigin=m=>['free','follow','body','luna','chase'].includes(m);
 const inside=()=>isOrigin(mode);
 // Pick the sub-spacecraft direction once. Keep it fixed in the body's rendered
 // frame. The secondary Moon has translation data only, no attitude model.
 const height=10;
 let anchor=null;
 function bodyEye(){
   const secondary=mode==='luna', mesh=secondary?globe:S.bodyMesh;
   const center=secondary?moon:origin, distance=(secondary?1737.4:R)+height;
   if(!anchor){
     const direction=craft.clone().sub(center);
     if(!direction.lengthSq())direction.set(1,0,0);
     anchor={direction:direction.normalize(),offset:null};
   }
   const radial=center.clone().addScaledVector(anchor.direction,distance);
   if(!mesh)return radial;
   if(!anchor.offset)anchor.offset=mesh.worldToLocal(toScene(radial));
   const current=local(mesh.localToWorld(anchor.offset.clone()));
   return current.sub(center).setLength(distance).add(center);
 }
 const km=x=>x.toLocaleString('en-US',{maximumFractionDigits:1})+' km';
 let ship,frames,frame=new T.Quaternion(),yaw=0,pitch=.24,metres=54;
 // Appearance belongs to this viewer only. Never write it into a mission.
 const editor=$('.obEditor'),customise=$('.obCustomise'),caption=$('.obName');
 const defaults={style:'satellite',colour:'#f7ad40',name:''};
 const storageKey='orbitlab.beta.appearance.v1';
 const cleanName=value=>typeof value==='string'
   ?value.normalize('NFC').replace(/[^\p{L}\p{M}\p{N} ._-]/gu,'').trim().replace(/ +/g,' ').slice(0,24).trim():'';
 function clean(data){
   const name=cleanName(data?.name);
   return {style:['satellite','probe','capsule'].includes(data?.style)?data.style:defaults.style,
     colour:typeof data?.colour==='string'&&/^#[0-9a-f]{6}$/i.test(data.colour)?data.colour:defaults.colour,
     name:/[\p{L}\p{N}]/u.test(name)?name:''};
 }
 let savedStyle=defaults,appearance=defaults;
 function changeStyle(next){
   const rebuild=appearance.style!==next.style||appearance.colour!==next.colour;
   appearance=next;
   caption.textContent=next.name;
   if(ship&&rebuild){
     world.remove(ship);
     ship.traverse(o=>{o.geometry?.dispose();o.material?.dispose();});
     ship=chaseSatellite(T,appearance);world.add(ship);
     ship.position.copy(craft);ship.quaternion.copy(frame);ship.visible=mode==='chase';
   }
   if(mode==='chase')render();
 }
 const fields=editor.elements;
 function closeEditor(){
   editor.hidden=true;
   customise.setAttribute('aria-expanded','false');
   changeStyle(savedStyle);
 }
 function preview(){
   const draft=clean(Object.fromEntries(new FormData(editor)));
   $('.obFeedback').textContent=draft.name!==fields.namedItem('name').value?
     (draft.name?'Will display “'+draft.name+'”':'Using default label'):'';
   changeStyle(draft);
 }
 customise.onclick=()=>{
   if(!editor.hidden){closeEditor();return;}
   for(const k of Object.keys(defaults))fields.namedItem(k).value=savedStyle[k];
   $('.obFeedback').textContent='';
   editor.hidden=false;customise.setAttribute('aria-expanded','true');
 };
 editor.oninput=preview;
 editor.onkeydown=e=>{if(e.key==='Escape')closeEditor();};
 $('[data-cancel]').onclick=closeEditor;
 async function saveStyle(next){
   const api=window.pywebview?.api;
   $('fieldset').disabled=true;
   try{
     if(api?.save_appearance)await api.save_appearance(next);
     else localStorage.setItem(storageKey,JSON.stringify(next));
     if(dead)return;
     savedStyle=next;closeEditor();
   }catch{
     $('.obFeedback').textContent='Could not save locally. Try again.';
   }finally{$('fieldset').disabled=false;}
 }
 editor.onsubmit=e=>{e.preventDefault();preview();saveStyle(appearance);};
 $('[data-reset]').onclick=()=>saveStyle(defaults);
 async function restoreStyle(){
   customise.disabled=true;
   try{
     const api=window.pywebview?.api;
     const data=api?.load_appearance?await api.load_appearance():JSON.parse(localStorage.getItem(storageKey));
     if(!dead)changeStyle(savedStyle=clean(data));
   }catch{/* Leave the default available if the preferences are unreadable. */}
   finally{customise.disabled=false;}
 }
 restoreStyle();
 function chaseEye(){
   const offset=vec().set(Math.sin(yaw)*Math.cos(pitch),Math.sin(pitch),-Math.cos(yaw)*Math.cos(pitch))
     .applyQuaternion(frame).multiplyScalar(metres/1000);
   const eye=craft.clone().add(offset);
   // Project a low camera back outside either reference sphere.
   function guard(center,r){
     const normal=craft.clone().sub(center).normalize();
     if(eye.distanceTo(center)<r+.005){
       const side=offset.clone().projectOnPlane(normal);
       if(side.lengthSq()<1e-15)side.crossVectors(normal,Math.abs(normal.z)<.9?vec().set(0,0,1):vec().set(1,0,0));
       eye.copy(craft).addScaledVector(normal,.006).addScaledVector(side.normalize(),Math.sqrt(offset.lengthSq()-.006**2));
     }
   }
   guard(origin,R);
   if(lunar)guard(moon,1737.4);
   return eye;
 }
 function chaseAim(eye){
   const up=vec().set(-Math.sin(yaw)*Math.sin(pitch),Math.cos(pitch),Math.cos(yaw)*Math.sin(pitch)).applyQuaternion(frame);
   cam.up.copy(toScene(up).sub(toScene(origin))).normalize();
   cam.lookAt(toScene(craft));
   cam.updateMatrixWorld();
   $('.obChase').textContent='Drag to orbit · Wheel to zoom · '+metres+' m '+(lunar?'(Moon-relative) ':'')+' · Illustrative craft';
 }
 function aim(){
   if(!inside())return;
   const eye=mode==='chase'?chaseEye():mode==='free'?point:mode==='follow'?craft:bodyEye();
   cam.position.copy(toScene(eye));
   const clearance=Math.min(eye.length()-R,lunar?eye.distanceTo(moon)-1737.4:Infinity);
   // Guard depth precision at inter-body distances without clipping a nearby surface.
   cam.near=Math.max(.001,Math.min(clearance*.01,eye.distanceTo(craft)*.1||Infinity,100));
   cam.updateProjectionMatrix();
   if(mode==='chase')return chaseAim(eye);
   const target={planet:origin,moon,craft}[look.value];
   if(look.value==='horizon'){
     cam.up.copy(cam.position).normalize();
     cam.lookAt(toScene(craft.clone().add(tangent)));
   }else if(target){
     cam.up.set(0,0,1);
     cam.lookAt(toScene(target));
   }
   cam.updateMatrixWorld();
 }
 function project(p){return toScene(p).project(cam);}
 function label(el,p,show){
   const v=project(p);
   el.hidden=!(show&&Math.abs(v.x)<1&&Math.abs(v.y)<1&&Math.abs(v.z)<=1);
   el.style.left=(50+50*v.x)+'%';el.style.top=(50-50*v.y)+'%';
 }
 function paint(){
   cam.updateMatrixWorld();
   // A line through the eye clips across the horizon. Only draw it from exterior views.
   if(ship)ship.visible=mode==='chase';
   for(const run of S.runs){
     run.bright.visible=mode!=='follow'&&mode!=='chase';
     run.faint.visible=run.bright.visible&&S.showFull;
   }
   if(inside()){
     // Retain physical spheres, rings and measured trajectory lines. Hide symbolic geometry.
     for(const obj of world.children){
       if(obj===ship||obj===S.bodyTilt||obj===S.bodyMesh||obj===globe||S.runs.some(r=>obj===r.bright||obj===r.faint))continue;
       if(!hidden.has(obj))hidden.set(obj,obj.visible);
       obj.visible=false;
     }
     if(S.glow)S.glow.visible=false;
     if(S.axisObjs?.group)S.axisObjs.group.visible=false;
     if(S.axisObjs?.meridian)S.axisObjs.meridian.visible=false;
   }
   label($('.obMark'),point||origin,mode==='pick'&&point);
   const eye=local(cam.position);
   function blocked(p,c,r){
     const path=p.clone().sub(eye), offset=c.clone().sub(eye);
     const u=Math.min(1,Math.max(0,offset.dot(path)/path.lengthSq()));
     return path.multiplyScalar(u).distanceTo(offset)<r;
   }
   label($('.obBody'),origin,mode!=='follow'&&lunar&&!blocked(origin,moon,1737.4));
   label($('.obMoon'),moon,mode!=='follow'&&lunar&&!blocked(moon,origin,R));
   const obscured=blocked(craft,origin,R)||(lunar&&blocked(craft,moon,1737.4));
   $('.obCraft').textContent=obscured?'Spacecraft · behind body':'Spacecraft';
   $('.obCraft').classList.toggle('behind',obscured);
   label($('.obCraft'),craft,inside()&&mode!=='follow'&&mode!=='chase');
 }
 function sync(time){
   t=time;
   let i=0;
   while(i<times.length-2&&times[i+1]<t)i++;
   const j=Math.min(i+1,times.length-1), f=Math.max(0,Math.min(1,(t-times[i])/(times[j]-times[i]||1)));
   craft.fromArray(tele[i]).lerp(vec().fromArray(tele[j]),f);
   if(mode==='chase'){
     if(!ship){
       ship=chaseSatellite(T,appearance);world.add(ship);
       // A lunar flyby approaches a moving target. Define the trailing
       // direction in its translating frame, keeping the actual inertial positions.
       const path=lunar?tele.map((p,k)=>p.map((x,n)=>x-S.rows[k].moon[n])):tele;
       frames=chaseFrames(T,path,lunar);
     }
     frame.copy(frames[i]).slerp(frames[j],f);
     ship.position.copy(craft);
     ship.quaternion.copy(frame);
   }
   // Centre the local limb, using the direction of travel projected onto the tangent plane.
   const up=craft.clone().normalize();
   tangent.fromArray(tele[j]).sub(vec().fromArray(tele[i])).projectOnPlane(up);
   if(tangent.lengthSq()<1e-14)tangent.crossVectors(up,Math.abs(up.z)<.9?new T.Vector3(0,0,1):new T.Vector3(1,0,0));
   const ratio=Math.min(1,R/craft.length());
   tangent.normalize().multiplyScalar(ratio).addScaledVector(up,-Math.sqrt(1-ratio*ratio));
   if(lunar){
     moon.fromArray(S.rows[i].moon).lerp(vec().fromArray(S.rows[j].moon),f);
     globe.position.copy(moon);
   }
   aim();
   const range=craft.distanceTo(moon);
   $('.obTime').textContent=deps.clock(t)+(lunar?' UTC':'')+(lunar?' · Craft to Moon centre '+km(range)+' · Alt '+km(range-1737.4):'')+
    (inside()?'':' · Icons enlarged')+
    (mode==='body'||mode==='luna'?' · Observer '+height+' km above '+(mode==='body'?bodyName:'Moon'):'');
 }
 function setMode(next){
   down=null;
   if(next==='pick')deps.pause();
   if(!inside()&&isOrigin(next)){
     saved={position:cam.position.clone(),orientation:cam.quaternion.clone(),near:cam.near,far:cam.far};
     cam.near=.01;cam.far=Math.max(S.maxR*100,cam.position.length()*10);cam.updateProjectionMatrix();
   }
   if(!editor.hidden)closeEditor();
   customise.hidden=caption.hidden=next!=='chase';
   mode=next;
   anchor=null;
   if(!inside()&&saved){
     cam.up.set(0,0,1);cam.position.copy(saved.position);cam.quaternion.copy(saved.orientation);
     cam.near=saved.near;cam.far=saved.far;cam.updateProjectionMatrix();saved=null;
     for(const [o,visible] of hidden)o.visible=visible;
     hidden.clear();
     if(S.glow)S.glow.visible=true;
     if(S.axisObjs?.group)S.axisObjs.group.visible=S.showAxes;
     if(S.axisObjs?.meridian)S.axisObjs.meridian.visible=S.showAxes;
     if(S.model&&S.craft)S.craft.visible=false;
   }
   controls.enabled=mode==='overview';
   canvas.style.cursor=mode==='pick'?'crosshair':inside()?'grab':'';
   container.querySelector('#view3dUI')?.classList.remove('open');
   $('[data-options]').hidden=!controls.enabled;
   $('.obOrigins').hidden=mode==='overview';
   for(const b of root.querySelectorAll('[data-from]'))b.setAttribute('aria-pressed',String(b.dataset.from===(mode==='free'?'pick':mode)));
   $('.obPick').hidden=mode!=='pick';$('.obLook').hidden=!inside()||mode==='chase';
   $('.obChase').hidden=mode!=='chase';
   if(mode==='chase'){yaw=0;pitch=lunar ? .14 : .24;metres=54;}
   for(const b of root.querySelectorAll('[data-mode]'))b.setAttribute('aria-pressed',String(b.dataset.mode===(mode==='overview'||mode==='follow'?mode:'pick')));
   if(mode==='pick'){point=ray=null;depth.value=100;enter.disabled=true;$('output').textContent='100%';}
   $('option[value="craft"]').disabled=mode==='follow';
   $('option[value="horizon"]').disabled=mode!=='follow';
   look.value=mode==='follow'?(lunar?'moon':'horizon'):'craft';
   sync(t);render();
 }
 function adjust(){
   deps.pause();
   $('output').textContent=depth.value+'%';
   if(!ray)return;
   const distance=base*depth.value/100;
   point=local(cam.position.clone().addScaledVector(ray,distance));
   enter.disabled=point.length()<=R||(lunar&&point.distanceTo(moon)<=1737.4);
   $('output').textContent+=enter.disabled?' · Inside body': ' · '+km(distance);
   render();
 }
 function pick(e){
   deps.pause();
   const r=canvas.getBoundingClientRect();
   if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)return;
   cam.updateMatrixWorld();
   ray=new T.Vector3(2*(e.clientX-r.left)/r.width-1,1-2*(e.clientY-r.top)/r.height,.5).unproject(cam).sub(cam.position).normalize();
   const normal=cam.getWorldDirection(vec());
   base=controls.target.clone().sub(cam.position).dot(normal)/ray.dot(normal);
   adjust();
 }
 function on(name,fn){canvas.addEventListener(name,fn,{signal:events.signal});}
 on('pointerdown',e=>{
   if(!e.isPrimary){down=null;return;}
   if(controls.enabled||e.button!==0)return;
   down={id:e.pointerId,x:e.clientX,y:e.clientY};canvas.setPointerCapture(e.pointerId);
 });
 on('pointermove',e=>{
   if(down?.id!==e.pointerId)return;
   const dx=e.clientX-down.x,dy=e.clientY-down.y;
   if(mode==='pick'){if(Math.hypot(dx,dy)>5)down=null;return;}
   if(!dx&&!dy)return;
   down.x=e.clientX;down.y=e.clientY;
   if(mode==='chase'){
     yaw+=dx*.008;pitch=Math.max(-1.5,Math.min(1.5,pitch+dy*.008));
     aim();render();return;
   }
   look.value='manual';cam.rotateY(-dx*.005);cam.rotateX(-dy*.005);render();
 });
 canvas.addEventListener('wheel',e=>{
   if(mode!=='chase'||!e.deltaY)return;
   e.preventDefault();
   metres=Math.max(24,Math.min(200,Math.round(metres*Math.exp(.15*Math.sign(e.deltaY)))));
   aim();render();
 },{passive:false,signal:events.signal});
 on('pointercancel',()=>down=null);
 on('pointerup',e=>{
   if(down?.id===e.pointerId&&mode==='pick'&&Math.hypot(e.clientX-down.x,e.clientY-down.y)<=5)pick(e);
   down=null;
 });
 for(const b of root.querySelectorAll('[data-from]'))b.onclick=()=>setMode(b.dataset.from);
 for(const b of root.querySelectorAll('[data-mode]'))b.onclick=()=>setMode(b.dataset.mode);
 $('[data-options]').onclick=()=>container.querySelector('#view3dUI')?.classList.toggle('open');
 if($('[data-nearest]'))$('[data-nearest]').onclick=deps.closest;
 enter.onclick=()=>{adjust();if(!enter.disabled)setMode('free');};depth.oninput=adjust;look.onchange=()=>{aim();render();};
 setMode('overview');
 return {sync,paint,overview:()=>setMode('overview'),encounter:()=>setMode('follow'),
 state:()=>({mode,t,appearance:{...appearance},fov:cam.fov,bodyRadius:R,chaseModel:!!ship?.visible,craftVisible:[ship,S.craft,S.model,S.craftLabel].some(o=>o?.visible)||!$('.obCraft').hidden,moonRadius:globe?.geometry.parameters.radius,position:local(cam.position).toArray(),point:point?.toArray(),craft:craft.toArray(),moon:lunar?moon.toArray():null,bodyNdc:project(origin).toArray(),craftNdc:project(craft).toArray(),moonNdc:lunar?project(moon).toArray():null}),
 dispose(){dead=true;events.abort();root.remove();controls.enabled=true;canvas.style.cursor='';}};
}

// Illustrative satellite. Dimensions in metres, local +Z along flight.
function chaseSatellite(T,appearance){
 const ship=new T.Group();
 ship.scale.setScalar(.001);
 function part(geometry,color,x,y,z){
   const mesh=new T.Mesh(geometry,new T.MeshStandardMaterial({color,emissive:color,emissiveIntensity:.22,roughness:.6,metalness:.15}));
   mesh.position.set(x,y,z);ship.add(mesh);return mesh;
 }
 const box=(w,h,d,...rest)=>part(new T.BoxGeometry(w,h,d),...rest);
 const silver=0xeaf5ff,gold=Number.parseInt(appearance.colour.slice(1),16);
 const trim=gold===0xf7ad40?silver:gold;
 if(appearance.style==='probe'){
   // High-gain antenna, instrument bus and three sensor booms.
   part(new T.CylinderGeometry(1.6,1.6,2.8,8),gold,0,0,0).rotation.x=Math.PI/2;
   for(let i=0;i<3;i++){
     const a=i*Math.PI*2/3,x=Math.sin(a),y=Math.cos(a);
     box(.17,5.1,.17,silver,x*2.6,y*2.6,0).rotation.z=-a;
     box(.75,.85,.8,gold,x*5,y*5,0).rotation.z=-a;
   }
   const dish=part(new T.SphereGeometry(4.6,36,16,0,Math.PI*2,0,.72),silver,0,0,-5.8);
   dish.rotation.x=Math.PI/2;dish.material.side=T.DoubleSide;
   part(new T.TorusGeometry(3.03,.13,8,48),gold,0,0,-2.34);
   box(.15,.15,2.6,0x455269,0,0,-2.45);
   part(new T.SphereGeometry(.42,16,12),gold,0,0,-3.8);
   return ship;
 }
 if(appearance.style==='capsule'){
   const hull=(front,rear,length,color,z)=>{
     part(new T.CylinderGeometry(front,rear,length,40),color,0,0,z).rotation.x=Math.PI/2;
   };
   hull(1.15,3.1,4.5,silver,.8);
   hull(3.15,3.3,1.3,gold,-2.1);
   hull(2.55,2.55,.16,0x29323f,-2.82);
   part(new T.TorusGeometry(1.7,.16,8,40),gold,0,0,-2.93);
   hull(1.1,1.1,.5,0x71859c,3.2);
   for(const side of [-1,1])box(.75,.25,.8,0x194c70,side*.65,2,.6).rotation.x=-.4;
   return ship;
 }
 box(2.1,1.9,3,gold,0,0,0);
 box(2.18,2,1.55,trim,0,0,-.3);
 box(1.5,.25,1.2,0x56677b,0,1.05,0);
 box(4,.16,.16,silver,0,0,0);
 for(const sign of [-1,1]){
   box(4.45,.1,2.24,trim,sign*3.9,0,0);
   for(let i=0;i<6;i++)for(let j=0;j<3;j++){
     box(.695,.13,.69,(i+j)%2?0x2058bd:0x377ad6,sign*(2.075+i*.73),0,(j-1)*.72);
   }
   for(const y of [-.48,.48]){
     const nozzle=part(new T.CylinderGeometry(.33,.21,.5,20),0x556475,sign*.52,y,-1.74);
     nozzle.rotation.x=-Math.PI/2;
     part(new T.CircleGeometry(.26,20),0x152437,sign*.52,y,-2).rotation.y=Math.PI;
   }
 }
 return ship;
}

// Transport the up axis in sample order so scrubbing and playback agree even
// at radial flight, pauses or an endpoint. Use the previous basis at rest.
function chaseFrames(T,tele,lunar=false){
 const v=()=>new T.Vector3(), frames=[];
 let forward=null,up=null;
 for(let i=0;i<tele.length;i++){
   const dir=v().fromArray(tele[Math.min(i+1,tele.length-1)])
     .sub(v().fromArray(tele[Math.max(i-1,0)]));
   if(dir.lengthSq()<1e-16){
     if(forward){frames.push(frames[i-1]);continue;}
     const next=tele.find(p=>v().fromArray(p).distanceToSquared(v().fromArray(tele[0]))>1e-16);
     if(next)dir.fromArray(next).sub(v().fromArray(tele[0]));
     else dir.set(1,0,0);
   }
   dir.normalize();
   if(forward)up.applyQuaternion(new T.Quaternion().setFromUnitVectors(forward,dir));
   else {
     up=v().fromArray(tele[i]).normalize();
     // Above the approach plane on lunar encounters, radial up in low orbit.
     if(lunar)up.cross(dir);
   }
   up.projectOnPlane(dir);
   if(up.lengthSq()<1e-10)up.set(0,Math.abs(dir.z)>.9?1:0,Math.abs(dir.z)>.9?0:1).projectOnPlane(dir);
   up.normalize();
   const right=v().crossVectors(up,dir).normalize();
   frames.push(new T.Quaternion().setFromRotationMatrix(new T.Matrix4().makeBasis(right,up,dir)));
   forward=dir;
 }
 return frames;
}
