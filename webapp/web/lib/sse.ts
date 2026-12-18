import type { ResearchEvent } from "./types";

export interface StreamHandlers {
  onEvent: (event: ResearchEvent) => void;
  onOpen?: () => void;
  onError?: (err: Event) => void;
}

/**
 * Opens an EventSource against the research stream.
 * Backend emits JSON lines on the default `message` channel.
 * Returns a close() function to tear down.
 */
export function openResearchStream(url: string, handlers: StreamHandlers) {
  const es = new EventSource(url);

  es.onopen = () => handlers.onOpen?.();

  es.onmessage = (ev) => {
    if (!ev.data) return;
    try {
      const parsed = JSON.parse(ev.data) as ResearchEvent;
      handlers.onEvent(parsed);
    } catch {
      // ignore malformed frames
    }
  };

  es.onerror = (err) => {
    handlers.onError?.(err);
  };

  return () => {
    try {
      es.close();
    } catch {
      // noop
    }
  };
}
