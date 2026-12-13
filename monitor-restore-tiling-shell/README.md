# monitor-restore-tiling-shell

GNOME Tiling Shell의 모니터별·작업공간별 프리셋 선택을 기억하고 로그인, 모니터 재연결, 절전·최대절전 복귀 후 복원합니다. `monitor-restore`와 독립적으로 설치하며 함께 사용할 수 있습니다.

## 설치

GNOME 세션에서 일반 사용자로 실행합니다. Python 3, PyGObject(`python3-gi`), systemd 사용자 서비스 및 Tiling Shell이 필요합니다. Tiling Shell 18.0에서 확인했습니다.

```bash
./install.sh
```

현재 활성 모니터의 선택을 처음 저장합니다. 이후 Tiling Shell 메뉴에서 선택을 바꾸면 자동으로 기억합니다. 로그인·화면 구성 변경 직후 약 12초는 초기화 방지를 위한 복원 구간이므로, 이 구간이 지난 뒤 프리셋을 변경하세요.

확장 스키마가 없으면 설치를 건너뜁니다. 설치 후 확장이 제거되면 다음 실행에서 정상 종료하고, 비활성화되어 있으면 설정 변경을 건너뜁니다. 확장을 다시 설치했다면 설치 스크립트를 다시 실행하세요.

## 동작 및 전원 영향

- 모니터의 vendor/product/serial 조합으로 기억하므로 DP 포트 번호가 바뀌어도 매칭합니다. 동일 식별값을 가진 모니터끼리는 구분할 수 없습니다. 복제 화면은 하나의 논리 모니터로 취급합니다.
- 설정 변경, 모니터 변경, 확장 상태 변경 및 logind의 절전 복귀 신호를 수신합니다. 주기적 폴링, 절전 방지, 깨우기 타이머를 사용하지 않습니다. 대기 프로세스의 소량 메모리는 사용합니다.
- 전원·배터리·절전 정책, 해상도·배율·화면 배치, 기존 모니터 복원 스크립트를 변경하지 않습니다. Tiling Shell의 `selected-layouts`와 자체 저장 파일만 갱신합니다.
- 연결이 끊긴 모니터의 기록은 유지하고, 삭제된 프리셋은 복원하지 않습니다. 작업공간 번호별로 기억하며 새 작업공간에는 마지막 기록을 사용합니다.

## 상태와 저장 위치

```bash
systemctl --user status tilingshell-monitor-presets.service
journalctl --user -u tilingshell-monitor-presets.service -n 30
```

설치 파일은 `~/.local/bin/tilingshell-monitor-presets.py`, `~/.config/systemd/user/tilingshell-monitor-presets.service`입니다. 기존에 별도로 설치한 동일 서비스가 있으면 교체하므로 중복 실행되지 않습니다.

선택 기록은 `${XDG_STATE_HOME:-~/.local/state}/tilingshell-monitor-presets/presets.json`에 저장합니다. 다른 컴퓨터에서 설치하면 해당 컴퓨터의 현재 선택부터 저장합니다.

## 제거

```bash
./uninstall.sh
```

서비스와 실행 파일만 제거하고 선택 기록 및 Tiling Shell 설정은 유지합니다. 기록을 초기화하려면 서비스를 정지한 상태에서 `presets.json`을 삭제한 뒤 다시 시작하세요.

## 검증 범위

모니터 순서 변경·연결 해제·작업공간 처리·삭제된 프리셋 처리와 실제 GSettings 복원을 확인했습니다. 실제 재부팅·절전·최대절전 사이클 검증은 별도로 필요합니다.
