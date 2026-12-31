# 큰 나라 안에 서로 다른 나라를 실제 크기로 안 겹치게 넣는 자리 찾기 (024, 2026-12-31) — 무작위로 여러 번 넣어 보고 가장 많이 들어간 배치를 고른다
# 쓰는 법: pip install numpy scipy shapely → 아래 CONT·BIG·SM·MUST 를 바꿔 python3 pack_stamps.py (약 35초, 4코어) → res.json 의 [동 km, 북 km] 을 설정 stamps.list 의 "at" 에, 찍히는 중심을 "c" 에
import json,math,numpy as np,os,sys,time
from shapely.geometry import Polygon,MultiPolygon
from shapely.ops import unary_union
from shapely import contains_xy
from scipy.signal import fftconvolve
R=6371.0
W=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'world50.json')))
F={}
for f in W['features']:
    p=f['properties']; g=f['geometry']; nm=p.get('ADMIN') or p.get('admin') or p.get('name')
    F[nm]=[q[0] for q in (g['coordinates'] if g['type']=='MultiPolygon' else [g['coordinates']])]
def laea(r,lo0,la0):
    r=np.radians(np.array(r)[:,:2]); l=r[:,0]-math.radians(lo0); f=r[:,1]; a=math.radians(la0)
    k=np.sqrt(2/(1+math.sin(a)*np.sin(f)+math.cos(a)*np.cos(f)*np.cos(l)))
    return np.stack([k*np.cos(f)*np.sin(l),k*(math.cos(a)*np.sin(f)-math.sin(a)*np.cos(f)*np.cos(l))],-1)*R
def shape(nm,frac=0.05,c=None,far=None):
    rs=F[nm]; A=[Polygon(laea(r,*np.mean(np.array(r)[:,:2],0))).buffer(0).area for r in rs]; m=max(A); i0=A.index(m); b0=np.mean(np.array(rs[i0])[:,:2],0)
    keep=[r for r,a in zip(rs,A) if a>frac*m and np.hypot(*(np.mean(np.array(r)[:,:2],0)-b0))<(far or 25)]
    if c is None:
        al=np.concatenate([np.array(r)[:,:2] for r in keep]); c=((al[:,0].max()+al[:,0].min())/2,(al[:,1].max()+al[:,1].min())/2)
    return unary_union([Polygon(laea(r,*c)).buffer(0) for r in keep]),c,sum(A)
from multiprocessing import Pool
S=18.0  # km/칸
CONT='Australia'; au,c0,_=shape(CONT,0.5)
def mask(g,x0,y0,nx,ny):
    X,Y=np.meshgrid(x0+(np.arange(nx)+.5)*S,y0+(np.arange(ny)+.5)*S); return contains_xy(g,X,Y)
b=au.bounds; AX,AY=b[0]-S,b[1]-S; NX=int((b[2]-b[0])/S)+3; NY=int((b[3]-b[1])/S)+3
FREE=mask(au.buffer(12),AX,AY,NX,NY)
BIG="France,Spain,Germany,Poland,Italy,Philippines,New Zealand,United Kingdom,Romania,Ghana,Sweden".split(",")
SM="Bangladesh,Cuba,Bulgaria,Hungary,Portugal,Austria,Czechia,Ireland,Sri Lanka,Switzerland,Netherlands,Belgium".split(',')
M={}
for n in BIG+SM:
    s,_,_=shape(n); g=s.simplify(3).buffer(7); q=g.bounds; nx=int((q[2]-q[0])/S)+2; ny=int((q[3]-q[1])/S)+2
    M[n]=(mask(g,q[0],q[1],nx,ny).astype(np.float32),q[0],q[1])
def trial(seed):
    r=np.random.default_rng(seed); free=FREE.copy(); out={}
    o=sorted(BIG,key=lambda n:-M[n][0].sum()*r.uniform(.6,1.5)*(3 if n=="Philippines" else 1))+sorted(SM,key=lambda n:-M[n][0].sum()*r.uniform(.8,1.2))
    for n in o:
        m,ox,oy=M[n]; bad=fftconvolve((~free).astype(np.float32),m[::-1,::-1],'valid'); ok=bad<0.5
        if not ok.any(): continue
        # 접촉 최대 자리: 부풀린 모양이 막힌 칸과 겹치는 정도
        P_=np.pad(m,2); d=np.zeros_like(P_)
        for i in range(-2,3):
            for j in range(-2,3): d=np.maximum(d,np.roll(np.roll(P_,i,0),j,1))
        con=fftconvolve(np.pad((~free).astype(np.float32),2,constant_values=1),d[::-1,::-1],'valid')
        sc=np.where(ok,con+r.uniform(0,4,con.shape),-1); y,x=np.unravel_index(sc.argmax(),sc.shape)
        free[y:y+m.shape[0],x:x+m.shape[1]]&=~(m>0.5); out[n]=(AX+x*S-ox,AY+y*S-oy)
    return (sum(M[n][0].sum() for n in out)*S*S,len(out),seed,out)
if __name__=='__main__':
    t=time.time(); 
    with Pool(4) as p:
        res=[]
        for k in p.imap_unordered(trial,range(100000),4):
            res.append(k)
            if time.time()-t>32: p.terminate(); break
    print(len(res)); MUST=['France','Spain','Germany','Italy','Philippines','United Kingdom','Poland']; res=[k for k in res if all(n in k[3] for n in MUST)]; print('c',[round(float(v),4) for v in c0]); res.sort(key=lambda k:-(k[1]*150000+k[0]))
    for k in res[:5]: print(int(k[0]),k[1],k[2],'빠짐',[n for n in BIG+SM if n not in k[3]])
    json.dump([(k[1],{a:[float(v) for v in b] for a,b in k[3].items()}) for k in res[:20]],open('res.json','w'))
