// A name that the server wrote as HTML (azplot/names.py), split so that the page can draw it itself: [{ t: text, up: 1 raised, -1 lowered, 0; i: italic }]
const CHARS = { "&lt;": "<", "&gt;": ">", "&amp;": "&" };

export function parts(html) {
  const out = [], level = [];
  let i = 0;
  for (const q of String(html ?? "").split(/(<\/?(?:i|b|sub|sup)>)/)) {
    if (q === "<sup>") level.push(1);
    else if (q === "<sub>") level.push(-1);
    else if (q === "</sup>" || q === "</sub>") level.pop();
    else if (q === "<i>") i += 1;
    else if (q === "</i>") i -= 1;
    else if (q && q !== "<b>" && q !== "</b>") out.push({ t: q.replace(/&(?:lt|gt|amp);/g, (c) => CHARS[c]), up: level.at(-1) || 0, i: i > 0 });
  }
  return out;
}
