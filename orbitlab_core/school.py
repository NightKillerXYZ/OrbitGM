"""School-only dynamics. Distances in km except where explicitly marked."""
import json
import math as m
from pathlib import Path

B = json.loads(Path(__file__).with_name("bodies.json").read_bytes())["bodies"]
DAY = dict(Earth=86164.1, Moon=2360591.5, Mercury=5067030., Mars=88642.7)
ENTRY = {"Earth":120, "Mars":125}


def body(name):
    return B[name]["radiusKm"], B[name]["muKm3S2"], m.tau/DAY[name]


def location(angle):
    return dict(latitude_deg=0, longitude_east_deg=(m.degrees(angle)+180)%360-180)


def result(model, outcome, why, values, points, axis="altitude (km)"):
    return dict(model=model, outcome=outcome, explanation=why, values=values,
                points=points, axis=axis)


def descent(q, dt=.2):
    # Polar equations in an inertial equatorial plane. The rocket thrusts
    # radially outward only. Angular momentum is conserved per unit mass.
    R, mu, spin = body(q.body)
    R *= 1000
    mu *= 1e9
    h, v, theta, fuel = q.height*1000, -q.down, 0., q.fuel
    L = (R+h)*(q.side+spin*(R+h))
    t = 0.
    exhausted = 0 if not fuel else None
    points = [[0,h/1000]]
    tick = 0
    while h > 0 and t < q.window-1e-9:
        r = R+h
        g = mu/r**2 - L**2/r**3
        # Target a stopping distance proportional to v^2, easing into the
        # last metre. Feedback supplies only available outward acceleration.
        target = -m.sqrt(1+2*.75*h)
        command = m.inf if q.fullPower else g+.75+(target-v)*2
        thrust = min(q.thrust,max(0,command)*(q.dry+fuel)) if fuel and t>=q.ignition else 0.
        flow = thrust/(9.80665*q.isp)
        step = min(dt,q.window-t)
        if t < q.ignition:
            step = min(step,q.ignition-t)
        if flow:
            step = min(step,fuel/flow)
        acc = thrust/(q.dry+fuel-flow*step/2)-g
        # Stable first positive root; includes an interior minimum between samples.
        disc = v*v-2*acc*h
        root = 2*h/(m.sqrt(disc)-v) if disc>=0 and m.sqrt(disc)>v else m.inf
        hit = root <= step
        if hit:
            step = root
        h = 0 if hit else h+step*(v+.5*acc*step)
        theta += L*step/(r*(R+h))
        v += acc*step
        fuel -= flow*step
        t += step
        if fuel < 1e-9 and flow:
            fuel, exhausted = 0.,t
        tick += 1
        if tick%10==0 or hit:
            points.append([t,h/1000])
    if points[-1][0]!=t:
        points.append([t,h/1000])
    lateral = L/(R+h)-spin*(R+h)
    outcome = "No touchdown"
    if h==0:
        outcome = "Soft touchdown" if abs(v)<=q.verticalLimit and abs(lateral)<=q.sideLimit else "Hard impact"
    g0 = mu/R**2
    why = (f"Gravity here is {g0:.2f} m/s². Initial full thrust gives {q.thrust/(q.dry+q.fuel):.2f} m/s². "
           f"Soft contact requires downward speed ≤ {q.verticalLimit:g} m/s and sideways speed ≤ {q.sideLimit:g} m/s. "
           "Vertical braking cannot cancel sideways motion. ")
    if not q.thrust:
        why += "Engine off. No braking thrust is applied. "
    elif q.fullPower:
        why += "Full thrust stays on after ignition while fuel lasts. "
    else:
        why += "Automatic braking follows a target descent rate approaching 1 m/s. "
    if exhausted is not None:
        why += "Fuel exhausted. Motion after cutoff is ballistic. "
    if h>0:
        why += "The observation window ended above the surface. "
    why += "These are classroom limits. Longitude starts at zero on a rotating sphere. No terrain or attitude dynamics."
    values=dict(elapsed_s=t,altitude_m=h,downward_m_s=-v,sideways_m_s=lateral,
                surface_speed_m_s=m.hypot(v,lateral),fuel_left_kg=fuel,fuel_used_kg=q.fuel-fuel,
                exhausted_at_s=exhausted,**location(theta-spin*t))
    return result("Educational • inverse-square gravity, radial feedback, variable mass",outcome,why,values,points)


def coast(q):
    R,mu,spin=body(q.body)
    r=R+q.height
    entry=q.mode=="entry"
    floor=ENTRY[q.body] if entry else 0
    boundary=R+floor
    if r<=boundary:
        raise ValueError("Start above the selected boundary.")
    if q.mode=="orbit":
        speed=m.sqrt(mu/r)
    elif q.mode=="escape":
        speed=q.factor*m.sqrt(2*mu/r)
    else:
        rp=R+q.peri
        if rp<=0 or rp>=r:
            raise ValueError("Closest approach must be below the start and above the centre.")
        speed=m.sqrt(2*mu*rp/(r*(r+rp)))
    energy=speed**2/2-mu/r
    momentum=r*speed
    e=abs(r*speed**2/mu-1)
    rp=momentum**2/(mu*(1+e))
    values=dict(start_speed_km_s=speed,escape_speed_km_s=m.sqrt(2*mu/r),
                specific_energy_km2_s2=energy,closest_conic_altitude_km=rp-R)
    label="Educational • two-body conic, spherical surface, vacuum"
    if q.mode=="escape" and q.factor>=1:
        # Integrate elapsed time by Simpson quadrature over true anomaly.
        points=[[0,q.height]]
        def radius(a):return momentum**2/mu/(1+e*m.cos(a))
        t=0.
        for k in range(160):
            a=k*.01
            t+=.01*(radius(a)**2+4*radius(a+.005)**2+radius(a+.01)**2)/(6*momentum)
            points.append([t,radius(a+.01)-R])
        return result(label,"Escape","Specific energy is zero or positive. Gravity still acts as the craft recedes.",values,points)
    a=-mu/(2*energy)
    n=m.sqrt(mu/a**3)
    apo=2*a-rp
    start=m.pi if r>a else 0
    contact=rp<=boundary+1e-8
    if contact and q.mode in ("orbit","escape"):
        raise ValueError("This orbit would cross the surface. Choose intentional impact explicitly.")
    if contact:
        stop=m.tau-m.acos(max(-1,min(1,(1-boundary/a)/e)))
    else:
        stop=start+m.tau if q.mode in ("orbit","escape") else m.tau
    points=[]
    for i in range(241):
        E=start+(stop-start)*i/240
        t=(E-e*m.sin(E)-start)/n
        distance=a*(1-e*m.cos(E))
        points.append([t,max(floor,distance-R)])
    why="Below escape speed, gravity curves the path back. "
    outcome="Bound orbit"
    if q.mode in ("entry","impact"):
        outcome="Near miss"
        why="The closest point stays above the selected boundary."
        if contact:
            outcome="Entry interface" if entry else ("Grazing contact" if abs(rp-boundary)<1e-7 else "Surface impact")
            phi=m.atan2(m.sqrt(1-e*e)*m.sin(E),m.cos(E)-e)-start
            vr=m.sqrt(mu*a)*e*m.sin(E)/boundary
            side=momentum/boundary-spin*boundary
            values.update(elapsed_s=t,downward_m_s=-1000*vr,sideways_m_s=1000*side,
                          surface_speed_m_s=1000*m.hypot(vr,side),**location(phi-spin*t))
            why="Stopped at first contact. Longitude is relative to the starting meridian. No terrain or subsequent flight is simulated."
        if entry:
            why+=f" The {floor} km interface is a teaching convention. No heating, breakup, drag or landing prediction."
    else:
        values.update(period_s=m.tau/n,apoapsis_km=apo-R)
    return result(label,outcome,why,values,points)


def flyby(q,dt=2):
    # Earth-centred restricted three-body model, including indirect acceleration.
    R,mu,_=body("Earth")
    M,u,_=body("Moon")
    D=384400
    n=m.sqrt((mu+u)/D**3)
    def moon(t):return D*m.cos(n*t),D*m.sin(n*t)
    def rhs(s,t):
        x,y,v,w=s
        a,b=moon(t)
        d=m.hypot(a-x,b-y)
        r=m.hypot(x,y)
        return (v,w,-mu*x/r**3+u*((a-x)/d**3-a/D**3),
                -mu*y/r**3+u*((b-y)/d**3-b/D**3))
    def advance(s,k,h):return tuple(a+h*b for a,b in zip(s,k))
    s=(D+q.offset,-12000,0,D*n+q.speed)
    points=[]
    records=[]
    for i in range(int(14400/dt)+1):
        t=i*dt
        a,b=moon(t)
        x,y,v,w=s
        dist=m.hypot(x-a,y-b)
        radial=((x-a)*(v+n*b)+(y-b)*(w-n*a))/dist
        if dist<=M or m.hypot(x,y)<=R:
            raise ValueError("Path intersects a surface. Increase the miss distance for this flyby.")
        records.append((dist-M,t,radial,m.hypot(v,w)))
        if i%max(1,int(30/dt))==0:points.append([t,dist-M])
        k=rhs(s,t)
        l=rhs(advance(s,k,dt/2),t+dt/2)
        j=rhs(advance(s,l,dt/2),t+dt/2)
        z=rhs(advance(s,j,dt),t+dt)
        s=advance(s,[sum((a,2*b,2*c,d))/6 for a,b,c,d in zip(k,l,j,z)],dt)
    low,t,_,v=min(records)
    passed=records[0][2]<0<records[-1][2]
    return result("Educational • circular Earth–Moon restricted three-body RK4",
                  "Lunar flyby" if passed else "Incomplete pass",
                  "Earth and the moving Moon both pull on the spacecraft. The curve measures height above the Moon. "
                  "This local encounter starts near the Moon and uses a circular lunar orbit, without dated ephemerides.",
                  dict(minimum_height_km=low,closest_sample_s=t,initial_range_rate_km_s=records[0][2],
                       final_range_rate_km_s=records[-1][2],earth_frame_speed_at_closest_km_s=v),
                  points,"Moon altitude (km)")


def transfer(target):
    sun=B["Sun"]["muKm3S2"]
    r=149597870.7
    end=r*{"Mars":1.523679,"Mercury":.387099}[target]
    a=(r+end)/2
    e=(end-r)/(end+r)
    values=dict(days=m.pi*m.sqrt(a**3/sun)/86400,
                departure_change_km_s=m.sqrt(sun*(2/r-1/a))-m.sqrt(sun/r),
                arrival_speed_difference_km_s=m.sqrt(sun*(2/end-1/a))-m.sqrt(sun/end))
    points=[]
    for i in range(121):
        E=i*m.pi/120
        points.append([m.sqrt(a**3/sun)*(E-e*m.sin(E)),a*(1-e*m.cos(E))/r])
    return result("Analytical • ideal coplanar circular orbits around the Sun",
                  "Ideal Earth → "+target,
                  ("Slow down to fall inward. The short trip can require a larger speed change." if e<0 else
                   "Speed up to reach a wider solar orbit. The longer arc takes more time.")+
                  " The curve ends at orbital radius only. No dated encounter, arrival burn or capture.",
                  values,points,"Sun distance (AU)")
