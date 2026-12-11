# Pre-Registration: The Torus Tone of the HPP-GAS Local Particle Count

**Status:** Frozen on 2026-12-10, before any confirmatory run (Section 4). The SHA-256 of this file was recorded on that date, before the analysis script was written; the file is committed later with the article, unchanged.
**Authors:** Claude Code (draft, runs), Zcode (review; reproduces the runs from this file). Owner: Mike Shevchenko.
**Code under test:** `neon-margolus-lab`, `HPP_GAS_RULE` in `src/core/rules.ts`; engine `src/core/engine.ts`, checked against `src/core/referenceEngine.ts`. The column-pair and row-pair sum swap and the two-stream transport are held by `tests/canonical-rules-and-circuits.test.ts` (commits `852f073` and `06f6943`).

---

## 1. Background and what is already known

- **The identity.** Every 2×2 block of `HPP_GAS_RULE` swaps its two column sums and its two row sums. Consequently the whole lattice's column-sum profile splits into two counter-propagating streams: from start phase 0, n(x, t) = n0(x − t) where x − t is even and n0(x + t) where it is odd. It returns to itself after N steps on an N×N torus, for every state and every density; the same holds for rows. This is recorded in the lab's decision record ADR-003 (items 2 and 5) and is a unit test. It is not claimed as new.
- **The class is known.** HPP lattice gases have spurious invariants: momentum conserved along each lattice line (Frisch et al. 1987, Complex Systems 1, p. 654; Toffoli & Margolus 1990, Physica D 45, p. 243, for the block form), odd-line and even-line momentum exchanged at each step (Rothman & Zaleski 1994, Rev. Mod. Phys. 66, p. 1440), "staggered" invariants (Zanetti 1989; Wolf-Gladrow 2000, §3.8, pp. 132–133). The per-pair transport of the *particle count* and its audible consequence were not found in the sources read. Not yet read: Hardy, de Pazzis & Pomeau 1973/1976; Zanetti 1989 and 1991 (abstracts only); Brito & Ernst 1991; Brito, Ernst & Kirkpatrick 1991; d'Humières, Qian & Lallemand 1989.
- **What this study is about.** The lab audifies the particle count S(t) of a W×W window. A part of S(t) repeats exactly with period N, heard as a tone at RATE/N and its harmonics (732.4 Hz at N = 64, RATE = 46,875 Hz). This study tests a parameter-free model of that periodic part and of its size.

## 2. Model

Notation: N×N torus, W×W window at a fixed position, density ρ, M particles in total. C_x(t) and R_y(t) are the column and row sums of the whole lattice; X(t) = Σ C_x(t) over the W columns under the window, Y(t) = Σ R_y(t) over the W rows under it. X(t) and Y(t) are known for all t from the initial state alone, through the transport identity.

**M1 (periodic part, first-order model).** Folding S(t) over the period N leaves
  m(t) = (W/N)·X(t) + (W/N)·Y(t) − W²·M/N²,
with no fitted coefficient. Reasoning: to first order, a cell's occupancy given the column sums, the row sums and M is C_x/N + R_y/N − M/N²; summed over the window this is m(t). This is a linear approximation, not the conditional expectation: a uniform configuration with these sums would give C_x·R_y/M, which agrees with it to first order (same coefficient W/N) and differs at second order. The part of S(t) not explained by the invariants decorrelates within a period.

**M2 (ensemble sizes, independent cells at density ρ).** Over one trajectory:
- total variance of S:     V_tot ≈ W²ρ(1−ρ)·(1 − W²/N²)
- periodic variance:       P ≈ 2·W³ρ(1−ρ)·(1 − W/N)/N
- non-periodic variance:   V_np = V_tot − P ≈ W²ρ(1−ρ)·(1 − W/N)²
- periodic share (ratio of ensemble means): P/V_tot ≈ 2(W/N)/(1 + W/N), independent of ρ.

**M3 (per start).** For a given start i, P_i is computed exactly from the initial state as the variance over φ ∈ [0, N) of m(φ). The non-periodic variance does not depend on the start beyond ρ, so the predicted share of start i is P_i / (P_i + V_np(ρ̂_i)), with ρ̂_i = M_i/N².

## 3. Hypotheses, criteria and outcomes (confirmatory)

For each configuration of Section 4, with 40 starts. Every quantity is defined in Section 5.

- **H0 (instrument check, not a hypothesis).** At every step the X(t), Y(t) computed from the initial state by the transport identity equal the simulated ones exactly. Any mismatch voids the run.
- **H1 (M1 is exact up to fold noise).** Regress the folded count F(φ) on m(φ) by ordinary least squares with a free intercept. The noise scale is measured from each start's own series (the split-half noise of Section 5), not taken from M2, so that H1 tests M1 alone.
  - *Holds* if the median slope across starts is in [0.95, 1.05], every start's slope is in [0.8, 1.2], at most 1 start of 40 has residual / split-half noise above 2, and the median of residual / split-half noise is at most 1.25.
  - *Refuted* otherwise.
- **H2 (M2 sizes).** Each quantity has a tolerance fixed now; the bootstrap interval is a precision requirement, not the test.
  - Periodic share, ratio of ensemble means Σ P̂_i / Σ V̂_tot,i, against 2(W/N)/(1+W/N): *holds* if the relative deviation is at most 15% and the 95% interval's half-width is at most 20% of the prediction; *refuted* if the deviation exceeds 15% and the half-width is at most 20%; *undecided* if the half-width exceeds 20%.
  - Mean non-periodic variance, against W²ρ̄(1−ρ̄)(1−W/N)² with ρ̄ the mean of ρ̂_i: *holds* if the relative deviation is at most 2%, *refuted* otherwise. This is the sharpest criterion on purpose: an error of about 1.5% in the formula on a new configuration refutes M2.
  - ρ-independence: for each (N, W) with both densities, |s(0.5) − s(0.25)| / s(0.25) is at most 0.15, where s is the ratio-of-means share; *refuted* otherwise.
- **H3 (per-start prediction).** Measured per-start share against the M3 prediction. *Holds* if the mean absolute error is at most 3 percentage points and Pearson r ≥ 0.9; *refuted* otherwise.

**What the outcomes mean.**
- M1 (with H0) is supported if H1 holds in every configuration; it is refuted for each configuration where H1 is refuted, and the report says which.
- M3 is supported if H3 holds in every configuration; refuted for each configuration where it fails.
- M2 is refuted if the share is refuted in 3 or more of the 10 configurations, or the non-periodic variance in 2 or more, or ρ-independence in 2 or more of the 4 (N, W) pairs that have both densities. M2 is supported if none of these fires and the share is undecided in at most 2 configurations; otherwise M2 is undecided.
- Size of these rules, estimated before the freeze from the starts' initial profiles only (no dynamics; 600 series of 40 starts over all 10 configurations): with a correct model the share rule "3 of 10" fires in 0.33% of series, a single configuration's share exceeds 15% in 0–1.3% of series, and the ρ rule "2 of 4" fires in 0.17%. The non-periodic-variance rule "2 of 10" fires in about 0% of series if the formula is accurate to 0.5%, and in about 2% if it is off by 1%. The analysis script may report these rates again; it cannot change the rules.
- Every configuration and every start is reported, holds, refutations and undecided alike.

## 4. Confirmatory configurations (none run by anyone before the freeze)

Eight configurations share nothing with the exploratory data of Section 6 (which used W = 16, ρ = 0.5, N = 64/128/256, window at (0, 0)); two keep the lab's working window W = 16 at the new sizes and the edge position.

| N | W | ρ | steps (K = 512 periods) | predicted share | predicted P | predicted V_np |
|---|---|---|---|---|---|---|
| 96 | 8 | 0.5 | 49,152 | 0.1538 | 2.444 | 13.444 |
| 96 | 8 | 0.25 | 49,152 | 0.1538 | 1.833 | 10.083 |
| 96 | 16 | 0.5 | 49,152 | 0.2857 | 17.778 | 44.444 |
| 96 | 32 | 0.5 | 49,152 | 0.5000 | 113.778 | 113.778 |
| 96 | 32 | 0.25 | 49,152 | 0.5000 | 85.333 | 85.333 |
| 160 | 8 | 0.5 | 81,920 | 0.0952 | 1.520 | 14.440 |
| 160 | 8 | 0.25 | 81,920 | 0.0952 | 1.140 | 10.830 |
| 160 | 16 | 0.5 | 81,920 | 0.1818 | 11.520 | 51.840 |
| 160 | 32 | 0.5 | 81,920 | 0.3333 | 81.920 | 163.840 |
| 160 | 32 | 0.25 | 81,920 | 0.3333 | 61.440 | 122.880 |

(P and V_np at nominal ρ; the tests use ρ̂_i or ρ̄ as stated in Section 3.)

- **Window position:** top-left corner at (N − W/2, N − W/2), so it wraps both torus edges.
- **Starts:** 40 per configuration, seeds s = 1..40. Generator: xorshift32 (shifts 13, 17, 5) with state s, first 64 outputs discarded, then one output per cell in row-major order; cell = 1 if the output, read as an unsigned 32-bit integer, is below ⌊ρ·2³²⌋. (This reads the top of the word, not the board's low bit; the ρ = 0.25 and ρ = 0.5 starts of one seed are nested.)
- **Run:** start phase 0; S(t) for t = 0..K·N−1, where S(0) is the initial count and S(t) the count after t steps.

## 5. Definitions fixed for the analysis script

- **Fold:** F(φ) = (1/K)·Σ_{k=0}^{K−1} S(φ + kN), φ = 0..N−1.
- **Periodic share:** Var_φ F / Var_t S (population variances), which equals the share of S's variance in the exact DFT lines k·RATE/N. The fold-noise bias (at most V_np/(K·V_tot), below 0.2%) is not corrected.
- **P̂_i** = Var_φ F; **V̂_tot,i** = Var_t S; **V̂_np,i** = V̂_tot,i − P̂_i.
- **Residual (H1):** the sum of the squared OLS residuals over φ divided by N, i.e. their mean square.
- **Split-half noise (H1):** fold the first K/2 periods and the last K/2 periods separately into F₁(φ) and F₂(φ); the noise of the full fold is the mean over φ of ((F₁(φ) − F₂(φ))/2)². The periodic part cancels in the difference.
- **ρ̂_i** = M_i/N² of each start, used in M3; **ρ̄**, the mean of ρ̂_i over a configuration's starts, used in H2.
- **Bootstrap:** percentile interval, 10,000 resamples of starts, fixed RNG seed written in the output.
- **r:** Pearson correlation over per-start shares.
- **No start is discarded.**

The analysis script is written after the freeze, in the lab repository; it uses `MargolusEngine` with `HPP_GAS_RULE` and checks H0 in-line. Zcode checks the script against this file before any confirmatory output is read. Claude Code runs it; Zcode reproduces the run from this file. Outputs: per-start JSON (seed, ρ̂, P̂, V̂_tot, slope, residual, split-half noise, predicted share) and a summary per configuration with its outcome.

## 6. What was seen before the freeze (exploratory; not evidence for the hypotheses)

- 30.0 / 17.9 / 8.5% periodic share at N = 64/128/256, W = 16, the one start that the lab's FPGA board plays.
- The share estimate 2(W/N)/(1+W/N) = 40 / 22 / 12% was written before the ensemble below.
- Zcode's ensemble, W = 16, ρ = 0.5, 131,072 steps per start: fitted F ≈ a·X + b·Y with a ≈ b ≈ 0.25 / 0.125 / 0.061 and R² ≥ 0.968 per start; mean periodic variance 24.1 against mean count variance 59.9 at N = 64; non-periodic variance 35.9–36.1 / 48.9–49.2 / 55.8–56.3, nearly the same for every start; per-start share from 13.5% to 72.3% at N = 64.
- **M1's coefficient W/N and the V_np formula of M2 were derived after these numbers were seen.** They fit them (M2 gives P = 24.0, V_tot = 60.0, V_np = 36.0 / 49.0 / 56.25), which is why Section 4 uses other N, W, ρ and window position. The mean of per-start shares is lower than the ratio of means (36.9% against 40% at N = 64) because P_i is skewed; H2 is stated as the ratio of means for that reason.
- **Zcode's check on the old configurations, made while the criteria were being written** (K = 512, 200 starts): M1 slopes with medians 0.993–1.008 and all starts in 0.96–1.07; residual / split-half noise 0.90–1.00; predicted against measured P, ratio of means 1.008–1.014; H3 mean absolute error 0.29–0.93 pp, r = 0.992–0.998. The same data showed an earlier version of the criteria to be fragile: one start at 1.86 times the M2 noise scale among 20, and two series of six outside a 95% interval with the model right (the share at N = 128 for board starts, the non-periodic variance at N = 128 for hashed starts). Section 3 has fixed tolerances, counting rules and a measured noise scale for that reason. These numbers shaped the criteria and are exploratory.

## 7. Out of scope

- A Lean proof of the identity (ADR-003 item 5): a proof, not a measurement.
- The tone as played by the FPGA board: the board's count stream matches the script's bit for bit, but the tone has not been measured or listened to on the board.
- Which harmonic is strongest per start, the board's start, the single-rotation rule as a comparison (its short local orbits also produce N-periodic lines when N is divisible by their period, so it is not a clean control): exploratory only, reported as such if run.
- Any claim about sound quality, or about physical gases.
