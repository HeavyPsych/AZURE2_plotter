// The name of a channel in LaTeX style, from the `html` or `short_html` of the server
import { parts } from "./tex.js";

const TAG = { 1: "sup", 0: "span", "-1": "sub" };

export default function Tex({ html }) {
  return <span className="tex">{parts(html).map((p, k) => { const T = TAG[p.up]; return <T key={k} style={p.i ? { fontStyle: "italic" } : undefined}>{p.t}</T>; })}</span>;
}

// The same inside an SVG text. `size` is the font size there, in its units; Firefox has no baseline-shift, so each piece moves by dy, and the next one back
export function TexSvg({ html, size = 14 }) {
  let at = 0;
  return parts(html).map((p, k) => {
    const y = -p.up * size * (p.up > 0 ? 0.36 : 0.2), dy = y - at;
    at = y;
    return <tspan key={k} dy={dy || undefined} fontSize={p.up ? size * 0.72 : undefined} fontStyle={p.i ? "italic" : undefined}>{p.t}</tspan>;
  });
}
