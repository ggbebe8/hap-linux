# 실행 옵션 없는 Chromium/Electron 접근성 활성화 조사

2026-12-14, Ubuntu 26.04.1 / GNOME 50.1 / Wayland, Chromium 158.0.8127.88.

## 결론

이 환경에서 AT-SPI 이벤트 리스너 등록만으로는 웹 접근성 트리가 활성화되지 않았다. 반면 **창 Accessible의 `get_attributes()`를 호출하면** 실행 옵션 없이 이미 실행 중인 Chromium의 웹 접근성 트리가 활성화되었다. 이후 실제 HAP 오버레이에서 웹 버튼을 선택해 페이지 제목이 바뀌는 것까지 확인했다.

따라서 HAP가 대상 창을 찾은 뒤 속성 조회로 활성화를 요청하는 방법은 Chromium에서 유효하다. 아이콘, 실행 인자, 사용자 브라우저 프로필을 수정할 필요가 없다. **이번 작업은 조사 및 테스트 코드이며, 프로덕션 탐색기에 이 활성화 요청을 넣지는 않았다. 현재 설치본의 일반 실행 지원을 보장하는 변경은 아니다.**

## 비교 실험

각 실험은 별도 프로필의 로컬 페이지를 사용했다. `--force-renderer-accessibility`와 다른 접근성 강제 실행 옵션은 전달하지 않았다. 기존 사용자 Chromium과 실행 아이콘은 변경하지 않았다.

| 조건 | 페이지의 테스트 버튼 노출 | HAP 선택 실행 |
|---|---|---|
| 기본 상태의 단순 트리 조회 | 아니오 | 해당 없음 |
| 기존 HAP 탐색 호출 | 아니오 | 해당 없음 |
| 앱 실행 전 이벤트 리스너 등록 | 아니오 | 해당 없음 |
| 앱 실행 후 이벤트 리스너 등록 | 아니오 | 해당 없음 |
| 실행 중인 창의 접근성 속성 조회 | 예 | 성공 |

이벤트 실험은 `object:state-changed`, `object:children-changed`, `object:property-change`, `object:text-changed`, `object:text-caret-moved`, `window`를 등록하고 GLib 이벤트 루프를 처리했다. 등록 전후의 별도 프로필 모두 페이지 버튼은 노출되지 않았다. 속성 조회 후에는 버튼이 노출되었고, HAP 단축키와 실제 힌트 문자 선택을 통해 버튼의 제목 변경을 확인했다. 초기 접근성 트리 교체/창 배치 변경으로 취소되면 새 오버레이로 재시도했다. 폐기된 Target을 재사용하거나 실행 전 검증을 우회하지 않았다.

테스트 세션은 `toolkit-accessibility=true` 조건이다. HAP 설치기가 설정하는 값과 같다. 접근성 버스 자체가 차단되거나 앱의 네이티브 Accessible조차 노출되지 않는 경우는 이 조회 방법으로 해결된다고 보장하지 않는다.

## Obsidian의 검증 한계

설치된 앱은 Flatpak `md.obsidian.Obsidian` 1.12.7이다. 별도 프로필과 임시 볼트를 이용해 격리된 headless GNOME 세션에서 실행을 시도했으나 앱 창을 열지 못했다. Flatpak 런타임·포털 경로 문제를 조정한 뒤에도 창이 열리지 않았으며, 설치된 Electron 실행 파일을 직접 시험한 경우도 창을 열지 못했다.

따라서 **Obsidian에서 이 활성화 방식의 성공/실패는 이번 실험으로 판단할 수 없다.** Chromium의 결과를 Obsidian에 그대로 적용된다고 단정하지 않는다. 기존 볼트나 사용자 실행 설정은 변경하지 않았다. `tests/auto_obsidian.py`는 이 한계를 포함한 조사용 스크립트이며, 정규 검증 통과 항목이 아니다.

## 근거

Chromium의 Linux `AtkGetAttributes`와 `AtkRefRelationSet` 구현은 접근성 사용 신호로 `OnExtendedPropertiesUsedInWebContent()`를 호출한다. 단순한 AT-SPI 초기화나 이벤트 등록과는 다른 경로다.

- [Chromium Linux ATK 구현](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/ui/accessibility/platform/ax_platform_node_auralinux.cc)
- [Chromium 접근성 개요](https://chromium.googlesource.com/chromium/src/+/main/docs/accessibility/overview.md)

## 재현

```bash
# 기본 조회, 기존 HAP, 앱 실행 전후 리스너, 속성 조회 비교
HAP_TEST_AUTO_A11Y=1 ./integration.sh

# 리스너 등록 전후 및 속성 조회만 비교
HAP_TEST_AUTO_A11Y=1 HAP_AUTO_MODES=listener-before,listener-after,attributes ./integration.sh
```

로그 및 결과 JSON은 출력된 `.build/integration.*/` 아래에 저장된다. `initial_nodes_examined`와 `nodes_examined`는 테스트 버튼을 찾을 때까지 확인한 노드 수이며, 힌트 개수가 아니다. 앱 프로필·페이지·D-Bus·GNOME 확장 설정은 테스트 디렉터리에 격리한다.

정식 반영 시에는 대상 창에만 활성화 요청을 보내고, 비동기 트리 생성이 완료되는 짧은 대기를 포함해 다시 탐색해야 한다. 일반 시작과 앱 재시작, 페이지 이동, Obsidian의 실제 Flatpak 세션을 추가 확인해야 한다.
