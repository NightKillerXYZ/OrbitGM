/* GMAT-style 3D orbit view. three.js vendored at vendor/three (no CDN).
   Classic script (no static imports, so node --test can require it);
   three.js loads lazily via dynamic import(), injectable for tests.
   Behaviour mirrors GMAT's OrbitView: black background, screen-fixed stars,
   red progressive track (zero-magnitude segments skipped), labelled X/Y/Z
   axes with arrowheads, textured central body with name, spacecraft marker
   with name, "Show full path" toggle (default off), Reset view button. */
(function(){
'use strict';
var BODY_RADII_KM={Earth:6378.137,Moon:1737.4,Mars:3396.2,Mercury:2439.7,Venus:6051.8,Jupiter:71492,Sun:695700,Saturn:60268,Uranus:25559,Neptune:24764};
var BODY_COLORS={Earth:0x4d8dff,Moon:0x9aa3b2,Mars:0xd4694e,Mercury:0x9c8d7d,Venus:0xe0a05e,Jupiter:0xd8b083,Sun:0xffb14e,Saturn:0xe3cf9d,Uranus:0x9fd8dd,Neptune:0x4d7dd1};
var TRACK_COLOR=0x55d9ff;
var LABEL_FRAC=0.04; /* label sprites are rescaled every frame to this fraction of camera distance (screen-fixed text) */
/* Texture alignment. Verified against the vendored three.js r160 SphereGeometry
   source (x = -r*cos(u*2PI)*sinT, y = r*cosT, z = r*sin(u*2PI)*sinT, uv = (u,1-v)):
   u = 0.5 is the equirectangular image centre = longitude 0, giving phi = PI and
   x = +r*sinT, i.e. longitude 0 faces local +X at zero mesh rotation. Every body
   mesh sits in a tilt group whose quaternion maps texture +Y onto the body pole
   (BODY_POLE_RADEC); Earth maps +Y to +Z exactly as the old baked rotateX did,
   keeping lon 0 on +X (lon 90E maps to +Y, matching atan2(y,x)). Hence no
   angular offset is needed: */
var EARTH_TEX_OFFSET_DEG=0;
function norm360(d){try{d=Number(d);if(!isFinite(d))return 0;d=d%360;if(d<0)d+=360;return d;}catch(e){return 0;}}
/* Body pole axes (IAU): right ascension / declination of the north pole in the
   MJ2000 equatorial frame (the telemetry frame, Z-up). The mesh pole (+Y in
   three.js sphere geometry) is rotated onto this direction for EVERY body,
   so texture poles never face the camera and no seam sits mid-disc. Earth
   (Dec 90) maps +Y to +Z exactly, preserving the long-standing Earth look. */
var BODY_POLE_RADEC={Earth:[0,90],Moon:[269.99,66.54],Mars:[317.68,52.89],
 Mercury:[281.010,61.414],Venus:[272.76,67.16],Jupiter:[268.057,64.495],
 Saturn:[40.589,83.537],Uranus:[257.311,-15.175],Neptune:[299.36,43.46],
 Sun:[286.13,63.87]};
/* IAU pole RA/Dec (deg) -> unit pole vector in scene (equatorial) coords. */
function poleDirFromRaDec(raDeg,decDeg){
 try{
  var ra=+raDeg*Math.PI/180,de=+decDeg*Math.PI/180;
  if(!isFinite(ra)||!isFinite(de))return null;
  return [Math.cos(de)*Math.cos(ra),Math.cos(de)*Math.sin(ra),Math.sin(de)];
 }catch(e){return null;}
}
/* Shortest-arc quaternion rotating unit vector f to unit vector t.
   Pure math (no THREE dependency) so node tests can check it directly. */
function quatFromUnitVectors(fx,fy,fz,tx,ty,tz){
 try{
  var fl=Math.sqrt(fx*fx+fy*fy+fz*fz),tl=Math.sqrt(tx*tx+ty*ty+tz*tz);
  if(!(fl>0)||!(tl>0))return null;
  fx/=fl;fy/=fl;fz/=fl;tx/=tl;ty/=tl;tz/=tl;
  var cx=fy*tz-fz*ty,cy=fz*tx-fx*tz,cz=fx*ty-fy*tx;
  var d=fx*tx+fy*ty+fz*tz;
  var w,x,y,z;
  if(d<-0.999999){
   /* Antiparallel: pick any orthogonal axis. */
   if(Math.abs(fx)<0.9){x=0;y=-fz;z=fy;}
   else{x=-fz;y=0;z=fx;}
   w=0;
  }else{w=1+d;x=cx;y=cy;z=cz;}
  var n=Math.sqrt(x*x+y*y+z*z+w*w);
  if(!(n>0))return null;
  return {x:x/n,y:y/n,z:z/n,w:w/n};
 }catch(e){return null;}
}
/* Orientation quaternion taking a three.js sphere (+Y pole) to the body's
   pole direction. Returns {x,y,z,w} or null. */
function bodyPoleQuat(body){
 try{
  var rd=BODY_POLE_RADEC[body];
  if(!rd)return {x:0,y:0,z:0,w:1};
  var p=poleDirFromRaDec(rd[0],rd[1]);
  if(!p)return {x:0,y:0,z:0,w:1};
  return quatFromUnitVectors(0,1,0,p[0],p[1],p[2])||{x:0,y:0,z:0,w:1};
 }catch(e){return {x:0,y:0,z:0,w:1};}
}
/* Procedural outer-planet visuals (no downloads: everything is generated in
   code on canvases). Textured bodies keep their image files; these cover
   only bodies with no vendored texture (Saturn, Uranus, Neptune) plus
   Mercury, whose vendored file is half-blank and ships no usable detail. */
var BODY_RING_RADII_KM={
 Saturn:{inner:74658,outer:136775},
 Uranus:{inner:41000,outer:49000}
};
/* Saturn ring structure (km): C faint, B bright, Cassini nearly transparent,
   A medium. [r0, r1, cssColor, alpha]. */
function saturnRingBands(){
 return [
  [74658,92000,'#d2c4aa',0.25],
  [92000,117580,'#ebe0be',0.95],
  [117580,122170,'#c8beab',0.04],
  [122170,136775,'#d7c9ad',0.6]
 ];
}
function uranusRingBands(){
 return [
  [41900,42300,'#b4dcdf',0.18],
  [44200,44600,'#b4dcdf',0.15],
  [47200,47700,'#b4dcdf',0.12]
 ];
}
function _hexRgb(h){
 try{
  var n=parseInt(String(h).slice(1),16);
  return [(n>>16)&255,(n>>8)&255,n&255];
 }catch(e){return [200,200,200];}
}
/* Ring alpha at radius (km): band alpha inside a band, 0 outside. */
function ringAlphaAt(body,rKm){
 try{
  var bands=body==='Saturn'?saturnRingBands():body==='Uranus'?uranusRingBands():null;
  if(!bands)return 0;
  var r=+rKm;if(!(r>=0))return 0;
  for(var i=0;i<bands.length;i++){
   if(r>=bands[i][0]&&r<=bands[i][1])return bands[i][3];
  }
  return 0;
 }catch(e){return 0;}
}
function _bandColorAt(bands,rKm){
 var d=[200,200,200,0];
 try{
  for(var i=0;i<bands.length;i++){
   if(rKm>=bands[i][0]&&rKm<=bands[i][1]){
    var c=_hexRgb(bands[i][2]);
    return [c[0],c[1],c[2],Math.round(bands[i][3]*255)];
   }
  }
 }catch(e){}
 return d;
}
/* RGBA [0-255] of the Saturn ring gradient at radial fraction 0..1. */
function saturnRingRGBA(frac){
 var R=BODY_RING_RADII_KM.Saturn;
 var r=R.inner+(+frac||0)*(R.outer-R.inner);
 return _bandColorAt(saturnRingBands(),r);
}
/* RGBA of the Uranus ring gradient at radial fraction 0..1. */
function uranusRingRGBA(frac){
 var R=BODY_RING_RADII_KM.Uranus;
 var r=R.inner+(+frac||0)*(R.outer-R.inner);
 return _bandColorAt(uranusRingBands(),r);
}
function _wrap01(u){var v=(+u)%1;if(!isFinite(v))return 0;if(v<0)v+=1;return v;}
function _gauss(x){return Math.exp(-x*x);}
/* Neptune procedural surface pixel: deep blue bands, a dark oval storm and
   thin white cirrus streaks. u in [0,1) wraps (tileable), v in [0,1]
   (1 = north). Returns [r,g,b,a] 0..255. */
function neptunePixel(u,v){
 try{
  var uu=_wrap01(u),vv=Math.max(0,Math.min(1,+v||0));
  var lat=(0.5-vv)*180;
  var band=1+0.07*Math.sin(lat*0.35+1.7)+0.05*Math.sin(lat*0.9+0.4);
  var r=30*band,g=64*band,b=148*band;
  var du=Math.abs(uu-0.35);if(du>0.5)du=1-du;
  var ex=du*360*Math.cos(lat*Math.PI/180)/13,ey=(lat+22)/7;
  var e2=ex*ex+ey*ey;
  if(e2<1){var dk=0.45+0.2*e2;r*=dk;g*=dk;b*=dk;}
  else if(e2<1.7){var rim=1+0.18*(1-(e2-1)/0.7);r*=rim;g*=rim;b*=rim;}
  var streaks=[[18,0.10,0.28,0.22],[5,0.30,0.62,0.18],[-8,0.45,0.85,0.25]];
  for(var i=0;i<streaks.length;i++){
   var sl=streaks[i][0],u0=streaks[i][1],u1=streaks[i][2],sa=streaks[i][3];
   if(uu>=u0&&uu<=u1){
    var w=_gauss((lat-sl)/1.6)*sa;
    r+=(225-r)*w;g+=(235-g)*w;b+=(245-b)*w;
   }
  }
  return [Math.max(0,Math.min(255,Math.round(r))),Math.max(0,Math.min(255,Math.round(g))),Math.max(0,Math.min(255,Math.round(b))),255];
 }catch(e){return [28,58,140,255];}
}
/* Saturn banded globe pixel: pale gold/cream latitude bands plus a few
   soft spots/streaks (low contrast, so the bands still dominate). */
function saturnGlobePixel(u,v){
 try{
  var uu=_wrap01(u),vv=Math.max(0,Math.min(1,+v||0));
  var lat=(0.5-vv)*180;
  var band=1+0.09*Math.sin(lat*0.30+0.8)+0.05*Math.sin(lat*0.75+2.1)+0.03*Math.sin(lat*1.7+0.5);
  var eq=1+0.06*_gauss(lat/22);
  var r=226*band*eq,g=203*band*eq,b=164*band*eq;
  var spots=[[0.22,14,5,0.045],[0.58,-12,6,-0.04],[0.83,32,4,0.05]];
  for(var i=0;i<spots.length;i++){
   var su=spots[i][0],sl=spots[i][1],ss=spots[i][2],sa=spots[i][3];
   var du=uu-su;du-=Math.round(du);
   var w=sa*_gauss(Math.sqrt((du*360*Math.cos(lat*Math.PI/180)/ss)*(du*360*Math.cos(lat*Math.PI/180)/ss)+((lat-sl)/ss)*((lat-sl)/ss)));
   r*=1+w;g*=1+w;b*=1+w*0.9;
  }
  var streaks=[[6,0.15,0.45,0.03],[-20,0.55,0.9,0.028]];
  for(var j=0;j<streaks.length;j++){
   if(uu>=streaks[j][1]&&uu<=streaks[j][2]){
    var ws=streaks[j][3]*_gauss((lat-streaks[j][0])/1.8);
    r+=(240-r)*ws;g+=(235-g)*ws;b+=(220-b)*ws;
   }
  }
  return [Math.max(0,Math.min(255,Math.round(r))),Math.max(0,Math.min(255,Math.round(g))),Math.max(0,Math.min(255,Math.round(b))),255];
 }catch(e){return [222,200,160,255];}
}
/* Deterministic 0..1 hash from integer cell coords (no Math.random, so the
   texture is identical on every load and in Node tests). */
function _hash2(ix,iy){
 try{
  var h=(((ix|0)*374761393)+((iy|0)*668265263))|0;
  h=(h^(h>>>13))|0;h=(h*1274126177)|0;h=(h^(h>>>16))>>>0;
  return h/4294967295;
 }catch(e){return 0.5;}
}
/* Mercury globe pixel: grey-brown base with darker maria patches, dense
   small craters (dark floors, bright rims) and a few rayed craters.
   Tileable in u (integer-frequency variation + wrapped crater cells). */
var MERCURY_RAYED=[[0.62,0.42,4.5,11],[0.18,0.60,3.0,9],[0.83,0.30,2.2,7],[0.40,0.72,3.6,13],[0.05,0.25,2.6,8],[0.71,0.66,2.0,6],[0.30,0.15,2.4,10]];
function mercuryPixel(u,v){
 try{
  var uu=_wrap01(u),vv=Math.max(0,Math.min(1,+v||0));
  var TAU=6.283185307179586;
  var n=0.5+0.28*Math.sin(TAU*(3*uu)+1.1)*Math.sin(TAU*(2*vv)+0.4)
          +0.14*Math.sin(TAU*(7*uu)+2.9)*Math.sin(TAU*(5*vv)+1.3)
          +0.08*Math.sin(TAU*(13*uu)+0.7)*Math.sin(TAU*(11*vv)+2.2);
  var dark=1-0.22*Math.max(0,Math.sin(TAU*(2*uu)+0.5)*Math.sin(3.141592653589793*vv+0.2));
  var r=(148+26*n)*dark,g=(132+24*n)*dark,b=(112+20*n)*dark;
  /* Fade small-crater detail near the poles: equirectangular texels
     converge there, so unfiltered craters smear into radial streaks. */
  var alat=Math.abs((0.5-vv)*180);
  var pf=Math.max(0,Math.min(1,(75-alat)/10));
  var GW=140,GH=70;
  var cx0=Math.floor(uu*GW),cy0=Math.floor(vv*GH);
  for(var ax=-1;ax<=1;ax++)for(var ay=-1;ay<=1;ay++){
   var ix=((cx0+ax)%GW+GW)%GW,iy=cy0+ay;
   if(iy<0||iy>=GH)continue;
   var h1=_hash2(ix,iy);
   if(h1>0.62)continue;
   var px=(ix+0.15+0.7*_hash2(ix,iy+7919))/GW;
   var py=(iy+0.15+0.7*_hash2(ix+104729,iy+3))/GH;
   var rd=0.4+1.1*_hash2(ix+31,iy+17);
   var du=uu-px;du-=Math.round(du);
   var dx=du*360,dy=(vv-py)*180;
   var d=Math.sqrt(dx*dx+dy*dy);
   if(d>=rd*1.6)continue;
   if(d<rd){var k=d/rd,sh=1-0.38*pf*(1-k*k);r*=sh;g*=sh;b*=sh;}
   var w=(d-rd)/(rd*0.25+1e-6);
   if(w>-2&&w<2){var rim=1+0.45*pf*_gauss(w);r*=rim;g*=rim;b*=rim;}
  }
  for(var ci=0;ci<MERCURY_RAYED.length;ci++){
   var F=MERCURY_RAYED[ci],fx=F[0],fy=F[1],fr=F[2],sp=F[3];
   var fu=uu-fx;fu-=Math.round(fu);
   var fdx=fu*360,fdy=(vv-fy)*180;
   var fd=Math.sqrt(fdx*fdx+fdy*fdy);
   if(fd>fr*7)continue;
   if(fd<fr){var fk=fd/fr,fsh=1-0.30*pf*(1-fk*fk);r*=fsh;g*=fsh;b*=fsh;
    var fw=(fd-fr)/(fr*0.25+1e-6);
    if(fw>-2&&fw<2){var fr2=1+0.5*pf*_gauss(fw);r*=fr2;g*=fr2;b*=fr2;}}
   else{var ang=Math.atan2(fdy,fdx+1e-9);
    var ray=pf*Math.exp(-fd/(fr*7))*0.35*Math.pow(0.5+0.5*Math.sin(ang*sp+fx*20),2);
    r+=(235-r)*ray;g+=(230-g)*ray;b+=(220-b)*ray;}
  }
  return [Math.max(0,Math.min(255,Math.round(r))),Math.max(0,Math.min(255,Math.round(g))),Math.max(0,Math.min(255,Math.round(b))),255];
 }catch(e){return [150,134,114,255];}
}
/* Uranus globe pixel: pale cyan with very subtle banding, a few faint
   longitude spots/streaks (kept subtle — the real planet is nearly
   featureless), and a slightly brighter paler cap over the sunward
   (south, in the fixed scene lighting) pole. */
function uranusGlobePixel(u,v){
 try{
  var uu=_wrap01(u),vv=Math.max(0,Math.min(1,+v||0));
  var lat=(0.5-vv)*180;
  var band=1+0.025*Math.sin(lat*0.5+1.2)+0.015*Math.sin(lat*1.3+0.3);
  var r=168*band,g=208*band,b=216*band;
  var spots=[[0.18,12,6,0.05],[0.47,-8,5,0.04],[0.74,28,7,0.045],[0.31,-35,4,0.035]];
  for(var i=0;i<spots.length;i++){
   var su=spots[i][0],sl=spots[i][1],ss=spots[i][2],sa=spots[i][3];
   var du=uu-su;du-=Math.round(du);
   var dx=du*360*Math.cos(lat*Math.PI/180),dy=lat-sl;
   var w=sa*_gauss(Math.sqrt(dx*dx+dy*dy)/ss);
   r*=1+w;g*=1+w;b*=1+w*0.9;
  }
  var streaks=[[8,0.10,0.35,0.03],[-14,0.55,0.85,0.025]];
  for(var j=0;j<streaks.length;j++){
   if(uu>=streaks[j][1]&&uu<=streaks[j][2]){
    var ws=streaks[j][3]*_gauss((lat-streaks[j][0])/1.8);
    r+=(235-r)*ws;g+=(240-g)*ws;b+=(242-b)*ws;
   }
  }
  if(lat<-60){
   var k=Math.max(0,Math.min(1,(-60-lat)/30));
   r+=(190-r)*0.12*k;g+=(222-g)*0.12*k;b+=(228-b)*0.12*k;
  }
  return [Math.max(0,Math.min(255,Math.round(r))),Math.max(0,Math.min(255,Math.round(g))),Math.max(0,Math.min(255,Math.round(b))),255];
 }catch(e){return [168,208,216,255];}
}
/* Flat annulus in the XZ plane (normal +Y): positions/uv/index arrays.
   uv.u is the radial fraction (0 inner .. 1 outer), v is angular/2PI. */
function buildAnnulus(innerR,outerR,radialSteps,angularSteps){
 var positions=[],uvs=[],index=[];
 try{
  var nr=Math.max(1,Math.floor(+radialSteps)||1),na=Math.max(3,Math.floor(+angularSteps)||3);
  var ri=+innerR,ro=+outerR;
  if(!(ro>ri)||!(ri>=0))return {positions:positions,uvs:uvs,index:index};
  for(var i=0;i<=nr;i++){
   var f=i/nr,r=ri+(ro-ri)*f;
   for(var j=0;j<=na;j++){
    var a=j/na*Math.PI*2;
    positions.push(r*Math.cos(a),0,r*Math.sin(a));
    uvs.push(f,j/na);
   }
  }
  for(var k=0;k<nr;k++){
   for(var l=0;l<na;l++){
    var a0=k*(na+1)+l,b0=a0+na;
    index.push(a0,b0,a0+1,b0,b0+1,a0+1);
   }
  }
 }catch(e){}
 return {positions:positions,uvs:uvs,index:index};
}
function earthTexAngleDeg(lonDeg){try{var l=+lonDeg;if(!isFinite(l))return null;return norm360(l+EARTH_TEX_OFFSET_DEG);}catch(e){return null;}}
/* Inertial-frame spin of the Earth mesh (deg): GMST at the epoch plus elapsed
   telemetry time, so the texture agrees with the ground track's eciToLatLon
   (lon = atan2(y,x) - GMST). gmstDegFn is GroundTrack.gmstDeg (same helper). */
function earthSpinDeg(jd,gmstDegFn){try{jd=+jd;if(!isFinite(jd))return null;var g=(typeof gmstDegFn==='function')?gmstDegFn(jd):null;if(g==null||!isFinite(+g))return null;return norm360(+g+EARTH_TEX_OFFSET_DEG);}catch(e){return null;}}
/* Mesh-local test-marker position (pure math for node tests): polar axis
   is the mesh +Y (the axis the mesh spins about), so the pole dot sits at
   (0,R,0) and never moves. */
function markerLocalPos(R,lonDeg,latDeg){
  try{
   var r=+R;if(!(r>0))return null;
   var lo=(+lonDeg||0)*Math.PI/180,la=(+latDeg||0)*Math.PI/180;
   return [r*Math.cos(la)*Math.cos(lo),r*Math.sin(la),-r*Math.cos(la)*Math.sin(lo)];
  }catch(e){return null;}
 }
 /* Sidereal rotation periods (hours, negative = retrograde) for planet
   self-rotation about the local pole (+Y in the tilt group). Earth keeps
   its GMST-anchored path above; other bodies spin at a constant rate so
   long replays visibly rotate (phase is arbitrary — physics never reads
   texture longitude). Mercury 1407.6, Venus -5832.5, Moon 655.728
   (27.3217 d), Mars 24.6229, Jupiter 9.9250, Saturn 10.656, Uranus -17.24,
   Neptune 16.11, Sun 609.12 (25.38 d). */
var BODY_SIDEREAL_DAY_H={Mercury:1407.6,Venus:-5832.5,Moon:655.728,Mars:24.6229,Jupiter:9.925,Saturn:10.656,Uranus:-17.24,Neptune:16.11,Sun:609.12};
/* Generic spin (deg) at elapsed replay seconds. Null for Earth (GMST path),
   unknown bodies, or bad input. */
function bodySpinDeg(body,tSecs){try{
 if(body==='Earth')return null;
 var p=BODY_SIDEREAL_DAY_H[body];
 if(!(isFinite(+p)&&+p!==0))return null;
 var t=+tSecs;if(!isFinite(t))return null;
 return norm360(360*t/(+p*3600));
}catch(e){return null;}}
var FAINT_OPACITY=0.4;
var MAX_LINE_POINTS=5000;
var STAR_COUNT=400;
/* Body-axes overlay choice remembered for the page session (null = never
   touched: Uranus/Saturn default ON so their spin is visible, everything
   else OFF). setResult copies it into S.showAxes each run. */
var axesChoice=null;
/* Obliquity to the body's own orbit (deg; NASA fact sheets; Sun value is
   to the ecliptic). Display-only: explains the pole tilt seen in the
   MJ2000Eq scene, whose equator is NOT the body's equator. */
var BODY_OBLIQUITY_DEG={Mercury:0.03,Venus:177.36,Earth:23.44,Moon:6.68,Mars:25.19,Jupiter:3.13,Saturn:26.73,Uranus:97.77,Neptune:28.32,Sun:7.25};
/* Magenta family: clearly different from the frame axes (red/green/blue),
   the red trajectory and the white spacecraft marker. */
var AXIS_COLOR=0xff4fd8;
/* Orange prime meridian: distinct from the pink axis/equator at a glance. */
var MERIDIAN_COLOR=0xff9500;
/* Reference-frame view: the scene renders telemetry (equatorial J2000)
   as-is; the ecliptic view tips the whole world about X by the obliquity
   so the ecliptic plane lies flat ("up" becomes ecliptic north).
   Ecliptic is the default; equatorial matches the pre-fix4 look.
   The choice is remembered for the page session (null = never touched). */
var ECLIPTIC_OBLIQUITY_DEG=23.4392911;
var eclipticChoice=true;
function eclipticWorldRotationX(ecliptic){
 try{return ecliptic?-ECLIPTIC_OBLIQUITY_DEG*Math.PI/180:0;}catch(e){return 0;}
}
function defaultEclipticView(userChoice){
 try{if(typeof userChoice==='boolean')return userChoice;return true;}catch(e){return true;}
}
/* Body pole tilt to the ecliptic (deg), computed live from the IAU pole
   direction. Null when the pole is unknown. Pure so node tests can drive it. */
function tiltToEclipticDeg(body){
 try{
  var rd=BODY_POLE_RADEC[body];
  if(!rd)return null;
  var p=poleDirFromRaDec(rd[0],rd[1]);
  var e=poleDirFromRaDec(270,90-ECLIPTIC_OBLIQUITY_DEG);
  if(!p||!e)return null;
  var d=p[0]*e[0]+p[1]*e[1]+p[2]*e[2];
  if(d>1)d=1;if(d<-1)d=-1;
  return Math.acos(d)*180/Math.PI;
 }catch(err){return null;}
}
/* Frame-axis label for the current view: Xe/Ye/Ze in the ecliptic view,
   bare X/Y/Z in the equatorial view. Pure so node tests can drive it. */
function frameAxisName(nm,ecliptic){
 try{var s=String(nm==null?'':nm);return ecliptic?s+'e':s;}catch(e){return 'X';}
}
/* One-line 3D note: which plane is up, and that the numbers stay in the
   telemetry frame. Pure so node tests can drive it. */
function viewNoteText(ecliptic,frame){
 try{
  var f=String(frame==null?'':frame).trim()||'telemetry frame';
  return 'View: '+(ecliptic?'ecliptic':'equatorial')+' - Numbers: '+f;
 }catch(e){return 'View: ecliptic';}
}
/* Tooltip for the tilt caption: why the live-computed tilt to the
   ecliptic can differ from the textbook obliquity in the last digit. */
function whyObliquityDiffersText(){
 return 'Textbook obliquity is measured to the body\u2019s own orbit plane (rounded, standard epoch); the tilt here is to the ecliptic, computed live from the IAU pole direction.';
}
/* Caption title font size (px on the 512-wide canvas) chosen from the
   text length so the sentence fits instead of clipping. Pure helper. */
function captionFontPx(text){
 try{var n=String(text==null?'':text).length;if(n<=50)return 20;if(n<=62)return 17;if(n<=72)return 14;return 12;}catch(e){return 20;}
}
/* Axis-overlay caption sentence: tilt to the ecliptic (live from the IAU
   pole) plus the textbook value when it differs, then the spin label. */
function axisCaptionText(body){
 try{
  var tilt=tiltToEclipticDeg(body),spin=bodySpinLabel(body);
  var t=(tilt==null||!isFinite(tilt))?'?':(Math.round(tilt*100)/100)+' deg';
  var s='Tilt to ecliptic '+t+', rotation '+(spin||'?');
  try{
   var tb=BODY_OBLIQUITY_DEG[body];
   if(tilt!=null&&isFinite(tilt)&&isFinite(+tb)&&Math.abs(tilt-(+tb))>=0.005){
    s+=' (textbook '+tb+' deg)';
   }
  }catch(e){}
  return s;
 }catch(e){return 'Tilt to ecliptic ?';}
}
/* Redraw one frame-axis label sprite in place (Xe/Ye/Ze vs X/Y/Z) without
   rebuilding the scene: repaint its canvas and flag the texture for
   upload. Entry shape: {sp, name, color}. Never throws. */
function redrawFrameLabel(entry,ecliptic){
 try{
  if(!entry||!entry.sp||!entry.sp.material||!entry.sp.material.map)return;
  var tex=entry.sp.material.map,cv=null;
  try{cv=tex.image||null;}catch(e){cv=null;}
  if(!cv||typeof cv.getContext!=='function')return;
  var g=null;
  try{g=cv.getContext('2d');}catch(e){g=null;}
  if(!g)return;
  var label=frameAxisName(entry.name,ecliptic);
  try{if(g.clearRect)g.clearRect(0,0,cv.width||128,cv.height||64);}catch(e){}
  try{g.font='28px sans-serif';g.textAlign='center';g.textBaseline='middle';}catch(e){}
  try{g.fillStyle=entry.color||'#ffffff';}catch(e){}
  try{g.fillText(String(label),(cv.width||128)/2,(cv.height||64)/2+2);}catch(e){}
  try{tex.needsUpdate=true;}catch(e){}
 }catch(e){}
}
/* "23.9 h" / "17.2 h (retrograde)" / null. Earth uses its sidereal day
   (the GMST path spins at that rate); unknown bodies give null. */
function bodySpinLabel(body){
 try{
  if(body==='Earth')return '23.9 h';
  var p=BODY_SIDEREAL_DAY_H[body];
  if(!(isFinite(+p)&&+p!==0))return null;
  var a=Math.abs(+p);
  var t=(Math.round(a*10)/10)+' h';
  if(+p<0)t+=' (retrograde)';
  return t;
 }catch(e){return null;}
}
/* Overlay default for a fresh run: Uranus/Saturn ON (their spin is
   otherwise invisible), everything else OFF — unless the user already
   toggled the checkbox this session. Pure so node tests can drive it. */
function defaultShowAxes(body,userChoice){
 try{
  if(typeof userChoice==='boolean')return userChoice;
  return body==='Uranus'||body==='Saturn';
 }catch(e){return false;}
}
function bodyRadiusKm(name){try{var r=BODY_RADII_KM[name];if(typeof r==='number'&&isFinite(r)&&r>0)return r;}catch(e){return null;}return null;}
function bodyColorHex(name){try{var c=BODY_COLORS[name];if(typeof c==='number')return c;}catch(e){return 0x8fa6c8;}return 0x8fa6c8;}
/* Texture file read for a central body (lowercase name + .jpg). */
function textureFileFor(body){return 'assets/textures/'+String(body==null?'':body).toLowerCase()+'.jpg';}
/* Optional 3D spacecraft model (may not exist; never throws). */
function modelFileFor(){return 'assets/models/spacecraft.3ds';}
/* Evenly decimate to at most max points, keeping first and last. */
function decimatePoints(pts,max){
 try{
  var n=Array.isArray(pts)?pts.length:0;
  var m=(max==null?MAX_LINE_POINTS:max);
  if(!n)return [];
  if(n<=m)return pts.slice();
  if(m<=1)return [pts[0]];
  if(m===2)return [pts[0],pts[n-1]];
  var out=[];
  for(var i=0;i<m;i++)out.push(pts[Math.round(i*(n-1)/(m-1))]);
  return out;
 }catch(e){return [];}
}
function clamp01(f){f=Number(f);if(!isFinite(f))return 0;return f<0?0:f>1?1:f;}
/* Interpolated [x,y,z] at elapsed time t from parallel time/position arrays. */
function sampleAtTimes(times,xs,ys,zs,t){
 try{
  var n=Math.min(times.length,xs.length,ys.length,zs.length);
  if(!n)return null;
  var tt=Number(t);
  if(!isFinite(tt))tt=Number(times[0])||0;
  if(tt<=Number(times[0]))return [+xs[0],+ys[0],+zs[0]];
  if(tt>=Number(times[n-1]))return [+xs[n-1],+ys[n-1],+zs[n-1]];
  var i=0;
  while(i<n-2&&Number(times[i+1])<=tt)i++;
  var t0=Number(times[i]),t1=Number(times[i+1]);
  var f=(t1>t0)?(tt-t0)/(t1-t0):0;
  return [+xs[i]+((+xs[i+1])-(+xs[i]))*f,+ys[i]+((+ys[i+1])-(+ys[i]))*f,+zs[i]+((+zs[i+1])-(+zs[i]))*f];
 }catch(e){return null;}
}
function countAtOrBefore(times,t){
 try{
  var n=0;
  for(var i=0;i<times.length;i++){if(Number(times[i])<=t)n++;else break;}
  return n;
 }catch(e){return 0;}
}
/* Split decimated points into runs, dropping exact-zero samples so no drawn
   segment ever has an endpoint at the origin (GMAT skips zero-magnitude points). */
function splitRuns(pts,times){
 var runs=[],cp=[],ct=[];
 try{
  var n=Math.min(Array.isArray(pts)?pts.length:0,Array.isArray(times)?times.length:0);
  for(var i=0;i<n;i++){
   var p=pts[i]||[0,0,0];
   var x=+p[0]||0,y=+p[1]||0,z=+p[2]||0;
   if(!(x*x+y*y+z*z>0)){
    if(cp.length>1)runs.push({pts:cp,times:ct});
    cp=[];ct=[];
    continue;
   }
   cp.push([x,y,z]);ct.push(times[i]);
  }
  if(cp.length>1)runs.push({pts:cp,times:ct});
 }catch(e){}
 return runs;
}
async function loadThree(deps){
 if(deps&&deps.THREE&&deps.OrbitControls)return {THREE:deps.THREE,OrbitControls:deps.OrbitControls,TDSLoader:(deps&&deps.TDSLoader)||null};
 var THREE=await import('./vendor/three/three.module.min.js');
 var oc=await import('./vendor/three/OrbitControls.js');
 var TDS=null;
 try{var tm=await import('./vendor/three/TDSLoader.js');TDS=(tm&&tm.TDSLoader)||null;}catch(e){TDS=null;}
 return {THREE:THREE,OrbitControls:oc.OrbitControls,TDSLoader:TDS};
}
/* Body material: textured when assets/textures/<body>.jpg loads, otherwise a
   plain shaded sphere. A missing texture never throws. */
/* Procedural globe/ring/glow builders (canvas-generated, no downloads).
   Used for bodies with no vendored texture; textured bodies are untouched. */
function proceduralPixelFn(body){
 if(body==='Saturn')return saturnGlobePixel;
 if(body==='Uranus')return uranusGlobePixel;
 if(body==='Neptune')return neptunePixel;
 if(body==='Mercury')return mercuryPixel;
 return null;
}
function makeProceduralGlobe(THREE,body){
 try{
  var paint=proceduralPixelFn(body);
  if(!paint)return null;
  var W=1024,H=512;
  var cv=document.createElement('canvas');cv.width=W;cv.height=H;
  var g=cv.getContext('2d');if(!g)return null;
  var img=g.createImageData(W,H);
  for(var y=0;y<H;y++){
   var v=1-y/(H-1);
   for(var x=0;x<W;x++){
    var p=paint(x/(W-1),v),o=(y*W+x)*4;
    img.data[o]=p[0];img.data[o+1]=p[1];img.data[o+2]=p[2];img.data[o+3]=p[3];
   }
  }
  g.putImageData(img,0,0);
  var tex=new THREE.CanvasTexture(cv);
  try{if(THREE.SRGBColorSpace!=null)tex.colorSpace=THREE.SRGBColorSpace;}catch(e){}
  if(body==="Sun")return new THREE.MeshBasicMaterial({map:tex});
  return new THREE.MeshStandardMaterial({map:tex,roughness:0.95,metalness:0});
 }catch(e){return null;}
}
function makeRingGradient(THREE,body){
 try{
  var W=256,H=4;
  var cv=document.createElement('canvas');cv.width=W;cv.height=H;
  var g=cv.getContext('2d');if(!g)return null;
  var img=g.createImageData(W,H);
  for(var x=0;x<W;x++){
   var f=x/(W-1),px=body==='Saturn'?saturnRingRGBA(f):uranusRingRGBA(f);
   for(var y=0;y<H;y++){var o=(y*W+x)*4;img.data[o]=px[0];img.data[o+1]=px[1];img.data[o+2]=px[2];img.data[o+3]=px[3];}
  }
  g.putImageData(img,0,0);
  var tex=new THREE.CanvasTexture(cv);
  try{if(THREE.SRGBColorSpace!=null)tex.colorSpace=THREE.SRGBColorSpace;}catch(e){}
  return tex;
 }catch(e){return null;}
}
function makeRingMesh(THREE,body){
 try{
  if(body!=='Saturn'&&body!=='Uranus')return null;
  var spec=BODY_RING_RADII_KM[body];if(!spec)return null;
  var geo=buildAnnulus(spec.inner,spec.outer,body==='Saturn'?120:48,180);
  if(!geo.positions.length)return null;
  var g=new THREE.BufferGeometry();
  g.setAttribute('position',new THREE.Float32BufferAttribute(geo.positions,3));
  g.setAttribute('uv',new THREE.Float32BufferAttribute(geo.uvs,2));
  g.setIndex(geo.index);
  var tex=makeRingGradient(THREE,body);
  if(!tex)return null;
  var mat=new THREE.MeshBasicMaterial({map:tex,transparent:true,side:THREE.DoubleSide,depthWrite:false});
  return new THREE.Mesh(g,mat);
 }catch(e){return null;}
}
/* Outer extent (km) a body visual needs to stay in frame: ring outer edge
   for ringed bodies, glow sprite half-size for Neptune, else the body itself.
   Pure math so node tests and applyAll share it. */
function visualOuterKm(body,R){
 try{
  var r=+R;if(!(r>0))r=0;
  var spec=(typeof BODY_RING_RADII_KM!=='undefined')?BODY_RING_RADII_KM[body]:null;
  var m=r;
  if(spec&&isFinite(+spec.outer))m=Math.max(m,+spec.outer);
  if(body==='Neptune')m=Math.max(m,r*1.5);
  return m;
 }catch(e){return (+R>0)?+R:1;}
}
function makeAtmosphereGlow(THREE,body,R){
 try{
  if(body!=='Neptune')return null;
  var S=256,cv=document.createElement('canvas');cv.width=S;cv.height=S;
  var g=cv.getContext('2d');if(!g)return null;
  var grad=g.createRadialGradient(S/2,S/2,0,S/2,S/2,S/2);
  grad.addColorStop(0,'rgba(70,120,230,0)');
  grad.addColorStop(0.62,'rgba(70,120,230,0)');
  grad.addColorStop(0.78,'rgba(90,140,245,0.35)');
  grad.addColorStop(1,'rgba(90,140,245,0)');
  g.fillStyle=grad;g.fillRect(0,0,S,S);
  var tex=new THREE.CanvasTexture(cv);
  try{if(THREE.SRGBColorSpace!=null)tex.colorSpace=THREE.SRGBColorSpace;}catch(e){}
  var mat=new THREE.SpriteMaterial({map:tex,transparent:true,opacity:0.9,blending:THREE.AdditiveBlending,depthWrite:false});
  var sp=new THREE.Sprite(mat);
  sp.scale.set(R*2.9,R*2.9,1);
  return sp;
 }catch(e){return null;}
}
async function bodyMaterial(THREE,body){
 var color=bodyColorHex(body);
 try{
  var loader=new THREE.TextureLoader();
  var tex=await loader.loadAsync(textureFileFor(body));
  try{if(tex&&THREE.SRGBColorSpace!=null)tex.colorSpace=THREE.SRGBColorSpace;}catch(e){}
  return new THREE.MeshStandardMaterial({map:tex,roughness:0.95,metalness:0});
 }catch(e){
  try{
   if(body==="Sun")return new THREE.MeshBasicMaterial({color:0xffc456});
   var proc=(typeof makeProceduralGlobe==="function")?makeProceduralGlobe(THREE,body):null;
   if(proc)return proc;
  }catch(ee){}
  try{return new THREE.MeshStandardMaterial({color:color,roughness:0.9,metalness:0.05});}catch(e2){return null;}
 }
}
function makeTextSprite(THREE,label,colorCss,sizeKm){
 try{
  var c=document.createElement('canvas');c.width=128;c.height=64;
  var g=c.getContext('2d');
  g.font='28px sans-serif';g.textAlign='center';g.textBaseline='middle';
  g.fillStyle=colorCss;g.fillText(String(label),64,34);
  var tex=new THREE.CanvasTexture(c);
  var mat=new THREE.SpriteMaterial({map:tex,transparent:true,depthTest:false});
  var sp=new THREE.Sprite(mat);
  sp.scale.set(sizeKm,sizeKm/2,1);
  return sp;
 }catch(e){return null;}
}
/* Axis end label (N/S): big square canvas with an oversized glyph so the
   letter stays legible at the default 3x-fit camera distance, where the
   render loop maps every label to a small fixed screen fraction. */
function makeAxisLabel(THREE,label,sizeKm){
 try{
  var c=document.createElement('canvas');c.width=128;c.height=128;
  var g=c.getContext('2d');
  g.font='84px sans-serif';g.textAlign='center';g.textBaseline='middle';
  g.fillStyle='#ffffff';g.fillText(String(label),64,68);
  var tex=new THREE.CanvasTexture(c);
  var mat=new THREE.SpriteMaterial({map:tex,transparent:true,depthTest:false});
  var sp=new THREE.Sprite(mat);
  sp.scale.set(sizeKm,sizeKm,1);
  try{sp.isAxesLabel=true;}catch(e){}
  return sp;
 }catch(e){return null;}
}
/* Wide caption sprite for the axis overlay (512x64 canvas): line 1 is the
   tilt/rotation sentence, line 2 the colour legend. A dark pill sits
   behind the text so it stays readable over bright textures. */
function makeAxisCaption(THREE,text,colorCss,sizeKm){
 try{
  var c=document.createElement('canvas');c.width=512;c.height=64;
  var g=c.getContext('2d');
  try{
   g.fillStyle='rgba(6,12,24,0.78)';
   if(g.roundRect){g.beginPath();g.roundRect(2,2,508,60,12);g.fill();}
   else{g.fillRect(2,2,508,60);}
   try{g.strokeStyle='rgba(255,215,242,0.35)';g.lineWidth=1;g.strokeRect(2.5,2.5,507,59);}catch(e){}
  }catch(e){}
  g.font=captionFontPx(text)+'px sans-serif';g.textAlign='center';g.textBaseline='middle';
  g.fillStyle=colorCss;g.fillText(String(text),256,22);
  g.font='15px sans-serif';g.fillStyle='#f2b8dc';
  g.fillText('pink: spin axis + equator ring, orange: 0 deg meridian',256,47);
  var tex=new THREE.CanvasTexture(c);
  var mat=new THREE.SpriteMaterial({map:tex,transparent:true,depthTest:false});
  var sp=new THREE.Sprite(mat);
  sp.scale.set(sizeKm,sizeKm/8,1);
  try{sp.isAxisCaption=true;}catch(e){}
  return sp;
 }catch(e){return null;}
}
/* Line loop with graceful fallback when THREE.LineLoop is unavailable
   (stubbed test environments): closes the loop manually for Line. */
function newLineLoop(THREE,points,mat){
 try{
  var g=new THREE.BufferGeometry();
  g.setAttribute('position',new THREE.Float32BufferAttribute(points,3));
  if(THREE.LineLoop){try{return new THREE.LineLoop(g,mat);}catch(e){}}
  if(THREE.Line){
   var pts=points.slice();pts.push(points[0],points[1],points[2]);
   var g2=new THREE.BufferGeometry();
   g2.setAttribute('position',new THREE.Float32BufferAttribute(pts,3));
   return new THREE.Line(g2,mat);
  }
 }catch(e){}
 return null;
}
/* Body-axes overlay. The returned group (axis line, equator ring, N/S
   labels, caption) joins the TILT group (pole-aligned, never spins); the
   prime meridian joins the BODY mesh (spins with the texture). Labels ride
   along in out.labels for the caller to register for screen-size scaling.
   Annotation positions stay inside the default frame: pole-to-pole axis
   (+/-0.98r), arrowhead tip ~1.06r, N/S at +/-1.12r with oversized glyphs,
   caption pill at -1.00r (south, clear of the S label). */
function buildAxesObjects(THREE,body,R,fitMax){
 var out={group:null,meridian:null,caption:null,labels:[]};
 try{
  var r=+R;if(!(r>0))return out;
  /* Caption width tracks the fitted view (not the globe): with huge ring
     systems the camera sits far out, and an R-scaled caption would shrink
     to a few pixels. ~20% of the screen width everywhere. */
  var fm=(+fitMax>0)?+fitMax:r*1.2;
  var mat;
  try{mat=new THREE.LineBasicMaterial({color:AXIS_COLOR});}catch(e){mat=null;}
  var grp=null;
  try{grp=(typeof THREE.Group==='function')?new THREE.Group():null;}catch(e){grp=null;}
  if(!grp||!mat)return out;
  try{
   var ag=new THREE.BufferGeometry();
   ag.setAttribute('position',new THREE.Float32BufferAttribute([0,-0.98*r,0,0,0.98*r,0],3));
   var axMat=null;
   try{
    if(typeof THREE.LineDashedMaterial==='function'){
     axMat=new THREE.LineDashedMaterial({color:AXIS_COLOR,dashSize:Math.max(r*0.07,0.001),gapSize:Math.max(r*0.045,0.001),transparent:true,opacity:0.95,depthTest:false});
    }else{
     axMat=new THREE.LineBasicMaterial({color:AXIS_COLOR,transparent:true,opacity:0.95,depthTest:false});
    }
   }catch(e){axMat=null;}
   if(!axMat){try{axMat=new THREE.LineBasicMaterial({color:AXIS_COLOR});}catch(e2){axMat=null;}}
   var ax=new THREE.Line(ag,axMat);
   try{if(ax.computeLineDistances)ax.computeLineDistances();}catch(e){}
   try{ax.frustumCulled=false;}catch(e){}
   grp.add(ax);
  }catch(e){}
  try{
   var ahead=null;
   try{
    if(typeof THREE.ConeGeometry==='function'&&typeof THREE.MeshBasicMaterial==='function'&&typeof THREE.Mesh==='function'){
     var cg=new THREE.ConeGeometry(Math.max(r*0.03,0.0005),Math.max(r*0.08,0.001),12);
     var cm=new THREE.MeshBasicMaterial({color:AXIS_COLOR,transparent:true,opacity:0.95,depthTest:false});
     ahead=new THREE.Mesh(cg,cm);
     ahead.position.set(0,0.98*r+Math.max(r*0.04,0.0005),0);
    }
   }catch(e){}
   if(ahead){try{ahead.frustumCulled=false;}catch(e){}grp.add(ahead);}
  }catch(e){}
  try{
   var pts=[];for(var i=0;i<128;i++){var a=i/128*Math.PI*2;pts.push(r*1.02*Math.cos(a),0,r*1.02*Math.sin(a));}
   var eq=newLineLoop(THREE,pts,new THREE.LineBasicMaterial({color:AXIS_COLOR,transparent:true,opacity:0.6}));
   if(eq){try{eq.frustumCulled=false;}catch(e){}grp.add(eq);}
  }catch(e){}
  try{
   var nN=makeAxisLabel(THREE,'N',Math.max(r*0.09,0.001));
   if(nN){nN.position.set(0,1.12*r,0);grp.add(nN);out.labels.push(nN);}
   var nS=makeAxisLabel(THREE,'S',Math.max(r*0.09,0.001));
   if(nS){nS.position.set(0,-1.12*r,0);grp.add(nS);out.labels.push(nS);}
  }catch(e){}
  try{
   var mp=[];for(var j=0;j<=64;j++){var t=-Math.PI/2+Math.PI*j/64;mp.push(r*Math.cos(t),r*Math.sin(t),0);}
   var mg=new THREE.BufferGeometry();
   mg.setAttribute('position',new THREE.Float32BufferAttribute(mp,3));
   var mer=new THREE.Line(mg,new THREE.LineBasicMaterial({color:MERIDIAN_COLOR}));
   try{mer.frustumCulled=false;}catch(e){}
   out.meridian=mer;
  }catch(e){}
  try{
   var cap=axisCaptionText(body);
   var cs=makeAxisCaption(THREE,cap,'#ffd7f2',Math.max(fm*0.5,r*0.5));
   if(cs){cs.position.set(0,-1.00*r,0);grp.add(cs);out.caption=cs;out.labels.push(cs);
    /* Caption rides the south pole (dark pill keeps it readable over the
       globe limb); the N label sits north, clear of the axis tip. */}
  }catch(e){}
  out.group=grp;
 }catch(e){}
 return out;
}
/* When the trajectory stretches far beyond the body (max radius more than
   ~20x the body radius, e.g. an escape after a unit mix-up), the default
   view fits the body and the near path instead of the whole escape, and a
   note points at "Show full path". Pure helpers so node tests can drive them. */
var LEAVES_VIEW_FACTOR=20;
var NEAR_FIT_FACTOR=2;
function leavesViewFor(maxR,bodyRadiusKm){try{var R=+bodyRadiusKm,m=+maxR;if(!(R>0)||!(m>0))return false;return m>LEAVES_VIEW_FACTOR*R;}catch(e){return false;}}
function fitRadiusFor(maxR,bodyRadiusKm){try{var R=+bodyRadiusKm,m=+maxR;if(leavesViewFor(m,R))return NEAR_FIT_FACTOR*R;return (m>0?m:(R>0?R*1.2:1));}catch(e){return 1;}}
function createView3D(container,deps){
 var S={ready:false,dead:false,frac:0,tele:[],lineTimes:[],line:[],runs:[],body:'',maxR:1,fitR:1,leavesView:false,
        THREE:null,Orbit:null,TDSLoader:null,renderer:null,scene:null,camera:null,controls:null,
        world:null,craft:null,craftLabel:null,bodyLabel:null,bodyMesh:null,single:null,
        model:null,modelBase:0,modelLoading:false,loadToken:0,stars:null,
        showFull:true,showAxes:false,axisObjs:null,spacecraftName:'',bodyName:'',curPos:null,labels:[],epochJD:null,gmstFn:null,uiBox:null,canvasEl:null,ro:null,onWinResize:null,eclipticView:true,frameName:'',lastViewNote:'',frameLabels:[]};
 function clearRunObjects(){
 S.observer?.dispose();S.observer=null;S.glow=null;
 try{
  if(S.world&&S.scene){
   try{S.scene.remove(S.world);}catch(e){}
   try{
    S.world.traverse(function(o){
     try{if(o.geometry&&o.geometry.dispose)o.geometry.dispose();}catch(e){}
     try{
      var mats=Array.isArray(o.material)?o.material:[o.material];
      mats.forEach(function(mm){
       try{if(mm&&mm.map&&mm.map.dispose)mm.map.dispose();}catch(e){}
       try{if(mm&&mm.dispose)mm.dispose();}catch(e){}
      });
     }catch(e){}
    });
   }catch(e){}
  }
 }catch(e){}
 S.world=null;S.craft=null;S.craftLabel=null;S.bodyLabel=null;S.bodyMesh=null;S.bodyTilt=null;S.labels=[];S.debugMarkers=null;S.axisObjs=null;S.frameLabels=[];
 S.runs=[];S.single=null;S.model=null;S.modelBase=0;S.modelLoading=false;S.loadToken=(S.loadToken||0)+1;
}

 var api={cameraState:()=>S.observer?.state(),overview:()=>S.observer?.overview(),encounter:()=>S.observer?.encounter(),setResult:setResult,setProgress:setProgress,dispose:dispose,ready:null,setCameraXYZ:setCameraXYZ};
 /* Mesh-local test-marker position (pure math for node tests): polar axis
    is the mesh +Y (the axis the mesh spins about), so the pole dot sits at
    (0,R,0) and never moves. */
 function setCameraXYZ(x,y,z){try{if(S.camera){if(S.camera.position&&S.camera.position.set)S.camera.position.set(+x,+y,+z);if(S.controls&&S.controls.target&&S.controls.target.set)S.controls.target.set(0,0,0);if(S.controls&&S.controls.update)S.controls.update();render();}return true;}catch(e){return false;}}
 /* Test-only introspection (never used by the app UI): lets an audit
    harness attach body-fixed markers and read world positions to verify
    spin axis/rate per body. All functions are inert unless called and
    return null when the scene is not ready. Marker angles are mesh-local
    test coordinates with the pole on the mesh +Y axis (the axis the mesh
    spins about); they are NOT texture longitudes. */
 api.debugAddMarker=function(lonDeg,latDeg,rKm){
  try{
   if(!S.bodyMesh||!S.THREE)return null;
   var R=bodyRadiusKm(S.body);if(!(R>0))return null;
   var rr=(+rKm>0)?+rKm:R*0.02;
   var lp=markerLocalPos(R,lonDeg,latDeg);
   if(!lp)return null;
   var m=new S.THREE.Mesh(new S.THREE.SphereGeometry(rr,8,8),
    new S.THREE.MeshBasicMaterial({color:0xff00ff}));
   m.position.set(lp[0],lp[1],lp[2]);
   S.bodyMesh.add(m);
   S.debugMarkers=S.debugMarkers||[];
   var id=S.debugMarkers.length;
   S.debugMarkers.push(m);
   try{render();}catch(e){}
   return id;
  }catch(e){return null;}
 };
 api.debugMarkerWorld=function(id){
  try{
   if(!S.scene||!S.debugMarkers||!S.debugMarkers[+id])return null;
   try{S.scene.updateMatrixWorld(true);}catch(e){}
   var v=new S.THREE.Vector3();
   try{S.debugMarkers[+id].getWorldPosition(v);}catch(e){return null;}
   return [v.x,v.y,v.z];
  }catch(e){return null;}
 };
 api.debugSpinRad=function(){
  try{if(!S.bodyMesh||!S.bodyMesh.rotation)return null;
   var y=S.bodyMesh.rotation.y;
   return (typeof y==='number'&&isFinite(y))?y:null;
  }catch(e){return null;}
 };
 api.debugTiltQuat=function(){
  try{if(!S.bodyTilt||!S.bodyTilt.quaternion)return null;
   var q=S.bodyTilt.quaternion;
   return {x:q.x,y:q.y,z:q.z,w:q.w};
  }catch(e){return null;}
 };
 /* World quaternions of the tilt-group children in order (body mesh first,
    then ring/glow when present): the ring/glow entries must be identical
    across replay progress while the body mesh rotates about the pole. */
 api.debugTiltChildren=function(){
  try{
   if(!S.bodyTilt||!S.bodyTilt.children)return null;
   try{S.scene.updateMatrixWorld(true);}catch(e){}
   var out=[];
   for(var i=0;i<S.bodyTilt.children.length;i++){
    try{
     var q=new S.THREE.Quaternion();
     S.bodyTilt.children[i].getWorldQuaternion(q);
     out.push({x:q.x,y:q.y,z:q.z,w:q.w});
    }catch(e2){out.push(null);}
   }
   return out;
  }catch(e){return null;}
 };
 api.setEcliptic=function(on){
  try{
   S.eclipticView=!!on;
   try{eclipticChoice=!!on;}catch(e){}
   try{applyEclipticView();}catch(e){}
   try{render();}catch(ee){}
   return !!S.eclipticView;
  }catch(e){return !!S.eclipticView;}
 };
 api.setFrameName=function(name){
  try{S.frameName=String(name==null?'':name);}catch(e){}
  try{refreshViewNote();}catch(e){}
 };
 api.debugViewState=function(){
  try{return {ecliptic:!!S.eclipticView,frameName:String(S.frameName||''),
   worldRotX:(S.world&&S.world.rotation&&isFinite(+S.world.rotation.x))?+S.world.rotation.x:null,
   note:(function(){try{var b=(container&&container.querySelector)?container.querySelector('#view3dUI'):null;
    var n=b?b.querySelector('#view3dViewNote'):null;return n?n.textContent:null;}catch(e){return null;}})()};}catch(e){return null;}
 };
 api.debugAxesState=function(){
  try{
   var axo=S.axisObjs,vis=null;
   try{
    if(axo&&axo.group)vis={group:!!axo.group.visible,
     meridian:!!(axo.meridian&&axo.meridian.visible),
     caption:!!(axo.caption&&axo.caption.visible)};
   }catch(e){}
   return {showAxes:!!S.showAxes,hasObjs:!!axo,vis:vis,
    nLabels:(S.labels||[]).length};
  }catch(e){return null;}
 };
 api.ready=init().catch(function(){/* never reject: without telemetry the panel keeps its old look */});
function frameCamera(){
  try{
   if(!S.camera||!S.controls||!(S.maxR>0))return;
   var fitR=(S.fitR>0)?S.fitR:S.maxR;
   var dist=fitR*3.0;
   const wide=S.mission||S.body==='Sun';
   if(wide)dist=fitR*3.25/Math.min(1,S.camera.aspect);
   // Frame the actual projected track and all moving centres, including
   // the origin. For one-sided arcs, use the long viewport dimension.
   if(wide&&S.world&&S.tele.length){
     const T=S.THREE, vec=()=>new T.Vector3();
     const world=p=>S.world.localToWorld(vec().fromArray(p));
     const end=world(S.tele.at(-1));
     const side=new T.Vector3(end.x,end.y,0);
     if(!side.lengthSq())side.set(1,0,0);
     side.normalize();
     const eye=new T.Vector3(side.y*.25,-side.x*.25,1).normalize();
     const up=vec().crossVectors(eye,side);
     const points=[vec(),...S.tele.map(world)];
     if(S.mission)for(const row of S.rows){
       points.push(world(row[S.mission.key]));
       if(S.body==='Sun')points.push(world(row.earthState));
     }
     const middle=axis=>{
       let low=0,high=0;
       for(const p of points){const n=p.dot(axis);low=Math.min(low,n);high=Math.max(high,n);}
       return axis.clone().multiplyScalar((low+high)/2);
     };
     const target=middle(side).add(middle(up)).add(middle(eye));
     const slope=Math.tan(S.camera.fov*Math.PI/360);
     dist=fitR*.32;
     for(const p of points){
       const delta=p.sub(target);
       const span=Math.max(Math.abs(delta.dot(side))/S.camera.aspect,Math.abs(delta.dot(up)));
       dist=Math.max(dist,delta.dot(eye)+span/(slope*.68));
     }
     S.camera.up.set(0,0,1);
     S.camera.position.copy(target).addScaledVector(eye,dist);
     S.camera.near=dist/10000;S.camera.far=fitR*100;
     S.camera.updateProjectionMatrix();
     S.controls.target.copy(target);S.controls.update();
     return;
   }
   if(S.camera.up&&S.camera.up.set)S.camera.up.set(0,0,1);
   if(wide)S.camera.position.set(0,-dist*.38,dist*.925);
   else S.camera.position.set(dist*0.68,-dist*0.68,dist*0.22);
   S.camera.near=Math.max(dist/1000,fitR*0.001);
   S.camera.far=Math.max(dist*100,S.maxR*2);
   S.camera.updateProjectionMatrix();
   if(S.controls.target&&S.controls.target.set)S.controls.target.set(0,0,0);
   S.controls.update();
  }catch(e){}
 }
 function resetView(){try{frameCamera();render();}catch(e){}}
/* Show/hide the overlay without rebuilding it. */
function applyAxisVisibility(){
 try{
  var on=!!S.showAxes,axo=S.axisObjs;
  if(S.world&&deps?.clock)S.world.children.forEach(o=>{if(o.userData?.frameArrow)o.visible=on;});
  if(!axo)return;
  try{if(axo.group)axo.group.visible=on;}catch(e){}
  try{if(axo.meridian)axo.meridian.visible=on;}catch(e){}
  try{if(axo.caption)axo.caption.visible=on;}catch(e){}
  try{if(axo.labels)for(var i=0;i<axo.labels.length;i++){if(axo.labels[i])axo.labels[i].visible=on;}}catch(e){}
 }catch(e){}
}
function syncAxesUI(){
 try{
  var box=(container&&container.querySelector)?container.querySelector('#view3dUI'):null;if(!box)return;
  var cb=null;try{cb=box.querySelector('#view3dAxesCb');}catch(e){cb=null;}
  if(cb&&('checked' in cb))cb.checked=!!S.showAxes;
 }catch(e){}
}
/* Reference-frame view: tip the whole world about X so the ecliptic
   plane lies flat (default), or leave it unrotated (equatorial, the
   pre-fix4 look). Then repaint the frame-axis labels (Xe/Ye/Ze vs X/Y/Z)
   and refresh the one-line view note. Idempotent; safe to call any time
   the world exists. */
function applyEclipticView(){
 try{
  if(S.world&&S.world.rotation&&typeof S.world.rotation.set==='function'){
   try{S.world.rotation.set(eclipticWorldRotationX(S.eclipticView),0,0);}catch(e){}
  }else if(S.world&&S.world.rotation){
   try{S.world.rotation.x=eclipticWorldRotationX(S.eclipticView);}catch(e2){}
  }
 }catch(e){}
 try{
  if(S.frameLabels)for(var i=0;i<S.frameLabels.length;i++){
   try{redrawFrameLabel(S.frameLabels[i],S.eclipticView);}catch(e){}
  }
 }catch(e){}
 try{refreshViewNote();}catch(e){}
 try{
  var box=(container&&container.querySelector)?container.querySelector('#view3dUI'):null;
  if(box){
   var cb=null;try{cb=box.querySelector('#view3dEclCb');}catch(e){cb=null;}
   if(cb&&('checked' in cb))cb.checked=!!S.eclipticView;
  }
 }catch(e){}
}
function refreshViewNote(){
 try{
  var box=(container&&container.querySelector)?container.querySelector('#view3dUI'):null;
  if(!box)return;
  var note=null;
  try{note=box.querySelector('#view3dViewNote');}catch(e){note=null;}
  if(!note)return;
  var txt=viewNoteText(S.eclipticView,S.frameName);
  if(txt===S.lastViewNote)return;
  S.lastViewNote=txt;
  try{note.textContent=txt;}catch(e){}
  try{note.title=whyObliquityDiffersText();}catch(e){}
 }catch(e){}
}
 
 function applyFaint(){
  try{
   for(var i=0;i<S.runs.length;i++){
    var r=S.runs[i];
    if(r&&r.faint)r.faint.visible=!!S.showFull;
   }
  }catch(e){}
 }
 function ensureUI(){
  try{
   var old=null;
   try{old=(container&&container.querySelector)?container.querySelector('#view3dUI'):null;}catch(e){old=null;}
   if(old)return old;
   var box=document.createElement('div');
   box.id='view3dUI';
   box.style.cssText='position:absolute;top:8px;right:8px;z-index:5;display:flex;gap:8px;align-items:center;font:400 9px sans-serif;color:#aab8d0;background:rgba(10,18,32,.78);border:1px solid rgba(113,151,207,.25);border-radius:6px;padding:4px 8px;';
   var lab=document.createElement('label');
   lab.style.cssText='display:flex;gap:4px;align-items:center;cursor:pointer;white-space:nowrap;';
   var cb=document.createElement('input');
   cb.type='checkbox';cb.checked=!!S.showFull;
   if(cb.addEventListener)cb.addEventListener('change',function(){S.showFull=!!cb.checked;try{applyFaint();}catch(e){}try{render();}catch(ee){}});
   var cap=document.createElement('span');
   cap.textContent='Show full path';
   lab.appendChild(cb);lab.appendChild(cap);
   var lab2=document.createElement('label');
   lab2.style.cssText='display:flex;gap:4px;align-items:center;cursor:pointer;white-space:nowrap;';
   var cb2=document.createElement('input');
   cb2.type='checkbox';cb2.id='view3dAxesCb';cb2.checked=!!S.showAxes;
   if(cb2.addEventListener)cb2.addEventListener('change',function(){S.showAxes=!!cb2.checked;try{axesChoice=!!cb2.checked;}catch(e){}try{applyAxisVisibility();}catch(e){}try{render();}catch(ee){}});
   var cap2=document.createElement('span');
   cap2.textContent=deps?.clock?'Body and frame axes':'Body axes';
   lab2.appendChild(cb2);lab2.appendChild(cap2);
   var lab3=document.createElement('label');
   lab3.style.cssText='display:flex;gap:4px;align-items:center;cursor:pointer;white-space:nowrap;';
   var cb3=document.createElement('input');
   cb3.type='checkbox';cb3.id='view3dEclCb';cb3.checked=!!S.eclipticView;
   if(cb3.addEventListener)cb3.addEventListener('change',function(){S.eclipticView=!!cb3.checked;try{eclipticChoice=!!cb3.checked;}catch(e){}try{applyEclipticView();}catch(e){}try{render();}catch(ee){}});
   var cap3=document.createElement('span');
   cap3.textContent='Ecliptic';
   lab3.appendChild(cb3);lab3.appendChild(cap3);
   var btn=document.createElement('button');
   btn.type='button';btn.textContent='Reset view';
   btn.style.cssText='font:inherit;color:inherit;background:transparent;border:1px solid rgba(113,151,207,.4);border-radius:4px;padding:2px 8px;cursor:pointer;white-space:nowrap;';
   if(btn.addEventListener)btn.addEventListener('click',function(){if(!S.controls?.enabled)return;try{resetView();}catch(e){}});
   box.appendChild(lab);box.appendChild(lab2);box.appendChild(lab3);box.appendChild(btn);
   var vnote=document.createElement('div');
   vnote.id='view3dViewNote';
   vnote.style.cssText='font:inherit;color:#8db6f5;white-space:nowrap;';
   box.appendChild(vnote);
   var note=document.createElement('div');
   note.id='view3dLeavesNote';
   note.style.cssText='display:none;font:inherit;color:#ffd28a;white-space:nowrap;';
   note.textContent='Trajectory leaves the view - use Show full path';
   box.appendChild(note);
   container.appendChild(box);
   return box;
  }catch(e){return null;}
 }
 async function init(){
  var L=await loadThree(deps);
  if(S.dead)return;
  var THREE=L.THREE;S.THREE=THREE;S.Orbit=L.OrbitControls;S.TDSLoader=L.TDSLoader||null;
  var w=1,h=1;
  try{w=container.clientWidth||1;h=container.clientHeight||1;}catch(e){}
  try{
   S.renderer=new THREE.WebGLRenderer({antialias:true});
  }catch(e){return;}
  try{S.renderer.setPixelRatio(1);}catch(e){}
  try{S.renderer.setSize(w,h);}catch(e){}
  try{
   var cv=S.renderer.domElement;
   cv.id='view3dCanvas';
   cv.style.cssText='position:absolute;inset:0;width:100%;height:100%;display:block;';
   S.canvasEl=cv;
   container.appendChild(cv);
   if(cv.addEventListener)cv.addEventListener('dblclick',function(){if(!S.controls?.enabled)return;try{resetView();}catch(e){}});
  }catch(e){}
  try{
   S.scene=new THREE.Scene();
   S.scene.background=new THREE.Color(0x000000);
   S.camera=new THREE.PerspectiveCamera(45,w/h,0.1,1e12);
   if(S.camera.up&&S.camera.up.set)S.camera.up.set(0,0,1);
   /* Soft ambient so night sides keep detail without washing out the day
       side. Total gain at the sub-solar point is 1.3 + 0.35 = 1.65:
       textured giants (Neptune/Saturn luminance ~0.6-0.7) keep their
       subtle bands instead of clipping flat white, while night sides
       stay readable. */
    S.scene.add(new THREE.AmbientLight(0xffffff,0.35));
   var sun=new THREE.DirectionalLight(0xffffff,1.3);
   sun.position.set(1,0.6,0.8);
   S.scene.add(sun);
   S.studioLight=sun;
   S.controls=new S.Orbit(S.camera,cv);
   S.controls.enableDamping=true;
   S.controls.dampingFactor=0.08;
   if(S.controls.addEventListener)S.controls.addEventListener('change',render);
  }catch(e){}
  try{ensureUI();}catch(e){}
  try{frameCamera();}catch(e){}
  S.ready=true;
  try{await applyAll();}catch(e){}
  try{render();}catch(e){}
  try{
   if(typeof ResizeObserver!=='undefined'&&container){
    S.ro=new ResizeObserver(function(){try{resize();}catch(e){}});
    try{S.ro.observe(container);}catch(e){}
   }else if(typeof window!=='undefined'&&window.addEventListener){
    S.onWinResize=function(){try{resize();}catch(e){}};
    window.addEventListener('resize',S.onWinResize);
   }
  }catch(e){}
 }
 function resize(){
  if(!S.ready||S.dead||!S.renderer||!S.camera)return;
  var w=1,h=1;
  try{w=container.clientWidth||1;h=container.clientHeight||1;}catch(e){}
  try{
   S.camera.aspect=w/h;S.camera.updateProjectionMatrix();
   S.renderer.setSize(w,h);render();
  }catch(e){}
 }
 function applyAll(){
  var THREE=S.THREE;
  if(!THREE||!S.scene||S.dead)return Promise.resolve();
  clearRunObjects();
  var pts=S.tele,body=S.body;
  var R=bodyRadiusKm(body);
  if(R==null)R=6378.137;
  var maxR=0,i;
  for(i=0;i<pts.length;i++){
   var rr=Math.sqrt(pts[i][0]*pts[i][0]+pts[i][1]*pts[i][1]+pts[i][2]*pts[i][2]);
   if(isFinite(rr)&&rr>maxR)maxR=rr;
  }
  if(!(maxR>0))maxR=R*1.2;
  S.maxR=maxR;
  S.leavesView=leavesViewFor(maxR,R);
  try{S.fitR=fitRadiusFor(Math.max(maxR,visualOuterKm(body,R)),R);}
  catch(e){S.fitR=fitRadiusFor(maxR,R);}
  if(S.mission||body==='Sun'){
   S.fitR=MissionView.extent(S.rows,S.mission,maxR);
   S.leavesView=false;
  }
  try{var _ln=(container&&container.querySelector)?container.querySelector('#view3dLeavesNote'):null;if(_ln&&_ln.style)_ln.style.display=S.leavesView?'':'none';}catch(e){}
  var idx=[];
  for(var k=0;k<pts.length;k++)idx.push(k);
  var keep=decimatePoints(idx,MAX_LINE_POINTS);
  S.line=[];S.times=[];
  for(var j=0;j<keep.length;j++){S.line.push(pts[keep[j]]);S.times.push(S.lineTimes[keep[j]]);}
  var world=new THREE.Group();
  S.world=world;
  // Direction is physical where the Sun's state is reported. Illumination
  // intensity is illustrative so a distant giant remains legible.
  const solar=body==='Sun'||!!S.rows[0]?.sunState;
  S.studioLight.visible=!solar;
  S.sunlight=solar?new THREE.PointLight(0xfff4e1,2.3,0,0):null;
  if(S.sunlight)world.add(S.sunlight);
  try{S.scene.add(world);}catch(e){}
  try{ /* stars: screen-fixed (follow the camera, constant pixel size) */
   var sn=STAR_COUNT,sr=Math.max(maxR*10,1);
   var sp=new Float32Array(sn*3);
   for(i=0;i<sn;i++){
    var th=Math.random()*Math.PI*2,ph=Math.acos(2*Math.random()-1);
    sp[i*3]=sr*Math.sin(ph)*Math.cos(th);
    sp[i*3+1]=sr*Math.sin(ph)*Math.sin(th);
    sp[i*3+2]=sr*Math.cos(ph);
   }
   var sg=new THREE.BufferGeometry();
   sg.setAttribute('position',new THREE.Float32BufferAttribute(sp,3));
   S.stars=new THREE.Points(sg,new THREE.PointsMaterial({color:0xaac4e8,size:2,sizeAttenuation:false,transparent:true,opacity:0.9,depthWrite:false}));
   try{S.stars.frustumCulled=false;}catch(e){}
   try{if(S.camera)S.stars.position.copy(S.camera.position);}catch(e){}
   world.add(S.stars);
  }catch(e){}
  try{ /* central body at true radius, same frame as telemetry (no transform) */
   (function(){
    var matP;
    try{matP=bodyMaterial(THREE,body);}catch(e){matP=null;}
    return Promise.resolve(matP).then(function(mat){
     if(S.dead||world!==S.world)return;
     if(mat){
            var bgeo=new THREE.SphereGeometry(R,48,32);
       S.bodyMesh=new THREE.Mesh(bgeo,mat);
       S.bodyTilt=null;
       try{
        var pq=bodyPoleQuat(body);
        S.bodyTilt=new THREE.Group();
        if(pq&&S.bodyTilt.quaternion&&S.bodyTilt.quaternion.set)S.bodyTilt.quaternion.set(pq.x,pq.y,pq.z,pq.w);
        S.bodyTilt.add(S.bodyMesh);
        try{
         var ringMesh=(typeof makeRingMesh==="function")?makeRingMesh(THREE,body):null;
         if(ringMesh){try{S.bodyTilt.add(ringMesh);}catch(e4){}}
        }catch(e5){}
        try{
         var glow=(typeof makeAtmosphereGlow==="function")?makeAtmosphereGlow(THREE,body,R):null;
         S.glow=glow;if(glow){try{S.bodyTilt.add(glow);}catch(e6){}}
        }catch(e7){}
        try{
         S.axisObjs=null;
         var axo=(typeof buildAxesObjects==="function")?buildAxesObjects(THREE,body,R,S.fitR):null;
         if(axo&&axo.group&&S.bodyTilt){try{S.bodyTilt.add(axo.group);}catch(e8){}}
         if(axo&&axo.meridian&&S.bodyMesh){try{S.bodyMesh.add(axo.meridian);}catch(e9){}}
         if(axo&&axo.labels){for(var li=0;li<axo.labels.length;li++){try{if(axo.labels[li])S.labels.push(axo.labels[li]);}catch(e10){}}}
         S.axisObjs=axo;
         try{applyAxisVisibility();}catch(e11){}
        }catch(e12){}
        try{world.add(S.bodyTilt);}catch(e2){world.add(S.bodyMesh);S.bodyTilt=null;}
       }catch(e3){S.bodyTilt=null;}
     }
     try{applyProgress();}catch(e){}
     try{render();}catch(e){}
    }).catch(function(){});
   })();
  }catch(e){}
  try{ /* trajectory: bright travelled part per run + faint full-path copies */
   var split=splitRuns(S.line,S.times);
   for(var s=0;s<split.length;s++){
    (function(run){
     var arr=new Float32Array(run.pts.length*3),a2;
     for(a2=0;a2<run.pts.length;a2++){arr[a2*3]=run.pts[a2][0];arr[a2*3+1]=run.pts[a2][1];arr[a2*3+2]=run.pts[a2][2];}
     var g=new THREE.BufferGeometry();
     g.setAttribute('position',new THREE.Float32BufferAttribute(arr,3));
     var bright=new THREE.Line(g,new THREE.LineBasicMaterial({color:TRACK_COLOR,linewidth:2}));
     var g2=new THREE.BufferGeometry();
     g2.setAttribute('position',new THREE.Float32BufferAttribute(arr.slice(),3));
     var faint=new THREE.Line(g2,new THREE.LineBasicMaterial({color:TRACK_COLOR,transparent:true,opacity:FAINT_OPACITY}));
     faint.visible=!!S.showFull;
     try{world.add(bright);world.add(faint);}catch(e){}
     S.runs.push({pts:run.pts,times:run.times,bright:bright,faint:faint});
    })(split[s]);
   }
   if(!S.runs.length&&S.line.length===1){
    var dg=new THREE.BufferGeometry();
    dg.setAttribute('position',new THREE.Float32BufferAttribute(new Float32Array(S.line[0]),3));
    S.single=new THREE.Points(dg,new THREE.PointsMaterial({color:TRACK_COLOR,size:Math.max(1,maxR*0.01)}));
    try{world.add(S.single);}catch(e){}
   }
  }catch(e){}
  // The observer projects an accessible, constant-size satellite glyph.
  try{ /* X/Y/Z axes sized to 1.5x max orbit radius, with arrowheads + labels */
   var A=1.5*maxR;
   var axes=[['X',0xff0000,[1,0,0]],['Y',0x00ff00,[0,1,0]],['Z',0x4d8dff,[0,0,1]]];
   for(var q=0;q<axes.length;q++){
    (function(nm,col,d){
     try{
      var dv=new THREE.Vector3(d[0],d[1],d[2]);
      var ov=new THREE.Vector3(0,0,0);
      var ax=new THREE.ArrowHelper(dv,ov,A,col,Math.max(A*0.06,0.001),Math.max(A*0.025,0.001));
      ax.userData.frameArrow=true;world.add(ax);
      var hex='#'+('000000'+col.toString(16)).slice(-6);
      var lb=makeTextSprite(THREE,frameAxisName(nm,S.eclipticView),hex,Math.max(maxR*0.05,0.001));
      if(lb){lb.userData.frameArrow=true;lb.position.set(d[0]*A*1.06,d[1]*A*1.06,d[2]*A*1.06);world.add(lb);S.labels.push(lb);try{S.frameLabels.push({sp:lb,name:nm,color:hex});}catch(e9b){}}
     }catch(e){}
    })(axes[q][0],axes[q][1],axes[q][2]);
   }
  }catch(e){}
  try{frameCamera();}catch(e){}
  try{syncAxesUI();applyAxisVisibility();}catch(e){}
  try{applyEclipticView();}catch(e){}
  if(S.mission||body==='Sun')frameCamera();
  if(deps?.clock&&S.tele.length&&S.controls)S.observer=createObserver(S,container,deps,render,bodyMaterial,R,{bodyPoleQuat,bodyColorHex,bodyRadiusKm,makeRingMesh,visualOuterKm});
  try{applyProgress();}catch(e){}
  try{tryLoadModel();}catch(e){}
  return Promise.resolve();
 }
 function tryLoadModel(){
  if(S.model||S.modelLoading||S.dead||deps?.markerOnly)return;
  var TDS=S.TDSLoader;
  if(!TDS)return;
  S.modelLoading=true;
  var token=S.loadToken;
  try{
   var loader=new TDS();
   var pr=null;
   try{pr=loader.loadAsync(modelFileFor());}catch(e){pr=null;}
   if(!pr||!pr.then){S.modelLoading=false;return;}
   pr.then(function(obj){
    if(S.dead||token!==S.loadToken||!obj){S.modelLoading=false;return;}
    var okMesh=false;
    try{
     if(obj&&obj.updateMatrixWorld)obj.updateMatrixWorld(true);
     var vc=0;
     if(obj&&obj.traverse)obj.traverse(function(o){
      try{
       if(o&&o.isMesh&&o.geometry&&o.geometry.getAttribute){
        var pa=o.geometry.getAttribute('position');
        if(pa&&pa.count>0)vc+=pa.count;
       }
      }catch(e){}
     });
     okMesh=vc>0;
    }catch(e){okMesh=false;}
    if(!okMesh){S.modelLoading=false;return;}
    var base=1;
    try{
     if(S.THREE&&S.THREE.Box3){
      var box=new S.THREE.Box3().setFromObject(obj);
      var sz=new S.THREE.Vector3();
      box.getSize(sz);
      var cen=new S.THREE.Vector3();
      try{box.getCenter(cen);}catch(e){}
      base=Math.max(Math.abs(sz.x),Math.abs(sz.y),Math.abs(sz.z))/2;
      try{if(obj.position&&obj.position.sub)obj.position.sub(cen);}catch(e){}
     }
    }catch(e){base=1;}
    if(!(base>0))base=1;
    S.model=obj;S.modelBase=base;
    try{if(S.craft)S.craft.visible=false;}catch(e){}
    try{if(S.world)S.world.add(obj);}catch(e){}
    S.modelLoading=false;
    try{applyProgress();}catch(e){}
    try{render();}catch(e){}
   }).catch(function(){S.modelLoading=false;});
  }catch(e){S.modelLoading=false;}
 }  /* Replay spin: rotates the body mesh about its local pole (+Y in the tilt
     group). Earth uses GMST(epoch + replay time); other bodies spin at
     their sidereal rate (bodySpinDeg). Safe when the mesh, epoch or helper
     is missing (renders exactly as before). */
  function spinBody(tSecs){
   try{
    if(!S.bodyMesh)return;
    var gd=null;
    if(S.body==='Earth'){
     if(S.epochJD==null||!S.gmstFn)return;
     gd=earthSpinDeg(S.epochJD+(+tSecs||0)/86400,S.gmstFn);
    }else{
     gd=bodySpinDeg(S.body,(+tSecs||0));
    }
    if(gd==null)return;
    var rad=gd*Math.PI/180;
    try{
     var rt=S.bodyMesh.rotation;
     if(rt){if(rt.set)rt.set(0,rad,0);else rt.y=rad;}
    }catch(e){}
   }catch(e){}
  }
 function applyProgress(){
  if(!S.ready||S.dead||!S.THREE)return;
  var f=clamp01(S.frac);
  var p=null;
  try{
   if(S.lineTimes.length&&S.line.length){
    var t0=S.lineTimes[0],t1=S.lineTimes[S.lineTimes.length-1];
    var t=t0+(Math.max(t1-t0,0))*f;
    var xs=[],ys=[],zs=[];
    for(var i=0;i<S.tele.length;i++){xs.push(S.tele[i][0]);ys.push(S.tele[i][1]);zs.push(S.tele[i][2]);}
    p=sampleAtTimes(S.lineTimes,xs,ys,zs,t);
    for(var r=0;r<S.runs.length;r++){
     (function(run){
      var c=0;
      if(t>=run.times[run.times.length-1])c=run.times.length;
      else if(t>run.times[0])c=countAtOrBefore(run.times,t);
      try{run.bright.geometry.setDrawRange(0,c);}catch(e){}
      try{run.faint.visible=!!S.showFull;}catch(ee){}
     })(S.runs[r]);
    }
   }
  }catch(e){p=null;}
  try{
   if(S.craft&&p){S.craft.position.set(p[0],p[1],p[2]);}
   if(S.craftLabel&&p){S.craftLabel.position.set(p[0]+S.maxR*0.02,p[1]+S.maxR*0.02,p[2]);}
   if(S.model&&p){
    if(S.model.position&&S.model.position.set)S.model.position.set(p[0],p[1],p[2]);
    else if(S.model.position){S.model.position.x=p[0];S.model.position.y=p[1];S.model.position.z=p[2];}
   }
   S.curPos=p||S.curPos||null;
  }catch(e){}
  try{spinBody(t);}catch(e){}
  S.observer?.sync(t);
 }
 function render(){
  try{if(!S.renderer||!S.scene||!S.camera)return;
   try{if(S.stars&&S.stars.position&&S.stars.position.copy)S.stars.position.copy(S.camera.position);}catch(e){}
   try{
    var lbls=S.labels||[];
    if(lbls.length&&S.camera&&S.camera.position){
     var cxp=S.camera.position;
     var cd=Math.sqrt(cxp.x*cxp.x+cxp.y*cxp.y+cxp.z*cxp.z);
     if(isFinite(cd)&&cd>0){
      for(var li=0;li<lbls.length;li++){
       try{if(lbls[li]&&lbls[li].scale&&lbls[li].scale.set){if(lbls[li].isAxesLabel)lbls[li].scale.set(cd*0.07,cd*0.07,1);else if(lbls[li].isAxisCaption)lbls[li].scale.set(cd*LABEL_FRAC*4,cd*LABEL_FRAC/2,1);else lbls[li].scale.set(cd*LABEL_FRAC,cd*LABEL_FRAC/2,1);}}catch(e2){}
      }
     }
    }
   }catch(e){}
   try{
    if(S.model&&S.modelBase>0&&S.camera&&S.camera.position){
     var cp=S.curPos||[0,0,0];
     var dx=S.camera.position.x-cp[0],dy=S.camera.position.y-cp[1],dz=S.camera.position.z-cp[2];
     var d=Math.sqrt(dx*dx+dy*dy+dz*dz);
     var s=(d>0&&isFinite(d))?(d*0.03)/S.modelBase:1;
     if(isFinite(s)&&s>0&&S.model.scale&&S.model.scale.set)S.model.scale.set(s,s,s);
    }
   }catch(e){}
   S.observer?.paint();
   S.renderer.render(S.scene,S.camera);
  }catch(e){}
 }
 function setResult(telemetry,centralBody,mission){
  S.mission=mission||null;
  try{
   S.tele=[];S.rows=[];
   if(Array.isArray(telemetry)){
    for(var i=0;i<telemetry.length;i++){
     var q=telemetry[i];
     var x=+q.x_km,y=+q.y_km,z=+q.z_km;
     if(isFinite(x)&&isFinite(y)&&isFinite(z)){S.tele.push([x,y,z]);S.rows.push(q);}
    }
   }
   S.lineTimes=[];
   if(Array.isArray(telemetry)){
    for(var j=0;j<telemetry.length;j++){
     var e2=(telemetry[j]||{}).elapsed_secs;
     S.lineTimes.push(isFinite(+e2)?+e2:j);
    }
   }
   /* keep only samples that had finite positions, aligned with lineTimes */
   if(S.lineTimes.length!==S.tele.length){
    var lt=[];
    if(Array.isArray(telemetry)){
     for(var k=0;k<telemetry.length;k++){
      var r=telemetry[k];
      if(isFinite(+r.x_km)&&isFinite(+r.y_km)&&isFinite(+r.z_km)){
       var ee=r.elapsed_secs;lt.push(isFinite(+ee)?+ee:k);
      }
     }
    }
    S.lineTimes=lt;
   }
   S.body=(typeof centralBody==='string'&&centralBody)?centralBody:'';
   try{S.showAxes=defaultShowAxes(S.body,(typeof axesChoice==='boolean')?axesChoice:null);}catch(e){S.showAxes=false;}
   try{S.eclipticView=defaultEclipticView((typeof eclipticChoice==='boolean')?eclipticChoice:null);}catch(e){S.eclipticView=true;}
   S.epochJD=null;S.gmstFn=null;
   try{
    var GT=null;
    try{GT=(deps&&deps.GroundTrack)||null;}catch(e){GT=null;}
    if(!GT){try{GT=(typeof GroundTrack!=='undefined')?GroundTrack:null;}catch(e){GT=null;}}
    var eraw=null;
    try{eraw=(container&&container.dataset&&container.dataset.epochValue)||null;}catch(e){eraw=null;}
    if(GT&&GT.gmstDeg)S.gmstFn=GT.gmstDeg;
    if(eraw&&GT&&GT.parseGmatEpoch){var ejd=GT.parseGmatEpoch(eraw);if(isFinite(ejd))S.epochJD=ejd;}
   /* No epoch on the run: use the schema default (mirrors EpochConfig.value
      in orbitlab_core/ast/models.py) so the Earth still spins at the right rate. */
   if(S.epochJD==null&&GT&&GT.parseGmatEpoch){try{var djd=GT.parseGmatEpoch('01 Jan 2026 12:00:00.000');if(isFinite(djd))S.epochJD=djd;}catch(e){}}
   }catch(e){S.epochJD=null;S.gmstFn=null;}
   try{
    var ds=null;
    try{ds=(container&&container.dataset)?container.dataset:null;}catch(e){ds=null;}
    S.spacecraftName=(ds&&typeof ds.spacecraftName==='string')?ds.spacecraftName:'';
    S.bodyName=(ds&&typeof ds.bodyName==='string'&&ds.bodyName)?ds.bodyName:S.body;
   }catch(e){S.spacecraftName='';S.bodyName=S.body;}
   if(S.ready&&!S.dead){applyAll().then(function(){render();}).catch(function(){});}
  }catch(e){}
 }
 function setProgress(f){
  try{
   S.frac=clamp01(f);
   if(S.ready&&!S.dead){applyProgress();render();}
  }catch(e){}
 }
 function dispose(){
  try{
   S.dead=true;S.ready=false;
   try{if(S.ro&&S.ro.disconnect)S.ro.disconnect();}catch(e){}
   try{if(S.onWinResize&&typeof window!=='undefined')window.removeEventListener('resize',S.onWinResize);}catch(e){}
   try{if(S.controls&&S.controls.dispose)S.controls.dispose();}catch(e){}
   try{clearRunObjects();}catch(e){}
   try{if(S.renderer&&S.renderer.dispose)S.renderer.dispose();}catch(e){}
   try{
    if(S.canvasEl&&S.canvasEl.parentNode===container){try{container.removeChild(S.canvasEl);}catch(e){}S.canvasEl=null;}
   }catch(e){}
   try{
    var box=null;
    try{box=(container&&container.querySelector)?container.querySelector('#view3dUI'):null;}catch(e){}
    if(box&&(box.parentNode===container||!box.parentNode)){try{if(box.parentNode===container)container.removeChild(box);else if(box.remove)box.remove();}catch(e){}}
   }catch(e){}
   S.renderer=null;S.scene=null;S.camera=null;S.controls=null;S.model=null;S.modelBase=0;
  }catch(e){}
 }
 return api;
}
try{if(typeof module!=='undefined'&&module.exports){module.exports={BODY_RADII_KM:BODY_RADII_KM,BODY_COLORS:BODY_COLORS,LEAVES_VIEW_FACTOR:LEAVES_VIEW_FACTOR,NEAR_FIT_FACTOR:NEAR_FIT_FACTOR,leavesViewFor:leavesViewFor,fitRadiusFor:fitRadiusFor,textureFileFor:textureFileFor,modelFileFor:modelFileFor,decimatePoints:decimatePoints,clamp01:clamp01,sampleAtTimes:sampleAtTimes,countAtOrBefore:countAtOrBefore,splitRuns:splitRuns,bodyRadiusKm:bodyRadiusKm,bodyColorHex:bodyColorHex,EARTH_TEX_OFFSET_DEG:EARTH_TEX_OFFSET_DEG,earthTexAngleDeg:earthTexAngleDeg,earthSpinDeg:earthSpinDeg,createView3D:createView3D,bodyPoleQuat:bodyPoleQuat,poleDirFromRaDec:poleDirFromRaDec,quatFromUnitVectors:quatFromUnitVectors,BODY_POLE_RADEC:BODY_POLE_RADEC,BODY_SIDEREAL_DAY_H:BODY_SIDEREAL_DAY_H,bodySpinDeg:bodySpinDeg,markerLocalPos:markerLocalPos,BODY_OBLIQUITY_DEG:BODY_OBLIQUITY_DEG,bodySpinLabel:bodySpinLabel,defaultShowAxes:defaultShowAxes,buildAxesObjects:buildAxesObjects,BODY_RING_RADII_KM:BODY_RING_RADII_KM,saturnRingBands:saturnRingBands,uranusRingBands:uranusRingBands,ringAlphaAt:ringAlphaAt,saturnRingRGBA:saturnRingRGBA,uranusRingRGBA:uranusRingRGBA,neptunePixel:neptunePixel,saturnGlobePixel:saturnGlobePixel,uranusGlobePixel:uranusGlobePixel,ECLIPTIC_OBLIQUITY_DEG:ECLIPTIC_OBLIQUITY_DEG,eclipticWorldRotationX:eclipticWorldRotationX,tiltToEclipticDeg:tiltToEclipticDeg,frameAxisName:frameAxisName,viewNoteText:viewNoteText,whyObliquityDiffersText:whyObliquityDiffersText,axisCaptionText:axisCaptionText,captionFontPx:captionFontPx,redrawFrameLabel:redrawFrameLabel,defaultEclipticView:defaultEclipticView,mercuryPixel:mercuryPixel,buildAnnulus:buildAnnulus,proceduralPixelFn:proceduralPixelFn,visualOuterKm:visualOuterKm,makeProceduralGlobe:makeProceduralGlobe,makeRingGradient:makeRingGradient,makeRingMesh:makeRingMesh,makeAtmosphereGlow:makeAtmosphereGlow};}}catch(e){}
try{if(typeof globalThis!=='undefined'){globalThis.createView3D=createView3D;}}catch(e){}
})();
