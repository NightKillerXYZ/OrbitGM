// Browser sign-in stays outside the WebView. The local profile and History are independent.
(() => {
  let mounted = false;
  function mount() {
    const api = window.pywebview?.api;
    if (mounted || !api?.account_control) return;
    mounted = true;
    const menu = document.getElementById('accountPanel');
    const link = document.createElement('button');
    link.type = 'button';
    link.id = 'accountAccess';
    link.textContent = 'Sign in or sign up';
    menu.querySelector('header').after(link);
    const dialog = document.createElement('dialog');
    dialog.id = 'accountAccessDialog';
    dialog.dataset.nuIgnore = '';
    dialog.setAttribute('aria-labelledby', 'accessTitle');
    dialog.innerHTML = `
      <header><h2 id="accessTitle">OrbitLab account</h2><button type="button" aria-label="Close">×</button></header>
      <p role="status"></p>
      <div class="accessGuest">
        <p>Local experiments work without an account. Sign in or create an account in your browser to verify your email for hosted AI.</p>
        <button class="accessPrimary" type="button">Sign in or sign up</button>
      </div>
      <div class="accessPending" hidden>
        <p>Check that the code matches in your browser before approving. If it didn’t open, visit</p>
        <span class="accessUrl"></span><strong></strong>
        <button type="button">Cancel sign-in</button>
      </div>
      <div class="accessMember" hidden>
        <section class="accountAllowance" aria-live="polite" hidden></section>
        <label class="nu-toggle-row" hidden>Use hosted AI for new chat experiments<input type="checkbox" class="nu-switch" role="switch" aria-describedby="hostingInfo" disabled></label>
        <div class="accessLocal" hidden>Local experiments only</div>
        <p class="accessLimit" id="hostingInfo"></p>
        <button type="button">Sign out on this device</button>
      </div>
      <footer>History is optional and stays on this PC. Manage it in Settings.</footer>`;
    document.body.append(dialog);
    const element = s => dialog.querySelector(s);
    const toggle = element('input');
    const account = window.OrbitAccount = {hosted:false};
    let timer, pending = false, serial = Promise.resolve();
    const balance = element('.accountAllowance');
    let requestId = 0, refreshTimer;
    function clearBalance() {
      requestId++;
      clearTimeout(refreshTimer);
      balance.hidden = true;
      balance.replaceChildren();
    }
    function drawBalance(title, note, info) {
      balance.hidden = false;
      const heading = document.createElement('div');
      heading.className = 'allowanceTitle';
      const label = document.createElement('span');
      label.textContent = 'Weekly AI requests';
      const value = document.createElement('b');
      value.textContent = title;
      heading.append(label, value);
      balance.replaceChildren(heading);
      if (info && !info.unlimited && info.limit > 0) {
        const meter = document.createElement('progress');
        meter.setAttribute('aria-label','Hosted AI requests remaining this week');
        meter.max = info.limit;
        meter.value = info.remaining;
        meter.setAttribute('aria-valuetext', info.remaining + ' of ' + info.limit + ' remaining');
        balance.append(meter);
      }
      const hint = document.createElement('div');
      hint.className = 'allowanceNote';
      hint.textContent = note;
      if (info?.dailyBlocked) hint.textContent += ' Daily limit reached. Local runs remain available.';
      balance.append(hint);
    }
    async function refreshBalance() {
      clearTimeout(refreshTimer);
      const id = ++requestId;
      if (balance.hidden) drawBalance('Checking…','Contacting the quota service.');
      let info;
      try { info = await api.account_allowance(); } catch (_) {}
      if (id !== requestId || !dialog.open) return;
      let refresh = 60000;
      if (info?.unlimited) {
        drawBalance('∞ Unlimited', 'Workspace spending limits still apply.', info);
      } else if (info) {
        const reset = new Date(info.resetAt * 1000);
        const when = reset.toLocaleString(undefined, {
          day:'numeric', month:'short', year:'numeric', hour:'numeric', minute:'2-digit', timeZoneName:'short'
        });
        drawBalance(info.remaining + '/' + info.limit + ' left', 'Resets ' + when + '.', info);
        const untilReset = reset.getTime() - Date.now();
        if (untilReset > 0) refresh = Math.min(refresh, untilReset + 1000);
      } else {
        drawBalance('Unavailable', 'Couldn’t confirm your balance. Check the connection or try again later.');
      }
      refreshTimer = setTimeout(refreshBalance, refresh);
    }
    // Never predict a charge from a click. A failed call may also consume quota.
    account.refreshAllowance = () => {
      if (dialog.open && !balance.hidden && !toggle.closest('label').hidden) refreshBalance();
    };
    function render(state) {
      clearTimeout(timer);
      pending = !!state.code;
      account.hosted = state.hosted;
      if (typeof updateDemoBadge === 'function' && (state.hosted || link.dataset.active)) {
        updateDemoBadge(!state.hosted);
      }
      link.dataset.active = state.hosted ? 'yes' : '';
      const mode = state.hosted ? 'Hosted AI' : 'Local workspace';
      document.querySelectorAll('#account small, #accountPanel header small').forEach(n => {
        n.textContent = state.signedIn ? mode + ' · Signed in' : mode;
      });
      link.textContent = state.signedIn ? 'Account · Verified' : pending ? 'Finish signing in' : 'Sign in or sign up';
      element('.accessGuest').hidden = pending || state.signedIn;
      element('.accessPending').hidden = !pending;
      element('.accessMember').hidden = !state.signedIn;
      element('.accessUrl').textContent = state.url;
      element('strong').textContent = state.code;
      element('[role=status]').textContent = state.message || (state.signedIn ? 'Signed in · Email verified' : '');
      const available = state.signedIn && state.available;
      if (!state.signedIn || !dialog.open) clearBalance();
      else if (!available) {
        clearBalance();
        drawBalance('Not connected', 'Email verified. Connect to the hosted service to see your allowance.');
      } else if (balance.hidden || toggle.closest('label').hidden) refreshBalance();
      toggle.closest('label').hidden = !available;
      element('.accessLocal').hidden = available;
      toggle.disabled = !available;
      toggle.checked = state.hosted;
      element('.accessLimit').textContent = state.available ?
        'Hosted AI interprets supported orbit requests. Each attempt counts, even if the model fails. Reviewed flybys run locally and use no requests.' :
        'GMAT experiments, reviewed flyby presets and saved answers remain free.';
      if (pending || state.signedIn) timer = setTimeout(() => action(pending ? 'poll' : 'state'), pending ? 1000 : 15000);
    }
    function action(name) {
      serial = serial.then(async () => {
        const state = await api.account_control(name);
        if (!state) throw Error();
        render(state);
      }).catch(() => {
        element('[role=status]').textContent = 'Account controls unavailable. Local experiments remain available.';
        // Don't silently reroute a previously opted-in request after a bridge failure.
        toggle.disabled = true;
      });
      return serial;
    }
    link.onclick = () => {showMenu(false); dialog.showModal(); action('state');};
    element('header button').onclick = () => dialog.close();
    dialog.onclose = () => { clearBalance(); if (pending) action('cancel'); };
    element('.accessPrimary').onclick = async e => {
      const button = e.currentTarget;
      button.disabled = true;
      await action('start');
      button.disabled = false;
      if (!dialog.open && pending) action('cancel');
    };
    element('.accessPending button').onclick = () => action('cancel');
    element('.accessMember button').onclick = () => action('logout');
    toggle.onchange = () => {toggle.disabled = true; action(toggle.checked ? 'hosted' : 'local');};
    action('state');
  }
  window.addEventListener('pywebviewready', mount);
  mount();
})();
