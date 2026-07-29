import { useCallback, useRef } from "react";
import { SourceRef } from "../types";

interface StreamHandlers {
  onSources: (sources: SourceRef[]) => void;
  onToken: (token: string) => void;
  onDone: () => void;
  onError: (message: string) => void;
}

// POST-based SSE reader (EventSource only supports GET).
export function useSSE() {
  const abortRef = useRef<AbortController | null>(null);

  const abort = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
  }, []);

  const send = useCallback(
    async (query: string, sessionId: string, apiKey: string, handlers: StreamHandlers) => {
      const controller = new AbortController();
      abortRef.current = controller;
      try {
        const res = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-API-Key": apiKey },
          body: JSON.stringify({ query, session_id: sessionId }),
          signal: controller.signal,
        });
        if (!res.ok) {
          const detail = await res.json().then((d) => d.detail).catch(() => res.statusText);
          handlers.onError(`${res.status}: ${detail}`);
          return;
        }
        const reader = res.body!.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let eventName = "message";

        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() ?? "";
          for (const line of lines) {
            if (line.startsWith("event: ")) {
              eventName = line.slice(7).trim();
            } else if (line.startsWith("data: ")) {
              const data = line.slice(6);
              if (eventName === "sources") {
                handlers.onSources(JSON.parse(data));
              } else if (eventName === "done") {
                handlers.onDone();
              } else {
                const parsed = JSON.parse(data);
                if (parsed.token) handlers.onToken(parsed.token);
              }
              eventName = "message";
            }
          }
        }
        handlers.onDone();
      } catch (err) {
        if ((err as Error).name !== "AbortError") {
          handlers.onError((err as Error).message);
        }
        handlers.onDone();
      } finally {
        abortRef.current = null;
      }
    },
    []
  );

  return { send, abort };
}
