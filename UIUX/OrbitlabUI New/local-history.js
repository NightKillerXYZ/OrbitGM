// Desktop-only local history. Saving and reopening never call the model.
(() => {
  let mounted=false, enabled=false;
  function mount(){
    const api=window.pywebview?.api, settings=document.getElementById('naturalSettings');
    if(mounted||!settings||!api?.history_control)return;
    mounted=true;
    const section=document.createElement('section');
    section.id='diagnosticSettings';
    section.innerHTML='<h2>History</h2><label class="nu-toggle-row"><span>Save experiment history on this device</span><input type="checkbox" role="switch" class="nu-switch" disabled></label><p>Keep up to 100 answers for 30 days. Reopen a saved answer without using AI credits. History is stored on this PC and never uploaded. Turning this off stops new saves.</p><button type="button">Open history</button><span role="status"></span>';
    settings.prepend(section);
    const toggle=section.querySelector('input'), status=section.querySelector('[role=status]');
    const dialog=document.createElement('dialog');
    dialog.id='diagnosticReview';dialog.dataset.nuIgnore='';
    dialog.setAttribute('aria-labelledby','historyTitle');
    dialog.innerHTML='<header><h2 id="historyTitle">Experiment history</h2><button type="button" autofocus>Close</button></header><p>These are saved answers, not new simulation runs. Editing and sending a new request may use AI credits. Saved history belongs to this Windows user.</p><div class="diagList"></div><p role="status"></p><footer><button class="remove" type="button">Delete all history</button></footer>';
    document.body.append(dialog);
    const list=dialog.querySelector('.diagList'), msg=dialog.querySelector('[role=status]'), clear=dialog.querySelector('.remove');
    async function state(action){
      toggle.disabled=true;
      try{
        const s=await api.history_control(action);
        if(!s||s.failed)throw Error();
        enabled=toggle.checked=!!s.enabled;status.textContent=enabled?'On':'Off';
        return s;
      }catch(e){enabled=false;toggle.checked=false;status.textContent='History unavailable';return {items:[],failed:true};}
      finally{toggle.disabled=false;}
    }
    window.OrbitHistory={save(entry){
      if(!enabled||!entry.finished)return;
      api.history_save({prompt:entry.prompt,result:entry.result,error:entry.error}).then(s=>{
        if(s==='too_large'||s==='unavailable')status.textContent='An answer could not be saved.';
      }).catch(()=>{status.textContent='History unavailable';});
    }};
    toggle.onchange=()=>state(toggle.checked?'enable':'disable');
    dialog.querySelector('header button').onclick=()=>dialog.close();
    async function refresh(){
      list.replaceChildren();msg.textContent='Reading history…';
      const s=await state('review');
      msg.textContent=s.failed?'History unavailable':s.items.length?s.items.length+' saved answers':'No saved answers yet. Enable History in Settings.';
      clear.disabled=s.failed||!s.items.length;
      for(const item of s.items){
        const row=document.createElement('div'), text=document.createElement('div');
        text.className='history-summary';const p=document.createElement('p');p.textContent=item.prompt;
        const small=document.createElement('small');small.textContent=new Date(item.created*1000).toLocaleString()+' · '+(item.status==='result'?'Saved result':'Saved error');
        text.append(p,small);
        const open=document.createElement('button');open.type='button';open.textContent='Open';
        open.onclick=async()=>{open.disabled=true;try{const e=await api.history_open(item.id);if(e&&openHistoryAnswer(e))dialog.close();else msg.textContent='Cannot open until the active run finishes, or answer no longer exists.';}finally{open.disabled=false;}};
        const remove=document.createElement('button');remove.type='button';remove.className='remove';remove.textContent='Delete';
        remove.onclick=async()=>{if(await api.history_delete(item.id))refresh();else msg.textContent='Could not delete.';};
        row.append(text,open,remove);list.append(row);
      }
    }
    function show(){dialog.showModal();refresh();}
    section.querySelector('button').onclick=show;
    const menu=document.getElementById('accountPanel');
    const shortcut=document.createElement('button');shortcut.type='button';shortcut.textContent='History ›';
    shortcut.onclick=()=>{showMenu(false);show();};menu.append(shortcut);
    clear.onclick=async()=>{if(window.confirm('Delete all saved experiment history on this PC?')){await state('clear');refresh();}};
    state('state');
  }
  window.addEventListener('pywebviewready',mount);mount();
})();
