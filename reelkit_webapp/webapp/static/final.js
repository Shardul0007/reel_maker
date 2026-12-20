let missing = [], caption = "";

function showResult(p) {
  const r = p.renders.final, box = $("#result");
  if (!r) { box.replaceChildren(el("div", {id: "job"}), el("p", {class: "quiet"}, "The finished 1080x1920 reel appears here.")); return; }
  box.replaceChildren(el("div", {id: "job"}),
    r.outdated ? el("p", {class: "note"}, "Frames or the storyboard changed after this render. Render again to include the changes.") : "",
    r.standins.length ? el("p", {class: "note"}, `Rendered with stand-ins for: ${r.standins.join(", ")}`) : "",
    el("video", {src: r.video, controls: true, playsinline: true}),
    el("a", {class: "button", href: r.video, download: `${PID}_final_${r.n}.mp4`}, "Download the reel"),
    reportList(r), el("p", {}, el("a", {href: r.report_url, target: "_blank"}, "Open the full report")),
    el("a", {href: r.sheet, target: "_blank"}, el("img", {class: "sheet", src: r.sheet, alt: "Contact sheet: 18 stills from the reel"})));
}

function watch(job) {
  return follow(job, async j => {
    const busy = ["queued", "running"].includes(j.status);
    $("#render").disabled = busy || missing.length > 0;
    $("#anyway").disabled = busy;
    if (j.status === "done") showResult(await api("GET", API));
    $("#job").replaceChildren(...[jobLine(j, "final reel")].filter(Boolean));
  });
}

const start = (button, standins) => act(button, $("#message"), async () => {
  const job = await api("POST", `${API}/render?quality=final&allow_standins=${standins}`);
  setTimeout(() => watch(job));    // after act() has re-enabled the button
});
$("#render").onclick = e => start(e.target, false);
$("#anyway").onclick = () => {
  $("#confirm-text").textContent = `These scenes will show a reference photo instead of your frame: ${missing.join(", ")}.`;
  $("#confirm").returnValue = "";
  $("#confirm").showModal();
};
$("#confirm").addEventListener("close", () => { if ($("#confirm").returnValue === "yes") start($("#anyway"), true); });
$("#copy-caption").onclick = e => copy(e.target, caption);

act(null, $("#message"), async () => {
  const shots = await api("GET", `${API}/shots`);
  const p = await api("GET", `${API}?version=${shots.version}`);
  missing = shots.shots.filter(s => s.needs_upload && !s.uploaded).map(s => s.scene_id);
  $("#ready").textContent = missing.length ? `Still waiting for ${missing.length} of ${shots.total} frames: ${missing.join(", ")}.` :
    "All frames are in.";
  $("#render").disabled = missing.length > 0;
  $("#anyway").hidden = !missing.length;
  caption = p.storyboard.caption || "";
  $("#caption").textContent = caption || "This storyboard has no caption.";
  $("#copy-caption").hidden = !caption;
  showResult(p);
  if (p.jobs.final) watch(p.jobs.final);
});
