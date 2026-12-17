"""Zcode's digitization of curve (a), HPP-GAS at density 1/4, in Fig. 2 of Margolus, Toffoli and Vichniac,
Phys. Rev. Lett. 56, 1694 (1986), p. 1695, and its comparison with the site autocorrelation of this study.

    python -I zcode-mtv1986-digitize.py <prl86.pdf> <article folder>

The page is rendered at 400 dpi with pdftoppm and the figure is cropped as a fixed box of the page (left 0.50,
top 0.13, right 0.95, bottom 0.42). Calibration in crop pixels, read from the long ticks of the axes: t = 10 at
column 516.5 and t = 100 at column 940.5 (424 px a decade); nu = 1e-2 at row 138.0 and 1e-3 at row 533.5
(397 px a decade; larger rows are smaller nu). In every column the dark runs below row 100 down to the x axis
(row 1145) are listed; the first is curve (a), the second curve (b). A run is 3 to 14 px long; the columns
1100..1128 hold the error bar drawn near t = 250 and are skipped. A value at a lag is the median over the
columns within 0.010 of a decade of the lag. Slopes are least squares over the listed lags. Curve (b), the TM
gas, is read the same way as a control of the calibration. The script prints; it writes no file.
"""
import hashlib
import json
import math
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

pdf, article = sys.argv[1], sys.argv[2]
BOX = (0.50, 0.13, 0.95, 0.42)
Y_AXIS, X10, DX, Y_TOP, DY = 1145, 516.5, 424.0, 138.0, 397.0
FIT = [16, 20, 24, 28, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192]
ALL = FIT + [224, 256]
COMPARED = [16, 32, 64, 128, 192]

with tempfile.TemporaryDirectory() as tmp:
    prefix = Path(tmp) / "page"
    subprocess.run(["pdftoppm", "-f", "2", "-l", "2", "-r", "400", "-png", pdf, str(prefix)], check=True)
    page = Image.open(next(Path(tmp).glob("page*.png"))).convert("L")
w, h = page.size
l, t, r, b = BOX
crop = page.crop((int(l * w), int(t * h), int(r * w), int(b * h)))
px = crop.load()
width, height = crop.size


def dark(x, y):
    return px[x, y] < 140


def runs(seq):
    out, start = [], None
    for i, v in enumerate(list(seq) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            out.append((start, i - 1))
            start = None
    return out


log_t = lambda x: 1 + (x - X10) / DX
log_nu = lambda y: -2 - (y - Y_TOP) / DY


def trace(index, x_lo, x_hi):
    table = []
    for x in range(x_lo, x_hi):
        if 1100 <= x <= 1128:
            continue
        col = [(s + 100, e + 100) for s, e in runs([dark(x, y) for y in range(100, Y_AXIS - 6)])]
        col = [(s, e) for s, e in col if 3 <= e - s + 1 <= 14]
        if len(col) > index:
            s, e = col[index]
            table.append((log_t(x), log_nu((s + e) / 2)))
    return table


def at_lags(table, lags, half_width=0.010):
    out = []
    for lag in lags:
        vals = [ln for lt, ln in table if abs(lt - math.log10(lag)) <= half_width]
        if len(vals) >= 3:
            out.append((lag, statistics.median(vals)))
    return out


def slope(points):
    xs = [math.log10(lag) for lag, _ in points]
    ys = [y for _, y in points]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)


print("pdf sha256 %s" % hashlib.sha256(Path(pdf).read_bytes()).hexdigest())
print("page %d x %d px at 400 dpi, crop %d x %d px, box %s" % (w, h, width, height, BOX))
site = json.load(open(Path(article) / "summaries" / "site-autocorrelation.json"))["hpp_gas|0.25"]["nu"]
for name, index, lo, hi, lags in (("(a) HPP", 0, 340, 1240, ALL), ("(b) TM", 1, 340, 1100, FIT[:13])):
    table = trace(index, lo, hi)
    read = dict(at_lags(table, lags))
    print("curve %s: %d columns, t from %.1f to %.0f" % (name, len(table), 10 ** table[0][0], 10 ** table[-1][0]))
    print("  values: " + "; ".join("t = %d: %.4e" % (lag, 10 ** read[lag]) for lag in lags if lag in read))
    pairs = [(a, b) for a, b in ((16, 32), (32, 64), (64, 128), (128, 192), (128, 256)) if b <= lags[-1]]
    print("  octaves: " + " / ".join("%.3f" % slope([(lag, read[lag]) for lag in lags if a <= lag <= b and lag in read]) for a, b in pairs))
    if index == 0:
        print("  least squares over the 15 lags 16..192: %.3f" % slope([(lag, read[lag]) for lag in FIT if lag in read]))
        for lag in COMPARED + [224]:
            print("t %3d: 1986 curve %.4e, this study %.4e, ratio %.3f" % (lag, 10 ** read[lag], site[lag // 2], site[lag // 2] / 10 ** read[lag]))
