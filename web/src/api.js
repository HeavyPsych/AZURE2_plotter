// Thin client for the FastAPI server. Every call throws Error(message) on a non-2xx answer.

// The page is read from disk on every request, the server's Python code only when it starts. A server not
// restarted after an update lacks the newest routes, and answers them with "Method Not Allowed" (405: only the
// page's catch-all GET route matches), "Not Found" (404) or, for a GET, the page itself (text/html).
// (2026-12-17: the Plotly view showed only "Method Not Allowed".) Say what is wrong and how to fix it.
export const OLD_SERVER = "The server is running older code than this page: restart it "
  + "(Ctrl+C in the window of start.py and start it again; ./start.sh restart; or, in the application menu, right-click "
  + "AZURE2 Plotter, Restart server), then reload the page.";

function oldServerError(method, url, what) {
  const e = new Error(`${OLD_SERVER}\n\n(It answered ${method} ${url} with ${what}: it does not have that route.)`);
  e.oldServer = true;
  return e;
}

async function handle(res, method, url) {
  const api = new URL(url, window.location.href).pathname.startsWith("/api/");
  if (res.ok) {
    // no /api/ route answers with HTML, except as a file to download (the interactive export): otherwise it is the old
    // server's catch-all serving the page
    if (api && (res.headers.get("Content-Type") || "").startsWith("text/html")
      && !(res.headers.get("Content-Disposition") || "").startsWith("attachment")) {
      throw oldServerError(method, url, "the page instead of data");
    }
    return res;
  }
  let msg = `${res.status} ${res.statusText}`;
  let detail = null;
  try {
    const j = await res.json();
    detail = j.detail;
    msg = j.detail || j.error || msg;
    if (j.log) msg += "\n" + j.log;
  } catch { /* not JSON */ }
  // FastAPI's own answers for a missing route; the app's 404s name what was not found
  if (api && (res.status === 405 || (res.status === 404 && detail === "Not Found"))) {
    throw oldServerError(method, url, `${res.status} ${detail || res.statusText}`);
  }
  throw Object.assign(new Error(msg), { status: res.status });
}

export async function getJSON(url, opts = {}) {
  return (await handle(await fetch(url, opts), opts.method || "GET", url)).json();
}

export const getBuffer = async (url) => (await handle(await fetch(url), "GET", url)).arrayBuffer();

export async function sendJSON(url, body, method = "POST", opts = {}) {
  const res = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    ...opts,
  });
  return handle(res, method, url);
}

export const postJSON = async (url, body, opts) => (await sendJSON(url, body, "POST", opts)).json();

// A file that the server makes for a plain link; an error comes as its own words
export const getBlob = async (url) => (await handle(await fetch(url), "GET", url)).blob();

export async function postBlob(url, body) {
  const res = await sendJSON(url, body);
  const cd = res.headers.get("Content-Disposition") || "";
  const full = cd.match(/filename\*=UTF-8''([^;]+)/), plain = cd.match(/filename="([^"]+)"/);     // the first keeps α and é
  const warnings = JSON.parse(decodeURIComponent(res.headers.get("X-Warnings") || "[]"));
  return { blob: await res.blob(), warnings, filename: full ? decodeURIComponent(full[1]) : plain ? plain[1] : "download" };
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function downloadText(text, filename, type = "text/plain") {
  downloadBlob(new Blob([text], { type }), filename);
}
