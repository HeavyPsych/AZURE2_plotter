// The reaction behind the About tab: two nuclei meet, become one compound nucleus, and it breaks up, in every round by another exit. frame(t) says
// where everything is at a time, in seconds. Nothing here knows the page: Reaction.jsx draws it, tests/test_page_logic.py checks it.
// Lengths are in radii of one disc, from the point where the rays start; x to the right, y down, z to the reader. Angles are in degrees from x to y.
//
// It is no particular reaction, but a possible one. The 13 discs are the same from beginning to end, so none is lost and none changes its colour.
// All is seen from the centre of mass, which stays where it is: pieces fly apart back to back, light ones fast and heavy ones slowly.

export const TIMES = { meet: 4, breakup: 8.7, end: 13.5 };
export const STILL = 6.4;      // the compound nucleus, for a picture that does not move

// What leaves first, and where to. The nucleus that is left can fall into three equal pieces (`then`: their directions). None goes to the upper
// left, where the headline is.
const EXITS = [
  { way: 78, out: { red: 1 } },
  { way: 300, out: { red: 2, yellow: 2 } },
  { way: 45, wave: true },
  { way: 312, out: { yellow: 1 } },
  { way: 62, out: { red: 1 }, then: [114, 234, 354] },
];
const FROM = 84, SMALL = { red: 2, yellow: 2 };      // the small nucleus comes from below, the large one from above
const LATER = 1.6;                                   // seconds from the first piece to the other three
const SNAP = 0.5;                                    // seconds in which two nuclei become one, or one becomes two

// ---- shapes: where the discs of a nucleus lie. Each has its middle at 0
const ring = (n, r, z, turn = 0) => Array.from({ length: n }, (_, i) => { const a = ((i + turn) * 2 * Math.PI) / n; return [r * Math.cos(a), r * Math.sin(a), z]; });
const shell = [[0, 0, 1.8], ...ring(5, 1.61, 0.805), ...ring(5, 1.61, -0.805, 0.5), [0, 0, -1.8]];      // the corners of an icosahedron
const SHAPES = {
  1: [[0, 0, 0]],
  4: [[0.96, 0, 0.68], [-0.96, 0, 0.68], [0, 0.96, -0.68], [0, -0.96, -0.68]],
  9: [[0, 0, 0], ...ring(4, 1.42, 0.86), ...ring(4, 1.42, -0.86, 0.5)],
  12: shell,
  13: [[0, 0, 0], ...shell],
};
const BALL = SHAPES[13];
// the colour of each disc, by its place in the compound nucleus: one in the middle, one at the top, two rings of five, one at the bottom
export const KINDS = [..."rryryryryryry"].map((c) => (c === "r" ? "red" : "yellow"));
const ALL = KINDS.map((_, i) => i);

// ---- small helpers
const clamp = (v) => Math.min(1, Math.max(0, v));
const soft = (v) => { const s = clamp(v); return s * s * (3 - 2 * s); };
const toward = (deg) => [Math.cos((deg * Math.PI) / 180), Math.sin((deg * Math.PI) / 180), 0];
const add = (p, q, k = 1) => [p[0] + k * q[0], p[1] + k * q[1], p[2] + k * q[2]];
const dot = (p, q) => p[0] * q[0] + p[1] * q[1] + p[2] * q[2];
const middle = (ps) => ps.reduce((sum, p) => add(sum, p, 1 / ps.length), [0, 0, 0]);
const centred = (ps) => { const c = middle(ps); return ps.map((p) => add(p, c, -1)); };

// How far apart two nuclei are that repel each other, `time` after (or before) they were at rest at the distance `near`: far away the speed is `fast`
function apart(time, near, fast) {
  const k = (2 * fast * Math.max(0, time)) / near;
  let u = Math.asinh(k);
  for (let i = 0; i < 12; i++) u -= (u + Math.sinh(u) - k) / (1 + Math.cosh(u));
  return (near / 2) * (1 + Math.cosh(u));
}

// All nuclei turn about one leaning axis, the compound nucleus faster
const AXIS = [0.36, 0.86, 0.36].map((v, _, a) => v / Math.hypot(...a));
function turned(p, t, u = AXIS) {
  const a = 0.35 * t + 5 * soft((t - TIMES.meet) / (TIMES.breakup + 1 - TIMES.meet)), c = Math.cos(a), s = Math.sin(a);
  const cross = [u[1] * p[2] - u[2] * p[1], u[2] * p[0] - u[0] * p[2], u[0] * p[1] - u[1] * p[0]];
  return add(add([c * p[0], c * p[1], c * p[2]], cross, s), u, (1 - c) * dot(u, p));
}

// The shape of a nucleus of n discs at a time. Four discs turn like a wheel, so that none ever hides behind another
const shape = (n, t) => SHAPES[n].map((p) => turned(p, t, n === 4 ? [0, 0, 1] : AXIS));

// Longer by `b` along a direction and thinner across it
const stretched = (p, u, b) => add(p.map((v) => v * (1 - b / 2)), u, 1.5 * b * dot(p, u));

// ---- which disc goes with which piece
// From the discs `from`, those that at time t lie furthest in a direction, as many of each colour as asked
function pick(from, want, way, t) {
  const u = toward(way), far = (i) => dot(turned(BALL[i], t), u);
  return Object.entries(want).flatMap(([kind, n]) => from.filter((i) => KINDS[i] === kind).sort((i, j) => far(j) - far(i)).slice(0, n));
}
// Each disc of a piece gets the nearest free place in the shape of the piece, at the time t when it leaves the compound nucleus or enters it
function piece(discs, way, t) {
  const at = centred(discs.map((i) => turned(BALL[i], t))), pairs = [];
  at.forEach((p, a) => shape(discs.length, t).forEach((q, b) => pairs.push([Math.hypot(...add(p, q, -1)), a, b])));
  const place = {}, taken = new Set();
  for (const [, a, b] of pairs.sort((p, q) => p[0] - q[0])) if (!(a in place) && !taken.has(b)) { place[a] = b; taken.add(b); }
  return { discs, places: discs.map((_, a) => place[a]), u: toward(way) };
}
const rest = (from, gone) => from.filter((i) => !gone.includes(i));

const ENTRANCE = (() => { const small = pick(ALL, SMALL, FROM, TIMES.meet); return [piece(small, FROM, TIMES.meet), piece(rest(ALL, small), FROM + 180, TIMES.meet)]; })();
const ROUNDS = EXITS.map((e) => {
  if (e.wave) return e;
  const first = pick(ALL, e.out, e.way, TIMES.breakup), left = rest(ALL, first);
  const pieces = [piece(first, e.way, TIMES.breakup), piece(left, e.way + 180, TIMES.breakup)];
  if (!e.then) return { ...e, pieces };
  let free = left;
  const three = e.then.map((way) => { const p = pick(free, SMALL, way, TIMES.breakup + LATER); free = rest(free, p); return piece(p, way, TIMES.breakup + LATER); });
  return { ...e, pieces, three };
});

// ---- where the discs are
// Discs of a nucleus never lie quite still: each swings around its place, by `heat`
const swing = (i, t) => [Math.sin((3.1 + 0.23 * i) * t + 2.4 * i), Math.sin((4.3 - 0.19 * i) * t + 1.7 * i), Math.sin((3.7 + 0.11 * i) * t + 0.9 * i)];
function nucleus(discs, places, t, heat) {
  const at = shape(discs.length, t);
  return centred(discs.map((i, k) => add(at[places[k]], swing(i, t), 0.17 * heat)));
}

// Two pieces at the distance d, each the further from the centre of mass the lighter it is
function two(pieces, d, t, heat) {
  const out = [];
  for (const p of pieces) nucleus(p.discs, p.places, t, heat).forEach((q, k) => { out[p.discs[k]] = add(q, p.u, d * (1 - p.discs.length / 13)); });
  return out;
}
const between = (a, b, s) => (s <= 0 ? a : s >= 1 ? b : a.map((p, i) => add(p.map((v) => v * (1 - s)), b[i], s)));

function discsAt(t, round) {
  const { meet, breakup } = TIMES, since = t - meet, after = t - breakup;
  const heat = 0.2 + 0.8 * soft(since / SNAP) - 0.75 * soft((after - 0.2) / 1.5);
  // the compound nucleus: long from the collision, it swings back and forth, and gets long again before it breaks
  const ring1 = since > 0 ? 0.34 * Math.exp(-since / 1.3) * Math.cos(4.2 * since) : 0.34, long = round.wave ? 0 : 0.42 * soft((after + 1.5) / 1.5);
  let at = nucleus(ALL, ALL, t, heat).map((p) => stretched(stretched(p, toward(FROM), ring1), toward(round.way), long));
  if (since < SNAP) at = between(two(ENTRANCE, apart(-since, 5.8, 9), t, heat), at, soft(since / SNAP));
  if (after > 0 && round.pieces) at = between(at, two(round.pieces, apart(after, 3.6, 8.5), t, heat), soft(after / SNAP));
  if (after > LATER && round.three) {
    const from = apart(after, 3.6, 8.5) / 13, away = apart(after - LATER, 3.2, 11) / Math.sqrt(3), out = [...at];
    for (const p of round.three) nucleus(p.discs, p.places, t, heat).forEach((q, k) => { out[p.discs[k]] = add(add(q, p.u, away), round.pieces[1].u, from); });
    at = between(at, out, soft((after - LATER) / SNAP));
  }
  return at;
}

// The picture at a time: the 13 discs in the order of KINDS, the gamma ray, and how much is shown (0 to 1): at the end of a round everything that
// is still in view fades into the sky, and the next pair comes out of it
export function frame(time) {
  const t = time % TIMES.end, round = ROUNDS[Math.floor(time / TIMES.end) % ROUNDS.length], after = t - TIMES.breakup;
  const far = Math.max(0, after) * 13, [x, y] = toward(round.way);
  return {
    discs: discsAt(t, round).map((p) => ({ x: p[0], y: p[1], z: p[2] })),
    wave: { x: far * x, y: far * y, angle: round.way, shown: Boolean(round.wave) && after >= 0 },
    shown: soft(t / 0.8) * soft((TIMES.end - t) / 1.1),
  };
}
