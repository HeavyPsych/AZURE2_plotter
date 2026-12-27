// Grid shapes that suit a number of panels, each a button with a small drawing of its cells.
export default function GridSuggestions({ list, n, onPick, verb = "Use" }) {
  if (!list.length) return null;
  return (
    <div className="gridsugs">
      {list.map((g) => {
        const W = 44, H = 34, k = Math.min(W / g.width_in, H / g.height_in);      // the figure's own proportions
        const w = g.width_in * k, h = g.height_in * k, cw = w / g.cols, ch = h / g.rows;
        const pad = Math.min(1.2, cw * 0.15, ch * 0.15);
        return (
          <button key={g.use} className="gridsug" onClick={() => onPick(g)}
            title={`${verb} ${g.rows} rows × ${g.cols} columns for ${g.use}, ${g.width_in} × ${g.height_in} in. Put there at this size, the axes have ${g.numbers} and their titles ${g.text.label_size} pt`}>
            <svg width={W} height={H} viewBox={`${(w - W) / 2} ${(h - H) / 2} ${W} ${H}`} aria-hidden="true">
              {Array.from({ length: g.rows * g.cols }, (_, i) => (
                <rect key={i} className={i < n ? "full" : "none"} x={(i % g.cols) * cw + pad} y={Math.floor(i / g.cols) * ch + pad}
                  width={cw - 2 * pad} height={ch - 2 * pad} />
              ))}
            </svg>
            <span className="gridsug-say">
              <b>{g.rows} × {g.cols}</b> <span>{g.use}</span>
              <span className="dim">{g.width_in} × {g.height_in} in, {g.empty ? `${g.empty} empty` : "no empty cells"}, {g.numbers}</span>
            </span>
          </button>
        );
      })}
    </div>
  );
}
