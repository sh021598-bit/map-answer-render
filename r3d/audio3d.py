# 대본 → 음성 + 합성 배경음·효과음 + 덕킹 + -14 LUFS → final_audio.wav, data/timeline.json(단어 타이밍)
# python3 audio3d.py <영상설정.json> [음성폴더]   음성폴더(NN.wav, 대본 줄 순서)가 있으면 그걸 쓰고(Chatterbox 등), 없으면 Kokoro am_michael
import glob,json,re,subprocess,sys,os,numpy as np,soundfile as sf
cfg=json.load(open(sys.argv[1])); VD=sys.argv[2] if len(sys.argv)>2 else None
SR=48000
def load(i,txt):
    if not txt: return np.zeros(int(cfg['lines'][i][2]*SR),np.float32),0   # 음성 없는 줄: ["장면","",초] (2026-12-24 022)
    if VD:
        a,sr=sf.read(f'{VD}/{i:02d}.wav',dtype='float32')
    else:
        from kokoro_onnx import Kokoro
        global K
        if 'K' not in globals(): K=Kokoro('models/kokoro-v1.0.onnx','models/voices-v1.0.bin')
        a,sr=K.create(txt,voice='am_michael',speed=1.04,lang='en-us')
    if a.ndim>1: a=a.mean(1)
    if sr!=SR: a=np.interp(np.arange(int(len(a)*SR/sr))*sr/SR,np.arange(len(a)),a).astype(np.float32)
    nz=np.where(np.abs(a)>0.02*np.abs(a).max())[0]; s0=max(0,nz[0]-480); return a[s0:nz[-1]+960],s0/SR
def syl(w): return max(1,len(re.findall(r'[aeiouy]+',w.lower())))+(3 if re.search(r'\d',w) else 0)
WH=json.load(open(f'{VD}/words.json')) if VD and os.path.exists(f'{VD}/words.json') else None
chunks=[];t=0.0;lines=[]
for i,ln in enumerate(cfg['lines']):
    sid,txt=ln[0],ln[1]; a,off=load(i,ln[2] if txt and len(ln)>2 else txt); dur=len(a)/SR; words=txt.split(); wts=[syl(w)+0.3 for w in words]; tot=sum(wts); acc=t; ws=[]
    WJ=WH[i] if WH and len(WH[i])==len(words) else None   # Whisper 단어 타이밍(단어 수 일치할 때만)
    for k,(w,x) in enumerate(zip(words,wts)):
        if WJ: ws.append([w,round(t+max(0,WJ[k][1]-off),3),round(t+max(0,min(dur,WJ[k][2]-off)),3)]); continue
        d=dur*x/tot; ws.append([w,round(acc,3),round(acc+d,3)]); acc+=d
    lines.append(dict(scene=sid,text=txt,t0=round(t,3),t1=round(t+dur,3),words=ws))
    gap=0 if not txt else 0.12 if txt.endswith(',') else (0.35 if sid in('ask','end') else 0.22)
    nxt=cfg['lines'][i+1][0] if i+1<len(cfg['lines']) else None
    if nxt!=sid: gap+=cfg.get('hold',{}).get(sid,0)   # 장면 끝 여유(소품 연출 시간)
    chunks+=[a,np.zeros(int(gap*SR),np.float32)]; t+=dur+gap
TAIL=cfg.get('tail',1.2)   # 끝 무음 — 짧을수록 루프가 매끄럽다(2026-10-27 끝 이탈 30~41%)
chunks.append(np.zeros(int(TAIL*SR),np.float32)); TOT=t+TAIL
sf.write('voice_raw.wav',np.concatenate(chunks),SR)
# ---- music: synthesized cinematic pad (no licensing) ----
n=int(TOT*SR); tt=np.arange(n)/SR; mus=np.zeros(n)
def note(f): return 440*2**((f-69)/12)
MOODS={'epic':([[45,52,57,60,64],[41,48,53,57,60],[48,55,60,64,67],[43,50,55,59,62]],1,4.0),   # Am F C G (기본, 001~006)
       'tense':([[38,45,50,53,57],[46,53,58,62,65],[43,50,55,58,62],[45,52,57,61,64]],1,3.0),  # Dm Bb Gm A — 전쟁·위협·분쟁
       'mystery':([[40,47,52,55,59],[36,43,48,52,55],[45,52,57,60,64],[47,54,59,63,66]],0,5.0),# Em C Am B, 맥박 없음 — 수수께끼·숨은 지도
       'bright':([[48,55,60,64,67],[43,50,55,59,62],[45,52,57,60,64],[41,48,53,57,60]],1,4.0)} # C G Am F — 거래·성공·반전
prog,PULSE,bar=MOODS[cfg.get('mood','epic')]   # 2026-10-27 Jacob 제안 → 채널성장팀 채택: 영상 분위기마다 BGM
for i in range(int(TOT/bar)+1):
    s=int(i*bar*SR); e=min(n,int((i+1)*bar*SR)+SR//2); seg=tt[s:e]-i*bar
    env=np.clip(seg/1.2,0,1)*np.clip((bar+0.5-seg)/0.8,0,1)
    for m in prog[i%4]:
        f=note(m); mus[s:e]+=env*(0.5*np.sin(2*np.pi*f*seg)+0.18*np.sin(2*np.pi*2*f*seg+0.3)+0.08*np.sin(2*np.pi*f*1.003*seg))/5
    for j in range(int(bar*2) if PULSE else 0):
        ps=s+int(j*0.5*SR); pe=min(n,ps+int(0.35*SR)); pt=(np.arange(max(0,pe-ps)))/SR
        mus[ps:pe]+=0.25*np.sin(2*np.pi*note(33+(0 if i%4!=1 else -4))*pt)*np.exp(-pt*9)
AU=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','audio')   # 무료 음원 (2026-10-27 채널성장팀 채택, 출처 audio/CREDITS.md)
def dec(p): return np.frombuffer(subprocess.run(['ffmpeg','-v','error','-i',p,'-ac','1','-ar',str(SR),'-f','f32le','-'],capture_output=True,check=True).stdout,np.float32).astype(float)
BG=cfg.get('bgm') or cfg.get('mood','epic'); BG=BG if os.path.exists(BG) else f"{AU}/bgm/{BG}.mp3"   # 곡 이름(audio/bgm/catalog.json) 또는 mood
if os.path.exists(BG):   # 파일 BGM 이 있으면 위 합성 패드 대신 (모자라면 반복, 앞 0.5초·끝 1초 페이드)
    B=dec(BG); mus=np.tile(B,int(np.ceil(n/len(B))))[:n]*np.clip(tt/0.5,0,1)*np.clip((TOT-tt)/1.0,0,1)
# ---- sfx: whoosh+impact at scene changes, plus prop cues (cfg 'sfx': [[scene, sec, kind]]) ----
sfx=np.zeros(n); rng=np.random.default_rng(3); T0={}
for L in lines: T0.setdefault(L['scene'],L['t0'])
def whoosh(st,g=0.5):
    a0=int(max(0,st-0.45)*SR); ln=min(int(0.55*SR),n-a0); x=rng.standard_normal(ln)
    for _ in range(3): x=np.convolve(x,np.ones(8)/8,'same')
    sfx[a0:a0+ln]+=x*np.sin(np.linspace(0,np.pi,ln))**2*g
def boom(st,f=55,g=0.6,dec=10):
    b0=int(st*SR); bl=min(int(0.5*SR),n-b0); bt=np.arange(bl)/SR; sfx[b0:b0+bl]+=g*np.sin(2*np.pi*f*bt)*np.exp(-bt*dec)
def pop(st,g=0.25):
    b0=int(st*SR); bl=min(int(0.12*SR),n-b0); bt=np.arange(bl)/SR; sfx[b0:b0+bl]+=g*np.sin(2*np.pi*(900-3000*bt)*bt)*np.exp(-bt*40)
def shot(st,g=0.3):
    b0=int(st*SR); bl=min(int(0.18*SR),n-b0); bt=np.arange(bl)/SR; x=rng.standard_normal(bl)
    sfx[b0:b0+bl]+=g*x*np.exp(-bt*35); boom(st,80,g*0.8,25)
SM={}
def samp(k,st,g,dur=None):   # 효과음 audio/sfx/<k>.ogg (변형 <k>_2.ogg … 있으면 무작위) — dur 주면 그 길이만큼 반복(행진·파도), 파일 없으면 False
    if k not in SM: SM[k]=[dec(f) for f in sorted(glob.glob(f'{AU}/sfx/{k}.ogg')+glob.glob(f'{AU}/sfx/{k}_[0-9].ogg'))]
    if not SM[k]: return False
    a=SM[k][int(rng.integers(len(SM[k])))]
    if dur:
        m=int(dur*SR); x=np.arange(m)/SR; a=np.tile(a,int(np.ceil(m/len(a))))[:m]*np.clip(x/0.3,0,1)*np.clip((dur-x)/0.5,0,1)
    b0=int(st*SR); bl=min(len(a),n-b0)
    if bl>0: sfx[b0:b0+bl]+=g*a[:bl]
    return True
for s in list(T0)[1:]: samp('impact',T0[s],0.5) or (whoosh(T0[s]),boom(T0[s]))
def clink(st,g=0.12):   # 금속 「팅」 (동전)
    b0=int(st*SR); bl=min(int(0.25*SR),n-b0); bt=np.arange(bl)/SR
    sfx[b0:b0+bl]+=g*sum(a*np.sin(2*np.pi*f*bt) for f,a in ((2400,1),(3700,.6),(5100,.35)))*np.exp(-bt*22)
def scratch(st,d,g=0.05):   # 펜·윤곽 긋는 소리 (고음 잡음, 떨림)
    b0=int(st*SR); bl=max(0,min(int(min(d,2.0)*SR),n-b0)); x=np.diff(rng.standard_normal(bl+1)); bt=np.arange(bl)/SR
    sfx[b0:b0+bl]+=g*x*(0.6+0.4*np.sin(2*np.pi*7*bt))*np.clip(bt/0.1,0,1)*np.clip((bl/SR-bt)/0.2,0,1)
# 소품 → 효과음 (파일, 크기, 반복 여부) — 2026-10-27 Jacob: 오브젝트에 맞는 소리를 안 거슬리게. 파일이 없으면 그 소품은 조용히. 끄기: 설정 "prop_sfx": false
PROP_SFX={'coins':('coins',.6,0),'nuggets':('coins',.5,0),'flags':('cloth',.5,0),'flagswap':('cloth',.5,0),'qmark':('pluck',.45,0),'pricetag':('pluck',.45,0),
          'dateline':('pluck',.35,0),'span':('pluck',.35,0),'glasses':('glass',.4,0),'sheep':('sheep',.3,0),'army':('march',.35,1),'ship':('waves',.3,1),
          'swimmer':('splash',.4,0),'otters':('splash',.3,0),'drive':('car',.2,1)}
for p in (cfg.get('props',[]) if cfg.get('prop_sfx',os.path.exists(f'{AU}/sfx/coins.ogg')) else []):
    if p.get('scene') not in T0: continue
    num=lambda v:v if isinstance(v,(int,float)) else None   # army 의 from 은 좌표라 시각이 아님
    k=p['type']; t0=num(p.get('start')) if num(p.get('start')) is not None else num(p.get('from')) if num(p.get('from')) is not None else (p['march'][0] if k=='army' and 'march' in p else {'trace':0.2,'houses':1.2}.get(k,0.35))
    st=T0[p['scene']]+t0
    if k=='houses':
        for q in range(len(p.get('at',[])) or 1): samp('pluck',st+q*0.28,0.3)
    elif k in('trace','pen'):
        for q in range(int(min(p.get('dur',1.5),2.0)/0.4)+1): samp('scratch',st+q*0.4,0.25)
    elif k=='clash':   # 총구 섬광 동안 소총 몇 발 (최대 6)
        span=max(0.5,(num(p.get('to')) or t0+2)-t0)
        for q in range(min(6,int(span/0.6)+1)): samp('gunshot',st+q*span/min(6,int(span/0.6)+1)+rng.uniform(0,0.1),0.3)
    elif k=='army' and 'march' in p:   # 행진 구간만 발소리 (부대마다 조금 작게)
        samp('march',st,0.25,min(4.0,p['march'][1]-p['march'][0]))
    elif k in PROP_SFX:
        f,g,loop=PROP_SFX[k]; samp(f,st,g,min(p.get('dur',3.0),4.0) if loop else None)
# 채워진 도장(stamps) — 찍힐 때마다 톡 (0.11초보다 촘촘하면 건너뜀)
for g_ in (json.load(open('data/stamps.json')) if cfg.get('stamps') else []):
    last=-9
    for x in g_['t']:
        if x-last>=0.11: samp('pluck',T0[g_['scene']]+x,0.28); last=x
# 지도 밖 장면 카드(cards.js) — 들어올 때 휙, 막대마다 톡 (끄기: 설정 "card_sfx": false)
for c in (cfg.get('cards',[]) if cfg.get('card_sfx',True) else []):
    if c.get('scene') not in T0: continue
    st=T0[c['scene']]+(c.get('from') or 0); whoosh(st+0.2,0.3)
    if c.get('type')=='bars':
        for j in range(len(c.get('items',[]))): samp('pluck',st+0.15+j*c.get('step',0.35),0.3)
# 수동 신호 cfg 'sfx': [장면, 초, 종류(, 길이)] — 종류는 audio/sfx 이름 아무거나(gunshot·cannon·explosion·march·applause(축하만)·splash·waves·wind·horn·horse·bell·car·sheep·glass…). 옛 이름 pop·boom·volley·whoosh 도 됨
CUE_G={'gunshot':.35,'cannon':.45,'explosion':.45,'applause':.3,'march':.35,'splash':.4,'waves':.3,'wind':.25,'horn':.3,'horse':.3,'bell':.3,'car':.2,'sheep':.3,'glass':.35}
for c in cfg.get('sfx',[]):
    sid,sec,kind=c[:3]; st=T0[sid]+sec; L=c[3] if len(c)>3 else None
    if kind=='pop': samp('pluck',st,0.4) or pop(st)
    elif kind=='boom': samp('cannon',st,0.45) or samp('explosion',st,0.45) or boom(st,45,0.7,6)
    elif kind=='volley':
        for q in range(6): samp('gunshot',st+q*0.33+rng.uniform(0,0.12),0.3) or shot(st+q*0.33+rng.uniform(0,0.12),0.22+0.08*rng.random())
    elif kind=='whoosh': whoosh(st,0.35)
    else: samp(kind,st,CUE_G.get(kind,0.35),L)
sf.write('music.wav',(mus/np.max(np.abs(mus))*0.5).astype(np.float32),SR)
sf.write('sfx.wav',(sfx/max(1e-6,np.max(np.abs(sfx)))*0.5).astype(np.float32),SR)
VF=cfg.get('voice_fx',"highpass=f=75,equalizer=f=140:t=q:w=1:g=2,equalizer=f=3200:t=q:w=1.4:g=2,equalizer=f=7600:t=q:w=2:g=-2,acompressor=threshold=-20dB:ratio=3:attack=4:release=90:makeup=2,aecho=0.85:0.4:22|41:0.06|0.03")
fc=(f"[0:a]{VF},asplit=2[v][sc];[1:a]volume=0.32[m];[m][sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=300[md];"
    f"[2:a]volume=0.35[s];[v][md][s]amix=inputs=3:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000,aformat=channel_layouts=stereo[out]")
subprocess.run(['ffmpeg','-y','-v','error','-i','voice_raw.wav','-i','music.wav','-i','sfx.wav','-filter_complex',fc,'-map','[out]','-ar','48000','final_audio.wav'],check=True)
# 2차 보정: 짧은·말 적은 영상은 1회 loudnorm 이 -16 LUFS 아래로 떨어진다(021 = -16.1, qc 기준 -16~-12) → 실측해 -14 로 맞춤
m=re.findall(r'I:\s+(-?[\d.]+) LUFS',subprocess.run(['ffmpeg','-hide_banner','-nostats','-i','final_audio.wav','-af','ebur128','-f','null','-'],capture_output=True,text=True).stderr)
if m and abs(float(m[-1])+14)>0.5:
    g=-14-float(m[-1]); os.replace('final_audio.wav','final_audio_pre.wav')
    subprocess.run(['ffmpeg','-y','-v','error','-i','final_audio_pre.wav','-af',f'volume={g:.2f}dB,alimiter=limit=0.84:level=false','-ar','48000','final_audio.wav'],check=True)
    print('loudness fix',m[-1],'->',f'{g:+.2f}dB')
json.dump(dict(total=round(TOT,3),lines=lines),open('data/timeline.json','w'),indent=0)
print('total',round(TOT,1))
