# 지형 격자 생성: python3 prep3d.py <영상설정.json>   (작업 폴더에서 실행)
# 높이 = AWS Terrain Tiles(terrarium, z5; SRTM·ETOPO1 등 공개 데이터) → data/height.bin (float32, 계단 줄무늬 방지)
# 나라 ID·육지 마스크 = Natural Earth 50m → data/grid.png (G=ID*40, B=육지), data/coast.png, data/meta.json
import json,math,sys,io,os,urllib.request,numpy as np
from PIL import Image,ImageDraw,ImageFilter
cfg=json.load(open(sys.argv[1]))
# 여러 지역 (regions, 2026-12-28 023): "regions":[{"scenes":[…],"region":{…}}] — 지역마다 이 스크립트를 따로 돌려 data/r0·r1… 에 넣는다 (나라 = 그 장면 tint 에 있는 것만). render.js 가 장면에 맞는 쪽을 연다
if cfg.get('regions'):
    import subprocess
    for i,g in enumerate(cfg['regions']):
        d=f'data/r{i}'; os.makedirs(d+'/data',exist_ok=True); os.makedirs('cache',exist_ok=True)
        for f in ('world50.json','cache'):
            if not os.path.lexists(f'{d}/{f}'): os.symlink(os.path.abspath(f),f'{d}/{f}')
        use=[k for sc in g['scenes'] for k in cfg['tint'].get(sc,{})]
        c={k:v for k,v in cfg.items() if k!='regions'}
        c.update(region=g['region'],region_scenes=g['scenes'],countries={k:cfg['countries'][k] for k in dict.fromkeys(use)},props=[p for p in cfg.get('props',[]) if p['scene'] in g['scenes']])
        json.dump(c,open(d+'/data/config.json','w')); subprocess.run([sys.executable,os.path.abspath(__file__),'data/config.json'],cwd=d,check=True)
    sys.exit()
R=cfg['region']
LON0,LON1=R['lon']; LAT0,LAT1=R['lat']; NX=R.get('nx',560)
def my(lat): return math.degrees(math.log(math.tan(math.pi/4+math.radians(lat)/2)))
Y0,Y1=my(LAT0),my(LAT1); NY=int(NX*(Y1-Y0)/(LON1-LON0))
os.makedirs('data',exist_ok=True); os.makedirs('cache',exist_ok=True)
# ---- elevation mosaic (web mercator tiles) ----
Z=R.get('z',5); n=2**Z   # 작은 지역(섬 등)은 region.z 를 8~10 으로
tx=lambda lon:(lon+180)/360*n
ty=lambda lat:(1-math.log(math.tan(math.radians(lat))+1/math.cos(math.radians(lat)))/math.pi)/2*n
x0,x1=int(tx(LON0)),int(tx(LON1)); y0,y1=int(ty(LAT1)),int(ty(LAT0))
mos=np.zeros(((y1-y0+1)*256,(x1-x0+1)*256),np.float32)
for X in range(x0,x1+1):
    for Y in range(y0,y1+1):
        f=f'cache/t{Z}_{X}_{Y}.png'
        if not os.path.exists(f): urllib.request.urlretrieve(f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{X}/{Y}.png',f)
        a=np.asarray(Image.open(f).convert('RGB')).astype(np.float32)
        mos[(Y-y0)*256:(Y-y0+1)*256,(X-x0)*256:(X-x0+1)*256]=a[...,0]*256+a[...,1]+a[...,2]/256-32768
xs=np.linspace(LON0,LON1,NX); ys=np.linspace(Y1,Y0,NY)
lats=np.degrees(2*np.arctan(np.exp(np.radians(ys)))-math.pi/2)
U=np.broadcast_to(((xs+180)/360*n-x0)*256,(NY,NX)); V=np.broadcast_to(np.array([(ty(l)-y0)*256 for l in lats])[:,None],(NY,NX))
u0=np.clip(np.floor(U).astype(int),0,mos.shape[1]-2); v0=np.clip(np.floor(V).astype(int),0,mos.shape[0]-2); fu=U-u0; fv=V-v0
elev=(mos[v0,u0]*(1-fu)*(1-fv)+mos[v0,u0+1]*fu*(1-fv)+mos[v0+1,u0]*(1-fu)*fv+mos[v0+1,u0+1]*fu*fv)
def blur(a,s):  # separable gaussian in float
    r=int(3*s); k=np.exp(-np.arange(-r,r+1)**2/(2*s*s)); k/=k.sum()
    a=np.apply_along_axis(lambda v:np.convolve(np.pad(v,r,mode='edge'),k,'valid'),1,a)
    return np.apply_along_axis(lambda v:np.convolve(np.pad(v,r,mode='edge'),k,'valid'),0,a)
h=blur(np.clip(elev,0,None)/7000,R.get('smooth',1.0)).astype(np.float32)
h.tofile('data/height.bin')
if cfg.get('sea_level'): blur(elev,R.get('smooth',1.0)).astype(np.float32).tofile('data/elev.bin')   # 부호 있는 고도(미터) — 해수면 변화 장면용
# ---- countries ----
G={}
for f in json.load(open('world50.json'))['features']: G[f['properties']['ADMIN']]=f['geometry']
def P(lon,lat): return ((lon-LON0)/(LON1-LON0)*(NX-1),(Y1-my(lat))/(Y1-Y0)*(NY-1))
def polys(g): return [g['coordinates']] if g['type']=='Polygon' else g['coordinates']
IDS={};OWN={}
for i,(k,c) in enumerate(cfg['countries'].items(),1):
    for a in ([c['admin']] if isinstance(c['admin'],str) else c['admin']): IDS[a]=i; OWN[a]=k
idm=Image.new('L',(NX,NY),0); land=Image.new('L',(NX,NY),0); di=ImageDraw.Draw(idm); dl=ImageDraw.Draw(land)
for nm,g in G.items():
    for p in polys(g):
        pts=[P(*c) for c in p[0]]
        if max(x for x,_ in pts)<-5 or min(x for x,_ in pts)>NX+5: continue
        dl.polygon(pts,fill=255)
        if nm in IDS: di.polygon(pts,fill=IDS[nm]*40)
if R.get('land')=='elev':   # Natural Earth 에 없는 작은 섬: 고도>0 을 육지로, 나라는 경도 split 으로 나눔
    lm_=(elev>R.get('sea',1.0)).astype(np.uint8)*255; land=Image.fromarray(lm_)
    sp=R.get('split'); ida=np.zeros((NY,NX),np.uint8)
    if sp:
        ki={k:i for i,k in enumerate(cfg['countries'],1)}; west=(xs[None,:]<sp['lon']).repeat(NY,0)
        ida[(lm_>0)&west]=ki[sp['west']]*40; ida[(lm_>0)&~west]=ki[sp['east']]*40
    idm=Image.fromarray(ida)
landf=np.asarray(land.filter(ImageFilter.GaussianBlur(1.2))).astype(np.float32)/255
coast=np.asarray(land.filter(ImageFilter.GaussianBlur(10))).astype(np.float32)/255
out=np.stack([np.zeros_like(landf),np.asarray(idm),landf*255],-1).astype(np.uint8)
Image.fromarray(out).save('data/grid.png')
Image.fromarray((coast*255).astype(np.uint8)).save('data/coast.png')
outl={}
for nm,k in OWN.items():
    if R.get('land')=='elev': outl.setdefault(k,[]); continue
    outl.setdefault(k,[]).extend([[list(map(lambda v:round(v,2),P(*c))) for c in p[0]] for p in polys(G[nm]) if len(p[0])>8])
json.dump(dict(NX=NX,NY=NY,LON0=LON0,LON1=LON1,Y0=Y0,Y1=Y1,ids={k:i for i,k in enumerate(cfg['countries'],1)},outlines=outl),open('data/meta.json','w'))
print(NX,NY,float(h.max())*7000)
# ---- 채워진 도장 (stamps, 2026-12-24 022): 한 나라를 실제 면적 그대로 다른 땅 위에 n 개 — 람베르트 정적방위도법으로 옮기고(면적 보존), 자리는 면적 가중 k-means ----
# "stamps":[{"scene","in":"<countries 키>","of":"<ADMIN>","n":24,"flag":"germany","from":0.9,"dur":3.5,"first":true(첫 도장은 0초부터)}] → data/stamps.json (index.html·audio3d.py 가 같이 읽음)
if cfg.get('stamps'):
    idg=np.asarray(idm); kmx=math.radians((LON1-LON0)/(NX-1))*6371; coslat=np.cos(np.radians(lats)); SO=[]
    for sp in cfg['stamps']:
        if sp.get('list'):   # 서로 다른 나라를 한 번씩 (024): "c":[경도,위도] 중심 정적 평면에서 "at":[동 km,북 km] 자리에 실제 크기로 — 자리는 pack_stamps.py 가 찾는다
            def fw(r,lo0,la0):
                r=np.radians(np.array(r)[:,:2]); l,f,a=r[:,0]-math.radians(lo0),r[:,1],math.radians(la0); k=np.sqrt(2/(1+math.sin(a)*np.sin(f)+math.cos(a)*np.cos(f)*np.cos(l)))
                return np.stack([k*np.cos(f)*np.sin(l),k*(math.cos(a)*np.sin(f)-math.sin(a)*np.cos(f)*np.cos(l))],-1)
            sa=lambda q:abs(float(np.sum(q[:,0]*np.roll(q[:,1],-1)-q[:,1]*np.roll(q[:,0],-1))))/2
            lo1,la1=[math.radians(v) for v in sp['c']]; ST=[]; used=np.zeros((NY,NX),bool); ov=out_a=0; km2=(coslat[:,None]*kmx)**2; inid=idg==IDS[cfg['countries'][sp['in']]['admin']]*40
            for it in sp['list']:
                big=[np.array(p[0])[:,:2] for p in polys(G[it['of']])]; mid=[r.mean(0) for r in big]; A=[sa(fw(r,*m)) for r,m in zip(big,mid)]; m0=mid[int(np.argmax(A))]
                big=[r for r,a,m in zip(big,A,mid) if a>0.05*max(A) and np.hypot(*(m-m0))<25]; al=np.concatenate(big); c0=(al.max(0)+al.min(0))/2; rs=[]   # 작은 섬·멀리 떨어진 땅은 뺌
                for r in big:
                    q=fw(r,*c0)+np.array(it['at'])/6371; rho=np.hypot(q[:,0],q[:,1])+1e-12; c=2*np.arcsin(rho/2)
                    la=np.arcsin(np.cos(c)*math.sin(la1)+q[:,1]*np.sin(c)*math.cos(la1)/rho); lo=lo1+np.arctan2(q[:,0]*np.sin(c),rho*math.cos(la1)*np.cos(c)-q[:,1]*math.sin(la1)*np.sin(c))
                    rs.append([[round(v,1) for v in P(math.degrees(a),math.degrees(b))] for a,b in zip(lo,la)])
                im_=Image.new('L',(NX,NY),0); [ImageDraw.Draw(im_).polygon([tuple(p) for p in r],fill=255) for r in rs]; m_=np.asarray(im_)>0
                print('stamp',it['of'],'면적 km2',int((m_*km2).sum())); ov+=(m_&used)@np.ones(NX)@km2[:,0]; out_a+=(m_&~inid)@np.ones(NX)@km2[:,0]; used|=m_; ST.append(rs)
            n_=len(ST); t_=[sp.get('from',0.8)+sp.get('dur',3.5)*(k/max(1,n_-1))**sp.get('pow',0.7) for k in range(n_)]
            print('합 km2',int((used*km2).sum()),'겹침 km2',int(ov),'땅 밖 km2',int(out_a),'(테두리 칸 포함)')
            SO.append(dict(scene=sp['scene'],flags=[i['flag'] for i in sp['list']],names=[i.get('name',i['of'].upper()) for i in sp['list']],first=bool(sp.get('first')),t=[round(v,3) for v in t_],rings=ST)); continue
        big=[p[0] for p in polys(G[sp['of']])]; sh=lambda r:abs(sum(math.radians(a[0]-b[0])*(math.sin(math.radians(a[1]))+math.sin(math.radians(b[1])))/2 for a,b in zip(r,r[1:]+r[:1])))
        A=[sh(r) for r in big]; rings=[np.radians(np.array(r)[:,:2]) for r,a in zip(big,A) if a>0.05*max(A)]   # 작은 섬은 뺌
        lo0,la0=[(max(r[:,j].max() for r in rings)+min(r[:,j].min() for r in rings))/2 for j in (0,1)]
        def fwd(r):
            l,f=r[:,0]-lo0,r[:,1]; k=np.sqrt(2/(1+math.sin(la0)*np.sin(f)+math.cos(la0)*np.cos(f)*np.cos(l)))
            return np.stack([k*np.cos(f)*np.sin(l),k*(math.cos(la0)*np.sin(f)-math.sin(la0)*np.cos(f)*np.cos(l))],-1)
        xy=[fwd(r) for r in rings]
        vy,vx=np.nonzero(idg==IDS[cfg['countries'][sp['in']]['admin']]*40); q=np.random.default_rng(7); pk=q.choice(len(vx),min(len(vx),30000),replace=False); vx,vy=vx[pk].astype(float),vy[pk].astype(float)
        w=coslat[vy.astype(int)]**2; n_=sp['n']; cx,cy=[],[]   # k-means++ 비슷하게 먼 점부터
        i0=int(np.argmin((vx-np.average(vx,weights=w))**2+(vy-np.average(vy,weights=w))**2)); C_=[(vx[i0],vy[i0])]; d=np.full(len(vx),1e18)
        for _ in range(n_-1): d=np.minimum(d,(vx-C_[-1][0])**2+(vy-C_[-1][1])**2); j=int(np.argmax(d)); C_.append((vx[j],vy[j]))
        C_=np.array(C_); bias=np.zeros(n_)
        for it in range(120):   # 넓은 칸은 벌점을 올려 칸 면적을 비슷하게 (겹침·빈틈 줄임)
            D=((vx[:,None]-C_[:,0])**2+(vy[:,None]-C_[:,1])**2)*(w[:,None]); own=np.argmin(D+bias,1); a_=np.bincount(own,w,n_); m_=a_>0
            bias+=0.12*np.median(D.min(1))*(a_/a_.mean()-1)
            C_[m_]=np.stack([np.bincount(own,w*vx,n_)[m_]/a_[m_],np.bincount(own,w*vy,n_)[m_]/a_[m_]],-1)
        o=np.argsort((C_[:,0]-vx.mean())**2+(C_[:,1]-vy.mean())**2); C_=C_[o]; ST=[]
        for gx,gy in C_:   # 역투영: 그 자리에서 실제 크기
            la1=math.radians(float(np.interp(gy,np.arange(NY),lats))); lo1=math.radians(LON0+gx/(NX-1)*(LON1-LON0)); out_=[]
            for r in xy:
                rho=np.hypot(r[:,0],r[:,1])+1e-12; c=2*np.arcsin(rho/2)
                la=np.arcsin(np.cos(c)*math.sin(la1)+r[:,1]*np.sin(c)*math.cos(la1)/rho); lo=lo1+np.arctan2(r[:,0]*np.sin(c),rho*math.cos(la1)*np.cos(c)-r[:,1]*math.sin(la1)*np.sin(c))
                out_.append([[round(v,1) for v in P(math.degrees(a),math.degrees(b))] for a,b in zip(lo,la)])
            ST.append(out_)
        t_=[sp.get('from',0.8)+sp.get('dur',3.5)*(k/max(1,n_-1))**sp.get('pow',0.7) for k in range(n_)]
        SO.append(dict(scene=sp['scene'],flag=sp['flag'],first=bool(sp.get('first')),t=[round(v,3) for v in t_],rings=ST,cell=[round(float(v),2) for v in (a_.min()/a_.mean(),a_.max()/a_.mean())]))
        im_=Image.new('L',(NX,NY),0); [ImageDraw.Draw(im_).polygon([tuple(p) for p in r],fill=255) for r in ST[0]]; m0=np.asarray(im_)>0
        print('stamp',sp['of'],n_,'면적 km2',int((m0*(coslat[:,None]*kmx)**2).sum()),'칸 최소·최대/평균',SO[-1]['cell'])
    json.dump(SO,open('data/stamps.json','w'))
# ---- 세계 배경 (지역 바깥 전체, 메르카토르, 경도는 지역 중심 ±180°): 지역 지형과 같은 색 + 음영. 지구본으로 말았다 펴는 데 쓴다 ----
LC=(LON0+LON1)/2; WW=4096; YM=208.6; WH=int(WW*2*YM/360)        # 위도 ±87°
Z3=3; n3=2**Z3; m3=np.zeros((n3*256,n3*256),np.float32)
for X in range(n3):
    for Y in range(n3):
        f=f'cache/t{Z3}_{X}_{Y}.png'
        if not os.path.exists(f): urllib.request.urlretrieve(f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z3}/{X}/{Y}.png',f)
        a=np.asarray(Image.open(f).convert('RGB')).astype(np.float32); m3[Y*256:(Y+1)*256,X*256:(X+1)*256]=a[...,0]*256+a[...,1]+a[...,2]/256-32768
wl=(LC-180+np.arange(WW)/WW*360+180)%360-180; wy=YM-np.arange(WH)/WH*2*YM
ci=((wl+180)/360*m3.shape[1]).astype(int)%m3.shape[1]; ri=np.clip(((1-np.radians(wy)/math.pi)/2*m3.shape[0]).astype(int),0,m3.shape[0]-1)
we=m3[ri[:,None],ci[None,:]]
def wpt(lon,lat): return ((lon-(LC-180))/360*WW,(YM-my(lat))/(2*YM)*WH)
lm=Image.new('L',(WW,WH),0); ld=ImageDraw.Draw(lm); mk=Image.new('RGB',(WW,WH),(0,0,0)); md=ImageDraw.Draw(mk)
keys=list(cfg['countries'].keys())[:3]
for nm,g in G.items():
    for p in polys(g):
        for sh in (-360,0,360):
            pts=[wpt(lo+sh,max(-87,min(87,la))) for lo,la in p[0]]
            if max(x for x,_ in pts)<0 or min(x for x,_ in pts)>WW: continue
            ld.polygon(pts,fill=255)
            if nm in OWN and OWN[nm] in keys: md.polygon(pts,fill=tuple(255 if keys.index(OWN[nm])==c else 0 for c in range(3)))
landw=np.asarray(lm).astype(np.float32)/255
cw=np.asarray(lm.filter(ImageFilter.GaussianBlur(12))).astype(np.float32)/255
hw=np.clip(we,0,None)/7000; gyy,gxx=np.gradient(hw); shade=np.clip(1+(-gxx-gyy)*60,0.75,1.25)
hx=lambda h:np.array([int(h[i:i+2],16) for i in (1,3,5)],np.float32)
SEA=cfg.get('sea') or {}   # 밝은 바다 (E18, 2026-12-07) — 세계 배경 텍스처도 같은 색
L1,L2,L3,SD,SS=hx('#d8cdb8'),hx('#c2b49a'),hx('#efe9df'),hx(SEA.get('deep','#0b1b33')),hx(SEA.get('shallow','#1d4f7a'))
hh=np.clip(hw*1.3,0,1)[...,None]
landc=(L1+(L2-L1)*np.clip(hh*2,0,1)); landc=landc+(L3-landc)*np.clip((hh-0.45)*2,0,1); landc=landc*shade[...,None]
seac=SD+(SS-SD)*(cw[...,None]*0.9)
img=seac*(1-landw[...,None])+landc*landw[...,None]
Image.fromarray(np.clip(img,0,255).astype(np.uint8)).save('data/world.jpg',quality=92)
mk.save('data/worldmask.png'); lm.filter(ImageFilter.GaussianBlur(2)).save('data/worldland.png')
mm=json.load(open('data/meta.json')); mm.update(LC=LC,WYM=YM,wkeys=keys); json.dump(mm,open('data/meta.json','w'))
