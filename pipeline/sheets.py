import cv2, numpy as np, pickle, collections, sys
import os
G=pickle.load(open(os.environ.get('GL','glyphs.pkl'),'rb'))
OFS=int(os.environ.get('OFS','0'))
by=collections.defaultdict(list)
for i,g in enumerate(G): g['gid']=i+OFS; by[g['ch']].append(g)
# rank: prefer unclipped, typical size
for ch,gs in by.items():
    W=np.median([g['img'].shape[1]/g['K']/g['X'] for g in gs]); H=np.median([g['img'].shape[0]/g['K']/g['X'] for g in gs])
    for g in gs:
        w=g['img'].shape[1]/g['K']/g['X']; h=g['img'].shape[0]/g['K']/g['X']
        g['score']=(1.0 if g['nclip'] else 0)+abs(w-W)/W+abs(h-H)/H
    gs.sort(key=lambda g:g['score'])
CW,CH=130,170; BASE=110; XH=45
def cell(g):
    c=np.full((CH,CW,3),255,np.uint8)
    sc=XH/g['X']
    im=cv2.resize(g['img']*255,None,fx=sc/g['K'],fy=sc/g['K'],interpolation=cv2.INTER_AREA)
    oy=int(BASE+g['oy']*sc); ox=12
    h,w=im.shape
    y0=max(0,oy); y1=min(CH-16,oy+h); x1=min(CW,ox+w)
    if y1>y0: c[y0:y1,ox:x1][im[y0-oy:y1-oy,:x1-ox]>110]=(0,0,0)
    cv2.line(c,(0,BASE),(CW,BASE),(0,180,0),1); cv2.line(c,(0,BASE-XH),(CW,BASE-XH),(200,200,200),1)
    cv2.putText(c,f"{g['gid']} {g['word'][:8]}",(2,CH-4),cv2.FONT_HERSHEY_SIMPLEX,0.36,(200,0,0),1)
    cv2.rectangle(c,(0,0),(CW-1,CH-1),(220,220,220),1)
    return c
def sheet(chars,name,n=8):
    rows=[]
    for ch in chars:
        cells=[cell(g) for g in by.get(ch,[])[:n]]
        while len(cells)<n: cells.append(np.full((CH,CW,3),245,np.uint8))
        lab=np.full((CH,40,3),255,np.uint8); cv2.putText(lab,ch,(5,100),cv2.FONT_HERSHEY_SIMPLEX,1.2,(0,0,255),2)
        rows.append(np.hstack([lab]+cells))
    cv2.imwrite(name,np.vstack(rows))
if __name__=='__main__':
    sheet(list(sys.argv[1]),sys.argv[2],int(sys.argv[3]) if len(sys.argv)>3 else 8)
