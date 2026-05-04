# Usage — 実行手順と DaVinci 取り込み

## 環境セットアップ (初回のみ)

### 1. ffmpeg / ffprobe / yt-dlp (静的バイナリ)

sudo 不要。プロジェクトルートで以下を実行:

```bash
mkdir -p bin && cd bin

# yt-dlp
curl -fsSL -o yt-dlp \
  https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp
chmod +x yt-dlp

# ffmpeg + ffprobe (静的ビルド)
curl -fsSL -o ffmpeg.tar.xz \
  https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz
tar -xf ffmpeg.tar.xz
mv ffmpeg-*-static/ffmpeg ffmpeg-*-static/ffprobe .
rm -rf ffmpeg-*-static ffmpeg.tar.xz
chmod +x ffmpeg ffprobe
cd ..
```

確認:

```bash
./bin/ffmpeg -version | head -1
./bin/yt-dlp --version
```

### 2. Python venv + OpenCV

```bash
python3 -m venv .venv
.venv/bin/pip install opencv-python-headless numpy
```

確認:

```bash
.venv/bin/python -c "import cv2, numpy; print(cv2.__version__, numpy.__version__)"
```

## パイプライン実行

### Step 0. 入力動画を用意 (任意)

YouTube から取得する場合:

```bash
./bin/yt-dlp -f 18 -o "raw.mp4" \
  --ffmpeg-location ./bin "<YOUTUBE_URL>"
```

`-f 18` は 360p mp4 (映像 + 音声)。サイズ抑えたいときに有用。
高解像度で扱いたい場合は `-f bv*+ba/best` で best 取得して別名保存。

すでに `raw.mp4` がある場合はこの step 不要。

### Step 1. 1Hz フレーム抽出

```bash
mkdir -p frames_1hz
./bin/ffmpeg -y -i raw.mp4 \
  -vf "fps=1,scale=320:180" -q:v 5 frames_1hz/%05d.jpg
```

138 分動画で 8336 枚 / 約 76MB / 約 35秒。

### Step 2. シグナル抽出 (Stage 1)

```bash
.venv/bin/python pipeline/02_signals.py
```

出力: `out/signals.csv` (1秒あたり 1行、約 30 秒)

### Step 3. ハンド境界検出 (Stage 2)

```bash
.venv/bin/python pipeline/03_segment.py
```

出力: `out/clips.csv`、ターミナルにサマリ表示

例:

```
clips: 69  kept: 5501s / 8336s (66.0%)
wrote out/clips.csv
  001  0:00:15 → 0:15:31  (916s)
  002  0:15:53 → 0:18:47  (174s)
  …
  durations: min=16s  med=43s  max=916s
```

### Step 4. EDL / concat list 出力 (Stage 3)

```bash
.venv/bin/python pipeline/04_render_edl.py
```

出力: `out/clips.edl`、`out/concat.txt`

## DaVinci Resolve への取り込み

### 手順

1. Resolve を起動して空のプロジェクトを作成
2. **メディアプール** に `raw.mp4` を import
3. メニューから `File → Import → Timeline...` を選択
4. ファイル選択ダイアログで `out/clips.edl` を選択
5. インポート設定で:
   - フレームレート: **30 fps** (raw.mp4 と一致)
   - リール名のソース指定で `POKER` ↔ `raw.mp4` を紐付け
6. → 69 個のカットが並んだタイムラインが立ち上がる

### Resolve 上での編集ワークフロー

- 各クリップは 1 ハンドまたは数ハンドの連続インプレイ区間。
- まず通しで再生して **不要クリップを削除** (たとえば自分が降りたハンドだけ残す)。
- ハンド単位で更に細切りしたい場合は **ブレード** で手動カット。
- カラー / オーディオ調整は通常通り。

## 動作確認用サンプル動画

EDL を NLE に流す前に、ffmpeg で連結結果を確認できる:

```bash
./bin/ffmpeg -f concat -safe 0 -i out/concat.txt \
  -c:v libx264 -preset veryfast -crf 23 -c:a aac out/clipped.mp4
```

138 分の動画で約 90 分の出力、ランタイム 5〜10 分程度。

最初の 5 クリップだけサンプル化したいときは `out/concat_sample.txt` を作るスニペットがある:

```bash
.venv/bin/python -c "
import csv
from pathlib import Path
src = Path('raw.mp4').resolve()
with open('out/concat_sample.txt','w') as fh:
    for i, r in enumerate(csv.DictReader(open('out/clips.csv'))):
        if i >= 5: break
        fh.write(f\"file '{src}'\ninpoint {r['start_s']}\noutpoint {r['end_s']}\n\")
"
./bin/ffmpeg -y -f concat -safe 0 -i out/concat_sample.txt \
  -c:v libx264 -preset veryfast -crf 23 -c:a aac out/sample.mp4
```

## トラブルシュート

| 症状 | 原因 / 対処 |
|---|---|
| `clips: 0` | active 判定の閾値が厳しすぎ。`signals.csv` の各カラム分布を確認し `03_segment.py` の `ACTIVE_RULES` を緩める |
| クリップが極端に長い (1 本にまとまる) | `MERGE_GAP_S` を小さく (例: 0)、`HYSTERESIS_OFF` を短く (例: 4) して境界を細かくする |
| インプレイ中なのに切られる | `HYSTERESIS_OFF` を伸ばす (例: 12)、`PAD_POST_S` を増やす |
| `ffmpeg concat -c copy` で境界がズレる | h264 の GOP 境界に丸められる。`-c:v libx264` で再エンコするか、EDL 経由で NLE 側で扱う |
| Resolve で EDL 取り込み後に映像が出ない | リール名の紐付け失敗。`raw.mp4` のクリップを右クリック → Reel Name を `POKER` に手動設定 |
