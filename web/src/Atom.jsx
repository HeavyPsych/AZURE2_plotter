// The sky behind the Runs tab, moving: the atom turns slowly, and the rays more slowly the other way (brutalist.css). Only angles change, so the
// browser does not draw the page again, but it puts the whole window together for every picture. That costs processor time, which a fit on the
// same computer needs: so they turn in small steps, and only while the window is in use. With reduced motion, and in the other tabs, the still
// sky of the background is shown.
import { useInUse } from "./hooks.js";

export default function Atom() {
  return <div className={"sky" + (useInUse() ? "" : " still")} aria-hidden="true"><div className="rays" /><div className="atom" /></div>;
}
