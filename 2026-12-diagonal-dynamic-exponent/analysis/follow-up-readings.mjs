// The readings E1-E3 of the exploratory follow-up plan, section 4, the local slopes of Section 4 of the
// article, and the reports beside the frozen verdict in Section 3.2. Reads the bootstrap arrays `z-<label>.f64` that `analyse` writes (10,000 float64
// values each, little-endian) in the frozen run's folder and in the follow-up's folders, and the
// summaries shipped with the article. Intervals take sorted[floor(p * n)], as the lab's script does.
//
//   node follow-up-readings.mjs <frozen-run folder> <follow-up folder> <article folder>
//
// The follow-up folder holds the subfolders all, lower4, upper4, lower3 and upper3.
import fs from 'node:fs';
import path from 'node:path';

const [frozen, followUp, article] = process.argv.slice(2);
if (!frozen || !followUp || !article) {
  console.error('usage: node follow-up-readings.mjs <frozen-run folder> <follow-up folder> <article folder>');
  process.exit(2);
}
const read = (dir, label) => {
  const b = fs.readFileSync(path.join(dir, `z-${label}.f64`));
  return new Float64Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
};
const interval = (a) => {
  const s = Array.from(a).filter(Number.isFinite).sort((x, y) => x - y);
  const q = (p) => s[Math.min(s.length - 1, Math.floor(p * s.length))];
  return { lo: q(0.025), hi: q(0.975), n: s.length, mean: s.reduce((x, y) => x + y, 0) / s.length };
};
const sub = (a, b) => a.map((x, i) => x - b[i]);
const f = (x, d = 4) => x.toFixed(d);
const show = (name, a) => {
  const r = interval(a);
  const below = Array.from(a).filter((x) => Number.isFinite(x) && x < 0).length / r.n;
  console.log(`${name}: mean ${f(r.mean)}, 95 % ${f(r.lo)} .. ${f(r.hi)} (${r.n} resamples, ${(100 * below).toFixed(1)} % below 0)`);
};

const sub4 = (sub) => path.join(followUp, sub);
const hpp = (c) => `hpp_gas_0.25_${c}`;
const ctl = (c) => `control-a_0.25_${c}`;

console.log('E1: d1 = z(lower4, W = 3 tau) - z(frozen run), paired by resample');
for (const c of ['rr_m1_f01', 'jj_m1_f01', 'rr_m2_f01', 'jj_m2_f01']) {
  show(`  ${c}`, sub(read(sub4('lower4'), hpp(c)), read(frozen, hpp(c))));
}

console.log('E2: D = s_hpp - s_A, s = z(upper4) - z(lower4); the reference is control A\'s mass channel');
const s = (rule, c) => sub(read(sub4('upper4'), rule(c)), read(sub4('lower4'), rule(c)));
for (const c of ['rr_m1_f01', 'jj_m1_f01', 'rr_m2_f01', 'jj_m2_f01']) {
  const ref = c.replace('jj', 'rr');
  show(`  s_hpp ${c}`, s(hpp, c));
  show(`  D ${c} (against A ${ref})`, sub(s(hpp, c), s(ctl, ref)));
}
show('  s_A rr_m1_f01', s(ctl, 'rr_m1_f01'));

console.log('E2 beside: three sizes, s3 = z(upper3) - z(lower3)');
const s3 = (rule, c) => sub(read(sub4('upper3'), rule(c)), read(sub4('lower3'), rule(c)));
show('  D3 rr_m1_f01', sub(s3(hpp, 'rr_m1_f01'), s3(ctl, 'rr_m1_f01')));

console.log('Frozen run, reports beside the verdict (paired by resample index; starts of different rules drawn separately)');
const frozenSummary = JSON.parse(fs.readFileSync(path.join(article, 'summaries', 'frozen-run.json'), 'utf8')).report;
const zf = (k) => frozenSummary[k].z;
for (const c of ['rr', 'jj']) {
  console.log(`  same rule, z(0.25) - z(0.5), ${c} m1: point ${f(zf(`hpp_gas|0.25|${c}|m1|f01`) - zf(`hpp_gas|0.5|${c}|m1|f01`), 3)}`);
  show(`    ${c}`, sub(read(frozen, `hpp_gas_0.25_${c}_m1_f01`), read(frozen, `hpp_gas_0.5_${c}_m1_f01`)));
  for (const rho of ['0.25', '0.5']) {
    console.log(`  m 2 against A's m 1 mass, ${rho} ${c}: point ${f(zf(`hpp_gas|${rho}|${c}|m2|f01`) - zf(`control-a|${rho}|rr|m1|f01`), 3)}`);
    show(`    ${rho} ${c}`, sub(read(frozen, `hpp_gas_${rho}_${c}_m2_f01`), read(frozen, `control-a_${rho}_rr_m1_f01`)));
  }
}
console.log(`  control B family f1 judged like the object, 0.25: point ${f(zf('control-b|0.25|rr|m1|f1') - zf('control-a|0.25|rr|m1|f01'), 3)}`);
show('    B f1', sub(read(frozen, 'control-b_0.25_rr_m1_f1'), read(frozen, 'control-a_0.25_rr_m1_f01')));
for (const r of ['hpp_gas|0.25|rr', 'hpp_gas|0.25|jj', 'control-a|0.25|rr']) {
  const p1 = frozenSummary[`${r}|m1|f01`].points, p2 = frozenSummary[`${r}|m2|f01`].points;
  console.log(`  same k, tau(2L, m 2) / tau(L, m 1), ${r}: ${[1, 2, 3].map((i) => f(p2[i].tau / p1[i - 1].tau, 3)).join(' / ')}`);
}

const summary = JSON.parse(fs.readFileSync(path.join(article, 'summaries', 'follow-up-all.json'), 'utf8'));
console.log('E3 and local slopes (follow-up, all sizes)');
for (const rule of ['hpp_gas', 'control-a']) {
  for (const ch of ['rr', 'jj']) {
    const p1 = summary.report[`${rule}|0.25|${ch}|m1|f01`].points;
    const p2 = summary.report[`${rule}|0.25|${ch}|m2|f01`].points;
    const local = (p) => p.slice(1).map((q, i) => f(Math.log(q.tau / p[i].tau) / Math.log(2), 3)).join(' / ');
    const frozenTau512 = frozenSummary[`${rule}|0.25|${ch}|m1|f01`].points[3].tau;
    console.log(`  ${rule} ${ch}: E3 tau(1024, m 2) / tau(512, m 1) = ${f(p2[4].tau / p1[3].tau)} (follow-up tau(512)), ${f(p2[4].tau / frozenTau512)} (frozen-run tau(512))`);
    console.log(`    m 1 tau ${p1.map((q) => f(q.tau, 1)).join(' / ')}; W/tau ${p1.map((q) => f(q.window / q.tau, 2)).join(' ')}; local slopes ${local(p1)}`);
    console.log(`    m 2 local slopes ${local(p2)}`);
  }
}

// Local exponents between neighbouring sizes with bootstrap intervals: z over a set of sizes is linear in the
// four differences d_j = log tau(L_{j+1}) - log tau(L_j), so the five fits (all, lower4, upper4, lower3,
// upper3) give d_j per resample by least squares; the local exponent is d_j / ln 2.
const SIZES = [64, 128, 256, 512, 1024];
const SETS = { all: [0, 1, 2, 3, 4], lower4: [0, 1, 2, 3], upper4: [1, 2, 3, 4], lower3: [0, 1, 2], upper3: [2, 3, 4] };
const rowFor = (idx) => {
  // z = slope of log tau against log L over the set; log tau(L_i) = y0 + sum_{j < i} d_j.
  const xs = idx.map((i) => Math.log(SIZES[i]));
  const mx = xs.reduce((a, b) => a + b, 0) / xs.length;
  const sxx = xs.reduce((a, x) => a + (x - mx) ** 2, 0);
  const row = [0, 0, 0, 0];
  idx.forEach((i, k) => { for (let j = 0; j < i; j += 1) row[j] += (xs[k] - mx) / sxx; });
  return row;
};
const solve4 = (rows, b) => {
  // normal equations, 4 x 4
  const A = [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]], v = [0, 0, 0, 0];
  rows.forEach((r, k) => { for (let i = 0; i < 4; i += 1) { v[i] += r[i] * b[k]; for (let j = 0; j < 4; j += 1) A[i][j] += r[i] * r[j]; } });
  for (let c = 0; c < 4; c += 1) {
    let p = c; for (let r = c + 1; r < 4; r += 1) if (Math.abs(A[r][c]) > Math.abs(A[p][c])) p = r;
    [A[c], A[p]] = [A[p], A[c]]; [v[c], v[p]] = [v[p], v[c]];
    for (let r = 0; r < 4; r += 1) if (r !== c) { const fct = A[r][c] / A[c][c]; for (let j = c; j < 4; j += 1) A[r][j] -= fct * A[c][j]; v[r] -= fct * v[c]; }
  }
  return v.map((x, i) => x / A[i][i]);
};
console.log('Local exponents with bootstrap 95 % intervals (follow-up, m 1)');
for (const [name, lab] of [['hpp_gas mass', 'hpp_gas_0.25_rr_m1_f01'], ['hpp_gas momentum', 'hpp_gas_0.25_jj_m1_f01'], ['control-a mass', 'control-a_0.25_rr_m1_f01']]) {
  const names = Object.keys(SETS);
  const rows = names.map((n) => rowFor(SETS[n]));
  const arrays = names.map((n) => read(sub4(n), lab));
  const nres = arrays[0].length;
  const local = [[], [], [], []];
  const lastFirst = [], lastSecond = [];
  let maxResidual = 0;
  for (let r = 0; r < nres; r += 1) {
    const b = arrays.map((a) => a[r]);
    if (!b.every(Number.isFinite)) continue;
    const d = solve4(rows, b);
    rows.forEach((row, k) => { maxResidual = Math.max(maxResidual, Math.abs(row.reduce((a, x, j) => a + x * d[j], 0) - b[k])); });
    d.forEach((x, j) => local[j].push(x / Math.log(2)));
    lastFirst.push((d[3] - d[0]) / Math.log(2));
    lastSecond.push((d[3] - d[1]) / Math.log(2));
  }
  console.log(`  ${name}: ${local.map((a) => { const r = interval(a); return `${f(r.mean, 3)} (${f(r.lo, 3)} .. ${f(r.hi, 3)})`; }).join(' / ')}; largest residual ${maxResidual.toExponential(1)}`);
  show(`    last minus first`, lastFirst);
  show(`    last minus second`, lastSecond);
}
