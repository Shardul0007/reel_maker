let data, shownVideo = null;

function card(s) {
  const li = el("li", {class: "card", id: `scene-${s.scene_id}`}, el("div", {class: "card-main"}),
    s.needs_upload ? el("div", {class: "upload"}) : null, el("div", {class: "upload-message", role: "alert"}), el("details"));
  if (s.needs_upload) {
    const zone = el("label", {class: "drop"}, el("input", {type: "file", accept: "image/png,image/jpeg,image/webp"}), el("span"));
    dropZone(zone, files => upload(s.scene_id, files[0]));
    $(".upload", li).append(zone);
  }
  return li;
}

function update(next) {
  data = next;
  const list = $("#cards"), ids = data.shots.map(s => `scene-${s.scene_id}`);
  if ([...list.children].map(c => c.id).join() !== ids.join()) list.replaceChildren(...data.shots.map(card));
  data.shots.forEach(fillCard);
  $("#count").textContent = data.total ? `${data.uploaded} of ${data.total} frames uploaded` : "Every frame is made automatically";
  $("#bar").value = data.total ? data.uploaded / data.total : 1;
  if (data.problems.length) note($("#message"), "", "The storyboard needs attention:", data.problems);
}

function fillCard(s) {
  const li = $(`#scene-${s.scene_id}`), isNext = s.scene_id === data.next, blocked = s.blocked_by.length > 0;
  li.classList.toggle("next", isNext);
  const [tone, status] = !s.needs_upload ? ["", "made automatically"] : s.uploaded ? ["ok", "uploaded"] :
    blocked ? ["", `blocked until ${s.blocked_by.join(", ")} is uploaded`] : ["wait", "waiting"];
  const body = [el("h2", {}, `${s.order}. ${s.scene_id}`, el("span", {class: `tag ${tone}`}, status),
    s.fixes_background ? el("span", {class: "tag"}, "replaces the background") : null,
    isNext ? el("span", {class: "tag next"}, "next to upload") : null,
    el("span", {class: "quiet"}, `${s.duration} s, ${s.kind}`)), el("p", {}, s.purpose)];
  if (s.needs_upload) {
    if (blocked) body.push(el("p", {class: "note"}, `This prompt uses the frame from ${s.blocked_by.join(", ")}, so make that one first.`));
    body.push(
      el("div", {class: "prompt"}, el("p", {}, s.prompt), el("button", {type: "button", onclick: e => copy(e.target, s.prompt)}, "Copy")),
      el("div", {class: "refs"}, s.refs.map(r => r.url ?
        el("a", {href: r.url, download: r.download, title: "Click to download"}, el("img", {src: r.url, alt: ""}), `Download ${r.download}`) :
        el("span", {class: "quiet"}, `${r.id}: not ready`))),
      el("p", {}, s.instructions));
  }
  if (s.changed_since_upload) body.push(el("p", {class: "note"}, "The prompt changed after this image was uploaded. Replace it if it no longer fits."));
  s.warnings.forEach(w => body.push(el("p", {class: "note"}, w)));
  $(".card-main", li).replaceChildren(s.thumb ? el("img", {class: "thumb", src: s.thumb, alt: `Frame for ${s.scene_id}`}) :
    el("div", {class: "thumb"}, "No frame yet"), el("div", {}, body));
  if (s.needs_upload) {
    $(".drop span", li).textContent = blocked ? `Locked until ${s.blocked_by.join(", ")} is uploaded` :
      s.uploaded ? "Drop a new image here to replace this frame" : "Drop the finished image here, or choose a file";
    $(".drop input", li).disabled = blocked;
    $(".upload", li).hidden = false;
  }
  const box = $("details", li);
  if (!box.dataset.dirty) editForm(box, s);    // never throw away edits that are being typed
}

async function upload(id, file) {
  const li = $(`#scene-${id}`), box = $(".upload-message", li);
  if ($(".drop input", li).disabled) return;
  await act($(".drop input", li), box, async () => {
    note(box, "", "Uploading...");
    const body = new FormData();
    body.append("file", file);
    const r = await api("POST", `${API}/frames/${id}`, body);
    note(box);
    update(r.shots);
    watch(r.job);
  });
  const s = data.shots.find(x => x.scene_id === id);
  $(".drop input", li).disabled = s.blocked_by.length > 0;
}

function editForm(box, s) {
  const sc = s.scene, open = box.open;
  const select = (name, label, options, value) => el("label", {}, label, el("select", {name}, options.map(o => el("option", {selected: o === value}, o))));
  const number = (name, label, value, min, max, step) => el("label", {}, label, el("input", {type: "number", name, value, min, max, step, required: true}));
  const line = (t, i) => el("div", {class: `textline ${t.style === "chat" ? "" : "plain"}`, "data-index": i},
    t.style === "chat" ? el("label", {}, "Speaker", el("input", {name: "speaker", value: t.speaker ?? "", maxlength: 24})) : null,
    el("label", {}, i === "" ? "New text" : `Text ${i + 1} (${t.style})`, el("input", {name: "text", value: t.text, maxlength: 140})));
  const lines = el("div", {}, sc.texts.map(line));
  const message = el("div", {role: "alert"});
  const add = el("button", {type: "button", disabled: sc.texts.length >= 3, onclick: () => {
    lines.append(line({text: "", style: "word_pop"}, ""));
    $("div:last-child input", lines).focus();
    add.disabled = lines.children.length >= 3;
  }}, "Add text");
  const form = el("form", {novalidate: true}, lines, el("p", {class: "quiet"}, "Put *stars* around words to accent them. Clear a text to remove it."),
    el("div", {class: "grid"},
      number("duration", "Length (s)", sc.duration, 0.8, 6, 0.1),
      select("move", "Camera move", MOVES, sc.camera.move),
      number("intensity", "Camera intensity (0 to 1)", sc.camera.intensity, 0, 1, 0.05),
      select("transition", "Transition in", TRANSITIONS, sc.transition_in.kind),
      number("transition_duration", "Transition length (s)", sc.transition_in.duration, 0, 1, 0.05)),
    el("div", {class: "row"}, el("button", {class: "primary"}, "Save changes"), add,
      el("button", {type: "button", onclick: () => { delete box.dataset.dirty; editForm(box, data.shots.find(x => x.scene_id === s.scene_id)); }}, "Undo")), message);
  form.addEventListener("input", () => box.dataset.dirty = "1");
  form.addEventListener("submit", e => {
    e.preventDefault();
    const f = form.elements;
    const num = name => f[name].value === "" ? null : Number(f[name].value);
    act(e.submitter, message, async () => {
      const r = await api("PUT", `${API}/scenes/${s.scene_id}`, {
        base_version: data.version, duration: num("duration"), move: f.move.value, intensity: num("intensity"),
        transition: f.transition.value, transition_duration: num("transition_duration"),
        texts: [...lines.children].map(d => ({index: d.dataset.index === "" ? null : Number(d.dataset.index),
          text: $("[name=text]", d).value, speaker: $("[name=speaker]", d)?.value ?? null}))});
      delete box.dataset.dirty;
      update(r.shots);
      watch(r.job);
      note($(".upload-message", box.parentElement), "ok", `Saved as storyboard version ${r.shots.version}.`);
    });
  });
  box.replaceChildren(el("summary", {}, "Quick edit: text, timing, camera"), form);
  box.open = open;
}

function watch(job) {
  return follow(job, async j => {
    showJob(j);
    if (j.status === "done") showPreview(await api("GET", API));
  });
}
function showJob(j) { $("#job").replaceChildren(...[jobLine(j, "preview")].filter(Boolean)); }

function showPreview(p) {
  const r = p.renders.preview, again = $("#again");
  again.hidden = false;
  if (!r) { $("#shown").replaceChildren(el("p", {class: "quiet"}, "The first preview appears here.")); return; }
  if (shownVideo === r.video) return;    // keep playing
  shownVideo = r.video;
  $("#shown").replaceChildren(el("video", {src: r.video, controls: true, loop: true, playsinline: true, preload: "auto"}),
    r.standins.length ? el("p", {class: "note"}, `Still stand-ins: ${r.standins.join(", ")}`) : el("p", {class: "note ok"}, "All frames are yours."),
    el("a", {href: r.sheet, target: "_blank", title: "Open the contact sheet"}, el("img", {class: "sheet", src: r.sheet, alt: "Contact sheet: 18 stills from the preview"})),
    el("details", {}, el("summary", {}, "Report"), reportList(r), el("a", {href: r.report_url, target: "_blank"}, "Open the full report")));
}

$("#preview").append(el("h2", {}, "Preview"), el("div", {id: "job"}), el("div", {id: "shown"}),
  el("button", {id: "again", hidden: true, onclick: e => act(e.target, $("#message"), async () => {
    watch(await api("POST", `${API}/render?quality=preview`)); })}, "Render the preview again"));

act(null, $("#message"), async () => {
  const [shots, p] = await Promise.all([api("GET", `${API}/shots`), api("GET", API)]);
  update(shots);
  showPreview(p);
  const newer = p.version !== shots.version;
  if (newer || p.advice.length) $("#message").append(el("div", {class: "note"},
    newer ? `You are looking at storyboard version ${shots.version}. Version ${p.version} is waiting for you to accept it. ` :
      "This story would play like a slideshow or does not always show the product. Ask the director for a new one. ",
    el("a", {href: `/projects/${PID}/director`}, newer ? "Review the new story" : "Go to the director and click Regenerate")));
  if (!p.depth_ready) $("#message").append(el("div", {class: "note"}, "3D camera motion is off. Stop the app, run: python -m reelkit setup, and start it again."));
  if (p.jobs.preview) watch(p.jobs.preview);
  const aside = sessionStorage.getItem("set_aside");
  sessionStorage.removeItem("set_aside");
  if (aside) $("#message").append(el("div", {class: "note"}, `This is a new story, so earlier uploads for ${aside} were moved to the project's frames/old_v folder.`));
});
