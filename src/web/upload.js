// Progress and result metadata are newline-delimited JSON, followed by raw WAV bytes.

export async function receive(response, signal, onProgress) {
  const reader = response.body.getReader(),
    decoder = new TextDecoder();
  let pending = "",
    result = null,
    received = 0;
  const chunks = [];
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    if (signal.aborted) {
      await reader.cancel();
      return;
    }
    let buf = value;
    while (!result && buf.length) {
      const idx = buf.indexOf(10);
      if (idx < 0) {
        pending += decoder.decode(buf, { stream: true });
        break;
      }
      const data = JSON.parse(pending + decoder.decode(buf.subarray(0, idx)));
      pending = "";
      buf = buf.subarray(idx + 1);
      if (data.error) throw Error(data.error);
      if (data.words) result = data;
      else onProgress(data);
    }
    if (result && buf.length) {
      received += buf.length;
      chunks.push(buf);
    }
  }
  if (!result || result.size !== received) throw Error("Processing interrupted. Please try again.");
  return { ...result, stem: new Blob(chunks, { type: "audio/wav" }) };
}
