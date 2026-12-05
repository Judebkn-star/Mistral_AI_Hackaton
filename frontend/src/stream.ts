export type SSEEvent = { type: string; ts: string; data: any };

/** EventSource with exponential-ish auto reconnect. Returns a closer. */
export function openStream(onEvent: (e: SSEEvent) => void, onStatus?: (ok: boolean) => void): () => void {
  let es: EventSource | null = null;
  let closed = false;
  let retry = 500;
  const connect = () => {
    if (closed) return;
    es = new EventSource("/api/stream");
    es.onopen = () => { retry = 500; onStatus?.(true); };
    es.onmessage = (m) => {
      try { onEvent(JSON.parse(m.data)); } catch { /* ignore */ }
    };
    es.onerror = () => {
      onStatus?.(false);
      es?.close();
      if (!closed) setTimeout(connect, retry);
      retry = Math.min(retry * 1.7, 5000);
    };
  };
  connect();
  return () => { closed = true; es?.close(); };
}
