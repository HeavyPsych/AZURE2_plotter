// The channels ticked for the LaTeX table of data sets: { channels: names or null for all, channels_run: the run they were chosen for }.
// They are names, which mean nothing in another run, or in this one after its deck changed.
export function chosenChannels(o, run, all) {
  if (!o.channels || o.channels_run !== run) return null;
  if (!all.length) return o.channels;                      // the names of the run are not here yet
  const kept = o.channels.filter((c) => all.includes(c));
  return kept.length || !o.channels.length ? kept : null;
}

export function tickChannel(o, run, all, name, on) {
  const now = chosenChannels(o, run, all) || all;
  const next = all.filter((c) => (c === name ? on : now.includes(c)));
  return { channels: next.length === all.length ? null : next, channels_run: run };
}
