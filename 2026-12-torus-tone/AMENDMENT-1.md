# Amendment 1 to the Pre-Registration "The Torus Tone of the HPP-GAS Local Particle Count"

**Amends:** the frozen file with SHA-256 `d288c653d75e31c144baede4b3eb7b379f9c69e9483ffd216a6326e01304fccc`, which stays unchanged.
**Status:** Frozen on 2026-12-10, before any confirmatory run (Section 4 of the frozen file); the SHA-256 of this amendment was recorded on that date, before the first confirmatory run, as the frozen file's was. No configuration of the frozen table had been run by anyone when it was written.
**Authors:** Claude Code (draft, runs), Zcode (review; the measurements of the tail below are his, re-checked in part by Claude Code). Owner: Mike Shevchenko.

## The change

In Section 3, H1, "at most 1 start of 40 has residual / split-half noise above 2" is replaced by "at most 10 starts of 40 have residual / split-half noise above 2". Nothing else changes; in particular the fourth condition of H1, a median of residual / split-half noise of at most 1.25, stays as frozen.

## Why

The ratio residual / split-half noise is a ratio of two noisy estimates. The fold noise is correlated across neighbouring phases (lag 1–3 autocorrelation of the residual about 0.65, 0.31, 0.12 of its mean square at N = 64), so the ratio has about 18 effective degrees of freedom at N = 64 and 25 at N = 128, not N, and a ratio above 2 is common. At ρ = 0.25 on small tori a second contribution adds to it: a small periodic term that M1 leaves out, about half of it proportional to the second-order term (X − ρNW)(Y − ρNW)/(ρN²), of about 0.25–0.5 of the fold noise at N = 64 and 0.05–0.1 at N = 128. In variance it is hundreds of times smaller than the periodic part. The threshold "at most 1 of 40" had been carried over from the earlier noise scale (the M2 formula), under which no start of 200 exceeded 2.

Under a model of the ratio with 18–21 degrees of freedom and an added term of up to 20% of the noise, the chance that "at most 10 of 40" fires with M1 otherwise right is about 1–2% per configuration ("at most 7": 11–21%; "at most 9": 2–5%; "at most 11": 0.2–0.8%). The median condition is kept because it tests exactly the second-order term found at ρ = 0.25: if it fires in the table, that is a result to report with its size, not a calibration error.

## What was seen before the change (exploratory)

The analysis script was checked against the frozen file and run on configurations outside the frozen table: window on the edge, 512 periods, 40 starts; "above 2" counts starts with residual / split-half noise above 2, "median" is the median of that ratio.

- ρ = 0.5. N = 64: W = 8, 5 of 40, median 0.96; W = 16, 2 of 40, 0.92; W = 32, 2 of 40, 0.90. N = 128: W = 8, 0 of 40, 0.96; W = 32, 2 of 40, 0.97. With the window at the origin: N = 64, W = 16, 4 of 40, 0.98; N = 128, W = 16, 2 of 40, 0.96.
- ρ = 0.25. N = 64: W = 8, 10 of 40, median 1.43; W = 16, 11 of 40, 1.43; W = 32, 6 of 40, 1.20. N = 128: W = 8, 1 of 40, 1.01; W = 32, 2 of 40, 1.02.
- Slopes 0.92–1.07 throughout, medians 0.99–1.01.

These runs also printed the outcomes of the share, the non-periodic variance and H3; they were seen and were not used for this change.

This change was made after the frozen file's hash was recorded and on exploratory data; the article states both.
