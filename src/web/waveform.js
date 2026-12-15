import { $ } from "./ui.js";
const wave = $("wave").getContext("2d");
const primary = getComputedStyle(document.body).getPropertyValue("--primary").trim();
const PEAK_COUNT = 500;
const BYTES_PER_FRAME = 6;
const DATA_CHUNK = 0x64617461;

export function readPeaks(buf) {
  // Decode a single 24-bit channel directly from the PCM data chunk.
  const dv = new DataView(buf);
  let off = 12;
  while (off + 8 < buf.byteLength && dv.getUint32(off) !== DATA_CHUNK) {
    const len = dv.getUint32(off + 4, true);
    off += 8 + len + (len % 2);
  }
  off += 8;
  const count = Math.floor((buf.byteLength - off) / BYTES_PER_FRAME);
  return Array.from({ length: PEAK_COUNT }, (_, i) => {
    let v = 0;
    for (
      let j = Math.floor((count * i) / PEAK_COUNT);
      j < Math.floor((count * (i + 1)) / PEAK_COUNT);
      j += 7
    )
      v = Math.max(v, Math.abs(dv.getInt16(off + j * BYTES_PER_FRAME + 1, true)));
    return Math.sqrt(v / 32768);
  });
}

export function drawWave(peaks, progress) {
  wave.clearRect(0, 0, 1600, 100);
  peaks.forEach((v, i) => {
    wave.fillStyle = i / PEAK_COUNT < progress ? primary : "#85808f";
    wave.fillRect(i * 3.2, 49 - v * 48, 2.4, 2 + v * 96);
  });
  wave.fillStyle = "#fff";
  wave.fillRect(1600 * progress, 0, 3, 100);
}
