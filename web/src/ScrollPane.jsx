// A scrolling pane with scroll bars that are always visible.
//
// GNOME turns on overlay scroll bars, and Firefox follows it: the browser's own bars stay hidden
// until you scroll, whatever the CSS asks for. These bars are plain DOM, so they look and behave the
// same in every browser. The native bars are hidden (scrollbar-width: none) so there is one of each.
// Scrolling itself stays native: wheel, touchpad, keyboard and text selection all work as usual.
//
//   <ScrollPane as="aside" className="left">…</ScrollPane>
//
// The vertical bar is always shown (an empty track when everything fits); the horizontal bar
// appears only when the content is wider than the pane. Drag a thumb to scroll, click a track
// to jump there.
import { useCallback, useLayoutEffect, useRef, useState } from "react";

const MIN_THUMB = 32;   // px
const AX = {
  y: { pos: "scrollTop", view: "clientHeight", full: "scrollHeight", track: "clientHeight", mouse: "clientY", edge: "top", len: "height" },
  x: { pos: "scrollLeft", view: "clientWidth", full: "scrollWidth", track: "clientWidth", mouse: "clientX", edge: "left", len: "width" },
};
const OFF = { at: 0, len: 0, on: false };

function geometry(body, rail, a) {
  if (!body || !rail) return OFF;
  const T = rail[a.track], v = body[a.view], f = body[a.full];
  if (f <= v + 1 || T <= 0) return OFF;
  const len = Math.max(MIN_THUMB, (T * v) / f);
  return { at: ((T - len) * body[a.pos]) / (f - v), len, on: true };
}
const same = (p, q) => p.on === q.on && Math.abs(p.at - q.at) < 0.5 && Math.abs(p.len - q.len) < 0.5;

function Rail({ axis, g, body, railRef, cls }) {
  const a = AX[axis];
  const drag = useRef(null);
  // scroll position for a thumb whose leading edge is `at` px along the track
  const scrollFor = (at) => {
    const e = body.current, T = railRef.current[a.track];
    const range = e[a.full] - e[a.view], travel = T - g.len;
    return travel > 0 ? (Math.min(Math.max(at, 0), travel) / travel) * range : 0;
  };
  const down = (ev) => {
    ev.preventDefault();
    ev.stopPropagation();
    ev.currentTarget.setPointerCapture(ev.pointerId);
    drag.current = { m: ev[a.mouse], at: g.at };
  };
  const move = (ev) => {
    if (drag.current) body.current[a.pos] = scrollFor(drag.current.at + ev[a.mouse] - drag.current.m);
  };
  const up = (ev) => {
    drag.current = null;
    if (ev.currentTarget.hasPointerCapture?.(ev.pointerId)) ev.currentTarget.releasePointerCapture(ev.pointerId);
  };
  // a click on the track brings the thumb's middle to the click, as GNOME scroll bars do
  const jump = (ev) => {
    if (!g.on || ev.target !== railRef.current) return;
    ev.preventDefault();
    const r = railRef.current.getBoundingClientRect();
    body.current[a.pos] = scrollFor(ev[a.mouse] - r[a.edge] - g.len / 2);
  };
  return (
    <div className={`spane-rail ${axis} ${cls}`} ref={railRef} onPointerDown={jump}
      title={g.on ? "drag to scroll, or click to jump" : undefined}>
      {g.on && (
        <div className="spane-thumb" style={{ [a.edge]: g.at, [a.len]: g.len }}
          onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} />
      )}
    </div>
  );
}

export default function ScrollPane({ as: Tag = "div", className = "", contentClassName = "", children, ...rest }) {
  const body = useRef(null);
  const content = useRef(null);
  const railY = useRef(null);
  const railX = useRef(null);
  const [g, setG] = useState({ y: OFF, x: OFF });

  const measure = useCallback(() => {
    const e = body.current;
    const next = { y: geometry(e, railY.current, AX.y), x: geometry(e, railX.current, AX.x) };
    setG((p) => (same(p.y, next.y) && same(p.x, next.x) ? p : next));
  }, []);

  useLayoutEffect(() => {
    const e = body.current;
    measure();
    // the pane changes size with the window; the content changes size when sections open or close
    const ro = new ResizeObserver(measure);
    ro.observe(e);
    ro.observe(content.current);
    e.addEventListener("scroll", measure, { passive: true });
    return () => { ro.disconnect(); e.removeEventListener("scroll", measure); };
  }, [measure]);

  return (
    <Tag className={"spane " + className + (g.x.on ? " has-x" : "")} {...rest}>
      <div className="spane-body" ref={body}>
        <div className={"spane-content " + contentClassName} ref={content}>{children}</div>
      </div>
      <Rail axis="y" g={g.y} body={body} railRef={railY} cls={g.y.on ? "" : "idle"} />
      <Rail axis="x" g={g.x} body={body} railRef={railX} cls={g.x.on ? "" : "off"} />
    </Tag>
  );
}
