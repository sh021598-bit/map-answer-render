# r3d — 3D 클레이 지도 렌더러 (The Map Answer v3, 템플릿)

**새 영상 = `../videos/<id>.json` 하나 작성** (대본·지역·나라·카메라 샷·강조·배지·라벨·소품·효과음). 코드 수정 불필요.

| 파일 | 역할 |
|---|---|
| make.sh | `sh make.sh <영상설정.json> <작업폴더> [음성폴더]` → 작업폴더/out.mp4 |
| prep3d.py | 고도(AWS Terrain Tiles, float) · 나라 ID · 육지 마스크 → data/ |
| audio3d.py | 음성(폴더 or Kokoro) + BGM + 효과음 + 덕킹 + -14 LUFS, Whisper 단어 타이밍 반영. BGM = 설정 `bgm`(이름, `../audio/bgm/catalog.json` 10곡 · 없으면 `mood`), Kevin MacLeod CC BY — **설명란 출처 줄 필수**(precheck 가 찍음), 무거운 소재에 tone light 금지(precheck). 효과음 = `../audio/sfx/*.ogg`(BigSoundBank·Kenney CC0) — 소품 종류별 자동(PROP_SFX, 끄기 `prop_sfx:false`) + 설정 `sfx: [[장면, 초, 이름(, 길이)]]`. 목록 `../audio/CREDITS.md`. `tail` 끝 무음 |
| index.html | 장면·카메라·강조·자막/배지/라벨 오버레이 (`window.frame(t)`) |
| props.js | 소품 라이브러리: drive(자동차+궤적) · trace(윤곽 그리기) · qmark · houses · ship · crest(능선 빛) · army(행진·전투·후퇴) · clash(총구 섬광·연기) · flagswap · flags · sheep · pen(국경 긋기). 새 연출은 type 추가 |
| └ dateline `drape` | 선(dateline)을 지형 위 높이 `drape`(예 0.015)로 띄워 그림 — 산지에서 선이 땅에 묻히는 것 방지(015, 2026-11-30). 벽(커튼)이 어둡게 보이면 `h` 0.0005 로 끔 · 굵기는 `size` |
| cards.js | **지도 밖 장면** (결재함 101): 설정 `cards: [{type, scene, from, to, in, out, title, …}]` — `bars`(비교 막대 items [[이름,값,색]]·unit·step) · `stat`(큰 숫자 value·prefix·suffix·label·count) · `photo`(src = media/파일 또는 https URL, **credit 필수**, zoom). `video`(실사 영상 컷, 2026-11-12: src = Commons·NASA URL 또는 media/파일, start·x(가로 자르기 0~1)·**credit 필수 `Video: 작가 / 라이선스 (출처)`**, 화면 전체 9:16 자르기·원음 없음, 한 장 1.5~2.5초(`to` 로 끊기)·한 편 ≤3장 — precheck 가 봄, 진짜 촬영물만·AI 생성 영상·다른 장소 컷 금지). in/out = 전환 초(기본 0.3, 0 = 컷). 다 덮는 동안 3D 렌더 건너뜀. 예시 `../videos/gambia_cards_test.json` · 시험 `python3 test_video_card.py` |
| media.py | 카드 사진·영상 준비 — 사진은 media/ 복사 또는 URL 받기, 영상은 받아서 ffmpeg 로 start 부터 2.8초를 1080×1920·30fps JPG(`media/v_<이름>_<start×100>/`)로 자름 — 클립은 레포에 안 쌓고 렌더 때마다 받는다(렌더 Actions·make.sh 가 부름), credit 없으면 멈춤 |
| precheck.py | **렌더 전 점검** `python3 precheck.py ../videos/<id>.json [../voice/<NNN_id>]` — 길이 35~40초·0초 큰 글자·4초 안 전환·5초 안 첫 답. 음성 없이 = 대본 단계 추정(±2초), 음성 있으면 audio3d 와 같은 계산(실제 영상과 ±0.1초)· **낯선 고유명사 점검**: 대본의 대문자 단어가 `known_names.txt`(확인된 이름)·영어 사전·그 줄의 발음 철자(줄 3번째 값, TTS 가 읽는 글)에 없으면 ❌ — 새 이름은 3번째 값에 발음 철자를 쓰거나 이름을 뺀다 |
| render.js | `CHROME=<chromium 경로> node render.js out.mp4 30` / 정지컷 `node render.js x 30 1.5,14` |

음성: `../tts/` — Chatterbox(MIT)는 세션에서 HuggingFace 차단이라 GitHub Actions(`channel-tts.yml`)에서 생성.
`tts/job.json` 에 {configs, lines} 적고 `channel-tts-run` 브랜치로 푸시 → `channel-out` 브랜치에 wav + words.json(단어 타이밍) + check.txt(받아쓰기 대조).
준비(작업폴더): `npm i three@0.169.0 playwright @fontsource/archivo-black @fontsource/inter`, world50.json, models/(Kokoro, 폴백용).

긴 렌더(고급 룩 프레임당 ~7초): `node render.js frames 30 0 600 & node render.js frames 30 600` (중단돼도 다시 실행하면 이어서) →
`ffmpeg -framerate 30 -i frames/%05d.jpg -i final_audio.wav -c:v libx264 -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -shortest -movflags +faststart out.mp4`

## 채워진 도장·음성 없는 줄 (2026-12-24, 022 `videos/brazil_fill.json`)
- `"stamps":[{"scene","in":"brazil"(countries 키),"of":"Germany"(ADMIN),"n":24,"flag":"germany"|"#색","from":0.9,"dur":3.3,"first":true}]` — 한 나라를 실제 면적 그대로 다른 땅 위에 n개. `first` = 첫 도장은 0초부터. 소리는 자동(톡).
- 큰 글자 `"big":{"장면":["STAMPS:","GERMANYS","BRAZIL ="]}` — 찍힌 수를 셈(그전엔 「?」), 셋째 칸은 윗줄.
- 음성 없는 줄 `["장면","",5.3]` (초). 영상 전체가 무음이면 TTS 를 건너뛰고 job 의 voice 는 `voice/silent`.
- `"zoom0":1.45` — 0.0초 카메라 거리 배수(기본 2.3).

## 여러 지역 한 편에 (2026-12-28, 023 `videos/surprisingly_close.json`)
- `"regions":[{"scenes":["hook","hook2"],"region":{…}}, …]` — 멀리 떨어진 곳을 한 편에. 모든 장면이 어느 한 묶음에 들어가야 하고, 나라 색은 그 장면 `tint` 에 있는 것만. 지역이 바뀌면 컷, 같은 지역 안에서는 카메라가 날아간다. 이때 맨 위 `region` 은 안 쓴다.
- `regions` 편에서는 `COUNT:` 가 세기 시작(숨은 drive 의 `from`) 전엔 「?」, 윗줄이 앞 장면과 같으면 큰 글자가 다시 튀지 않는다.
- `endcard` 를 빼면 구독 카드 없음 (E22) · `"label_px":54` 라벨 크기(기본 40) · `"shade_b":0.25` 자막 띠용 아래 어둠 농도(말 없는 편).
- 두 나라 최단 거리는 고도 타일로 잰다(출처 값이 갈릴 때) — 라벨은 화면 y 300~1300px 안에만 그려진다.

## 큰 나라 안에 서로 다른 나라 넣기 (2026-12-31, 024 `videos/australia_fit.json`)
- `"stamps":[{"scene","in":"australia","c":[경도,위도],"list":[{"of":"Germany","flag":"germany","at":[동 km,북 km],"name":"표시 이름"}…],"from","dur","pow","first":true}]` — 나라마다 1개씩 실제 크기로. 자리는 `pack_stamps.py` 가 찾고, prep3d 가 면적·겹침·땅 밖 km2 를 찍는다(0 에 가까워야 함). 큰 글자 밑에 방금 들어간 나라 이름이 저절로 뜬다.
- `"big_px":210` 숫자 크기 · `"label_y1":1500` 라벨 아래 한계(말 없는 편만) · 라벨 6번째 값 = 그 라벨 글자 크기. 새 국기: spain·hungary·bulgaria·ghana·italy·romania·ireland·sweden.
- 세계 배경 그림이 다 온 뒤에 첫 프레임을 그린다(그전엔 첫 컷 위쪽이 검게 나올 수 있었다).
