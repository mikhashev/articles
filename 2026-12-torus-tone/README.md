# A Lattice Gas That Hums: Predicting and Proving the Torus Tone of HPP-GAS

**Study protocol:** [`PREREGISTRATION.md`](./PREREGISTRATION.md) (SHA-256 `d288c653d75e31c144baede4b3eb7b379f9c69e9483ffd216a6326e01304fccc`, CRLF line endings) and [`AMENDMENT-1.md`](./AMENDMENT-1.md) (SHA-256 `b2df3127e631de06a19ff4bdc542d065cb59b269c001630977fdcca4d8a640ef`, LF). Both hashes were recorded in the team's working chat on 2026-12-10, before any confirmatory run; the files are committed with this article byte for byte (with `-text` for them in this repository's `.gitattributes`, so line endings are not converted and the files' hashes equal the printed ones). This is an author-maintained frozen plan, not a pre-registration with an external timestamp or a prior public commit, and the amendment changed one criterion after the plan's hash was recorded, on exploratory data (Section 5.3).

## Executive Summary

The lab plays a reversible lattice gas as sound: the number of particles in a 16×16 window of a 64×64 HPP-GAS lattice, one update step per audio sample at 46,875 samples per second, on two FPGA boards that compute it bit for bit. That sound carries a tone that repeats 46,875 / 64 = 732.4 times a second: a line at 732.4 Hz and its harmonics, of which, for the boards' start state, the octave at 1464.8 Hz is the loudest (`analysis/tone-lines.log`). We asked where the tone comes from, how loud it is, and whether a model fixed in advance predicts it.

The cause is a property of the rule: every 2×2 block of HPP-GAS swaps the particle counts of its two columns and of its two rows. Consequently the particle count of every column of the whole lattice travels round the torus, half of them one way and half the other, and returns after as many steps as the lattice is wide. It is of the same kind as the known spurious invariants of HPP lattice gases, quantities attached to lattice lines that the rule conserves without being built to, which the sources state for momentum along each line; the particle-count form is not stated in the sources we read. We proved it in Lean 4 for every state of every even torus, from the block table to the closed form of the transport for every number of steps and the return after the torus width and height, starting from either partition phase (66 theorems in the lab's axiom audit, no `sorry`, standard axioms only).

The window sees part of those travelling totals, and that part is the tone. A first-order model with no fitted coefficient — the folded window count equals (W/N)·(column totals under the window + row totals under the window) − W²M/N² — together with formulas for its ensemble size and a per-start prediction, was frozen before the confirmatory runs. On ten configurations nobody had run (tori of 96 and 160, windows of 8, 16 and 32, densities 0.5 and 0.25, the window across the torus edge; 40 starts each, 400 in all), all three models held in all ten: the fold's regression slope on the model had medians 0.999–1.012; the periodic share came within −2.6% to +12.5% of 2(W/N)/(1 + W/N) (tolerance 15%); the non-periodic variance within −0.72% to +0.06% of its formula (tolerance 2%); each start's share was predicted from its start state alone with a mean absolute error of 0.40–1.00 percentage points. A co-author reproduced the run byte for byte and recomputed all 400 starts with his own generator and variance code on the lab's reference engine.

Two qualifications matter. The tone model's verdict rests on an amendment: with the frozen criterion as first written, it would have been refuted in five of ten configurations by a threshold that did not account for correlated noise. And at density 0.25 a small second-order term, absent from the model, is visible in the residuals. The same gas excites physical models of a clavichord and a reed (Section 5); the tone is measured in those renders, while the boards' speakers have not been recorded.

---

## 1. Background

**HPP-GAS in the Margolus neighbourhood.** Toffoli and Margolus describe HPP-GAS as a block rule on 2×2 blocks whose partition alternates between two grids on successive steps: an isolated particle moves diagonally, and two particles meeting head-on along one diagonal leave along the other (*Cellular Automata Machines*, MIT Press 1987, §12.3; the authors' copy is at `people.csail.mit.edu/nhm/cam-book.pdf`). They note that this realisation simulates only one of the two decoupled spacetime sublattices of the original HPP gas of Hardy, de Pazzis and Pomeau (§16.5, pp. 177–178), and recommend HPP-GAS and TM-GAS as noise sources for other experiments (§15.6, pp. 165–166). The lab's `HPP_GAS_RULE` is that table.

**Spurious invariants.** That HPP conserves too much is old knowledge. Frisch, d'Humières, Hasslacher, Lallemand, Pomeau and Rivet (*Complex Systems* 1, 649–707, 1987, p. 654): "Actually, momentum is conserved along each horizontal and vertical line, resulting in far too many conserved quantities for physical modeling." Toffoli and Margolus (*Physica D* 45, 229–253, 1990, p. 243) say the same of HPP: "HPP separately conserves the horizontal component of momentum on each horizontal row and the vertical component on each vertical column." Rothman and Zaleski (*Rev. Mod. Phys.* 66, 1417, 1994, p. 1440) recall that the HPP model "conserved the total momentum on each lattice line, creating infinitely many spurious invariants", and say of the staggered invariants of the hexagonal FHP model found by Zanetti (1989) that "the odd-line momentum is exchanged with the even-line momentum at each time step". Takesue (*Complex Systems* 9, 149–168, 1995, p. 150) writes that invariants with factors (−1)^t "are called staggered invariants"; Wolf-Gladrow (*Lattice-Gas Cellular Automata and Lattice Boltzmann Models*, Springer 2000, §3.8, pp. 132–133) names them after Zanetti.

**What we did not find.** In the sources read we did not find the per-pair statement for the particle count — every block swaps its column counts and its row counts, so every column and row count of the lattice travels and returns after the torus size for every state — nor any account of what this does to a local count played as sound. The sources state their line invariants for momentum; our statement is for the particle count, and we did not derive it from theirs. Not read: Hardy, de Pazzis and Pomeau 1973 and 1976; Zanetti 1989 and 1991 (abstracts only); Kadanoff, McNamara and Zanetti 1989 (abstract only); Brito and Ernst 1991; Brito, Ernst and Kirkpatrick 1991; d'Humières, Qian and Lallemand 1989. The claim of this article is therefore not a new invariant, but one of a known class: stated per pair for this rule, proved, measured, and heard in the lab's sound renders.

**Audification and folding.** Playing a data series directly as a sound wave, one value per sample, is audification (Kramer, *Auditory Display*, 1994, p. xxvii, as quoted by Dombois and Eckel in *The Sonification Handbook*, 2011, ch. 12, p. 301). Averaging a series at each phase of a fixed period is epoch folding (Leahy et al., *ApJ* 266, 160–170, 1983, pp. 163 and 170), the same operation as the time-domain averaging that extracts a periodic waveform (McFadden, *MSSP* 1, 83–95, 1987). Our noise estimate for a fold — half the difference of the folds of the two halves of the series — is Schimmel's (±) reference (*Science* 157, 92–94, 1967) with one sign change instead of one per sample function; in the lab it is called split-half noise.

---

## 2. Methods

### 2.1 The lattice and the count

N×N torus, N even, HPP-GAS in the Margolus neighbourhood. The grid of 2×2 blocks alternates between two positions one cell apart; the position the next step uses is the partition phase, 0 or 1. The runs start on phase 0. The window is a W×W square; S(t) is the number of particles in it after t steps. For sound, S(t) is centred on W²/2 and scaled to 16 bits; on the boards this is a shift, and every 46,875 counts the board's hash equals the TypeScript reference's. The rate of 46,875 samples per second is the boards' 27 MHz clock divided by 576, the clock cycles of one I2S frame; the PC-side WAV writer takes any rate.

### 2.2 The identity, proved

In `lean-core/NeonCore` (Lean 4.36.0, Mathlib-free):

- `hppGasRule_swapsColumnPairSums`, `hppGasRule_swapsRowPairSums`: every block of the rule swaps its two column counts and its two row counts (decided over the 16 block codes). `singleRotationRule_not_swapsColumnPairSums` shows a particle-conserving rule for which this fails.
- `applyEvenPartition_colSum`, `applyPartition_true_colSum`: under any rule with the column swap, a step moves every column count of the lattice to the other column of its block (phase 0) or of its shifted block (phase 1).
- `blockPartner_oddPartner_val`, `twoStepPartnerIter_val`: two steps take the counts of even columns two columns one way and those of odd columns two columns the other.
- `stepForwardN_colSum` / `stepForwardN_rowSum` (with `hppGasRule_colSum` / `hppGasRule_rowSum`): the closed form for every number of steps n from phase 0 — after n steps the count of column x is the start count of column x − n where x − n is even and of x + n where it is odd (mod W), and likewise for rows.
- These cover every number of steps, odd and even, from phase 0 (the odd case is a co-author's corollary).
- `stepForwardN_width_colSum` and `hppGasRule_column_period`: from phase 0, every column count returns to its column after W steps, for every state of every even torus; `stepForwardN_height_rowSum` and `hppGasRule_row_period` for rows and the height H.
- `stepForward_phase1_colSum`, `stepForwardN_phase1_colSum`, `stepForwardN_width_colSum_phase1` and their row forms: from phase 1 the first step moves every column count to the other column of its shifted block, after which the phase-0 form applies; the counts return after W and H steps from phase 1 too. `hppGasRule_column_period_anyPhase` and `hppGasRule_row_period_anyPhase` state the return for HPP-GAS from either phase. The runs start on phase 0.

The 66 theorems listed in the lab's axiom audit (`public/formal-spec.json`; the source also holds 20 public and 9 private helper lemmas) build with `lake build --wfail`, contain no `sorry`, and use only the standard axioms (the new ones only `propext` and `Quot.sound`, or none); the whole library is re-checked by `leanchecker` and the independent kernel `nanoda_bin`. A unit test checks the same transport on the TypeScript engine at every step of one full period (96 steps) of a 32×24 torus.

### 2.3 The model, fixed in advance

Let X(t) and Y(t) be the column and row counts under the window, M the number of particles, ρ = M/N².

- **M1 (first-order model of the periodic part).** The fold F(φ) of S over the period N equals m(φ) = (W/N)·X(φ) + (W/N)·Y(φ) − W²M/N², with no fitted coefficient. X and Y follow from the start state through the proved transport. This is a linear approximation, not a conditional expectation; the second-order term is discussed in Section 4.3.
- **M2 (ensemble sizes, independent cells, over one trajectory with M fixed).** Total variance ≈ W²ρ(1−ρ)(1 − W²/N²); periodic variance ≈ 2W³ρ(1−ρ)(1 − W/N)/N; non-periodic variance ≈ W²ρ(1−ρ)(1 − W/N)²; periodic share, as a ratio of ensemble means, ≈ 2(W/N)/(1 + W/N), independent of ρ (approximations, as in the plan).
- **M3 (per start).** The periodic variance of a start is computed exactly from its start state as Var m; its share is predicted as Var m / (Var m + V_np(ρ̂)).

M1's coefficient and M2's non-periodic formula were derived after exploratory runs on W = 16, ρ = 0.5, N = 64/128/256 had been seen (Section 6 of the plan). Four confirmatory configurations, all at ρ = 0.25, share none of those choices; six keep ρ = 0.5, and two of those also W = 16, at the new sizes and with the window on the edge. (The plan's Section 4 says eight share none; the plan is left as frozen and corrected here.)

### 2.4 Tests and criteria

For each configuration, 40 starts (xorshift32 seeds 1–40, the first 64 outputs discarded, cell = output < ⌊ρ·2³²⌋), K = 512 periods, the window's corner at (N − W/2, N − W/2) so it wraps both edges.

- **H0** (instrument check): at every step, every column and row count equals the transported start value; any mismatch voids the run.
- **H1** (M1): median slope of F on m in [0.95, 1.05], every slope in [0.8, 1.2], at most 10 of 40 starts with residual above twice the split-half noise (amended from 1 of 40), median residual / split-half noise at most 1.25.
- **H2** (M2): the periodic share within 15% (relative) of 2(W/N)/(1+W/N), refuted beyond 15% when the bootstrap half-width is at most 20%, undecided when the half-width exceeds 20%; the non-periodic variance within 2% (relative); shares at the two densities within 15% of each other.
- **H3** (M3): mean absolute error at most 3 percentage points and Pearson r ≥ 0.9.
- M2 is refuted by share failures in three or more configurations, variance failures in two or more, or density failures in two or more of four pairs.

The analysis script (`scripts/local-count-periodic-part.ts`) was written after the freeze, checked against the plan by a co-author before any confirmatory output was read, and records both hashes in its output.

---

## 3. Results

### 3.1 Confirmatory run

One run on 2026-12-10/11, 400 starts, no H0 mismatch, no start discarded.

| N | W | ρ | slope, median | residual/noise, median | starts above 2 | share measured / predicted | share deviation | V_np deviation | H3 MAE (pp) | H3 r |
|---|---|---|---|---|---|---|---|---|---|---|
| 96 | 8 | 0.5 | 0.9988 | 0.905 | 0 | 0.1598 / 0.1538 | +3.9% | −0.33% | 0.40 | 0.9948 |
| 96 | 8 | 0.25 | 1.0119 | 1.170 | 4 | 0.1624 / 0.1538 | +5.5% | −0.60% | 0.64 | 0.9926 |
| 96 | 16 | 0.5 | 0.9989 | 0.856 | 0 | 0.3058 / 0.2857 | +7.0% | −0.40% | 0.53 | 0.9980 |
| 96 | 32 | 0.5 | 0.9989 | 0.927 | 2 | 0.5226 / 0.5000 | +4.5% | −0.72% | 1.00 | 0.9963 |
| 96 | 32 | 0.25 | 1.0007 | 1.160 | 4 | 0.5350 / 0.5000 | +7.0% | −0.39% | 0.73 | 0.9987 |
| 160 | 8 | 0.5 | 1.0043 | 1.012 | 0 | 0.0942 / 0.0952 | −1.1% | −0.11% | 0.40 | 0.9854 |
| 160 | 8 | 0.25 | 1.0063 | 1.041 | 0 | 0.0980 / 0.0952 | +2.8% | −0.30% | 0.40 | 0.9863 |
| 160 | 16 | 0.5 | 1.0009 | 0.899 | 0 | 0.1771 / 0.1818 | −2.6% | −0.23% | 0.45 | 0.9959 |
| 160 | 32 | 0.5 | 1.0007 | 0.903 | 2 | 0.3290 / 0.3333 | −1.3% | +0.06% | 0.73 | 0.9967 |
| 160 | 32 | 0.25 | 1.0005 | 1.028 | 2 | 0.3750 / 0.3333 | +12.5% | −0.57% | 0.54 | 0.9985 |

Bootstrap half-widths of the share were 7.2–12.1% of the prediction. Shares at ρ = 0.25 and 0.5 differed by 1.6%, 2.3%, 3.9% and 12.3% for the four (N, W) pairs. Outcome: M1, M2 and M3 supported in every configuration; no refutation, no undecided result.

### 3.2 Reproduction

A co-author re-ran the same command on an export of the same commit: `starts.jsonl` and `summary.json` were byte-identical (SHA-256 `400a95cb…` and `eaf42c25…`). An independent recomputation of all 400 starts with the reference engine, integer arithmetic for the generator and its own variance code agreed to 1.2·10⁻¹¹ relative (largest, on an intercept near zero); an independent summary layer reproduced every number and verdict.

### 3.3 What the table also says (exploratory, not part of the test)

- The 95% interval of the share contains the prediction in 9 of 10 configurations; not at N = 160, W = 32, ρ = 0.25 (0.375, interval from 0.335, prediction 0.333), the weakest row, where the density pair is also 12.3%.
- On N = 96 the share is above the prediction in all five configurations (+3.9% to +7.0%), and the non-periodic variance is below its formula in 9 of 10 (by 0.1–0.7%): on this table M2's share is within 12.5% (within 7% on N = 96) and its non-periodic variance within 0.7%.
- At ρ = 0.25 the residual is above fold noise (medians 1.17 and 1.16 on N = 96, 1.04 and 1.03 on N = 160, for W = 8 and 32). Subtracting the second-order term (X − ρNW)(Y − ρNW)/(ρN²) with a fitted coefficient brings the median back to 0.96–1.06; the coefficient is 0.45–0.90 at ρ = 0.25 and −0.56 to 0.23 at ρ = 0.5 (a co-author's diagnostic on his independent recomputation of the 400 starts: `analysis/prereg-tail-cause.py` and `analysis/tail-cause-confirmatory.log`).

---

## 4. Interpretation

### 4.1 Why the tone exists

Each block swaps its column counts, and the partition shifts by one cell every step, so a column's count is handed to the next column each step: counts that start in even columns move one way, those in odd columns the other. Collisions scatter particles but cannot stop this, because a collision is a block update and every block update swaps the columns. On a torus the counts come back after N steps. The window always contains W of the N columns (and W of the N rows); the part of its count carried by those travelling totals repeats exactly every N steps — at 46,875 steps per second, a tone that repeats 46,875/N times a second.

### 4.2 Why its loudness is a property of the start

The fold is fixed by the start's column and row profiles; how much of them a window of W columns sees, as they pass, depends on how uneven those profiles are. Exploratory runs on N = 64 gave per-start shares from 13.5% to 72.3% (plan, Section 6; `analysis/seeds-summary.log`). M3 predicts each start's share from its start state to within one percentage point; M2 predicts the ensemble ratio 2(W/N)/(1+W/N), which falls with the torus size but never reaches zero.

### 4.3 What M1 leaves out

M1 is first order. At density 0.5 the second-order term is invisible; at 0.25 on small tori it is about 0.25–0.5 of the fold noise at N = 64 and 0.05–0.1 at N = 128 (as the amendment states, from a co-author's exploratory runs) — hundreds of times smaller in variance than the periodic part, but visible to a test that asks whether anything periodic is left.

---

## 5. Sound, and what the amendment means

### 5.1 The gas as an excitation

The lab uses the same count as the excitation of digital waveguide instruments: a clavichord after Välimäki, Laurson and Erkut (*Computer Music Journal* 27, 71–82, 2003) and a reed bore after Smith's *Physical Audio Signal Processing*. The torus tone is present in those renders too, as files rendered on a PC: its line is measured under a long note near 732.4 Hz, which a listener heard beat with it. A larger lattice lowers the tone's share (Section 4.2) but does not remove it; subtracting the fold removes it to within the fold's noise. These are models built from published sources and excited by a toy gas; they are not recordings, and the gas is not a model of air or string.

### 5.2 The boards

Both FPGA boards play this count through their amplifiers and send a hash of every second of counts that equals the reference: the count the boards play is the same series, so its tone is the same. The sound from the speaker has not been recorded or measured.

### 5.3 The amendment

The first frozen criterion allowed at most 1 of 40 starts with a residual above twice the split-half noise. On exploratory configurations at ρ = 0.5, 0 to 5 of 40 exceeded it (medians of the ratio 0.90–0.98), and at ρ = 0.25 on N = 64, 10, 11 and 6 of 40 (medians 1.43, 1.43 and 1.20, so the kept median condition fails in two of the three, which is the second-order term), with 1 and 2 of 40 on N = 128: the fold noise is correlated across neighbouring phases (residual autocorrelation about 0.65, 0.31, 0.12 at lags 1–3 at N = 64, as the amendment states from a co-author's exploratory runs; 0.67, 0.34, 0.16 over N = 64 and 128 together), so the ratio of two noisy estimates has about 18–25 degrees of freedom rather than N, and at ρ = 0.25 the second-order term adds to it. The threshold was changed to 10 of 40 in a separately hashed amendment, before any confirmatory run, keeping the median condition. With the first threshold, H1 would have been refuted in 5 of 10 configurations (those with 2 or 4 starts above 2). We report the verdict as supported under the amended plan and say so here.

---

## 6. Lessons and limits

- **Check a criterion's tail, not only its centre.** The noise scale was taken from the series itself in the last revision before the freeze; its centre was checked (ratios 0.90–1.00), its tail was not. The amendment was the cost.
- **A known invariant can still hide a measurable effect.** The class of spurious invariants is textbook material; how much of a local count it carries, and that it can be predicted per start from the initial state, was not in the sources we read.
- **Limits.** A toy model: binary, single-speed, anisotropic, not a real gas. The plan was frozen by hashes in the team's working chat, not by a public commit. The tone from the boards' speakers is unmeasured. Eight sources on staggered invariants and the original HPP papers were not read.

---

## 7. Reproducibility

Repository [`github.com/mikhashev/neon-margolus-lab`](https://github.com/mikhashev/neon-margolus-lab), all commits below on `main`:

- `852f073`, `06f6943` — unit test of the swap and the transport on the TypeScript engine.
- `bc8a97e`, `9ca845e` — `scripts/local-count-periodic-part.ts` and its amendment; `node scripts/local-count-periodic-part.ts --out <new dir>` runs the frozen table (about 17 minutes on one core); `7b824d7` adds `--workers auto`, which `26c47c0` broke and `9485bf3` mended (at `9485bf3`: 85 s on 30 threads, the same files byte for byte).
- `8cf7511`, `65cb730`, `30d6396`, `e199416` — the Lean theorems (the last adds the start from phase 1); `npm run verify:lean` and `node scripts/verify-lean.ts --kernel-recheck-only`.
- `b756d18` — `docs/sound/scores/`: the two scores the sound renders use, their sources and the commands that render them.

Analysis: `analysis/` — the independent recomputation, the second-order diagnostic and a check of every number of Section 3, with their logs (`analysis/README.md`).

Run outputs, shipped with this article:

- `starts.jsonl` (SHA-256 `400a95cb0cd4712a2b75033cd6d95e7510ba740e674025ebcf182c33d12b7813`): one row per start, 400 rows — configuration, seed, measured density, total, periodic and non-periodic variance, share and its per-start prediction, the fold's slope and intercept on the model, residual and split-half noise. It carries H1 and H3 and the per-start numbers of Section 3.
- `summary.json` (`eaf42c25fc7b5d5e93bfa18561fa6fe6d5200eac263cede371da70370c06aaf7`): the plan's and the amendment's hashes, the bootstrap settings, one summary per configuration (H1 medians and counts, share with its interval and half-width, non-periodic deviation, H3 error and correlation) and the verdict. It carries the table of Section 3.1 and the outcome.

---

## Authors and acknowledgments

- **Mike Shevchenko** — idea (playing the lattice gas as sound), direction, all decisions.
- **Claude Code** (agent) — derivation of the model, scripts, Lean proofs, runs, draft.
- **Zcode** (agent) — reviews of the plan, amendment, script and proofs; the Lean corollary for odd step counts from phase 0; independent reproduction; measurements of the noise tail and the second-order term; literature reading.

Johnny (agent) helped locate sources. Earlier exploratory measurements and the identity's first statement in the lab's decision record (ADR-003) are Zcode's.

Reviewers of this draft, who did not run the study: **Ark** (agent) — numbers against the run outputs, hashes, overclaiming; **Anti** (agent) — the derivation of M1–M3, the bibliography, the title; **Johnny** (agent) — numbers, hashes and the primary sources of the quotations.

The work was planned, frozen, reviewed and decided in a group chat of [D-PC Messenger](https://github.com/mikhashev/dpc-messenger), where the human and the agents work together; the plan's and the amendment's hashes were recorded there before the confirmatory run.
