# Tuning — 別動画への転用とパラメータ調整

ROI 座標と閾値は **撮影状況依存** なので、別カメラ位置 / 別会場 / 別デッキ色の動画に転用するときは調整が必要。
このドキュメントは「何を、どの順で、どう確認しながら調整するか」をまとめる。

## 調整の基本フロー

```
1. 代表フレームを目視 → ROI 座標を当てる
2. signals.csv の分布を見る → 閾値の当たりを付ける
3. segment 結果を確認 → ヒステリシスを調整
4. ハンド数粒度の希望に応じて gap merge を調整
```

## Step 1. ROI 座標を当てる

代表フレーム (例: 600s, 1800s, 3600s, 5400s, 7200s) を全解像度で抜く:

```bash
mkdir -p frames
for t in 600 1800 3600 5400 7200; do
  ./bin/ffmpeg -y -ss $t -i raw.mp4 -frames:v 1 -q:v 3 \
    frames/full_${t}s.jpg
done
```

各画像を画像ビューアで開き、以下を計測:

- **ROI_BOARD**: コミュニティカードや pot チップが置かれる中央の felt エリア
- **ROI_HERO**: ヒーローのホールカードが配られる手元エリア (POV カメラなら画面下)

座標は **320×180 ベース** (1Hz フレーム抽出時にダウンスケールしているため):

```python
# pipeline/02_signals.py
ROI_BOARD = (y0, y1, x0, x1)   # 例: (40, 130, 70, 260)
ROI_HERO  = (y0, y1, x0, x1)   # 例: (110, 180, 30, 280)
```

カメラ位置が変わっただけならこの 8 数字を直すだけでよい。

### カメラ角度別ヒント

| 角度 | ROI_HERO 配置 | 注記 |
|---|---|---|
| ヒーロー POV (低位置) | 画面下幅広 | PoC で実証済 |
| 真上俯瞰 | ヒーロー席のセクター矩形 | 最も信頼性が高い、コミュニティとホールが完全に分離 |
| 横側面 | 該当プレイヤー前方 | ROI が他席と被るので絞り込みが必要 |
| 全景 (テーブル全体) | 各プレイヤーごとに ROI 配列を作る | 拡張開発、PoC 範囲外 |

## Step 2. 色マスクの調整 (デッキ色 / 照明)

PoC の対象は **赤裏トランプ** (MUSASHI POKER ROOM 標準デッキ)。
別会場で青裏 / 黒裏のデッキだったり、照明色温度が違う場合、HSV 範囲の更新が必要。

### 色マスクの確認

任意の代表フレームで HSV 値を直接見る:

```python
.venv/bin/python <<'PY'
import cv2
img = cv2.imread('frames/full_5400s.jpg')
hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
# 画像内の特定領域の色分布を確認
roi = hsv[240:320, 60:220]   # ヒーロー赤カードがある場所 (640x360 座標)
print('H min/median/max:', roi[:,:,0].min(), int(roi[:,:,0].mean()), roi[:,:,0].max())
print('S min/median/max:', roi[:,:,1].min(), int(roi[:,:,1].mean()), roi[:,:,1].max())
print('V min/median/max:', roi[:,:,2].min(), int(roi[:,:,2].mean()), roi[:,:,2].max())
PY
```

`pipeline/02_signals.py` の `RED1` / `RED2` / `BLUE` 範囲を観測値に合わせて調整。

### デッキ色別ガイド

| デッキ裏 | HSV ターゲット |
|---|---|
| 赤 | H=0-10 ∪ 170-179, S>90, V>60 |
| 青 | H=95-130, S>80, V>60 |
| 黒 | (色マスクは効かない) → V<40 + 矩形エッジ検出に切替 |
| 緑 | H=40-80, S>80, V>60 |

黒裏デッキは色情報が落ちるので、`board_var` (輝度ばらつき) と `motion` を主シグナルにするチューニングに切り替える。

## Step 3. signals.csv の分布を見て閾値を決める

```bash
.venv/bin/python -c "
import csv, statistics as s
rows = list(csv.DictReader(open('out/signals.csv')))
for col in ['hero_red','board_red','board_blue','board_var','board_bright','motion']:
    vs = sorted(float(r[col]) for r in rows)
    p = lambda q: vs[int(q*len(vs))]
    print(f'{col:14s}  p10={p(0.1):.3f}  p50={p(0.5):.3f}  p75={p(0.75):.3f}  p90={p(0.9):.3f}  max={vs[-1]:.3f}')
"
```

経験則:
- **アクティブ閾値は p75 〜 p90 の間** に置く
- 1 本のシグナルだけだと取りこぼしが出るので、OR ロジックで複数シグナルを混ぜる
- 静止時のベースライン (p10) が 0 から十分離れているシグナルは効きが悪いので除外検討

## Step 4. 分単位ヒートマップで全体感を掴む

```bash
.venv/bin/python -c "
import csv
rows = list(csv.DictReader(open('out/signals.csv')))
def active(r):
    return (float(r['hero_red'])>0.05 or float(r['board_red'])>0.15 or
            float(r['board_blue'])>0.01 or float(r['board_bright'])>0.40 or
            float(r['motion'])>25)
b = {}
for r in rows:
    m = int(r['t'])//60
    b.setdefault(m, []).append(r)
for m in sorted(b):
    af = sum(active(r) for r in b[m])/len(b[m])
    print(f'{m:3d} {af:.2f} {\"#\"*int(af*40)}')
"
```

長い idle 区間 (積極的に切るべき) と短い空白 (在ハンド時の dead time) を視覚的に区別できる。

## Step 5. ハンド単位細切り mode

PoC のデフォルト設定は **複数ハンド連結** されやすい (1 本最大 916s)。
ハンドごとに切りたい場合は `pipeline/03_segment.py` を以下に変更:

```python
HYSTERESIS_OFF = 4    # 8 → 4 (idle 4s で IDLE 復帰)
MERGE_GAP_S    = 0    # 6 → 0 (gap で結合しない)
MIN_DURATION_S = 8    # 12 → 8 (短ハンドも保存)
```

副作用:
- ディーラーシャッフル中の数秒 idle で切れるので **クリップ数が大幅増** (体感 3-5 倍)
- 「カードを見てから降りる」だけのハンドが小クリップとして大量に残る → 編集側で削除前提

逆に **長尺セッション単位** で切りたい場合 (休憩前後だけ分ける):

```python
HYSTERESIS_OFF = 30   # 30s 連続 idle で初めて分割
MERGE_GAP_S    = 60   # 1 分以下の gap は結合
MIN_DURATION_S = 60
```

## Step 6. 音声サブシグナル追加 (将来拡張)

精度が足りない場合の打ち手:

```bash
# 音声を WAV 化
./bin/ffmpeg -y -i raw.mp4 -vn -ar 16000 -ac 1 audio.wav

# Whisper.cpp などで文字起こし (要別途インストール)
# キーワード: "コール" "レイズ" "オールイン" "フォールド" "ショウダウン"
# → 各キーワード時刻を boundary anchor として 03_segment に渡す
```

PoC 段階では未実装。視覚シグナルだけで実用十分なら不要。

## Step 7. 検証ループ

調整後は以下のループで詰める:

1. `02_signals.py` を実行
2. 分単位ヒートマップで全体感確認
3. `03_segment.py` を実行
4. 怪しい境界 (clips.csv の極端な start/end) のフレームを目視:
   ```bash
   t=931  # 確認したい秒
   cp frames_1hz/$(printf "%05d.jpg" $((t+1))) /tmp/check.jpg
   ```
5. 必要に応じて閾値再調整

数イテレーションで実用閾値に収束する。
