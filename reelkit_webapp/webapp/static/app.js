"use strict";
const $ = (sel, root = document) => root.querySelector(sel);
const PID = $("main").dataset.project;
const API = `/api/projects/${PID}`;

/* el("p", {class: "x", onclick: f}, "text", node) -- text is never parsed as HTML */
function el(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "value") node.value = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...kids.flat(Infinity).filter(k => k !== null && k !== undefined && k !== false));
  return node;
}

async function api(method, url, body) {
  const form = body instanceof FormData;
  let res;
  try {
    res = await fetch(url, {method, body: form ? body : body && JSON.stringify(body),
      headers: body && !form ? {"Content-Type": "application/json"} : {}});
  } catch { throw {message: "The app is not answering. Is it still running in the terminal?", errors: []}; }
  const data = await res.json().catch(() => ({message: `The app failed (error ${res.status}). See the terminal.`}));
  if (!res.ok) throw {errors: [], ...data, status: res.status};
  return data;
}

function note(box, kind, message, errors = []) {
  box.replaceChildren(...(message ? [el("div", {class: `note ${kind}`}, message,
    errors.length ? el("ul", {}, errors.map(e => el("li", {}, e))) : null)] : []));
}

/* Run an action with its button disabled and its error shown in `box`. */
async function act(button, box, fn) {
  if (button) button.disabled = true;
  note(box);
  try { return await fn(); }
  catch (e) {
    if (e instanceof Error) console.error(e);
    note(box, "bad", e.message || "Something went wrong.", e.errors);
    return undefined;
  } finally { if (button) button.disabled = false; }
}

async function copy(button, text) {
  const label = button.textContent;
  try { await navigator.clipboard.writeText(text); button.textContent = "Copied"; }
  catch { button.textContent = "Select the text and copy it"; }
  setTimeout(() => button.textContent = label, 1500);
}

function dropZone(label, onFiles) {
  const input = $("input", label);
  input.addEventListener("change", () => { if (input.files.length) onFiles([...input.files]); input.value = ""; });
  label.addEventListener("dragover", e => { e.preventDefault(); label.classList.add("over"); });
  label.addEventListener("dragleave", () => label.classList.remove("over"));
  label.addEventListener("drop", e => {
    e.preventDefault(); label.classList.remove("over");
    if (e.dataTransfer.files.length) onFiles([...e.dataTransfer.files]);
  });
}
/* A file dropped beside a drop zone must not make the browser leave the page. */
for (const type of ["dragover", "drop"]) addEventListener(type, e => e.preventDefault());

/* Follow one job at a time, once a second. A newer follow() replaces the older one. */
let following = null;
async function follow(job, onChange) {
  following = job.id;
  while (following === job.id) {
    onChange(job);
    if (!["queued", "running"].includes(job.status)) return;
    await new Promise(r => setTimeout(r, 1000));
    if (following !== job.id) return;
    try { job = await api("GET", `/api/jobs/${job.id}`); }
    catch (e) { if (e.status === 404) job = {...job, status: "failed", error: e.message}; }
  }
}

function jobLine(job, what) {
  if (!job || job.status === "done" || job.status === "cancelled") return null;
  if (job.status === "failed") return el("div", {class: "note bad"}, `The ${what} failed. ${job.error}`);
  return el("div", {role: "status"}, el("p", {}, job.status === "queued" ? `The ${what} is waiting its turn` :
    `Rendering the ${what}: ${Math.round(job.progress * 100)}%`), el("progress", {max: 1, value: job.progress}));
}

function reportList(r) {
  return el("dl", {}, [["Size", r.report.size], ["Length", `${r.report.duration_s} s`], ["Scenes", `${r.report.scenes}, ${r.report.shots ?? r.report.scenes} shots`], ["3D motion", r.report.depth_motion ?? "not used"],
    ["Storyboard", `version ${r.version}`], ["Stand-ins", r.standins.join(", ") || "none"]]
    .map(([k, v]) => [el("dt", {}, k), el("dd", {}, String(v))]));
}
