"""Reads curve (a), HPP-GAS at density 1/4, off Fig. 2 of Margolus, Toffoli and Vichniac, Phys. Rev.
Lett. 56, 1694 (1986), p. 1695, from the authors' copy of the PDF, and compares it with the site
autocorrelation of this study (Section 5). Written by Claude Code; the second digitization, by Zcode, with
its own method, is zcode-mtv1986-digitize.py. The PDF read: the authors' copy, SHA-256
aad3421c35cc303d49fab4b651f44d13c7ad70edfeb0ae2be74725acde67e17c.

    python -I mtv1986-fig2-digitize.py <prl86.pdf> <article folder>

The page is rendered at 400 dpi (PyMuPDF). The axes are calibrated on the long ticks: t = 10 at column
550.5 and 100 at 973.75 (423.25 px a decade); nu = 1e-2 at row 445.5, 1e-3 at 841.5 (396 px a decade).
In every column the middle of the first dark run below row 380 is curve (a); curve (b) runs below it.
"""
import json, math, sys
import fitz

pdf, article = sys.argv[1], sys.argv[2]
page = fitz.open(pdf)[1]
r = page.rect
clip = fitz.Rect(r.width * 0.49, r.height * 0.06, r.width * 0.97, r.height * 0.42)
pix = page.get_pixmap(dpi=400, clip=clip, colorspace=fitz.csGRAY)
W, s = pix.width, pix.samples
g = lambda x, y: s[y * W + x]
x10, dec_x, y2, dec_y = 550.5, 423.25, 445.5, 396.0

def first_run(x, thr=140):
    y = 380
    while y < 1000 and g(x, y) >= thr:
        y += 1
    if y >= 1000:
        return None
    y1 = y
    while y < 1000 and g(x, y) < thr:
        y += 1
    return (y1 + y - 1) / 2

pts = []
for x in range(int(x10 + dec_x * math.log10(1.4)), int(x10 + dec_x * math.log10(26))):
    yy = first_run(x)
    if yy is not None:
        pts.append((10 ** ((x - x10) / dec_x + 1), 10 ** (-2 - (yy - y2) / dec_y)))

def fit(a, b):
    p = [(math.log(t), math.log(n)) for t, n in pts if a <= t <= b]
    mx = sum(q[0] for q in p) / len(p); my = sum(q[1] for q in p) / len(p)
    return sum((q[0] - mx) * (q[1] - my) for q in p) / sum((q[0] - mx) ** 2 for q in p)

print('slope 16-192 %.3f; octaves %s' % (fit(16, 192), ' / '.join('%.3f' % fit(a, b) for a, b in [(16, 32), (32, 64), (64, 128), (128, 192)])))
site = json.load(open(article + '/summaries/site-autocorrelation.json'))['hpp_gas|0.25']['nu']
for t in (16, 32, 64, 128, 192):
    c = min(pts, key=lambda p: abs(p[0] - t))
    ours = site[t // 2]
    print('t %3d: 1986 curve %.3e, this study %.3e, ratio %.3f' % (t, c[1], ours, ours / c[1]))
