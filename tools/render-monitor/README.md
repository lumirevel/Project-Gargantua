# 블랙홀 렌더 모니터

런처가 렌더 명령을 실행하고, 별도 프로세스인 수집기가 stdout, stderr, 파이프라인 단계와 종료 결과를 NestJS로 전송합니다. 대시보드 카드는 서버에서 진행 상태를 받아 갱신하며 상세 로그는 1초마다 확인합니다.

## 실행

저장소 루트에서 다음 명령으로 API와 대시보드를 시작합니다. 사용 환경은 macOS, Node.js 22.12 이상, Python 3.10 이상입니다. 처음 한 번은 `npm --prefix tools/render-monitor ci`로 의존성을 설치합니다. `start`는 TypeScript를 컴파일한 뒤 서버를 켭니다.

```sh
npm --prefix tools/render-monitor start
```

[로컬 대시보드](http://127.0.0.1:3737/)를 열어 둡니다. 서버가 켜져 있는 동안 GUI에서 시작한 렌더와 `run_pipeline.sh`로 시작한 렌더는 자동으로 나옵니다.

## 항상 켜 두기

`service.sh`는 서버를 macOS 서비스로 등록합니다. 로그인할 때 자동으로 켜지고, 꺼지면 다시 켜집니다. 직접 켠 서버가 있으면 먼저 끄세요.

```sh
tools/render-monitor/service.sh install
```

`status`는 상태를 보여 주고, `uninstall`은 서비스를 끄고 등록을 지웁니다(실행 기록은 남습니다). 서비스는 `~/Library/Application Support/Blackhole Render Monitor Server`에 복사한 파일로 실행되므로, 서버나 화면 코드를 고친 뒤에는 `install`을 다시 실행해야 반영됩니다. 서버 로그는 `~/Library/Logs/blackhole-render-monitor.log`에 있습니다.

## 휴대폰에서 보기

서버는 이 Mac에서만 접속을 받고 로그인 기능이 없으므로 인터넷에 직접 공개하지 마세요. Mac과 휴대폰에 [Tailscale](https://tailscale.com)을 설치하고 같은 계정으로 로그인한 뒤, 내 기기에서만 열리는 주소를 만듭니다.

```sh
/Applications/Tailscale.app/Contents/MacOS/Tailscale serve --bg --http=80 3737
```

끄려면 같은 명령에서 `--bg --http=80 3737`을 `--http=80 off`로 바꿉니다. 기기 사이의 통신은 Tailscale이 암호화합니다.

## 자동 연결

`run_pipeline.sh`와 GUI가 쓰는 `run_scene.sh`는 시작할 때 서버(3737 포트)가 켜져 있는지 봅니다. 켜져 있으면 `attach.py`를 거쳐 다시 시작하고, 꺼져 있으면 평소처럼 실행됩니다.

- 터미널·GUI에 나오는 출력, 중지(Ctrl-C, Stop), 종료 코드는 모니터 없이 실행할 때와 같습니다. 모니터 쪽 준비가 실패하면 렌더를 바로 실행합니다.
- 결과 파일은 명령의 옵션에서 찾습니다. 번호가 붙은 프레임처럼 알 수 없으면 종료 코드만으로 완료를 판정합니다.
- GUI 미리보기, `--help`, 명령만 출력하는 실행은 나오지 않습니다.
- 렌더 도중에 서버를 켜면 그 렌더는 나오지 않습니다. 다음 렌더부터 나옵니다.
- `BH_RENDER_MONITOR=0`이면 연결하지 않습니다. 포트를 바꿨다면 `BH_RENDER_MONITOR_PORT`에 같은 값을 씁니다.

렌더러 파일(`Blackhole`)을 직접 실행하거나, 여러 렌더를 한 작업으로 묶거나, 다른 명령을 기록하려면 아래처럼 `launch.py`를 씁니다.

## 직접 실행

다른 터미널에서 저장소 루트를 기준으로 런처를 실행합니다. 아래 예시는 모의 명령으로 작은 PPM 파일을 만듭니다.

```sh
demo_dir="$(mktemp -d /private/tmp/blackhole-monitor-demo.XXXXXX)"
python3 tools/render-monitor/launch.py --cwd "$demo_dir" \
  --name "모의 렌더" --kind mock --artifact "$demo_dir/demo.ppm" -- \
python3 -u -c 'from pathlib import Path; import sys, time; print("== Stage 1/1 - Swift =="); print("ETA_PROGRESS 1 8 swift_trace tile=1/4", file=sys.stderr); time.sleep(3); print("ETA_PROGRESS 4 8 swift_trace tile=4/4", file=sys.stderr); print("ETA_PROGRESS 6 8 gpu_compose tile=2/4", file=sys.stderr); time.sleep(3); print("ETA_PROGRESS 8 8 gpu_compose tile=4/4", file=sys.stderr); Path("demo.ppm").write_text("P3\n1 1\n255\n255 180 100\n"); print("== Outputs ==")'
```

실제 렌더를 모니터링할 때는 `--cwd`에 사용할 체크아웃을 지정하고, 평소 실행하던 명령을 `--` 뒤에 넣습니다. 아래 템플릿에서 출력 경로와 렌더 옵션을 작업에 맞게 지정합니다.

```sh
BH_ETA_MODE=runtime-linear BH_ETA_RELAY=always \
  python3 tools/render-monitor/launch.py --cwd "$renderer_checkout" \
  --name "Blackhole render" --eta-tty --artifact "$output" -- \
  ./run_pipeline.sh --output "$output"
```

> 실제 렌더 명령은 새 실행을 시작합니다. `$output`은 사용자가 선택한 새 절대 경로를 권장합니다. 여러 결과 파일이 필요하면 `--artifact`를 반복합니다. `--artifact`의 상대 경로는 `--cwd` 기준입니다. 다른 포트를 쓰려면 API의 `PORT`와 런처의 `--port`를 같은 값으로 설정합니다.

끝난 렌더는 모두 **실행 기록** 한 곳에 카드로 나오며, 걸린 시간과 (영상이면) 프레임 수가 함께 표시됩니다. 모니터를 시험하는 가짜 렌더(`--kind mock`)는 숨겨져 있고 **시험 실행 보기**로 볼 수 있습니다. 이름이나 명령으로 유형을 자동 분류하며, 런처에 `--kind render` 또는 `--kind mock`으로 직접 지정할 수 있습니다.

영상을 렌더하면 실행 중인 패널에 방금 끝난 프레임이 나오고(2초에 한 번 이하), 끝난 뒤에는 카드에서 바로 재생할 수 있습니다. 프레임이 이미지 파일로 저장되는 렌더에서만 새 프레임으로 바뀌며, `--video-out`은 끝날 때까지 첫 프레임을 보여 줍니다. 재생용 영상은 원본을 읽어 폭 1280픽셀 이하의 H.264로 따로 만든 것이고 원본은 그대로입니다. HDR10은 밝은 부분을 눌러 SDR로 바꿉니다. 512 KiB가 넘는 이미지도 줄여서 보여 줍니다. 변환은 `media.py`가 `ffmpeg`로 가장 낮은 우선순위로 하며, 렌더가 끝난 뒤 별도 프로세스에서 만들므로 렌더는 기다리지 않습니다. `ffmpeg`가 없으면 이 기능만 빠집니다(위치는 `BH_FFMPEG`로 지정). 지난 실행의 영상을 다시 만들려면 `python3 tools/render-monitor/media.py <실행 폴더> 3737`을 실행합니다.

실행 로그의 **한국어 설명**은 자주 나오는 렌더 문구를 브라우저에서 풀이합니다. 경로와 카운터는 유지하며, 풀이가 없는 줄은 원문 그대로 표시합니다. **원문**을 선택하면 전체 원본 로그를 볼 수 있습니다.

## 구조

```
launch.py ──실행──> 렌더러 ──stdout·stderr──> runs/<id>/*.log ──┐
    │                  └──이벤트(막히지 않는 파이프)────────────┤
    ├──실행·재시작──> collector.py <────────────────────────────┘
    └──exit.json──>        └──HTTP──> NestJS 서버 ──SSE──> 대시보드
```

서버(`src/`)는 NestJS 모듈로 나뉩니다. 컴파일 결과는 `dist/`에 생깁니다.

| 폴더 | 역할 |
|---|---|
| `runs/` | 실행 API, 받은 상태 검사(파이프), 렌더 조건 읽기, 변경 순서 처리 |
| `jobs/` | 작업 API, 여러 실행의 프레임·남은 시간 합산 |
| `machine/` | Mac 전체의 GPU 사용률과 메모리 |
| `events/` | 열려 있는 대시보드로 변경 전달(SSE) |
| `storage/` | 실행과 작업을 메모리와 JSON 파일에, 프레임과 영상을 파일로 보관 |

모니터의 장애는 렌더링에 영향을 주지 않습니다. 렌더러는 로그를 파일에 쓰므로 수집기를 기다리지 않습니다.

- **수집기 종료:** 런처가 최대 3번 다시 시작하고, 새 수집기는 로그를 처음부터 읽어 상태를 복구합니다.
- **수집기 멈춤:** 렌더링은 계속되고 카드는 연결 끊김으로 표시됩니다. 렌더링이 끝나고 10초 안에 보고가 없으면 런처가 수집기를 교체해 최종 상태를 보냅니다.
- **API 중단:** 런처의 종료 코드는 렌더 결과만 따릅니다. 최종 상태를 보내지 못하면 다시 보내는 명령(`collector.py <실행 폴더>`)을 출력합니다.
- **런처 강제 종료:** 렌더링은 계속되고, 수집기는 렌더러가 끝난 뒤 종료 코드를 알 수 없는 실패로 보고합니다.
- **예외:** `--eta-tty`는 가상 터미널을 런처가 중계하므로, 이 옵션을 쓴 렌더는 런처가 강제 종료되면 stderr 쓰기에 실패할 수 있습니다. 수집기와 API의 장애에는 영향받지 않습니다.

## 렌더 조건

모든 카드에 크기, 블랙홀, 원반, 룩, 노출, 카메라가 같은 순서로 나옵니다. 값은 렌더러가 실제로 쓰는 것을 [이벤트](EVENTS.md)(`run.conditions`)로 받으므로 기본값도 들어 있고, 자동 노출이면 카메라가 잰 노출에 맞는 ND 값도 나옵니다. 조리개·셔터·ISO가 이미지에 쓰이지 않는 룩은 `사용 안 함`, 알 수 없는 값은 `—`로 표시합니다. 렌더러가 시작하기 전이나 이 이벤트를 보내지 않는 렌더러(예전 기록 포함)는 `Blackhole`, `run_pipeline.sh`, `run_scene.sh` 뒤에 적힌 옵션에서 읽습니다. 여러 렌더를 차례로 돌리는 스크립트처럼 둘 다 없으면 조건이 나오지 않습니다.

## 작업

영상처럼 여러 번 나눠 렌더하는 결과물은 같은 작업 ID로 묶습니다. 서버가 끝난 프레임을 합치고, 겹치는 구간은 재시도로 표시합니다.

```sh
python3 tools/render-monitor/launch.py --job thickdisk-10s --job-name "두꺼운 원반 10초" --job-frames 300 …
```

| 주소 | 내용 |
|---|---|
| `GET /api/jobs` | 작업 목록: 상태, 끝난 프레임, 프레임당 시간, 남은 시간, 현재 묶음 |
| `GET /api/jobs/<ID>` | 위 내용과 실행별 기록 |
| `GET /api/runs/events` | 실시간 스트림(SSE): `runs`, `run`, `jobs`, `job`, `machine` |

작업은 최근 100개까지 따로 저장하므로, 오래된 실행 카드가 지워져도 진행률은 유지됩니다. 여러 번 나눠 렌더한 작업은 각 카드에 전체 진행률도 나옵니다.

대시보드 맨 위 **지금 실행 중**에는 실행 중인 렌더가 큰 패널로 나오고, 없으면 실행 중인 것 없음으로 표시됩니다. 여러 프레임을 만드는 작업은 전체 진행률, 남은 시간, 프레임당 시간 그래프를, 한 장짜리 렌더는 현재 단계의 진행률을 보여 주며, 둘 다 단계 목록이 함께 나옵니다. 여러 개면 먼저 시작한 순서로 놓이고 좌우로 넘겨 봅니다. 실행 중인 렌더는 아래 실행 기록에 겹쳐 나오지 않으며, 끝나면 기록으로 내려갑니다. 카드나 패널을 누르면 그 자리에서 펼쳐져 조건, 단계, 결과 파일, 로그를 보여 줍니다. 수집기 연결이 1분 넘게 끊긴 실행도 기록으로 내려갑니다.

제목 줄의 GPU 사용률과 메모리는 Mac 전체의 값이고, 패널의 GPU 값은 그 렌더의 프로세스가 쓴 GPU 시간의 비율입니다. 둘 다 `ioreg`로 2초마다 읽은 최근 10초 평균입니다. Mac 전체의 값은 서버가 읽으므로 렌더가 없어도 나오며, 대시보드가 열려 있을 때만 잽니다. 관리자 권한은 필요 없습니다. 화면을 그리는 macOS도 GPU를 쓰므로 렌더별 값의 합은 전체와 다를 수 있습니다.

프레임 수와 남은 시간은 렌더러가 보내는 [이벤트](EVENTS.md)로 채워집니다. 렌더러를 직접 실행하거나 `run_pipeline.sh`로 실행해도 됩니다.

## 이벤트 통로

이벤트 통로는 환경 변수 `BH_RENDER_EVENT_FD`의 파일 번호로 전달됩니다. 한 줄에 JSON 하나(512바이트 이하)를 한 번의 `write`로 씁니다. 통로가 가득 차거나 읽는 쪽이 없으면 `write`가 바로 오류를 반환하므로 이벤트를 버리면 됩니다. `sequence`가 건너뛴 수는 누락으로 집계합니다. 형식은 [EVENTS.md](EVENTS.md)에 있습니다. 렌더러 쪽 코드는 `Blackhole/Sources/Render/Support/RenderEvents.swift`이며, 이 환경 변수가 없으면 아무 일도 하지 않습니다. 완료와 실패는 이 통로가 아니라 런처가 저장하는 `exit.json`으로 전달됩니다.

실행 폴더는 상태 저장 위치의 `runs/`에 있으며, 전체 로그를 포함해 끝난 실행을 최근 50개까지 보관합니다.

## 상태 판정

- **완료**는 프로세스 종료가 확인되고 종료 코드가 0이며, 지정한 모든 결과가 비어 있지 않은 일반 파일이고 실행 전과 비교해 생성되거나 변경된 경우입니다. 검사는 파일 메타데이터를 사용합니다. 이미지·영상 디코딩이나 렌더 품질 검증은 기존 파이프라인의 검증 옵션을 사용합니다.
- **실패**는 시작 오류, 0이 아닌 종료 코드, 시그널 종료 또는 결과 파일 검사 실패입니다. 결과가 생긴 뒤 명령이 실패하면 화면에 파일 검사 결과와 실패 상태가 같이 표시됩니다.
- 검증된 결과 중 첫 번째 소형 PNG(최대 512 KiB)는 완료 카드와 상세 화면에 표시됩니다. 카드의 썸네일을 누르면 확대 이미지가 열립니다. 수집기가 이미지 바이트를 보내며 API는 결과 경로로 로컬 파일을 열지 않습니다.
- `== Build ==`, `== Preprocess - … ==`, `== Stage … ==`, `== Outputs ==` 헤더에서 단계가 갱신됩니다. 다음 단계로 넘어가면 앞 단계가 완료로 바뀝니다. `Build`의 건너뜀은 로그에서 확인합니다. 다른 형식의 명령도 종료 판정과 로그 수집을 사용할 수 있습니다.
- 모든 카드에 준비, 광선 추적, 정밀 계산, 합성, 결과 확인의 다섯 단계가 처음부터 끝까지 나옵니다. 영상은 묶음마다 단계를 되풀이하므로 지금 계산 중인 묶음의 상태를 보여 줍니다. 쓰지 않는 단계는 건너뜀으로 표시합니다. Swift의 누적 작업 수는 여러 단계를 가로지르므로, 단계별 진행률에는 해당 단계의 타일 카운터를 사용합니다. Python 합성에는 합성 자체의 작업 카운터를 사용합니다. 단계가 끝나면 마지막으로 관측된 진행률이 남습니다.
- `pipeline_eta.py`는 `ETA_PROGRESS`를 내부에서 소비하며, `--relay-output always`에서도 이 신호를 재출력하지 않습니다. 실시간 `[eta]` 상태줄은 **stderr가 TTY일 때**만 나오므로 `--eta-tty`는 런처의 stderr 캡처에만 가상 터미널을 연결합니다. `BH_ETA_RELAY=always`는 일반 자식 로그도 전달합니다.
- TTY 상태줄의 양수 진행률과 해당 단계의 ETA를 사용합니다. 카운터가 오기 전의 예측값, 일반 파이프에서의 ETA, 이미 끝난 단계의 ETA는 표시하지 않습니다. ETA는 새 상태줄이 5초 이상 없으면 가려집니다. 이 체크아웃의 `ml-lite` TTY 경로에는 미정의 변수 `state_elapsed`가 있어 예제는 `runtime-linear`를 사용합니다.

API는 루프백에 바인딩하며 최근 실행 최대 50개와 실행별 로그 150줄, 검증된 PNG 미리보기를 `~/Library/Application Support/Blackhole Render Monitor/`에 저장합니다. 서버가 재시작되면 저장된 카드와 미리보기를 다시 불러옵니다. `RENDER_MONITOR_STATE_DIR`로 저장 위치를 바꿀 수 있습니다. 살아 있는 수집기는 계속 진행 상황을 전송하며, 연결이 끊긴 카드는 마지막 상태를 표시합니다. 런처는 자신이 시작한 명령을 추적합니다.

## 확인한 렌더러 경로

- 기준 체크아웃은 `wip/2026-07-snapshot`의 `8408d53`입니다. 로컬에 저장된 `origin/wip/2026-07-snapshot`과 같았습니다. `main`의 로컬 추적 ref는 `f69ecf7`이고, 날짜가 더 늦은 `4e11101`은 `.claude/worktrees/assaa-sweep`의 실험 브랜치입니다. 별도의 GUI 영상 작업 `3f339e8`과 Metal 모듈화 `c57b2d1`도 다른 worktree에 있습니다.
- Release 제품 세 곳의 실행 파일과 metallib는 각각 자신의 매니페스트와 일치했습니다. 현재 체크아웃의 `.DerivedData` 제품과 `~/bh_toolchain/dd_asc` 제품은 조사 시점의 세 체크아웃(기준, `assaa-sweep`, `gui-scene`) 중 어느 것과도 소스 입력 해시가 일치하지 않았습니다. `~/bh_toolchain/dd_realspeed` 제품의 소스 입력은 `gui-scene`과 일치했습니다. 빌드 시각만으로 최신 실행 파일을 정할 수 없습니다.
- 루트 `run_pipeline.sh`는 `Blackhole/run_pipeline.sh`에 위임합니다. 내부 래퍼는 선택적 전처리와 Xcode 빌드 또는 캐시 검사, Swift/Metal 렌더, 선택적 Python 합성·검증·후처리, 최종 출력 순으로 진행합니다. 기본은 GPU 합성입니다. `--no-build`일 때는 기존 래퍼가 실행 파일, 인접 `default.metallib`, 제품 매니페스트의 호환성과 최신성을 검사합니다. 모니터는 지정된 체크아웃과 명령을 기록하며 복사본이나 바이너리를 고르지 않습니다.

## 테스트

```sh
npm --prefix tools/render-monitor test
```

테스트는 먼저 TypeScript를 컴파일합니다. 모의 프로세스로 실행 중·완료·실패, 결과 파일 누락·빈 파일·이전 파일, 비정상 종료 코드, 시그널, 그리고 실제 `pipeline_eta.py`의 TTY/파이프 차이를 확인합니다. `tests/test_isolation.py`는 수집기, 런처, API를 각각 종료하거나 멈춘 상태에서 모의 렌더러가 끝까지 실행되는지 확인합니다. `tests/test_attach.py`는 자동 연결된 렌더의 출력, 순서, 터미널, 중지, 종료 코드가 직접 실행과 같은지, 모니터가 없거나 고장 나도 실행되는지 확인합니다. `tests/test_renderer_events.py`는 렌더러의 이벤트 코드만 컴파일해 형식, 전송 간격, 통로가 막히거나 닫힌 경우를 확인합니다(`swiftc` 필요). `tests/test_pipeline_events.py`는 이벤트 통로가 `pipeline_eta.py`를 거쳐 렌더러에 전달되는지 확인합니다. 실제 렌더를 실행하지 않습니다.
