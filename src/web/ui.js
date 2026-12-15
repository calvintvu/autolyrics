export const $ = (id) => document.getElementById(id);
export const MIX_RATE = 44100;

export function frameRate() {
  const [numerator, denominator = 1] = $("rate").value.split("/").map(Number);
  return { numerator, denominator, fps: numerator / denominator };
}
export const clock = (t) =>
  Math.floor(Math.round(t * 100) / 6000) +
  ":" +
  ((Math.round(t * 100) % 6000) / 100).toFixed(2).padStart(5, "0");

export function notice(s = "") {
  $("notice").hidden = !s;
  $("notice").textContent = s;
}
