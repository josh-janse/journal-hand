import cv2, numpy as np, pickle, os, sys
sys.path.insert(0,'.')
from transcript import T
import json
PAGES=os.environ.get('PAGES','9087,9088').split(',')
d=pickle.load(open(os.environ.get('LINES','lines.pkl'),'rb'))
PSC=json.load(open('pagescale.json')) if os.path.exists('pagescale.json') else {}
OFF=170; HH=340
PRI=dict(a=1.0,b=.9,c=.75,d=1.0,e=.75,f=.7,g=.95,h=1.0,i=.4,j=.55,k=.95,l=.4,m=1.5,n=1.0,o=.9,p=1.0,q=1.0,r=.75,s=.75,t=.7,u=1.0,v=.9,w=1.4,x=.9,y=.95,z=.9)
def prior(ch):
    if ch in PRI: return PRI[ch]
    if ch.isupper(): return 1.2
    if ch in '.,;:\'"!': return .35
    if ch in '()/': return .45
    if ch in '?': return .7
    if ch=='-': return .8
    return 1.0

def refit(f):
    comps=d[f]['comps']; lines=list(d[f]['lines'])
    def assign():
        for c in comps:
            dd=[abs(a*c['cx']+b-c['cy']) for a,b in lines]; c['line']=int(np.argmin(dd)); c['dist']=min(dd)
    for it in range(4):
        assign()
        new=[]
        for li,(a,b) in enumerate(lines):
            cs=[c for c in comps if c['line']==li and c['area']>150 and c['dist']<70]
            if len(cs)>=4:
                xs=np.array([c['cx'] for c in cs]); ys=np.array([c['cy'] for c in cs]); w=np.sqrt([c['area'] for c in cs])
                new.append(tuple(np.polyfit(xs,ys,1,w=w)))
            else: new.append((a,b))
        # merge non-overlapping collinear neighbours
        merged=True
        while merged:
            merged=False
            assign()
            for i in range(len(new)-1):
                A=[c for c in comps if c['line']==i and c['dist']<70]; B=[c for c in comps if c['line']==i+1 and c['dist']<70]
                if not A or not B: continue
                ax=(min(c['x'] for c in A),max(c['x']+c['w'] for c in A)); bx=(min(c['x'] for c in B),max(c['x']+c['w'] for c in B))
                ov=min(ax[1],bx[1])-max(ax[0],bx[0])
                if ov<50:
                    xm=(max(ax[0],bx[0])+min(ax[1],bx[1]))/2
                    ya=new[i][0]*xm+new[i][1]; yb=new[i+1][0]*xm+new[i+1][1]
                    if abs(ya-yb)<60:
                        cs=[c for c in A+B if c['area']>150]
                        xs=np.array([c['cx'] for c in cs]); ys=np.array([c['cy'] for c in cs])
                        new[i]=tuple(np.polyfit(xs,ys,1)); del new[i+1]; lines=new; merged=True; break
        lines=new
    assign()
    d[f]['lines']=lines

def line_mask(f,lab,li,cs,s):
    a,b=d[f]['lines'][li]
    x0=max(0,min(c['x'] for c in cs)-5); x1=max(c['x']+c['w'] for c in cs)+5
    y0=max(0,min(c['y'] for c in cs)-5); y1=max(c['y']+c['h'] for c in cs)+5
    sub=lab[y0:y1,x0:x1].copy()
    ids=np.array([c['id'] for c in cs])
    sub[~np.isin(sub,ids)]=0
    # map ids to small ints for uint16
    m=np.zeros(sub.shape,np.uint16); idmap={}
    for k,i in enumerate(ids): m[sub==i]=k+1; idmap[k+1]=i
    tx=20-((1-s*a)*x0+s*y0-s*b) + s*(-(y1-y0))  # rough left margin
    M=np.array([[1-s*a,s,(1-s*a)*x0+s*y0-s*b+tx],[-a,1,-a*x0+y0-b+OFF]],np.float32)
    Wn=int(x1-x0+s*400+80)
    out=cv2.warpAffine(m,M,(Wn,HH),flags=cv2.INTER_NEAREST)
    return out,idmap,M,(x0,y0,x1,y1)

KH=3
def line_hires(f,norm,M,shape,ps=1.0):
    S=np.array([[KH,0,0],[0,KH,0],[0,0,1]],np.float32)
    M3=np.vstack([M,[0,0,1]]).astype(np.float32)
    D=np.array([[1/ps,0,0],[0,1/ps,0],[0,0,1]],np.float32)
    Mh=(S@M3@D)[:2]
    g=cv2.warpAffine(norm,Mh,(shape[1]*KH,shape[0]*KH),flags=cv2.INTER_CUBIC,borderValue=1.2)
    g=cv2.GaussianBlur(g,(0,0),2.2)
    return g

def est_slant(f,lab,lines_cs):
    best=None
    for s in np.arange(0.0,0.8,0.025):
        sc=0
        for li,cs in lines_cs:
            m,_,_,_=line_mask(f,lab,li,cs,s)
            p=(m>0).sum(0).astype(np.float64); sc+=(p**2).sum()
        if best is None or sc>best[0]: best=(sc,s)
    return best[1]

def core_band(m):
    p=(m>0).sum(1).astype(np.float32)
    p=np.convolve(p,np.ones(5)/5,'same')
    pk=int(np.argmax(p)); th=0.4*p[pk]
    t=pk
    while t>0 and p[t-1]>th: t-=1
    bt=pk
    while bt<len(p)-1 and p[bt+1]>th: bt+=1
    return t,bt

def dp_cuts(prof,chars,X):
    W=len(prof); n=len(chars)
    if n==1: return [0,W]
    w=np.array([prior(c) for c in chars]); e=w/w.sum()*W
    cut=prof/max(1,np.median(prof[prof>0]) if (prof>0).any() else 1)
    xs=np.arange(W+1); diff=xs[None,:]-xs[:,None]  # [x',x]
    INF=1e9
    D=np.full(W+1,INF); D[0]=0; back=[]
    cutc=np.append(cut,0.0)
    for k in range(n):
        wc=np.where(diff>=max(3,0.25*e[k]), 2.0*((diff-e[k])/(0.5*e[k]+X*0.2))**2, INF)
        tot=D[:,None]+wc
        arg=tot.argmin(0); Dn=tot[arg,xs]
        if k<n-1: Dn=Dn+cutc*1.0
        back.append(arg); D=Dn
    cuts=[W]; x=W
    for k in range(n-1,-1,-1):
        x=back[k][x]; cuts.append(int(x))
    return cuts[::-1]

glyphs=[]; report=[]
os.makedirs('words',exist_ok=True)
for f in PAGES:
    refit(f)
    lab=np.load(f'lab{f}.npy'); ps=PSC.get(f,1.0)
    norm=np.load(f'normfull{f}.npy' if f in PSC else f'norm{f}.npy').astype(np.float32)
    comps=d[f]['comps']
    todo=[]
    for li in range(len(d[f]['lines'])):
        text=T[f].get(li)
        if not text: continue
        cs=[c for c in comps if c['line']==li and c['dist']<75 and c['h']<260]
        big=[c for c in cs if c['area']>=200]
        cs=[c for c in cs if c['area']>=200 or min([max(0,max(c['x']-(o['x']+o['w']),o['x']-(c['x']+c['w']))) for o in big] or [0])<60]
        todo.append((li,cs,text))
    s={'9087':0.325,'9088':0.275}.get(f) or est_slant(f,lab,[(li,cs) for li,cs,_ in todo[::2]])
    print(f,'slant',s)
    d[f]['slant']=s
    for li,cs,text in todo:
        m,idmap,M,box=line_mask(f,lab,li,cs,s)
        t,bt=core_band(m); X=bt-t
        bx=[int(round(v*ps)) for v in box]
        hg=line_hires(f,norm[bx[1]:bx[3],bx[0]:bx[2]],M,m.shape,ps)
        mh=cv2.resize(m,(m.shape[1]*KH,m.shape[0]*KH),interpolation=cv2.INTER_NEAREST)
        toks=text.split(' ')
        cp=(m>0).sum(0)
        nz=np.nonzero(cp)[0]; L,R=nz[0],nz[-1]+1
        gaps=[]; x=L
        while x<R:
            if cp[x]==0:
                g0=x
                while x<R and cp[x]==0: x+=1
                gaps.append((x-g0,g0,x))
            else: x+=1
        gaps.sort(reverse=True); k=len(toks)-1
        sel=sorted(gaps[:k],key=lambda g:g[1])
        ratio=(gaps[k-1][0]/max(1,gaps[k][0])) if len(gaps)>k and k>0 else 99
        if len(gaps)<k: print('skip line (touching words)',f,li); continue
        bounds=[L]+[ (g[1]+g[2])//2 for g in sel]+[R]
        report.append((f,li,len(toks),len(gaps),round(ratio,2),X))
        vis=cv2.cvtColor(np.where(m>0,0,255).astype(np.uint8),cv2.COLOR_GRAY2BGR)
        cv2.line(vis,(0,bt),(vis.shape[1],bt),(0,200,0),1); cv2.line(vis,(0,t),(vis.shape[1],t),(0,200,0),1)
        for wi,tok in enumerate(toks):
            wl,wr=bounds[wi],bounds[wi+1]
            sub=m[:,wl:wr]; colp=(sub>0).sum(0); nzw=np.nonzero(colp)[0]
            if len(nzw)==0: continue
            wl2=wl+nzw[0]; wr2=wl+nzw[-1]+1
            cv2.rectangle(vis,(wl2,5),(wr2,HH-5),(255,0,0),1)
            if tok=='#': continue
            sub=m[:,wl2:wr2]
            # cut cost uses band-limited profile (core band +/- half X) to ignore long ascender/descender overhangs less
            prof=(sub[max(0,t-X//2):bt+X//2]>0).sum(0).astype(np.float32)
            cuts=dp_cuts(prof,list(tok),X)
            slots=list(zip(cuts[:-1],cuts[1:]))
            # component assignment
            ids=[i for i in np.unique(sub) if i]
            assign={k:[] for k in range(len(tok))}; clip={}
            for i in ids:
                ys,xs=np.nonzero(sub==i)
                cnt=[((xs>=a)&(xs<b)).sum() for a,b in slots]
                kk=int(np.argmax(cnt))
                if cnt[kk]>=0.85*len(xs) or len(xs)<0.12*X*X:
                    if len(xs)<0.12*X*X: kk=int(np.clip(np.searchsorted(cuts,xs.mean(),side='right')-1,0,len(tok)-1))
                    assign[kk].append(i)
                else: clip[i]=True
            for k,(a,b) in enumerate(slots):
                g=np.zeros_like(sub,dtype=np.uint8)
                for i in assign[k]: g[sub==i]=1
                for i in clip:
                    mm=(sub==i); mm[:,:a]=False; mm[:,b:]=False
                    # don't clip pieces owned by a whole-assigned comp
                    g[mm]=1
                ys,xs=np.nonzero(g)
                if len(xs)==0: continue
                # hi-res: owner mask from labels (dilated), ink from greyscale
                subh=mh[:,wl2*KH:wr2*KH]
                SE=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(13,13))
                ow=np.isin(subh,assign[k]).astype(np.uint8) if assign[k] else np.zeros(subh.shape,np.uint8)
                oc=np.isin(subh,list(clip)).astype(np.uint8) if clip else np.zeros(subh.shape,np.uint8)
                ow=cv2.dilate(ow,SE); oc=cv2.dilate(oc,SE); oc[:,:a*KH]=0; oc[:,b*KH:]=0
                own=ow|oc
                ink=(hg[:,wl2*KH:wr2*KH]<0.5)&(own>0)
                ink=ink.astype(np.uint8)
                ys,xs=np.nonzero(ink)
                if len(xs)==0: continue
                gy0,gy1,gx0,gx1=ys.min(),ys.max()+1,xs.min(),xs.max()+1
                ch=tok[k]
                glyphs.append(dict(ch=ch,img=ink[gy0:gy1,gx0:gx1].copy(),ox=gx0/KH,oy=gy0/KH-bt,base=bt,X=X,K=KH,
                    page=f,line=li,word=tok,wi=wi,pos=k,prev=tok[k-1] if k else ' ',next=tok[k+1] if k+1<len(tok) else ' ',
                    clipL=any(i in clip for i in ids) and a>0, slot=(a,b), wx=wl2, nclip=len(clip)))
                cv2.line(vis,(wl2+a,t-20),(wl2+a,bt+20),(0,0,255),1)
            cv2.putText(vis,tok,(wl2,HH-12),cv2.FONT_HERSHEY_SIMPLEX,0.8,(255,0,0),1)
        cv2.imwrite(f'words/{f}_{li:02d}.png',vis)
pickle.dump(glyphs,open(os.environ.get('GOUT','glyphs.pkl'),'wb'))
pickle.dump(d,open(os.environ.get('LOUT','lines2.pkl'),'wb'))
for r in report: print(r)
print(len(glyphs),'glyphs')
