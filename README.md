# movie-edit — ポーカー定点動画 in-play 抽出

3時間級のポーカー定点動画から **インプレイ中の区間だけ** を自動抽出し、
DaVinci Resolve に取り込める EDL として出力する。

## TL;DR

```
raw.mp4 (138 min)
  ├─ ffmpeg で 1Hz 縮小フレーム抽出
  ├─ OpenCV で ROI ごとの色 / 輝度 / 動き特徴を時系列化
  ├─ ヒステリシスでハンド境界を検出
  └─ DaVinci EDL (CMX 3600) と ffmpeg concat list を出力
```

PoC 実績 (138 分の MUSASHI POKER ROOM トーナメント映像):
- 69 クリップ抽出、合計 **91 分** (元の **66%**) を保持
- ランタイム ~1分 (CPU only)、追加 API コスト $0

## ファイル構成

```
movie-edit/
├── README.md                  # このファイル
├── docs/
│   ├── architecture.md        # パイプライン設計 / ROI / シグナル
│   ├── usage.md               # 実行手順 + DaVinci import
│   └── tuning.md              # 別動画への転用調整
├── bin/                       # ffmpeg / ffprobe / yt-dlp (静的バイナリ)
├── pipeline/                  # パイプラインスクリプト
│   ├── 02_signals.py          # ROI 特徴抽出 (Stage 1)
│   ├── 03_segment.py          # ハンド境界検出 (Stage 2)
│   └── 04_render_edl.py       # EDL / concat list 出力 (Stage 3)
├── .venv/                     # Python venv (OpenCV, numpy)
├── raw.mp4                    # 入力動画 (yt-dlp で取得)
├── frames_1hz/                # 1Hz 抽出済みフレーム
└── out/
    ├── signals.csv            # 1Hz の特徴時系列
    ├── clips.csv              # 検出されたハンド区間 (id/start/end/duration)
    ├── clips.edl              # ★ DaVinci Resolve 取り込み用
    ├── concat.txt             # ffmpeg concat 用入力
    └── sample.mp4             # 動作確認用サンプル (5 clips 連結)
```

## クイックスタート

すでに環境構築済みの場合 (`.venv/` と `bin/` が存在):

```bash
# 1. フレーム前処理 (1Hz, 320x180 にダウンスケール)
./bin/ffmpeg -y -i raw.mp4 -vf "fps=1,scale=320:180" -q:v 5 frames_1hz/%05d.jpg

# 2. パイプライン実行
.venv/bin/python pipeline/02_signals.py
.venv/bin/python pipeline/03_segment.py
.venv/bin/python pipeline/04_render_edl.py

# 3. DaVinci Resolve で out/clips.edl を import
```

ゼロからのセットアップ手順や、別動画への転用方法は **[docs/usage.md](docs/usage.md)** を参照。

## ドキュメント

| ドキュメント | 内容 |
|---|---|
| [docs/architecture.md](docs/architecture.md) | パイプライン全体構成、ROI の選び方、シグナル定義、ヒステリシスのロジック |
| [docs/usage.md](docs/usage.md) | 環境セットアップ、各 stage 実行、DaVinci への取り込み手順 |
| [docs/tuning.md](docs/tuning.md) | 別カメラ角度・別会場・別デッキ色への調整方法、ハンド単位細切り設定 |

## 依存

- ffmpeg / ffprobe (静的バイナリで OK、`bin/` 配下に配置)
- yt-dlp (YouTube から素材取得する場合)
- Python 3.10+ / OpenCV / numpy

すべて sudo 不要、ユーザー領域のみで完結する。
