// Zcode: the torus tone over many start states: is the periodic share of the 16x16 window count a property
// of the lattice size (as CC's estimate 2(W/N)/(1+W/N) assumes) or of the particular start state?
// Two generators of the start: the boards' xorshift32 lowest bit, and a hash of the cell index (counter mode).
// Usage: node tone-seeds.mjs <tree root> <out file> <samples> <seeds per size> <size> [<size> ...]
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const root = path.resolve(process.argv[2]);
const outFile = path.resolve(process.argv[3]);
const samples = Number(process.argv[4]);
const seedsPerSize = Number(process.argv[5]);
const sizes = process.argv.slice(6).map(Number);
const imp = (p) => import(pathToFileURL(path.join(root, p)).href);
const { MargolusEngine } = await imp('src/core/engine.ts');
const { HPP_GAS_RULE } = await imp('src/core/rules.ts');
const { boardStartCells } = await imp('scripts/board-run.ts');

const WINDOW = 16;

// lowbias32 (unknown author, posted on mixmax forum, 2017; avalanche 0.005%): each cell is one bit of the
// hash of its index and the seed, so cells share no generator state.
function lowbias32(x) {
  x ^= x >>> 16;
  x = Math.imul(x, 0x45d9f3b);
  x ^= x >>> 16;
  x = Math.imul(x, 0x45d9f3b);
  x ^= x >>> 16;
  return x >>> 0;
}

function hashedCells(n, seed) {
  const cells = new Uint8Array(n * n);
  for (let i = 0; i < cells.length; i += 1) {
    cells[i] = (lowbias32(Math.imul(i ^ seed, 0x9e3779b1)) >>> 16) & 1;
  }
  return cells;
}

const mean = (a) => a.reduce((s, v) => s + v, 0) / a.length;
const varOf = (a) => {
  const m = mean(a);
  return a.reduce((s, v) => s + (v - m) ** 2, 0) / a.length;
};
const covOf = (a, b) => {
  const ma = mean(a);
  const mb = mean(b);
  return a.reduce((s, v, i) => s + (v - ma) * (b[i] - mb), 0) / a.length;
};
const lag1 = (a) => {
  const m = mean(a);
  let num = 0;
  for (let i = 1; i < a.length; i += 1) num += (a[i] - m) * (a[i - 1] - m);
  return num / (a.length * varOf(a));
};

function run(n, start, tag, seed) {
  const engine = new MargolusEngine({ width: n, height: n, rule: [...HPP_GAS_RULE] });
  engine.loadState(start, 0, 0);
  const s = new Float64Array(samples);
  const x = new Float64Array(samples);
  const y = new Float64Array(samples);
  const col0 = new Float64Array(n);
  const row0 = new Float64Array(n);
  for (let i = 0; i < n * n; i += 1) {
    col0[i % n] += start[i];
    row0[(i / n) | 0] += start[i];
  }
  for (let t = 0; t < samples; t += 1) {
    const cells = engine.cells;
    const cols = new Int32Array(n);
    let rowSum = 0;
    let sy = 0;
    for (let yy = 0; yy < n; yy += 1) {
      const base = yy * n;
      rowSum = 0;
      for (let xx = 0; xx < n; xx += 1) {
        const v = cells[base + xx];
        rowSum += v;
        cols[xx] += v;
      }
      if (yy < WINDOW) sy += rowSum;
    }
    let sx = 0;
    let w = 0;
    for (let xx = 0; xx < WINDOW; xx += 1) sx += cols[xx];
    for (let yy = 0; yy < WINDOW; yy += 1) {
      const base = yy * n;
      for (let xx = 0; xx < WINDOW; xx += 1) w += cells[base + xx];
    }
    s[t] = w;
    x[t] = sx;
    y[t] = sy;
    engine.stepForward();
  }
  const periods = samples / n;
  const fold = (a) => {
    const f = new Float64Array(n);
    for (let k = 0; k < periods; k += 1) for (let t = 0; t < n; t += 1) f[t] += a[k * n + t] / periods;
    return f;
  };
  const sp = fold(s);
  const vTotal = varOf(s);
  const vPer = varOf(sp);
  // two centred regressors, no intercept: solve the 2x2 normal equations
  const ms = mean(s);
  const mx = mean(x);
  const my = mean(y);
  let sxx = 0;
  let syy = 0;
  let sxy = 0;
  let sxs = 0;
  let sys = 0;
  for (let i = 0; i < samples; i += 1) {
    const px = x[i] - mx;
    const py = y[i] - my;
    const ps = s[i] - ms;
    sxx += px * px;
    syy += py * py;
    sxy += px * py;
    sxs += px * ps;
    sys += py * ps;
  }
  const det = sxx * syy - sxy * sxy;
  const a = (syy * sxs - sxy * sys) / det;
  const b = (sxx * sys - sxy * sxs) / det;
  const vFit = (a * sxs + b * sys) / samples;
  const lines = [];
  for (let k = 1; k <= 4; k += 1) {
    let re = 0;
    let im = 0;
    for (let t = 0; t < samples; t += 1) {
      const angle = (2 * Math.PI * k * t) / n;
      re += s[t] * Math.cos(angle);
      im -= s[t] * Math.sin(angle);
    }
    lines.push(2 * (re * re + im * im) / samples ** 2 / vTotal);
  }
  const rec = {
    n,
    tag,
    seed,
    particles: row0.reduce((p, q) => p + q, 0),
    varS: vTotal,
    varPer: vPer,
    share: vPer / vTotal,
    shareFit: vFit / vTotal,
    a,
    b,
    r2: vFit / vPer,
    varX: varOf(x),
    varY: varOf(y),
    covXY: covOf(x, y),
    varCol0: varOf(col0),
    varRow0: varOf(row0),
    lagCol0: lag1(col0),
    lagRow0: lag1(row0),
    varSAfter: varOf(s.subarray(n)),
    lines,
  };
  return rec;
}

const out = [];
for (const n of sizes) {
  for (let k = 0; k < seedsPerSize; k += 1) {
    const seed = k === 0 ? 0x2545f491 : (Math.imul(k + 1, 0x9e3779b1) >>> 0);
    for (const [tag, make] of [
      ['board', (size) => boardStartCells(size, size, seed)],
      ['hash', (size) => hashedCells(size, seed)],
    ]) {
      const rec = run(n, make(n), tag, seed);
      out.push(rec);
      console.log(
        `${tag} ${n} seed ${seed >>> 0}: particles ${rec.particles}, varS ${rec.varS.toFixed(2)} (after the first period ${rec.varSAfter.toFixed(2)}), ` +
          `periodic share ${(100 * rec.share).toFixed(1)}% (fitted ${(100 * rec.shareFit).toFixed(1)}%), R^2 ${rec.r2.toFixed(4)}, a ${rec.a.toFixed(4)}, b ${rec.b.toFixed(4)}, ` +
          `varX ${rec.varX.toFixed(1)}, varY ${rec.varY.toFixed(1)}, covXY ${rec.covXY.toFixed(1)}, ` +
          `start: var of column sums ${rec.varCol0.toFixed(2)}, of row sums ${rec.varRow0.toFixed(2)}, lag-1 ${rec.lagCol0.toFixed(3)} / ${rec.lagRow0.toFixed(3)}, ` +
          `lines ${rec.lines.map((v) => (100 * v).toFixed(1)).join('/')}`,
      );
    }
  }
}
fs.writeFileSync(outFile, out.map((r) => JSON.stringify(r)).join('\n') + '\n');
