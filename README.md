# osmo-pocket-pc-link

初代 DJI Osmo Pocket (公式 Wireless Module 装着) のライブ映像を PC でリアルタイムに表示し、ジンバルを操作するツール。
スマホアプリ (DJI Mimo) なしで、PC が Pocket の Wi-Fi に直接つながって動きます。

- 映像: 1280×720 H.264、約 30 fps、約 5 Mbit/s
- PC 側の処理遅延 (受信 → 画像): 約 6〜12 ms
- ジンバル: ヨー / ピッチ / ロールの速度指令と角度フィードバック

> DJI とは無関係の非公式プロジェクトです。自己責任で使ってください。

## 必要なもの

- 初代 Osmo Pocket + Wireless Module
- Wi-Fi のある PC (Windows で確認)
- Python 3.14 (3.10 以降なら動くはず)

```
pip install av opencv-python bleak
```

## 使い方

1. 一度 DJI Mimo で Pocket を Wi-Fi 接続しておく (SSID とパスワードが決まる)。
2. PC を Pocket の Wi-Fi に接続する。
3. 実行:

```
python live_view.py
```

| キー | 動作 |
|---|---|
| W / S | ピッチ 上 / 下 |
| A / D | ヨー 左 / 右 |
| Q / E | ロール |
| 大文字 | 速く動かす |
| C | 起動時の向きに戻す |
| Space | 停止 |
| Esc | 終了 |

オプション:

- `--record out.h264` 受信した H.264 をそのまま保存
- `--clock` 画面に時計を出す (カメラを画面に向けると、画面の時計と映像の中の時計の差が遅延)

## しくみ

| 項目 | 内容 |
|---|---|
| 通信 | UDP `192.168.2.1:9004`。DJI 共通の UDP データリンク (8 バイトヘッダ、種類 0 = ハンドシェイク, 1 = 状態, 2 = 映像, 4 = ACK, 5 = コマンド) |
| コマンド | DJI DUML フレームを種類 5 のパケットに載せる |
| 映像開始 | アプリ心拍 DUML `0x00/0x00` をカメラ (0x01) へ、ペイロード `01 00` を 1 秒ごと。これを受けている間だけ Pocket は映像 (種類 2) を送る |
| ジンバル | DUML `0x04/0x0C` をジンバル (0x04) へ、`<hhhB` = yaw, roll, pitch (0.1°/s 単位), 0x80。角度は `0x04/0x05` のプッシュ (0.1° 単位) |

## ファイル

| ファイル | 内容 |
|---|---|
| `live_view.py` | 映像表示 + ジンバル操作 |
| `osmo_link.py` | Wi-Fi データリンク本体 (`OsmoLink`) |
| `duml.py` | DUML フレームの組み立てと解析 |
| `gimbal_demo.py` | ジンバルを指定角度へ動かすデモ |
| `ble_register.py` | Mimo と同じ BLE 登録手順を PC から実行 |
| `mimo_log_decrypt.py` | Mimo の CSDK ログ (暗号化) の復号 |
| `re_tool.py` ほか `re_*.py`, `bl_targets.py`, `scan_ssi.py` | arm64 ライブラリ解析用の小道具 |
| `probe.py`, `port_scan.py`, `udp_probe.py`, `tcp_duml_probe.py`, `video_test.py`, `gimbal_test*.py` | 調査途中の実験スクリプト |
| `phone.py`, `btsnoop_parse.py` | ADB 操作と Bluetooth HCI ログ解析 |

## 謝辞

データリンクのハンドシェイク・ACK・コマンドの載せ方は MIT ライセンスの
[osmo-client](https://github.com/luisreysan/osmo-client) の解析を参考に、自前で実装しました。

## ライセンス

MIT
