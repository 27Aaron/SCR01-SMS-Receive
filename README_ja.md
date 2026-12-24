<h3 align="center">SCR01 SMS Receive</h3>

<p align="center">
  <img src="https://raw.githubusercontent.com/27Aaron/27Aaron/main/assets/dividers/laser.svg" width="520" alt="" />
</p>

<p align="center">
  <a href="#動作環境"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/Samsung-SCR01-F29A94?style=for-the-badge&logo=samsung&logoColor=7FB8DF&labelColor=1B1B1D" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/badge/Samsung-SCR01-CE514F?style=for-the-badge&logo=samsung&logoColor=3D7AA3&labelColor=F7F2EE" /><img alt="Samsung SCR01" src="https://img.shields.io/badge/Samsung-SCR01-F29A94?style=for-the-badge&logo=samsung&logoColor=7FB8DF&labelColor=1B1B1D" /></picture></a>
  <a href="module.prop"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/KernelSU-Module-F29A94?style=for-the-badge&logo=linux&logoColor=F2C478&labelColor=1B1B1D" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/badge/KernelSU-Module-CE514F?style=for-the-badge&logo=linux&logoColor=B8781C&labelColor=F7F2EE" /><img alt="KernelSU Module" src="https://img.shields.io/badge/KernelSU-Module-F29A94?style=for-the-badge&logo=linux&logoColor=F2C478&labelColor=1B1B1D" /></picture></a>
  <a href="https://github.com/27Aaron/SCR01-SMS-Receive/releases/latest"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/github/v/release/27Aaron/SCR01-SMS-Receive?style=for-the-badge&logo=github&label=Release&logoColor=C2A2E8&labelColor=1B1B1D&color=F29A94" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/github/v/release/27Aaron/SCR01-SMS-Receive?style=for-the-badge&logo=github&label=Release&logoColor=7D5EA0&labelColor=F7F2EE&color=CE514F" /><img alt="Latest Release" src="https://img.shields.io/github/v/release/27Aaron/SCR01-SMS-Receive?style=for-the-badge&logo=github&label=Release&logoColor=C2A2E8&labelColor=1B1B1D&color=F29A94" /></picture></a>
  <a href="https://github.com/27Aaron/SCR01-SMS-Receive/releases"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/github/downloads/27Aaron/SCR01-SMS-Receive/total?style=for-the-badge&logo=github&label=Downloads&logoColor=84CCCA&labelColor=1B1B1D&color=F29A94" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/github/downloads/27Aaron/SCR01-SMS-Receive/total?style=for-the-badge&logo=github&label=Downloads&logoColor=2E8088&labelColor=F7F2EE&color=CE514F" /><img alt="Downloads" src="https://img.shields.io/github/downloads/27Aaron/SCR01-SMS-Receive/total?style=for-the-badge&logo=github&label=Downloads&logoColor=84CCCA&labelColor=1B1B1D&color=F29A94" /></picture></a>
  <a href="LICENSE"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/License-MIT-F29A94?style=for-the-badge&logo=opensourceinitiative&logoColor=8BC799&labelColor=1B1B1D" /><source media="(prefers-color-scheme: light)" srcset="https://img.shields.io/badge/License-MIT-CE514F?style=for-the-badge&logo=opensourceinitiative&logoColor=3D8051&labelColor=F7F2EE" /><img alt="MIT License" src="https://img.shields.io/badge/License-MIT-F29A94?style=for-the-badge&logo=opensourceinitiative&logoColor=8BC799&labelColor=1B1B1D" /></picture></a>
</p>

<p align="center">
  <a href="README.md">English</a> · <a href="README_zh.md">简体中文</a> · 日本語 · <a href="README_ko.md">한국어</a>
</p>

## 概要

**Samsung Galaxy 5G Mobile Wi-Fi（`SCR01` / `SM-H412J`、ファームウェア `SCR01KDU1AVK2`）** で SMS の送受信を有効化する KernelSU モジュールです。

- **機能オーバーレイ：** 純正ファームウェアは `config_sms_capable=false` のため `android.app.role.SMS` が存在せず SMS アプリを起動できません。パーティションを一切変更せず、実行時に派生 Cinnamon テーマオーバーレイをバインドして SMS 機能を有効化します（アクセントカラーが Cinnamon に変わります）。
- **Fossify とロール付与：** 未インストール時のみ公式リリースから [Fossify Messages](https://github.com/FossifyOrg/Messages) を取得（固定 URL とインストール前後の SHA-256 検証、既存のコピーは維持）し、`android.app.role.SMS` を付与したうえでホームランチャー起動後に `com.android.phone` を一度再起動します。
- **SIM 追従 IMS と Surfing バイパス：** 挿入された SIM に合わせた IMS APN と `volte`/`smsip` スイッチをベストエフォートで設定します。Surfing 導入時は 4 本のローカル TPROXY/DNS チェーン先頭に `UID 1000` の `RETURN` ルールを維持し、チェーン再構築やマネージャーでの切り替え後も自動で復元します。
- **状態ジャーナルとロールバック：** 変更前の状態を `/data/adb/scr01_sms_receive_state`（`0700`）に記録します。失敗時はログのみ残して次回起動時に再試行し、[`rollback.sh`](rollback.sh) ですべての変更を元に戻せます。

## 動作環境

| 項目 | 要件 |
|---|---|
| デバイス | Samsung SCR-01 / SM-H412J |
| ファームウェア | `SCR01KDU1AVK2` 完全一致（全スクリプトで厳格に検証） |
| Android | 11 |
| Root | 必須。未 root の場合は [SCRoot](https://github.com/hackintoanetwork/SCRoot) でワンクリック root 化 |
| BusyBox | `/data/adb/ksu/bin/busybox`（SCRoot / KernelSU-Next に同梱） |
| SIM | 全キャリア対応。管理対象の IMS APN は挿入された SIM に追従 |

## インストール

[Releases](https://github.com/27Aaron/SCR01-SMS-Receive/releases/latest) からアーカイブを取得し、`ksud` でインストールします：

```sh
adb push SCR01-SMS-Receive-v0.2.1.zip /data/local/tmp/
adb shell "su -c 'ksud module install /data/local/tmp/SCR01-SMS-Receive-v0.2.1.zip'"
adb reboot
```

再起動後、SCRoot の復帰と IMS 登録に 1〜2 分ほどかかります。`/data/adb/scr01_sms_receive_state/run.log` に `Active:` が出力されれば有効化完了です。

## ロールバックとアンインストール

```sh
# ロール、スイッチ、APN、オーバーレイ、バインド、Surfing ルールをすべて復元（モジュール自体は維持）
adb shell "su -c '/data/adb/ksu/bin/busybox sh /data/adb/modules/scr01_sms_receive/rollback.sh'"
```

完全に削除する場合は、先に `rollback.sh` を実行してから KernelSU マネージャーでアンインストールし、電話プロセスのキャッシュを消すため一度再起動してください。`/data/adb/scr01_sms_receive_state` は確認用に保持されるため、検証後に手動で削除できます。

## 既知の制限

- 再起動後 1〜2 分の有効化ウィンドウ中は IMS 未登録のため送信時に「圏外」と表示されることがあります。
- 送信は IMS 登録に依存します（受信は影響なし）。5G 設定の不整合で IMS が登録されない場合は、下記サービスモード手順を再実行して再起動してください。
- 起動ごとに `com.android.phone` を一度再起動するため、モバイルデータやテザリングが数秒間瞬断することがあります。
- `volte` の有効化は IMS SMS 経路用であり、音声通話の動作を保証するものではありません。
- SIM カードを交換する前に `rollback.sh` を実行してください。

## 構成

| パス | 内容 |
|---|---|
| [`apply.sh`](apply.sh) | 起動時の冪等収束フロー：Fossify 確認、オーバーレイバインド、SMS ロール、IMS 設定、電話キャッシュ更新 |
| [`rollback.sh`](rollback.sh) | 実行時状態の完全復元：オーバーレイ無効化、名前空間アンマウント、ロールとスイッチの復元、APN と Surfing ルールの削除 |
| [`common.sh`](common.sh) | 状態ジャーナル、`dumpsys`/`content` パーサー、オーバーレイ有効化、Surfing チェーン監視 |
| [`boot-completed.sh`](boot-completed.sh) | `apply.sh` と `watch_surfing_bypass` を起動する KernelSU フック |
| [`payload/`](payload/) | 派生 `AccentColorCinnamonOverlay.apk`（`bool/config_sms_capable=true` を追加） |
| [`tests/`](tests/) | Z3 SMT 不変条件の形式証明（`verify_invariants.py`）、Hypothesis プロパティテスト、ベンチマーク |

## 5G の有効化（サービスモード）

端末はデフォルトで 4G に留まります。Samsung サービスモードからモデムレベルで 5G（NR SA を含む）を有効化できます（再起動後に反映）：

1. **設定 → 端末情報 → ステータス → 電話番号** を開き、**素早く 10 回タップ**して DRParser Mode に入ります。
2. `*#0011#` を入力して Service Mode を開きます。
3. 右上のメニュー → **Back** を 1 回 → **Key input** をタップします。
4. 大文字の `Q` を入力して確定し、メインメニューが出るまで約 1 分待ちます。
5. `[2] UE SETTING & INFO` → `[1] SETTING` → `[1] PROTOCOL` → `[9] NR` → `[2] allow list control` → `[2] allow list off`（`APLY success` 表示）を選び、右上メニューから **Back** を 2 回タップします。
6. `[1] nr5g sa/nsa mode control` → `[1] sa/nsa enable` を選び、案内に従って再起動します。

標準 9 キー IME で大文字 `Q` を入力するには、左下の地球アイコンで英語に切り替え、`A/a` で大文字にしてから `PQRS` を 2 回タップします。

## クレジット

- [earrmouth](https://github.com/earrmouth)（ベースとなった SCR01 SMS モジュールの公開者）
- [FossifyOrg/Messages](https://github.com/FossifyOrg/Messages)（GPL-3.0、未導入時に公式 GitHub Releases から取得）
- [hackintoanetwork/SCRoot](https://github.com/hackintoanetwork/SCRoot) / KernelSU-Next（端末側の root 環境。本リポジトリに root コンポーネントは含まれません）
- オーバーレイは `SCR01KDU1AVK2` 純正 Cinnamon テーマオーバーレイに `bool/config_sms_capable=true` のみを加えた派生品です。スクリプトは [MIT ライセンス](LICENSE) で提供されます。
