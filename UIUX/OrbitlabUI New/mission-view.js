// All bodies share GMAT's cruise origin and MJ2000Eq axes until projection.
const MissionView = (() => {
  const planets = ['Mercury','Venus','Mars','Jupiter','Saturn','Uranus','Neptune'];
  const state = a => Array.isArray(a) && a.length === 6 && a.every(Number.isFinite);
  const xyz = p => [p.x_km,p.y_km,p.z_km,p.vx_km_s,p.vy_km_s,p.vz_km_s];

  function describe(result) {
    const rows = result?.trajectory?.points;
    if (!rows?.length) return null;
    const transfer = result.transfer, info = transfer?.ephemeris;
    if (result.flyby && rows.every(p=>state(p.moon))) {
      return {name:'Moon', radius:1737.4, key:'moon', center:'Earth',
              at:rows[result.flyby.closestIndex]?.elapsed_secs};
    }
    if (!info || transfer.body !== info.destination || !(info.targetRadiusKm>0)) return null;
    const epoch=Date.parse(result.experiment?.epoch?.value+' UTC');
    if (!Number.isFinite(epoch) || epoch!==Date.parse(info.epochUTC) ||
        !Number.isFinite(transfer.elapsed) || transfer.elapsed<rows[0].elapsed_secs ||
        transfer.elapsed>rows.at(-1).elapsed_secs) return null;
    const name = info.destination, center = name==='Moon'?'Earth':'Sun';
    if ((center==='Sun' && !planets.includes(name)) ||
        info.frame!==center+'MJ2000Eq' || result.experiment?.centralBody!==center ||
        result.experiment.initialOrbit?.coordinateSystem!==info.frame ||
        !rows.every((p,i)=>state(xyz(p)) && state(p.targetState) && state(p.earthState) &&
          state(p.sunState) && (!i || p.elapsed_secs>rows[i-1].elapsed_secs))) return null;
    return {name, center, radius:info.targetRadiusKm, key:'targetState',
            barycentre:info.barycentre, at:transfer.elapsed, utc:transfer.closestUTC};
  }

  // Same cubic Hermite interpolation as verify.fly's range minimum.
  function interpolate(a,b,h,f) {
    if (!h || f<=0) return a.slice(0,3);
    if (f>=1) return b.slice(0,3);
    const g=1-f;
    return [0,1,2].map(k=>a[k]*g*g*(1+2*f)+b[k]*f*f*(1+2*g)
      + h*f*g*(g*a[k+3]-f*b[k+3]));
  }
  function sample(scene,a,b,f) {
    const h=b.elapsed_secs-a.elapsed_secs;
    const at = key => interpolate(a[key],b[key],h,f);
    return {
      craft:interpolate(xyz(a),xyz(b),h,f), target:at(scene.key),
      earth:scene.center==='Sun'?at('earthState'):[0,0,0],
      sun:scene.center==='Sun'?[0,0,0]:a.sunState?at('sunState'):null
    };
  }
  function extent(rows,scene,r) {
    if (scene) for (const p of rows) {
      r=Math.max(r,Math.hypot(...p[scene.key].slice(0,3)));
      if (scene.center==='Sun') r=Math.max(r,Math.hypot(...p.earthState.slice(0,3)));
    }
    return r;
  }
  function title(body,scene,result) {
    if(scene)return 'Earth → '+scene.name+' flyby';
    if(result?.transfer||result?.flyby)return 'Flyby · destination track unavailable';
    return body+' orbit';
  }
  function discRadius(radius,scale) {return radius*scale;}
  return {describe,sample,extent,title,discRadius};
})();
if (typeof module!=='undefined') module.exports=MissionView;
