// Reads a Server-Sent Events body and yields each `data:` payload as it arrives.
// EventSource can't send POST bodies, so we read the fetch() stream ourselves.

export async function* readSse(body: ReadableStream<Uint8Array>): AsyncGenerator<string> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { value, done } = await reader.read()
    if (done) return
    // stream: true keeps multi-byte characters intact when split across network chunks.
    buffer += decoder.decode(value, { stream: true })
    // Events are separated by a blank line; keep any partial event in the buffer.
    const events = buffer.split(/\r?\n\r?\n/)
    buffer = events.pop() ?? ''
    for (const event of events) {
      for (const line of event.split(/\r?\n/)) {
        if (line.startsWith('data:')) yield line.slice(5).trimStart()
      }
    }
  }
}
