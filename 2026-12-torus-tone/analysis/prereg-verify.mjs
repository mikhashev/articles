// Zcode: a second computation of what scripts/local-count-periodic-part.ts (commit bc8a97e) writes per start.
// The start states are the ones the script's rows name; everything else is written anew here: BigInt
// xorshift32, referenceApplyPartition instead of MargolusEngine, the count S(t) kept whole, two-pass variances.
// Exploratory configurations only; the rows do not carry the number of periods, so it is given.
// Usage: node prereg-verify.mjs <tree root> <starts.jsonl of the script> <origin|edge> <periods> <out jsonl>
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [root, rowsFile, windowAt, periodsText, outFile] = process.argv.slice(2);
const periods = Number(periodsText);
const imp = (p) => import(pathToFileURL(path.join(root, p)).href);
const { referenceApplyPartition } = await imp('src/core/referenceEngine.ts');
const { HPP_GAS_RULE } = await imp('src/core/rules.ts');

const WORD = (1n << 32n) - 1n;
/** xorshift32 with the shifts 13, 17 and 5, one 32-bit word per call, counted in whole numbers. */
function outputs(seed) {
  let x = BigInt(seed);
  return () => {
    x = (x ^ ((x << 13n) & WORD)) & WORD;
    x = x ^ (x >> 17n);
    x = (x ^ ((x << 5n) & WORD)) & WORD;
    return x;
  };
}

function startState(n, density, seed) {
  const next = outputs(seed);
  for (let i = 0; i < 64; i += 1) next();
  const limit = BigInt(Math.floor(density * 4294967296));
  const cells = new Uint8Array(n * n);
  let total = 0;
  for (let i = 0; i < cells.length; i += 1) {
    cells[i] = next() < limit ? 1 : 0;
    total += cells[i];
  }
  return { cells, total };
}

const mean = (v) => {
  let s = 0;
  for (const x of v) s += x;
  return s / v.length;
};
const variance = (v) => {
  const m = mean(v);
  let s = 0;
  for (const x of v) s += (x - m) ** 2;
  return s / v.length;
};
const wrap = (v, n) => ((v % n) + n) % n;
/** The start profile's value that line x carries at step t: left-moving where x - t is even, right-moving where it is odd. */
const carried = (profile, t, x, n) => {
  const d = x - t;
  return profile[wrap(d % 2 === 0 ? d : x + t, n)];
};

function recompute(row) {
  const n = row.size;
  const w = row.window;
  const { cells, total } = startState(n, row.density, row.seed);
  const columns = new Float64Array(n);
  const lines = new Float64Array(n);
  for (let y = 0; y < n; y += 1) {
    for (let x = 0; x < n; x += 1) {
      columns[x] += cells[y * n + x];
      lines[y] += cells[y * n + x];
    }
  }
  const x0 = windowAt === 'edge' ? n - w / 2 : 0;
  const model = new Float64Array(n);
  const xUnder = new Float64Array(n);
  const yUnder = new Float64Array(n);
  for (let phi = 0; phi < n; phi += 1) {
    let underX = 0;
    let underY = 0;
    for (let k = 0; k < w; k += 1) {
      const x = wrap(x0 + k, n);
      underX += carried(columns, phi, x, n);
      underY += carried(lines, phi, x, n);
    }
    xUnder[phi] = underX;
    yUnder[phi] = underY;
    model[phi] = (w / n) * (underX + underY) - (w * w * total) / (n * n);
  }

  const steps = periods * n;
  const s = new Uint16Array(steps);
  let a = cells;
  let b = new Uint8Array(n * n);
  for (let t = 0; t < steps; t += 1) {
    if (t > 0) {
      // The t-th partition pass starts at phase 0 and alternates: its phase is (t - 1) mod 2.
      referenceApplyPartition(a, b, n, n, (t + 1) % 2, HPP_GAS_RULE);
      [a, b] = [b, a];
    }
    let count = 0;
    for (let j = 0; j < w; j += 1) {
      const rowStart = wrap(x0 + j, n) * n;
      for (let i = 0; i < w; i += 1) count += a[rowStart + wrap(x0 + i, n)];
    }
    s[t] = count;
  }

  const fold = new Float64Array(n);
  const first = new Float64Array(n);
  const second = new Float64Array(n);
  const evenPeriods = new Float64Array(n);
  const oddPeriods = new Float64Array(n);
  const quarters = [0, 1, 2, 3].map(() => new Float64Array(n));
  for (let t = 0; t < steps; t += 1) {
    (t < steps / 2 ? first : second)[t % n] += s[t];
    (Math.floor(t / n) % 2 === 0 ? evenPeriods : oddPeriods)[t % n] += s[t];
    quarters[Math.min(3, Math.floor(t / (steps / 4)))][t % n] += s[t];
  }
  for (let phi = 0; phi < n; phi += 1) {
    fold[phi] = first[phi] + second[phi];
    first[phi] /= periods / 2;
    second[phi] /= periods / 2;
    evenPeriods[phi] /= periods / 2;
    oddPeriods[phi] /= periods / 2;
    for (const quarter of quarters) quarter[phi] /= periods / 4;
  }
  for (let phi = 0; phi < n; phi += 1) fold[phi] /= periods;

  const totalVariance = variance(s);
  const periodicVariance = variance(fold);
  const modelMean = mean(model);
  const foldMean = mean(fold);
  let cov = 0;
  let modelVariance = 0;
  for (let phi = 0; phi < n; phi += 1) {
    cov += (model[phi] - modelMean) * (fold[phi] - foldMean);
    modelVariance += (model[phi] - modelMean) ** 2;
  }
  const slope = cov / modelVariance;
  const intercept = foldMean - slope * modelMean;
  let residual = 0;
  let noise = 0;
  for (let phi = 0; phi < n; phi += 1) {
    residual += (fold[phi] - intercept - slope * model[phi]) ** 2;
    noise += ((first[phi] - second[phi]) / 2) ** 2;
  }
  residual /= n;
  noise /= n;
  // Diagnostics of my own, not compared with the script: what in the residual repeats from one half to the other.
  // Each half's fold is fitted on the model by itself; the mean product of the two half residuals is the part of
  // the residual that is the same in both halves, so not fold noise.
  const fitHalf = (f) => {
    const fm = mean(f);
    let c = 0;
    for (let phi = 0; phi < n; phi += 1) c += (model[phi] - modelMean) * (f[phi] - fm);
    const a = c / modelVariance;
    const k = fm - a * modelMean;
    return { slope: a, r: Float64Array.from(f, (v, phi) => v - k - a * model[phi]) };
  };
  const half1 = fitHalf(first);
  const half2 = fitHalf(second);
  // A second, different split of the same run (even and odd periods): what one split calls the shared part is a
  // sampling fluctuation if the other split's shared part does not follow it from start to start.
  const evenFit = fitHalf(evenPeriods);
  const oddFit = fitHalf(oddPeriods);
  let commonEvenOdd = 0;
  for (let phi = 0; phi < n; phi += 1) commonEvenOdd += evenFit.r[phi] * oddFit.r[phi];
  commonEvenOdd /= n;
  const r = Float64Array.from(fold, (v, phi) => v - intercept - slope * model[phi]);
  let common = 0;
  const lags = [0, 0, 0, 0, 0, 0];
  for (let phi = 0; phi < n; phi += 1) {
    common += half1.r[phi] * half2.r[phi];
    lags.forEach((_, lag) => {
      lags[lag] += r[phi] * r[(phi + lag + 1) % n];
    });
  }
  common /= n;
  const lag = lags[0] / n;
  // Is what the residual holds beyond the noise a periodic second-order series, (X - rho W)(Y - rho W) / (rho N^2),
  // which a product-form closure puts on top of the first-order model? The residual is fitted on it.
  const densityMeasured = total / (n * n);
  const secondOrder = Float64Array.from(xUnder, (xv, phi) => ((xv - densityMeasured * n * w) * (yUnder[phi] - densityMeasured * n * w)) / (densityMeasured * n * n));
  const secondMean = mean(secondOrder);
  let crossSecond = 0;
  let secondVariance = 0;
  for (let phi = 0; phi < n; phi += 1) {
    crossSecond += (secondOrder[phi] - secondMean) * r[phi];
    secondVariance += (secondOrder[phi] - secondMean) ** 2;
  }
  const secondOrderSlope = crossSecond / secondVariance;
  let residualAfter = 0;
  let noiseEvenOdd = 0;
  for (let phi = 0; phi < n; phi += 1) {
    residualAfter += (r[phi] - secondOrderSlope * (secondOrder[phi] - secondMean)) ** 2;
    noiseEvenOdd += ((evenPeriods[phi] - oddPeriods[phi]) / 2) ** 2;
  }
  residualAfter /= n;
  noiseEvenOdd /= n;
  // The run in four quarters: the product of two quarters' residual series is the part both share. A periodic part
  // gives the same product at every separation of the quarters; a slowly decaying part gives less for distant ones.
  const quarterFits = quarters.map(fitHalf);
  const pair = (p, q) => {
    let value = 0;
    for (let phi = 0; phi < n; phi += 1) value += quarterFits[p].r[phi] * quarterFits[q].r[phi];
    return value / n;
  };
  const quarterProducts = [
    (pair(0, 1) + pair(1, 2) + pair(2, 3)) / 3,
    (pair(0, 2) + pair(1, 3)) / 2,
    pair(0, 3),
  ];
  const predictedPeriodicVariance = modelVariance / n;
  const predictedNonPeriodic = w * w * densityMeasured * (1 - densityMeasured) * (1 - w / n) ** 2;
  return {
    densityMeasured,
    periodicVariance,
    totalVariance,
    nonPeriodicVariance: totalVariance - periodicVariance,
    share: periodicVariance / totalVariance,
    slope,
    intercept,
    residual,
    splitHalfNoise: noise,
    predictedPeriodicVariance,
    predictedShare: predictedPeriodicVariance / (predictedPeriodicVariance + predictedNonPeriodic),
    commonPartOfResidual: common,
    commonPartEvenOddSplit: commonEvenOdd,
    lagProductsOverResidual: lags.map((value) => value / n / residual),
    slopeOfEachHalf: [half1.slope, half2.slope],
    slopeOfEvenAndOddPeriods: [evenFit.slope, oddFit.slope],
    ratioAfterSecondOrder: residualAfter / noise,
    secondOrderSlope,
    secondOrderVarianceOverNoise: secondVariance / n / noise,
    quarterProductsOverNoise: quarterProducts.map((value) => value / noise),
    quarterOwnOverNoise: quarterFits.reduce((sum, fit) => sum + variance(fit.r), 0) / 4 / noise,
    evenOddNoiseOverHalfNoise: noiseEvenOdd / noise,
    residualSeries: Array.from(r),
    secondOrderSeries: Array.from(secondOrder, (v) => v - secondMean),
  };
}

const FIELDS = [
  'densityMeasured', 'periodicVariance', 'totalVariance', 'nonPeriodicVariance', 'share', 'slope', 'intercept',
  'residual', 'splitHalfNoise', 'predictedPeriodicVariance', 'predictedShare',
];
const rows = fs.readFileSync(rowsFile, 'utf8').split('\n').filter((line) => line.trim()).map((line) => JSON.parse(line));
const worst = Object.fromEntries(FIELDS.map((f) => [f, { rel: 0, where: '' }]));
const started = Date.now();
const out = [];
rows.forEach((row, index) => {
  const mine = recompute(row);
  const line = { size: row.size, window: row.window, density: row.density, seed: row.seed, windowAt, periods, mine, ratio: mine.residual / mine.splitHalfNoise };  out.push(line);
  let rowWorst = 0;
  for (const field of FIELDS) {
    const rel = Math.abs(mine[field] - row[field]) / Math.max(Math.abs(row[field]), 1e-12);
    rowWorst = Math.max(rowWorst, rel);
    if (rel > worst[field].rel) worst[field] = { rel, where: `N=${row.size} seed=${row.seed}` };
  }
  console.log(
    `row ${index + 1} of ${rows.length}: N=${row.size} W=${row.window} rho=${row.density} seed=${row.seed}: ` +
      `largest relative difference ${rowWorst.toExponential(2)}; slope ${mine.slope.toFixed(4)}, ` +
      `residual/noise ${line.ratio.toFixed(3)} (${((Date.now() - started) / 1000).toFixed(0)} s)`,
  );
});
fs.writeFileSync(outFile, out.map((line) => JSON.stringify(line)).join('\n') + '\n');
console.log(`periods ${periods}, window ${windowAt}, ${rows.length} rows`);
for (const field of FIELDS) console.log(`  ${field}: largest relative difference ${worst[field].rel.toExponential(2)} (${worst[field].where})`);
