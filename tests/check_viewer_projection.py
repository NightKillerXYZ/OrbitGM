"""Compare developer WebView cameraState captures with the corresponding raw GMAT Track files."""
import json
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicHermiteSpline


def check(folder):
    errors, projections = [], []
    for name in ('Saturn','Moon','Mars','Venus','Mercury','Jupiter','Uranus','Neptune'):
        track = np.loadtxt(folder/(name+'.txt'))
        track = track[np.r_[True,np.diff(track[:,0])>1e-5]]
        def at(i):
            return CubicHermiteSpline(track[:,0],track[:,i:i+3],track[:,i+3:i+6])(t)
        for mode in ('overview','encounter'):
            state = json.loads((folder/f'{name}-{mode}.state.json').read_text())
            t = state['t']
            craft, target = at(1), at(7)
            assert abs(np.linalg.norm(craft-target)-np.linalg.norm(at(13))) < .01
            assert state['ring'] == (name in ('Saturn','Uranus'))
            earth = np.zeros(3) if name=='Moon' else at(19)
            errors.extend(np.linalg.norm(v-state[k]) for k,v in
                          [('earth',earth),('craft',craft),('destination',target)])
            view = np.array(state['viewMatrix']).reshape(4,4).T
            projection = np.array(state['projectionMatrix']).reshape(4,4).T
            a = state['displayRotation']
            assert abs(a-np.deg2rad(-23.4392911)) < 1e-8
            def project(v):
                x,y,z = v
                pos = [x,np.cos(a)*y-np.sin(a)*z,np.sin(a)*y+np.cos(a)*z,1]
                clip = projection @ view @ pos
                return clip[:3]/clip[3]
            for key,v in [('destinationNdc',target),('craftNdc',craft)]:
                if key=='craftNdc' and state['mode']=='follow':
                    assert not state['craftVisible']
                    continue
                xy = project(v)
                assert max(abs(xy)) <= 1
                projections.append(np.linalg.norm(xy-state[key]))
            if mode=='overview':
                assert max(abs(project(earth))) <= 1
                assert max(abs(project([0,0,0]))) <= 1
    assert max(errors) < .00001
    assert max(projections) < 1e-7
    print('16 views, max position error (km)',max(errors),'max NDC error',max(projections))


if __name__=='__main__':
    check(Path('.runs/viewer-check'))
