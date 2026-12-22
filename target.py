from solve import *
from concurrent.futures import ThreadPoolExecutor
from scipy.interpolate import CubicHermiteSpline
cases={'Moon':('2026-04-01',3,18000,1737.4,4902.8),'Mars':('2026-11-15',240,85000,3396,42828),'Mercury':('2027-11-21',95,40000,2440,22032),'Venus':('2028-02-13',135,80000,6052,324859),'Jupiter':('2028-12-25',880,8000000,71492,126686534),'Saturn':('2028-07-10',1600,3000000,60268,37931187),'Uranus':('2028-07-26',3100,2000000,25559,5793940),'Neptune':('2028-05-19',4800,2500000,24764,6836529)}
def optimize(b):
 date,days,aim,radius,mu=cases[b]
 moon=b=='Moon'
 if moon:
  u,fn=lunar_seed(date,days)
  t=sp.str2et(date)+days*D
  w=sp.prop2b(E,fn(u),days*D)[3:]-(ep('Moon',t)-ep('Earth',t))[3:]
 else:
  u,w=seed(b,date,days);fn=departure
 offset=unit(np.cross(w,[1,0,0] if moon else [0,0,1]))*aim
 if moon:
  u,_=lunar_seed(date,days,offset)
 secs=D*days
 step=1800 if moon else int(max(D,secs/650))
 def trial(u):
  src=script(b,date,fn(u),secs,step).replace('1e-12','1e-9')
  src=re.sub('Track.Add.*','',src)+ 'Report Track Voyager.ElapsedSecs Voyager.TargetFrame.X Voyager.TargetFrame.Y Voyager.TargetFrame.Z;\n'
  a=run(src)
  if a.ndim!=1 or abs(a[0]-secs)>.01:raise RuntimeError('no arrival')
  return a[1:]-offset
 jac=None
 history=[]
 for i in range(10):
  if jac is None or i in (4,8):
   eps=2e-7 if not moon else 1e-6
   with ThreadPoolExecutor(4) as pool:
    f,*g=pool.map(trial,[u]+list(u+np.eye(3)*eps))
   jac=(np.array(g)-f).T/eps
  else:
   f=trial(u)
   jac+=np.outer(f-prev-jac@dx,dx)/(dx@dx)
  print(b,i,norm(f),norm(f+offset),flush=True)
  history.append([float(norm(f)),float(norm(f+offset))])
  if norm(f)<aim*.005:break
  dx=np.linalg.solve(jac,-f);prev=f;u=u+dx
 else:raise RuntimeError('no convergence')
 Path('solutions/'+b+'.json').write_text(json.dumps(dict(date=date,days=days,x=fn(u).tolist(),history=history,aim=aim)))
if __name__=='__main__':
 for b in sys.argv[1:]:
  try:optimize(b)
  except Exception as e:print(b,str(e)[-700:],flush=True)

