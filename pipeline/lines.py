import cv2, numpy as np, pickle
from scipy.signal import find_peaks
out={}
import os
PAGES=os.environ.get('PAGES','9087,9088').split(',')
for f in PAGES:
    ink=(cv2.imread(f'ink{f}.png',0)<128).astype(np.uint8)
    H,W=ink.shape
    peaks=[]
    for s in range(3):
        strip=ink[:, s*W//3:(s+1)*W//3].astype(np.float32)
        p=cv2.GaussianBlur(strip.sum(1).reshape(-1,1),(1,0),sigmaX=0,sigmaY=12).ravel()
        pk,_=find_peaks(p,distance=60,height=p.max()*0.12)
        peaks.append(pk)
    xs=np.array([W/6,W/2,5*W/6])
    lines=[]
    for c in peaks[1]:
        ys=[c]; xx=[xs[1]]
        for s in (0,2):
            d=np.abs(peaks[s]-c); 
            if d.min()<45: ys.append(peaks[s][d.argmin()]); xx.append(xs[s])
        a,b=np.polyfit(xx,ys,1) if len(ys)>1 else (0,c)
        lines.append((a,b))
    # add strip-only peaks not matched (lines that don't reach middle)
    for s in (0,2):
        for c in peaks[s]:
            if all(abs(a*xs[s]+b-c)>45 for a,b in lines):
                lines.append((0.0,float(c)))
    lines.sort(key=lambda l:l[0]*W/2+l[1])
    n,lab,st,cen=cv2.connectedComponentsWithStats(ink,8)
    comps=[]
    for i in range(1,n):
        x,y,w,h,area=st[i]
        if area<25: continue
        ys,xs_=np.nonzero(lab[y:y+h,x:x+w]==i)
        cy=y+ys.mean(); cx=x+xs_.mean()
        d=[abs(a*cx+b-cy) for a,b in lines]
        li=int(np.argmin(d))
        comps.append(dict(id=i,x=x,y=y,w=w,h=h,area=area,cx=cx,cy=cy,line=li,dist=d[li]))
    out[f]=dict(lines=lines,comps=comps,shape=(H,W))
    np.save(f'lab{f}.npy',lab)
    print(f,len(lines),'lines',len(comps),'comps')
    # render line strips
    for li,(a,b) in enumerate(lines):
        cs=[c for c in comps if c['line']==li and c['dist']<80]
        if not cs: continue
        x0=max(0,min(c['x'] for c in cs)-10); x1=min(W,max(c['x']+c['w'] for c in cs)+10)
        y0=max(0,min(c['y'] for c in cs)-10); y1=min(H,max(c['y']+c['h'] for c in cs)+10)
        img=np.full((y1-y0,x1-x0),255,np.uint8)
        sub=lab[y0:y1,x0:x1]
        for c in cs: img[sub==c['id']]=0
        cv2.imwrite(f'line_{f}_{li:02d}.png',img)
pickle.dump(out,open(os.environ.get('LINES_OUT','lines.pkl'),'wb'))
