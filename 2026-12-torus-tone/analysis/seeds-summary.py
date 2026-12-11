# Zcode: the periodic share of the window count across start states, from tone-seeds.mjs records. ASCII only.
# Usage: python -I seeds-summary.py <records json> [<records json> ...]
import json
import sys

import numpy as np

WINDOW = 16

records = []
for name in sys.argv[1:]:
    with open(name, encoding="utf-8") as handle:
        records += [json.loads(line) for line in handle if line.strip()]

for n in sorted({r["n"] for r in records}):
    for tag in ("board", "hash"):
        rows = [r for r in records if r["n"] == n and r["tag"] == tag]
        if not rows:
            continue
        share = np.array([r["share"] for r in rows])
        var_s = np.array([r["varS"] for r in rows])
        var_per = np.array([r["varPer"] for r in rows])
        rest = var_s - var_per
        a = np.array([r["a"] for r in rows])
        b = np.array([r["b"] for r in rows])
        r2 = np.array([r["r2"] for r in rows])
        var_x = np.array([r["varX"] for r in rows])
        var_y = np.array([r["varY"] for r in rows])
        var_col = np.array([r["varCol0"] for r in rows])
        var_row = np.array([r["varRow0"] for r in rows])
        board = [r for r in rows if r["seed"] == 0x2545F491]
        note = ""
        if board:
            k1, k2 = board[0]["lines"][:2]
            note = (f"; the boards' seed: share {100 * board[0]['share']:.1f}%, lines 1 and 2 "
                    f"{100 * k1:.1f}% / {100 * k2:.1f}%")
        print(f"--- {tag} start, {n}x{n}: {len(rows)} starts")
        print(f"periodic share: mean {100 * share.mean():.1f}%, sd {100 * share.std():.1f}, "
              f"min {100 * share.min():.1f}%, median {100 * np.median(share):.1f}%, max {100 * share.max():.1f}% "
              f"(CC's estimate for a random start {100 * 2 * WINDOW / (n + WINDOW):.1f}%)")
        print(f"variance of the count: mean {var_s.mean():.2f} (min {var_s.min():.2f}, max {var_s.max():.2f}); "
              f"periodic part {var_per.mean():.2f} (min {var_per.min():.2f}, max {var_per.max():.2f}); "
              f"the rest {rest.mean():.2f} (min {rest.min():.2f}, max {rest.max():.2f})")
        print(f"regression: R^2 min {r2.min():.4f} mean {r2.mean():.4f}; column coefficient {a.mean():.4f} (min {a.min():.4f}, max {a.max():.4f}); "
              f"row coefficient {b.mean():.4f} (min {b.min():.4f}, max {b.max():.4f}); "
              f"independent cells predict {WINDOW / (n + WINDOW):.4f}")
        print(f"variance of the start's column sums {var_col.mean():.2f}, row sums {var_row.mean():.2f} "
              f"(binomial {n / 4:.2f}); variance over time of the window's column sum {var_x.mean():.1f}, "
              f"row sum {var_y.mean():.1f} (independent cells: {WINDOW * n / 4:.0f}){note}")
