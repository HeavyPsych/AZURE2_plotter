// Live matplotlib preview. The PNG comes from the same Figure the exporter writes; the server also
// returns each axes' pixel box and limits, which drive drag-to-zoom and the cursor readout.
import { useEffect, useRef, useState } from "react";
import { postJSON } from "./api.js";
import { askDelay, frames, FRAME_LABELS } from "./layout.js";
import { fmt } from "./ui.jsx";

let SEQ = 0;
const CLIENT = Math.random().toString(36).slice(2); // one id per page load: the server orders previews per page

function toData(ax, px, py) {
  const [bx0, by0, bx1, by1] = ax.bbox;
  const fx = (px - bx0) / (bx1 - bx0);
  const fy = (by1 - py) / (by1 - by0);
  const map = (f, [a, b], scale) => scale === "log"
    ? 10 ** (Math.log10(a) + f * (Math.log10(b) - Math.log10(a)))
    : a + f * (b - a);
  return [map(fx, ax.xlim, ax.xscale), map(fy, ax.ylim, ax.yscale)];
}

const inside = (ax, px, py) => px >= ax.bbox[0] && px <= ax.bbox[2] && py >= ax.bbox[1] && py <= ax.bbox[3];

// onSelect/onZoom/onResetZoom receive the axes entry (with row/col) so the caller can find its panel;
// `selected` is the [row, col] of the panel being edited; `stamp` changes when a run of the figure wrote new output.
export default function Preview({ layout, stamp, dpi, quantityOverride, selected, onSelect, onZoom, onResetZoom, fit, active = true, switcher }) {
  const [img, setImg] = useState(null);
  const [info, setInfo] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [cursor, setCursor] = useState(null);
  const [drag, setDrag] = useState(null);
  const imgRef = useRef(null);
  const ctrl = useRef(null);
  const [dispW, setDispW] = useState(0);
  // the overlay boxes need the displayed image width, which changes with the window and "fit"
  useEffect(() => {
    const el = imgRef.current;
    if (!el) return undefined;
    const ro = new ResizeObserver(() => setDispW(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, [img]);
  const body = JSON.stringify({ layout, dpi, quantity_override: quantityOverride || null });

  const shown = useRef({});     // body and stamp of the image on screen: re-showing the tab needs no new render
  const asked = useRef(0);
  useEffect(() => {
    if (!active) return undefined;
    if (shown.current.body === body && shown.current.stamp === stamp) {
      // back to the image on screen (e.g. undo) while another one is rendering: drop that render, or it
      // would arrive later and replace the right image with the wrong one
      ctrl.current?.abort();
      SEQ += 1;
      setBusy(false);
      return undefined;
    }
    const t = setTimeout(async () => {
      ctrl.current?.abort();
      const c = new AbortController();
      ctrl.current = c;
      const seq = ++SEQ;
      asked.current = Date.now();
      setBusy(true);
      try {
        const r = await postJSON("/api/preview", { ...JSON.parse(body), seq, client: CLIENT }, { signal: c.signal });
        if (r.superseded || seq !== SEQ) return;
        setImg("data:image/png;base64," + r.image);
        setInfo(r);
        setError(null);
        shown.current = { body, stamp };
      } catch (e) {
        if (e.name !== "AbortError") setError(e);
      } finally {
        if (seq === SEQ) setBusy(false);
      }
    }, askDelay(shown.current.body !== body, Date.now() - asked.current));
    return () => clearTimeout(t);
  }, [body, stamp, active]);

  const scale = () => (info && (dispW || imgRef.current?.clientWidth) ? (dispW || imgRef.current.clientWidth) / info.width_px : 1);
  const pos = (e) => {
    const r = imgRef.current.getBoundingClientRect();
    const s = scale();
    return [(e.clientX - r.left) / s, (e.clientY - r.top) / s];
  };
  const axesAt = (px, py) => (info?.axes || []).find((a) => inside(a, px, py));

  const onMove = (e) => {
    if (!info) return;
    const [px, py] = pos(e);
    const ax = axesAt(px, py);
    if (drag) setDrag({ ...drag, x1: px, y1: py });
    if (!ax) { setCursor(null); return; }
    const [x, y] = toData(ax, px, py);
    setCursor({ ax, x, y });
  };
  const onDown = (e) => {
    if (!info || e.button !== 0) return;
    const [px, py] = pos(e);
    const ax = axesAt(px, py);
    if (ax) setDrag({ ax, x0: px, y0: py, x1: px, y1: py });
    e.preventDefault();
  };
  const onUp = (e) => {
    if (!drag) return;
    const { ax, x0, y0 } = drag;
    const [x1, y1] = pos(e); // the release point itself, not the last rendered drag state
    setDrag(null);
    if (Math.abs(x1 - x0) < 6 && Math.abs(y1 - y0) < 6) { onSelect(ax); return; }
    const [a, b] = toData(ax, Math.min(x0, x1), Math.max(y0, y1));
    const [c, d] = toData(ax, Math.max(x0, x1), Math.min(y0, y1));
    const xr = [a, c];
    const yr = ax.role === "main" && Math.abs(y1 - y0) >= 6 ? [b, d] : null;
    onZoom(ax, Math.abs(x1 - x0) >= 6 ? xr : null, yr);
  };
  const onDouble = (e) => {
    if (!info) return;
    const [px, py] = pos(e);
    const ax = axesAt(px, py);
    if (ax) onResetZoom(ax);
  };

  const s = scale();
  const fr = cursor && frames(cursor.x, cursor.ax);
  return (
    <div className="preview">
      <div className="preview-bar">
        {switcher}
        <div className="preview-say">
          {busy ? <span className="tag run">rendering…</span> : info && <span className="dim">{info.width_px} × {info.height_px} px at {dpi} dpi</span>}
          {cursor?.ax ? (
            <span className="readout">
              {fr ? ["Ex", "Ecm", "Elab"].map((k) => (
                <span key={k} className={k === cursor.ax.x_bottom ? "b" : ""}>{FRAME_LABELS[k]} = {fmt(fr[k], 5)} MeV</span>
              )) : <span className="b">θ c.m. = {fmt(cursor.x, 4)}°</span>}
              <span>y = {fmt(cursor.y, 4)}</span>
            </span>
          ) : <span className="dim">Drag a box to zoom, double-click to reset, click a panel to edit it.</span>}
        </div>
      </div>
      {error && <div className="error"><pre>{String(error.message)}</pre></div>}
      {info?.warnings?.length > 0 && (
        <ul className="warnlist">{info.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
      )}
      <div className={"preview-canvas" + (fit ? " fit" : "")}>
        {img && (
          <div className="preview-stack" onMouseMove={onMove} onMouseDown={onDown} onMouseUp={onUp}
            onMouseLeave={(e) => { if (drag) onUp(e); setCursor(null); }} onDoubleClick={onDouble}>
            <img ref={imgRef} src={img} alt="preview" draggable={false} style={fit ? undefined : { width: info.width_px }}
              onLoad={(e) => setDispW(e.currentTarget.clientWidth)} />
            {(info?.axes || []).filter((a) => a.role === "main" && selected && a.row === selected[0] && a.col === selected[1]).map((a, i) => (
              <div key={i} className="sel-box" style={{
                left: a.bbox[0] * s, top: a.bbox[1] * s, width: (a.bbox[2] - a.bbox[0]) * s, height: (a.bbox[3] - a.bbox[1]) * s,
              }} />
            ))}
            {drag && (
              <div className="zoom-box" style={{
                left: Math.min(drag.x0, drag.x1) * s, top: Math.min(drag.y0, drag.y1) * s,
                width: Math.abs(drag.x1 - drag.x0) * s, height: Math.abs(drag.y1 - drag.y0) * s,
              }} />
            )}
          </div>
        )}
      </div>
    </div>
  );
}
