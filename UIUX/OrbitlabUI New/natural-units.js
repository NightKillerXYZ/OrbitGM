
(function(root){
'use strict';
// NIST CODATA 2022; exact SI definitions. Never modify source experiment/telemetry.
const C=299792458,Q=1.602176634e-19,H=6.62607015e-34/(2*Math.PI*Q),L=1/(H*C),T=1/H,M=C*C/Q;
const specs={
 'km':[1000*L,'eV⁻¹','length','km'],'m':[L,'eV⁻¹','length','m'],'million km':[1e9*L,'eV⁻¹','length','million km'],'au':[149597870700*L,'eV⁻¹','length','AU'],
 's':[T,'eV⁻¹','time','s'],'min':[60*T,'eV⁻¹','time','min'],'h':[3600*T,'eV⁻¹','time','h'],'d':[86400*T,'eV⁻¹','time','d'],
 'kg':[M,'eV','mass','kg'],'g':[M/1000,'eV','mass','g'],'tonnes':[M*1000,'eV','mass','tonnes'],
 'km/s':[1000/C,'eV⁰','speed','km/s'],'m/s':[1/C,'eV⁰','speed','m/s'],'km/h':[1000/(3600*C),'eV⁰','speed','km/h'],
 '°':[Math.PI/180,'eV⁰','angle','degrees'],'rad':[1,'eV⁰','angle','rad'],
 'm²':[L*L,'eV⁻²','area','m²'],'km²':[1e6*L*L,'eV⁻²','area','km²'],'m³':[L**3,'eV⁻³','volume','m³'],'km³':[1e9*L**3,'eV⁻³','volume','km³'],
 'm/s²':[H/C,'eV','acceleration','m/s²'],'km/s²':[1000*H/C,'eV','acceleration','km/s²'],
 'km²/s²':[(1000/C)**2,'eV⁰','specific-energy','km²/s²'],'km³/s²':[(1000*L)**3/T**2,'eV⁻¹','gravitational-parameter','km³/s²'],
 'kg/m³':[M/L**3,'eV⁴','density','kg/m³'],'n':[1/(Q*L),'eV²','force','N'],'j':[1/Q,'eV','energy','J'],'w':[H/Q,'eV²','power','W'],'pa':[1/(Q*L**3),'eV⁴','pressure','Pa']
};
const aliases={'kilometres':'km','kilometers':'km','metres':'m','meters':'m','seconds':'s','second':'s','secs':'s','sec':'s','minutes':'min','minute':'min','mins':'min','hours':'h','hour':'h','hrs':'h','hr':'h','days':'d','day':'d','kilograms':'kg','kilogram':'kg','grams':'g','gram':'g','tonne':'tonnes','degrees':'°','degree':'°','deg':'°','radians':'rad','radian':'rad','square metres':'m²','square meters':'m²','m^2':'m²','km^2':'km²','m^3':'m³','km^3':'km³','m/s^2':'m/s²','km/s^2':'km/s²','km^2/s^2':'km²/s²','km^3/s^2':'km³/s²','kg/m^3':'kg/m³'};
const norm=u=>String(u).toLowerCase().trim().replace(/\s+/g,' ');
const get=u=>specs[aliases[norm(u)]||norm(u)]||null;
const supers='⁰¹²³⁴⁵⁶⁷⁸⁹';
const superText=n=>String(n).replace(/-/g,'⁻').replace(/\d/g,d=>supers[Number(d)]);
const powerParts=(n,p=7)=>{if(!Number.isFinite(n))return {mantissa:'',power:'0'};if(n===0)return {mantissa:'0',power:'0'};const [m,e]=n.toExponential(p-1).split('e');return {mantissa:String(Number(m)),power:String(Number(e))};};
const scientific=(n,p=5)=>{if(!Number.isFinite(n))return 'n/a';const {mantissa,power}=powerParts(n,p);return n===0||power==='0'?mantissa:mantissa+' × 10'+superText(power);};
const compact=n=>Number.isFinite(n)?String(Number(n.toPrecision(15))):'n/a';
const convert=(n,u)=>get(u)?Number(n)*get(u)[0]:Number(n);
const inverse=(n,u)=>get(u)?Number(n)/get(u)[0]:Number(n);
const toLabel=u=>get(u)?.[1]||u;
const pattern=Object.keys({...specs,...aliases}).sort((a,b)=>b.length-a.length).map(s=>s.replace(/[-/\\^$*+?.()|[\]{}]/g,'\\$&')).join('|');
const number='[+-]?(?:\\d{1,3}(?:,\\d{3})+|\\d+)(?:\\.\\d+)?(?:[eE][+-]?\\d+)?';
const quantity=new RegExp('(?<![\\w.])('+number+')\\s*('+pattern+')(?![\\w/²³⁻])','gi');
const tagged=new RegExp('('+number+')(?:\\s*[×x]\\s*10(?:\\^([+-]?\\d+)|([⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹]+)))?\\s*eV(?:[⁻⁰¹²³⁴]+|\\^-?\\d+)?\\s*\\[([^\\]]+)\\]','gi');
const exactPrompts=new Map();
let enabled=false;
function text(s,input=false){
 const original=String(s);
 const result=original.replace(quantity,(whole,n,u)=>{
  if((whole==='2D'||whole==='3D'))return whole;
  const a=get(u),v=Number(n.replace(/,/g,''))*a[0];if(!Number.isFinite(v))return whole;
  return scientific(v,input?7:5)+' '+a[1]+(input?' ['+a[2]+']':'');
 }).replace(/\bDAY\s+([\d.]+)/g,(_,n)=>'T+ '+scientific(Number(n)*86400*T)+' eV⁻¹')
 .replace(/T\+(\d+):(\d{2}):(\d{2})/g,(_,h,m,s)=>'T+ '+scientific((Number(h)*3600+Number(m)*60+Number(s))*T)+' eV⁻¹');
 if(input&&result!==original){exactPrompts.set(result,original);if(exactPrompts.size>200)exactPrompts.delete(exactPrompts.keys().next().value);}
 return result;
}
function standardPrompt(s){
 const raw=String(s);if(exactPrompts.has(raw))return exactPrompts.get(raw);
 return raw.replace(tagged,(all,n,pow,sup,tag)=>{
  const at=tag.indexOf(':');
  const kind=at<0?tag:tag.slice(0,at);
  const canonical={length:'km',time:'seconds',mass:'kg',speed:'km/s',angle:'degrees',area:'m²',volume:'m³',acceleration:'m/s²','specific-energy':'km²/s²','gravitational-parameter':'km³/s²',density:'kg/m³',force:'N',energy:'J',power:'W',pressure:'Pa'};
  const unit=at<0?canonical[kind]:tag.slice(at+1),a=get(unit);
  if(!a||a[2]!==kind)return all;
  return String(Number(((Number(n.replace(/,/g,''))*10**Number(pow||String(sup||'0').replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹]/g,d=>String(supers.indexOf(d))).replace('⁻','-').replace('⁺','+')))/a[0]).toPrecision(12)))+' '+(aliases[norm(unit)]?unit:a[3]);
 });
}
const fields={dryMassKg:'kg',massKg:'kg',fuelKg:'kg',propellantKg:'kg',semiMajorAxisKm:'km',periapsisAltitudeKm:'km',apoapsisAltitudeKm:'km',targetOrbitRadiusKm:'km',radiusKm:'km',altitudeKm:'km',distanceKm:'km',xKm:'km',yKm:'km',zKm:'km',vxKmS:'km/s',vyKmS:'km/s',vzKmS:'km/s',deltaVVectorKmS:'km/s',deltaVKmS:'km/s',totalDeltaVKmS:'km/s',dragAreaM2:'m²',srpAreaM2:'m²',stepSizeSecs:'s',ephemerisStepSecs:'s',elapsedSecs:'s',elapsedSeconds:'s',ispSecs:'s',assumeIspSecs:'s',inclinationDeg:'°',raanDeg:'°',argumentOfPeriapsisDeg:'°',trueAnomalyDeg:'°',latitudeDeg:'°',longitudeDeg:'°',minElevationDeg:'°'};
function projection(v){
 if(Array.isArray(v))return v.map(projection);
 if(v&&typeof v==='object'){
  const o={};
  for(const [k,x] of Object.entries(v)){
   if(k==='type'&&typeof x==='string'&&/^Elapsed(Seconds|Minutes|Hours|Days)$/.test(x)){o.type='ElapsedTime';continue;}
   let u=fields[k];if(k==='value'&&v.type)u=({ElapsedSeconds:'s',ElapsedMinutes:'min',ElapsedHours:'h',ElapsedDays:'d'})[v.type];
   if(k==='value'&&['kg','g','km','m'].includes(v.unit))u=v.unit;
   if(k==='unit'&&get(String(x))&&'value'in v){o[k]=toLabel(x);continue;}
   const renamed=u?k.replace(/(KmS|Km|Kg|M2|Secs|Seconds|Deg)$/,'')+' ['+toLabel(u)+']':k;
   o[renamed]=u?(Array.isArray(x)?x.map(y=>typeof y==='number'?scientific(convert(y,u),7):y):typeof x==='number'?scientific(convert(x,u),7):projection(x)):projection(x);
  }
  return o;
 }return v;
}
const memory=new WeakMap();
const skip='script,style,textarea,input,select,option,[contenteditable=true],#naturalSettings,.nu-guide,.json-block,[data-nu-ignore]';
let observing,queued=false;
function refresh(){
 if(typeof document==='undefined'||!document.body)return;
 // Sweep selectors advertise the actual dimension; values are canonicalized at their entry point.
 const units={altitude:'km',inclination:'°',burn_size:'m/s',mass:'kg'};
 for(const sid of ['sweepParam','sweepFormParam']){
  const select=document.getElementById(sid);if(!select)continue;
  for(const opt of select.options){const u=units[opt.value];if(!u)continue;
    if(!opt.dataset.nuOriginal)opt.dataset.nuOriginal=opt.textContent;
    const name=opt.dataset.nuOriginal.replace(/\s*\([^)]*\)\s*$/,'');
    const label=enabled?name+' ('+toLabel(u)+')':opt.dataset.nuOriginal;
    if(opt.textContent!==label)opt.textContent=label;
  }
 }
 for(const id of ['sweepValues','sweepFormValues','sweepFormDur','sweepFormBase','followupText']){
   const inp=document.getElementById(id);if(!inp)continue;
   if(!inp.dataset.nuPlaceholder)inp.dataset.nuPlaceholder=inp.placeholder;
   inp.placeholder=enabled?(id==='sweepValues'||id==='sweepFormValues'?'Natural values, separated by commas':text(inp.dataset.nuPlaceholder,true)):inp.dataset.nuPlaceholder;
 }

 const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
 let n;
 while(n=walker.nextNode()){
  const p=n.parentElement;if(!p||p.closest(skip))continue;
  const seen=memory.get(n),orig=seen&&n.data===seen.shown?seen.orig:n.data;
  let shown=enabled?text(orig):orig;
  if(enabled){const unit=get(orig.trim());if(unit)shown=toLabel(orig.trim());else shown=shown.replace(/\(([^()]+)\)/g,(a,u)=>get(u)?'('+toLabel(u)+')':a);}
  if(p.tagName==='B'&&p.children.length===1&&p.lastElementChild.tagName==='SPAN'&&/^\s*[+-]?[\d,.]+\s*$/.test(orig)){
   const un=p.lastElementChild.firstChild;if(un?.nodeType===3){
    const r=memory.get(un),u=r&&un.data===r.shown?r.orig:un.data;
    if(get(u)){shown=enabled?scientific(convert(Number(orig.trim().replace(/,/g,'')),u))+' ':orig;
     const vis=enabled?toLabel(u):u;memory.set(un,{orig:u,shown:vis});if(un.data!==vis)un.data=vis;
    }
   }
  }else if(p.tagName==='SPAN'&&p.parentElement?.tagName==='B'&&p.parentElement.children.length===1&&memory.has(n))continue;
  memory.set(n,{orig,shown});if(n.data!==shown)n.data=shown;
 }
}
function schedule(){if(queued)return;queued=true;requestAnimationFrame(()=>{queued=false;refresh();});}
function init(){
 if(observing)return;
 observing=new MutationObserver(records=>{
  if(enabled&&records.some(r=>r.type==='childList'||r.type==='characterData'&&memory.get(r.target)?.shown!==r.target.data))schedule();
 });
 observing.observe(document.body,{subtree:true,childList:true,characterData:true});
}
function setEnabled(on){
 const next=!!on;if(next===enabled){if(enabled)schedule();return;}enabled=next;
 if(typeof document!=='undefined'){
  document.body.classList.toggle('natural-units',enabled);
  try{sessionStorage.setItem('orbitlab:naturalUnits',enabled?'1':'0');}catch(e){}
  const input=document.getElementById('promptInput');
  if(input?.value){input.value=enabled?text(input.value,true):standardPrompt(input.value);input.dispatchEvent(new Event('input',{bubbles:true}));}
  document.dispatchEvent(new CustomEvent('orbitlab-unit-mode',{detail:{enabled}}));
  if(typeof renderTab==='function'&&typeof activeTab!=='undefined')renderTab(activeTab);
  if(typeof updateSpeedReadout==='function')updateSpeedReadout();
  refresh();
 }
}
const api={C,H,L,T,M,get,convert,inverse,toLabel,scientific,compact,powerParts,text,standardPrompt,projection,setEnabled,active:()=>enabled,refresh,format:(n,u)=>enabled&&get(u)?scientific(convert(n,u))+' '+toLabel(u):String(n)+' '+u};
root.NaturalUnits=api;if(typeof module!=='undefined')module.exports=api;
if(typeof document!=='undefined'){if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();}
})(typeof globalThis!=='undefined'?globalThis:window);
