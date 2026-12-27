// The files of the Plotly figure, drawn by the browser: PNG, SVG and PDF, and its legend alone. The server names them and packs them
// (POST /api/export). The PDF is made of the SVG by jsPDF and svg2pdf.js, which are loaded when the first one is asked for.
import { getBuffer, postJSON } from "./api.js";
import { loadPlotly, uprightTitles } from "./plotlyLib.js";

export const FAMILY = "STIXGeneral";      // the first of FONT in azplot/plotly_fig.py
const OTHER = "DejaVu Sans";              // for the signs that STIX lacks, such as the pause sign of a slider
export const FACES = [["STIXGeneral.ttf", FAMILY, "normal", 400], ["STIXGeneralItalic.ttf", FAMILY, "italic", 400], ["STIXGeneralBol.ttf", FAMILY, "normal", 700],
  ["STIXGeneralBolIta.ttf", FAMILY, "italic", 700], ["DejaVuSans.ttf", OTHER, "normal", 400]];      // GET /api/fonts/<file>: matplotlib brings them
const measuring = (family) => `azplot ${family}`;      // the same letters under a name of their own, to measure with: STIX may not be installed
const PT = 72 / 96;

function base64(bytes) {
  let s = "";
  for (let i = 0; i < bytes.length; i += 32768) s += String.fromCharCode(...bytes.subarray(i, i + 32768));
  return btoa(s);
}
const textBase64 = (text) => base64(new TextEncoder().encode(text));
const afterComma = (url) => url.slice(url.indexOf(",") + 1);

let tools = null;
const pdfTools = () => {
  tools = tools || (async () => {
    const [{ jsPDF }, { svg2pdf }, ...files] = await Promise.all([import("jspdf"), import("svg2pdf.js"), ...FACES.map(async ([file, family, style, weight]) => {
      const data = await getBuffer(`/api/fonts/${file}`);
      document.fonts.add(await new FontFace(measuring(family), data.slice(0), { style, weight: String(weight) }).load());
      return base64(new Uint8Array(data));
    })]);
    return { jsPDF, svg2pdf, files };
  })().catch((e) => { tools = null; throw e; });
  return tools;
};

// The parts of a text that one font can write, without the blanks around them: [{ text, at, font }], at: its place in the text.
// fontOf(sign): 0 for STIX, 1 for the other font, -1 when neither has it
export function pieces(text, fontOf) {
  const out = [];
  let at = 0, now = null;
  const end = () => { if (now) out.push({ ...now, text: now.text.trimEnd() }); now = null; };
  for (const ch of text) {
    if (ch !== "\u200b") {
      const font = /\s/.test(ch) ? now?.font : fontOf(ch);
      if (now && font !== now.font) end();
      if (now) now.text += ch;
      else if (font !== undefined) now = { text: ch, at, font };
    }
    at += ch.length;
  }
  end();
  return out;
}

// svg2pdf.js loses the subscripts and superscripts of Plotly (tspan with a size in % and a shift in em). So each piece of text becomes a
// text of its own, at the place where the browser puts it. Returns the signs that no font has.
function separateTexts(svg, doc) {
  const NS = "http://www.w3.org/2000/svg", missing = new Set();
  const has = (family, style, weight, ch) => { doc.setFont(family, style, weight); return doc.getFont().metadata.characterToGlyph(ch.codePointAt(0)) > 0; };
  svg.querySelectorAll("text").forEach((text) => {
    const css = { fontFamily: `"${measuring(FAMILY)}", "${measuring(OTHER)}"`, whiteSpace: "pre", fontKerning: "none", fontVariantLigatures: "none" };
    [text, ...text.querySelectorAll("*")].forEach((e) => Object.assign(e.style, css));
    const walk = document.createTreeWalker(text, NodeFilter.SHOW_TEXT), out = [];
    let start = 0;
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      const look = getComputedStyle(n.parentElement), style = look.fontStyle === "italic" ? "italic" : "normal", weight = Number(look.fontWeight) >= 600 ? 700 : 400;
      for (const p of pieces(n.data, (ch) => (has(FAMILY, style, weight, ch) ? 0 : has(OTHER, "normal", 400, ch) ? 1 : -1))) {
        if (p.font < 0) [...p.text].filter((ch) => ch.trim()).forEach((ch) => missing.add(ch));
        const { x, y } = text.getStartPositionOfChar(start + p.at), one = document.createElementNS(NS, "text"), stix = p.font !== 1;
        const set = { x, y, "font-family": stix ? FAMILY : OTHER, "font-size": `${parseFloat(look.fontSize)}px`, "font-style": stix ? style : "normal",
          "font-weight": stix ? weight : 400, fill: look.fill, "fill-opacity": look.fillOpacity, opacity: look.opacity };
        if (text.hasAttribute("transform")) set.transform = text.getAttribute("transform");
        Object.entries(set).forEach(([k, v]) => one.setAttribute(k, v));
        one.textContent = p.text;
        out.push(one);
      }
      start += n.data.length;
    }
    text.replaceWith(...out);
  });
  return [...missing];
}

const parse = (svg) => new DOMParser().parseFromString(svg, "image/svg+xml").documentElement;
const sizeOf = (svg) => ["width", "height"].map((k) => parseFloat(svg.getAttribute(k)));

async function pdfOf(text, warnings) {
  const { jsPDF, svg2pdf, files } = await pdfTools();
  const box = document.createElement("div"), svg = document.importNode(parse(text), true), [w, h] = sizeOf(svg);
  box.style.cssText = "position:fixed;left:-99999px;top:0;pointer-events:none";
  box.append(svg);
  document.body.append(box);
  try {
    const doc = new jsPDF({ unit: "pt", format: [w * PT, h * PT], orientation: w > h ? "landscape" : "portrait", compress: true, putOnlyUsedFonts: true });
    FACES.forEach(([file, family, style, weight], i) => { doc.addFileToVFS(file, files[i]); doc.addFont(file, family, style, weight); });
    const missing = separateTexts(svg, doc);
    if (missing.length) warnings.push(`no font of the PDF has the signs ${missing.join(" ")}: they are left out`);
    await svg2pdf(svg, doc, { x: 0, y: 0, width: w * PT, height: h * PT });
    return base64(new Uint8Array(doc.output("arraybuffer")));
  } finally {
    box.remove();
  }
}

// An SVG as PNG, as Plotly.toImage does it
async function pngOf(text, scale) {
  const [w, h] = sizeOf(parse(text)), url = URL.createObjectURL(new Blob([text], { type: "image/svg+xml" })), img = new Image();
  try {
    await new Promise((ok, no) => { img.onload = ok; img.onerror = () => no(new Error("the browser could not draw the legend")); img.src = url; });
    const c = Object.assign(document.createElement("canvas"), { width: Math.round(w * scale), height: Math.round(h * scale) });
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    return afterComma(c.toDataURL("image/png"));
  } finally {
    URL.revokeObjectURL(url);
  }
}

// Every named series once, in one legend, also if the figure has one per panel or none. Of the series only their look is needed:
// without their points nothing else is drawn, and a long legend is not cut at the height of the figure. Plotly has no column count: with
// columns, a row is as wide as that many entries, all of the width `entry` (px; 40 of them are the sign, and 5 come between entries).
export function legendFigure(f, { columns = 1, entry = 0 }) {
  const seen = new Set(), data = [];
  f.data.forEach((t) => {
    if (!t.showlegend || !t.name || seen.has(t.name)) return;
    seen.add(t.name);
    data.push({ ...t, x: [null], y: [null], ...("z" in t ? { z: [null] } : {}), legend: "legend", visible: true });
  });
  const { legend, font, width, paper_bgcolor } = f.layout, across = columns > 1 && entry > 0;
  const layout = { width: across ? 10 + Math.ceil(columns * (entry + 5) + entry / 2) : width, height: 400 + 60 * data.length, font, paper_bgcolor, showlegend: true,
    margin: { l: 5, r: 5, t: 5, b: 5 }, legend: { ...legend, x: 0, y: 1, xanchor: "left", yanchor: "top", orientation: across ? "h" : "v",
      ...(across ? { entrywidthmode: "pixels", entrywidth: Math.ceil(entry - 40) } : {}) } };
  return data.length ? { data, layout } : null;
}

// The legend alone out of the SVG of such a figure: { svg, width }
function cutLegend(text, paper) {
  const svg = parse(text), legend = svg.querySelector("g.legend"), bg = legend?.querySelector("rect.bg");
  if (!bg) return null;
  const [width, h] = ["width", "height"].map((k) => Math.ceil(parseFloat(bg.getAttribute(k))) + 2);
  const back = document.createElementNS("http://www.w3.org/2000/svg", "rect"), set = (e, o) => Object.entries(o).forEach(([k, v]) => e.setAttribute(k, v));
  set(back, { width, height: h, fill: paper || "#ffffff" });
  set(legend, { transform: "translate(1,1)" });
  svg.replaceChildren(...[...svg.querySelectorAll("defs")].filter((d) => !legend.contains(d)), back, legend);
  set(svg, { width, height: h, viewBox: `0 0 ${width} ${h}` });
  return { svg: new XMLSerializer().serializeToString(svg), width };
}

// The pictures of the figure for POST /api/export: { pictures: [{ part, format, data }], warnings }. part: "" or, with both,
// "cross_section" and "s_factor", and "legend"; data in base64. HTML is not a picture: the server writes it.
export async function plotlyPictures({ layout, formats, dpi, both, legend, version }) {
  const Plotly = await loadPlotly(version), scale = (dpi || 96) / 96, want = ["pdf", "png", "svg"].filter((f) => formats.includes(f));
  const pictures = [], warnings = [];
  const figure = async (body) => {
    const r = await postJSON("/api/plotly", { scale: 1, ...body });
    warnings.push(...(r.meta?.warnings || []));
    return r.figure;
  };
  // Plotly.toImage changes what it is given. A 3D plot is a picture in the SVG too: as fine as the PNG, up to Plotly's 4 times
  const draw = async (f, format) => afterComma(await Plotly.toImage(
    { ...structuredClone({ data: f.data, layout: f.layout }), frames: [], config: { plotGlPixelRatio: Math.min(4, Math.max(1, scale)) } },
    { format, width: f.layout.width, height: f.layout.height, scale: format === "png" ? scale : 1 }));
  const add = (part, format, data) => pictures.push({ part, format, data });
  for (const [part, q] of want.length ? (both ? [["cross_section", "xs"], ["s_factor", "S"]] : [["", null]]) : []) {
    const f = await figure({ layout, quantity_override: q });
    await uprightTitles(Plotly, f.layout);
    if (want.includes("png")) add(part, "png", await draw(f, "png"));
    if (want.length > 1 || want[0] !== "png") {
      const svg = decodeURIComponent(await draw(f, "svg"));
      if (want.includes("svg")) add(part, "svg", textBase64(svg));
      if (want.includes("pdf")) add(part, "pdf", await pdfOf(svg, warnings));
    }
  }
  if (legend) {
    const L = layout.figure?.legend || {}, f = await figure({ layout: { ...layout, figure: { ...layout.figure, legend: { ...L, mode: "figure" } } } });
    const cut = async (o) => { const g = legendFigure(f, o); return g && cutLegend(decodeURIComponent(await draw(g, "svg")), f.layout.paper_bgcolor); };
    let one = await cut({});
    if (one && L.ncol > 1) one = await cut({ columns: L.ncol, entry: one.width });
    // without one the server says so
    if (one) for (const format of want.length ? want : ["png"]) add("legend", format, format === "svg" ? textBase64(one.svg) : format === "pdf" ? await pdfOf(one.svg, warnings) : await pngOf(one.svg, scale));
  }
  return { pictures, warnings: [...new Set(warnings)] };
}
