import math,os,subprocess,tempfile,re,sys,json
from pathlib import Path
import numpy as np
from numpy.linalg import norm
from scipy.optimize import brentq,root
import spiceypy as sp
exe=Path(os.environ['GMAT_PATH'])
data=exe.parents[1]/'data'
sp.furnsh(str(data/'time/SPICELeapSecondKernel.tls'))
sp.furnsh(str(data/'planetary_ephem/spk/DE424AllPlanets.bsp'))
MU=132712440018.
E=398600.4415
D=86400.
R=6778.1363
unit=lambda v:v/norm(v)
def ep(b,t):
 return sp.spkezr(b,t,'J2000','NONE','Sun')[0]
def lambert(r,s,dt):
 a,b=norm(r),norm(s)
 c=np.dot(r,s)/(a*b)
 A=math.copysign(math.sqrt(a*b*(1+c)),np.cross(r,s)[2])
 def calc(z,ret=False):
  x=math.sqrt(abs(z))
  C=(1-math.cos(x))/z if z>0 else (1-math.cosh(x))/z
  S=(x-math.sin(x))/x**3 if z>0 else (math.sinh(x)-x)/x**3
  y=a+b+A*(z*S-1)/math.sqrt(C)
  if y<=0:return -dt
  if ret:return (s-(1-y/a)*r)/(A*math.sqrt(y/MU)),((1-y/b)*s-r)/(A*math.sqrt(y/MU))
  return ((y/C)**1.5*S+A*math.sqrt(y))/math.sqrt(MU)-dt
 return calc(brentq(calc,-60,39),True)
def seed(b,date,days):
 t=sp.str2et(date)
 p=ep('Earth',t)
 q=ep(b,t+D*days)
 v,w=lambert(p[:3],q[:3],days*D)
 return v-p[3:],w-q[3:]
def departure(u):
 # outgoing asymptote and speed determine hyperbolic periapsis
 h=unit(u); k=unit(np.cross([0,0,1],h))
 c=-1/(1+R*np.dot(u,u)/E)
 s=math.sqrt(1-c*c)
 return np.r_[R*(c*h-s*k),math.sqrt(2*E/R+np.dot(u,u))*(s*h+c*k)]
def lunar_seed(date,days,offset=0):
 t=sp.str2et(date)+days*D
 target=(ep('Moon',t)-ep('Earth',t))[:3]+offset
 def state(x):
  a,b,v=x
  h=np.array([math.cos(a)*math.cos(b),math.sin(a)*math.cos(b),math.sin(b)])
  return np.r_[R*h,v*unit(np.cross([0,0,1],h))]
 def residual(x):
  return (sp.prop2b(E,state(x),days*D)[:3]-target)/1e5
 best=None
 for a in np.linspace(-3,3,7):
  sol=root(residual,[a,0,10.76])
  if sol.success and 10<sol.x[2]<11 and abs(sol.x[1])<1.55:return sol.x,state
 raise ValueError('Moon seed')
def script(body,date,x,secs,step,mass=500):
 b='Luna' if body=='Moon' else body
 center='Earth' if b=='Luna' else 'Sun'
 epoch=sp.et2utc(sp.str2et(date),'C',3)
 fields='X Y Z VX VY VZ'.split()
 def coords(obj,frame):return ' '.join(f'{obj}.{frame}.{c}' for c in fields)
 params='\n'.join(f'Voyager.{c} = {v:.16g};' for c,v in zip(fields,x))
 cols=' '.join(['Voyager.ElapsedSecs',coords('Voyager','CruiseFrame'),coords(b,'CruiseFrame'),coords('Voyager','TargetFrame'),
                coords('Sun' if center=='Earth' else 'Earth','CruiseFrame')])
 return f"""Create CoordinateSystem CruiseFrame;
CruiseFrame.Origin = {center};
CruiseFrame.Axes = MJ2000Eq;
Create CoordinateSystem TargetFrame;
TargetFrame.Origin = {b};
TargetFrame.Axes = MJ2000Eq;
Create Spacecraft Voyager;
Voyager.DateFormat = UTCGregorian;
Voyager.Epoch = '{epoch[9:11]} {epoch[5:8].title()} {epoch[:4]} {epoch[12:]}';
Voyager.CoordinateSystem = EarthMJ2000Eq;
Voyager.DisplayStateType = Cartesian;
{params}
Voyager.DryMass = {mass};
Create ForceModel FM;
FM.CentralBody = {center};
FM.PointMasses = {{Earth, Sun, {b}}};
FM.Drag = None;
FM.SRP = Off;
FM.RelativisticCorrection = Off;
FM.ErrorControl = RSSStep;
Create Propagator Cruise;
Cruise.FM = FM;
Cruise.Type = RungeKutta89;
Cruise.InitialStepSize = 30;
Cruise.Accuracy = 1e-12;
Cruise.MinStep = 0.001;
Cruise.MaxStep = {step};
Create ReportFile Track;
Track.Filename = 'track.txt';
Track.Precision = 16;
Track.WriteHeaders = false;
Track.Add = {{{', '.join(cols.split())}}};
BeginMissionSequence;
Propagate Cruise(Voyager) {{Voyager.ElapsedSecs = {secs}}};
"""
def run(src):
 with tempfile.TemporaryDirectory() as temp:
  p=Path(temp)
  startup=(exe.parent/'gmat_startup_file.txt').read_text()
  (p/'local.txt').write_text(re.sub(r'(?m)^OUTPUT_PATH\s*=.*','OUTPUT_PATH = '+p.as_posix()+'/',startup))
  (p/'test.script').write_text(src)
  log=subprocess.run([exe,'--startup_file',p/'local.txt','--run',p/'test.script','--exit'],cwd=p,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=65).stdout.decode(errors='replace')
  if not (p/'track.txt').exists() or 'Errors were found' in log:raise RuntimeError(log[-1400:])
  return np.loadtxt(p/'track.txt')
if __name__=='__main__':
 b,date,nd=sys.argv[1:4]; days=float(nd)
 if b=='Moon':u,fn=lunar_seed(date,days)
 else:u,w=seed(b,date,days);fn=departure
 print(b,u,fn(u))
 a=run(script(b,date,fn(u),days*D,1800 if b=='Moon' else 86400))
 print(a.shape,a[-1],norm(a[-1,13:16]))

