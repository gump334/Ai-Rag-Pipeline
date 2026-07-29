import { useEffect, useState } from "react";
import { theme } from "../theme";

interface Props {
  onClearSession: () => void;
}

function Clock() {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);

  const date = now.toLocaleDateString(undefined, {
    weekday: "short",
    year: "numeric",
    month: "short",
    day: "numeric",
  });
  const time = now.toLocaleTimeString(undefined, { hour12: false });
  const zulu = now.toISOString().slice(11, 19) + "Z";

  return (
    <div style={{ textAlign: "right", lineHeight: 1.4 }}>
      <div style={{ color: theme.text, fontSize: 13, fontVariantNumeric: "tabular-nums" }}>
        {date} {time}
      </div>
      <div style={{ color: theme.textDim, fontSize: 11, fontVariantNumeric: "tabular-nums" }}>
        {zulu}
      </div>
    </div>
  );
}

export default function TopBar({ onClearSession }: Props) {
  return (
    <header
      style={{
        display: "flex",
        alignItems: "center",
        gap: 16,
        padding: "12px 20px",
        background: theme.panel,
        borderBottom: `1px solid ${theme.border}`,
      }}
    >
      <div
        style={{
          width: 34,
          height: 34,
          borderRadius: 8,
          background: theme.accentDim,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          fontWeight: 700,
          color: theme.text,
          fontSize: 14,
        }}
      >
        RA
      </div>
      <div style={{ flex: 1 }}>
        <div style={{ color: theme.text, fontWeight: 600, fontSize: 16 }}>
          Local RAG Assistant
        </div>
        <div style={{ color: theme.textDim, fontSize: 12 }}>
          Document-grounded support, powered by your knowledge base
        </div>
      </div>
      <Clock />
      <button
        onClick={onClearSession}
        style={{
          background: "transparent",
          border: `1px solid ${theme.border}`,
          borderRadius: 6,
          color: theme.textDim,
          padding: "7px 12px",
          fontSize: 13,
          cursor: "pointer",
        }}
      >
        New session
      </button>
    </header>
  );
}
