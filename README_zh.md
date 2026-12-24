<h3 align="center">SCR01 SMS Receive</h3>

<p align="center">
  <img src="https://raw.githubusercontent.com/27Aaron/27Aaron/main/assets/dividers/laser.svg" width="520" alt="" />
</p>

<p align="center">
  <a href="#环境要求"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/Samsung-SCR01-F29A94?style=for-the-badge&logo=samsung&logoColor=7FB8DF&labelColor=1B1B1D" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/badge/Samsung-SCR01-CE514F?style=for-the-badge&logo=samsung&logoColor=3D7AA3&labelColor=F7F2EE" /><img alt="Samsung SCR01" src="https://img.shields.io/badge/Samsung-SCR01-F29A94?style=for-the-badge&logo=samsung&logoColor=7FB8DF&labelColor=1B1B1D" /></picture></a>
  <a href="module.prop"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/KernelSU-Module-F29A94?style=for-the-badge&logo=linux&logoColor=F2C478&labelColor=1B1B1D" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/badge/KernelSU-Module-CE514F?style=for-the-badge&logo=linux&logoColor=B8781C&labelColor=F7F2EE" /><img alt="KernelSU Module" src="https://img.shields.io/badge/KernelSU-Module-F29A94?style=for-the-badge&logo=linux&logoColor=F2C478&labelColor=1B1B1D" /></picture></a>
  <a href="https://github.com/27Aaron/SCR01-SMS-Receive/releases/latest"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/github/v/release/27Aaron/SCR01-SMS-Receive?style=for-the-badge&logo=github&label=Release&logoColor=C2A2E8&labelColor=1B1B1D&color=F29A94" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/github/v/release/27Aaron/SCR01-SMS-Receive?style=for-the-badge&logo=github&label=Release&logoColor=7D5EA0&labelColor=F7F2EE&color=CE514F" /><img alt="Latest Release" src="https://img.shields.io/github/v/release/27Aaron/SCR01-SMS-Receive?style=for-the-badge&logo=github&label=Release&logoColor=C2A2E8&labelColor=1B1B1D&color=F29A94" /></picture></a>
  <a href="https://github.com/27Aaron/SCR01-SMS-Receive/releases"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/github/downloads/27Aaron/SCR01-SMS-Receive/total?style=for-the-badge&logo=github&label=Downloads&logoColor=84CCCA&labelColor=1B1B1D&color=F29A94" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/github/downloads/27Aaron/SCR01-SMS-Receive/total?style=for-the-badge&logo=github&label=Downloads&logoColor=2E8088&labelColor=F7F2EE&color=CE514F" /><img alt="Downloads" src="https://img.shields.io/github/downloads/27Aaron/SCR01-SMS-Receive/total?style=for-the-badge&logo=github&label=Downloads&logoColor=84CCCA&labelColor=1B1B1D&color=F29A94" /></picture></a>
  <a href="LICENSE"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/License-MIT-F29A94?style=for-the-badge&logo=opensourceinitiative&logoColor=8BC799&labelColor=1B1B1D" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/badge/License-MIT-CE514F?style=for-the-badge&logo=opensourceinitiative&logoColor=3D8051&labelColor=F7F2EE" /><img alt="MIT License" src="https://img.shields.io/badge/License-MIT-F29A94?style=for-the-badge&logo=opensourceinitiative&logoColor=8BC799&labelColor=1B1B1D" /></picture></a>
</p>

<p align="center">
  <a href="README.md">English</a> · 简体中文 · <a href="README_ja.md">日本語</a> · <a href="README_ko.md">한국어</a>
</p>

## 概览

面向 **Samsung Galaxy 5G Mobile Wi-Fi（`SCR01` / `SM-H412J`，固件 `SCR01KDU1AVK2`）** 的 KernelSU 短信收发恢复模块。

- **能力覆盖：** 出厂固件将 `config_sms_capable` 设为 `false`，导致系统不存在 `android.app.role.SMS` 角色且短信应用无法启动；模块在运行时绑定派生的 Cinnamon 主题覆盖打开短信能力，不改动任何分区（系统强调色会变为 Cinnamon）。
- **Fossify 与角色引导：** 仅在未安装时从官方 Release 拉取 [Fossify Messages](https://github.com/FossifyOrg/Messages)（固定 URL 并在安装前后双重校验 SHA-256，已有副本绝不覆盖），引导授予 `android.app.role.SMS`，并在桌面就绪后重启一次 `com.android.phone` 刷新收信缓存（兼容原厂、第三方及息屏桌面）。
- **随卡 IMS 与 Surfing 旁路：** 尽力而为配置跟随当前 SIM 卡的 IMS APN 与 `volte`/`smsip` 开关（失败不阻断）；当 Surfing 已安装时，在其四条本机 TPROXY/DNS 链首维持 `UID 1000` 的 `RETURN` 规则，跨服务重建与管理器开关自动恢复。
- **状态日志与完整回退：** 修改前在 `/data/adb/scr01_sms_receive_state`（`0700`）逐项记录基线；异常仅记日志并在下次开机重试，执行 [`rollback.sh`](rollback.sh) 即可按基线完整还原。

## 环境要求

| 项目 | 要求 |
|---|---|
| 设备 | Samsung SCR-01 / SM-H412J |
| 固件 | `SCR01KDU1AVK2` 精确匹配（所有脚本硬校验，不符即退出） |
| Android | 11 |
| Root | 必须已 Root；未 Root 可用 [SCRoot](https://github.com/hackintoanetwork/SCRoot) 一键提权 |
| BusyBox | `/data/adb/ksu/bin/busybox`（SCRoot / KernelSU-Next 环境自带） |
| SIM | 任意运营商，自有 IMS APN 自动跟随插入的 SIM 卡 |

## 安装

从 [Releases](https://github.com/27Aaron/SCR01-SMS-Receive/releases/latest) 下载模块压缩包并通过 `ksud` 刷入：

```sh
adb push SCR01-SMS-Receive-v0.2.1.zip /data/local/tmp/
adb shell "su -c 'ksud module install /data/local/tmp/SCR01-SMS-Receive-v0.2.1.zip'"
adb reboot
```

重启后等待约 1 至 2 分钟完成 SCRoot 提权恢复与 IMS 注册，`/data/adb/scr01_sms_receive_state/run.log` 出现 `Active:` 即表示激活成功。

## 回退与卸载

```sh
# 还原角色、开关、APN、overlay、挂载绑定与 Surfing 规则；模块本身保留
adb shell "su -c '/data/adb/ksu/bin/busybox sh /data/adb/modules/scr01_sms_receive/rollback.sh'"
```

如需彻底移除：先运行 `rollback.sh`，再到 KernelSU 管理器卸载模块并重启一次以清理电话进程缓存。状态目录 `/data/adb/scr01_sms_receive_state` 会保留供核查，确认无误后可手动删除。

## 已知限制

- 重启后约 1 至 2 分钟的激活窗口内，IMS 尚未完成注册前发送短信可能提示“无服务”，等待就绪即可。
- 发送短信依赖 IMS 注册（接收短信不受影响）；若调制解调器 5G 状态异常导致 IMS 无法注册，按下方工程模式步骤重设并重启即可恢复。
- 每次开机会重启一次 `com.android.phone`，移动数据或热点可能闪断数秒。
- 开启 `volte` 开关仅用于承载 IMS 短信通道，不代表语音通话可用。
- 更换 SIM 卡前请先执行 `rollback.sh` 回退。

## 目录结构

| 路径 | 说明 |
|---|---|
| [`apply.sh`](apply.sh) | 开机幂等收敛流程：Fossify 检查、overlay 绑定、SMS 角色引导、IMS 配置、电话缓存刷新 |
| [`rollback.sh`](rollback.sh) | 运行时状态完整回退：关闭 overlay、卸载命名空间挂载、还原角色与开关、清理自有 APN 与 Surfing 规则 |
| [`common.sh`](common.sh) | 共享状态记录、`dumpsys`/`content` 解析器、overlay 挂载启用与 Surfing 链守护 |
| [`boot-completed.sh`](boot-completed.sh) | KernelSU 开机入口，后台拉起 `apply.sh` 与 `watch_surfing_bypass` |
| [`payload/`](payload/) | 派生的 `AccentColorCinnamonOverlay.apk`（仅新增 `bool/config_sms_capable=true`） |
| [`tests/`](tests/) | Z3 SMT 不变量形式化证明（`verify_invariants.py`）、Hypothesis 属性测试与性能基准 |

## 开启 5G（工程模式）

设备默认仅驻留 4G。通过三星工程模式可在调制解调器层开启 5G（含 NR SA），重启后生效：

1. 进入 **设置 → 关于 → 状态 → 手机号码**，**快速连续点击 10 次**进入 DRParser Mode。
2. 输入 `*#0011#` 进入 Service Mode。
3. 点击右上角菜单 → 点击一次 **Back** → 点击 **Key input**。
4. 输入大写 `Q` 并确认，等待约 1 分钟进入主菜单。
5. 依次选择 `[2] UE SETTING & INFO` → `[1] SETTING` → `[1] PROTOCOL` → `[9] NR` → `[2] allow list control` → `[2] allow list off`（显示 `APLY success`）；点击右上角菜单，连按两次 **Back** 返回上级。
6. 选择 `[1] nr5g sa/nsa mode control` → `[1] sa/nsa enable`，按提示重启设备。

默认九宫格输入法打出大写 `Q`：点左下角地球图标切换到英文，点 `A/a` 切为大写，再连点两次 `PQRS`。

## 参考与致谢

- [earrmouth](https://github.com/earrmouth)（本项目在其分享的 SCR01 短信模块基础上精简与加固）
- [FossifyOrg/Messages](https://github.com/FossifyOrg/Messages)（GPL-3.0，缺失时由官方 GitHub Release 分发）
- [hackintoanetwork/SCRoot](https://github.com/hackintoanetwork/SCRoot) 与 KernelSU-Next（设备端 Root 环境，本仓库不含任何 Root 组件）
- Overlay 载荷派生自 `SCR01KDU1AVK2` 原厂 Cinnamon 主题覆盖（仅新增 `bool/config_sms_capable=true`）；模块脚本采用 [MIT 协议](LICENSE) 开源。
