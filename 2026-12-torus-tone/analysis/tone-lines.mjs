// Claude Code: the lines of the torus tone in the count the boards play. The count of the 16x16 window at
// (0, 0) of a 64x64 HPP-GAS lattice from the boards' start state (seed 0x2545f491, phase 0), one step per
// sample, 468,750 samples (10 s at 46,875 per second), taken from the lab's scripts/audification.ts. The
// count is folded over the torus period of 64 steps; the fold's discrete Fourier coefficient k gives the
// line at k x 46,875 / 64 Hz, its amplitude in particles and its share of the count's variance.
// Usage, from the lab's repository root: node <article>/analysis/tone-lines.mjs .
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const root = path.resolve(process.argv[2] ?? '.');
const { audificationCounts } = await import(pathToFileURL(path.join(root, 'scripts/audification.ts')).href);

const N = 64;
const RATE = 46875;
const samples = Math.floor(468750 / N) * N; // whole periods only
const { counts } = audificationCounts({
  rule: 'hpp_gas', width: 64, height: 64, seed: 0x2545f491, phase: 0,
  region: { x: 0, y: 0, width: 16, height: 16 }, samples,
});
const mean = counts.reduce((a, b) => a + b, 0) / counts.length;
const variance = counts.reduce((a, b) => a + (b - mean) ** 2, 0) / counts.length;
const fold = new Array(N).fill(0);
for (let t = 0; t < counts.length; t += 1) fold[t % N] += counts[t] / (counts.length / N);

console.log(`${counts.length} samples (${counts.length / N} periods of ${N}); count mean ${mean.toFixed(3)}, variance ${variance.toFixed(3)}`);
const lines = [];
for (let k = 1; k <= N / 2; k += 1) {
  let re = 0;
  let im = 0;
  for (let p = 0; p < N; p += 1) {
    re += fold[p] * Math.cos((2 * Math.PI * k * p) / N);
    im -= fold[p] * Math.sin((2 * Math.PI * k * p) / N);
  }
  // amplitude of the sinusoid at harmonic k; its variance is amplitude^2 / 2 (k = N/2: amplitude^2)
  const amplitude = (k === N / 2 ? 1 : 2) * Math.hypot(re, im) / N;
  const lineVariance = k === N / 2 ? amplitude ** 2 : amplitude ** 2 / 2;
  lines.push({ k, hz: (k * RATE) / N, amplitude, share: lineVariance / variance });
}
const periodic = lines.reduce((a, l) => a + l.share, 0);
console.log(`periodic part: ${(100 * periodic).toFixed(1)}% of the count's variance`);
console.log('k   Hz        amplitude (particles)  share of variance');
for (const l of lines.slice(0, 8)) {
  console.log(`${String(l.k).padEnd(3)} ${l.hz.toFixed(1).padEnd(9)} ${l.amplitude.toFixed(3).padEnd(22)} ${(100 * l.share).toFixed(2)}%`);
}
const loudest = [...lines].sort((a, b) => b.amplitude - a.amplitude)[0];
console.log(`loudest line: k = ${loudest.k}, ${loudest.hz.toFixed(1)} Hz`);
