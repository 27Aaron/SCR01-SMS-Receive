<h3 align="center">SCR01 SMS Receive</h3>

<p align="center">
  <img src="https://raw.githubusercontent.com/27Aaron/27Aaron/main/assets/dividers/laser.svg" width="520" alt="" />
</p>

<p align="center">
  <a href="#requirements"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/Samsung-SCR01-F29A94?style=for-the-badge&logo=samsung&logoColor=7FB8DF&labelColor=1B1B1D" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/badge/Samsung-SCR01-CE514F?style=for-the-badge&logo=samsung&logoColor=3D7AA3&labelColor=F7F2EE" /><img alt="Samsung SCR01" src="https://img.shields.io/badge/Samsung-SCR01-F29A94?style=for-the-badge&logo=samsung&logoColor=7FB8DF&labelColor=1B1B1D" /></picture></a>
  <a href="module.prop"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/KernelSU-Module-F29A94?style=for-the-badge&logo=linux&logoColor=F2C478&labelColor=1B1B1D" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/badge/KernelSU-Module-CE514F?style=for-the-badge&logo=linux&logoColor=B8781C&labelColor=F7F2EE" /><img alt="KernelSU Module" src="https://img.shields.io/badge/KernelSU-Module-F29A94?style=for-the-badge&logo=linux&logoColor=F2C478&labelColor=1B1B1D" /></picture></a>
  <a href="https://github.com/27Aaron/SCR01-SMS-Receive/releases/latest"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/github/v/release/27Aaron/SCR01-SMS-Receive?style=for-the-badge&logo=github&label=Release&logoColor=C2A2E8&labelColor=1B1B1D&color=F29A94" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/github/v/release/27Aaron/SCR01-SMS-Receive?style=for-the-badge&logo=github&label=Release&logoColor=7D5EA0&labelColor=F7F2EE&color=CE514F" /><img alt="Latest Release" src="https://img.shields.io/github/v/release/27Aaron/SCR01-SMS-Receive?style=for-the-badge&logo=github&label=Release&logoColor=C2A2E8&labelColor=1B1B1D&color=F29A94" /></picture></a>
  <a href="https://github.com/27Aaron/SCR01-SMS-Receive/releases"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/github/downloads/27Aaron/SCR01-SMS-Receive/total?style=for-the-badge&logo=github&label=Downloads&logoColor=84CCCA&labelColor=1B1B1D&color=F29A94" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/github/downloads/27Aaron/SCR01-SMS-Receive/total?style=for-the-badge&logo=github&label=Downloads&logoColor=2E8088&labelColor=F7F2EE&color=CE514F" /><img alt="Downloads" src="https://img.shields.io/github/downloads/27Aaron/SCR01-SMS-Receive/total?style=for-the-badge&logo=github&label=Downloads&logoColor=84CCCA&labelColor=1B1B1D&color=F29A94" /></picture></a>
  <a href="LICENSE"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/License-MIT-F29A94?style=for-the-badge&logo=opensourceinitiative&logoColor=8BC799&labelColor=1B1B1D" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/badge/License-MIT-CE514F?style=for-the-badge&logo=opensourceinitiative&logoColor=3D8051&labelColor=F7F2EE" /><img alt="MIT License" src="https://img.shields.io/badge/License-MIT-F29A94?style=for-the-badge&logo=opensourceinitiative&logoColor=8BC799&labelColor=1B1B1D" /></picture></a>
</p>

<p align="center">
  English · <a href="README_zh.md">简体中文</a> · <a href="README_ja.md">日本語</a> · <a href="README_ko.md">한국어</a>
</p>

## Overview

KernelSU module restoring SMS send and receive on the **Samsung Galaxy 5G Mobile Wi-Fi (`SCR01` / `SM-H412J`)** running firmware `SCR01KDU1AVK2`.

- **Capability overlay:** stock firmware sets `config_sms_capable=false`, hiding `android.app.role.SMS` so no SMS app can start; binds a derived Cinnamon theme overlay at runtime without modifying any partition (switches system accent color to Cinnamon).
- **Fossify & role bootstrap:** fetches official [Fossify Messages](https://github.com/FossifyOrg/Messages) (pinned URL + SHA-256 verification before and after install) only when absent, grants `android.app.role.SMS`, and restarts `com.android.phone` once per boot after the home launcher settles.
- **SIM-following IMS & Surfing bypass:** configures an owned IMS APN and `volte`/`smsip` switches for the inserted SIM (best effort, non-fatal); when Surfing is installed, keeps a `UID 1000` `RETURN` rule at the head of its four local TPROXY/DNS chains across chain rebuilds and manager toggles.
- **Runtime journaling & rollback:** records pre-module baselines in `/data/adb/scr01_sms_receive_state` (`0700`); failed runs log and retry next boot, and [`rollback.sh`](rollback.sh) restores every item cleanly.

## Requirements

| Item | Requirement |
|---|---|
| Device | Samsung SCR-01 / SM-H412J |
| Firmware | `SCR01KDU1AVK2` exact match (hard-checked by every script) |
| Android | 11 |
| Root | Required; use [SCRoot](https://github.com/hackintoanetwork/SCRoot) for one-click rooting if unrooted |
| BusyBox | `/data/adb/ksu/bin/busybox` (bundled with SCRoot / KernelSU-Next) |
| SIM | Any operator; the owned IMS APN follows the inserted SIM |

## Installation

Download the module archive from [Releases](https://github.com/27Aaron/SCR01-SMS-Receive/releases/latest) and install via `ksud`:

```sh
adb push SCR01-SMS-Receive-v0.2.1.zip /data/local/tmp/
adb shell "su -c 'ksud module install /data/local/tmp/SCR01-SMS-Receive-v0.2.1.zip'"
adb reboot
```

Allow 1 to 2 minutes after reboot for SCRoot recovery and IMS registration; an `Active:` entry in `/data/adb/scr01_sms_receive_state/run.log` confirms activation.

## Rollback & Uninstall

```sh
# Restore role, switches, APN, overlay, binds, and Surfing rules; keep the module installed
adb shell "su -c '/data/adb/ksu/bin/busybox sh /data/adb/modules/scr01_sms_receive/rollback.sh'"
```

To remove completely, run `rollback.sh` first, then uninstall the module in KernelSU Manager and reboot once to clear the phone capability cache. `/data/adb/scr01_sms_receive_state` is preserved for inspection and can be deleted manually after verification.

## Limitations

- Sends may report "no service" during the 1 to 2 minute post-reboot activation window until IMS finishes registering.
- Outbound SMS requires IMS registration (inbound SMS does not); if modem 5G state prevents IMS registration, re-run the 5G service-mode procedure below and reboot.
- `com.android.phone` restarts once per boot, briefly interrupting mobile data or hotspot traffic for a few seconds.
- Enabling the `volte` switch is for IMS SMS transport and does not enable voice calls.
- Run `rollback.sh` before swapping SIM cards.

## Layout

| Path | Contents |
|---|---|
| [`apply.sh`](apply.sh) | Idempotent per-boot convergence: Fossify check, overlay bind, SMS role, IMS link, phone cache refresh |
| [`rollback.sh`](rollback.sh) | Full runtime restoration of overlay, namespace mounts, role, switches, owned APN, and Surfing rules |
| [`common.sh`](common.sh) | Shared state journaling, `dumpsys`/`content` parsers, overlay lift, and Surfing chain watcher |
| [`boot-completed.sh`](boot-completed.sh) | KernelSU post-boot launcher for `apply.sh` and `watch_surfing_bypass` |
| [`payload/`](payload/) | Derived `AccentColorCinnamonOverlay.apk` (`bool/config_sms_capable=true`) |
| [`tests/`](tests/) | Z3 SMT formal invariant proofs (`verify_invariants.py`), Hypothesis property tests, and benchmarks |

## Enabling 5G (Service Mode)

The device camps on 4G by default. Enable 5G (including NR SA) at the modem level via Samsung Service Mode:

1. Open **Settings → About → Status → Phone number** and tap it **10 times quickly** to enter DRParser Mode.
2. Enter `*#0011#` to open Service Mode.
3. Tap the top-right menu → tap **Back** once → tap **Key input**.
4. Enter uppercase `Q`, confirm, and wait about one minute for the main menu.
5. Navigate `[2] UE SETTING & INFO` → `[1] SETTING` → `[1] PROTOCOL` → `[9] NR` → `[2] allow list control` → `[2] allow list off` (`APLY success`); open the top-right menu and tap **Back** twice.
6. Select `[1] nr5g sa/nsa mode control` → `[1] sa/nsa enable`, then reboot when prompted.

To type uppercase `Q` on the default 9-key IME: tap the bottom-left globe icon for English, tap `A/a` for uppercase, then tap `PQRS` twice.

## References

- [earrmouth](https://github.com/earrmouth) (upstream SCR01 SMS module this project simplifies and hardens)
- [FossifyOrg/Messages](https://github.com/FossifyOrg/Messages) (GPL-3.0, fetched from official GitHub Releases when absent)
- [hackintoanetwork/SCRoot](https://github.com/hackintoanetwork/SCRoot) & KernelSU-Next (device root environment; no root binaries are bundled here)
- Overlay payload derived from `SCR01KDU1AVK2`'s stock Cinnamon accent overlay with `bool/config_sms_capable=true` added; module scripts licensed under [MIT](LICENSE).
