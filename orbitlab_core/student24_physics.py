"""Bounded educational Earth-centred models; distances km, velocities km/s, times SI s."""
import math as m
from orbitlab_core.constants import EARTH_MU_KM3_S2 as MU, EARTH_RADIUS_KM as R
from orbitlab_core.student24_contract import FitData
J2=1.08262668e-3
OMEGA=7.292115e-5
def norm(a): return m.sqrt(sum(x*x for x in a))
def dot(a,b): return sum(x*y for x,y in zip(a,b))
def plus(a,b,f=1.): return [x+f*y for x,y in zip(a,b)]
def scale(a,s): return [s*x for x in a]
def circular(o,t=0):
    radius=R+o.altitudeKm
    n=m.sqrt(MU/radius**3)
    u=m.radians(o.phaseDeg)+n*t
    i,q=map(m.radians,(o.inclinationDeg,o.raanDeg))
    p=[m.cos(q),m.sin(q),0]; h=[-m.sin(q)*m.cos(i),m.cos(q)*m.cos(i),m.sin(i)]
    return plus(scale(p,radius*m.cos(u)),h,radius*m.sin(u))+plus(scale(p,-radius*n*m.sin(u)),h,radius*n*m.cos(u))
def times(duration,step):
    n=int(duration//step)
    ts=[k*step for k in range(n+1)]
    if ts[-1]<duration-1e-9: ts.append(duration)
    return ts
def derivative(s,j2=False,force=0,flow=0):
    r=norm(s[:3])
    if r<=R: raise ValueError("trajectory intersects Earth")
    a=scale(s[:3],-MU/r**3)
    if j2:
        z=s[2]/r; c=1.5*J2*MU*R**2/r**5
        a=plus(a,[c*s[0]*(5*z*z-1),c*s[1]*(5*z*z-1),c*s[2]*(5*z*z-3)])
    if force:
        a=plus(a,s[3:6],force/(1000*s[6]*norm(s[3:6])))
    return list(s[3:6])+a+([-flow] if len(s)==7 else [])
def advance(s,dt,**kw):
    if dt==0:return s
    n=max(1,m.ceil(abs(dt)/12.)); h=dt/n
    for _ in range(n):
        f=lambda y:derivative(y,**kw)
        a=f(s);b=f(plus(s,a,h/2));c=f(plus(s,b,h/2));d=f(plus(s,c,h))
        s=[y+h*(aa+2*bb+2*cc+dd)/6 for y,aa,bb,cc,dd in zip(s,a,b,c,d)]
    return s
def curves(t):
    grid=times(t.durationS,t.sampleS);o=t.orbit
    if t.op=="ground_track":
        rows=[]
        for ti in grid:
            s=circular(o,ti); a=norm(s[:3]);lon=m.degrees(m.atan2(s[1],s[0])-OMEGA*ti)-t.greenwichAtStartDeg
            rows.append([ti,m.degrees(m.asin(s[2]/a)),(lon+180)%360-180,a-R,norm(s[3:])])
        return {"model":"Circular two-body; spherical rotating Earth. Greenwich angle specified at t=0; not geodetic WGS84.","columns":["time_s","geocentric_lat_deg","lon_deg","altitude_km","speed_km_s"],"rows":rows}
    if t.op=="compare_gravity":
        s=circular(o); rows=[]
        for k,ti in enumerate(grid):
            if k:s=advance(s,ti-grid[k-1],j2=True)
            p=circular(o,ti);rows.append([ti,norm(p[:3])-R,norm(s[:3])-R,norm(plus(s[:3],p[:3],-1))])
        return {"model":"Matched initial state: point mass versus J2 zonal only (not a degree/order 4 field).","columns":["time_s","point_mass_alt_km","J2_alt_km","position_difference_km"],"rows":rows}
    s=circular(o)+[t.dryMassKg+t.fuelKg]; previous=0.; rows=[]
    for ti in sorted(set(grid+[t.startS,t.startS+t.burnS])):
        on=t.startS<=(ti+previous)/2<t.startS+t.burnS
        force=t.thrustN*(1 if t.direction=="prograde" else -1) if on else 0
        s=advance(s,ti-previous,force=force,flow=abs(force)/(9.80665*t.ispS));previous=ti
        rows.append([ti,*s[:6],s[6],norm(s[:3])-R])
    return {"model":"Two-body point mass + finite velocity-aligned thrust with constant Isp and mass depletion; RK4 <=12 s.","columns":["time_s","x_km","y_km","z_km","vx_km_s","vy_km_s","vz_km_s","total_mass_kg","altitude_km"],"rows":rows,"fuel_used_kg":t.dryMassKg+t.fuelKg-s[6]}
def stumpff(z):
    if abs(z)<1e-5:return .5-z/24+z*z/720,1/6-z/120+z*z/5040
    if z>0:
        s=m.sqrt(z);return (1-m.cos(s))/z,(s-m.sin(s))/s**3
    s=m.sqrt(-z);return (m.cosh(s)-1)/(-z),(m.sinh(s)-s)/s**3
def lambert(t):
    a,b=t.r1Km,t.r2Km;r1,r2=norm(a),norm(b);cos=max(-1,min(1,dot(a,b)/(r1*r2)))
    cz=a[0]*b[1]-a[1]*b[0]
    if abs(cz)/(r1*r2)<1e-7 or 1-abs(cos)<1e-9:raise ValueError("degenerate branch: choose non-collinear positions with a defined z-angular momentum")
    A=(1 if (cz>0)==(t.branch=="prograde") else -1)*m.sqrt(r1*r2*(1+cos))
    def f(z):
        c,s=stumpff(z); y=r1+r2+A*(z*s-1)/m.sqrt(c)
        if y<=0:return None,-t.timeOfFlightS
        return y,((y/c)**1.5*s+A*m.sqrt(y))/m.sqrt(MU)-t.timeOfFlightS
    lo=-16.;hi=(2*m.pi-1e-5)**2
    while f(lo)[1]>0 and lo>-4096:lo*=2
    if f(lo)[1]>0 or f(hi)[1]<0:raise ValueError("no bracketed zero-revolution branch")
    for _ in range(90):
        mid=(lo+hi)/2
        if f(mid)[1]>0: hi=mid
        else:lo=mid
    y,dt=f((lo+hi)/2)
    if y is None or abs(dt)>.001:raise ValueError("Lambert solution did not converge")
    g=A*m.sqrt(y/MU)
    v1=scale(plus(b,a,-(1-y/r1)),1/g);v2=scale(plus(scale(b,1-y/r2),a,-1),1/g)
    end=advance(list(a)+v1,t.timeOfFlightS);closure=norm(plus(end[:3],b,-1))
    if closure>.1:raise ValueError("endpoint residual exceeds 100 metres")
    return {"model":"Earth point mass, zero revolutions, EarthMJ2000Eq","v1_km_s":v1,"v2_km_s":v2,"closure_km":closure}
def solve(A,b):
    M=[list(row)+[v] for row,v in zip(A,b)];n=len(b)
    for i in range(n):
        k=max(range(i,n),key=lambda k:abs(M[k][i]));M[i],M[k]=M[k],M[i]
        if abs(M[i][i])<1e-13:raise ValueError("observations do not constrain the fit")
        M[i]=[x/M[i][i] for x in M[i]]
        for j in range(n):
            if i!=j:M[j]=plus(M[j],M[i],-M[j][i])
    return [row[-1] for row in M]
def fit(data):
    d=FitData.model_validate(data);o=d.samples;t=[x.tS for x in o];p=[x.positionKm for x in o]
    def project(s):
        out=[]
        for k,ti in enumerate(t):
            if k:s=advance(s,ti-t[k-1])
            out.extend(s[:3])
        return out
    s=list(p[0])+scale(plus(p[1],p[0],-1),1/(t[1]-t[0]))
    obs=[v for row in p for v in row]
    for _ in range(8):
        residual=plus(obs,project(s),-1);J=[]
        for k in range(6):
            h=.0001 if k<3 else .000001
            ss=s.copy();ss[k]+=h
            sm=s.copy();sm[k]-=h
            J.append(scale(plus(project(ss),project(sm),-1),1/(2*h)))
        dx=solve([[dot(u,v) for v in J] for u in J],[dot(u,residual) for u in J])
        s=plus(s,dx)
        if norm(dx)<1e-7:break
    rr=plus(obs,project(s),-1);rms=m.sqrt(dot(rr,rr)/len(rr))
    if not all(m.isfinite(x) for x in [*s,rms]) or rms>10:raise ValueError("fit outside classroom convergence limit")
    return {"model":"Unweighted two-body Cartesian least squares, elapsed SI seconds. Not range/Doppler OD.","epoch_state":s,"rms_per_coordinate_km":rms,"residuals_time_dx_dy_dz_km":[[ti,*rr[3*k:3*k+3]] for k,ti in enumerate(t)]}
def taught(t,context):
    op=t.op
    if op in ("ground_track","compare_gravity","finite_thrust"):return curves(t)
    if op=="lambert":return lambert(t)
    if op=="fit_positions":
        if t.observationSet not in context.get("observations",{}):raise ValueError("attach the named observation set")
        return fit(context["observations"][t.observationSet])
    if op=="sweep_altitude":
        return {"model":"Geocentric circular point-mass orbits","columns":["altitude_km","period_s","speed_km_s"],"rows":[[h,2*m.pi*m.sqrt((R+h)**3/MU),m.sqrt(MU/(R+h))] for h in t.altitudesKm]}
    if op=="multiple_satellites":
        return {"model":"Independent circular Earth two-body orbits; common epoch, EarthMJ2000Eq","columns":["time_s","x_km","y_km","z_km"],"tracks":{name:[[ti,*circular(o,ti)[:3]] for ti in times(t.durationS,t.sampleS)] for name,o in t.satellites.items()}}
    if op=="phase_rendezvous":
        r=R+t.altitudeKm; period=2*m.pi*m.sqrt(r**3/MU);k=t.phasingLaps
        wait=(k-t.targetAheadDeg/360)*period; a=(MU*(wait/(2*m.pi*k))**2)**(1/3)
        if 2*a-r<R+160:raise ValueError("phasing orbit intersects the classroom altitude floor")
        dv=m.sqrt(MU*(2/r-1/a))-m.sqrt(MU/r)
        return {"model":"Two-body coplanar circular target; two tangential impulses; target starts ahead.","phasing_sma_km":a,"burns_km_s":[dv,-dv],"rendezvous_time_s":wait,"phase_error_deg":(t.targetAheadDeg+360*wait/period+180)%360-180}
    if op=="guided_mission":
        r=R+t.startingAltitudeKm
        if t.destination=="Moon":
            a=(r+384400.)/2;v=m.sqrt(MU*(2/r-1/a));dt=m.pi*m.sqrt(a**3/MU);delta=v-m.sqrt(MU/r)
            phases=["Depart the circular Earth parking orbit at perigee.","Coast to the mean lunar orbital radius.","Meet the lunar orbital radius; lunar encounter/capture is not solved."]
        else:
            au=149597870.7;ms=132712440018.;mars=1.523679*au;a=(au+mars)/2
            excess=m.sqrt(ms*(2/au-1/a))-m.sqrt(ms/au);dt=m.pi*m.sqrt(a**3/ms);v=m.sqrt(excess**2+2*MU/r);delta=v-m.sqrt(MU/r)
            phases=["Depart the circular Earth parking orbit onto a hyperbolic escape.","Coast on an ideal heliocentric Hohmann ellipse.","Reach Mars orbital radius; the lesson does not model capture."]
        return {"model":"Ideal coplanar circular endpoint orbits: teaching scenario, not ephemeris-based mission design.","phases":phases,"requested":t.show,"flight_time_days":dt/86400,"departure_speed_km_s":v,"departure_delta_v_km_s":delta}
    raise ValueError("task needs the GMAT execution adapter")

