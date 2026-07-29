import { FormEvent, useEffect, useRef, useState } from "react";
import { ChatMessage, SourceRef } from "../types";
import { theme } from "../theme";
import { useSSE } from "../hooks/useSSE";
import MessageBubble from "./MessageBubble";

interface Props {
  apiKey: string;
  sessionId: string;
}

// client-side greeting — never sent to the backend, so it doesn't enter
// session history or the LLM context
const GREETING: ChatMessage = {
  role: "assistant",
  content:
    "Welcome — I'm your **Local RAG Assistant**, a document-grounded support agent for whatever documentation your team has loaded into the knowledge base.\n\n" +
    "I answer from the approved knowledge base only, and every answer cites its source documents so you can verify the exact wording. Ask me things like:\n\n" +
    "- What does the onboarding runbook say about setting up a new user?\n" +
    "- What are the prerequisites listed for this procedure?\n" +
    "- How do I troubleshoot the issue described in this SOP?\n\n" +
    "If something isn't in the knowledge base, I'll say so and point you to the right escalation path.",
};

export default function ChatPane({ apiKey, sessionId }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([GREETING]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState("");
  const { send, abort } = useSSE();
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    setMessages([GREETING]);
    setError("");
  }, [sessionId]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const query = input.trim();
    if (!query || streaming) return;
    setError("");
    setInput("");
    setStreaming(true);
    setMessages((m) => [...m, { role: "user", content: query }, { role: "assistant", content: "" }]);

    await send(query, sessionId, apiKey, {
      onSources: (sources: SourceRef[]) =>
        setMessages((m) => {
          const next = [...m];
          next[next.length - 1] = { ...next[next.length - 1], sources };
          return next;
        }),
      onToken: (token) =>
        setMessages((m) => {
          const next = [...m];
          const last = next[next.length - 1];
          next[next.length - 1] = { ...last, content: last.content + token };
          return next;
        }),
      onDone: () => setStreaming(false),
      onError: (msg) => {
        setError(msg);
        setStreaming(false);
      },
    });
  };

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
      <div style={{ flex: 1, overflowY: "auto", padding: 20, display: "flex", flexDirection: "column", gap: 16 }}>
        {messages.map((m, i) => (
          <MessageBubble key={i} message={m} apiKey={apiKey} />
        ))}
        <div ref={bottomRef} />
      </div>

      {error && (
        <div style={{ margin: "0 20px 8px", padding: "8px 12px", background: "#3a1f1f", border: `1px solid ${theme.danger}`, borderRadius: 6, color: theme.danger, fontSize: 13 }}>
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} style={{ display: "flex", gap: 10, padding: "12px 20px 16px", borderTop: `1px solid ${theme.border}`, background: theme.panel }}>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask an operational question…"
          style={{
            flex: 1,
            background: theme.panelLight,
            border: `1px solid ${theme.border}`,
            borderRadius: 8,
            color: theme.text,
            padding: "12px 15px",
            fontSize: 15,
            outline: "none",
          }}
        />
        {streaming ? (
          <button type="button" onClick={abort} style={btnStyle(theme.danger)}>
            Stop
          </button>
        ) : (
          <button type="submit" disabled={!input.trim()} style={btnStyle(theme.accent)}>
            Send
          </button>
        )}
      </form>
    </div>
  );
}

const btnStyle = (color: string) => ({
  background: color,
  border: "none",
  borderRadius: 8,
  color: "#0b1526",
  padding: "0 22px",
  fontSize: 14,
  fontWeight: 600 as const,
  cursor: "pointer",
});
