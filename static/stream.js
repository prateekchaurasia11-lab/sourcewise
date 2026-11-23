export async function readEvents(response, onEvent) {
  if (
    !response.ok ||
    !response.headers.get("content-type")?.includes("application/x-ndjson")
  ) {
    const result = await response.json();
    if (!response.ok)
      throw Object.assign(new Error(result.error || "Check failed."), {
        search: result.search,
      });
    return result;
  }
  const reader = response.body.getReader(),
    decoder = new TextDecoder();
  let buffer = "",
    result = null,
    complete = false;
  const consume = (line) => {
    if (!line.trim()) return;
    const event = JSON.parse(line);
    if (event.type === "error")
      throw Object.assign(new Error(event.data.error), {
        search: event.data.search,
      });
    if (event.type === "result") {
      result = event.data;
      complete = true;
    } else if (event.type === "progress") onEvent(event.data);
  };
  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += done
        ? decoder.decode()
        : decoder.decode(value, { stream: true });
      let end;
      while ((end = buffer.indexOf("\n")) >= 0) {
        consume(buffer.slice(0, end));
        buffer = buffer.slice(end + 1);
      }
      if (done) {
        if (buffer) consume(buffer);
        break;
      }
    }
  } finally {
    reader.releaseLock();
  }
  if (!complete)
    throw new Error(
      "The scan connection ended before a complete result arrived. No score is available.",
    );
  return result;
}
