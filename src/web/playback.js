import { $, clock } from "./ui.js";
import { drawWave, readPeaks } from "./waveform.js";
const players = { mix: new Audio(), vocals: new Audio() };
let player = players.mix,
  peaks = [],
  duration = 0,
  media = [];
let updatePreview;

export function clearAudio() {
  for (const p of Object.values(players)) {
    p.pause();
    p.removeAttribute("src");
    p.load();
  }
  for (const url of media) URL.revokeObjectURL(url);
  media = [];
  peaks = [];
  duration = 0;
  $("stem").removeAttribute("href");
  $("stem").removeAttribute("download");
  drawWave([], 0);
}

export function loadAudio(file, stem, name, seconds) {
  duration = seconds;
  media = [URL.createObjectURL(file), URL.createObjectURL(stem)];
  players.mix.src = media[0];
  players.vocals.src = media[1];
  $("stem").href = media[1];
  $("stem").download = name + " - vocals.wav";
  const currentMedia = media;
  stem.arrayBuffer().then((buffer) => {
    if (media !== currentMedia) return;
    peaks = readPeaks(buffer);
    draw();
  });
}

export function currentTime() {
  return player.currentTime;
}

export function seek(time) {
  player.pause();
  player.currentTime = time;
  draw();
}

export function draw() {
  if (!duration || $("editor").hidden) return;
  const t = player.currentTime + 0.000001;
  updatePreview(t, player.paused);
  $("stamp").textContent = clock(t) + " / " + clock(duration);
  $("play").textContent = player.paused ? "▶" : "Ⅱ";

  drawWave(peaks, t / duration);
}

export function setupPlayback(onTime, selectedStart) {
  updatePreview = onTime;
  for (const p of Object.values(players)) {
    p.onseeked = p.onpause = p.onplay = draw;
    p.ontimeupdate = draw;
  }
  setInterval(() => {
    if (!player.paused) draw();
  }, 32);
  $("play").onclick = () => (player.paused ? player.play() : player.pause());
  $("replay").onclick = () => {
    player.currentTime = Math.max(0, selectedStart() - 0.35);
    player.play();
  };
  $("wave").onclick = (e) => {
    player.currentTime = (duration * e.offsetX) / $("wave").clientWidth;
    draw();
  };
  $("speed").onchange = () => (player.playbackRate = parseFloat($("speed").value));
  $("track").onchange = () => {
    let t = player.currentTime,
      playing = !player.paused;
    player.pause();
    player = players[$("track").value];
    player.currentTime = t;
    $("speed").onchange();
    if (playing) player.play();
  };
  window.onkeydown = (e) => {
    if (
      e.code === "Space" &&
      !$("editor").hidden &&
      !["INPUT", "SELECT"].includes(e.target.tagName)
    ) {
      e.preventDefault();
      $("play").click();
    }
  };
}
