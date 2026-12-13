# 검증 기록

## 2026-09-19 좌표 회귀 수정

파일 탐색기의 표시 좌표는 WINDOW 기준인데 클릭만 SCREEN 절대값을 사용하던 불일치를 제거했다.
VSCode 비최대화 창에서 접근성 루트 952×602와 보이는 창 920×560의 차이가 클라이언트 그림자 영역임을 실제 값과 화면으로 확인했다.
접근성 루트 크기와 일치하는 Shell 버퍼 영역을 선택하며, 힌트와 클릭은 같은 변환 함수를 사용한다.

- `./test.sh`: Python 테스트 15개, 실제 확장 좌표 변환 함수의 GJS 회귀 검사, 문법·스키마·스테이징 설치 통과.
- `HAP_TEST_CODE=1 ./integration.sh`: 종료 코드 0. 기존 GTK 버튼 실행·취소·힌트 입력 테스트 통과.
- Nautilus: 이웃 폴더 두 개를 둔 상태에서 지정한 폴더만 열리는지 확인했고, 클릭 포인터가 힌트 중심에 도달하는지 검사했다.
- VSCode: 격리된 프로필에서 창을 비최대화하고 이동·크기 변경 후 `Toggle Panel` 힌트 키를 입력했다. 클릭 위치가 표시 위치와 일치하고, 실제 Output 탭이 SHOWING 상태가 되는 것까지 확인했다.

실제 사용자 설치본은 변경하지 않았다. 적용은 `./install.sh` 실행 후 로그아웃·재로그인으로 한다.
추가 모니터와 fractional scaling은 별도 수동 검증 범위다.

## 초기 검증

2026-09-18, Ubuntu 26.04.1 / GNOME Shell 50.1 / GJS 1.88.0 / Python 3.14.4에서 실행했다.
실제 사용자 데이터 디렉터리에 설치하지 않고 현재 프로젝트의 `.build/`에 복사본을 만들었다.

## 자동 테스트 결과

`./test.sh`: 종료 코드 0.

- Python 단위 테스트 **10개 통과**: 힌트의 유일성·접두사 충돌, 좌표 clipping, 모호한 창 거부, Action 우선순위, 취소·위치 변경·요소 교체 시 실행 차단, Action 실패 처리.
- Python 컴파일, GJS 모듈 파싱, Bash 문법, GSettings strict 스키마 검사 통과.
- `install.sh --stage`로 Python 서비스·확장·D-Bus activation 파일 설치본 생성 성공.

`./integration.sh`: 종료 코드 0. GPU 없이 소프트웨어 렌더러를 쓰는 별도 GNOME 50.1 Wayland compositor와 GTK4 테스트 앱을 사용했다.

```text
PASS: real GTK4 Wayland scan (9 hints), disabled filtering, AT-SPI Action
PASS: replay rejected
PASS: cancellation rejected subsequent activation
PASS: real GNOME global shortcut, modal overlay (9 labels)
PASS: real Escape releases overlay and keyboard grab without action
PASS: prefix filtering and Backspace restores hints
PASS: real hint key -> overlay cleanup -> AT-SPI Action -> GTK clicked signal
```

컨트롤러를 미리 수동 시작하지 않아 D-Bus 자동 시작도 실제로 검증했다.
키 입력은 테스트 전용 확장 드라이버가 **격리된 compositor**에 만든 가상 키보드에서 발생시켰다.
Action 성공값만 검사한 것이 아니라 테스트 GTK 버튼의 `clicked` 핸들러가 만든 파일까지 확인했다.

## 실행 중 발견하고 수정한 문제

1. `Super+Shift+Space`가 GNOME 입력 소스 역방향 전환과 충돌하여 `Super+Shift+F`로 변경했다.
2. GNOME 50에서 삭제된 `addChrome`의 `affectsInputRegion` 옵션을 제거했다.
3. GNOME 50의 `Clutter.Grab`에는 `get_seat_state()`가 없어 `is_revoked()`로 변경했다.
4. GJS의 `Reflect.parse` 모듈 옵션은 `sourceType`이 아닌 `target`이므로 문법 검사기를 수정했다.
5. 테스트 샌드박스에서 기본 D-Bus의 AppArmor 정책 조회가 실패하여 테스트 전용 버스 설정을 사용했다. 시스템 정책은 변경하지 않았다.
6. 자동 시작 프로세스에 테스트 접근성 버스 환경이 전달되지 않아 `dbus-update-activation-environment`로 격리 세션에만 환경을 전달했다.

## 남아 있는 검증 범위

실제 로그인 세션의 수동 조작, 여러 앱·툴킷, 멀티 모니터·fractional scaling, 서버 측 창 장식, 화면 잠금은 별도 수동 확인 대상이다.
AT-SPI 접근성 트리 자체를 노출하지 않는 앱에는 자동 힌트를 제공할 수 없다. 모든 앱에서 동작한다고 보장하지 않는다.
격리된 Shell에는 PipeWire·Polkit·일부 portal이 없어 주변 서비스 경고가 발생하며, compositor 종료 시 Wayland 연결 종료 로그가 남는다.
이 경고와 구분하여 위 자동 테스트의 종료 코드와 GTK Action 결과를 확인했다.

## Chromium 분수 배율 좌표 보정

- 실제 사용자 세션을 읽기 전용으로 조사: 창 루트 1152×736, 웹 문서 1920×1082로 네이티브 UI와 웹 문서의 단위가 다름을 확인했다. 수정된 스캔은 네이티브 15개 요소를 1배, 웹 59개 요소를 1.6667배로 구분했다. 사용자 창에서 클릭이나 설정 변경은 수행하지 않았다.
- 로컬 검사 `./test.sh`: Python 테스트 18개, 공유 GJS 좌표 변환, 문법·스키마·스테이징 설치 통과.
- `HAP_TEST_CHROMIUM=1 ./integration.sh`: GTK4 실제 Action, Nautilus 실제 폴더 열기, Chromium 별도 프로필의 로컬 테스트 페이지 통과.
- Chromium 배율 1: 힌트 중심 (825.5, 458.5), 실제 버튼 색상 영역 중심 (825.0, 459.0).
- Chromium 배율 1.6667: 힌트 중심 (874.5, 505.0), 실제 버튼 색상 영역 중심 (874.0, 504.5). 두 경우 모두 힌트 선택으로 버튼의 페이지 제목 변경을 확인했다.
- 시작 직후 Chromium이 접근성 노드를 교체할 수 있어 테스트는 UI 변경 거부 후 새 스캔으로 한 번 재시도할 수 있다. 이전 Target을 재사용하지 않는다.
- Obsidian 실기기 검증과 모든 다중 모니터 배율 조합은 별도 확인이 필요하다.

## 탐색 속도 개선

- 앱의 Collection 조회로 SHOWING·VISIBLE·SENSITIVE 요소를 일괄 취득하고, 부모를 중복 없이 복원한다. 지원하지 않는 앱과 잘못된/교체된 접근성 트리는 DFS로 복귀한다. 화면 밖 요소의 Action·이름 RPC를 생략하고 표준 역할 번호를 재사용한다.
- 최종 코드의 읽기 전용 Chromium 비교 측정(3회씩 교대): DFS 1052.3 / 1448.7 / 987.5ms, Collection 481.2 / 416.7 / 339.7ms. 중앙값 1052.3→416.7ms로 약 60% 감소(2.53배). 이름·좌표·클릭 방식·배율이 같은 76개 대상을 확인했다. 이는 해당 페이지의 백엔드 탐색 측정이며 모든 앱·페이지의 응답 시간을 보장하지 않는다.
- `./test.sh`: Python 29개, GJS 구문·좌표, 스키마·스테이징 설치 통과. 일괄 조회와 DFS의 결과 일치, 화면 밖 RPC 생략, 원격 역할 이름 조회 감소, 매 호출의 새 조회, 취소, 잘못된 부모 관계, 노드 교체 시 안전한 재탐색을 포함한다.
- `HAP_DEBUG=1 HAP_TEST_CODE=1 HAP_TEST_CHROMIUM=1 ./integration.sh` 통과. GTK4, Nautilus 폴더 열기, VSCode 실제 패널 열기, Chromium 100%·166.7%에서 실제 버튼과 힌트의 위치 및 선택을 확인했다.
- VSCode 최초 실행 도중 접근성 트리와 창 배치가 교체되는 상황이 있어 통합 테스트는 workbench 초기화를 기다리고 새 스냅샷으로 재시도한다. 프로덕션의 UI 변경 시 실행 거부는 완화하지 않았다.
- 로그인 시 Ping으로 컨트롤러만 미리 시작한다. 첫 단축키에서 프로세스 활성화를 기다리지 않고, 유휴 상태에서 접근성 트리를 지속 탐색하지 않는다.
