# Zcode: why the residual exceeds the split-half noise, per configuration. Reads the rows of prereg-verify.mjs.
#   ratio                     residual / split-half noise, as the script computes it
#   after second order        the same after the residual is fitted on (X - rho W)(Y - rho W) / (rho N^2)
#   slope on second order     the fitted coefficient (1 would be the product-form closure)
#   quarter products          mean products of two quarters' residual series over the noise, for quarters
#                             0, 1 and 2 apart: equal at every separation for a periodic part, falling for a
#                             slowly decaying one, about 0 for noise
#   even-odd / halves         the even-against-odd split's noise over the first-against-second half's
# Usage: python -I prereg-tail-cause.py <verify jsonl> [<verify jsonl> ...]
import json
import sys

import numpy as np

rows = []
for name in sys.argv[1:]:
    with open(name, encoding="utf-8") as handle:
        rows += [json.loads(line) for line in handle if line.strip()]
groups = {}
for r in rows:
    groups.setdefault((r["size"], r["window"], r["density"], r["windowAt"]), []).append(r["mine"])
print("N    W   rho  window  starts  ratio  after  slope2nd  var2nd/noise  q0    q1    q2    own   eo/halves")
for (n, w, rho, window), g in sorted(groups.items()):
    m = lambda key: float(np.median([x[key] for x in g]))  # noqa: E731
    q = [float(np.median([x["quarterProductsOverNoise"][i] for x in g])) for i in range(3)]
    print(f"{n:<4} {w:<3} {rho:<4} {window:<6} {len(g):<7} {m('residual') / m('splitHalfNoise') if False else np.median([x['residual'] / x['splitHalfNoise'] for x in g]):6.3f} "
          f"{m('ratioAfterSecondOrder'):6.3f} {m('secondOrderSlope'):9.3f} {m('secondOrderVarianceOverNoise'):13.3f} "
          + " ".join(f"{v:5.2f}" for v in q) + f"  {m('quarterOwnOverNoise'):5.2f}  {m('evenOddNoiseOverHalfNoise'):.3f}")
