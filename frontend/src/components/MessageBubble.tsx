import ReactMarkdown from "react-markdown";
import { ChatMessage } from "../types";
import { theme } from "../theme";
import SourceCard from "./SourceCard";

interface Props {
  message: ChatMessage;
  apiKey: string;
}

// styled markdown pieces so LLM output (headings, lists, code, links) renders
// cleanly instead of showing raw ** and # characters
const md = {
  p: (p: any) => <p style={{ margin: "0 0 10px", lineHeight: 1.7 }} {...p} />,
  h1: (p: any) => <h3 style={{ margin: "14px 0 8px", color: theme.accent, fontSize: 17 }} {...p} />,
  h2: (p: any) => <h3 style={{ margin: "14px 0 8px", color: theme.accent, fontSize: 16.5 }} {...p} />,
  h3: (p: any) => <h4 style={{ margin: "12px 0 6px", color: theme.accent, fontSize: 16 }} {...p} />,
  ul: (p: any) => <ul style={{ margin: "0 0 10px", paddingLeft: 22, lineHeight: 1.7 }} {...p} />,
  ol: (p: any) => <ol style={{ margin: "0 0 10px", paddingLeft: 22, lineHeight: 1.7 }} {...p} />,
  li: (p: any) => <li style={{ marginBottom: 4 }} {...p} />,
  strong: (p: any) => <strong style={{ color: "#fff" }} {...p} />,
  a: (p: any) => (
    <a
      style={{ color: theme.accent, textDecorationColor: theme.accentDim }}
      target="_blank"
      rel="noopener noreferrer"
      {...p}
    />
  ),
  code: ({ inline, ...p }: any) =>
    inline ? (
      <code
        style={{
          background: theme.panelLight,
          border: `1px solid ${theme.border}`,
          borderRadius: 4,
          padding: "1px 6px",
          fontSize: "0.9em",
        }}
        {...p}
      />
    ) : (
      <code style={{ fontSize: 13.5, lineHeight: 1.6 }} {...p} />
    ),
  pre: (p: any) => (
    <pre
      style={{
        background: "#0a1220",
        border: `1px solid ${theme.border}`,
        borderRadius: 8,
        padding: "12px 14px",
        overflowX: "auto",
        margin: "0 0 10px",
      }}
      {...p}
    />
  ),
};

export default function MessageBubble({ message, apiKey }: Props) {
  const isUser = message.role === "user";
  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: isUser ? "flex-end" : "flex-start" }}>
      <div
        style={{
          maxWidth: "82%",
          background: isUser ? theme.userBubble : theme.assistantBubble,
          border: `1px solid ${theme.border}`,
          borderRadius: theme.radius,
          padding: "12px 18px",
          color: theme.text,
          fontSize: 15.5,
          lineHeight: 1.7,
          wordBreak: "break-word",
        }}
      >
        {message.content ? (
          isUser ? (
            <span style={{ whiteSpace: "pre-wrap" }}>{message.content}</span>
          ) : (
            <ReactMarkdown components={md}>{message.content}</ReactMarkdown>
          )
        ) : (
          <span style={{ color: theme.textDim }}>▍</span>
        )}
      </div>
      {message.sources && message.sources.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 8, maxWidth: "82%", width: "100%" }}>
          <div style={{ color: theme.textDim, fontSize: 11, textTransform: "uppercase", letterSpacing: 1 }}>
            Sources
          </div>
          {message.sources.map((s, i) => (
            <SourceCard key={i} source={s} apiKey={apiKey} />
          ))}
        </div>
      )}
    </div>
  );
}
