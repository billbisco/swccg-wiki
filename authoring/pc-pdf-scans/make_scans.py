#!/usr/bin/env python3
"""make_scans.py <scans.tsv> <pdf_dir> <media_out> : render each deck's sheet page(s) at 130 dpi, stack, save PNG (grayscale)."""
import subprocess, sys, tempfile, os
from pathlib import Path
from PIL import Image, ImageStat


def upright(im, path):
    """Return the page upright. pdftoppm already applies the PDF's /Rotate, so the render is kept unless OCR reads
    clearly more words with the page turned. Fixed 2026-12-03 (swccg-guild/work#1414): the old version trusted
    tesseract OSD (--psm 0) at confidence > 3 and a logo-corner darkness test; OSD said "Rotate: 180" (conf 5.9) on
    upright handwritten PC deck sheets, so upright pages were uploaded upside down (e.g. 2009 MPC Day 1 p85).
    Rule now: count confidently read words (tesseract --psm 11, conf >= 60, 3+ letters or a line number "12.")
    at 0 and 180 degrees, and at 90/270 when both are low. Turn only when another angle reads at least twice as many
    words and 10 more. Anything else stays as rendered and is logged as UNSURE for an eye check."""
    import os, re, subprocess, sys, tempfile
    def words(img):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "o.png"); img.save(p)
            out = subprocess.run(["tesseract", p, "-", "--psm", "11", "tsv"], capture_output=True, text=True, timeout=120).stdout
        n = 0
        for line in out.splitlines()[1:]:
            f = line.split("\t")
            if len(f) == 12 and f[11].strip() and float(f[10]) >= 60:
                t = f[11].strip(".,:;!?'\"()")
                if re.fullmatch(r"[A-Za-z][a-z]{2,}|[A-Z]{3,}", t) or re.fullmatch(r"\d{1,2}[.,]", f[11]): n += 1
        return n
    s = {0: words(im)}
    s[180] = words(im.rotate(180))
    if max(s.values()) < 15:
        s[90] = words(im.rotate(-90, expand=True)); s[270] = words(im.rotate(-270, expand=True))
    best = max(s, key=s.get)
    if best != 0 and s[best] >= 2 * s[0] + 10:
        print(f"ROTATE {best} {path} scores={s}", file=sys.stderr)
        return im.rotate(-best, expand=True)
    if best != 0 or s[0] < 15:
        print(f"UNSURE {path} scores={s} (kept as rendered; look at it)", file=sys.stderr)
    return im
tsv, pdfdir, outd = sys.argv[1:4]
Path(outd).mkdir(parents=True, exist_ok=True)
for line in open(tsv, encoding="utf-8").read().splitlines():
    if not line.strip(): continue
    name, pdf, pages = line.split("\t")
    dst = Path(outd) / name
    if dst.exists(): continue
    ims = []
    with tempfile.TemporaryDirectory() as td:
        for p in pages.split(","):
            subprocess.run(["pdftoppm", "-r", "130", "-gray", "-f", p, "-l", p, "-png", os.path.join(pdfdir, pdf), f"{td}/x{p}"], check=True,
                           stderr=subprocess.DEVNULL)
            f = sorted(Path(td).glob(f"x{p}*.png"))[0]
            ims.append(upright(Image.open(f).convert("L"), f))
        w = max(i.width for i in ims); h = sum(i.height for i in ims)
        canvas = Image.new("L", (w, h), 255); y = 0
        for i in ims:
            canvas.paste(i, (0, y)); y += i.height
        canvas.save(dst, optimize=True)
print("ok")
