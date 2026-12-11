# Zcode: every number of the article's Section 3 against summary.json and starts.jsonl of the confirmatory run.
# CC, 2026-12-11: the half-width was divided by the prediction a second time (Zcode found it); halfWidth is already relative.
#   usage: python -I article-numbers.py <run folder> <article README.md>
import json
import re
import sys

run, article = sys.argv[1:3]
sys.stdout.reconfigure(encoding="utf-8")
s = json.load(open(f"{run}/summary.json", encoding="utf-8"))
text = open(article, encoding="utf-8").read()
ascii_minus = lambda v: v.replace("\u2212", "-")  # the article sets negative numbers with the typographic minus

rows = [json.loads(l) for l in open(f"{run}/starts.jsonl", encoding="utf-8") if l.strip()]
print(f"starts.jsonl: {len(rows)} rows; keys of a row: {sorted(rows[0].keys())}")
h0_keys = [k for k in rows[0] if "h0" in k.lower() or "mismatch" in k.lower()]
for k in h0_keys:
    print(f"  {k}: distinct values {sorted({r[k] for r in rows})}")

# the article's table rows
table = re.findall(r"^\| (96|160) \| (8|16|32) \| (0\.5|0\.25) \| (.+) \|$", text, re.M)
print(f"article table: {len(table)} rows")
ok_all = True
half, contains, mae, r_, slopes = [], [], [], [], []
for (n, w, rho, rest) in table:
    cells = [c.strip() for c in rest.split("|")]
    slope_a, ratio_a, above_a, share_a, sharedev_a, vnp_a, mae_a, r_a = (ascii_minus(c.strip()) for c in rest.split("|"))
    n, w, rho = int(n), int(w), float(rho)
    c = next(x for x in s["summaries"] if x["size"] == n and x["window"] == w and x["density"] == rho)
    got = {
        "slope": f"{c['h1']['medianSlope']:.4f}",
        "ratio": f"{c['h1']['medianRatio']:.3f}",
        "above": str(c["h1"]["startsAboveTwo"]),
        "share": f"{c['share']['measured']:.4f} / {c['share']['predicted']:.4f}",
        "sharedev": f"{100 * c['share']['deviation']:+.1f}%",
        "vnp": f"{100 * c['nonPeriodic']['deviation']:+.2f}%",
        "mae": f"{100 * c['h3']['meanAbsoluteError']:.2f}",
        "r": f"{c['h3']['pearson']:.4f}",
    }
    want = {"slope": slope_a, "ratio": ratio_a, "above": above_a, "share": share_a, "sharedev": sharedev_a, "vnp": vnp_a, "mae": mae_a, "r": r_a}
    diffs = [k for k in want if want[k] != got[k]]
    ok_all &= not diffs
    print(f"  N={n} W={w} rho={rho}: " + ("all 8 cells equal" if not diffs else "DIFFER: " + "; ".join(f"{k}: article {want[k]} vs file {got[k]}" for k in diffs)))
    half.append(100 * c["share"]["halfWidth"])  # halfWidth is already relative to the prediction
    lo, hi = c["share"]["interval"]
    contains.append((n, w, rho, lo <= c["share"]["predicted"] <= hi, lo, c["share"]["predicted"]))
    mae.append(100 * c["h3"]["meanAbsoluteError"])
    r_.append(c["h3"]["pearson"])
    slopes.append(c["h1"]["medianSlope"])
print(f"table as a whole: {'equal' if ok_all else 'DIFFERENCES'}")
print(f"slope medians: {min(slopes):.4f}..{max(slopes):.4f} (article: 0.999-1.012)")
devs = [100 * c["share"]["deviation"] for c in s["summaries"]]
print(f"share deviations: {min(devs):+.1f}%..{max(devs):+.1f}% (article: -2.6% to +12.5%)")
v = [100 * c["nonPeriodic"]["deviation"] for c in s["summaries"]]
print(f"V_np deviations: {min(v):+.2f}%..{max(v):+.2f}% (article: -0.72% to +0.06%); below the formula in {sum(1 for x in v if x < 0)} of 10, magnitudes {min(abs(x) for x in v):.2f}..{max(abs(x) for x in v):.2f}% (article: 9 of 10, by 0.1-0.7%)")
print(f"H3 MAE: {min(mae):.2f}..{max(mae):.2f} pp (article: 0.40-1.00); r: {min(r_):.4f}..{max(r_):.4f}")
print(f"bootstrap half-width as % of the prediction: {min(half):.1f}..{max(half):.1f}% (article: 7.2-12.1%)")
for n, w, rho, inside, lo, p in contains:
    if not inside:
        print(f"95% interval misses the prediction at N={n} W={w} rho={rho}: interval from {lo:.4f}, prediction {p:.4f} (article: 0.375, from 0.335, 0.333)")
print(f"interval contains the prediction in {sum(1 for x in contains if x[3])} of 10 (article: 9 of 10)")
print("density pairs: " + ", ".join(f"N={p['size']} W={p['window']}: {100 * p['deviation']:.1f}% {p['outcome']}" for p in s["verdict"]["densityPairs"]) + " (article: 1.6, 2.3, 3.9, 12.3%)")
print(f"verdict: {s['verdict']['m1']}, {s['verdict']['m2']}, {s['verdict']['m3']}; counts {s['verdict']['counts']}")
above = {f"({c['size']},{c['window']},{c['density']})": c["h1"]["startsAboveTwo"] for c in s["summaries"]}
print(f"configurations with any start above 2: {sum(1 for x in above.values() if x > 0)} of 10, values {sorted(x for x in above.values() if x > 0)} (article: 5 of 10, those with 2 or 4)")
med = {(c["size"], c["window"]): round(c["h1"]["medianRatio"], 3) for c in s["summaries"] if c["density"] == 0.25}  # CC: keyed by window too, two windows per size
print(f"medians of residual / noise at rho = 0.25: {med} (article: 1.17 and 1.16 on N = 96, 1.04 and 1.03 on N = 160, windows 8 and 32)")
n96 = [100 * c["share"]["deviation"] for c in s["summaries"] if c["size"] == 96]
print(f"share deviations on N = 96: {n96} (article: all above, +3.9% to +7.0%)")
