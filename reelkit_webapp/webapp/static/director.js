let project, mode = "load";

function show(p) {
  project = p;
  showGemini(p.gemini);
  $("#ask").textContent = p.version ? "Regenerate" : "Ask the director";
  const board = $("#board"), sb = p.storyboard;
  board.hidden = !sb;
  if (!sb) return;
  const isAccepted = p.version === p.accepted;
  const accept = el("button", {class: "primary", onclick: () => act(accept, $("#message"), async () => {
    const r = await api("POST", `${API}/accept`, {version: p.version});
    if (r.set_aside.length) sessionStorage.setItem("set_aside", r.set_aside.join(", "));
    location = `/projects/${PID}/shots`;
  })}, isAccepted ? "Open the shot list" : "Accept");
  const tokens = p.director[0]?.calls ?? [];
  board.replaceChildren(
    el("div", {class: "panel"},
      el("div", {class: "row"}, el("h2", {class: "grow"}, sb.title),
        el("label", {}, "Version", el("select", {onchange: e => act(null, $("#message"), async () =>
          show(await api("GET", `${API}?version=${e.target.value}`)))},
          [...p.versions].reverse().map(v => el("option", {value: v.v, selected: v.v === p.version},
            `${v.v}: ${{director: "from the director", load: "loaded", edit: "edited"}[v.origin]}${v.v === p.accepted ? ", accepted" : ""}`)))),
        el("button", {onclick: () => openEditor("edit", JSON.stringify(sb, null, 1))}, "Edit JSON"), accept),
      p.problems.length ? el("div", {class: "note"}, "Check before you accept:", el("ul", {}, p.problems.map(x => el("li", {}, x)))) : null,
      el("dl", {}, [["Motivation", "customer_motivation"], ["Message", "central_message"], ["Hook", "hook"], ["Payoff", "payoff"],
        ["Call to action", "cta"], ["Why not a slideshow", "why_not_a_slideshow"]]
        .map(([label, key]) => [el("dt", {}, label), el("dd", {}, sb.concept[key])]))),
    p.advice.length ? el("div", {class: "panel"}, el("h2", {}, "What would make this reel better"),
      el("p", {class: "quiet"}, "Regenerate to let the director try again, or accept it as it is."),
      el("ul", {}, p.advice.map(x => el("li", {}, x)))) : "",
    sb.photo_notes.length ? el("div", {class: "panel"}, el("h2", {}, "Your photos"),
      el("dl", {}, sb.photo_notes.map(n => [el("dt", {}, n.photo.slice(6)), el("dd", {}, n.shows, " ",
        n.background === "clean" ? el("span", {class: "tag ok"}, "background is fine") :
          el("span", {class: "tag wait"}, `background will be replaced${n.problem ? ": " + n.problem : ""}`))]))) : "",
    el("div", {class: "panel"}, el("h2", {}, `${sb.scenes.length} scenes, ${sb.scenes.reduce((n, s) => n + 1 + s.cuts.length, 0)} shots, about ${Math.round(p.total_duration)} s with the end card`),
      el("div", {class: "scroll"}, el("table", {},
        el("thead", {}, el("tr", {}, ["Scene", "Purpose", "Length", "Frame", "Camera", "Texts", "Effects", "Transition in"].map(h => el("th", {}, h)))),
        el("tbody", {}, sb.scenes.map(s => el("tr", {}, [
          el("strong", {}, s.id), s.purpose, `${s.duration} s`, s.frame.design ? `${s.frame.kind}: ${s.frame.design}` : s.frame.kind,
          el("div", {}, `${s.camera.move} ${s.camera.intensity}`, s.cuts.map(c => el("div", {class: "quiet"}, `${c.at} s: cut closer, ${c.move}`))),
          el("div", {}, s.texts.map(t => el("div", {}, (t.speaker ? t.speaker + ": " : "") + t.text))),
          s.effects.map(e => e.kind).join(", ") || "none", `${s.transition_in.kind} ${s.transition_in.duration} s`,
        ].map(c => el("td", {}, c)))))))),
    tokens.length ? el("p", {class: "quiet"}, "Last director call: " + tokens.map(t =>
      `${t.model}, ${t.tokens_in ?? "?"} tokens in, ${t.tokens_out ?? "?"} out`).join("; then ")) : "");
}

function showGemini(g) {
  const box = $("#gemini");
  box.textContent = g.message;
  box.hidden = !g.message;
  box.className = "note " + ({ok: "ok", missing: "bad"}[g.state] ?? "");
  $("#ask").disabled = !g.ready;
  $("#open-load").classList.toggle("primary", !g.ready);
  if (g.state === "checking") setTimeout(async () => showGemini((await api("GET", API)).gemini), 1500);
}

function openEditor(kind, text) {
  mode = kind;
  $("#editor").hidden = false;
  $("#editor-title").textContent = kind === "edit" ? "Edit the storyboard" : "Load a storyboard";
  $("#json").value = text;
  note($("#json-message"));
  $("#editor").scrollIntoView({block: "start"});
  $("#json").focus();
}

$("#open-load").onclick = () => openEditor("load", "");
$("#close-json").onclick = () => $("#editor").hidden = true;
$("#json-file").onchange = async e => { if (e.target.files[0]) $("#json").value = await e.target.files[0].text(); e.target.value = ""; };
$("#save-json").onclick = e => act(e.target, $("#json-message"), async () => {
  show(await api("PUT", `${API}/storyboard`, {storyboard: $("#json").value, origin: mode,
    base_version: mode === "edit" ? project.version : null}));
  $("#editor").hidden = true;
});
$("#ask").onclick = e => act(e.target, $("#message"), async () => {
  const start = Date.now();
  const tick = setInterval(() => $("#busy").textContent =
    `The director is reading the brief and photos (${Math.round((Date.now() - start) / 1000)} s)`, 500);
  try { show(await api("POST", `${API}/direct`)); }
  catch (err) { if (err.answer) openEditor("load", err.answer); throw err; }
  finally { clearInterval(tick); $("#busy").textContent = ""; }
});

act(null, $("#message"), async () => show(await api("GET", API)));
