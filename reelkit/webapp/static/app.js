// Shared helpers. The browser only talks to this server; it never calls a model.
const MAIN = document.querySelector("main");
const PID = MAIN.dataset.project;
const VERSION = MAIN.dataset.version ? parseInt(MAIN.dataset.version, 10) : 0;

function say(text, kind = "", errors = []) {
  const box = document.querySelector("#message");
  box.className = "note " + kind;
  box.replaceChildren(document.createTextNode(text));
  if (errors.length) {
    const ul = document.createElement("ul");
    for (const e of errors) { const li = document.createElement("li"); li.textContent = e; ul.append(li); }
    box.append(ul);
  }
  box.hidden = false;
  box.scrollIntoView({block: "nearest"});
}

async function api(method, url, body) {
  const opts = {method, headers: {}};
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) { opts.body = JSON.stringify(body); opts.headers["Content-Type"] = "application/json"; }
  const r = await fetch(url, opts);
  const data = await r.json().catch(() => ({message: r.statusText, errors: []}));
  if (!r.ok) { say(data.message || "Something went wrong.", "bad", data.errors || []); throw new Error(data.message); }
  return data;
}

function form(selector, submit) {
  const f = typeof selector === "string" ? document.querySelector(selector) : selector;
  if (!f) return;
  f.addEventListener("submit", async e => {
    e.preventDefault();
    const b = f.querySelector("button.primary"); if (b) b.disabled = true;
    try { await submit(f); } catch (err) { console.error(err); } finally { if (b) b.disabled = false; }
  });
}

function upload(selector, makeData, url) {
  const input = typeof selector === "string" ? document.querySelector(selector) : selector;
  if (!input) return;
  input.addEventListener("change", async () => {
    if (!input.files.length) return;
    say("Uploading...");
    try { await api("POST", url(), makeData(input.files)); location.reload(); } catch (err) { console.error(err); }
  });
}
