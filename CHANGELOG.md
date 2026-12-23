# Changelog

## [Unreleased]

## [0.2.2] - 2026-12-23

### 🐛 Fixed
- Fix BusyBox `awk` regex failure under KernelSU's `ASH_STANDALONE=1` boot environment that aborted boot-time activation with a false `Another package holds the SMS role` error.
- Distinguish genuine foreign SMS role holders from transient `dumpsys` errors and retry transient boot-time `dumpsys` timeouts during readiness and role checks.
- Close module lock descriptors before spawning `timeout` children so BusyBox `timeout` does not hold the transaction lock briefly after exit.
- Wait for `RoleManagerService` to clear the SMS role between disabling and restoring Fossify during rollback, avoiding a package-change coalescing race.

## [0.2.1] - 2026-12-23

### 🐛 Fixed
- Parse braced empty `android.app.role.SMS` entries when `holders=` is omitted early in boot before the capability overlay is bound.

## [0.2.0] - 2026-12-23

### 🔄 Changed
- Cut boot activation, warm re-run, and rollback latency while halving the shell codebase.
- Detect third-party and screen-off home launchers before restarting the phone process, avoiding 90-second waits on custom launchers.

### 🐛 Fixed
- Prevent Samsung's role controller from immediately re-granting the SMS role to Fossify during rollback.
- Keep the Surfing UID 1000 bypass working across in-manager module toggles, and stop re-inserting rules after rollback.
- Avoid a SIM-swap deadlock after an interrupted boot and delete owned IMS APN rows even when edited or duplicated.
- Respect user-disabled Fossify state across reboots and lazily record delayed VoLTE/SMSoIP switch baselines before enabling them.
- Recover from missing overlay idmaps and multi-PID `idmap2d` instances without hanging module lock acquisition.

### 🛡️ Security
- Verify the installed Fossify APK SHA-256 after package installation and remove `/data/local/tmp` rollback scratch files.

## [0.1.2] - 2026-10-13

### ✨ Added
- Bypass Surfing's four local TPROXY and DNS chains for system UID 1000 so IMS can register, continuously restoring rules across chain rebuilds.

## [0.1.1] - 2026-10-13

### 🐛 Fixed
- Wait for the home launcher activity to resume before restarting `com.android.phone` so the launcher does not fall back to `FallbackHome`.

## [0.1.0] - 2026-10-13

### ✨ Added
- Enable SMS send and receive on `SCR01KDU1AVK2` at boot through the Cinnamon theme overlay, SMS role bootstrap, and phone capability cache refresh.
- Fetch official Fossify Messages with pinned SHA-256 verification on first boot when not already installed.
- Configure a SIM-following IMS APN and enable VoLTE/SMSoIP switches on a best-effort basis.
- Journal runtime state changes for full rollback (`rollback.sh`) and clean uninstallation.

[Unreleased]: https://github.com/27Aaron/SCR01-SMS-Receive/compare/v0.2.2...HEAD
[0.2.2]: https://github.com/27Aaron/SCR01-SMS-Receive/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/27Aaron/SCR01-SMS-Receive/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/27Aaron/SCR01-SMS-Receive/compare/v0.1.2...v0.2.0
[0.1.2]: https://github.com/27Aaron/SCR01-SMS-Receive/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/27Aaron/SCR01-SMS-Receive/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/27Aaron/SCR01-SMS-Receive/releases/tag/v0.1.0
