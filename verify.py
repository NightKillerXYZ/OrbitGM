from target import *
def fly(b,mass=500,ratio=1,perturb=0):
 sol=json.loads(Path('solutions/'+b+'.json').read_text())
 date,days,aim,radius,mu=cases[b]
 assert sol['date']==date and days==sol['days']
 x=np.array(sol['x'])
 assert abs(norm(x[:3])-R)<1e-5 and abs(x[:3]@x[3:])<.001
 circ=math.sqrt(E/R)
 dv=norm(x[3:])-circ+perturb
 parking=np.r_[x[:3],unit(x[3:])*circ]
 sec=int(D*days)
 window=int(min(sec*.09,aim/(1 if b=='Moon' else 4)*2))
 step=int(max(300,sec/650)*ratio)
 src=script(b,date,parking,sec,step,mass).replace('1e-12','1e-10')
 src=src.split('BeginMissionSequence;')[0]+f"""Create Propagator Encounter;
Encounter.FM = FM;
Encounter.Type = RungeKutta89;
Encounter.InitialStepSize = 10;
Encounter.Accuracy = 1e-11;
Encounter.MinStep = 0.001;
Encounter.MaxStep = {max(30,int(window/200*ratio))};
Create ImpulsiveBurn Injection;
Injection.CoordinateSystem = Local;
Injection.Origin = Earth;
Injection.Axes = VNB;
Injection.Element1 = {dv:.16g};
Injection.Element2 = 0;
Injection.Element3 = 0;
Injection.DecrementMass = false;
BeginMissionSequence;
Maneuver Injection(Voyager);
Propagate Cruise(Voyager) {{Voyager.ElapsedSecs = {sec-window}}};
Propagate Encounter(Voyager) {{Voyager.ElapsedSecs = {2*window}}};
"""
 a=run(src)
 a=a[np.r_[True,np.diff(a[:,0])>1e-5]]
 t=a[:,0]
 if not np.isfinite(a).all() or abs(t[-1]-sec-window)>.01 or abs(t[0])>.01 or not np.all(np.diff(t)>0):raise ValueError('incomplete')
 delta=a[:,1:7]-a[:,7:13]
 mismatch=np.max(np.abs(delta-a[:,13:19]))
 if mismatch>.01:raise ValueError('frame mismatch')
 j=np.argmin(np.linalg.norm(delta[:,:3],axis=1))
 if j<1 or j>=len(a)-1:raise ValueError('no bracket')
 h=CubicHermiteSpline(t,delta[:,:3],delta[:,3:])
 tau=brentq(lambda t:h(t)@h(t,1),t[j-1],t[j+1])
 r=norm(h(tau)); speed=norm(h(tau,1))
 et=sp.str2et(date)
 # Compare against the same DE405 origin GMAT actually propagated.
 # Also reconstruct the encounter relative to the DE424 planet center.
 check=np.where(abs(t-tau)<window*.5)[0]
 if len(check)<4:raise ValueError(('outside approach window',r,tau-sec))
 body_states=np.array([ep(b,et+t[k]) for k in check])
 if b=='Moon':body_states-=np.array([ep('Earth',et+t[k]) for k in check])
 rel=a[check,1:7]-body_states
 h2=CubicHermiteSpline(t[check],rel[:,:3],rel[:,3:])
 tau2=brentq(lambda u:h2(u)@h2(u,1),t[check[0]],t[check[-1]])
 alt2=norm(h2(tau2))-radius
 if alt2<200 or abs(alt2+radius-r)>aim*.01:raise ValueError('center mismatch')
 sp.furnsh(str(data/'planetary_ephem/spk/DE405AllPlanets.bsp'))
 def ref(u):
  p=ep({'Jupiter':'5','Saturn':'6','Uranus':'7','Neptune':'8','Mars':'4','Venus':'2','Mercury':'1'}.get(b,b),et+u)
  return p-ep('Earth',et+u) if b=='Moon' else p
 source=ep('Earth',et) if b!='Moon' else np.zeros(6)
 err=max(norm(ref(t[k])[:3]-a[k,7:10]) for k in (0,j,-1))
 # The companion column is Earth relative to Sun, or Sun relative to Earth.
 sign=-1 if b=='Moon' else 1
 companion_error=max(norm(sign*ep('Earth',et+t[k])[:3]-a[k,19:22]) for k in (0,j,-1))
 start=a[0,1:7]-source
 sp.unload(str(data/'planetary_ephem/spk/DE405AllPlanets.bsp'))
 if norm(start[:3]-x[:3])>10 or norm(start[3:]-x[3:]-perturb*unit(x[3:]))>.001 or max(err,companion_error)>.25:raise ValueError(('ephemeris',err,start-x))
 if r<=radius+200 or r>aim*1.15 or speed**2<2*mu/r or abs(tau-sec)>=window*.99:raise ValueError(('miss',r,tau-sec))
 result=dict(companionErrorKm=float(companion_error),centerCheckAltitudeKm=float(alt2),centerCheckTimeShiftS=float(tau2-tau),body=b,epoch=date,days=days,dv=float(dv),distance=float(r),altitude=float(r-radius),speed=float(speed),elapsed=float(tau),closestUTC=sp.et2utc(et+tau,'ISOC',3),samples=len(t),ephemerisErrorKm=float(err),frameErrorKm=float(mismatch),parking=parking.tolist())
 return result,a,src
if __name__=='__main__':
 for b in sys.argv[1:]:
  try:
   result,a,src=fly(b)
   other,_,_=fly(b,ratio=.5)
   result['repeatKm']=abs(result['distance']-other['distance'])
   result['repeatSecs']=abs(result['elapsed']-other['elapsed'])
   print(b,result,flush=True)
   Path('solutions/'+b+'.verified.json').write_text(json.dumps(result,indent=2))
   Path('solutions/'+b+'.script').write_text(src)
  except Exception as e:print(b,str(e)[-600:],flush=True)

