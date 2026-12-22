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

  const dispatch = (ev: MessageEvent) => {
    if (!ev.data) return;
    try {
      const parsed = JSON.parse(ev.data) as ResearchEvent;
      handlers.onEvent(parsed);
    } catch {
      // ignore malformed frames
    }
  };

  // Backend emits SSE frames with `event:` set to the event type
  // (agent_status, plan, screenshot, …). EventSource.onmessage only
  // catches the default channel, so each named type needs its own listener.
  es.onmessage = dispatch;
  for (const t of [
    "agent_status",
    "plan",
    "screenshot",
    "heartbeat",
    "run_stats",
    "done",
    "error",
  ]) {
    es.addEventListener(t, dispatch as EventListener);
  }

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
