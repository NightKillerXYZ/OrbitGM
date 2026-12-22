
(() => {
  const input = document.querySelector('#promptInput');
  const hint = document.querySelector('.composer-hint');
  if (!input || !hint || document.getElementById('promptBuilderOpen')) return;

  const dates = {Moon:'2026-04-01', Mercury:'2027-11-21', Venus:'2028-02-13',
    Mars:'2026-11-15', Jupiter:'2028-12-25', Saturn:'2028-07-10',
    Uranus:'2028-07-26', Neptune:'2028-05-19'};
  const altDefaults = {Earth:550, Moon:300, Mars:400, Mercury:600, Venus:700,
    Jupiter:210000, Saturn:260000, Uranus:95000, Neptune:88000, Sun:100000000};
  const open = document.createElement('button');
  open.type = 'button'; open.id = 'promptBuilderOpen'; open.className = 'pb-open';
  open.textContent = '＋ Prompt builder'; open.setAttribute('aria-haspopup','dialog');
  hint.append(open);

  const dialog = document.createElement('dialog');
  dialog.id = 'promptBuilder'; dialog.className = 'pb-dialog';
  dialog.setAttribute('aria-labelledby','pb-title');
  dialog.innerHTML = '<header class="pb-header"><div><div class="pb-kicker">MISSION SETUP</div>'+
    '<h2 id="pb-title">Build your prompt</h2><p>Choose an experiment and fill in what you know. You can edit the prompt before sending.</p></div>'+
    '<button type="button" class="pb-close" aria-label="Close prompt builder">×</button></header>'+
    '<form class="pb-form" novalidate><fieldset class="pb-types"><legend>What would you like to do?</legend>'+
    '<label><input type="radio" name="mission" value="orbit" checked><span><b>Orbit a body</b><small>Study a satellite around a planet, moon or the Sun</small></span></label>'+
    '<label><input type="radio" name="mission" value="flyby"><span><b>Fly past a world</b><small>Use a verified journey from Earth</small></span></label></fieldset>'+
    '<section id="pbOrbit"><div class="pb-grid">'+
    '<label>Central body<select name="body"></select></label><label>Orbit shape<select name="shape"><option value="circular">Circular</option><option value="elliptical">Elliptical</option><option value="keplerian">Keplerian elements</option></select></label>'+
    '<label>Spacecraft mass (kg)<input name="mass" type="number" min="0.001" step="any" value="500" required></label>'+
    '<label>Inclination (°)<input name="inclination" type="number" min="0" max="180" step="any" value="0" required></label>'+
    '<label>Duration<div class="pb-unit"><input name="duration" type="number" min="0.001" step="any" value="2" required><select name="unit" aria-label="Duration unit"><option>hours</option><option>minutes</option><option>seconds</option><option>days</option></select></div></label>'+
    '<label id="pbCircular">Altitude above surface (km)<input name="altitude" type="number" min="0.001" step="any" value="550" required></label></div>'+
    '<div class="pb-grid" id="pbEllipse" hidden><label>Periapsis altitude (km)<input name="peri" type="number" min="0.001" step="any" value="550" required></label><label>Apoapsis altitude (km)<input name="apo" type="number" min="0.001" step="any" value="900" required></label></div>'+
    '<div class="pb-grid" id="pbElements" hidden><label>Semi-major axis (km)<input name="sma" type="number" min="0.001" step="any" value="7500" required></label><label>Eccentricity<input name="ecc" type="number" min="0" max="0.999" step="any" value="0.02" required></label>'+
    '<label>RAAN (°)<input name="raan" type="number" min="0" max="359.99999" step="any" value="0" required></label><label>Argument of periapsis (°)<input name="arg" type="number" min="0" max="359.99999" step="any" value="0" required></label><label>True anomaly (°)<input name="ta" type="number" min="0" max="359.99999" step="any" value="0" required></label></div>'+
    '<details class="pb-advanced"><summary>More options <small>Optional</small></summary><div class="pb-grid">'+
    '<label>Experiment name<input name="expName" maxlength="40" placeholder="e.g. MoonStudy" pattern="[A-Za-z][A-Za-z0-9_]*"></label>'+
    '<label>Spacecraft name<input name="scName" maxlength="40" placeholder="e.g. Explorer1" pattern="[A-Za-z][A-Za-z0-9_]*"></label>'+
    '<label>Atmospheric drag<select name="drag"><option value="">App default</option><option value="off">Off</option><option value="on">On (Earth / Mars)</option></select></label>'+
    '<label>Solar radiation pressure<select name="srp"><option value="">App default</option><option value="off">Off</option><option value="on">On</option></select></label>'+
    '<label>Extra gravity bodies<select name="gravity"><option value="">App default</option><option value="none">None (central body only)</option><option value="Sun">Sun</option><option value="Moon">Moon</option><option value="Sun, Moon">Sun and Moon</option></select></label>'+
    '<label>Export format<select name="export"><option value="">No export</option><option value="STK">STK ephemeris</option><option value="CCSDS-OEM">CCSDS-OEM ephemeris</option></select></label>'+
    '<label id="pbCadence" hidden>Export interval (s)<input name="cadence" type="number" min="1" max="3600" step="any" value="60" required></label>'+
    '<label>Event report<select name="event"><option value="">No event report</option><option value="eclipse">Eclipse intervals (Earth)</option></select></label></div></details></section>'+
    '<section id="pbFlyby" hidden><div class="pb-grid"><label>Destination<select name="destination"></select></label>'+
    '<label>Spacecraft mass (kg)<input name="flyMass" type="number" min="1" max="50000" step="any" value="500" required></label>'+
    '<label>Departure<select name="depart"><option value="preset">Use the reviewed preset</option><option value="date">Use its explicit date</option></select></label>'+
    '<label>What to report<select name="report"><option value="summary">Mission summary</option><option value="altitude">Closest approach altitude</option><option value="distance">Closest approach distance</option><option value="speed">Closest approach speed</option><option value="time">Closest approach time</option></select></label></div>'+
    '<p class="pb-info" id="pbPreset"></p><p class="pb-info">Starts in a 400 km Earth parking orbit. Flyby only; capture and landing are not available in this workflow.</p></section>'+
    '<section class="pb-preview"><label for="pbPreview">Your prompt <small>Preview</small></label><textarea id="pbPreview" rows="4" readonly></textarea><p id="pbError" role="alert"></p></section>'+
    '<footer class="pb-footer"><button type="button" class="pb-cancel">Cancel</button><button type="submit" class="pb-primary">Use prompt</button></footer></form>';
  document.body.append(dialog);
  dialog.dataset.nuIgnore='1';
  const form = dialog.querySelector('form');
  const field = name => form.elements.namedItem(name);
  const nu=()=>window.NaturalUnits;
  let natural=false, previousTimeUnit='hours';
  const unitFields={mass:'kg',flyMass:'kg',inclination:'°',altitude:'km',peri:'km',apo:'km',sma:'km',raan:'°',arg:'°',ta:'°',cadence:'s'};
  const originalLabels=new Map(), originalBounds=new Map(), powerEditors=new Map();
  function syncPower(name){
    const item=powerEditors.get(name);if(!item)return;
    const el=field(name), n=Number(el.value);
    const part=nu().powerParts(n,7);
    item.m.value=el.value===''?'':part.mantissa;
    item.e.value=part.power;
  }
  function powerField(name,on){
    const el=field(name);let item=powerEditors.get(name);
    if(!item){
      const wrap=document.createElement('span');wrap.className='pb-powers';
      const m=document.createElement('input');m.type='number';m.step='any';m.setAttribute('aria-label',name+' coefficient');
      const ten=document.createElement('span');ten.className='pb-power-symbol';ten.textContent='× 10';
      const e=document.createElement('input');e.type='number';e.step='1';e.min='-100';e.max='100';e.setAttribute('aria-label',name+' exponent');
      wrap.append(m,ten,e);el.after(wrap);item={wrap,m,e};powerEditors.set(name,item);
      for(const x of [m,e])x.addEventListener('input',()=>{
        const v=Number(m.value)*10**Number(e.value);
        el.value=m.value!==''&&e.value!==''&&Number.isInteger(Number(e.value))&&Number.isFinite(v)?nu().compact(v):'';
      });
    }
    el.hidden=on;item.wrap.hidden=!on;
    if(on)syncPower(name);
  }
  const unitFor=name=>name==='duration'?'s':unitFields[name];
  const value = name => {
    const el=field(name);
    if(natural&&name==='unit')return 'seconds';
    if(natural&&unitFor(name)&&el.value!==''){
      return String(Number(nu().inverse(Number(el.value),unitFor(name)).toPrecision(12)));
    }
    return el.value;
  };
  const setNumeric=(name,n)=>{field(name).value=natural ? nu().compact(nu().convert(n,unitFor(name))) : String(n);if(natural)syncPower(name);};
  function applyUnits(on){
    on=!!on;if(on===natural||!nu())return;
    const timeUnit=field('unit'), duration=field('duration');
    if(on)previousTimeUnit=timeUnit.value;
    for(const name of [...Object.keys(unitFields),'duration']){
      const el=field(name), label=el.closest('label'), unit=unitFor(name);
      if(!originalLabels.has(name))originalLabels.set(name,label.childNodes[0].textContent);
      if(!originalBounds.has(name))originalBounds.set(name,{min:el.getAttribute('min'),max:el.getAttribute('max')});
      const bounds=originalBounds.get(name);
      const sourceUnit=name==='duration'?previousTimeUnit:unit;
      const src=name==='duration'&&on?sourceUnit:unit;
      if(el.value!==''){
        const n=Number(el.value);
        if(on)el.value=nu().compact(nu().convert(n,src));
        else el.value=String(Number(nu().inverse(n,name==='duration'?previousTimeUnit:unit).toPrecision(12)));
      }
      for(const key of ['min','max']){
        if(bounds[key]===null)el.removeAttribute(key);
        else el.setAttribute(key,on?nu().compact(nu().convert(Number(bounds[key]),src)):bounds[key]);
      }
      const original=originalLabels.get(name),unitLabel=nu().toLabel(unit);
      label.childNodes[0].textContent=on?(name==='duration'?'Duration ('+unitLabel+')':original.replace(/\s*\([^)]*\)\s*$/,'')+' ('+unitLabel+')'):original;
      powerField(name,on);
    }
    timeUnit.hidden=on;timeUnit.style.display=on?'none':'';
    timeUnit.value=on?'seconds':previousTimeUnit;
    natural=on;
    update();
  }
  const $ = id => dialog.querySelector('#'+id);
  for (const body of Object.keys(altDefaults)) field('body').add(new Option(body,body));
  for (const body of Object.keys(dates)) field('destination').add(new Option(body,body));
  const show = (id,yes) => {
    const el=$(id); el.hidden=!yes;
    el.querySelectorAll('input,select,textarea').forEach(x => x.disabled=!yes);
  };
  const fail = message => { $('pbError').textContent=message; $('pbPreview').value=''; return null; };
  function update(){
    const fly=value('mission')==='flyby';
    show('pbOrbit',!fly); show('pbFlyby',fly);
    if(!fly){
      show('pbCircular',value('shape')==='circular');
      show('pbEllipse',value('shape')==='elliptical');
      show('pbElements',value('shape')==='keplerian');
      show('pbCadence',!!value('export'));
      const body=value('body');
      Array.from(field('gravity').options).forEach(o=>o.disabled=o.value.split(', ').includes(body));
      if(field('gravity').selectedOptions[0]?.disabled) field('gravity').value='';
      field('drag').options[2].disabled=body!=='Earth'&&body!=='Mars';
      if(field('drag').selectedOptions[0]?.disabled)field('drag').value='';
      field('event').options[1].disabled=body!=='Earth';
      if(field('event').selectedOptions[0]?.disabled)field('event').value='';
    }else { $('pbPreset').textContent='Verified departure: '+dates[value('destination')]+' at 00:00 UTC.';
      const note=$('pbFlyby').querySelectorAll('.pb-info')[1];const message='Starts in a 400 km Earth parking orbit. Flyby only; capture and landing are not available in this workflow.';note.textContent=natural?nu().text(message):message; }
    $('pbError').textContent='';
    const invalid = Array.from(form.elements).find(x=>!x.disabled && x.validity && !x.validity.valid);
    if(invalid)return fail('Check '+(invalid.closest('label')?.childNodes[0]?.textContent.trim()||'the highlighted values')+'.');
    let p;
    if(fly){
      const d=value('destination'), dep=value('depart')==='date'?'depart '+dates[d]:'verified preset';
      p='Earth to '+d+' flyby, '+dep+', mass '+value('flyMass')+' kg, 400 km parking orbit';
      if(value('report')!=='summary')p+=', report closest approach '+value('report');
      p+='.';
    }else{
      const body=value('body'), mass=value('mass'), inc=value('inclination'), duration=value('duration')+' '+value('unit');
      if(value('shape')==='circular')p='Simulate a '+mass+' kg satellite in a circular orbit around '+body+' at '+value('altitude')+' km altitude, inclination '+inc+' degrees, for '+duration+'.';
      else if(value('shape')==='elliptical'){
        if(Number(value('peri'))>Number(value('apo')))return fail('Apoapsis must be at least as high as periapsis.');
        p='Simulate a '+mass+' kg satellite around '+body+' in an elliptical orbit with periapsis altitude '+value('peri')+' km and apoapsis altitude '+value('apo')+' km, inclination '+inc+' degrees, for '+duration+'.';
      }else p='Run a '+mass+' kg '+body+' satellite for '+duration+'. Use a Keplerian orbit with semi-major axis '+value('sma')+' km and eccentricity '+value('ecc')+', inclination '+inc+' degrees, RAAN '+value('raan')+' degrees, argument of periapsis '+value('arg')+' degrees and true anomaly '+value('ta')+' degrees.';
      if(value('expName') && value('scName')) p+=' Name the experiment '+value('expName')+' and the spacecraft '+value('scName')+'.';
      else if(value('expName'))p+=' Name the experiment '+value('expName')+'.';
      else if(value('scName'))p+=' Name the spacecraft '+value('scName')+'.';
      for(const [name,label] of [['drag','atmospheric drag'],['srp','solar radiation pressure']]){
        if(value(name))p+=' Turn '+value(name)+' '+label+'.';
      }
      if(value('gravity')==='none')p+=' Do not include third bodies.';
      else if(value('gravity'))p+=' Include the '+value('gravity').replace(', ',' and ')+' as third bodies.';
      if(value('export'))p+=' Export a '+value('export')+' ephemeris every '+value('cadence')+' seconds.';
      if(value('event')==='eclipse')p+=' Find eclipse intervals for this orbit.';
    }
    const visible=natural?nu().text(p,true):p;
    $('pbPreview').value=visible;return visible;
  }
  document.addEventListener('orbitlab-unit-mode',e=>applyUnits(e.detail.enabled));
  form.addEventListener('input',update);
  form.addEventListener('change',ev=>{
    if(ev.target===field('body')){
      setNumeric('altitude',altDefaults[value('body')]);
      setNumeric('peri',altDefaults[value('body')]);
      setNumeric('apo',altDefaults[value('body')]*1.5);
      // Avoid silently choosing a physical semi-major axis for a different body.
      field('sma').value='';if(natural)syncPower('sma');
    }
    update();
  });
  form.addEventListener('submit',ev=>{
    ev.preventDefault();
    const p=update();if(!p){form.reportValidity();return;}
    input.value=p;input.dispatchEvent(new Event('input',{bubbles:true}));
    dialog.close();input.focus();
  });
  open.addEventListener('click',()=>{
    if(input.disabled) return;
    applyUnits(nu()?.active());update();dialog.showModal();
  });
  for(const b of dialog.querySelectorAll('.pb-close,.pb-cancel'))b.addEventListener('click',()=>dialog.close());
  dialog.addEventListener('click',e=>{if(e.target===dialog){const rect=dialog.getBoundingClientRect();if(e.clientX<rect.left||e.clientX>rect.right||e.clientY<rect.top||e.clientY>rect.bottom)dialog.close();}});
})();
