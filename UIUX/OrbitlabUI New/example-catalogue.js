(() => {
  const input = document.querySelector('#promptInput');
  const composer = document.querySelector('#chatComposer');
  if (!input || !composer || document.getElementById('exampleCatalogue')) return;
  const groups = {"Orbit basics": [{"title": "Names and starting SMA", "prompt": "Simulate a 671.8 kg satellite in a circular Earth orbit at 687 km altitude, inclination 42 degrees, for 2 hours. Name the experiment AsterTide and the spacecraft Quartz38. Report the starting semi-major axis in kilometres."}, {"title": "Force switches and explicit geometry", "prompt": "Simulate a 319.2 kg satellite in a circular Earth orbit at 712 km altitude, inclination 52 degrees, for 2.5 hours. Turn off atmospheric drag and solar radiation pressure. Use a drag coefficient of 2.35 and drag area 3.7 square metres."}, {"title": "Units and duration", "prompt": "Track a 1,237.2 kg satellite in a circular orbit 683000 metres above Earth at 36 degrees inclination for 92 minutes."}, {"title": "Keplerian full elements", "prompt": "Run a 273 kg Earth satellite for 2 hours. Use a Keplerian orbit with semi-major axis 8693 km and eccentricity 0.075, inclination 57 degrees, RAAN 135 degrees, argument of periapsis 43 degrees and true anomaly 212 degrees."}, {"title": "Epoch and ecliptic frame", "prompt": "Simulate a 618 kg satellite in a circular Earth orbit at 804 km altitude, inclination 26 degrees, for 1.5 hours. Start at 2027-04-17 06:25 UTC. Use the EarthMJ2000Ec coordinate system."}, {"title": "Cartesian initial state", "prompt": "Use an EarthMJ2000Eq Cartesian state around Earth: position [7213, 0, 0] km and velocity [0, 7350, 450] m/s. Spacecraft mass 671 kg. Propagate for 2 hours."}, {"title": "Gravity harmonics and drag", "prompt": "Simulate a 713 kg satellite in a circular Earth orbit at 603 km altitude, inclination 29 degrees, for 3 hours. Use Earth gravity degree 6 and order 2. Enable atmospheric drag with drag area 4 square metres and drag coefficient 2.3."}, {"title": "Third-body gravity", "prompt": "Simulate a 932 kg satellite in a circular Earth orbit at 902 km altitude, inclination 41 degrees, for 2 hours. Use Earth gravity degree 4 and order 4. Include the Sun and Moon as third bodies."}, {"title": "Single-body gravity", "prompt": "Simulate a 286 kg satellite in a circular Earth orbit at 1085 km altitude, inclination 93 degrees, for 2 hours. Do not include third bodies. Turn off drag and solar radiation pressure."}, {"title": "Elliptical apoapsis and periapsis", "prompt": "Simulate a 642 kg Earth satellite in an elliptical orbit with periapsis altitude 650 km and apoapsis altitude 1570 km, inclination 37 degrees, for 3 hours."}, {"title": "Gravity comparison", "prompt": "Compare a 500 km Earth orbit with and without lunar gravity for 2 hours."}], "Around a world": [{"title": "Moon local orbit", "prompt": "Simulate a 598 kg satellite in a circular orbit around Moon at 328 km altitude, inclination 21 degrees, for 2 hours. Turn off atmospheric drag and solar radiation pressure."}, {"title": "Mars local orbit", "prompt": "Simulate a 599 kg satellite in a circular orbit around Mars at 482 km altitude, inclination 21 degrees, for 2 hours. Turn off atmospheric drag and solar radiation pressure."}, {"title": "Mercury local orbit", "prompt": "Simulate a 600 kg satellite in a circular orbit around Mercury at 641 km altitude, inclination 21 degrees, for 2 hours. Turn off atmospheric drag and solar radiation pressure."}, {"title": "Venus local orbit", "prompt": "Simulate a 601 kg satellite in a circular orbit around Venus at 742 km altitude, inclination 21 degrees, for 2 hours. Turn off atmospheric drag and solar radiation pressure."}, {"title": "Jupiter local orbit", "prompt": "Simulate a 602 kg satellite in a circular orbit around Jupiter at 210000 km altitude, inclination 21 degrees, for 2 hours. Turn off atmospheric drag and solar radiation pressure."}, {"title": "Saturn local orbit", "prompt": "Simulate a 603 kg satellite in a circular orbit around Saturn at 260000 km altitude, inclination 21 degrees, for 2 hours. Turn off atmospheric drag and solar radiation pressure."}, {"title": "Uranus local orbit", "prompt": "Simulate a 604 kg satellite in a circular orbit around Uranus at 95000 km altitude, inclination 21 degrees, for 2 hours. Turn off atmospheric drag and solar radiation pressure."}, {"title": "Neptune local orbit", "prompt": "Simulate a 605 kg satellite in a circular orbit around Neptune at 88000 km altitude, inclination 21 degrees, for 2 hours. Turn off atmospheric drag and solar radiation pressure."}, {"title": "Sun local orbit", "prompt": "Simulate a 606 kg satellite in a circular orbit around Sun at 100000000 km altitude, inclination 21 degrees, for 2 hours. Turn off atmospheric drag and solar radiation pressure."}], "Reports and exports": [{"title": "Eclipse intervals", "prompt": "Simulate a 749 kg satellite in a circular Earth orbit at 693 km altitude, inclination 68 degrees, for 4 hours. Find eclipse intervals for this orbit."}, {"title": "Ground station contact", "prompt": "Simulate a 818 kg satellite in a circular Earth orbit at 731 km altitude, inclination 71 degrees, for 3 hours. Find contact passes for a station at 34 N 118 W, minimum elevation 13."}, {"title": "STK export", "prompt": "Simulate a 639 kg satellite in a circular Earth orbit at 792 km altitude, inclination 83 degrees, for 2 hours. Export an STK ephemeris every 75 seconds."}, {"title": "CCSDS-OEM export", "prompt": "Simulate a 724 kg satellite in a circular Earth orbit at 836 km altitude, inclination 54 degrees, for 2 hours. Export a CCSDS-OEM ephemeris every 135 seconds."}, {"title": "Custom report", "prompt": "Simulate a 542 kg satellite in a circular Earth orbit at 763 km altitude, inclination 47 degrees, for 3 hours. Custom report with fields ElapsedSecs, EarthMJ2000Eq.X, EarthMJ2000Eq.Z."}, {"title": "Combined export and custom report", "prompt": "Simulate a 849 kg satellite in a circular Earth orbit at 913 km altitude, inclination 32 degrees, for 2 hours. Export an STK ephemeris every 150 seconds. Custom report with fields ElapsedSecs, EarthMJ2000Eq.Y."}], "Fly past a world": [{"title": "Moon flyby", "prompt": "From Earth to the Moon for a flyby, verified preset, mass 1801 kg, 400 km parking orbit, report closest approach speed."}, {"title": "Mercury flyby", "prompt": "From Earth to Mercury for a flyby, depart 2027-11-21, mass 1858 kg, 400 km parking orbit, report closest approach distance."}, {"title": "Venus flyby", "prompt": "From Earth to Venus for a flyby, verified preset, mass 1915 kg, 400 km parking orbit, report closest approach time."}, {"title": "Mars flyby", "prompt": "From Earth to Mars for a flyby, depart 2026-11-15, mass 1972 kg, 400 km parking orbit, report closest approach altitude."}, {"title": "Jupiter flyby", "prompt": "From Earth to Jupiter for a flyby, verified preset, mass 2029 kg, 400 km parking orbit, report closest approach speed."}, {"title": "Saturn flyby", "prompt": "From Earth to Saturn for a flyby, depart 2028-07-10, mass 2086 kg, 400 km parking orbit, report closest approach distance."}, {"title": "Uranus flyby", "prompt": "From Earth to Uranus for a flyby, verified preset, mass 2143 kg, 400 km parking orbit, report closest approach time."}, {"title": "Neptune flyby", "prompt": "From Earth to Neptune for a flyby, depart 2028-05-19, mass 2200 kg, 400 km parking orbit, report closest approach altitude."}]};
  const dialog = document.createElement('dialog');
  dialog.className = 'pb-dialog catalog-dialog';
  dialog.id = 'exampleCatalogue';
  dialog.setAttribute('aria-labelledby','catalogTitle');
  dialog.innerHTML = '<header class="pb-header"><div><div class="pb-kicker">MISSION CATALOGUE</div><h2 id="catalogTitle">More examples</h2><p>Choose an experiment, then edit the prompt before you send it.</p></div><button type="button" class="pb-close" aria-label="Close example catalogue">×</button></header><div class="catalog-body"><label class="catalog-search">Find an example<input type="search" placeholder="Search experiments…" aria-label="Search examples"></label><div class="catalog-filters" aria-label="Example categories"></div><div class="catalog-results"></div></div>';
  document.body.append(dialog);
  const search=dialog.querySelector('input');
  const filters=dialog.querySelector('.catalog-filters');
  const results=dialog.querySelector('.catalog-results');
  let category='All', opener=null;
  for(const name of ['All',...Object.keys(groups)]) {
    const b=document.createElement('button');
    b.type='button'; b.textContent=name;
    b.addEventListener('click',()=>{category=name; draw();});
    filters.append(b);
  }
  function draw(){
    const query=search.value.trim().toLowerCase();
    results.replaceChildren();
    Array.from(filters.children).forEach(b=>b.setAttribute('aria-pressed',String(b.textContent===category)));
    for(const [name,items] of Object.entries(groups)){
      if(category!=='All'&&category!==name) continue;
      const list=items.filter(x=>(x.title+' '+x.prompt).toLowerCase().includes(query));
      if(!list.length) continue;
      const section=document.createElement('section');
      const heading=document.createElement('h3'); heading.textContent=name; section.append(heading);
      for(const item of list){
        const b=document.createElement('button');
        b.type='button'; b.className='catalog-card';
        const title=document.createElement('b'); title.textContent=item.title;
        const body=document.createElement('span'); body.textContent=item.prompt;
        b.append(title,body); b.addEventListener('click',()=>{
          dialog.close(); fill(item.prompt);
        });
        section.append(b);
      }
      results.append(section);
    }
    if(!results.children.length){const p=document.createElement('p');p.className='catalog-empty';p.textContent='No matching examples. Try a different search.';results.append(p);}
    window.NaturalUnits?.refresh();
  }
  function fill(prompt) {
    if (typeof renderTab==='function') renderTab('Chat');
    input.value=window.NaturalUnits?.active()?window.NaturalUnits.text(prompt,true):prompt;
    input.dispatchEvent(new Event('input',{bubbles:true}));
    input.focus(); input.setSelectionRange(input.value.length,input.value.length);
  }
  const fallback=document.createElement('button');
  fallback.id='catalogFallback';fallback.type='button';fallback.className='catalog-open';
  fallback.dataset.exampleCatalog='';fallback.setAttribute('aria-haspopup','dialog');
  fallback.textContent='More examples ›';
  composer.querySelector('#chatForm')?.before(fallback);
  document.addEventListener('click',e=>{
    const trigger=e.target.closest('[data-example-catalog]');
    if(trigger){e.preventDefault();opener=trigger;search.value='';category='All';draw();dialog.showModal();search.focus();return;}
    const example=e.target.closest('[data-example-prompt]');
    if(example){e.preventDefault();fill(example.dataset.examplePrompt);}
  });
  dialog.querySelector('.pb-close').addEventListener('click',()=>dialog.close());
  dialog.addEventListener('click',e=>{if(e.target===dialog){const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dialog.close();}});
  dialog.addEventListener('close',()=>{if(opener?.isConnected && document.activeElement!==input)opener.focus();});
  search.addEventListener('input',draw);
})();
