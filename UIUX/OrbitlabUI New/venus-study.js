// Illustrative Venus scene only. A simulation replaces it with the existing
// trajectory renderer, including its native Three.js controls and data.
(() => {
 const host=document.querySelector('#orbitVisual');
 const canvas=document.createElement('canvas');
 canvas.id='venusStudy'; canvas.tabIndex=0;
 canvas.setAttribute('aria-label','Venus sample, not to scale. Drag or use arrow keys in 3D, plus or minus to zoom, Home to reset.');
 const ctx=canvas.getContext('2d');
 if(!ctx)return;
 host.prepend(canvas);
 let yaw=0, tilt=.54, zoom=1, drag=null, day=0;
 const tau=2*Math.PI;
 const clamp=(n,a,b)=>Math.min(b,Math.max(a,n));
 function draw(){
  const w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w||!h)return;
  const ratio=Math.min(2,devicePixelRatio||1);
  if(canvas.width!==Math.round(w*ratio)||canvas.height!==Math.round(h*ratio)){
   canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio);
  }
  ctx.setTransform(ratio,0,0,ratio,w*ratio/2,h*ratio/2);
  ctx.clearRect(-w/2,-h/2,w,h);
  const r=Math.min(w*.43,h*.83)*zoom, spatial=host.classList.contains('view-3d');
  const project=(a,s)=>{
   const x=s*Math.cos(a+yaw),y=s*Math.sin(a+yaw),z=spatial?y*Math.cos(tilt):0;
   const k=r/(1-.13*z);
   return [x*k,y*k*(spatial?Math.sin(tilt):.54)];
  };
  function ring(s,color,width){
   ctx.beginPath();
   for(let n=0;n<=180;n++)ctx.lineTo(...project(tau*n/180,s));
   ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();
  }
  for(let n=1;n<=10;n++)ring(n/10,'#89bce33a',.8);
  for(let j=0;j<24;j++){
   ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(...project(j*tau/24,1.06));
   ctx.strokeStyle='#8bbde128';ctx.lineWidth=.75;ctx.stroke();
  }
  ring(.44,'#7cabc9',1);ring(.32,'#82b3d380',1);
  ctx.setLineDash([4,4]);ring(.62,'#abcde0af',1);ctx.setLineDash([]);
  ring(.44,'#72e5ed',1.7);
  function sphere(x,y,size,light,dark,label){
   const g=ctx.createRadialGradient(x-size*.36,y-size*.35,0,x,y,size);
   g.addColorStop(0,light);g.addColorStop(1,dark);
   ctx.fillStyle=g;ctx.beginPath();ctx.arc(x,y,size,0,tau);ctx.fill();
   ctx.font='10px Segoe UI, sans-serif';ctx.fillStyle='#d8e9fa';
   const dx=x>0&&x+size+50>w/2?-size-40:size+6;
   ctx.fillText(label,x+dx,y+4);
  }
  const glow=ctx.createRadialGradient(0,0,0,0,0,60);
  glow.addColorStop(0,'#ffb453bb');glow.addColorStop(1,'#ff913000');
  ctx.fillStyle=glow;ctx.fillRect(-60,-60,120,120);
  sphere(0,0,clamp(r*.055,7,20),'#fffdd0','#ffa444','SUN');
  sphere(...project(-.73-day*tau/88,.32),3,'#d3cdc6','#756c68','Mercury');
  sphere(...project(2.7-day*tau/365.25,.62),5,'#b2dbfa','#244275','Earth');
  sphere(...project(-.17-day*tau/224.7,.44),8,'#ffdbab','#805134','VENUS');
 }
 function adjust(dx,dy,scale=1){
  yaw+=dx;tilt=clamp(tilt+dy,.1,1.57);zoom=clamp(zoom*scale,.55,2.4);draw();
 }
 canvas.onpointerdown=e=>{
  if(!host.classList.contains('view-3d'))return;
  canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY];
 };
 canvas.onlostpointercapture=()=>drag=null;
 canvas.onpointermove=e=>{
  if(!drag)return;
  adjust((e.clientX-drag[0])*.009,(e.clientY-drag[1])*.007);
  drag=[e.clientX,e.clientY];
 };
 canvas.onwheel=e=>{e.preventDefault();adjust(0,0,Math.exp(-e.deltaY*.001))};
 canvas.onkeydown=e=>{
  const keys={ArrowLeft:[-.1,0],ArrowRight:[.1,0],ArrowUp:[0,.1],ArrowDown:[0,-.1],'+':[0,0,1.1],'-':[0,0,.9]};
  if(e.key==='Home'){yaw=0;tilt=.54;zoom=1;draw()}
  else if(keys[e.key])adjust(...keys[e.key]);else return;
  e.preventDefault();
 };
 const resize=new ResizeObserver(draw);resize.observe(host);
 document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',draw));
 window.venusSample={
  update(t){day=t;draw()},
  dispose(){resize.disconnect();canvas.remove();window.venusSample=null}
 };
 draw();
})();
