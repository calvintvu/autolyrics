import { $ } from "./ui.js";

function group(words, ctx) {
  const lines = [],
    size = +$("size").value,
    limit = ctx.canvas.width * (1 - (2 * $("margin").value) / 100) * 0.96;
  ctx.font = "bold " + size + 'px "Helvetica Neue",Arial';
  let line = [],
    rows = [""];
  function flush() {
    if (line.length) lines.push({ ids: line, text: rows.join("\n") });
    line = [];
    rows = [""];
  }
  words.forEach((w, i) => {
    if (
      i &&
      (w.split ||
        $("style").value === "single" ||
        (!w.join &&
          (w.start - words[i - 1].end > 0.56 ||
            w.start - words[i - 1].start > 1.55 ||
            line.length >= 6)))
    )
      flush();
    let k = rows.length - 1,
      s = [rows[k], w.text].filter(Boolean).join(" ");
    if (ctx.measureText(s).width > limit && line.length) {
      if (rows.length === 2) {
        flush();
        rows[0] = w.text;
      } else rows.push(w.text);
    } else rows[k] = s;
    line.push(i);
  });
  flush();
  return lines;
}

export function layout(words, duration, ctx) {
  const groups = group(words, ctx),
    cues = [];
  for (const { ids, text } of groups) {
    let n = -1;
    const last = ids.at(-1),
      w = words[last];
    const end = Math.min(
      duration,
      words[last + 1]?.start ?? duration,
      Math.max(w.start + 0.42, Math.min(w.end + 0.4, w.start + 2.5)),
    );
    ids.forEach((i) => {
      const word = words[i];
      n += word.text.length + 1;
      if ($("style").value === "line") {
        if (i === ids[0]) cues.push({ start: word.start, end, show: text, hide: "" });
      } else
        cues.push({
          start: word.start,
          end: i === last ? end : words[i + 1].start,
          show: text.slice(0, n),
          hide: text.slice(n),
        });
    });
  }

  return { groups, cues };
}
