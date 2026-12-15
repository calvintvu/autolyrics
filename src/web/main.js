import { $, notice, MIX_RATE } from "./ui.js";
import { clearAudio, loadAudio } from "./playback.js";
import { clearEditor, openEditor } from "./editor.js";
import { receive } from "./upload.js";

function view(v) {
  for (const key of ["editor", "busy", "pick"]) $(key).hidden = key !== v;
}
let request = null,
  cleanup = Promise.resolve(),
  token = 0;

function reset() {
  ++token;
  const old = request;
  request = null;
  if (old) {
    old.controller.abort();
    cleanup = fetch("/cancel", { method: "POST", headers: old.headers, keepalive: true })
      .then((r) => {
        if (!r.ok) throw Error("Cleanup could not be confirmed.");
      })
      .catch(() => notice("Server unavailable. Could not confirm cleanup."));
  }
  clearAudio();
  clearEditor();
  for (const k of ["title", "job", "summary", "stamp", "task"]) $(k).textContent = "";
  for (const k of ["start", "word", "file"]) $(k).value = "";
  $("delete").hidden = true;
  $("new").textContent = "＋ Import audio";
  view("pick");
  notice();
}
$("delete").onclick = reset;
window.addEventListener("pagehide", reset);

async function upload(file) {
  if (!file) return;
  reset();
  const current = token;
  const name = file.name.replace(/\.[^.]+$/, "");
  $("new").textContent = "Replace song";
  $("delete").hidden = false;
  view("busy");
  $("task").textContent = "Importing audio";
  $("job").textContent = file.name;
  $("bar").value = 0;
  await cleanup;
  if (current !== token) return;
  const key = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
  const headers = { "X-Lyric": "1", "X-Session": key },
    controller = new AbortController();
  request = { controller, headers };
  try {
    const response = await fetch("/transcribe", {
      method: "POST",
      headers,
      body: file,
      signal: controller.signal,
    });
    if (!response.ok) throw Error((await response.text()) || "Upload failed.");
    const r = await receive(response, controller.signal, ({ label, progress }) => {
      $("task").textContent = label;
      $("bar").value = progress;
    });
    if (current !== token) return;
    request = null;
    const duration = r.frames / MIX_RATE;
    loadAudio(file, r.stem, name, duration);
    view("editor");
    openEditor(name, r.frames, duration, r.words);
  } catch (e) {
    if (current === token) {
      reset();
      notice(e.message);
    }
  }
}
$("choose").onclick = $("new").onclick = () => $("file").click();
$("file").onchange = (e) => {
  upload(e.target.files[0]);
  e.target.value = "";
};
window.ondragover = (e) => e.preventDefault();
window.ondrop = (e) => {
  e.preventDefault();
  upload(e.dataTransfer.files[0]);
};
