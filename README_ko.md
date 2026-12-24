<h3 align="center">SCR01 SMS Receive</h3>

<p align="center">
  <img src="https://raw.githubusercontent.com/27Aaron/27Aaron/main/assets/dividers/laser.svg" width="520" alt="" />
</p>

<p align="center">
  <a href="#요구-사항"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/Samsung-SCR01-F29A94?style=for-the-badge&logo=samsung&logoColor=7FB8DF&labelColor=1B1B1D" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/badge/Samsung-SCR01-CE514F?style=for-the-badge&logo=samsung&logoColor=3D7AA3&labelColor=F7F2EE" /><img alt="Samsung SCR01" src="https://img.shields.io/badge/Samsung-SCR01-F29A94?style=for-the-badge&logo=samsung&logoColor=7FB8DF&labelColor=1B1B1D" /></picture></a>
  <a href="module.prop"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/KernelSU-Module-F29A94?style=for-the-badge&logo=linux&logoColor=F2C478&labelColor=1B1B1D" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/badge/KernelSU-Module-CE514F?style=for-the-badge&logo=linux&logoColor=B8781C&labelColor=F7F2EE" /><img alt="KernelSU Module" src="https://img.shields.io/badge/KernelSU-Module-F29A94?style=for-the-badge&logo=linux&logoColor=F2C478&labelColor=1B1B1D" /></picture></a>
  <a href="https://github.com/27Aaron/SCR01-SMS-Receive/releases/latest"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/github/v/release/27Aaron/SCR01-SMS-Receive?style=for-the-badge&logo=github&label=Release&logoColor=C2A2E8&labelColor=1B1B1D&color=F29A94" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/github/v/release/27Aaron/SCR01-SMS-Receive?style=for-the-badge&logo=github&label=Release&logoColor=7D5EA0&labelColor=F7F2EE&color=CE514F" /><img alt="Latest Release" src="https://img.shields.io/github/v/release/27Aaron/SCR01-SMS-Receive?style=for-the-badge&logo=github&label=Release&logoColor=C2A2E8&labelColor=1B1B1D&color=F29A94" /></picture></a>
  <a href="https://github.com/27Aaron/SCR01-SMS-Receive/releases"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/github/downloads/27Aaron/SCR01-SMS-Receive/total?style=for-the-badge&logo=github&label=Downloads&logoColor=84CCCA&labelColor=1B1B1D&color=F29A94" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/github/downloads/27Aaron/SCR01-SMS-Receive/total?style=for-the-badge&logo=github&label=Downloads&logoColor=2E8088&labelColor=F7F2EE&color=CE514F" /><img alt="Downloads" src="https://img.shields.io/github/downloads/27Aaron/SCR01-SMS-Receive/total?style=for-the-badge&logo=github&label=Downloads&logoColor=84CCCA&labelColor=1B1B1D&color=F29A94" /></picture></a>
  <a href="LICENSE"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/License-MIT-F29A94?style=for-the-badge&logo=opensourceinitiative&logoColor=8BC799&labelColor=1B1B1D" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/badge/License-MIT-CE514F?style=for-the-badge&logo=opensourceinitiative&logoColor=3D8051&labelColor=F7F2EE" /><img alt="MIT License" src="https://img.shields.io/badge/License-MIT-F29A94?style=for-the-badge&logo=opensourceinitiative&logoColor=8BC799&labelColor=1B1B1D" /></picture></a>
</p>

<p align="center">
  <a href="README.md">English</a> · <a href="README_zh.md">简体中文</a> · <a href="README_ja.md">日本語</a> · 한국어
</p>

## 개요

**Samsung Galaxy 5G Mobile Wi-Fi(`SCR01` / `SM-H412J`, 펌웨어 `SCR01KDU1AVK2`)** 에서 SMS 송수신을 복원하는 KernelSU 모듈입니다.

- **기능 오버레이:** 순정 펌웨어는 `config_sms_capable=false`로 설정되어 `android.app.role.SMS`가 존재하지 않으며 SMS 앱을 실행할 수 없습니다. 파티션을 수정하지 않고 런타임에 파생 Cinnamon 테마 오버레이를 바인드하여 SMS 기능을 활성화합니다(시스템 강조색이 Cinnamon으로 변경됨).
- **Fossify 및 역할 부트스트랩:** 미설치 상태일 때만 공식 릴리스에서 [Fossify Messages](https://github.com/FossifyOrg/Messages)를 가져오며(고정 URL 및 설치 전후 SHA-256 검증, 기존 설치본 유지), `android.app.role.SMS`를 부여한 뒤 홈 런처가 준비되면 `com.android.phone`을 부팅당 한 번 재시작합니다.
- **SIM 추종 IMS 및 Surfing 우회:** 삽입된 SIM에 맞춰 IMS APN과 `volte`/`smsip` 스위치를 최선 노력 방식으로 구성합니다. Surfing이 설치된 경우 로컬 TPROXY/DNS 체인 4개의 맨 앞에 `UID 1000` `RETURN` 규칙을 유지하며 체인 재구축 및 매니저 토글 후에도 자동 복구합니다.
- **런타임 저널링 및 롤백:** 변경 전 기준 상태를 `/data/adb/scr01_sms_receive_state`(`0700`)에 항목별로 기록합니다. 실패 시 로그만 남기고 다음 부팅에 재시도하며 [`rollback.sh`](rollback.sh)로 모든 항목을 복원할 수 있습니다.

## 요구 사항

| 항목 | 요구 사항 |
|---|---|
| 기기 | Samsung SCR-01 / SM-H412J |
| 펌웨어 | `SCR01KDU1AVK2` 정확히 일치(모든 스크립트에서 엄격히 검증) |
| Android | 11 |
| 루트 | 필수. 루팅 전이라면 [SCRoot](https://github.com/hackintoanetwork/SCRoot)로 원클릭 루팅 |
| BusyBox | `/data/adb/ksu/bin/busybox`(SCRoot / KernelSU-Next 환경 기본 포함) |
| SIM | 모든 통신사 지원; 관리형 IMS APN은 삽입된 SIM을 따름 |

## 설치

[Releases](https://github.com/27Aaron/SCR01-SMS-Receive/releases/latest)에서 모듈 압축 파일을 내려받아 `ksud`로 설치합니다:

```sh
adb push SCR01-SMS-Receive-v0.2.1.zip /data/local/tmp/
adb shell "su -c 'ksud module install /data/local/tmp/SCR01-SMS-Receive-v0.2.1.zip'"
adb reboot
```

재부팅 후 SCRoot 복구와 IMS 등록까지 약 1~2분 정도 기다리세요. `/data/adb/scr01_sms_receive_state/run.log`에 `Active:`가 기록되면 활성화가 완료된 것입니다.

## 롤백 및 제거

```sh
# 역할, 스위치, APN, 오버레이, 바인드, Surfing 규칙 모두 복원(모듈 자체는 유지)
adb shell "su -c '/data/adb/ksu/bin/busybox sh /data/adb/modules/scr01_sms_receive/rollback.sh'"
```

완전히 제거하려면 먼저 `rollback.sh`를 실행한 뒤 KernelSU 매니저에서 모듈을 삭제하고, 폰 프로세스 캐시 초기화를 위해 한 번 재부팅하세요. `/data/adb/scr01_sms_receive_state` 디렉터리는 점검용으로 유지되며 확인 후 수동 삭제할 수 있습니다.

## 알려진 제한

- 재부팅 후 약 1~2분간의 활성화 구간에서는 IMS 등록 전까지 발송 시 "서비스 없음"이 표시될 수 있습니다.
- 발송은 IMS 등록에 의존합니다(수신은 무관). 모뎀 5G 상태 이상으로 IMS가 등록되지 않으면 아래 서비스 모드 절차를 다시 실행하고 재부팅하세요.
- 부팅마다 `com.android.phone`이 한 번 재시작되므로 모바일 데이터나 핫스팟이 몇 초간 끊길 수 있습니다.
- `volte` 스위치 활성화는 IMS SMS 전송용이며 음성 통화 지원을 의미하지 않습니다.
- SIM 카드를 교체하기 전에 먼저 `rollback.sh`를 실행하세요.

## 디렉터리 구조

| 경로 | 설명 |
|---|---|
| [`apply.sh`](apply.sh) | 부팅 시 멱등 수렴 흐름: Fossify 확인, 오버레이 바인드, SMS 역할, IMS 구성, 폰 캐시 갱신 |
| [`rollback.sh`](rollback.sh) | 런타임 상태 전체 복원: 오버레이 비활성화, 네임스페이스 마운트 해제, 역할·스위치 복원, APN·Surfing 규칙 정리 |
| [`common.sh`](common.sh) | 상태 저널링, `dumpsys`/`content` 파서, 오버레이 활성화, Surfing 체인 감시 |
| [`boot-completed.sh`](boot-completed.sh) | `apply.sh` 및 `watch_surfing_bypass`를 실행하는 KernelSU 부팅 훅 |
| [`payload/`](payload/) | 파생 `AccentColorCinnamonOverlay.apk`(`bool/config_sms_capable=true` 추가) |
| [`tests/`](tests/) | Z3 SMT 불변식 정형 증명(`verify_invariants.py`), Hypothesis 속성 테스트 및 벤치마크 |

## 5G 활성화 (서비스 모드)

기기는 기본적으로 4G에 머뭅니다. Samsung 서비스 모드에서 모뎀 수준의 5G(NR SA 포함)를 활성화할 수 있으며 재부팅 후 적용됩니다:

1. **설정 → 휴대전화 정보 → 상태 → 전화번호**를 열고 **빠르게 10번 탭**하여 DRParser Mode에 진입합니다.
2. `*#0011#`을 입력해 Service Mode를 엽니다.
3. 오른쪽 위 메뉴 → **Back** 한 번 → **Key input**을 탭합니다.
4. 대문자 `Q`를 입력하고 확인한 뒤 약 1분간 기다려 메인 메뉴로 들어갑니다.
5. `[2] UE SETTING & INFO` → `[1] SETTING` → `[1] PROTOCOL` → `[9] NR` → `[2] allow list control` → `[2] allow list off`(`APLY success` 표시)를 선택한 뒤 오른쪽 위 메뉴에서 **Back**을 두 번 탭합니다.
6. `[1] nr5g sa/nsa mode control` → `[1] sa/nsa enable`을 선택하고 안내에 따라 재부팅합니다.

기본 9키 입력기에서 대문자 `Q` 입력 방법: 왼쪽 아래 지구본 아이콘으로 영어로 전환한 뒤 `A/a`를 눌러 대문자로 바꾸고 `PQRS`를 두 번 탭합니다.

## 참고 및 크레딧

- [earrmouth](https://github.com/earrmouth)(이 프로젝트의 기반이 된 SCR01 SMS 모듈 공유)
- [FossifyOrg/Messages](https://github.com/FossifyOrg/Messages)(GPL-3.0, 미설치 시 공식 GitHub Releases에서 배포본 다운로드)
- [hackintoanetwork/SCRoot](https://github.com/hackintoanetwork/SCRoot) 및 KernelSU-Next(기기 루트 환경; 본 저장소에는 루트 바이너리가 포함되지 않음)
- 오버레이 페이로드는 `SCR01KDU1AVK2` 순정 Cinnamon 테마 오버레이에 `bool/config_sms_capable=true`만 추가한 파생본이며, 모듈 스크립트는 [MIT 라이선스](LICENSE)를 따릅니다.
