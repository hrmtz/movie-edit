#!/usr/bin/env python3
"""Stage 1: per-second ROI signal extraction.

Reads frames_1hz/*.jpg, writes signals.csv with one row per second.
"""
import cv2
import numpy as np
import csv
import sys
from pathlib import Path

FRAMES_DIR = Path("frames_1hz")
OUT = Path("out/signals.csv")

# ROIs in 320x180 frame coords (y0, y1, x0, x1)
ROI_BOARD = (40, 130, 70, 260)   # central felt / community card / pot area
ROI_HERO  = (110, 180, 30, 280)  # lower wide strip — hero hole-card zone

# Red HSV ranges (OpenCV: H 0-179)
RED1 = (np.array([0, 90, 60]),   np.array([10, 255, 255]))
RED2 = (np.array([170, 90, 60]), np.array([179, 255, 255]))
# Card-back blue (community cards face-down)
BLUE = (np.array([95, 80, 60]),  np.array([130, 255, 255]))


def crop(img, roi):
    y0, y1, x0, x1 = roi
    return img[y0:y1, x0:x1]


def red_ratio(hsv_roi):
    m1 = cv2.inRange(hsv_roi, *RED1)
    m2 = cv2.inRange(hsv_roi, *RED2)
    m = cv2.bitwise_or(m1, m2)
    return float(m.mean() / 255.0)


def blue_ratio(hsv_roi):
    m = cv2.inRange(hsv_roi, *BLUE)
    return float(m.mean() / 255.0)


def main():
    frames = sorted(FRAMES_DIR.glob("*.jpg"))
    if not frames:
        sys.exit("no frames")
    OUT.parent.mkdir(exist_ok=True)
    prev_gray = None
    with OUT.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["t", "hero_red", "board_red", "board_blue",
                    "board_var", "board_bright", "motion"])
        for i, p in enumerate(frames):
            img = cv2.imread(str(p))
            if img is None:
                continue
            t = i  # 1Hz, frame index = seconds
            hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

            hero_hsv = crop(hsv, ROI_HERO)
            board_hsv = crop(hsv, ROI_BOARD)
            board_gray = crop(gray, ROI_BOARD)

            hero_red = red_ratio(hero_hsv)
            board_red = red_ratio(board_hsv)
            board_blue = blue_ratio(board_hsv)
            board_var = float(board_gray.std())
            board_bright = float((board_gray > 150).mean())

            if prev_gray is not None:
                motion = float(np.abs(gray.astype(np.int16) -
                                      prev_gray.astype(np.int16)).mean())
            else:
                motion = 0.0
            prev_gray = gray

            w.writerow([t, f"{hero_red:.4f}", f"{board_red:.4f}",
                        f"{board_blue:.4f}", f"{board_var:.2f}",
                        f"{board_bright:.4f}", f"{motion:.2f}"])
            if i % 1000 == 0:
                print(f"  {i}/{len(frames)}", file=sys.stderr)
    print(f"wrote {OUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
