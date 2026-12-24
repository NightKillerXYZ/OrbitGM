
const bodies = {
  Mercury:['#b3a698','<circle cx="18" cy="20" r="6"/><circle cx="35" cy="34" r="4"/>'],
  Venus:['#e5ad68','<path d="M0 20Q30 30 55 10M0 35Q20 40 55 23" stroke="#f8d3a0" stroke-width="6"/>'],
  Earth:['#5595c4','<path fill="#9dbd87" d="M6 10L25 4 30 14 18 23 24 30 18 42 13 26 4 20ZM40 10L32 23 45 32Z"/>'],
  Mars:['#cd6747','<path d="M2 25L21 21 32 30 48 23 40 37 22 33Z"/><circle cx="29" cy="13" r="3"/>'],
  Jupiter:['#e0b28c','<path stroke="#f6dabb" stroke-width="6" d="M0 14H48M0 25H48M0 36H48"/><ellipse fill="#ab5737" cx="32" cy="29" rx="6" ry="3"/>'],
  Saturn:['#d8bb84','<path stroke="#f6dfad" stroke-width="4" d="M0 18H48M0 27H48"/>'],
  Uranus:['#8ed2d2','<path stroke="#c5eded" stroke-width="4" d="M17 0L24 48"/>'],
  Neptune:['#476cbb','<path d="M0 19Q24 12 48 20V25Q20 20 0 25Z"/><ellipse cx="30" cy="32" rx="5" ry="3"/>'],
  Sun:['#eba239','<path fill="#ffd36d" d="M0 15L14 20 28 10 44 16 33 24 40 36 24 29 10 37Z"/>'],
  Pluto:['#c3a18c','<path fill="#f2deca" d="M25 21Q9 7 14 26L25 38 38 23Q37 12 25 21"/>'],
  Moon:['#c7c9cc','<circle cx="17" cy="17" r="6"/><circle cx="32" cy="30" r="7"/><circle cx="15" cy="34" r="3"/>']
};
function portrait(name) {
  const [color,detail] = bodies[name];
  const radius = name==='Saturn'?14:20;
  const ring = name==='Saturn'?'<ellipse cx="24" cy="24" rx="23" ry="6" fill="none" stroke="#efd8ad" stroke-width="3" transform="rotate(-22 24 24)"/>':'';
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
    <clipPath id="disk"><circle cx="24" cy="24" r="${radius}"/></clipPath>
    <g clip-path="url(#disk)" fill="#151515" fill-opacity=".20">
      <rect width="48" height="48" fill="${color}" fill-opacity="1"/>
      <g fill-opacity=".3">${detail}</g>
      <path d="M34 0Q45 39 4 37L28 50H50V0Z"/>
    </g>${ring}</svg>`;
  return 'data:image/svg+xml,'+encodeURIComponent(svg);
}
function missionPortrait(item) {
  const inferred = Object.keys(bodies).find(name=>item.name.toLowerCase().includes(name.toLowerCase()));
  const name = Object.hasOwn(bodies,item.icon)?item.icon:inferred || (/lunar/i.test(item.name)?'Moon':'Earth');
  const image = document.createElement('img');
  image.alt = '';
  image.src = portrait(name);
  return image;
}
const byId = id=>document.getElementById(id);
const preferences = byId('preferences');
const menuPanel = byId('accountPanel');
let localProfile = {name:'Explorer',avatar:'Earth',clock:'12',naturalUnits:false};
let previousPage = 'missions';
for (const name of Object.keys(bodies)) {
  byId('missionIcon').add(new Option(name,name));
  if (name==='Moon') continue;
  const label = document.createElement('label');
  label.innerHTML = `<input type="radio" name="avatar" value="${name}"><img src="${portrait(name)}" alt=""><span>${name}</span>`;
  byId('choices').append(label);
}
function paintProfile(){
  document.querySelectorAll('[data-name]').forEach(node=>node.textContent=localProfile.name);
  document.querySelectorAll('.portrait').forEach(node=>node.src=portrait(localProfile.avatar));
  document.body.dataset.clock=localProfile.clock;
  window.NaturalUnits?.setEnabled(localProfile.naturalUnits===true);
  renderGlobalDate();
}
function placeMenu(){
  if(menuPanel.hidden) return;
  const trigger=byId('account');
  const rect=trigger.getBoundingClientRect();
  if(!rect.width) return showMenu(false);
  const width=Math.min(rect.width<120 ? 218 : rect.width, innerWidth-16);
  const above=rect.top-14, below=innerHeight-rect.bottom-14;
  Object.assign(menuPanel.style,{
    width:width+'px', left:Math.max(8,Math.min(rect.left,innerWidth-width-8))+'px',
    maxHeight:Math.max(0,above,below)+'px', overflowY:'auto',
    top:above>=below?'auto':(rect.bottom+6)+'px',
    bottom:above>=below?(innerHeight-rect.top+6)+'px':'auto'
  });
}
window.addEventListener('resize',placeMenu);
byId('account').closest('.sidebar').addEventListener('scroll',placeMenu);
new ResizeObserver(placeMenu).observe(byId('account'));
function showMenu(open){
  menuPanel.hidden=!open;
  byId('account').setAttribute('aria-expanded',String(open));
  if(open){
    placeMenu();

    byId('profileLink').focus();
  }
}
function displayPreferences(page){
  const profile = page==='profile';
  secondaryPage.replaceChildren(preferences);
  preferences.hidden=false;
  byId('identity').hidden=!profile;
  byId('clockSetting').hidden=profile;
  byId('naturalSettings').hidden=profile;
  byId('naturalUnitsToggle').checked=localProfile.naturalUnits===true;
  byId('displayName').disabled=!profile;
  byId('prefTitle').textContent=profile?'Profile':'Settings';
  document.querySelector('.breadcrumbs span:first-child').textContent='Account';
  byId('displayName').value=localProfile.name;
  preferences.elements.avatar.value=localProfile.avatar;
  byId('clockFormat').value=localProfile.clock;
  byId(profile?'displayName':'clockFormat').focus();
}
function accountPage(page){
  const active = document.querySelector('.nav-item.active');
  if(active) previousPage=active.hash.slice(1);
  showMenu(false);
  showAppPage(page);
}
byId('account').onclick=()=>showMenu(menuPanel.hidden);
byId('profileLink').onclick=document.querySelector('.top-avatar').onclick=()=>accountPage('profile');
byId('settingsLink').onclick=()=>accountPage('settings');
byId('prefCancel').onclick=()=>{window.NaturalUnits?.setEnabled(localProfile.naturalUnits===true);showAppPage(previousPage);};
byId('naturalUnitsToggle').onchange=()=>window.NaturalUnits?.setEnabled(byId('naturalUnitsToggle').checked);
document.addEventListener('pointerdown',event=>{
  if(!event.target.closest('#accountPanel,#account')) showMenu(false);
});
document.addEventListener('keydown',event=>{
  if(menuPanel.hidden) return;
  if(event.key==='Escape'){showMenu(false);byId('account').focus();}
  if(['ArrowUp','ArrowDown'].includes(event.key)){
    event.preventDefault();
    const items = [...menuPanel.querySelectorAll('button:not([hidden]):not(:disabled)')];
    const step = event.key==='ArrowUp' ? -1 : 1;
    items[(items.indexOf(document.activeElement)+items.length+step)%items.length]?.focus();
  }
});
preferences.onsubmit=async event=>{
  event.preventDefault();
  const name=byId('displayName').value.trim();
  if(!name) return showToast('Enter a display name');
  const next={name,avatar:preferences.elements.avatar.value,clock:byId('clockFormat').value,naturalUnits:byId('naturalUnitsToggle').checked};
  try {await window.pywebview.api.save_profile(next);}
  catch {return showToast('Could not save preferences');}
  localProfile=next;
  paintProfile();
  showAppPage(previousPage);
  showToast('Changes saved');
};
paintProfile();
window.addEventListener('pywebviewready',async()=>{
  try {
    const saved=await window.pywebview.api.load_profile();
    localProfile={...localProfile,...saved};
    paintProfile();
  } catch {showToast('Cannot read local profile');}
});
