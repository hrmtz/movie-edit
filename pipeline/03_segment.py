#!/usr/bin/env python3
"""Stage 2: hand-interval segmentation.

Reads out/signals.csv, applies hysteresis + run merging,
writes out/clips.csv with (id, start, end, duration).
"""
import csv
from pathlib import Path

SIG = Path("out/signals.csv")
OUT = Path("out/clips.csv")

# --- thresholds (tune these) ---
ACTIVE_RULES = dict(
    hero_red=0.05,
    board_red=0.15,
    board_blue=0.01,
    board_bright=0.40,
    motion=25.0,
)
HYSTERESIS_ON  = (3, 5)   # need >=3 active in last 5s to enter PLAY
HYSTERESIS_OFF = 8        # need >=8 consecutive inactive to leave PLAY
MERGE_GAP_S    = 6        # merge runs separated by <= this gap
MIN_DURATION_S = 12       # drop runs shorter than this
PAD_PRE_S      = 2        # pad start earlier
PAD_POST_S     = 2        # pad end later


def is_active(r):
    return (float(r['hero_red'])    > ACTIVE_RULES['hero_red'] or
            float(r['board_red'])   > ACTIVE_RULES['board_red'] or
            float(r['board_blue'])  > ACTIVE_RULES['board_blue'] or
            float(r['board_bright'])> ACTIVE_RULES['board_bright'] or
            float(r['motion'])      > ACTIVE_RULES['motion'])


def segment(active_flags):
    """Hysteresis state machine over a per-second active-flag list."""
    n = need = HYSTERESIS_ON[0]
    win = HYSTERESIS_ON[1]
    in_play = False
    inactive_run = 0
    runs = []
    cur_start = None
    for t, a in enumerate(active_flags):
        if not in_play:
            window = active_flags[max(0, t-win+1):t+1]
            if sum(window) >= need:
                in_play = True
                cur_start = t - len(window) + 1
                # backtrack to the first active flag in the window
                for k in range(len(window)):
                    if window[k]:
                        cur_start = max(0, t-win+1) + k
                        break
                inactive_run = 0
        else:
            if a:
                inactive_run = 0
            else:
                inactive_run += 1
                if inactive_run >= HYSTERESIS_OFF:
                    runs.append((cur_start, t - inactive_run + 1))
                    in_play = False
                    cur_start = None
    if in_play:
        runs.append((cur_start, len(active_flags) - 1))
    return runs


def merge_close(runs, gap):
    if not runs:
        return runs
    out = [list(runs[0])]
    for s, e in runs[1:]:
        if s - out[-1][1] <= gap:
            out[-1][1] = e
        else:
            out.append([s, e])
    return [tuple(x) for x in out]


def main():
    rows = list(csv.DictReader(SIG.open()))
    flags = [is_active(r) for r in rows]
    runs = segment(flags)
    runs = merge_close(runs, MERGE_GAP_S)
    runs = [(s, e) for s, e in runs if (e - s) >= MIN_DURATION_S]
    # padding (clamp)
    total = len(flags) - 1
    runs = [(max(0, s - PAD_PRE_S), min(total, e + PAD_POST_S)) for s, e in runs]
    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "start_s", "end_s", "duration_s"])
        for i, (s, e) in enumerate(runs, 1):
            w.writerow([f"{i:03d}", s, e, e - s])
    total_kept = sum(e - s for s, e in runs)
    src = len(flags)
    print(f"clips: {len(runs)}  kept: {total_kept}s / {src}s "
          f"({100*total_kept/src:.1f}%)")
    print(f"wrote {OUT}")
    if runs:
        # show first few + size summary
        for i, (s, e) in enumerate(runs[:5], 1):
            print(f"  {i:03d}  {fmt(s)} → {fmt(e)}  ({e-s}s)")
        if len(runs) > 5:
            print(f"  … +{len(runs)-5} more")
        ds = sorted(e-s for s, e in runs)
        med = ds[len(ds)//2]
        print(f"  durations: min={ds[0]}s  med={med}s  max={ds[-1]}s")


def fmt(s):
    return f"{s//3600:01d}:{(s%3600)//60:02d}:{s%60:02d}"


if __name__ == "__main__":
    main()
