"""Run only a previously solved, checked Earth departure, in an isolated GMAT process."""
from verify import *
from datetime import datetime
def replay(b,kg):
 ref=json.loads(Path('solutions/'+b+'.verified.json').read_text())
 r,a,src=fly(b,kg)
 if abs(r['distance']-ref['distance'])>1 or abs(r['elapsed']-ref['elapsed'])>10 or ref['repeatKm']>1 or ref['repeatSecs']>10:
  raise ValueError('Repropagation disagrees with reviewed approach')
 center='Earth' if b=='Moon' else 'Sun'
 epoch=datetime.fromisoformat(r['epoch']).strftime('%d %b %Y 00:00:00.000')
 r['ephemeris']=dict(frame=center+'MJ2000Eq',epochUTC=r['epoch']+'T00:00:00Z',
  source='GMAT Track • CruiseFrame',destination=b,origin='Earth',
  units=['km','km/s'],time='Voyager.ElapsedSecs',targetRadiusKm=cases[b][3],
  barycentre=b in ('Jupiter','Saturn','Uranus','Neptune'))
 points=[]
 for row in a.tolist():
  p=dict(zip(['elapsed_secs','x_km','y_km','z_km','vx_km_s','vy_km_s','vz_km_s'],row))
  p['altitude_km']=math.hypot(*row[1:4])-(6378.1363 if b=='Moon' else 695700)
  p['targetState']=row[7:13];p['rangeKm']=math.hypot(*row[13:16])
  p['earthState']=[0.0]*6 if b=='Moon' else row[19:25]
  p['sunState']=row[19:25] if b=='Moon' else [0.0]*6
  if b=='Moon':p.update(moon=p['targetState'],lunarRangeKm=p['rangeKm'])
  points.append(p)
 exp=dict(experimentName='EarthTo'+b,centralBody=center,spacecraft=dict(name='Voyager',dryMassKg=kg),
  epoch=dict(format='UTCGregorian',value=epoch),initialOrbit=dict(type='Cartesian',coordinateSystem=center+'MJ2000Eq',
  elements=dict(zip(['xKm','yKm','zKm','vxKmS','vyKmS','vzKmS'],a[0,1:7].tolist()))),
  forceModel=dict(pointMasses=[v for v in ('Sun','Earth',b) if v!=center],solarRadiationPressure=False,atmosphericDrag=dict(enabled=False)),
  propagation=dict(integrator='RungeKutta89',stopCondition=dict(type='ElapsedSeconds',value=float(a[-1,0]))))
 message=(f"Reviewed departure {epoch} UTC. Circular Earth parking 400 km, {kg:g} kg. Instant injection {r['dv']:.5f} km/s. "
 f"{center} MJ2000Eq cruise. {b}-relative closest approach {r['closestUTC']} UTC, centre range {r['distance']:,.2f} km, "
 f"reference altitude {r['altitude']:,.2f} km, speed {r['speed']:.4f} km/s. "
 f"GMAT point masses Earth, Sun and {b}. No capture, drag, SRP, fuel, spacecraft self-gravity or launch feasibility model. Chart altitude is relative to {center}.")
 if b in ('Jupiter','Saturn','Uranus','Neptune'):
  message+=f" Giant planet system barycentre approximation. DE424 centre cross-check altitude {r['centerCheckAltitudeKm']:,.0f} km. Rings and moons excluded from dynamics."
 return dict(transfer=r,experiment=exp,trajectory=dict(points=points),script=src,beta=dict(title='Earth to '+b+' | GMAT flyby',details=message))
if __name__=='__main__':print(json.dumps(replay(sys.argv[1],float(sys.argv[2])),allow_nan=False))

