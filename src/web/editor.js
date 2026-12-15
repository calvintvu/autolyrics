import { $, clock, frameRate, notice } from "./ui.js";
import { layout } from "./layout.js";
import { draw, seek, currentTime, setupPlayback } from "./playback.js";
import { downloadXML } from "./export.js";
const canvas = $("preview");
const ctx = canvas.getContext("2d");
let words = [],
  duration = 0,
  cues = [],
  selected = 0,
  active = -1,
  undo = [];

export function clearEditor() {
  words = [];
  undo = [];
  cues = [];
  selected = 0;
  active = -1;
  duration = 0;
  $("lines").replaceChildren();
  $("export").onclick = null;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
}

export function openEditor(name, frames, seconds, lyrics) {
  const saved = JSON.parse(sessionStorage.getItem("edits"));
  words = saved?.words ?? lyrics;
  selected = saved?.selected ?? 0;
  if (saved) {
    for (const key of keys) $(key).value = saved.settings[key];
  }
  duration = seconds;
  $("title").textContent = name;
  $("export").onclick = () => downloadXML({ name, frames, duration, cues });
  render();
}
setupPlayback(updatePreview, () => words[selected].start);

function render() {
  const [width, height] = $("ratio").value === "16:9" ? [1920, 1080] : [1080, 1920];
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
    $("frame").style.setProperty("--ratio", width / height);
  }
  $("pct").textContent = $("margin").value + "%";
  $("pt").textContent = $("size").value + " pt";
  $("guide").style.inset = "6% " + $("margin").value + "%";
  const list = $("lines"),
    scroll = list.scrollTop;
  list.replaceChildren();
  const result = layout(words, duration, ctx);
  cues = result.cues;
  const groups = result.groups;
  for (const { ids } of groups) {
    const div = document.createElement("div"),
      time = document.createElement("small"),
      box = document.createElement("div");
    div.className = "line";
    time.textContent = clock(words[ids[0]].start);
    div.append(time, box);
    list.append(div);
    for (const i of ids) {
      const b = document.createElement("button");
      b.className = "word";
      b.id = "w" + i;
      b.textContent = words[i].text;
      b.onclick = () => select(i, true);
      box.append(b);
    }
  }
  list.scrollTop = scroll;
  $("summary").textContent =
    words.length + " words  /  " + groups.length + " lines  /  " + clock(duration);
  $("undo").disabled = !undo.length;
  active = -1;
  select(selected, false);
  draw();
  const settings = Object.fromEntries(keys.map((key) => [key, $(key).value]));
  try {
    sessionStorage.setItem("edits", JSON.stringify({ words, selected, settings }));
  } catch {
    notice("Could not save edits in this tab. Export before refreshing.");
  }
}

function select(i, shouldSeek) {
  $("w" + selected)?.classList.remove("selected");
  selected = i;
  const w = words[i];
  $("word").value = w.text;
  $("start").value = w.start.toFixed(3);
  $("w" + i).classList.add("selected");
  $("split").textContent =
    w.split || $("w" + i).previousElementSibling === null ? "Join line" : "Split line";
  $("split").disabled = !i;
  if (shouldSeek) seek(w.start);
}

function edit(fn) {
  const before = structuredClone(words),
    old = selected;
  notice();
  fn();
  const frameDuration = 1 / frameRate().fps;
  if (
    words.some(
      (w, i) =>
        !w.text ||
        !Number.isFinite(w.start) ||
        w.start < 0 ||
        w.start >= duration ||
        (i && w.start - words[i - 1].start < frameDuration - 0.00001),
    )
  ) {
    words = before;
    selected = old;
    notice("Keep each word at least one frame apart and inside the track.");
    select(old, false);
    return;
  }
  undo.push([before, old]);
  if (undo.length > 60) undo.shift();
  render();
  select(selected, true);
}

function adjust(t) {
  edit(() => {
    words[selected].start = +t.toFixed(4);
  });
}
$("back").onclick = () => adjust(words[selected].start - 1 / frameRate().fps);
$("forth").onclick = () => adjust(words[selected].start + 1 / frameRate().fps);
$("here").onclick = () => adjust(currentTime());
$("start").onchange = (e) => adjust(+e.target.value);
$("word").onchange = (e) =>
  edit(() => {
    words[selected].text = e.target.value.trim();
  });
$("insert").onclick = () => {
  edit(() => {
    const w = words[selected],
      start = (w.start + Math.min(words[selected + 1]?.start ?? duration, w.start + 1)) / 2;
    words.splice(++selected, 0, { start, end: start + 0.24, text: "word" });
  });
  $("word").select();
};
$("remove").onclick = () => {
  if (words.length > 1)
    edit(() => {
      words.splice(selected, 1);
      selected = Math.min(selected, words.length - 1);
    });
};
$("split").onclick = () =>
  edit(() => {
    const w = words[selected];
    w.split = $("w" + selected).previousElementSibling !== null;
    w.join = !w.split;
  });
$("undo").onclick = () => {
  if (undo.length) {
    [words, selected] = undo.pop();
    render();
  }
};
const keys = ["margin", "size", "style", "rate", "ratio"];
for (const key of keys)
  $(key).oninput = () => {
    render();
  };

function updatePreview(t, paused) {
  if (!words.length || $("editor").hidden) return;
  const cue = cues.find((c) => t >= c.start && t < c.end);
  const ix = cue ? words.findLastIndex((w) => w.start <= t) : -1;
  if (active !== ix) {
    $("w" + active)?.classList.remove("active");
    active = ix;
    const el = $("w" + active);
    el?.classList.add("active");
    if (el && !paused) {
      const p = $("lines"),
        r = el.getBoundingClientRect(),
        box = p.getBoundingClientRect();
      if (r.bottom > box.bottom || r.top < box.top)
        p.scrollTop += r.top - box.top - p.clientHeight / 2;
    }
  }
  ctx.fillStyle = "#050506";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  if (cue) {
    const lines = (cue.show + cue.hide).split("\n"),
      size = +$("size").value;
    ctx.textBaseline = "middle";
    ctx.fillStyle = "white";
    let left = cue.show.length;
    lines.forEach((s, i) => {
      ctx.fillText(
        s.slice(0, Math.max(0, left)),
        (canvas.width - ctx.measureText(s).width) / 2,
        canvas.height / 2 + (i - (lines.length - 1) / 2) * size * 1.2,
      );
      left -= s.length + 1;
    });
  }
}
