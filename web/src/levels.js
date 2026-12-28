// The levels of Results in the order of a column. A level stays together: whole levels change places, and the channels inside each follow
// the same column.

// sum of a Wigner factor over the channels that have one; null when none has
export const sumOf = (channels, key) => {
  const v = channels.map((c) => c[key]).filter((x) => x != null);
  return v.length ? v.reduce((a, b) => a + b, 0) : null;
};
// the change from x to y in %
export const pct = (x, y) => (x && y != null ? ((y - x) / Math.abs(x)) * 100 : null);
export const changeOf = (c) => (c.kind === c.kind_b ? pct(c.a, c.b) : null);

// "p0" before "p(4.44)" before "p(16.1)"; any other name as it is
const place = (name) => { const m = /^(.*?)(?:0|\(([\d.]+)\))$/.exec(name); return m ? [m[1], Number(m[2] ?? 0)] : [String(name), 0]; };
const wave = (c) => (c.kind === "gamma" ? [null, c.mult] : [c.l, null]);                   // the multipoles after the numbers
const width = (c, v) => [c.kind === "bound" ? null : v, v];                                // an ANC is no width: after them, by its size

// What each column is sorted by: `level` a value of the level, `channel` one of each channel. A column with both puts the level where the
// total in its last row says; one with `channel` alone goes by the channel that comes first. A value may be a list, compared one by one.
const Jpi = { level: (l) => [l.J, l.pi] }, spin = { channel: (c) => c.s }, kind = { channel: (c) => c.kind }, ell = { channel: wave };
export const levelColumns = (pairs) => ({
  E: { level: (l) => l.E }, Jpi, kind, l: ell, s: spin,
  R: { channel: (c) => place(pairs[c.R]?.short || c.R) },
  g_int: { channel: (c) => (c.g_int == null ? null : Math.abs(c.g_int)) },
  width: { level: (l) => l.total_width, channel: (c) => width(c, c.kind === "bound" ? c.anc : c.width) },
  theta2: { level: (l) => sumOf(l.channels, "theta2"), channel: (c) => c.theta2 },
  theta2_obs: { level: (l) => sumOf(l.channels, "theta2_obs"), channel: (c) => c.theta2_obs },
});
export const compareColumns = {
  E_a: { level: (l) => l.E_a }, E_b: { level: (l) => l.E_b }, Jpi, l: ell, s: spin,
  pair: { channel: (c) => place(c.pair) },
  a: { level: (l) => l.total_a, channel: (c) => width(c, c.a) },
  b: { level: (l) => l.total_b, channel: (c) => width({ kind: c.kind_b }, c.b) },
  change: { level: (l) => pct(l.total_a, l.total_b), channel: changeOf },
};

// what is missing goes last in both directions
const compare = (x, y, dir) => {
  const [a, b] = [x, y].map((v) => (Array.isArray(v) ? v : [v]));
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    const [p, q] = [a[i], b[i]];
    if (p == null && q == null) continue;
    if (p == null || q == null) return p == null ? 1 : -1;
    if (p !== q) return (p > q ? 1 : -1) * dir;
  }
  return 0;
};
const energy = (l) => l.E ?? l.E_a ?? l.E_b;

// sort: { key, dir } or null, the order of the deck. Levels that are equal in the column stand by energy, lowest first
export function sortLevels(levels, sort, columns) {
  const col = Object.hasOwn(columns, sort?.key ?? "") ? columns[sort.key] : null, dir = sort?.dir < 0 ? -1 : 1;
  if (!col) return levels;
  return levels.map((l) => {
    const channels = col.channel ? [...l.channels].sort((a, b) => compare(col.channel(a), col.channel(b), dir)) : l.channels;
    return { level: { ...l, channels }, value: col.level ? col.level(l) : channels.length ? col.channel(channels[0]) : null };
  }).sort((a, b) => compare(a.value, b.value, dir) || compare(energy(a.level), energy(b.level), 1)).map((x) => x.level);
}

// "3/2⁻"
export function jpiText(l) {
  const twoJ = Math.round(2 * l.J);
  return `${twoJ % 2 === 0 ? twoJ / 2 : `${twoJ}/2`}${l.pi > 0 ? "⁺" : "⁻"}`;
}

// Levels that were chosen, by number, keep what they are: { J, pi, E }. When the deck gains or loses a level the numbers move, and the
// choice follows: the same J^pi, the closest energies first, at most 0.5 MeV apart (find_levels in azplot/run.py does the same).
// c: { levels: [number] or null, opts: { number: ... }, keys: { number: { J, pi, E } } }. Returns { levels, opts, keys, gone }, the same
// objects where nothing changed. gone: the keys of levels that are no longer there.
export function keepLevels(c, levels) {
  const named = [...new Set([...(c.levels || []), ...Object.keys(c.opts || {}).map(Number)])];
  const keys = c.keys || {}, now = new Map(levels.map((l) => [l.index, l]));
  const near = named.filter((i) => keys[i]).flatMap((i) => levels.filter((l) => l.J === keys[i].J && l.pi === keys[i].pi && Math.abs(l.E - keys[i].E) <= 0.5)
    .map((l) => [Math.abs(l.E - keys[i].E), i, l.index])).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const to = new Map(), taken = new Set();
  near.forEach(([, i, n]) => { if (!to.has(i) && !taken.has(n)) { to.set(i, n); taken.add(n); } });
  const where = (i) => (keys[i] ? to.get(i) : now.has(i) ? i : undefined);          // a choice from before the keys has its number only
  const moved = named.some((i) => where(i) !== i);
  const kept = named.map(where).filter((n) => n !== undefined);
  const next = Object.fromEntries(kept.map((n) => { const l = now.get(n); return [n, { J: l.J, pi: l.pi, E: l.E }]; }));
  return {
    levels: moved && c.levels ? c.levels.map(where).filter((n) => n !== undefined) : c.levels,
    opts: moved && c.opts ? Object.fromEntries(Object.entries(c.opts).filter(([i]) => where(Number(i)) !== undefined).map(([i, o]) => [where(Number(i)), o])) : c.opts,
    keys: JSON.stringify(next) === JSON.stringify(keys) ? keys : next,
    gone: named.filter((i) => keys[i] && where(i) === undefined).map((i) => keys[i]),
  };
}

// A click on the head of a column: up, down, then back to the order of the deck
export const nextSort = (sort, key) => (sort?.key !== key ? { key, dir: 1 } : sort.dir > 0 ? { key, dir: -1 } : null);
