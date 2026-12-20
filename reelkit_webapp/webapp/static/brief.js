const form = $("#brief");
let saved = false, dirty = false;

function path(obj, key) { return key.split(".").reduce((o, k) => o?.[k], obj); }

function fill(brief) {
  for (const f of form.elements) {
    const v = f.name && path(brief, f.name);
    if (v !== undefined && f.name) f.value = Array.isArray(v) ? v.join(", ") : v ?? "";
  }
}

function showPhotos(p) {
  $("#photos").replaceChildren(...p.photos.map(ph => {
    const name = el("input", {value: ph.id, "aria-label": `Name of photo ${ph.id}`, maxlength: 40});
    const rename = el("button", {type: "button", onclick: () => act(rename, $("#photo-message"), async () =>
      showPhotos(await api("PATCH", `${API}/photos/${ph.id}`, {new_id: name.value})))}, "Rename");
    const remove = el("button", {type: "button", onclick: () => act(remove, $("#photo-message"), async () =>
      showPhotos(await api("DELETE", `${API}/photos/${ph.id}`)))}, "Delete");
    name.addEventListener("keydown", e => { if (e.key === "Enter") rename.click(); });
    return el("li", {}, el("img", {src: ph.url, alt: ph.id, loading: "lazy"}), name, el("div", {class: "row"}, rename, remove));
  }));
  $("#next").hidden = !(saved && p.photos.length);
  if (p.problems.length) note($("#photo-message"), "", "The storyboard needs attention:", p.problems);
}

form.addEventListener("input", () => { dirty = true; $("#saved").textContent = ""; });
addEventListener("beforeunload", e => { if (dirty) e.preventDefault(); });
form.addEventListener("submit", e => {
  e.preventDefault();
  const brief = {shop: {}, owner_facts: {}};
  for (const f of form.elements) {
    if (!f.name) continue;
    const keys = f.name.split("."), last = keys.pop();
    const target = keys.length ? brief[keys[0]] : brief;
    target[last] = last === "brand_colors" ? f.value.split(",").map(c => c.trim()).filter(Boolean) : f.value.trim() || null;
  }
  act(e.submitter, $("#brief-message"), async () => {
    const p = await api("PUT", `${API}/brief`, brief);
    saved = true; dirty = false;
    $("#saved").textContent = p.photos.length ? "Saved" : "Saved. Now add the photos.";
    showPhotos(p);
  });
});

dropZone($("#drop"), files => act(null, $("#photo-message"), async () => {
  note($("#photo-message"), "", "Adding photos...");
  const body = new FormData();
  files.forEach(f => body.append("files", f));
  const r = await api("POST", `${API}/photos`, body);
  note($("#photo-message"), "bad", r.errors.length ? "Some files were not added:" : "", r.errors);
  showPhotos(r.project);
}));

act(null, $("#photo-message"), async () => {
  const p = await api("GET", API);
  if (p.brief) { saved = true; fill(p.brief); }
  showPhotos(p);
});
