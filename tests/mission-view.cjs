const assert=require('node:assert/strict');
const view=require('../UIUX/OrbitlabUI New/mission-view.js');

assert.equal(view.title('Moon',null),'Moon orbit');
assert.equal(view.title('Sun',{name:'Saturn'}),'Earth → Saturn flyby');
const scale=84/1837.4;
assert.ok(Math.abs(view.discRadius(1737.4,scale)/84-1737.4/1837.4)<1e-12);
assert.equal(view.describe({transfer:{body:'Saturn'},trajectory:{points:[{}]}}),null);

if (process.argv.includes('--sample')){
  const r=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
  const scene=view.describe(r), rows=r.trajectory.points;
  assert.equal(scene.name,r.transfer.body);
  assert.equal(scene.center,r.experiment.centralBody);
  assert.equal(scene.at,r.transfer.elapsed);
  assert.ok(view.extent(rows,scene,0)>=Math.hypot(...rows[0].targetState.slice(0,3)));
  const times=[0,rows.at(-1).elapsed_secs*.517,scene.at,rows.at(-1).elapsed_secs];
  const samples=times.map(time=>{
    const i=Math.max(1,rows.findIndex(p=>p.elapsed_secs>=time));
    const a=rows[i-1], b=rows[i];
    const pos=view.sample(scene,a,b,(time-a.elapsed_secs)/(b.elapsed_secs-a.elapsed_secs));
    if(time===scene.at)assert.ok(Math.abs(Math.hypot(...pos.craft.map((x,k)=>x-pos.target[k]))-r.transfer.distance)<.00001);
    return {time,...pos};
  });
  const epoch=r.transfer.ephemeris.epochUTC;
  r.transfer.ephemeris.epochUTC='2000-01-01T00:00:00Z';
  assert.equal(view.describe(r),null);
  r.transfer.ephemeris.epochUTC=epoch;
  r.transfer.ephemeris.frame='Wrong';
  assert.equal(view.describe(r),null);
  r.transfer.ephemeris.frame=scene.center+'MJ2000Eq';
  rows[0].targetState=null;
  assert.equal(view.describe(r),null);
  process.stdout.write(JSON.stringify(samples));
}
