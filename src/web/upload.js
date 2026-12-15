import { $ } from "./ui.js";

export async function processSong({ headers, controller }, file) {
  async function post(path, body) {
    const response = await fetch(path, {
      method: "POST",
      headers,
      body,
      signal: controller.signal,
    });
    if (!response.ok) throw Error((await response.text()) || "Processing failed.");
    return response;
  }

  if (file) await post("/transcribe", file);
  while (true) {
    const result = await (await post("/status")).json();
    if (result.error) throw Error(result.error);
    if (result.words) {
      $("task").textContent = "Loading audio";
      const stem = await (await post("/vocals")).blob();
      const mix = file ?? (await (await post("/mix")).blob());
      return { ...result, stem, mix };
    }
    $("task").textContent = result.label;
    $("bar").value = result.progress;
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
}
