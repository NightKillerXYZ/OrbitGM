(() => {
  const open = document.createElement('button');
  open.className = 'sweep-template-btn';
  open.textContent = 'Student lab';
  document.querySelector('.composer-bottom').prepend(open);
  const dialog = document.createElement('dialog');
  dialog.style.cssText = 'width:min(760px,90vw);max-height:85vh;background:#101b32;color:#e4efff;border:1px solid #536683;border-radius:16px;padding:24px';
  dialog.innerHTML = '<form method="dialog"><button style="float:right">Close</button></form><h2>Student lab</h2><select aria-label="Exercise"></select><p>Edit the values below. Earth orbit examples start at 45° inclination with point gravity unless specified. Times are measured from launch.</p><textarea rows="5" aria-label="Exercise request" style="width:100%"></textarea><p class="files"></p><button class="run">Run exercise</button><section aria-live="polite"></section>';
  document.body.append(dialog);
  const get = s => dialog.querySelector(s);
  const select = get('select'), input = get('textarea'), out = get('section'), files = get('.files');
  let examples, item;
  open.onclick = async () => {
    dialog.showModal();
    if (examples) return;
    try {
      examples = await (await fetch('/student-examples.json')).json();
      examples.forEach(x => select.add(new Option(x.id+' · '+x.label,x.id)));
      select.onchange();
    } catch { out.textContent = 'Unable to load exercises.'; }
  };
  select.onchange = () => {
    item = examples[select.selectedIndex];
    input.value = window.NaturalUnits?.active()?window.NaturalUnits.text(item.text,true):item.text;
    out.replaceChildren();
    files.replaceChildren();
    const kind = Object.keys(item.resources)[0];
    if (kind) {
      const file = document.createElement('input');
      file.type = 'file';
      files.append('Use the supplied sample or replace it with a '+({tle:'two-line element file',missions:'saved Experiment JSON',observations:'position dataset JSON'})[kind]+'. ',file);
      const details = document.createElement('details');
      const summary = document.createElement('summary');
      summary.textContent = 'View sample';
      const pre = document.createElement('pre');
      pre.textContent = JSON.stringify(window.NaturalUnits?.active()?window.NaturalUnits.projection(Object.values(item.resources[kind])[0]):Object.values(item.resources[kind])[0],null,2);
      details.append(summary,pre);
      files.append(details);
    }
  };
  function download(name,content) {
    const a = document.createElement('a');
    a.textContent = 'Save '+name;
    a.style.cssText = 'display:block;color:#75dbff;margin:10px 0';
    a.download = name;
    a.href = 'data:text/plain;charset=utf-8,'+encodeURIComponent(content);
    a.onclick = async event => {
      const api=window.pywebview?.api;
      if(!api?.save_lab_file) return;
      event.preventDefault();
      try { a.textContent=name+' · '+await api.save_lab_file(name,content); }
      catch { a.textContent='Save failed · retry '+name; }
    };
    out.append(a);
  }
  function plot(label,rows,x,y,wrap=false) {
    const canvas = document.createElement('canvas');
    canvas.width=640; canvas.height=200; canvas.style.width='100%';
    const ctx=canvas.getContext('2d');
    const xs=rows.map(r=>r[x]), ys=rows.map(r=>r[y]);
    const l=wrap?-180:Math.min(...xs), r=wrap?180:Math.max(...xs);
    const b=wrap?-90:Math.min(...ys), t=wrap?90:Math.max(...ys);
    ctx.strokeStyle='#68dbf7'; ctx.lineWidth=2;
    rows.forEach((row,i)=>{
      const px=8+624*(row[x]-l)/(r-l||1), py=185-170*(row[y]-b)/Math.max(t-b,1e-8);
      if (!i || wrap && Math.abs(xs[i]-xs[i-1])>180) ctx.moveTo(px,py);
      else ctx.lineTo(px,py);
      ctx.fillStyle='#fff';ctx.fillRect(px-1,py-1,2,2);
    });
    ctx.stroke();
    out.append(label+' · x '+l.toPrecision(5)+' to '+r.toPrecision(5)+' · y '+b.toPrecision(5)+' to '+t.toPrecision(5),canvas);
  }
  get('.run').onclick = async () => {
    out.textContent='Running…';
    select.disabled=input.disabled=get('.run').disabled=true;
    try {
      const resources=structuredClone(item.resources);
      const file=files.querySelector('input')?.files[0];
      if(file) {
        const kind=Object.keys(resources)[0], name=Object.keys(resources[kind])[0];
        const raw=await file.text();
        const lines=raw.trim().split(/\r?\n/);
        resources[kind][name]=kind==='tle'?(lines.length===3?lines.slice(1):lines):JSON.parse(raw);
      }
      const response=await fetch('/api/student',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:window.NaturalUnits?.active()?window.NaturalUnits.standardPrompt(input.value):input.value,resources})});
      const v=await response.json();
      if(!response.ok) throw Error(JSON.stringify(v.detail));
      out.textContent=v.model;
      if(v.experiment) download('mission.json',JSON.stringify(v.experiment,null,2));
      for(const [name,raw] of Object.entries(v.reports||{})) download(name,raw);
      if(v.rows) {
        download('samples.csv',[v.columns,...v.rows].map(r=>r.join(',')).join('\n'));
        if(v.columns.includes('lon_deg')) plot('Longitude and latitude (°)',v.rows,2,1,true);
        if(v.columns.includes('x_km')) plot('XY projection (km)',v.rows,1,2);
        const y=v.columns.includes('position_difference_km')?3:v.columns.includes('altitude_km') && v.columns[0]==='time_s'?v.columns.indexOf('altitude_km'):1;
        plot(v.columns[y]+' vs '+v.columns[0],v.rows,0,y);
      }
      for(const [name,rows] of Object.entries(v.tracks||{})) plot(name+' · XY projection (km)',rows,1,2);
      if(v.residuals_time_dx_dy_dz_km) [1,2,3].forEach(i=>plot('XYZ'[i-1]+' residual (km) vs seconds',v.residuals_time_dx_dy_dz_km,0,i));
      const pre=document.createElement('pre');
      pre.style.whiteSpace='pre-wrap';
      pre.textContent=JSON.stringify(window.NaturalUnits?.active()?window.NaturalUnits.projection({...v,rows:undefined,tracks:undefined,reports:undefined}):{...v,rows:undefined,tracks:undefined,reports:undefined},null,2)+'\n'+(window.NaturalUnits?.active()?'Raw report files use standard formats; download to inspect.':Object.values(v.reports||{}).map(s=>s.slice(0,3000)).join('\n'));
      out.append(pre);
    } catch(e) { out.textContent=e.message; }
    finally {select.disabled=input.disabled=get('.run').disabled=false;}
  };
})();
