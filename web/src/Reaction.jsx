// The sky behind the About tab: a nuclear reaction in the place of the atom. The sky is empty until the two nuclei have become one: then the rays shoot
// out of it, and they go out when it breaks up. reaction.js says where everything is, brutalist.css gives its place, size and colours.
// A fit on the same computer needs the processor, so there is one canvas for the discs (13 elements that are moved, as the atom of the Runs tab is,
// cost 2 to 4 times as much) and one for the rays, painted once, and all this only while the window is in use. With reduced motion the compound
// nucleus stands still.
import { useEffect, useRef } from "react";
import { useInUse, useMedia } from "./hooks.js";
import { KINDS, STILL, frame } from "./reaction.js";
import rays from "./plate/rays.svg";

const PICTURES = 60;      // in a second, at most: with fewer the motion is not smooth, and a faster screen would only cost more
const WAVE = "M-2.6 0" + "c.24-.7 .41-.7 .65 0s.41 .7 .65 0".repeat(4);      // four waves, 5.2 long: at first the nucleus hides them

// the size of the canvas and the colours. The page is asked for them when they change, not for every picture
function look(canvas) {
  const css = getComputedStyle(canvas), ink = (name) => css.getPropertyValue(name), sharp = window.devicePixelRatio || 1;
  const [x, y] = css.transformOrigin.split(" ").map(parseFloat), w = Math.round(canvas.clientWidth * sharp), h = Math.round(canvas.clientHeight * sharp);
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  return { x: x * sharp, y: y * sharp, disc: parseFloat(css.fontSize) * sharp, accent: ink("--accent"), sky: ink("--night"), red: ink("--disc-red"), yellow: ink("--disc-pale") };
}

// The rays, painted once and then only uncovered (brutalist.css). As a drawing that grows they were painted again at every size, and the whole page
// stood still for up to half a second, just when the two nuclei became one
async function paint(canvas) {
  const picture = new Image(), css = getComputedStyle(canvas), sharp = window.devicePixelRatio || 1, [x, y] = css.transformOrigin.split(" ").map(parseFloat);
  const w = Math.round(canvas.clientWidth * sharp), h = Math.round(canvas.clientHeight * sharp), half = 2300 * sharp;
  picture.src = canvas.dataset.wants = rays + (document.documentElement.dataset.tone === "light" ? "#light" : "");
  await picture.decode();
  if (canvas.dataset.wants !== picture.getAttribute("src")) return;      // the other look was chosen in the meantime
  canvas.width = w; canvas.height = h;
  canvas.getContext("2d").drawImage(picture, x * sharp - half, y * sharp - half, 2 * half, 2 * half);
}

function draw(canvas, burst, { x, y, disc, accent, sky, ...inks }, time) {
  const f = frame(time), g = canvas.getContext("2d");
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, canvas.width, canvas.height);
  g.setTransform(disc, 0, 0, disc, x, y);      // from here on in radii of a disc, from the point where the rays start
  const round = (d, r, colour) => { g.beginPath(); g.arc(d.x, d.y, r, 0, 2 * Math.PI); g.fillStyle = colour; g.fill(); };
  if (f.wave.shown) {
    g.save();
    g.translate(f.wave.x, f.wave.y); g.rotate((f.wave.angle * Math.PI) / 180);
    g.lineWidth = 0.24; g.lineCap = "round"; g.strokeStyle = accent; g.stroke(new Path2D(WAVE));
    g.restore();
  }
  // balls that never enter each other, so the order of their middles is the order of all their points
  f.discs.map((d, i) => ({ ...d, kind: KINDS[i] })).sort((a, b) => a.z - b.z).forEach((d) => { round(d, 1.09, sky); round(d, 1, inks[d.kind]); });
  canvas.style.opacity = f.shown;      // of the whole, so that no disc shines through another
  burst.classList.toggle("on", f.rays);
}

export default function Reaction() {
  const ref = useRef(null), burst = useRef(null), time = useRef(null), used = useInUse(), calm = useMedia("(prefers-reduced-motion: reduce)");
  useEffect(() => {
    time.current ??= used ? 0 : STILL;      // opened in a window that is not in use: a nucleus, not an empty sky
    let seen, id, last = performance.now();
    const now = () => draw(ref.current, burst.current, seen, calm ? STILL : time.current);
    // a picture that stands still has to follow the size of the window and the colours of the page
    const again = () => { seen = look(ref.current); now(); paint(burst.current).catch(() => {}); };      // without the rays the rest still runs
    again();
    const size = new ResizeObserver(again), tone = new MutationObserver(again);
    size.observe(ref.current); tone.observe(document.documentElement, { attributes: true, attributeFilter: ["data-tone"] });
    // drawn when the screen is ready for a picture, never by a timer: pictures at uneven times look like a stutter
    const next = (at) => {
      id = requestAnimationFrame(next);
      if (at - last < 1000 / PICTURES - 4) return;
      time.current += Math.min(at - last, 150) / 1000;      // after a pause it goes on from where it was
      last = at;
      now();
    };
    if (used && !calm) id = requestAnimationFrame(next);
    return () => { cancelAnimationFrame(id); size.disconnect(); tone.disconnect(); };
  }, [used, calm]);
  return <><canvas className="burst" aria-hidden="true" ref={burst} /><canvas className="reaction" aria-hidden="true" ref={ref} /></>;
}
