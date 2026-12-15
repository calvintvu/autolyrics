import { $, clock, frameRate, MIX_RATE, notice } from "./ui.js";

function makeXML({ name, frames, duration, cues }) {
  const { numerator: num, denominator: den, fps: rate } = frameRate();
  const time = (n) => n * den + "/" + num + "s",
    total = Math.round(duration * rate);
  const doc = document.implementation.createDocument(null, "fcpxml"),
    root = doc.documentElement;
  root.setAttribute("version", "1.9");
  function add(parent, type, attrs = {}) {
    const el = doc.createElement(type);
    for (const [key, val] of Object.entries(attrs)) el.setAttribute(key, val);
    parent.append(el);
    return el;
  }
  const res = add(root, "resources");
  add(res, "format", {
    id: "r1",
    frameDuration: time(1),
    width: $("preview").width,
    height: $("preview").height,
    colorSpace: "1-1-1 (Rec. 709)",
  });
  add(res, "effect", {
    id: "r2",
    name: "Basic Title",
    uid: ".../Titles.localized/Bumper:Opener.localized/Basic Title.localized/Basic Title.moti",
  });
  const projectName = { name: name + " • Lyrics" };
  const project = add(add(add(root, "library"), "event", projectName), "project", projectName);
  const seq = add(project, "sequence", {
    format: "r1",
    duration: time(total),
    tcStart: "0s",
    tcFormat: "NDF",
    audioLayout: "stereo",
    audioRate: "48k",
  });
  const gap = add(add(seq, "spine"), "gap", {
    name: "Gap",
    start: "0s",
    offset: "0s",
    duration: time(total),
  });
  if ($("mix").checked) {
    const path = prompt(
      "Full path to the original song on your editing Mac, e.g. /Users/you/Music/song.mp3",
    );
    if (!path) return;
    if (!path.startsWith("/")) throw Error("Use an absolute Mac file path.");
    const asset = add(res, "asset", {
      id: "r3",
      name,
      start: "0s",
      duration: frames + "/" + MIX_RATE + "s",
      hasAudio: 1,
      audioSources: 1,
      audioChannels: 2,
    });
    add(asset, "media-rep", {
      kind: "original-media",
      src: "file://" + path.split("/").map(encodeURIComponent).join("/"),
    });
    add(gap, "asset-clip", {
      ref: "r3",
      name,
      lane: -1,
      offset: "0s",
      start: "0s",
      duration: time(Math.floor(duration * rate)),
      audioRole: "music",
    });
  }
  let prev = 0;
  cues.forEach((c, i) => {
    const start = Math.round(c.start * rate),
      end = Math.min(total, Math.round(c.end * rate));
    if (start < prev || end <= start)
      throw Error(
        "Check the timing near " + clock(c.start) + ". Each word needs at least one frame.",
      );
    prev = end;
    const t = add(gap, "title", {
      ref: "r2",
      lane: 1,
      offset: time(start),
      start: "0s",
      duration: time(end - start),
      name: c.show.split(/\s+/).at(-1) + " • Reveal",
    });
    const base = "9999/999166631/999166633/2/";
    add(t, "param", { name: "Flatten", key: base + "351", value: "1" });
    add(t, "param", { name: "Alignment", key: base + "354/999169573/401", value: "1 (Center)" });
    const text = add(t, "text");
    for (const [j, str] of [c.show, c.hide].entries()) {
      if (!str) continue;
      const ref = "ts" + i + "_" + j;
      add(text, "text-style", { ref }).textContent = str;
      add(add(t, "text-style-def", { id: ref }), "text-style", {
        font: "Helvetica Neue",
        fontFace: "Bold",
        fontSize: $("size").value,
        fontColor: "1 1 1 " + (1 - j),
        alignment: "center",
        shadowColor: "0 0 0 " + (j ? 0 : 0.65),
        shadowOffset: "5 315",
        shadowBlurRadius: 6,
      });
    }
    add(t, "adjust-transform", { position: "0 0" });
  });
  return new Blob(
    [
      '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n',
      new XMLSerializer().serializeToString(doc),
    ],
    { type: "application/xml" },
  );
}

export function downloadXML(song) {
  notice();
  let blob;
  try {
    blob = makeXML(song);
  } catch (e) {
    notice(e.message);
    return;
  }
  if (!blob) return;
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = song.name + " - Lyrics.fcpxml";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
