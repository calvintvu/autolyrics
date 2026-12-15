import { $, notice, MIX_RATE } from "./ui.js";
import { clearAudio, loadAudio } from "./playback.js";
import { clearEditor, openEditor } from "./editor.js";
import { processSong } from "./upload.js";

function view(v) {
  for (const key of ["editor", "busy", "pick"]) $(key).hidden = key !== v;
}
let request = null,
  cleanup = Promise.resolve(),
  token = 0;

function reset() {
  ++token;
  sessionStorage.removeItem("song");
  sessionStorage.removeItem("edits");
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
  $("clear").hidden = true;
  $("new").textContent = "＋ Import audio";
  view("pick");
  notice();
}
$("clear").onclick = reset;

function upload(file) {
  if (!file) return;
  reset();
  const key = crypto.randomUUID().replaceAll("-", "");
  start({ key, filename: file.name }, file);
}

async function start({ key, filename }, file) {
  const current = token;
  const name = filename.replace(/\.[^.]+$/, "");
  $("new").textContent = "Replace song";
  $("clear").hidden = false;
  view("busy");
  $("task").textContent = file ? "Importing audio" : "Restoring song";
  $("job").textContent = filename;
  $("bar").value = 0;
  await cleanup;
  if (current !== token) return;
  sessionStorage.setItem("song", JSON.stringify({ key, filename }));
  const headers = { "X-Lyric": "1", "X-Session": key },
    controller = new AbortController();
  request = { controller, headers };
  try {
    const r = await processSong(request, file);
    if (current !== token) return;
    const duration = r.frames / MIX_RATE;
    loadAudio(r.mix, r.stem, name, duration);
    view("editor");
    openEditor(name, r.frames, duration, r.words);
  } catch (e) {
    if (current === token) {
      if (e instanceof TypeError) {
        notice("Connection lost. Refresh to retry or clear the song.");
      } else {
        reset();
        notice(e.message);
      }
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

const saved = sessionStorage.getItem("song");
if (saved) start(JSON.parse(saved));
