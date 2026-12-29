// The reaction behind the About tab: two nuclei meet, become one compound nucleus, and it breaks up, in every round by another exit. frame(t) says
// where everything is at a time, in seconds. Nothing here knows the page: Reaction.jsx draws it, tests/test_page_logic.py checks it.
// Lengths are in radii of one disc, from the point where the rays start; x to the right, y down, z to the reader. Angles are in degrees from x to y.
//
// It is no particular reaction, but a possible one. The 13 discs are the same from beginning to end, so none is lost and none changes its colour.
// All is seen from the centre of mass, which stays where it is: pieces fly apart back to back, light ones fast and heavy ones slowly.
//
// The discs are solid balls: they push each other away, so one can be in front of another but never goes through it. A nucleus is held together by a
// pull toward its middle, like a drop. Pulled less along one direction than across it, the drop gets long: so it wobbles after the collision and
// tears at the end. Nothing starts or stops at once: every change of a force takes some tenths of a second, and the balls, which tremble a little
// where they push each other, are shown at the mean of their places over a short time. A round is calculated in small steps, not much further than it
// is looked at, and only once.

export const TIMES = { meet: 4, breakup: 8.7, end: 13.5 };
export const STILL = 6.4;      // the compound nucleus, for a picture that does not move

// What leaves first, and where to. The nucleus that is left can fall into three equal pieces (`then`: their directions). None goes to the upper
// left, where the headline is. `turn`: how the two nuclei are turned when they come, in degrees, so that the right discs lie on the right side
// when it breaks up (found by trying)
export const EXITS = [
  { way: 78, out: { red: 1 }, turn: [82, 59] },
  { way: 300, out: { red: 2, yellow: 2 }, turn: [188, 57] },
  { way: 45, wave: true, turn: [157, 44] },
  { way: 294, out: { yellow: 1 }, turn: [283, 62] },
  { way: 62, out: { red: 1 }, then: [114, 234, 354], turn: [282, 259] },
];
const FROM = 84;                       // the small nucleus comes from below, the large one from above
const LATER = 1.6;                     // seconds from the first piece to the other three
const TWO = 2.004;                     // two balls that touch, in the picture
const SIDE = 2.02;                     // from the middle of a ball to that of the next one

// the colour of each disc: the first four are the small nucleus
export const KINDS = [..."ryryryryryryr"].map((c) => (c === "r" ? "red" : "yellow"));
const ALL = KINDS.map((_, i) => i), SMALL = ALL.slice(0, 4), LARGE = ALL.slice(4), AXES = [0, 1, 2];

// ---- small helpers
// Browsers may differ in the last digits of a sine, and that would grow in a long calculation: rounded, all of them get the same round
const same = (v) => Math.round(v * 1e9) / 1e9;
const toward = (deg) => [same(Math.cos((deg * Math.PI) / 180)), same(Math.sin((deg * Math.PI) / 180)), 0];
const clamp = (v) => Math.min(1, Math.max(0, v));
const soft = (v) => { const s = clamp(v); return s * s * (3 - 2 * s); };
const dot = (p, q) => p[0] * q[0] + p[1] * q[1] + p[2] * q[2];
const cross = (p, q) => [p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]];

// How far apart two nuclei are that repel each other, `time` after (or before) they were at rest at the distance `near`: far away the speed is `fast`
function apart(time, near, fast) {
  const k = (2 * fast * Math.max(0, time)) / near;
  let u = Math.asinh(k);
  for (let i = 0; i < 12; i++) u -= (u + Math.sinh(u) - k) / (1 + Math.cosh(u));
  return same((near / 2) * (1 + Math.cosh(u)));
}

// ---- how the two nuclei look when they come: four balls, two before the other two, and nine, one in the middle of two rings
const ring = (n, r, z, turn = 0) => ALL.slice(0, n).map((i) => { const [c, s] = toward(((i + turn) * 360) / n); return [r * c, r * s, z]; });
const FOUR = [...ring(2, 1.01, 0.714), ...ring(2, 1.01, -0.714, 0.5)], NINE = [[0, 0, 0], ...ring(4, 1.73, 1.05), ...ring(4, 1.73, -1.05, 0.5)];
// All nuclei turn about one leaning axis. Four balls turn like a wheel, so that none ever hides behind another
const LEAN = [0.36, 0.861, 0.36], WHEEL = [0, 0, 1];
const axis = (n) => (n === 4 ? WHEEL : LEAN);
function turned(p, u, deg) {
  const [c, s] = toward(deg), w = cross(u, p), d = dot(u, p);
  return AXES.map((a) => c * p[a] + s * w[a] + (1 - c) * d * u[a]);
}

// ---- one round
const STEPS = 120, KEEP = 2;           // steps in a second, and every which one is kept
const PULL = 34, DRAG = 7;             // how hard a drop is held together, and how soon its balls come to rest in it
const MERGE = 0.7, PART = 0.5;         // seconds in which two drops become one, and in which the pieces take their own way
// the weights of the mean over time: a bell, 0.07 s wide, with the sum 1
const WIDE = (0.07 * STEPS) / KEEP, REACH = Math.ceil(2.5 * WIDE);
const BELL = Array.from({ length: 2 * REACH + 1 }, (_, i) => Math.exp(-0.5 * ((i - REACH) / WIDE) ** 2)), SUM = BELL.reduce((s, w) => s + w, 0);

// solid balls: two that are closer than `side` move apart, each by half of what is missing, until none are or after `tries` rounds
function keepApart(x, side, tries) {
  for (let k = 0, most = 1; k < tries && most > 0.003; k++) {
    most = 0;
    for (let i = 1; i < x.length; i++) for (let j = 0; j < i; j++) {
      const p = x[i], q = x[j], dx = p[0] - q[0], dy = p[1] - q[1], dz = p[2] - q[2], dd = dx * dx + dy * dy + dz * dz;
      if (dd >= side * side) continue;
      const d = Math.sqrt(dd), m = (side - d) / (2 * d);
      most = Math.max(most, side - d);
      p[0] += m * dx; p[1] += m * dy; p[2] += m * dz; q[0] -= m * dx; q[1] -= m * dy; q[2] -= m * dz;
    }
  }
}

export function calculate({ way, out, wave, then, turn }) {
  const { meet, breakup } = TIMES, h = 1 / STEPS, from = toward(FROM), to = toward(way), N = ALL.length;
  const x = ALL.map(() => [0, 0, 0]), v = ALL.map(() => [0, 0, 0]), kept = [], shown = [];
  let drops;                           // the nuclei there are now: { discs, at(t): the middle, front: of four balls, the two before the others, born }

  const mean = (discs) => AXES.map((a) => { let m = 0; for (const i of discs) m += x[i][a]; return m / discs.length; });
  // of the discs `among`, those furthest in a direction, as many of each colour as asked
  const pick = (among, want, u) => Object.entries(want).flatMap(([kind, n]) => among.filter((i) => KINDS[i] === kind).sort((i, j) => dot(x[j], u) - dot(x[i], u)).slice(0, n));
  const drop = (discs, at, born) => ({ discs, at, born, front: discs.length === 4 ? [...discs].sort((i, j) => x[j][2] - x[i][2]).slice(0, 2) : null });
  // a drop falls into pieces: their middles start where they are and soon move straight apart, each its own way. `share` of the distance is its part,
  // so that the centre of mass stays with the drop
  const split = (pieces, ways, share, whole, t0, near, fast) => pieces.map((discs, i) => {
    const m = mean(discs), c = whole(t0), u = toward(ways[i]);
    return drop(discs, (t) => {
      const d = whole(t), k = apart(t - t0, near, fast), s = soft((t - t0) / PART);
      return AXES.map((a) => d[a] + (k / near) * (1 - s) * (m[a] - c[a]) + k * share(discs.length) * s * u[a]);
    }, t0);
  });

  // The two nuclei at the start. Left alone they would turn round at a distance of 4, a little after `meet`; but they touch before that, still
  // moving, and from then on their two middles become one
  let fused = Infinity;
  const coming = (share) => (t) => { const d = share * apart(meet + 0.3 - t, 4, 9) * (1 - soft((t - fused) / MERGE)); return from.map((c) => d * c); };
  drops = [[SMALL, FOUR, coming(LARGE.length / N)], [LARGE, NINE, coming(-SMALL.length / N)]].map(([discs, shape, at], k) => {
    const c = at(0);
    discs.forEach((i, j) => { const p = turned(shape[j], axis(discs.length), turn[k]); x[i] = AXES.map((a) => c[a] + p[a]); });
    return drop(discs, at, -Infinity);
  });

  let step = 0, phase = 0;
  function next() {
    const t = step * h, since = t - fused, after = t - breakup;
    if (step % KEEP === 0) kept.push(x.map((p) => [...p]));
    if (phase === 0 && since >= MERGE) { drops = [drop(ALL, () => [0, 0, 0], t)]; phase = 1; }
    if (phase === 1 && after >= 0) {
      phase = 2;
      if (!wave) {
        const first = pick(ALL, out, to), left = ALL.filter((i) => !first.includes(i)), a = mean(first), b = mean(left);
        drops = split([first, left], [way, way + 180], (n) => 1 - n / N, () => [0, 0, 0], t, same(Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2])), 8.5);
      }
    }
    if (phase === 2 && then && after >= LATER) {
      phase = 3;
      const { discs, at } = drops[1]; let free = discs;
      const three = then.map((w) => { const p = pick(free, { red: 2, yellow: 2 }, toward(w)); free = free.filter((i) => !p.includes(i)); return p; });
      drops = [drops[0], ...split(three, then, () => same(Math.sqrt(1 / 3)), at, t, 3.4, 11)];
    }
    // the compound nucleus: it swings back and forth after the collision, and gets long before it breaks. It is hot and turns fast, the others do not
    const swing = since > 0 ? 0.5 * soft(since / 0.5) * same(Math.exp(-since / 1.5) * Math.cos(4.4 * since)) : 0;
    const tear = wave ? 0 : 0.85 * soft((after + 1.3) / 1.3) * (1 - soft(after / 0.4));
    const loose = then ? 0.5 * soft((after - LATER + 0.8) / 0.8) * (1 - soft((after - LATER) / 0.4)) : 0;
    const one = soft(since / MERGE), heat = 9 * (0.15 + 0.85 * one - 0.9 * soft((after - 0.2) / 1.2)), spin = 0.35 + 1.1 * one - 1.1 * soft(after);
    for (const { discs, at, front, born } of drops) {
      const c = at(t), n = at(t + h), grown = soft((t - born) / PART);
      // four balls that have just left turn less and less about the common axis, and more and more like a wheel
      const own = axis(discs.length), w = AXES.map((a) => spin * (own[a] * grown + LEAN[a] * (1 - grown)));
      for (const i of discs) {
        const r = AXES.map((a) => x[i][a] - c[a]), along = 2 * dot(r, from), across = 2 * dot(r, to), about = cross(w, r);
        const shake = [Math.sin((3.1 + 0.23 * i) * t + 2.4 * i), Math.sin((4.3 - 0.19 * i) * t + 1.7 * i), Math.sin((3.7 + 0.11 * i) * t + 0.9 * i)];
        for (const a of AXES) {
          const rest = front && a === 2 ? (front.includes(i) ? 0.714 : -0.714) * grown * (phase ? 1 : 1 - one) : 0;
          const pull = r[a] - rest - swing * (along * from[a] - r[a]) - tear * (across * to[a] - r[a]) - loose * r[a];
          v[i][a] += h * (heat * same(shake[a]) - PULL * pull - DRAG * (v[i][a] - (n[a] - c[a]) / h - about[a]));
        }
      }
    }
    const before = x.map((p) => [...p]);
    for (const i of ALL) for (const a of AXES) x[i][a] += h * v[i][a];
    let close = Infinity;
    for (const i of LARGE) for (const j of SMALL) close = Math.min(close, AXES.reduce((s, a) => s + (x[i][a] - x[j][a]) ** 2, 0));
    keepApart(x, SIDE, 30);
    if (fused === Infinity && close < (SIDE + 0.2) ** 2) fused = t;
    const m = mean(ALL);
    for (const i of ALL) for (const a of AXES) { x[i][a] -= m[a]; v[i][a] = (x[i][a] - before[i][a]) / h; }
    step++;
  }
  // picture number k: every ball at the mean of its places a little before and after
  function still(k) {
    while (kept.length <= k + REACH) next();
    const p = ALL.map((i) => AXES.map((a) => { let s = 0; for (let b = -REACH; b <= REACH; b++) s += BELL[b + REACH] * kept[Math.max(0, k + b)][i][a]; return s / SUM; }));
    keepApart(p, TWO, 12);
    return p;
  }
  // the places at the time t, and when the two nuclei touched, if they have
  return (t) => {
    const k = Math.floor((t * STEPS) / KEEP), s = (t * STEPS) / KEEP - k, p = (shown[k] ??= still(k)), q = (shown[k + 1] ??= still(k + 1));
    return { discs: ALL.map((i) => ({ x: p[i][0] + s * (q[i][0] - p[i][0]), y: p[i][1] + s * (q[i][1] - p[i][1]), z: p[i][2] + s * (q[i][2] - p[i][2]) })), fused, drops: drops.map((d) => d.discs) };
  };
}

const rounds = EXITS.map(() => null);

// The picture at a time: the 13 discs in the order of KINDS, the gamma ray, whether the sky is full of rays, and how much is shown (0 to 1): at the
// end of a round everything that is still in view fades into the sky, and the next pair comes out of it
export function frame(time) {
  const t = time % TIMES.end, n = Math.floor(time / TIMES.end) % EXITS.length, after = t - TIMES.breakup, { way, wave } = EXITS[n];
  const { discs, fused } = (rounds[n] ??= calculate(EXITS[n]))(t), far = Math.max(0, after) * 13, [ux, uy] = toward(way);
  return {
    discs,
    wave: { x: far * ux, y: far * uy, angle: way, shown: Boolean(wave) && after >= 0 },
    rays: t >= fused + MERGE && after < 0,      // not at the first touch: the two are still apart then, and the rays would start inside the large one
    shown: soft(t / 0.8) * soft((TIMES.end - t) / 1.1),
  };
}
