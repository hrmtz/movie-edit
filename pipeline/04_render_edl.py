#!/usr/bin/env python3
"""Stage 3: render outputs.

Inputs:  out/clips.csv
Outputs: out/clips.edl       (CMX 3600 EDL for DaVinci Resolve)
         out/concat.txt      (ffmpeg concat list)
         out/clips.csv       (unchanged)
"""
import csv
from pathlib import Path

CLIPS = Path("out/clips.csv")
EDL   = Path("out/clips.edl")
CONCAT = Path("out/concat.txt")
SOURCE_FILE = "raw.mp4"
REEL_NAME = "POKER"     # CMX-3600 reel id (max 8 chars)
TITLE = "Poker In-Play"
FPS = 30


def s_to_tc(s):
    """seconds (int) → HH:MM:SS:FF (FF = frame within sec)."""
    f = int(round((s - int(s)) * FPS)) if isinstance(s, float) else 0
    s = int(s)
    h = s // 3600
    m = (s % 3600) // 60
    sec = s % 60
    return f"{h:02d}:{m:02d}:{sec:02d}:{f:02d}"


def main():
    rows = list(csv.DictReader(CLIPS.open()))
    EDL.parent.mkdir(exist_ok=True)

    # --- EDL ---
    rec = 0  # record-side cursor (seconds)
    with EDL.open("w") as fh:
        fh.write(f"TITLE: {TITLE}\nFCM: NON-DROP FRAME\n\n")
        for i, r in enumerate(rows, 1):
            s = int(r['start_s'])
            e = int(r['end_s'])
            dur = e - s
            src_in  = s_to_tc(s)
            src_out = s_to_tc(e)
            rec_in  = s_to_tc(rec)
            rec_out = s_to_tc(rec + dur)
            # video event
            fh.write(f"{i:03d}  {REEL_NAME:<8s} V     C        "
                     f"{src_in} {src_out} {rec_in} {rec_out}\n")
            # audio (stereo) event — same TC
            fh.write(f"{i:03d}  {REEL_NAME:<8s} AA    C        "
                     f"{src_in} {src_out} {rec_in} {rec_out}\n")
            fh.write(f"* FROM CLIP NAME: {SOURCE_FILE}\n\n")
            rec += dur

    # --- ffmpeg concat list ---
    with CONCAT.open("w") as fh:
        fh.write("# ffmpeg -f concat -safe 0 -i out/concat.txt -c copy out/clipped.mp4\n")
        src = Path(SOURCE_FILE).resolve()
        for r in rows:
            s = int(r['start_s'])
            e = int(r['end_s'])
            fh.write(f"file '{src}'\ninpoint {s}\noutpoint {e}\n")

    print(f"wrote {EDL}  ({len(rows)} events, total record length "
          f"{s_to_tc(rec)})")
    print(f"wrote {CONCAT}")


if __name__ == "__main__":
    main()
