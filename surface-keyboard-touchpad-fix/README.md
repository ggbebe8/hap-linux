# Surface Go Type Cover Touchpad Fix (Ubuntu GNOME)

Surface Go (linux-surface 커널 / Ubuntu GNOME Wayland) 환경에서 **타입 커버(`045e:09b5`) 키보드는 정상 작동하는데 터치패드만 간헐적으로 먹통이 되는 현상**을 소프트웨어적으로 복구·자동화하는 유틸리티입니다.

## 원인

1. **부팅/사용 중 먹통 (`usbhid` / `hid-multitouch`)**
   타입 커버는 키보드(`1.0`, `hid-generic`)와 터치패드(`1.3`, `hid-multitouch`)가 서로 다른 USB HID 인터페이스를 사용합니다. 초기화 핸드셰이크나 포고핀 미세 흔들림으로 터치패드 인터페이스만 멈추면 키보드는 멀쩡한데 터치패드만 반응하지 않습니다.
2. **절전/최대절전 복귀 후 먹통 (`intel-hid` `SW_TABLET_MODE`)**
   절전·최대절전(S4) 복귀 시 `Intel HID switches`(`INT33D5:00`)의 `SW_TABLET_MODE`가 `True`로 고정되면, GNOME/`libinput`이 태블릿 모드로 오인해 터치패드 입력만 차단합니다.

`reset-touchpad.sh`는 `INT33D5:00`(`intel-hid`)과 `045e:09b5:1.3`(`usbhid`)을 순서대로 `unbind` → `bind`하여 키보드 덮개를 물리적으로 뺐다 꽂지 않고도 터치패드를 복구합니다.

## 구성 파일

- `reset-touchpad.sh`: 수동 드라이버 리셋 스크립트 (`--if-attached` 옵션 시 키보드 미연결 상태에서 조용히 `exit 0`)
- `install.sh`: 시스템 설치 스크립트
  - `/usr/local/bin/surface-keyboard-touchpad-reset` 설치
  - `/etc/systemd/system/surface-keyboard-touchpad-reset.service` 등록 (부팅 시 키보드가 연결된 경우에만 자동 실행)
  - `/usr/lib/systemd/system-sleep/surface-keyboard-touchpad-reset` 등록 (절전/최대절전 복귀 시 키보드가 연결된 경우에만 자동 실행)
  - `/etc/sudoers.d/surface-keyboard-touchpad-reset` 등록 (`sudo` 그룹 사용자의 비밀번호 없는 실행 허용 — GNOME 단축키 연결용)
- `uninstall.sh`: 설치된 파일, 부팅 서비스, sleep 훅, sudoers 규칙 제거 스크립트

## 사용 방법

### 수동 실행만 해보기
```bash
./reset-touchpad.sh
```

### 설치 (절전 복귀 자동 실행 + 무비밀번호 수동 실행)
```bash
./install.sh
```
설치 후에는 아래 명령(또는 GNOME **설정 → 키보드 → 사용자 정의 단축키**)으로 비밀번호 없이 즉시 리셋할 수 있습니다.
```bash
sudo /usr/local/bin/surface-keyboard-touchpad-reset
```

### 제거
```bash
./uninstall.sh
```
