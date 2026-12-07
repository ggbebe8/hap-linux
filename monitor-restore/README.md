# monitor-restore

우분투(GNOME/Wayland) 환경에서 USB-C 허브(DisplayPort MST)를 통해 다중 모니터를 사용할 때, 절전/최대절전 복귀 또는 재부팅 시 커넥터 이름(`DP-3`, `DP-5`, `DP-7` 등)이 동적으로 바뀌면서 `~/.config/monitors.xml` 매칭이 실패해 모니터 설정이 리셋되는 문제를 자동으로 복구하는 도구입니다.

## 동작 방식
- **하드웨어 고유 식별값 기반 매칭:** 커넥터 번호(`DP-x`)가 바뀌어도 모니터의 `Vendor / Product / Serial` 값으로 대상을 찾아 배치, 해상도, 주사율, 회전, 주모니터 설정을 적용합니다.
- **이벤트 기반 동작 (배터리/성능 영향 최소화):**
  - 부팅/로그인 시(`graphical-session.target`) 1회 점검
  - 절전/최대절전 복귀 시(`org.freedesktop.login1.Manager` `PrepareForSleep` 시그널) 최대 15초간 외장 모니터 2대가 모두 인식되길 기다린 뒤 복구
- **안전장치:**
  - 외장 모니터 2대(`OUT DVI`, `GSM LG FHD`)가 모두 연결되어 있을 때만 동작 (외부에서 노트북 단독 사용 시 간섭 없음)
  - 내장 디스플레이(`eDP-1`) 활성화 여부에 따라 3모니터 / 외장 2모니터 레이아웃 자동 구분
  - 이미 목표 설정과 일치하면 `gdctl`을 호출하지 않아 화면 깜빡임이 없음

## 설치 및 자동 등록
```bash
./install.sh
```
실행 시 `~/.local/bin/restore-monitors.py`와 `~/.config/systemd/user/restore-monitors.service`를 설치하고 `systemd --user` 서비스를 자동으로 등록·시작합니다.

## 제거
```bash
./uninstall.sh
```

## 유용한 명령어
- 수동으로 즉시 1회 복구: `~/.local/bin/restore-monitors.py --once`
- 서비스 상태 확인: `systemctl --user status restore-monitors.service`
- 로그 확인: `journalctl --user -u restore-monitors.service -n 30`

## 모니터 변경 시 수정 위치
`restore-monitors.py` 상단의 `TARGET_PRIMARY`, `TARGET_VERTICAL`, `TARGET_INTERNAL` 및 `MODE_*` 값을 현재 `gdctl show` 출력에 맞게 수정한 뒤 `./install.sh`를 다시 실행하세요.
