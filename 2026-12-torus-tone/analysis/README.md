# Analysis files

Scripts and logs that carry the article's numbers beyond the table of Section 3.1. They read the run
outputs shipped with the article (`../starts.jsonl`, `../summary.json`) and the lab's repository at the
commit named in Section 7. Written by Zcode (co-author) unless marked; `article-numbers.py` corrected by Claude Code.

| file | what it does | numbers it carries |
|---|---|---|
| `prereg-verify.mjs` | recomputes every start of `../starts.jsonl` independently: its own xorshift32 in whole numbers, the lab's `referenceApplyPartition` instead of the engine, the count kept whole, two-pass variances; writes one row per start with extra diagnostics (the residual after the second-order term, its fitted coefficient) | Section 3.2: agreement to 1.2·10⁻¹¹ relative |
| `prereg-tail-cause.py` | per configuration, medians over the rows of `prereg-verify.mjs`: residual / split-half noise before and after fitting the second-order term (X − ρNW)(Y − ρNW)/(ρN²), and the fitted coefficient | Section 3.3: medians back to 0.96–1.06 at ρ = 0.25; coefficient 0.45–0.90 at ρ = 0.25 and −0.56 to 0.23 at ρ = 0.5 |
| `tail-cause-confirmatory.log` | the output of `prereg-tail-cause.py` on the confirmatory rows | as above |
| `article-numbers.py` | checks every number of Section 3 against `../summary.json` and `../starts.jsonl`, and the article's own text | Sections 3.1 and 3.3 |
| `article-numbers.log` | its output on this article | as above |
| `tone-lines.mjs` | the count the boards play (16×16 window, 64×64 lattice, the boards' start state, 10 s), folded over the torus period; the amplitude and variance share of each line k × 732.4 Hz. Written by Claude Code | Executive Summary: the octave 1464.8 Hz is the loudest line |
| `tone-lines.log` | its output | as above |
| `tone-seeds.mjs` | the periodic share of the 16×16 window count over many start states and lattice sizes, 131,072 steps per start, two start generators (the boards' xorshift32 and a hash of the cell index) | Section 4.2: per-start shares 13.5–72.3% at N = 64 |
| `seeds-64.json`, `seeds-128.json`, `seeds-256.json` | its records, one line per start | as above |
| `seeds-summary.py`, `seeds-summary.log` | the summary of those records | as above (the 64×64 lines, both generators together) |

Commands, from the lab's repository root (`node` 24, Python 3 with `numpy`):

```
node <article>/analysis/prereg-verify.mjs . <article>/starts.jsonl edge 512 verify-confirmatory.jsonl
python <article>/analysis/prereg-tail-cause.py verify-confirmatory.jsonl
python <article>/analysis/article-numbers.py <article> <article>/README.md
node <article>/analysis/tone-lines.mjs .
node <article>/analysis/tone-seeds.mjs . seeds-64.json 131072 40 64
python <article>/analysis/seeds-summary.py seeds-64.json seeds-128.json seeds-256.json
```

`verify-confirmatory.jsonl` (2.6 MB) is not shipped: the first command rebuilds it in about twelve minutes
on one core; rebuilt on 2026-12-11, it was byte-identical to the co-author's (SHA-256 `3e0facbd…`), and
`prereg-tail-cause.py` on it gave `tail-cause-confirmatory.log` byte for byte.

`seeds-64.json` was rebuilt the same way on 2026-12-11 (1.6 minutes): byte-identical (`f27433e9…`), and `seeds-summary.py` gave `seeds-summary.log` byte for byte.

Correction: `article-numbers.py` divided the bootstrap half-width by the prediction a second
time; `halfWidth` in `summary.json` is already relative to the prediction (found by Zcode).
