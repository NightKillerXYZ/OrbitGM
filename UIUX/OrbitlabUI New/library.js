
const missionLibrary = document.getElementById('library');
window.addEventListener('pywebviewready', async () => {
  const get = id => document.getElementById(id);
  const review = get('review');
  let selected = null;
  const editor = get('editor');
  const storage = window.pywebview.api;
  const legacyDefaults = [["Venus in Motion", "Compare the orbits of Venus and Earth."], ["Mars Transfer", "Plan a transfer from Earth to Mars."], ["Lunar Landing", "Explore a guided descent to the Moon."]];
  const defaults = [["Venus Orbiter", "Simulate a 601 kg satellite in a circular orbit around Venus at 742 km altitude, inclination 21 degrees, for 2 hours. Turn off atmospheric drag and solar radiation pressure."], ["Mars Flyby", "From Earth to Mars for a flyby, depart 2026-11-15, mass 1972 kg, 400 km parking orbit, report closest approach altitude."], ["Lunar Orbiter", "Simulate a 598 kg satellite in a circular orbit around Moon at 328 km altitude, inclination 21 degrees, for 2 hours. Turn off atmospheric drag and solar radiation pressure."]].map(([name,prompt],id) => ({name,prompt,id,pinned:true}));
  let missions = defaults;
  let available = true;
  try {
    const saved = await storage.load_missions();
    if (Array.isArray(saved)) {
      // Upgrade only untouched built-in entries; preserve personal missions, pin state and icons.
      missions = saved.map(item => {
        const i = legacyDefaults.findIndex(([name,prompt],idx) => item.id === idx && item.name === name && item.prompt === prompt);
        return i < 0 ? item : {...item,name:defaults[i].name,prompt:defaults[i].prompt};
      });
      if (missions.some((item,i)=>item!==saved[i])) {
        try { await storage.save_missions(missions); } catch { /* Display corrected presets without altering the saved library. */ }
      }
    }
  } catch { available = false; showToast('Cannot read saved missions. Built-in missions are read-only.'); }
  let editing = null;
  let current = null;
  async function save(next) {
    if (!available) { showToast('Library is read-only. Saved missions could not be loaded.'); return false; }
    try { await storage.save_missions(next); }
    catch { showToast('Could not write the library'); return false; }
    missions = next;
    draw();
    return true;
  }
  function button(text,action) {
    const element = document.createElement('button');
    element.textContent = text;
    element.onclick = action;
    return element;
  }
  function openMission(item) {
    selected = item.id;
    current = item.id;
    window.loadedMissionDraft = {id:item.id,name:item.name,prompt:item.prompt};
    showAppPage('missions');
    setAssistantCollapsed(false);
    renderTab('Chat');
    get('promptInput').value = window.NaturalUnits?.active() ? window.NaturalUnits.text(item.prompt,true) : item.prompt;
    get('promptInput').dispatchEvent(new Event('input'));
    const badge=get('runBadge'); if(badge){badge.textContent=lastResult?'Previous result · draft loaded':'Sample · draft loaded';badge.dataset.stale='true';}
    const provenance=get('runProvenance'); if(provenance)provenance.textContent=lastResult?'Previous result · draft not run':'Sample illustration · draft not run';
    get('promptInput').focus();
    document.querySelector('.breadcrumbs b').textContent = item.name + ' · Draft';
    draw();
    showToast('Prompt loaded. Send to run.');
  }
  function edit(item,featured=false) {
    showAppPage('library');
    editing = item?.id ?? null;
    get('missionName').value = item?.name || '';
    get('missionPrompt').value = item?.prompt || '';
    get('missionIcon').value = item?.icon || '';
    get('pin').checked = item?.pinned ?? featured;
    review.hidden = true;
    editor.hidden = false;
    get('editTitle').textContent = editing === null ? 'New mission' : 'Edit mission';
    get('missionName').focus();
  }
  function draw() {
    const list = get('entries');
    const featured = get('featured');

    list.replaceChildren();
    featured.replaceChildren();
    const query = get('searchMissions').value.toLowerCase();
    const matches = missions.filter(item => (item.name+' '+item.prompt).toLowerCase().includes(query));
    const active = matches.find(item => item.id === selected) || matches[0];
    selected = active?.id;
    for (const item of missions) {
      if (item.pinned) {
        const link = button('',()=>openMission(item));
        link.className = 'mission-link' + (item.id===current?' selected':'');
        if(item.id===current)link.setAttribute('aria-current','true');
        const icon = missionPortrait(item);
        const name = document.createElement('b');
        name.textContent = item.name;
        link.append(icon,name);
        featured.append(link);
      }

    }
    for (const item of matches) {
      const row = button(item.name, () => {
        selected = item.id;
        editor.hidden = true;
        draw();
      });
      row.setAttribute('aria-pressed',String(item === active));
      if (item.pinned) {
        const mark = document.createElement('span');
        mark.textContent = '★';
        mark.title = 'Featured';
        row.append(mark);
      }
      list.append(row);
    }
    if (!matches.length) list.textContent = 'No missions found';
    if (!featured.children.length) featured.append(button('Open library',()=>showAppPage('library')));
    review.hidden = !editor.hidden || !active;
    if (!active) return;
    get('reviewName').textContent = active.name;
    get('reviewPrompt').textContent = active.prompt;
    const actions = get('actions');
    const open = button('Open in Assistant',()=>openMission(active));
    open.className = 'primary';
    const pin = button(active.pinned?'Unpin':'Pin',()=>save(missions.map(item =>
      item === active ? {...item,pinned:!item.pinned} : item)));
    const remove = button('Delete',()=>actions.replaceChildren(
      button('Confirm deletion',()=>save(missions.filter(item=>item !== active))),
      button('Cancel',draw)
    ));
    actions.replaceChildren(open,pin,button('Edit',()=>edit(active)),remove);
  }
  window.openLibraryMission = name => { const item=missions.find(m=>m.name.toLowerCase()===name.toLowerCase()); if(!item){showToast('Mission not found in Library');return;} selected=item.id;editor.hidden=true;get('searchMissions').value='';showAppPage('library');draw(); };
  get('cancelEdit').onclick = () => {
    editor.hidden = true;
    draw();
  };
  editor.onsubmit = async event => {
    event.preventDefault();
    const name = get('missionName').value.trim();
    const prompt = get('missionPrompt').value.trim();
    if (!name || !prompt) return showToast('Enter a name and a prompt.');
    const item = {id:editing ?? Date.now(),name,prompt,icon:get('missionIcon').value,pinned:get('pin').checked};
    if (await save(editing===null?[item,...missions]:missions.map(m=>m.id===editing?item:m))) {
      selected = item.id;
      get('searchMissions').value = '';
      editor.hidden = true;
      draw();
      showToast('Mission saved');
    }
  };
  get('searchMissions').oninput = draw;
  get('createMission').onclick = ()=>edit(null);
  function saveCurrent() {
    const prompt = get('promptInput').value.trim() || chatLog.at(-1)?.prompt;
    if (!prompt) return showToast('Enter or run a mission prompt before saving.');
    edit({prompt,pinned:true,name:missions.find(m=>m.id===current)?.name || ''});
    get('editTitle').textContent = 'Save prompt template';
    showToast('Saves the prompt as a template. Run it again to produce new results.');
  }
  get('saveMission').onclick = saveCurrent;
  get('addMission').onclick = ()=>edit(null,true);
  draw();
});
