// Desktop-only. Keep examples out of browser storage and the account profile.
(() => {
  const settings = document.getElementById('naturalSettings');
  let mounted = false;
  function mount() {
    const api = window.pywebview?.api;
    if (mounted || !settings || !api?.diagnostic_control) return;
    mounted = true;
    const panel = document.createElement('section');
    panel.id = 'diagnosticSettings';
    panel.innerHTML = `
      <h2>Help improve OrbitLab</h2>
      <label class="nu-toggle-row">
        <span>Save diagnostic examples locally</span>
        <input type="checkbox" role="switch" class="nu-switch" aria-describedby="diagInfo" disabled>
      </label>
      <p id="diagInfo">For this session, save Chat prompts, interpreter input and output, mission settings and outcomes, including errors. Applies immediately. Turning it off leaves saved examples in place.</p>
      <p>Up to 100 examples for 30 days on this PC. Nothing is shared automatically. Redaction can miss personal details. Review before sharing.</p>
      <button type="button">Review and manage examples</button>
      <span role="status"></span>`;
    settings.prepend(panel);
    const toggle = panel.querySelector('input');
    const status = panel.querySelector('[role=status]');
    const dialog = document.createElement('dialog');
    dialog.id = 'diagnosticReview';
    dialog.dataset.nuIgnore = '';
    dialog.setAttribute('aria-labelledby','diagTitle');
    dialog.innerHTML = `
      <header><h2 id="diagTitle">Local examples</h2><button type="button" autofocus>Close</button></header>
      <p>Open an example to check the exact text before you export. Free text may identify you. Exports are unencrypted JSONL files for manual review.</p>
      <div class="diagList"></div>
      <p role="status"></p>
      <footer><button class="remove">Delete all history</button><button class="export">Export selected</button></footer>`;
    document.body.append(dialog);
    const list = dialog.querySelector('.diagList');
    const message = dialog.querySelector('[role=status]');
    const save = dialog.querySelector('.export');
    const clear = dialog.querySelector('.remove');
    const selected = new Set();
    const updateSelection = () => {
      save.textContent = 'Export selected (' + selected.size + ')';
      save.disabled = !selected.size;
    };
    async function sync(action) {
      toggle.disabled = true;
      try {
        const state = await api.diagnostic_control(action);
        toggle.checked = window.orbitDiagnosticsEnabled = !!state.enabled;
        status.textContent = state.failed ? 'Local storage error. Some examples may be missing.' :
          (state.enabled ? 'On for this session' : 'Off');
        return state;
      } catch {
        status.textContent = 'Settings unavailable. Restart to turn collection off.';
        return {failed:true, items:[]};
      } finally {
        toggle.disabled = false;
      }
    }
    toggle.onchange = () => sync(toggle.checked ? 'enable' : 'disable');
    dialog.querySelector('header button').onclick = () => dialog.close();
    const reset = () => {
      selected.clear();
      list.replaceChildren();
      message.textContent = '';
      clear.disabled = true;
      updateSelection();
    };
    dialog.onclose = reset;
    panel.querySelector('button').onclick = async () => {
      reset();
      dialog.showModal();
      message.textContent = 'Reading local examples…';
      const {items, failed} = await sync('review');
      if (!dialog.open) return;
      message.textContent = failed ? 'Storage error. The list may be incomplete.' :
        items.length ? items.length + ' saved' : 'No examples saved.';
      clear.disabled = !items.length && !failed;
      for (const {id,created,example} of items) {
        const row = document.createElement('div');
        const checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        const details = document.createElement('details');
        const summary = document.createElement('summary');
        const pre = document.createElement('pre');
        const preview = example.redacted ? 'Text withheld' : (example.original || 'Oversized prompt omitted');
        summary.textContent = new Date(created*1000).toLocaleString() + ' · ' + example.status +
          ' · ' + preview.slice(0,90) + (preview.length > 90 ? '…' : '');
        checkbox.setAttribute('aria-label', 'Select ' + summary.textContent);
        checkbox.onchange = () => {
          if (checkbox.checked) selected.add(id);
          else selected.delete(id);
          updateSelection();
        };
        pre.textContent = JSON.stringify(example,null,2);
        details.append(summary,pre);
        row.append(checkbox,details);
        list.append(row);
      }
    };
    save.onclick = async () => {
      save.disabled = true;
      try {
        const outcome = await api.diagnostic_export([...selected]);
        message.textContent = ({saved:'Saved locally.', cancelled:'Export cancelled.',
          exists:'Choose a new filename.'})[outcome] || 'Export failed. Reopen the list and try again.';
      } catch {
        message.textContent = 'Export unavailable.';
      } finally { updateSelection(); }
    };
    clear.onclick = async () => {
      if (!window.confirm('Delete all local diagnostic examples? Exported files will remain.')) return;
      reset();
      const state = await sync('clear');
      message.textContent = state.failed ? 'Could not confirm deletion.' : 'Local history deleted.';
    };
    sync('state');
  }
  window.addEventListener('pywebviewready',mount);
  mount();
})();
