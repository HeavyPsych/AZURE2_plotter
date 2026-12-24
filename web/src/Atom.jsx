// The sky behind the Runs tab, moving: the atom turns slowly, and the rays more slowly the other way (brutalist.css). Only angles change, so the
// browser does not draw the page again, but it puts the whole window together for every picture. That costs processor time, which a fit on the
// same computer needs: so they turn in small steps, and only while the window is in use. With reduced motion, and in the other tabs, the still
// sky of the background is shown.
import { useEffect, useState } from "react";

export default function Atom() {
  const [used, setUsed] = useState(() => document.hasFocus());
  useEffect(() => {
    const on = () => setUsed(true), off = () => setUsed(false);
    window.addEventListener("focus", on); window.addEventListener("blur", off);
    return () => { window.removeEventListener("focus", on); window.removeEventListener("blur", off); };
  }, []);
  return <div className={"sky" + (used ? "" : " still")} aria-hidden="true"><div className="rays" /><div className="atom" /></div>;
}
