// The sky behind the About tab: a nuclear reaction in the place of the atom. The sky is empty until the two nuclei become one: then the rays shoot
// out of it, and they go out when it breaks up. reaction.js says where everything is, brutalist.css gives its place, size and colours.
// A fit on the same computer needs the processor, so there are few pictures in a second, on one canvas (13 elements that are moved, as the atom of
// the Runs tab is, cost 2 to 4 times as much), and only while the window is in use. With reduced motion the compound nucleus stands still.
import { useEffect, useRef } from "react";
import { useInUse, useMedia } from "./hooks.js";
import { KINDS, STILL, frame } from "./reaction.js";

const PICTURES = 20;      // in a second: every third one of a usual screen
const WAVE = "M-2.6 0" + "c.24-.7 .41-.7 .65 0s.41 .7 .65 0".repeat(4);      // four waves, 5.2 long: at first the nucleus hides them

function draw(canvas, burst, time) {
  const css = getComputedStyle(canvas), ink = (name) => css.getPropertyValue(name), sharp = window.devicePixelRatio || 1, f = frame(time);
  const [x, y] = css.transformOrigin.split(" ").map(parseFloat), disc = parseFloat(css.fontSize) * sharp;
  const w = Math.round(canvas.clientWidth * sharp), h = Math.round(canvas.clientHeight * sharp), g = canvas.getContext("2d");
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, w, h);
  g.setTransform(disc, 0, 0, disc, x * sharp, y * sharp);      // from here on in radii of a disc, from the point where the rays start
  const round = (d, r, colour) => { g.beginPath(); g.arc(d.x, d.y, r, 0, 2 * Math.PI); g.fillStyle = colour; g.fill(); };
  if (f.wave.shown) {
    g.save();
    g.translate(f.wave.x, f.wave.y); g.rotate((f.wave.angle * Math.PI) / 180);
    g.lineWidth = 0.24; g.lineCap = "round"; g.strokeStyle = ink("--accent"); g.stroke(new Path2D(WAVE));
    g.restore();
  }
  const inks = { red: ink("--disc-red"), yellow: ink("--disc-pale") }, sky = ink("--night");
  // balls that never enter each other, so the order of their middles is the order of all their points
  f.discs.map((d, i) => ({ ...d, kind: KINDS[i] })).sort((a, b) => a.z - b.z).forEach((d) => { round(d, 1.09, sky); round(d, 1, inks[d.kind]); });
  canvas.style.opacity = f.shown;      // of the whole, so that no disc shines through another
  burst.classList.toggle("on", f.rays);
}

export default function Reaction() {
  const ref = useRef(null), burst = useRef(null), time = useRef(null), used = useInUse(), calm = useMedia("(prefers-reduced-motion: reduce)");
  useEffect(() => {
    time.current ??= used ? 0 : STILL;      // opened in a window that is not in use: a nucleus, not an empty sky
    const now = () => draw(ref.current, burst.current, calm ? STILL : time.current);
    now();
    // a picture that stands still has to follow the size of the window and the colours of the page
    const size = new ResizeObserver(now), tone = new MutationObserver(now);
    size.observe(ref.current); tone.observe(document.documentElement, { attributes: true, attributeFilter: ["data-tone"] });
    let wait, id, last = performance.now();
    const next = (at) => {
      time.current += Math.min(Math.max(at - last, 0), 150) / 1000;      // after a pause it goes on from where it was
      last = at;
      now();
      wait = setTimeout(() => { id = requestAnimationFrame(next); }, 1000 / PICTURES - 6);
    };
    if (used && !calm) id = requestAnimationFrame(next);
    return () => { clearTimeout(wait); cancelAnimationFrame(id); size.disconnect(); tone.disconnect(); };
  }, [used, calm]);
  return <><div className="burst" aria-hidden="true" ref={burst} /><canvas className="reaction" aria-hidden="true" ref={ref} /></>;
}
