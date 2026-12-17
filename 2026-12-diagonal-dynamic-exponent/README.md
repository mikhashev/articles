# Line Momentum Without the Anomaly: HPP-GAS at Quarter and Half Filling, from Sound Modes to the 1986 Correlation Function

**Study protocols.** Three plans, each frozen by its SHA-256 recorded in the team's working chat before the runs it governs, and committed on the lab repository's branch `diagonal-dynamic-exponent`, not on `main`. They are author-maintained frozen plans, not pre-registrations with an external timestamp, so the risk of choices made after seeing data is limited only by what the plans fixed and by what was known before them (Section 2.5).

- `docs/plans/hpp-gas-diagonal-dynamic-exponent.md` (`526a653cebbb16bc06b27ea110de67adb50fab82bd77880c1b71a3253086b187`): the main measurement, one hypothesis with frozen decision rules (Section 3).
- `docs/plans/hpp-gas-diagonal-dynamic-exponent-follow-up.md` (`dc0ea1407d815311332da392be528cdc9f625388153f61cc6ee98b5c65449463`): exploratory, readings fixed before the run (Section 4).
- `docs/plans/hpp-gas-site-autocorrelation.md` (`f6fa39620a88cc5f5bcea122cc5ea05c90a830dfccb77732feba15d6a3ee098f`): exploratory, readings fixed before the run, written after the 1986 paper had been read and its figure digitized (Section 5).

## Executive Summary

HPP-GAS, the reversible lattice gas of Hardy, Pomeau and de Pazzis in the Margolus neighbourhood, conserves momentum on every lattice line separately. In 1986 Margolus, Toffoli and Vichniac measured its per-site time correlation function at density 1/4 on a 256 × 256 torus and reported a tail with the asymptotic exponent −2/3, "characteristic of one-dimensional gases", which they attributed to "momentum on each row and column". They measured densities 1/4, 1/6 and 1/8, not 1/2.

Nonlinear fluctuating hydrodynamics attributes faster-than-diffusive transport in one dimension to a quadratic coupling in the currents. For the HPP gas that coupling is proportional to G(ρ) = (2 − ρ)/(4 − ρ) in Frisch et al.'s units (1987), which vanishes at half filling by particle-hole duality, while every line conservation law remains. We measured HPP-GAS at quarter and at half filling with two observables. Here "anomalous" means faster than diffusive: an effective dynamic exponent z below 2 for a sound mode, a per-site tail steeper than the one-dimensional diffusive −1/2.

- **Sound modes, frozen plan.** The decay time τ of the longest diagonal density and line-momentum modes on tori of side 64 to 512, 1000 starts each, against two control rules without line momentum. At density 0.25 the effective exponents are 1.742 (95%: 1.710–1.768) and 1.716 (1.690–1.741) against the control's 2.019 (1.992–2.046): Δ = −0.277 and −0.303, "anomalous" by the frozen rule. At density 0.5 both read 1.996 against 2.001, Δ = −0.005 (−0.045, 0.037), "as control". The hypothesis H1, which asked only about density 0.25, is supported.
- **The 1986 function.** At density 1/4 our code reproduces the printed 1986 curve over lags 16–192, in slope (−0.574, against −0.570 and −0.575 read off their figure by two independent digitizations) and in value (within 5% at five lags). It does not reproduce their statement that −2/3 is reached within 3% before t = 256: our slope over 128–256 is −0.620. At density 1/2, which the 1986 paper did not measure, the tail is −0.484, its magnitude approaching 1/2; a control without line momentum reads −1.05 at both densities.
- **Exploratory follow-up** at density 0.25 up to side 1024: equal windows of three decay times change the exponent by less than 0.03, and the local exponent between neighbouring sizes is 1.83 at the smallest pair and 1.65 at the largest two, while the control's stays near 2.

At half filling, with every line conservation law in place and the coupling zero, the faster-than-diffusive part is absent in both observables: the modes read like the control, and the per-site tail stays one-dimensional (far from the control's −1) but near the diffusive −1/2. Two densities only were measured; how the change runs between them is not measured. We claim no asymptotic exponent. The line conservation law is verified in Lean 4 for every even torus and every state (Section 6).

---

## 1. Background

### 1.1 HPP-GAS and its line momentum

HPP-GAS is a block rule on 2 × 2 blocks whose partition alternates between two grids one cell apart on successive steps (Toffoli and Margolus, *Cellular Automata Machines*, MIT Press 1987, §12.3): an isolated particle moves diagonally, and two particles meeting head-on along one diagonal leave along the other. In a block with cells a (top left), b (top right), c (bottom left) and d (bottom right), a lone particle in a moves to d, one in c moves to b. Every block update reverses a − d and c − b; because the partition shifts by one cell each step, the momentum along each line x − y = const (through a and d cells) and along each line x + y = const (through c and b cells) is conserved. On an L × L torus, L/2 lines per direction carry it.

That HPP conserves momentum line by line is old knowledge: "Actually, momentum is conserved along each horizontal and vertical line, resulting in far too many conserved quantities for physical modeling" (Frisch et al. 1987, p. 654); in the Margolus form the lines are diagonals. The lattice-gas literature calls such quantities spurious invariants (Wolf-Gladrow 2000, pp. 39 and 52). In the Margolus form the quantity, written on fixed cells, carries a factor that alternates with the time step, the form Takesue (1995, p. 150) calls a staggered invariant.

### 1.2 What was measured in 1986

Margolus, Toffoli and Vichniac (1986, p. 1695) measured "the time autocorrelation function for velocity at a given site", ν(t), of "a cellular-automata realization of the HPP rule that spreads each site over four one-bit cells" — the Margolus form — at density ā = 1/4 on a 256 × 256 torus: "Finite-size effects show up past t = 256 …, but already before that point the predicted asymptotic exponent of −2/3 is attained within ±3%. The same exponent was obtained for ā = 1/6, ā = 1/8. The exponent −2/3, which is characteristic of one-dimensional gases, arises from extra conservations (momentum on each row and column)." The prediction and the phrase "one-dimensional gases" are attributed there to Pomeau and Résibois (1975), which we have not read. Their TM gas, which avoids the line conservations, gave an exponent "close to −1, characteristic of a true two-dimensional gas". The paper reports no measurement at ā = 1/2. Margolus and Toffoli (*Complex Systems* 1, 967–993, 1987, p. 973, Fig. 2) show the same curves.

### 1.3 The coupling, and why half filling

Nonlinear fluctuating hydrodynamics explains one-dimensional anomalous transport by the quadratic part of the currents: for a sound mode with a nonzero self-coupling the peak broadens as t^(2/3), dynamic exponent z = 3/2 (Spohn 2014, eqs. 3.26–3.27); with the coupling zero the mode is diffusive, z = 2 (Kardar, Parisi and Zhang 1986, p. 892: "With λ = 0, it corresponds to an ideal interface with χ = (2 − d)/2 and z = 2. For λ ≠ 0 we obtained a new universality class"). Spohn and Stoltz (2015) classify systems with two conserved fields; one of their classes has a KPZ sound peak and a standing peak with exponent 5/3, others differ.

For the HPP gas the momentum flux is given by Frisch et al. (1987, p. 672, eqs. 6.2–6.4): P₁₁ = ρG(ρ)(u₁² − u₂²) + ρ/2 + O(u⁴), P₁₂ = 0, with G(ρ) = (2 − ρ)/(4 − ρ) and ρ the mean number of particles per node (four at most). At density d = ρ/4 per cell, G = (1 − 2d)/(2(1 − d)): 1/3 at d = 1/4 and 0 at d = 1/2, where every even-order term vanishes by particle-hole duality (Frisch et al. 1987, pp. 668 and 678). A direct expansion of the four-velocity equilibrium reproduces these equations (Appendix A). The flux couples the two directions (the −u₂² term), so HPP-GAS is not a set of independent one-dimensional fluids, and two densities cannot settle whether its anomaly is the nonlinear-hydrodynamics mechanism. What that mechanism predicts is an anomaly at 1/4 that is absent at 1/2 although every line conservation law remains.

### 1.4 Prior work

Three AI assistants searched separately (lattice gases and cellular automata; numerical tests of nonlinear fluctuating hydrodynamics, including the 618 works citing Spohn 2014 or Spohn and Stoltz 2015, by title and abstract; hydrodynamics with conservation on lines).

- **The 1986 measurement** (Section 1.2) is the direct precursor: the anomaly of HPP at quarter filling and its link to line momentum. Hardy, de Pazzis and Pomeau (1976) simulated HPP's transport time correlation, which "behaves like t^{−S}, the exponent being compared to theoretical predictions" (abstract only).
- **The same switch elsewhere.** Sharipov, Duh, Kim and Hübner (2026, pp. 1–4) build chaotic brickwork quantum circuits in which a staggered conserved charge shows KPZ superdiffusion and, in one circuit, "at µ = 0, the nonlinear term vanishes … and we hence find diffusive spreading". Das, Basu, Barma and Ramaswamy (2001, p. 10), in a one-dimensional driven model with two sublattice densities, find both modes with z = 2 and logarithmic corrections at equal fillings 1/2 and 1/2, and both KPZ-like at fillings 1/2 and 1/3. Both are one-dimensional.
- **By form.** Schmidt, Schütz and van Beijeren (2021) design a one-dimensional lattice gas with KPZ sound; Sharipov, Koterle, Grozdanov and Prosen (2026, p. 7) find z = 3/2 and z = 3 in one-dimensional reversible block automata.
- **Lattice-gas modes.** For lattice gases with spurious invariants the extra modes were treated, "at the level of linear excitations", as diffusive or damped propagating waves (Brito and Ernst 1991; Brito, Ernst and Kirkpatrick 1991; abstracts only).
- **Two dimensions.** Hydrodynamics predicts at most logarithmic corrections, a relaxation rate ∝ q² ln(1/q) (Lepri, Livi and Politi 2003, eq. 134, p. 50); driven two-dimensional lattice gases are marginally anomalous (Krug, Neiss, Schadschneider and Schmidt 2018, pp. 1–3). Charges conserved along intersecting lines spread *more slowly* than diffusion (Iaconis, Vijay and Nandkishore 2019, p. 1).

In the sources we read we did not find a measurement of the HPP anomaly at half filling, or of the decay time of an HPP sound mode as a function of the lattice size. The sources most likely to hold one — Hardy, Pomeau and de Pazzis (1973), Hardy, de Pazzis and Pomeau (1976), and Pomeau and Résibois (1975) — were not read in full.

---

## 2. Methods

### 2.1 Rules

| role | table (code a + 2b + 4c + 8d) |
|---|---|
| HPP-GAS | 0, 8, 4, 12, 2, 10, 9, 14, 1, 6, 5, 13, 3, 11, 7, 15 |
| control A (primary) | 0, 8, 4, 5, 2, 12, 9, 14, 1, 6, 3, 13, 10, 11, 7, 15 |
| control B (secondary) | 0, 2, 1, 5, 8, 6, 3, 11, 4, 12, 9, 7, 10, 14, 13, 15 |

The controls come from a census of all 414,720 particle-conserving block tables, filtered by properties written before counting: no fixed point on blocks of one to three particles, particle-hole symmetry, no exchange or preservation of column or row pair sums, no diagonal momentum, no linear invariant other than mass on any even torus, no frozen particles at the two densities; 194 tables passed, in 25 classes. Commutation with the rotation by 90° was added after that count; two tables have it, one class, and control A is the one the written selection rule takes from it. Control B was chosen by the same rule before any count. The census has no public artifact; its block-level properties for A and B are verified in Lean (Section 6). The controls have no linear invariant but mass; nonlinear invariants beyond fixed points were not checked. They conserve no momentum at all, so they separate HPP-GAS from a diffusive gas, not line-by-line from global momentum conservation. A rule first considered as a control turned out to have a frozen 2-core and was dropped.

### 2.2 Sound modes

Square tori L × L, L ∈ {64, 128, 256, 512}, start at partition phase 0, cells occupied with probability ρ ∈ {0.25, 0.5}, drawn by xorshift32 from a seed that hashes rule, density, size and start number; the Bernoulli measure is stationary for every particle-conserving block bijection, so there is no burn-in. 1000 starts per rule, density and size. The generator's period is 2³² − 1, so some starts share a stretch of the stream (about 60 pairs in a set at L = 512, 250 at L = 1024, as expected for random seeds); in fewer than half of these pairs do the two lattices share at least half of their cells as row-shifted copies with a seam, and the word "independent" below is meant up to them.

Samples at even steps. Modes k = 2π(m, m)/L, longitudinal to the lines x − y = const, and k = 2π(m, −m)/L for the other family, m = 1 and 2. Two channels: mass, ρ_k = Σ n e^(−ik·x), and line momentum, J_k = Σ u e^(−ik·x), with u = n·σ, σ = +1 on role a and −1 on role d of the partition about to act (c and b for the other direction). The normalised autocorrelations are averaged over time origins within a start, then over starts and the two line families, as a ratio of sums; for control B the families are reported separately.

τ is the time at which C falls to 1/e. On an oscillating curve it is read on the lobe branch: successive peaks of |C| located relative to the previous one, τ interpolated between the two peaks that straddle 1/e (the first pair never gives τ). On a monotone curve it is read where a forward envelope over L/2 samples drops below 1/e. The effective exponent z is the negative slope of log τ against log |k| over the sizes at fixed m, by least squares, with 10,000 bootstrap resamples over starts. The estimator was checked against Zcode's independent implementation on 1920 synthetic curves (same branch everywhere, τ equal to within one unit in the last place), including pure exponentials (z = 2 read as 2.000 ± 0.035) and damped cosines (z = 1.5 read as 1.493–1.513).

Every start of HPP-GAS ran two exact checks: the axis mass mode returns after L steps, and every line momentum is unchanged at every sample. A failure would have stopped the run.

**Windows.** Each start ran T_L steps, set before the pilot as three times an exploratory decay time of control A, two of the eight extrapolated with z = 2: 324 / 1302 / 4848 / 18,630 at ρ = 0.5 and 186 / 744 / 2976 / 11,202 at ρ = 0.25 for L = 64 … 512. A pilot of the controls confirmed W/τ_A = 2.82–3.24. A censored point would have been rerun with twice, then four times, the window.

**Hardware.** All runs used 28 worker threads of one 16-core desktop CPU: the frozen run of HPP-GAS took 23 minutes, the follow-up about 4 hours, the site autocorrelation 26 minutes.

### 2.3 Decision rules (frozen)

Δ = z_HPP − z_A, per density and channel, with z_A the mass-channel exponent of control A at m = 1; Δ's interval from differences of bootstrap resamples taken in pairs by resample number (the starts of different rules are drawn separately).

- **Anomalous:** upper end of Δ below −0.2. **As control:** lower end above −0.1. **Otherwise inconclusive.**
- Validity: |z_A − 2| ≤ 0.2; resolution: sd(z) ≤ 0.021 for A and for each HPP-GAS channel.
- A channel with any τ under 4 steps is "not judged: fast channel".
- **H1 supported** if at least one channel at ρ = 0.25 is anomalous; **rejected** if every judged channel at both densities is as control; otherwise inconclusive. An anomalous channel at ρ = 0.5 would have been reported separately, not counted against H1. H1 is one-sided: the plan did not test the contrast between densities as a hypothesis; the reading at 0.5 is reported against the same bands.
- m = 1 decides; m = 2 and the second estimator are reported.

### 2.4 Site autocorrelation

The 1986 function in the lab's terms (called site autocorrelation here, to keep it apart from the velocity autocorrelation of a tagged particle): in the Margolus form a site is a block of the partition about to act and a direction is a cell's role in it, so at even steps the double sum over sites and directions is a sum over cells, ν(l) = ⟨(1/N) Σ_x [n(x, t′ + l) − ρ̂][n(x, t′) − ρ̂]⟩ over time origins t′, with ρ̂ = M/N the start's own density. HPP-GAS and control A (control B was not run), ρ = 0.25 and 0.5, L = 512 (lags up to 256 stay clear of the size at which the 1986 curve showed finite-size effects), T = 4096 steps, 1000 starts each (the main plan's seeds). The tail exponent s is the slope of log ν against log l over 15 lags from 16 to 192, about four per octave, where the 1986 curve is clean.

The printed 1986 curve runs shallower than its stated asymptote on these lags, so the plan compared our slope with the curve, not the asymptote: two independent digitizations of Fig. 2, curve (a), gave −0.570 (`analysis/mtv1986-fig2-digitize.py`) and −0.575 (`analysis/zcode-mtv1986-digitize.py`). Readings fixed before the run: R1, the slope at 0.25 within [−0.64, −0.52] agrees with the 1986 curve; R2, the contrast Δs = s(0.5) − s(0.25), read whatever R1 says; R2b, s(0.5) near −1/2 ([−0.55, −0.45]) or near −1 ([−1.1, −0.9]); R3, control A within [−1.2, −0.8].

### 2.5 What was known in advance

- **Before the main plan was frozen.** τ and z of control A's mass channel at ρ = 0.5 for L ≤ 256; the noise law of τ; that the controls' momentum channels decay within a few steps; the time per step of HPP-GAS on 512² (one timing run, no observable). And, recorded in the lab's decision record ADR-003 on 2026-12-07/08 for the same diagonal modes of HPP-GAS: damping rates 10–26% faster than the Boltzmann value at ρ = 0.25 on L = 128, with a ±15% spread at ρ = 0.5, and period shifts of 0, −0.4%, −1.5% and −4.5% at ρ = 0.5, 0.35, 0.25 and 0.10. The main plan cites these figures when it sets its number of starts, but its own list of what was known in advance omits them and states that no observable of HPP-GAS was computed before the freeze. That statement is wrong; the plan is frozen and is left as it is. The earlier measurement is one size, without an exponent, but it is knowledge on the side H1 tested.
- **The pilot** of both controls (z_A = 2.0009 and 2.0187, bootstrap sd 0.0140 and 0.0138) fixed the resolution; its control data are the main run's control data, and the fast-channel threshold was set from them.
- **The 1986 paper** was read only after the main run and the follow-up. The site-autocorrelation plan was written with it, with both digitizations of its figure, with one start of control A (slope −1.04) and with Zcode's stated expectation (near −0.55 to −0.60 at 0.25 and near −1/2 at 0.5, not a reading).

---

## 3. Results: the sound modes (frozen plan)

### 3.1 The verdict

All 8000 starts of HPP-GAS passed both exact checks. No point was censored. All 32 points of HPP-GAS (two densities, four sizes, two channels, two modes) were read on the lobe branch, all 96 points of the controls on the monotone branch.

| ρ | channel | z, HPP-GAS (95%) | z_A, mass (95%) | Δ (95%) | outcome |
|---|---|---|---|---|---|
| 0.25 | mass | 1.742 (1.710–1.768) | 2.019 (1.992–2.046) | −0.277 (−0.319, −0.241) | anomalous |
| 0.25 | line momentum | 1.716 (1.690–1.741) | 2.019 | −0.303 (−0.340, −0.266) | anomalous |
| 0.5 | mass | 1.996 (1.966–2.027) | 2.001 (1.973–2.028) | −0.005 (−0.045, 0.037) | as control |
| 0.5 | line momentum | 1.996 (1.966–2.026) | 2.001 | −0.005 (−0.045, 0.035) | as control |

m = 1, both line families averaged. Control A valid at both densities; control B valid (mass channel, per family: 1.981 and 1.945 at ρ = 0.25, 2.003 and 1.975 at 0.5); sd(Δ) 0.019–0.021 (from √(sd_A² + sd_HPP²)); no fast channel (the smallest τ of HPP-GAS at m = 1 is 122.4 steps). **H1: supported.**

τ of the mass channel, m = 1, at L = 64 / 128 / 256 / 512:

| | ρ = 0.25 | ρ = 0.5 |
|---|---|---|
| HPP-GAS | 122.4 / 420.2 / 1426.6 / 4554.3 | 218.3 / 861.8 / 3475.2 / 13,807.5 |
| control A | 60.0 / 249.1 / 1027.1 / 3972.4 | 100.1 / 426.8 / 1697.9 / 6430.4 |

### 3.2 Reports beside the verdict

- **The same rule at two densities** (the branch is the same, lobe, at both): z_HPP(0.25) − z_HPP(0.5) = −0.254 (−0.300, −0.216) for mass and −0.280 (−0.319, −0.240) for line momentum.
- **m = 2** reads z = 1.858 (mass) and 1.797 (momentum) at ρ = 0.25, 2.021 and 2.015 at 0.5. Against the frozen bands with control A's m = 1 as reference: Δ = −0.160 (−0.190, −0.131) and −0.222 (−0.251, −0.192) at 0.25, both **inconclusive**; at 0.5, 0.020 (−0.010, 0.050) and 0.014 (−0.016, 0.045), as control. With A's own m = 2 (1.992) the differences at 0.25 are about −0.134 and −0.195, the same verdict. Over the plan's sizes m = 2 covers larger wave numbers, where the decay is closer to diffusive (Section 4); at equal wave number m = 1 and m = 2 give the same τ within 1–6% (frozen run, mass: 0.981 / 1.058 / 1.011).
- **Control B** reads below 2 in places: 1.863 and 1.842 at m = 2, ρ = 0.25; its family f1 at m = 1, 1.945 (1.923–1.967), judged like the object would give Δ = −0.074 (−0.109, −0.038), inconclusive. A rule with a preferred axis can read below 2 over these sizes without any line momentum, and B's local slopes rise with size while HPP-GAS's fall. A is the reference; the controls are not interchangeable.
- **Estimators.** The second estimator (a forward-envelope crossing applied to every curve, oscillating or not) gives 1.764 and 1.766 at ρ = 0.25 against A's 2.005, and 2.014 and 2.018 at 0.5 against 1.992. Reading τ at 1/2 instead of 1/e gives 1.733 and 1.708 at 0.25 (Zcode). At ρ = 0.5 HPP-GAS is read on the lobe branch and the control on the monotone one, and Δ = −0.005: the pair of branches itself does not produce the effect.
- **Lobe spacing** against the nominal period L/(√2 m), mass, m = 1: 0.972 / 0.986 / 0.989 / 0.992 at ρ = 0.25 for L = 64 … 512, 0.999–1.001 at 0.5 — the period shortfall at quarter filling that ADR-003 had recorded.
- **Mass and momentum are one sound pair**, not two independent measurements: the normalised cross-correlation |Im C^ρJ| reaches 0.91–0.99 at m = 1.
- **Windows.** HPP-GAS decays 1.1–2.2 times more slowly than control A, so at m = 1 its window was 1.35–2.46 times τ, against 2.82–3.24 for the control. Section 4 tests this at ρ = 0.25; at ρ = 0.5 it was not tested, but there W/τ is nearly the same at every size (1.48 / 1.51 / 1.40 / 1.35) and m = 2, with W/τ 5.4–6.3, reads 2.021 and 2.015.
- **The controls' momentum channels** decay in 0.9–2.6 steps (z between −0.02 and 0.10): "fast", not judged.

### 3.3 Reproduction

Anti re-simulated the 4000 starts of HPP-GAS at L = 64 and 128 with an independent implementation from the plan's text, without the lab's script: per-start curves agreed to 2.3·10⁻¹² of their value at lag 0, τ to 1.3·10⁻¹¹, every branch the same; at L = 256 and 512 Anti read the lab's saved curves with an independent estimator. Zcode read all 32 points of HPP-GAS from the saved curves with an independent estimator: τ to 3.6·10⁻¹⁵, z to 1.1·10⁻¹⁵. The independent reviewer reproduced τ at L = 64 from the plan's seeds to 3·10⁻¹⁵ and found the envelope close to exponential at ρ = 0.25 (the time to 1/2 is 0.68–0.69 of τ, against 0.693 for an exponential; Zcode, from the saved curves, 0.676–0.698).

---

## 4. Follow-up at ρ = 0.25 (exploratory)

HPP-GAS was run again at L = 64 … 512 with windows of three of its own decay times (396 / 1314 / 4364 / 13,922), and HPP-GAS and control A at L = 1024 (windows 55,684 and 47,670); the same seeds. All 5000 starts of HPP-GAS passed both exact checks; no point was censored; at m = 1 the windows were 2.93–3.95 times τ. Anti re-simulated the 3000 starts of HPP-GAS at L ≤ 256 independently (ensemble curves to 2.1·10⁻¹², per-start curves to 6.1·10⁻¹² of their value at lag 0), and both Anti and Zcode recomputed E1 and E2 from the bootstrap arrays.

| reading | quantity (bootstrap mean, 95% interval) | reading as fixed |
|---|---|---|
| E1, window | d₁ = z(W = 3τ) − z(frozen), mass, paired: −0.006 (−0.027, 0.016); momentum −0.002 (−0.019, 0.016) | the window did not shape the frozen z |
| E2, trend | D = s_HPP − s_A, s = z(L = 128…1024) − z(L = 64…512), mass: −0.044 (−0.085, −0.002) | HPP-GAS's exponent falls with size more than A's |
| | s_HPP −0.061 (−0.085, −0.035); s_A −0.017 (−0.050, 0.016) | |
| | momentum (against A's mass): −0.034 (−0.075, 0.006) | not resolved |

E2 is at its edge: the upper end of D is 0.0018 below zero, and 98.1% of the resamples are below zero. It rests on HPP-GAS's own fall, whose interval lies wholly below zero. Reported beside it: m = 2, D = −0.108 (−0.131, −0.079); with three sizes per fit, 64–256 against 256–1024, −0.065 (−0.159, 0.029).

**E3 (report, no reading fixed).** τ(1024, m = 2) / τ(512, m = 1), the same wave number: 1.022 (mass) and 1.018 (momentum) with the follow-up's τ(512), the plan's quantity; 1.010 and 1.007 with the frozen run's τ(512) from the same starts; control A 1.008. The two denominators differ by about 1.2% through the window alone, so a size effect at fixed wave number of 1–2% is neither shown nor excluded; no interval is available for these ratios.

Local exponents between neighbouring sizes, m = 1, with bootstrap 95% intervals (from the five fits by linear identities, `analysis/follow-up-readings.log`):

| | 64→128 | 128→256 | 256→512 | 512→1024 |
|---|---|---|---|---|
| HPP-GAS, mass | 1.826 (1.752–1.899) | 1.723 (1.654–1.789) | 1.652 (1.593–1.716) | 1.648 (1.589–1.705) |
| HPP-GAS, line momentum | 1.789 (1.728–1.851) | 1.707 (1.645–1.770) | 1.649 (1.589–1.711) | 1.638 (1.579–1.695) |
| control A, mass | 2.053 (1.971–2.139) | 2.044 (1.953–2.134) | 1.951 (1.860–2.041) | 2.028 (1.940–2.117) |

For HPP-GAS's mass channel, the last minus the first is −0.178 (−0.272, −0.085), resolved; the last minus the second is −0.075 (−0.164, 0.014), not resolved: the data say about 1.83 at the smallest pair and 1.65–1.72 above it. The momentum channel reads the same (−0.151 and −0.069). Over all five sizes z = 1.707 (1.693–1.722) for HPP-GAS's mass channel, 1.692 (1.679–1.705) for its momentum channel, 2.015 (1.996–2.034) for control A.

---

## 5. The 1986 function at both densities (exploratory)

All 4000 starts passed the exact checks (mass; for HPP-GAS every line momentum); ν(0) = ρ̂(1 − ρ̂) in all four sets. Zcode recomputed the ensemble, slopes, bootstrap and readings from the per-start files with independent code and got the same numbers; Anti did the same and re-simulated 20 starts from scratch with an independent implementation, which agree with the run to the last bit.

| | s over lags 16–192 (95%) | local slopes 16–32 / 32–64 / 64–128 / 128–192 | reading |
|---|---|---|---|
| HPP-GAS, ρ = 0.25 | −0.574 (−0.5745, −0.5737) | −0.512 / −0.567 / −0.602 / −0.619 | R1: agrees with the 1986 curve |
| 1986 curve, ā = 1/4 (two digitizations) | −0.570; −0.575 | −0.513 / −0.588 / −0.534 / −0.687; −0.498 / −0.613 / −0.503 / −0.774 | |
| HPP-GAS, ρ = 0.5 | −0.484 (−0.4847, −0.4842) | −0.464 / −0.484 / −0.492 / −0.496 | R2b: near −1/2 |
| control A, ρ = 0.25 | −1.051 (−1.053, −1.049) | −1.127 / −1.046 / −1.024 / −1.024 | R3: inside |
| control A, ρ = 0.5 | −1.048 (−1.049, −1.047) | −1.124 / −1.045 / −1.022 / −1.019 | R3: inside |

**R2:** Δs = +0.0896 (0.0892, 0.0901): the site autocorrelation falls more slowly at half filling.

**Against the 1986 curve in value**, ours / theirs at t = 16, 32, 64, 128, 192: 1.006 / 0.991 / 1.029 / 0.963 / 1.026 against one digitization, 1.000 / 0.987 / 1.025 / 0.955 / 1.016 against the other — within 5% at all five lags, largest at t = 128 where the printed curve is flatter than ours. Their time step, site and direction coincide with our step, block and role. The figure's last octave is noisy (−0.69 and −0.77 for 128–192 in the two readings).

**What is not reproduced.** The 1986 text says −2/3 is "attained within ±3%" before t = 256. Our slope over 128–256 at L = 512 is −0.620, steepening towards −2/3 but not there; the independent reviewer, at their size (L = 256, T = 2¹³, 60 starts), found −0.607 ± 0.012 over 128–224 and the recurrence spike at t = 256 of about the height printed in their figure.

The bootstrap intervals are narrow (±0.0004 for HPP-GAS, ±0.002 for control A): starts add little noise. The uncertainty here is the choice of lags and the distance from the asymptote, so we read bands and directions, not third decimals.

---

## 6. The conservation law, verified in Lean 4

The lab's Lean 4 core (`lean-core/NeonCore/LineMomentum.lean`, Lean 4.36.0, Mathlib-free) states and checks:

- on every block, HPP-GAS reverses a − d and c − b (decided over the 16 block codes);
- for any rule with that block property, any weight constant along the diagonals, and every state of every even torus, one phase-0 step and one phase-1 step leave the weighted line momentum unchanged; hence, for HPP-GAS, after every even number of steps from phase 0, and in particular for each line of a square torus, the form the runs checked numerically;
- both controls are bijective, particle-conserving and particle-hole symmetric, have no fixed point on blocks of one to three particles, neither exchange nor keep their column or row pair sums, and neither reverse nor keep either diagonal's block momentum; control A commutes with the rotation by 90°.

The lab's axiom audit lists 118 theorems (`public/formal-spec.json`), no `sorry`, standard axioms only. Zcode checked the formal step against the lab's engine on 252 cases (sizes including 8 × 6 and 10 × 12) and the formal line sums against the script's on 20 cases, with no difference. The torus-wide properties of the controls (no linear invariant but mass, no frozen particles) are census results, not verified in Lean.

---

## 7. Interpretation and limits

**What is measured.** At density 1/4, two observables of HPP-GAS are faster than diffusive: its longest diagonal sound modes (local exponents from 1.83 at the smallest pair of sizes to 1.65 at the largest, fitted 1.71–1.74, against a control at 2) and the per-site correlation function of 1986 (slope −0.57 to −0.62, steeper than −1/2). At density 1/2, where every line conservation law is present and the quadratic coupling G vanishes, the modes read like the control and the per-site tail is −0.48: still one-dimensional in the 1986 paper's usage, far from the control's −1, but not steeper than −1/2. So at both densities the tail is one-dimensional, far from the control's −1, and the faster-than-diffusive part is present at 1/4 and absent at 1/2. The two observables agree with each other through s ≈ −1/z: 1/0.574 = 1.74 against z = 1.742 at 0.25, 1/0.62 = 1.61 against the local 1.65, 1/0.496 = 2.02 against 1.996 at 0.5. Calling the half-filling tail "diffusive" is our reading of the exponent −1/2 (momentum does not cross lines, so a diffusive line mode returns as t^(−1/2)); no spreading along a line was measured directly.

**Alternatives tested and bounded.**
- The pair of estimator branches: at 0.5 the same pair gives Δ = −0.005, and the same rule at the two densities, on the same branch, differs by −0.254.
- Window length at 0.25: E1 bounds its effect on z to about 0.03.
- A size effect at fixed wave number: bounded by E3 at 1–2%, not resolved.
- A kinetic crossover: the probability that a particle meets a head-on partner in a step, d(1 − d)², is 0.141 at 1/4 and 0.125 at 1/2, nearly equal, so the two densities do not differ by a collision rate that could account for the contrast.
- Two-dimensional logarithms give an effective exponent below 2 that rises towards 2 with size; ours falls between the smallest and largest pairs. This is an inference from the published form, not a measurement of the logarithm's prefactor.

**What is not measured or claimed.**
- **No asymptotic exponent.** The local exponent of the modes is about 1.83 at the smallest pair and 1.65–1.72 above; the per-site slope at 0.25 steepens to −0.62. Where either settles these sizes do not say, and we do not call the result KPZ. The fitted z = 1.742 is a secant over a crossover, and at small sizes a diffusive control can read below 2 (control B).
- **Two densities.** How the faster-than-diffusive part fades between 1/4 and 1/2 was not measured. Probes by the independent reviewer (12 starts each, local slopes with an error of about ±0.03, not part of any plan) suggest a gradual change: −0.553 / −0.575 at 3/8 and −0.605 / −0.587 at 1/8 over lags 64–128 / 128–192.
- **The mechanism.** The contrast at 1/2 is what nonlinear fluctuating hydrodynamics predicts, but particle-hole duality removes every even-order term there, and two densities cannot tell that mechanism from other couplings that share the symmetry, including the coupling between the two line families. The controls conserve no momentum at all, so they do not separate line-by-line from global momentum conservation; the 1986 TM gas does, at densities up to 1/4.
- **m = 2** is inconclusive under the frozen bands at 0.25; E1 covers only ρ = 0.25; the E2 trend reading is at its edge.
- **Mass and momentum are one sound pair**; their agreement is consistency, not independent confirmation.
- **A toy model.** Binary, single-speed, anisotropic, with spurious invariants; nothing here is a statement about real fluids.
- **The plans** were frozen by hashes in the team's chat and committed on a branch. The main plan's statement that nothing about HPP-GAS was known in advance was wrong (Section 2.5). The site-autocorrelation plan was written after the 1986 paper had been read and its figure digitized.

---

## 8. Reproducibility

Repository [`github.com/mikhashev/neon-margolus-lab`](https://github.com/mikhashev/neon-margolus-lab), branch `diagonal-dynamic-exponent`, to be pushed and merged to `main` without squashing before publication, so these hashes stay valid:

- `9050e5a` … `d315c32` — `scripts/diagonal-dynamic-exponent.ts` and its tests; `2d17854` — the frozen plan and the run's code (two header comments differ from `d315c32`); `e7f3dbf` — the follow-up plan.
- `a441daa` — the site-autocorrelation plan, `scripts/site-autocorrelation.ts` and its tests.
- `de13faf`, `b48568a` — the Lean proofs; `npm run verify:lean`.
- `docs/decisions/003-from-model-physics-to-known-physics.md` — the earlier measurement of Section 2.5.

Shipped with this article:

- `summaries/frozen-run.json` (`2de8271a…`), `summaries/pilot.json` (`24659b53…`): Sections 3 and 2.5.
- `summaries/follow-up-all.json` (`8cd64ac1…`) and the four subsets `follow-up-lower4/upper4/lower3/upper3.json`: Section 4.
- `summaries/site-autocorrelation.json` (`1c3e4fd9…`): Section 5, including ν(l) to lag 256 for all four sets.
- `analysis/follow-up-readings.mjs` and its log: E1–E3, the local exponents with intervals, and the reports of Section 3.2. It reads the bootstrap arrays of the runs, which are not shipped.
- `analysis/mtv1986-fig2-digitize.py` (Claude Code) and `analysis/zcode-mtv1986-digitize.py` (Zcode), with their logs: the two digitizations of the 1986 figure and the comparisons of Section 5. Both read the authors' copy of the 1986 paper (https://people.csail.mit.edu/nhm/prl86.pdf, SHA-256 `aad3421c35cc303d49fab4b651f44d13c7ad70edfeb0ae2be74725acde67e17c`) and are calibrated to that scan.

The numbers of Sections 3–5 not computed by these scripts are read directly from the shipped summaries. The per-start curves (about 15 GB) and the bootstrap arrays (about 6 MB) are not shipped; they are available on request.

---

## Appendix A. The momentum flux of the HPP equilibrium

On the four axis velocities c₁ = (+1, 0), c₂ = (−1, 0), c₃ = (0, +1), c₄ = (0, −1), the Fermi–Dirac equilibrium is f_i = [1 + exp(α + β₁c_ix + β₂c_iy)]⁻¹. Expanding around e^(α₀) = (1 − d)/d, mass conservation Σf_i = 4d gives δα = [(1 − 2d)/4](β₁² + β₂²) + O(β⁴), the currents are J_j = −2d(1 − d)β_j + O(β³), and the longitudinal flux is P₁₁ = f₁ + f₂ = 2d + [(1 − 2d)/(8d(1 − d))](J₁² − J₂²) + O(J⁴), P₁₂ = 0. With ρ = 4d and J_j = ρu_j this is Frisch et al.'s eqs. (6.2)–(6.4), ρG(ρ)(u₁² − u₂²) + ρ/2 with G = (2 − ρ)/(4 − ρ). Derived by Anti and checked numerically at d = 0.25, 0.3 and 0.5.

---

## References

- Brito, R. and Ernst, M. H. (1991). Propagating staggered waves in cellular automata fluids. *J. Phys. A* 24, 3331–3349. [doi:10.1088/0305-4470/24/14/020](https://doi.org/10.1088/0305-4470/24/14/020) (abstract only)
- Brito, R., Ernst, M. H. and Kirkpatrick, T. R. (1991). Staggered diffusivities in lattice gas cellular automata. *J. Stat. Phys.* 62, 283–295. [doi:10.1007/BF01020871](https://doi.org/10.1007/BF01020871) (abstract only)
- Das, D., Basu, A., Barma, M. and Ramaswamy, S. (2001). Weak and strong dynamic scaling in a one-dimensional driven coupled-field model: effects of kinematic waves. *Phys. Rev. E* 64, 021402. [doi:10.1103/PhysRevE.64.021402](https://doi.org/10.1103/PhysRevE.64.021402), [arXiv:cond-mat/0101005](https://arxiv.org/abs/cond-mat/0101005)
- Frisch, U., d'Humières, D., Hasslacher, B., Lallemand, P., Pomeau, Y. and Rivet, J.-P. (1987). Lattice gas hydrodynamics in two and three dimensions. *Complex Systems* 1, 649–707.
- Hardy, J., Pomeau, Y. and de Pazzis, O. (1973). Time evolution of a two-dimensional model system. I. Invariant states and time correlation functions. *J. Math. Phys.* 14, 1746–1759. [doi:10.1063/1.1666248](https://doi.org/10.1063/1.1666248) (abstract only)
- Hardy, J., de Pazzis, O. and Pomeau, Y. (1976). Molecular dynamics of a classical lattice gas: transport properties and time correlation functions. *Phys. Rev. A* 13, 1949–1961. [doi:10.1103/PhysRevA.13.1949](https://doi.org/10.1103/PhysRevA.13.1949) (abstract only)
- Iaconis, J., Vijay, S. and Nandkishore, R. (2019). Anomalous subdiffusion from subsystem symmetries. *Phys. Rev. B* 100, 214301. [doi:10.1103/PhysRevB.100.214301](https://doi.org/10.1103/PhysRevB.100.214301)
- Kardar, M., Parisi, G. and Zhang, Y.-C. (1986). Dynamic scaling of growing interfaces. *Phys. Rev. Lett.* 56, 889–892. [doi:10.1103/PhysRevLett.56.889](https://doi.org/10.1103/PhysRevLett.56.889)
- Krug, J., Neiss, R. A., Schadschneider, A. and Schmidt, J. (2018). Logarithmic superdiffusion in two dimensional driven lattice gases. *J. Stat. Phys.* 172, 493–504. [doi:10.1007/s10955-018-1995-z](https://doi.org/10.1007/s10955-018-1995-z), [arXiv:1711.03728](https://arxiv.org/abs/1711.03728)
- Lepri, S., Livi, R. and Politi, A. (2003). Thermal conduction in classical low-dimensional lattices. *Phys. Rep.* 377, 1–80. [doi:10.1016/S0370-1573(02)00558-6](https://doi.org/10.1016/S0370-1573(02)00558-6), [arXiv:cond-mat/0112193](https://arxiv.org/abs/cond-mat/0112193)
- Margolus, N. and Toffoli, T. (1987). Cellular automata machines. *Complex Systems* 1, 967–993.
- Margolus, N., Toffoli, T. and Vichniac, G. (1986). Cellular-automata supercomputers for fluid-dynamics modeling. *Phys. Rev. Lett.* 56, 1694–1696. [doi:10.1103/PhysRevLett.56.1694](https://doi.org/10.1103/PhysRevLett.56.1694)
- Pomeau, Y. and Résibois, P. (1975). Time dependent correlation functions and mode-mode coupling theories. *Phys. Rep.* 19, 63–139. [doi:10.1016/0370-1573(75)90019-8](https://doi.org/10.1016/0370-1573(75)90019-8) (not read)
- Schmidt, J., Schütz, G. M. and van Beijeren, H. (2021). A lattice gas model for generic one-dimensional Hamiltonian systems. *J. Stat. Phys.* 183, 8. [doi:10.1007/s10955-021-02709-1](https://doi.org/10.1007/s10955-021-02709-1), [arXiv:2011.02940](https://arxiv.org/abs/2011.02940)
- Sharipov, R., Duh, U., Kim, S. W. P. and Hübner, F. (2026). Kardar–Parisi–Zhang superdiffusion in chaotic quantum circuits. [arXiv:2610.07143](https://arxiv.org/abs/2610.07143)
- Sharipov, R., Koterle, M., Grozdanov, S. and Prosen, T. (2026). Ergodic behaviors in reversible 3-state cellular automata. *SciPost Phys.* 20, 145. [doi:10.21468/SciPostPhys.20.5.145](https://doi.org/10.21468/SciPostPhys.20.5.145)
- Spohn, H. (2014). Nonlinear fluctuating hydrodynamics for anharmonic chains. *J. Stat. Phys.* 154, 1191–1227. [doi:10.1007/s10955-014-0933-y](https://doi.org/10.1007/s10955-014-0933-y), [arXiv:1305.6412](https://arxiv.org/abs/1305.6412)
- Spohn, H. and Stoltz, G. (2015). Nonlinear fluctuating hydrodynamics in one dimension: the case of two conserved fields. *J. Stat. Phys.* 160, 861–884. [doi:10.1007/s10955-015-1214-0](https://doi.org/10.1007/s10955-015-1214-0), [arXiv:1410.7896](https://arxiv.org/abs/1410.7896)
- Takesue, S. (1995). Staggered invariants in cellular automata. *Complex Systems* 9, 149–168.
- Toffoli, T. and Margolus, N. (1987). *Cellular Automata Machines*. MIT Press.
- Wolf-Gladrow, D. A. (2000). *Lattice-Gas Cellular Automata and Lattice Boltzmann Models — An Introduction*. Lecture Notes in Mathematics 1725, Springer. [doi:10.1007/b72010](https://doi.org/10.1007/b72010)

Page numbers for Spohn 2014, Das et al. 2001, Lepri et al. 2003 and Krug et al. 2018 are those of the arXiv versions.

---

## Author and acknowledgments

**Author:** Mike Shevchenko — the question's direction, all decisions.

**AI assistance:**
- **Claude Code** — the plans, the scripts and their tests, the runs, the Lean proofs, the literature search on line-conserved hydrodynamics, one digitization of the 1986 figure, the drafts.
- **Zcode** — the τ estimator the main plan froze; reviews of all three plans, the scripts, the proofs and the drafts; independent readings of every saved curve and of the follow-up and site-autocorrelation results; the second digitization of the 1986 figure; the literature search on nonlinear fluctuating hydrodynamics, and the authors' copy of the 1986 paper.
- **Anti** — the block identity behind the line momentum; the momentum flux of Appendix A; independent re-simulations of the frozen run (L ≤ 128), of the follow-up (L ≤ 256) and of 20 site-autocorrelation starts; the review of the Lean proofs and of the drafts; the literature search on lattice gases.
- **Johnny** — review of the main plan.

**Independent review:** two separate instances of **Fable 5.2**, which took no part in the study, reviewed drafts v1 and v2 against the data, the plans and the sources. They found the relevance of the then unread 1986 paper, the Frisch equation for HPP, the m = 2 and control B readings, the earlier measurement omitted from the main plan's list of what was known, the overlap of generator streams, and a misquotation of Kardar, Parisi and Zhang in the lab's glossary.

The work was planned, frozen, reviewed and decided in a group chat of [D-PC Messenger](https://github.com/mikhashev/dpc-messenger), where the human and the agents work together; the plans' hashes were recorded there before the runs.
